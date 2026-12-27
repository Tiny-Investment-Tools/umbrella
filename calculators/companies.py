"""Work out the figures the stock calculators can fill in for a US company,
from what it has filed with the SEC, and save them as companies.json.

    SEC_CONTACT_EMAIL=you@example.com python3 calculators/companies.py

Downloads two files the SEC publishes every night: the list of tickers, and
every company's reported figures in one zip (over 1 GB). The SEC asks scripts
to give a contact email and refuses them without one, so this does nothing
until SEC_CONTACT_EMAIL is set. Uses only the Python standard library.

Companies don't all report the same way. Where the filings don't give a clear
answer the figure is left empty, and the page asks the visitor to type it in:
a gap is better than a wrong number.
"""

import datetime as dt
import json
import os
import re
import shutil
import sys
import tempfile
import urllib.request
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "companies.json")
TICKERS_URL = "https://www.sec.gov/files/company_tickers_exchange.json"
FACTS_URL = "https://www.sec.gov/Archives/edgar/daily-index/xbrl/companyfacts.zip"
EXCHANGES = {"NYSE", "Nasdaq", "CBOE"}
COLUMNS = ["ticker", "name", "end", "shares", "netDebt", "fcf", "eps", "dividend", "kind"]
MAX_AGE = 270  # days since the last balance sheet; older means it stopped filing
FEWEST = 2500  # refuse to publish a file with fewer companies than this

# The names companies give each figure, most usual first.
CASH_FLOW = ["NetCashProvidedByUsedInOperatingActivities",
             "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations"]
CAPEX = ["PaymentsToAcquirePropertyPlantAndEquipment", "PaymentsToAcquireProductiveAssets",
         "PaymentsForCapitalImprovements", "PaymentsToAcquireOtherPropertyPlantAndEquipment"]
EPS = ["EarningsPerShareDiluted", "EarningsPerShareBasicAndDiluted", "EarningsPerShareBasic"]
INCOME = ["NetIncomeLossAvailableToCommonStockholdersBasic", "NetIncomeLoss", "ProfitLoss"]
DIVIDEND = ["CommonStockDividendsPerShareDeclared", "CommonStockDividendsPerShareCashPaid"]
DIVIDENDS_PAID = ["PaymentsOfDividendsCommonStock", "PaymentsOfDividends",
                  "PaymentsOfOrdinaryDividends"]
DILUTED = ["WeightedAverageNumberOfDilutedSharesOutstanding",
           "WeightedAverageNumberOfShareOutstandingBasicAndDiluted",
           "WeightedAverageNumberOfSharesOutstandingBasic"]
CASH = ["CashAndCashEquivalentsAtCarryingValue", "Cash",
        "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents"]
CASH_AND_INVESTMENTS = ["CashCashEquivalentsAndShortTermInvestments"]
SHORT_INVESTMENTS = ["ShortTermInvestments", "MarketableSecuritiesCurrent",
                     "AvailableForSaleSecuritiesDebtSecuritiesCurrent"]
LONG_DEBT = ["LongTermDebtNoncurrent", "LongTermDebtAndCapitalLeaseObligations",
             "SeniorNotesNoncurrent", "ConvertibleNotesPayableNoncurrent",
             "ConvertibleDebtNoncurrent", "LongTermNotesPayable"]
CURRENT_DEBT = ["DebtCurrent"]  # everything due within a year, in one figure
CURRENT_LONG_DEBT = ["LongTermDebtCurrent", "LongTermDebtAndCapitalLeaseObligationsCurrent",
                     "ConvertibleNotesPayableCurrent", "NotesPayableCurrent"]
SHORT_DEBT = ["ShortTermBorrowings", "CommercialPaper"]
ALL_DEBT = ["LongTermDebt", "DebtInstrumentCarryingAmount"]  # already includes the current part
INTEREST = ["InterestExpense", "InterestExpenseDebt", "InterestPaidNet", "InterestExpenseNonoperating"]

# Tickers for something other than a company's ordinary shares: preferred
# shares (BAC-PL), warrants (-WT), units (-UN) and rights (-RI).
NOT_ORDINARY = re.compile(r"-(P.?|WT.*|WS.*|UN?|RI?|RT)$")
# A company's other tickers can also be its bonds or preferred shares (SOJC,
# AGNCN), so only take ones that look like a second class of ordinary shares:
# BF-B, or LBRDA next to LBRDK. These pairs don't fit either pattern.
CLASSES = {"GOOG", "GOOGL", "FOX", "FOXA", "NWS", "NWSA", "UA", "UAA", "Z", "ZG", "CENT", "CENTA"}
# Berkshire reports per class A share; a B share is one 1,500th of one.
PER_SHARE = {"BRK-B": 1500}

DAY = dt.timedelta(days=1)


# ------------------------------------------------------------ reading figures

