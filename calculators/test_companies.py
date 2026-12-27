"""Tests for companies.py, on made-up companies: python3 calculators/test_companies.py"""

import datetime as dt
import json
import os
import tempfile
import unittest
import zipfile

import companies

TODAY = dt.date(2026, 11, 20)
M = 1_000_000


class Filer:
    """A made-up company with a calendar year, reporting the way most do: the
    year so far in each quarterly report, and whole years in the annual one."""

    def __init__(self, form=""):
        self.gaap, self.dei, self.form = {}, {}, form

    def add(self, tag, unit, value, end, start=None, filed=None, dei=False, form=None):
        end_day = dt.date.fromisoformat(end)
        row = {"end": end, "val": value, "filed": filed or (end_day + dt.timedelta(days=35)).isoformat(),
               "form": form or self.form or ("10-K" if end.endswith("12-31") else "10-Q")}
        if start:
            row["start"] = start
        (self.dei if dei else self.gaap).setdefault(tag, {"units": {}})["units"].setdefault(unit, []).append(row)
        return self

    def years(self, tag, unit, last_year, nine_months, same_nine):
        """Last year, this year to September, and the same months last year."""
        self.add(tag, unit, last_year, "2025-12-31", "2025-01-01")
        self.add(tag, unit, same_nine, "2025-09-30", "2025-01-01")
        self.add(tag, unit, nine_months, "2026-09-30", "2026-01-01")
        return self

    def sheet(self, **tags):
        for tag, value in tags.items():
            self.add(tag, "USD", value * M, "2026-09-30")
        return self

    def data(self):
        return {"facts": {"us-gaap": self.gaap, "dei": self.dei}}

    def row(self, today=TODAY):
        got = companies.figures(self.data(), today)
        return got and dict(zip(companies.COLUMNS[2:], got))


def ordinary(**kw):
    f = Filer(**kw).sheet(Assets=5000, CashAndCashEquivalentsAtCarryingValue=300, LongTermDebtNoncurrent=900,
                          LongTermDebtCurrent=100)
    f.years("NetCashProvidedByUsedInOperatingActivities", "USD", 1000 * M, 900 * M, 700 * M)
    f.years("PaymentsToAcquirePropertyPlantAndEquipment", "USD", 200 * M, 180 * M, 150 * M)
    f.years("NetIncomeLoss", "USD", 800 * M, 700 * M, 600 * M)
    f.years("EarningsPerShareDiluted", "USD/shares", 4.0, 3.5, 3.0)
    f.years("CommonStockDividendsPerShareDeclared", "USD/shares", 1.0, 0.9, 0.75)
    f.years("PaymentsOfDividends", "USD", 200 * M, 180 * M, 150 * M)
    f.years("WeightedAverageNumberOfDilutedSharesOutstanding", "shares", 200 * M, 200 * M, 200 * M)
    return f.add("EntityCommonStockSharesOutstanding", "shares", 198 * M, "2026-10-28", dei=True)


