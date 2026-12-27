"""Work out the figures the stock calculators can fill in for a US company,
from what it has filed with the SEC, and save them as companies.json.

    SEC_CONTACT_EMAIL=you@example.com python3 calculators/companies.py

Downloads two files the SEC publishes every night: the list of tickers, and
every company's reported figures in one zip (over 1 GB). The SEC asks scripts
to give a contact email and refuses them without one, so this does nothing
until SEC_CONTACT_EMAIL is set. Uses only the Python standard library.

Companies don't all report the same way, and some filings have slips in them.
So figures are checked against each other: earnings per share against profit
and the share count, debt against the interest paid on it, dividends per share
against the cash paid out. Where they don't fit, or there's no clear answer, the
figure is left empty and the page asks the visitor to type it in: a gap is
better than a wrong number.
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
         "PaymentsToAcquireOtherProductiveAssets", "PaymentsToAcquireMachineryAndEquipment",
         "PaymentsForCapitalImprovements", "PaymentsToAcquireOtherPropertyPlantAndEquipment",
         "PaymentsForProceedsFromProductiveAssets"]
DRILLING = ["PaymentsToExploreAndDevelopOilAndGasProperties", "PaymentsToAcquireOilAndGasPropertyAndEquipment",
            "PaymentsToAcquireOilAndGasProperty"]
EPS = ["EarningsPerShareDiluted", "EarningsPerShareBasicAndDiluted",
       "IncomeLossFromContinuingOperationsPerDilutedShare", "EarningsPerShareBasic"]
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
SHORT_INVESTMENTS = ["ShortTermInvestments", "MarketableSecuritiesCurrent", "DebtSecuritiesCurrent",
                     "AvailableForSaleSecuritiesDebtSecuritiesCurrent", "AvailableForSaleSecuritiesCurrent",
                     "DebtSecuritiesHeldToMaturityAmortizedCostAfterAllowanceForCreditLossCurrent",
                     "HeldToMaturitySecuritiesCurrent", "OtherShortTermInvestments"]
# Debt has dozens of names. A total is used if there is one; otherwise the
# parts are added up. Names in one inner list mean the same thing, so only the
# largest of them counts.
LONG_DEBT = ["LongTermDebtNoncurrent", "LongTermDebtAndCapitalLeaseObligations", "LongTermNotesAndLoans"]
LONG_DEBT_PARTS = [
    ["ConvertibleNotesPayableNoncurrent", "ConvertibleDebtNoncurrent", "ConvertibleLongTermNotesPayable"],
    ["SeniorLongTermNotes"], ["LongTermNotesPayable"], ["SecuredLongTermDebt"], ["UnsecuredLongTermDebt"],
    ["LongTermLoansPayable", "LongTermLoansFromBank"], ["LongTermLineOfCredit"], ["OtherLongTermDebtNoncurrent"]]
DUE_DEBT = ["DebtCurrent"]  # everything due within a year
DUE_LONG_DEBT = ["LongTermDebtCurrent", "LongTermDebtAndCapitalLeaseObligationsCurrent"]
DUE_LONG_DEBT_PARTS = [
    ["ConvertibleNotesPayableCurrent", "ConvertibleDebtCurrent"], ["NotesPayableCurrent", "NotesAndLoansPayableCurrent"],
    ["SeniorNotesCurrent"], ["SecuredDebtCurrent"], ["LoansPayableCurrent", "LoansPayableToBankCurrent"],
    ["OtherLongTermDebtCurrent"]]
SHORT_DEBT = ["ShortTermBorrowings"]
SHORT_DEBT_PARTS = [["CommercialPaper"], ["ShortTermBankLoansAndNotesPayable"], ["LinesOfCreditCurrent"],
                    ["OtherShortTermBorrowings"]]
WHOLE_DEBT = ["DebtLongtermAndShorttermCombinedAmount", "DebtAndCapitalLeaseObligations", "NotesAndLoansPayable"]
WHOLE_LONG_DEBT = ["LongTermDebt"]  # with the part due, without short-term borrowing
# Some balance sheets, like a property trust's, don't split debt by when it's due.
UNDATED_DEBT_PARTS = [["NotesPayable"], ["LoansPayable"], ["SecuredDebt"], ["UnsecuredDebt"], ["SeniorNotes"],
                      ["LineOfCredit"], ["ConvertibleNotesPayable", "ConvertibleDebt"], ["CommercialPaper"],
                      ["OtherNotesPayable"]]
CONVERTIBLES = [LONG_DEBT_PARTS[0], DUE_LONG_DEBT_PARTS[0]]  # these can pay next to no interest
DEBT_VALUE = ["LongTermDebtFairValue", "DebtInstrumentFairValue"]
INTEREST = ["InterestExpense", "InterestExpenseNonoperating", "InterestExpenseDebt", "InterestAndDebtExpense",
            "InterestPaidNet", "InterestPaid"]

# Tickers for something other than a company's ordinary shares: preferred
# shares (BAC-PL), warrants (-WT), units (-UN) and rights (-RI).
NOT_ORDINARY = re.compile(r"-(P.?|WT.*|WS.*|UN?|RI?|RT)$")
# A company's other tickers can also be its bonds or preferred shares (SOJC,
# AGNCN), so only take ones that look like a second class of ordinary shares:
# BF-B, or LBRDA next to LBRDK. These pairs don't fit either pattern.
CLASSES = {"GOOG", "GOOGL", "FOX", "FOXA", "NWS", "NWSA", "UA", "UAA", "Z", "ZG", "CENT", "CENTA"}
# A company that moved under a new parent files under a new number, and its
# earlier reports stay under the old one. New CIK: old CIK.
PREDECESSOR = {2115436: 34088}  # Exxon Mobil
KNOWN_KIND = {1067983: "insurer"}  # Berkshire doesn't label its insurance figures
# Berkshire reports per class A share; a B share is one 1,500th of one.
PER_SHARE = {"BRK-B": 1500}

DAY = dt.timedelta(days=1)


# ------------------------------------------------------------ reading figures

class Facts:
    """One company's figures, as the SEC's companyfacts file has them."""

    def __init__(self, data, earlier=None):
        self.gaap = data.get("facts", {}).get("us-gaap", {})
        self.dei = data.get("facts", {}).get("dei", {})
        self.earlier = Facts(earlier) if earlier else None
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
            if self.earlier:
                self.cache[key] = self.earlier.rows(tag, unit) + self.cache[key]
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

    def most(self, tags, end):
        """The largest of tags on the day of the balance sheet, or None."""
        found = [v for v in (self.at([tag], end) for tag in tags) if v is not None]
        return max(found) if found else None

    def parts(self, groups, end):
        """The sum of the largest of each group, or None if there are none."""
        found = [v for v in (self.most(tags, end) for tags in groups) if v is not None]
        return sum(found) if found else None

    def any_like(self, pattern, end, least=0):
        """Whether a figure whose name fits pattern was above least in the
        year or so up to end."""
        return any(end - r[1] < 400 * DAY and abs(r[3]) > least
                   for tag in self.gaap if re.search(pattern, tag)
                   for unit in self.gaap[tag]["units"] for r in self.rows(tag, unit))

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
    for start, close in spans:
        if near(close, end) and near(start, end - 364 * DAY):
            return spans[start, close]
    years = [k for k in spans if 350 <= (k[1] - k[0]).days <= 380 and end - 372 * DAY < k[1] < end]
    for start, close in sorted(years, key=lambda k: k[1], reverse=True):
        so_far = over(spans, close + DAY, end)
        same_part = over(spans, start, start + (end - close) - DAY)
        if so_far is not None and same_part is not None and before:
            return spans[start, close] / before + so_far - same_part
    # Quarters one by one come last: a whole year filed under the dates of
    # its last quarter is a common slip.
    return over(spans, end - 364 * DAY, end) if before == 1 else None


def total(facts, tags, unit, end, before=1):
    """The last 12 months of the first of tags that covers them. Failing that,
    of two tags together, when a company has changed its name for a figure; but
    only if they agree on every recent period that has been reported as both."""
    for tag in tags:
        value = last_year(facts.spans(tag, unit), end, before)
        if value is not None:
            return value
    recent = {tag: {k: v for k, v in facts.spans(tag, unit).items() if k[1] > end - 740 * DAY} for tag in tags}
    for one in tags:
        for other in tags:
            both = recent[one].keys() & recent[other].keys()
            if one != other and both and all(close_to(recent[one][k], recent[other][k], 0.02) for k in both):
                value = last_year({**recent[other], **recent[one]}, end, before)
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
    return a == b or (b != 0 and abs(a / b - 1) <= within)


# ------------------------------------------------------------ the figures

def share_count(facts, end):
    """Shares outstanding: the count on the front page of the latest report,
    or the average diluted count for the latest period if there isn't one
    total there (several classes of shares). Either has to fit the other, or
    fit the profit and the earnings per share."""
    diluted = None
    for tag in DILUTED:
        spans = facts.spans(tag, "shares")
        latest = [k for k in spans if near(k[1], end)]
        if latest:
            diluted = spans[max(latest)]
            break
    fronts = [r for r in facts.rows("EntityCommonStockSharesOutstanding", "shares") if r[1] >= end - 8 * DAY and r[3] > 0]
    front = max(fronts, key=lambda r: (r[1], r[2]))[3] if fronts else None
    income, eps = latest_period(facts, INCOME, "USD", end), latest_period(facts, EPS, "USD/shares", end)
    implied = income / eps if income and eps and abs(eps) >= 0.05 else None
    if front and ((diluted and close_to(front, diluted)) or (implied and close_to(front, implied, 0.35))):
        return front
    if implied:
        # Some filers type the diluted count in thousands or millions.
        for unit in (1, 1e3, 1e6):
            if diluted and close_to(diluted * unit, implied, 0.35):
                return diluted * unit
        return None
    # Nothing to test the only count against, except that it makes sense.
    only = None if front and diluted else front or diluted
    return only if only and size(facts, end) / only < 1000 else None


def size(facts, end):
    """Total assets, under either of its names."""
    return facts.at(["Assets", "LiabilitiesAndStockholdersEquity"], end) or 0


def latest_period(facts, tags, unit, end):
    """A figure for the latest quarter, or whatever period ends with it."""
    for tag in tags:
        spans = facts.spans(tag, unit)
        latest = [k for k in spans if near(k[1], end) and (k[1] - k[0]).days > 60]
        if latest:
            return spans[max(latest)]
    return None


def net_debt(facts, end):
    """What it owes to lenders minus cash and short-term investments."""
    cash = facts.at(CASH_AND_INVESTMENTS, end)
    if cash is None:
        cash = facts.at(CASH, end)
        if cash is not None:
            cash += facts.most(SHORT_INVESTMENTS, end) or 0
    debt = gross_debt(facts, end)
    return None if cash is None or debt is None else debt - cash


def gross_debt(facts, end):
    assets = size(facts, end)
    interest = abs(total(facts, INTEREST, "USD", end) or 0)

    short = facts.at(SHORT_DEBT, end)
    if short is None:
        short = facts.parts(SHORT_DEBT_PARTS, end)
    due = facts.at(DUE_DEBT, end)
    if due is None:
        due = facts.most(DUE_LONG_DEBT, end)
        if due is None:
            due = facts.parts(DUE_LONG_DEBT_PARTS, end)
        if due is not None or short is not None:
            due = (due or 0) + (short or 0)
    long_part = facts.most(LONG_DEBT, end)
    clear = long_part is not None
    if not clear:
        long_part = facts.parts(LONG_DEBT_PARTS, end)
    whole = facts.most(WHOLE_DEBT, end)
    if whole is None and facts.at(WHOLE_LONG_DEBT, end) is not None:
        whole = facts.at(WHOLE_LONG_DEBT, end) + (short or 0)

    if long_part is not None:
        debt = long_part + (due or 0)
        # A total much bigger than the parts means a part has another name.
        if whole is not None and whole > debt * 1.25:
            debt = whole
    elif whole is not None:
        debt, clear = max(whole, due or 0), True
    else:
        debt = max(facts.parts(UNDATED_DEBT_PARTS, end) or 0, due or 0)

    # Does the interest it pays fit that much debt?
    small = 0.002 * assets
    if debt == 0:
        # No debt under any name we know. Believe it only if it also hasn't
        # borrowed, repaid or paid interest lately.
        borrowed = facts.any_like(r"^(Repayments|Proceeds|Repurchase|LongTermDebt|DebtInstrument|LineOfCredit$).*"
                                  r"(Debt|Notes|Borrow|LineOfCredit|LinesOfCredit|CommercialPaper|Loan|Principal)"
                                  r"(?!.*(AvailableForSale|HeldToMaturity|Receivable|Securities))", end, 0.005 * assets)
        return 0 if interest <= small and not borrowed else None
    if interest > 0.11 * debt and interest > small:
        return None  # far too much: there's debt under a name we don't know
    convertible = facts.parts(CONVERTIBLES, end) or 0
    if not clear and interest < 0.015 * (debt - convertible) and debt - convertible > 0.02 * assets:
        return None  # not enough interest to be sure what this is
    if (facts.most(DEBT_VALUE, end) or 0) > debt * 1.35 + 0.02 * assets:
        return None  # it puts a much higher value on its debt than we found
    return debt


def free_cash_flow(facts, end):
    cash_flow = total(facts, CASH_FLOW, "USD", end)
    capex, drilling = total(facts, CAPEX, "USD", end), total(facts, DRILLING, "USD", end)
    if cash_flow is None or (capex is None and drilling is None):
        return None
    capex, drilling = abs(capex or 0), abs(drilling or 0)
    # An oil company's drilling is usually a line of its own.
    return cash_flow - (capex if capex >= drilling else capex + drilling)


def dividend_per_share(facts, end, shares, split, eps):
    """Dividends for the last 12 months. What was declared per share should
    fit what was paid out; if it doesn't, the latest quarter settles it."""
    declared = total(facts, DIVIDEND, "USD/shares", end, split)
    paid = total(facts, DIVIDENDS_PAID, "USD", end)
    if declared is None and paid is None:
        used = facts.used(DIVIDENDS_PAID, end) or facts.used(DIVIDEND, end, "USD/shares")
        return None if used else 0
    each = abs(paid) / shares if paid is not None and shares else None
    if declared is not None and (each is None or close_to(declared, each, 0.3)):
        return declared
    quarter = None
    for tag in DIVIDEND:
        spans = facts.spans(tag, "USD/shares")
        latest = [k for k in spans if near(k[1], end) and 80 <= (k[1] - k[0]).days <= 100]
        if latest:
            quarter = spans[max(latest)] * 4
            break
    for answer in (declared, each):
        if quarter and answer and close_to(answer, quarter, 0.25):
            return answer
    # Cash paid out could be for preferred shares, if it has any, or a payment
    # to a former parent, if it's far more than the company earns.
    if declared is None and each is not None and each <= 2 * abs(eps or 0) and not facts.any_like(r"Preferred.*(Dividend|SharesOutstanding|SharesIssued)|Dividends.*Preferred", end):
        return each
    return None


