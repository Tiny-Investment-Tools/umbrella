import re, sys
src = open("samples/insiders.py").read()
exec(src[:src.index("files, stakes, day")])
idx = get("edgar/daily-index/2026/QTR4/form.20261201.idx") or ""
rows = [l for l in idx.splitlines() if re.match(r"4(/A)?\s{3,}", l)]
print("rows", len(rows)); print("\n".join(rows[:2]))
for l in rows[:3]:
    path = re.search(r"(edgar/data/\S+\.txt)\s*$", l).group(1); text = get(path)
    print("==", path, None if text is None else len(text)); t = text or ""
    print(re.findall(r"<ownershipDocument[^>]*>", t)[:2], re.findall(r"<ACCEPTANCE-DATETIME>[^\n]*", t)[:1]); print(t[:900]); i = t.find("nonDerivativeTransaction"); print("...", t[i-20:i+500])
    try: print("parsed:", str(parse(t))[:600])
    except Exception as e: print("error", type(e).__name__, e)