class Figures(unittest.TestCase):
    def test_twelve_months_in_the_middle_of_a_year(self):
        self.assertEqual(ordinary().row(), {
            "end": "2026-09-30", "shares": 198, "netDebt": 700, "fcf": 970,  # 1200 - 230
            "eps": 4.5, "dividend": 1.15, "kind": ""})

    def test_whole_year_from_the_annual_report(self):
        got = companies.last_year({(dt.date(2025, 1, 1), dt.date(2025, 12, 31)): 7}, dt.date(2025, 12, 31))
        self.assertEqual(got, 7)

    def test_four_quarters_when_there_is_no_year(self):
        quarters = [("2025-10-01", "2025-12-31"), ("2026-01-01", "2026-03-31"),
                    ("2026-04-01", "2026-06-30"), ("2026-07-01", "2026-09-30")]
        spans = {(companies.day(a), companies.day(b)): i for i, (a, b) in enumerate(quarters, 1)}
        self.assertEqual(companies.last_year(spans, dt.date(2026, 9, 30)), 10)
        del spans[companies.day("2026-01-01"), companies.day("2026-03-31")]
        self.assertIsNone(companies.last_year(spans, dt.date(2026, 9, 30)))

    def test_a_52_week_year_that_ends_on_another_date(self):
        spans = {(companies.day(a), companies.day(b)): v for a, b, v in [
            ("2024-09-29", "2025-09-27", 100), ("2024-09-29", "2025-06-28", 70), ("2025-09-28", "2026-06-27", 90)]}
        self.assertEqual(companies.last_year(spans, dt.date(2026, 6, 27)), 120)

    def test_a_split_since_the_annual_report(self):
        # 2-for-1 this year: last year's nine months are restated, last
        # year's total isn't.
        f = ordinary()
        for tag in ("EarningsPerShareDiluted", "CommonStockDividendsPerShareDeclared"):
            f.gaap[tag]["units"]["USD/shares"] = []
        f.gaap["WeightedAverageNumberOfDilutedSharesOutstanding"]["units"]["shares"] = []
        f.dei["EntityCommonStockSharesOutstanding"]["units"]["shares"] = []
        f.years("EarningsPerShareDiluted", "USD/shares", 4.0, 1.75, 3.0)
        f.years("CommonStockDividendsPerShareDeclared", "USD/shares", 1.0, 0.45, 0.75)
        f.years("WeightedAverageNumberOfDilutedSharesOutstanding", "shares", 200 * M, 400 * M, 200 * M)
        for tag, unit, value in [("EarningsPerShareDiluted", "USD/shares", 1.5),
                                 ("CommonStockDividendsPerShareDeclared", "USD/shares", 0.375),
                                 ("WeightedAverageNumberOfDilutedSharesOutstanding", "shares", 400 * M)]:
            f.add(tag, unit, value, "2025-09-30", "2025-01-01", filed="2026-11-04")
        f.add("EntityCommonStockSharesOutstanding", "shares", 396 * M, "2026-10-28", dei=True)
        got = f.row()
        self.assertEqual((got["shares"], got["eps"], got["dividend"]), (396, 2.25, 0.575))

    def test_earnings_that_do_not_fit_the_profit_are_left_out(self):
        f = ordinary()
        f.gaap["EarningsPerShareDiluted"]["units"]["USD/shares"] = []
        f.years("EarningsPerShareDiluted", "USD/shares", 40, 35, 30)
        self.assertIsNone(f.row()["eps"])

    def test_a_share_count_in_the_wrong_units_is_left_out(self):
        f = ordinary()
        f.gaap["WeightedAverageNumberOfDilutedSharesOutstanding"]["units"]["shares"] = []
        f.years("WeightedAverageNumberOfDilutedSharesOutstanding", "shares", 200, 200, 200)  # "in millions"
        self.assertIsNone(f.row()["shares"])

    def test_two_classes_with_no_total_on_the_front_page(self):
        f = ordinary()
        del f.dei["EntityCommonStockSharesOutstanding"]
        self.assertEqual(f.row()["shares"], 200)

    def test_no_dividend(self):
        f = ordinary()
        del f.gaap["CommonStockDividendsPerShareDeclared"], f.gaap["PaymentsOfDividends"]
        self.assertEqual(f.row()["dividend"], 0)

    def test_a_dividend_known_only_from_the_cash_paid(self):
        f = ordinary()
        del f.gaap["CommonStockDividendsPerShareDeclared"]
        self.assertEqual(f.row()["dividend"], 1.16)  # 230 / 198

    def test_capex_under_another_name_is_not_guessed(self):
        f = ordinary()
        del f.gaap["PaymentsToAcquirePropertyPlantAndEquipment"]
        self.assertIsNone(f.row()["fcf"])

    def test_debt(self):
        def debt(drop=(), **sheet):
            f = ordinary()
            for tag in drop:
                del f.gaap[tag]
            return f.sheet(**sheet).row()["netDebt"]
        both = ("LongTermDebtNoncurrent", "LongTermDebtCurrent")
        self.assertEqual(debt(ShortTermInvestments=250), 450)
        self.assertEqual(debt(CommercialPaper=50), 750)
        self.assertEqual(debt(DebtCurrent=180, CommercialPaper=80), 780)  # already counts the paper
        self.assertEqual(debt(both, LongTermDebt=1000), 700)
        self.assertEqual(debt(both), -300)  # no debt, no interest
        # Interest, but no debt under a name we know: say nothing.
        f = ordinary()
        for tag in both:
            del f.gaap[tag]
        f.years("InterestExpense", "USD", 40 * M, 30 * M, 30 * M)
        self.assertIsNone(f.row()["netDebt"])

    def test_banks_and_insurers(self):
        bank = ordinary().sheet(Deposits=3000).row()
        self.assertEqual((bank["kind"], bank["fcf"], bank["netDebt"], bank["eps"]), ("bank", None, None, 4.5))
        insurer = ordinary().years("PremiumsEarnedNet", "USD", 900 * M, 800 * M, 700 * M).row()
        self.assertEqual((insurer["kind"], insurer["fcf"]), ("insurer", None))
        # A small deposit or insurance arm doesn't make a company one.
        self.assertEqual(ordinary().sheet(Deposits=100).row()["kind"], "")

    def test_foreign_and_silent_companies_are_skipped(self):
        self.assertIsNone(ordinary(form="20-F").row())
        self.assertIsNone(ordinary().row(today=dt.date(2027, 9, 30)))
        self.assertIsNone(companies.figures({"facts": {}}, TODAY))