def kind_of(facts, end):
    """bank or insurer, where cash flow and debt say little, or ""."""
    assets = size(facts, end)
    if (facts.at(["Deposits"], end) or 0) > assets * 0.1:
        return "bank"
    # Not just any insurance arm: GE still has an old one.
    premiums = total(facts, ["PremiumsEarnedNet"], "USD", end) or 0
    claims = facts.at(["LiabilityForClaimsAndClaimsAdjustmentExpense"], end) or 0
    policies = (facts.at(["LiabilityForFuturePolicyBenefits"], end) or 0) + (
        facts.most(["PolicyholderContractDeposits", "PolicyholderAccountBalance"], end) or 0)
    if premiums > assets * 0.03 or claims > assets * 0.08 or policies > assets * 0.35:
        return "insurer"
    return ""


def figures(data, today, earlier=None):
    """One company's row for companies.json without its ticker and name, or
    None if it has no recent US filings in dollars."""
    facts = Facts(data, earlier)
    sheets = [r[1] for tag in ("Assets", "LiabilitiesAndStockholdersEquity") for r in facts.rows(tag, "USD") if r[1] <= today]
    if not sheets or (today - max(sheets)).days > MAX_AGE:
        return None
    end = max(sheets)
    split = split_since_year_end(facts, end)

    kind = KNOWN_KIND.get(data.get("cik")) or kind_of(facts, end)

    shares = share_count(facts, end)
    debt = fcf = None
    if not kind:
        debt, fcf = net_debt(facts, end), free_cash_flow(facts, end)

    income = total(facts, INCOME, "USD", end)
    eps = total(facts, EPS, "USD/shares", end, split)
    if income is not None and shares:
        if eps is None and split == 1:
            eps = income / shares  # some only give it for each class of share
        elif eps is not None and abs(eps) >= 0.1 and not close_to(eps, income / shares, 0.3):
            eps = None  # doesn't fit the profit and the share count
    dividend = dividend_per_share(facts, end, shares, split, eps)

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
            earlier = f"CIK{PREDECESSOR[cik]:010d}.json" if cik in PREDECESSOR else None
            row = figures(json.loads(z.read(member)), today,
                          json.loads(z.read(earlier)) if earlier in names else None)
            # Keep the ones without figures too, so the page can say so instead
            # of offering another company with a similar ticker.
            row = row or [None] * 6 + ["none"]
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


def with_figures(rows):
    return [r for r in rows if r[8] != "none"]


def report(rows, tried):
    """How complete the figures are, for the job's log."""
    print(f"{len(rows)} tickers with figures, from {tried} companies")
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
    filled = with_figures(rows)
    report(filled, tried)
    before = 0
    if os.path.exists(OUT):
        with open(OUT, encoding="utf-8") as f:
            before = len(with_figures(json.load(f)["companies"]))
    if len(filled) < max(FEWEST, before * 0.9):
        sys.exit(f"Only {len(filled)} tickers, down from {before}. Something is off, so companies.json is unchanged.")
    save(rows, today)
    print(f"Wrote {os.path.relpath(OUT)}")


if __name__ == "__main__":
    main()