class Facts:
    """One company's figures, as the SEC's companyfacts file has them."""

    def __init__(self, data):
        self.gaap = data.get("facts", {}).get("us-gaap", {})
        self.dei = data.get("facts", {}).get("dei", {})
        self.cache = {}

    def rows(self, tag, unit):
        """Every time a figure was reported: (start or None, end, filed, value)."""
        key = (tag, unit)
        if key not in self.cache:
            found = (self.gaap.get(tag) or self.dei.get(tag) or {}).get("units", {}).get(unit, [])
            self.cache[key] = [(day(r["start"]) if r.get("start") else None, day(r["end"]),
                                r.get("filed", ""), r["val"])
                               for r in found if r.get("val") is not None
                               # Not 20-F: those shares often trade here in
                               # bundles (ADSs), at another price per share.
                               and r.get("form", "").startswith(("10-K", "10-Q"))]
        return self.cache[key]

    def spans(self, tag, unit):
        """{(start, end): value} for figures covering a period, as last reported."""
        out = {}
        for start, end, _, value in sorted((r for r in self.rows(tag, unit) if r[0]), key=lambda r: r[2]):
            out[start, end] = value
        return out

    def at(self, tags, end, unit="USD"):
        """The first of tags with a figure on the day of the balance sheet."""
        for tag in tags:
            on_day = [r for r in self.rows(tag, unit) if r[0] is None and near(r[1], end)]
            if on_day:
                return max(on_day, key=lambda r: r[2])[3]
        return None

    def used(self, tags, end, unit="USD"):
        """Whether any of tags had a figure in the year or so up to end."""
        return any(end - r[1] < 400 * DAY and r[3] for tag in tags for r in self.rows(tag, unit))


def day(text):
    return dt.date.fromisoformat(text)


def near(a, b, days=8):
    """The same day, give or take: a 52-week year ends on a different date
    each year."""
    return abs((a - b).days) <= days


def over(spans, start, end):
    """The total from start to end, from one figure or from several in a row
    (four quarters, say). None if there's a gap."""
    if start > end:
        return None
    fits = [k for k in spans if near(k[0], start) and k[1] <= end + 8 * DAY and k[1] > start + 60 * DAY]
    for key in sorted(fits, key=lambda k: k[1], reverse=True):
        if near(key[1], end):
            return spans[key]
        rest = over(spans, key[1] + DAY, end)
        if rest is not None:
            return spans[key] + rest
    return None


def last_year(spans, end, before=1):
    """The total for the 12 months to end. In the middle of a financial year
    that's last year's total, plus this year so far, minus the same part of
    last year. `before` is the share split since last year's total was
    reported (see split_since_year_end)."""
    whole = over(spans, end - 364 * DAY, end)
    if whole is not None:
        return whole
    years = [k for k in spans if 350 <= (k[1] - k[0]).days <= 380 and end - 372 * DAY < k[1] < end]
    for start, close in sorted(years, key=lambda k: k[1], reverse=True):
        so_far = over(spans, close + DAY, end)
        same_part = over(spans, start, start + (end - close) - DAY)
        if so_far is not None and same_part is not None and before:
            return spans[start, close] / before + so_far - same_part
    return None


def first(facts, tags, unit, end, before=1):
    for tag in tags:
        value = last_year(facts.spans(tag, unit), end, before)
        if value is not None:
            return value
    return None


def split_since_year_end(facts, end):
    """How many new shares each old one became since the last annual report: 2
    after a 2-for-1 split, 1 with no split, None if it can't tell. After a
    split, a company restates the same part of last year but not yet the whole
    year, so the two share counts stop fitting."""
    for tag in DILUTED:
        spans = facts.spans(tag, "shares")
        for start, close in spans:
            if not (350 <= (close - start).days <= 380 and end - 372 * DAY < close < end) or not spans[start, close]:
                continue
            part = [k for k in spans if near(k[1], start + (end - close) - DAY) and k[0] >= start - 8 * DAY]
            if part:
                return split_ratio(spans[min(part)] / spans[start, close])
    return 1


def split_ratio(change):
    if 0.72 < change < 1.4:
        return 1  # new shares or buybacks, not a split
    for n in (1.5, 2, 3, 4, 5, 6, 7, 8, 10, 12, 15, 20, 25, 30, 35, 40, 50):
        for ratio in (n, 1 / n):
            if close_to(change, ratio, 0.08):
                return ratio
    return None


def close_to(a, b, within=0.25):
    return b != 0 and abs(a / b - 1) <= within


# ------------------------------------------------------------ the figures