class File(unittest.TestCase):
    def build(self, listed, **filers):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "facts.zip")
            with zipfile.ZipFile(path, "w") as z:
                for name, f in filers.items():
                    z.writestr(f"CIK{int(name[1:]):010d}.json", json.dumps(f.data()))
            listing = {"fields": ["cik", "name", "ticker", "exchange"], "data": listed}
            rows, tried = companies.build(listing, path, TODAY)
            out = os.path.join(tmp, "companies.json")
            companies.save(rows, TODAY, out)
            with open(out) as f:
                self.assertEqual(json.load(f), {"updated": "2026-11-20", "columns": companies.COLUMNS, "companies": rows})
        return {r[0]: dict(zip(companies.COLUMNS, r)) for r in rows}

    def test_which_tickers_count(self):
        got = self.build([[1, "SOMETHING CORP /DE/", "SOME", "NYSE"], [1, "SOMETHING CORP /DE/", "SOME-PA", "NYSE"],
                          [1, "SOMETHING CORP /DE/", "SOME-B", "NYSE"], [1, "SOMETHING CORP /DE/", "SOMEN", "Nasdaq"],
                          [1, "SOMETHING CORP /DE/", "SOMC", "NYSE"], [2, "Pink Sheet Co", "PINK", "OTC"],
                          [3, "Not In The Zip", "NOPE", "NYSE"]], c1=ordinary(), c2=ordinary())
        self.assertEqual(sorted(got), ["SOME", "SOME-B"])
        self.assertEqual((got["SOME"]["name"], got["SOME"]["kind"], got["SOME-B"]["kind"]), ("Something Corp", "", "class"))

    def test_berkshire_b_shares_are_a_fraction_of_an_a_share(self):
        f = ordinary()
        got = self.build([[1, "Berkshire", "BRK-B", "NYSE"], [1, "Berkshire", "BRK-A", "NYSE"]], c1=f)
        self.assertEqual(got["BRK-B"]["shares"], got["BRK-A"]["shares"] * 1500)
        self.assertEqual((got["BRK-B"]["eps"], got["BRK-A"]["eps"]), (0.003, 4.5))

    def test_names(self):
        for name, want in [("APPLE INC.", "Apple Inc."), ("BANK OF AMERICA CORP /DE/", "Bank of America Corp"),
                           ("Alphabet Inc.", "Alphabet Inc."), ("AT&T INC.", "AT&T Inc."), ("CVS HEALTH Corp", "CVS HEALTH Corp")]:
            self.assertEqual(companies.tidy(name), want)


if __name__ == "__main__":
    unittest.main()
