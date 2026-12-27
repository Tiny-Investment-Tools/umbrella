"""Temporary: a trimmed copy of the SEC's figures, to test companies.py on."""
import json, os, re, sys, zipfile
import companies as c
KEEP = re.compile(r"cash|securit|invest|debt|note|borrow|commercialpaper|loan|^assets|^liabilities|deposit|claims|polic|premium|earningsper|"
                  r"netincome|profitloss|dividend|shares|^payments|interest|lease|credit|stockissued|splitratio|^revenues$|stockholdersequity$", re.I)
email = os.environ["SEC_CONTACT_EMAIL"].strip()
c.download(c.TICKERS_URL, "tickers.json", email); c.download(c.FACTS_URL, "facts.zip", email)
listing = json.load(open("tickers.json")); col = {n: i for i, n in enumerate(listing["fields"])}
want = {int(r[col["cik"]]) for r in listing["data"] if r[col["exchange"]] in c.EXCHANGES} | {34088}
os.makedirs("out", exist_ok=True); os.replace("tickers.json", "out/tickers.json")
with zipfile.ZipFile("facts.zip") as z, zipfile.ZipFile("out/trimmed.zip", "w", zipfile.ZIP_DEFLATED, compresslevel=9) as o:
    names = set(z.namelist())
    for cik in sorted(want):
        m = f"CIK{cik:010d}.json"
        if m not in names: continue
        d = json.load(z.open(m)); out = {"entityName": d.get("entityName"), "facts": {}}
        for tax, tags in d.get("facts", {}).items():
            if tax not in ("us-gaap", "dei"): continue
            for tag, x in tags.items():
                if tax == "us-gaap" and not KEEP.search(tag): continue
                for unit, rows in x["units"].items():
                    rs = [{k: r[k] for k in ("start", "end", "val", "form", "filed") if k in r} for r in rows if r["end"] >= "2025-01-01" or (r.get("start", "9") >= "2024-06-01")]
                    if rs: out["facts"].setdefault(tax, {}).setdefault(tag, {"units": {}})["units"][unit] = rs
        o.writestr(m, json.dumps(out, separators=(",", ":")))
print(os.path.getsize("out/trimmed.zip") / 1e6, "MB")