def share_count(facts, end):
    """Shares outstanding, from the front page of the latest report. Companies
    with several classes don't give one total there, so then it's the average
    diluted count for the latest period."""
    diluted = None
    for tag in DILUTED:
        latest = [k for k in facts.spans(tag, "shares") if near(k[1], end)]
        if latest:
            diluted = facts.spans(tag, "shares")[max(latest, key=lambda k: k[0])]
            break
    fronts = [r for r in facts.rows("EntityCommonStockSharesOutstanding", "shares") if r[1] >= end - 8 * DAY and r[3] > 0]
    front = max(fronts, key=lambda r: (r[1], r[2]))[3] if fronts else None
    if front and (not diluted or close_to(front, diluted)):
        return front
    if diluted and diluted > 0:
        # No total on the front page, or a very different one. Trust the
        # diluted count only if it fits the reported earnings per share.
        income, eps = first(facts, INCOME, "USD", end), first(facts, EPS, "USD/shares", end)
        if not front or (income and eps and close_to(income / eps, diluted, 0.35)):
            return diluted
    return None


def net_debt(facts, end):
    """What it owes to lenders minus cash and short-term investments."""
    cash = facts.at(CASH_AND_INVESTMENTS, end)
    if cash is None:
        cash = facts.at(CASH, end)
        if cash is None:
            return None
        cash += facts.at(SHORT_INVESTMENTS, end) or 0
    long_part, due = facts.at(LONG_DEBT, end), facts.at(CURRENT_DEBT, end)
    if due is None:
        parts = [facts.at(CURRENT_LONG_DEBT, end), facts.at(SHORT_DEBT, end)]
        due = sum(p for p in parts if p is not None) if any(p is not None for p in parts) else None
    whole = facts.at(ALL_DEBT, end)
    if long_part is not None:
        debt = long_part + (due or 0)
        # A total much bigger than the parts means a part has another name.
        if whole is not None and whole > debt * 1.25:
            debt = whole + (facts.at(SHORT_DEBT, end) or 0)
    elif whole is not None:
        debt = whole + (facts.at(SHORT_DEBT, end) or 0)
    elif due is not None and not facts.used(LONG_DEBT + ALL_DEBT, end):
        debt = due
    elif facts.used(LONG_DEBT + ALL_DEBT + CURRENT_DEBT + CURRENT_LONG_DEBT + SHORT_DEBT + INTEREST, end):
        return None  # it pays interest on something we can't see
    else:
        debt = 0
    return debt - cash


def kind_of(facts, end):
    """bank or insurer, where cash flow and debt say little, or ""."""
    assets = facts.at(["Assets"], end) or 0
    if (facts.at(["Deposits"], end) or 0) > assets * 0.1:
        return "bank"
    if (first(facts, ["PremiumsEarnedNet"], "USD", end) or 0) > assets * 0.03:
        return "insurer"
    return ""


def figures(data, today):
    """One company's row for companies.json without its ticker and name, or
    None if it has no recent US filings in dollars."""
    facts = Facts(data)
    sheets = [r[1] for r in facts.rows("Assets", "USD") if r[1] <= today]
    if not sheets or (today - max(sheets)).days > MAX_AGE:
        return None
    end = max(sheets)
    split = split_since_year_end(facts, end)

    kind = kind_of(facts, end)

    shares = share_count(facts, end)
    debt = fcf = None
    if not kind:
        debt = net_debt(facts, end)
        cash_flow, capex = first(facts, CASH_FLOW, "USD", end), first(facts, CAPEX, "USD", end)
        if cash_flow is not None and capex is not None:
            fcf = cash_flow - abs(capex)

    income = first(facts, INCOME, "USD", end)
    eps = first(facts, EPS, "USD/shares", end, split)
    if eps is not None and income is not None and shares and abs(eps) >= 0.1:
        if not close_to(eps, income / shares, 0.3):
            eps = None  # doesn't fit the profit and the share count

    dividend = first(facts, DIVIDEND, "USD/shares", end, split)
    paid = first(facts, DIVIDENDS_PAID, "USD", end)
    if paid and shares:
        per_share = abs(paid) / shares
        if dividend is None or dividend == 0:
            dividend = per_share
        elif not close_to(dividend, per_share, 0.35):
            dividend = None
    elif dividend is None and not facts.used(DIVIDENDS_PAID, end) and not facts.used(DIVIDEND, end, "USD/shares"):
        dividend = 0

    if shares is None and eps is None and fcf is None:
        return None
    return [end.isoformat(), millions(shares), millions(debt), millions(fcf),
            cents(eps), cents(dividend), kind]


def millions(x):
    if x is None:
        return None
    x /= 1e6
    x = round(x) if abs(x) >= 10000 else round(x, 1) if abs(x) >= 100 else round(x, 3)
    return int(x) if x == int(x) else x


def cents(x):
    return None if x is None else round(x, 3 if abs(x) < 1 else 2)


# ------------------------------------------------------------------- the file

def tickers_by_company(listing):
    """{CIK: [(ticker, name), ...]} for ordinary shares on a US exchange. The
    SEC lists a company's main ticker first."""
    col = {name: i for i, name in enumerate(listing["fields"])}
    out = {}
    for row in listing["data"]:
        ticker = row[col["ticker"]]
        if row[col["exchange"]] in EXCHANGES and ticker and not NOT_ORDINARY.search(ticker):
            out.setdefault(int(row[col["cik"]]), []).append((ticker, tidy(row[col["name"]])))
    return out


def same_kind(ticker, main):
    """Whether a company's other ticker looks like ordinary shares too."""
    return (ticker in CLASSES or re.search(r"-[A-K]$", ticker)
            or (len(ticker) == 5 and ticker[-1] in "ABK" and ticker[:4] == main[:4]))


def tidy(name):
    """APPLE INC. /DE/ -> Apple Inc."""
    name = re.sub(r"\s*[/\\][A-Z .]{2,12}[/\\]?\s*$", "", name).strip()
    if not name.isupper():
        return name
    small = {"INC", "INC.", "CO", "CO.", "LTD", "THE", "AND", "NEW", "OF"}
    words = [w if "&" in w or (len(w) <= 3 and w not in small) else w.capitalize() for w in name.split()]
    return " ".join(w.lower() if i and w in ("Of", "And", "The") else w for i, w in enumerate(words))


def build(listing, facts_zip, today):
    rows, tried = [], 0
    with zipfile.ZipFile(facts_zip) as z:
        names = set(z.namelist())
        for cik, tickers in tickers_by_company(listing).items():
            member = f"CIK{cik:010d}.json"
            if member not in names:
                continue
            tried += 1
            with z.open(member) as f:
                row = figures(json.load(f), today)
            if not row:
                continue
            main = tickers[0][0]
            for ticker, name in tickers:
                if ticker != main and not same_kind(ticker, main):
                    continue
                mine = list(row)
                if ticker in PER_SHARE:
                    n = PER_SHARE[ticker]
                    mine[1] = mine[1] and millions(mine[1] * 1e6 * n)
                    mine[4], mine[5] = (None if v is None else cents(v / n) for v in (mine[4], mine[5]))
                elif ticker != main and not mine[6]:
                    mine[6] = "class"  # another class of shares: the page says to check
                rows.append([ticker, name] + mine)
    rows.sort()
    return rows, tried


def save(rows, today, path=OUT):
    """One company a line, so a night's changes are easy to see in git."""
    lines = ",\n".join(json.dumps(r, ensure_ascii=False, separators=(",", ":")) for r in rows)
    with open(path, "w", encoding="utf-8") as f:
        f.write('{"updated":"%s","columns":%s,"companies":[\n%s\n]}\n'
                % (today.isoformat(), json.dumps(COLUMNS, separators=(",", ":")), lines))


def report(rows, tried):
    """How complete the figures are, for the job's log."""
    print(f"{len(rows)} tickers from {tried} companies with figures")
    for i, column in enumerate(COLUMNS[3:8], 3):
        can = [r for r in rows if not (r[8] in ("bank", "insurer") and column in ("netDebt", "fcf"))]
        have = sum(1 for r in can if r[i] is not None)
        print(f"  {column}: {have} of {len(can)} ({have / max(1, len(can)):.0%})")
    for kind in ("bank", "insurer", "class"):
        print(f"  {kind}: {sum(1 for r in rows if r[8] == kind)}")


def download(url, path, email):
    request = urllib.request.Request(url, headers={"User-Agent": f"company figures script {email}"})
    with urllib.request.urlopen(request, timeout=120) as r, open(path, "wb") as f:
        shutil.copyfileobj(r, f, 1 << 20)


def main():
    email = os.environ.get("SEC_CONTACT_EMAIL", "").strip()
    if not email:
        print("::warning::SEC_CONTACT_EMAIL isn't set, so the company figures weren't refreshed. "
              "The SEC asks scripts to give a contact email.")
        return
    today = dt.datetime.now(dt.timezone.utc).date()
    with tempfile.TemporaryDirectory() as tmp:
        listing, facts_zip = os.path.join(tmp, "tickers.json"), os.path.join(tmp, "facts.zip")
        download(TICKERS_URL, listing, email)
        download(FACTS_URL, facts_zip, email)
        with open(listing) as f:
            rows, tried = build(json.load(f), facts_zip, today)
    report(rows, tried)
    before = 0
    if os.path.exists(OUT):
        with open(OUT, encoding="utf-8") as f:
            before = len(json.load(f)["companies"])
    if len(rows) < max(FEWEST, before * 0.9):
        sys.exit(f"Only {len(rows)} tickers, down from {before}. Something is off, so companies.json is unchanged.")
    save(rows, today)
    print(f"Wrote {os.path.relpath(OUT)}")


if __name__ == "__main__":
    main()
