"""Build the static site from site.json and tools.json into public/.

    python3 build.py

Uses only the Python standard library. Upload the public/ folder to any
static host (Netlify, Cloudflare Pages, GitHub Pages, S3, a plain server).
"""

import datetime as dt
import hashlib
import html
import json
import os
import re
import shutil
import sys
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "public")
# The screener (Day 2) lives in its own repo. The deploy workflow checks it out
# here; locally, clone it next to this repo or set SCREENER_DIR.
SCREENER = os.environ.get("SCREENER_DIR") or os.path.join(HERE, "screener")
SCREENER_PATH = "tools/japanese-stock-screener"  # the page lives at /tools/japanese-stock-screener/
SCREENER_DATA = ["screener.json", "fields.json", "meta.json"]
# Every other tool that is a web page also lives in its own repo. The deploy
# workflow checks each one out into the folder named here, and the build copies
# that repo's web/ folder to /tools/<path>/. Locally, clone the repo into that
# folder (git ignores it). Map: page path under /tools/ -> checkout folder.
APPS = {
    "reverse-dcf": "reverse-dcf-calculator",  # Day 3
    "expected-return": "expected-return-calculator",  # Day 4
    "fee-drag": "fee-drag-calculator",  # Day 5
    "recovery": "drawdown-recovery-calculator",  # Day 6
}
# Link preview pictures for X: cards/<name>.png is published at /cards/<name>.png.
CARDS = os.path.join(HERE, "cards")
REQUIRED = ["day", "date", "slug", "name", "summary", "description", "link",
            "planned_update", "stack", "build_cost", "running_cost", "prompt", "advice"]
UPDATE_REQUIRED = ["date", "tools", "action", "headline", "text"]
# Updates are announced like a company's corporate actions. Each kind of
# update in updates.json gets a market name and a one-line meaning, shown on
# the updates page. New tools are "new listings", made from tools.json.
ACTIONS = {
    "listing": ("New listing", "A new tool goes live. Issue price: $0."),
    "dividend": ("Dividend", "A new feature, paid out to every user."),
    "special-dividend": ("Special dividend", "A bigger new feature than usual."),
    "acquisition": ("Acquisition", "A tool takes on a whole new source of data."),
    "restatement": ("Restatement", "Something was wrong. Now it isn't."),
    "spin-off": ("Spin-off", "Part of the site moves out into a repo of its own."),
    "name-change": ("Name change", "Same thing, better name."),
    "guidance": ("Guidance", "A change to the plan."),
}
# Analyst notes for new listings, picked by day number.
LISTING_QUIPS = [
    "Issue price $0. Still no bid from JPMorgan.",
    "Oversubscribed by one founder.",
    "Lock-up period: none. Help yourself.",
    "Opened at $0 and closed at $0. Volatility was contained.",
    "The underwriter was also the founder, the analyst and the intern.",
    "Priced to sell. Sold to everyone. Revenue: nil.",
    "Greenshoe option exercised. Nobody knows what that means.",
]
HOME_NOTICES = 5  # latest notices shown on the home page


def e(s):
    return html.escape(str(s), quote=True)


def nice_date(iso):
    d = dt.date.fromisoformat(iso)
    return f"{d.day} {d.strftime('%b %Y')}"


def load():
    with open(os.path.join(HERE, "site.json")) as f:
        site = json.load(f)
    with open(os.path.join(HERE, "tools.json")) as f:
        tools = json.load(f)
    updates = []
    if os.path.exists(os.path.join(HERE, "updates.json")):
        with open(os.path.join(HERE, "updates.json")) as f:
            updates = json.load(f)
    return site, tools, updates


def check(site, tools):
    """Stop the build with a plain message if tools.json has a mistake."""
    problems = []
    start = dt.date.fromisoformat(site["start_date"])
    days, slugs = set(), set()
    for i, t in enumerate(tools, 1):
        label = t.get("name") or f"entry {i}"
        for key in REQUIRED:
            if key not in t or t[key] in ("", [], None):
                problems.append(f"{label}: missing '{key}'")
        if "slug" in t:
            if t["slug"] in slugs:
                problems.append(f"{label}: slug '{t['slug']}' is used twice")
            if not t["slug"].replace("-", "").isalnum() or t["slug"] != t["slug"].lower():
                problems.append(f"{label}: slug must be lowercase letters, numbers and dashes")
            slugs.add(t["slug"])
        if "day" in t:
            if t["day"] in days:
                problems.append(f"{label}: day {t['day']} is used twice")
            days.add(t["day"])
        if "day" in t and "date" in t:
            try:
                expected = start + dt.timedelta(days=t["day"] - 1)
                if dt.date.fromisoformat(t["date"]) != expected:
                    problems.append(f"{label}: day {t['day']} should be dated {expected}")
            except ValueError:
                problems.append(f"{label}: date must look like 2026-12-10")
    if problems:
        sys.exit("tools.json has problems:\n  " + "\n  ".join(problems))


def check_updates(site, tools, updates):
    """Stop the build with a plain message if updates.json has a mistake."""
    problems = []
    slugs = {t["slug"] for t in tools} | {"site"}
    kinds = sorted(k for k in ACTIONS if k != "listing")
    for i, u in enumerate(updates, 1):
        label = u.get("headline") or f"update {i}"
        for key in UPDATE_REQUIRED:
            if key not in u or u[key] in ("", [], None):
                problems.append(f"{label}: missing '{key}'")
        for slug in u.get("tools") or []:
            if slug not in slugs:
                problems.append(f"{label}: '{slug}' isn't a tool slug in tools.json (or \"site\")")
        if u.get("action") and u["action"] not in kinds:
            problems.append(f"{label}: action must be one of {', '.join(kinds)}")
        try:
            dt.date.fromisoformat(u.get("date", ""))
        except ValueError:
            problems.append(f"{label}: date must look like 2026-12-17")
    if problems:
        sys.exit("updates.json has problems:\n  " + "\n  ".join(problems))


# ------------------------------------------------------------------ templates

def page(site, title, body, depth=0, description="", path="", image="", image_alt=""):
    root = "../" * depth
    full_title = title if title == site["name"] else f"{title} - {site['name']}"
    desc = description or site["tagline"]
    url = (site.get("base_url") or "").rstrip("/")
    og_url = f'<meta property="og:url" content="{e(url + "/" + path)}">\n' if url else ""
    card = social_card(site, image, image_alt or full_title)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(full_title)}</title>
<meta name="description" content="{e(desc)}">
<meta property="og:title" content="{e(full_title)}">
<meta property="og:description" content="{e(desc)}">
<meta property="og:type" content="website">
{og_url}{card}<link rel="stylesheet" href="{root}style.css">
<link rel="alternate" type="application/rss+xml" title="{e(site['name'])}" href="{root}feed.xml">
</head>
<body>
{body}
<footer>
<p><a href="{root}index.html">{e(site['name'])}</a> &middot; <a href="{root}updates/index.html">Corporate actions</a> &middot; {x_link(site)}<a href="{root}feed.xml">RSS feed</a></p>
<p>Every tool here is free. Nothing on this site is investment advice.</p>
</footer>
</body>
</html>
"""


def social_card(site, image, alt):
    """Meta tags for the link preview on X and other sites. With an image
    (a path like /tools/x/card.png, ideally 1200x630) you get the large card."""
    handle = (site.get("x_handle") or "").lstrip("@")
    tags = f'<meta property="og:site_name" content="{e(site["name"])}">\n'
    if handle:
        tags += f'<meta name="twitter:site" content="@{e(handle)}">\n'
    if not image:
        return tags + '<meta name="twitter:card" content="summary">\n'
    src = (site.get("base_url") or "").rstrip("/") + image
    size = png_size(os.path.join(OUT, image.lstrip("/")))
    if size:
        tags += (f'<meta property="og:image:width" content="{size[0]}">\n'
                 f'<meta property="og:image:height" content="{size[1]}">\n')
    return tags + f"""<meta property="og:image" content="{e(src)}">
<meta property="og:image:alt" content="{e(alt)}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:image" content="{e(src)}">
<meta name="twitter:image:alt" content="{e(alt)}">
"""


def png_size(path):
    """Width and height of a PNG file, or None."""
    try:
        with open(path, "rb") as f:
            head = f.read(24)
    except OSError:
        return None
    if head[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    return int.from_bytes(head[16:20], "big"), int.from_bytes(head[20:24], "big")


def copy_cards():
    """Copy the preview pictures in cards/ to /cards/."""
    if not os.path.isdir(CARDS):
        return
    for name in sorted(os.listdir(CARDS)):
        if name.endswith(".png"):
            os.makedirs(os.path.join(OUT, "cards"), exist_ok=True)
            shutil.copy(os.path.join(CARDS, name), os.path.join(OUT, "cards", name))


def x_link(site, text=None):
    handle = (site.get("x_handle") or "").lstrip("@")
    if not handle:
        return ""
    return f'<a href="https://x.com/{e(handle)}">{e(text or "@" + handle + " on X")}</a> &middot; '


def day_counter(site, shipped):
    start = site["start_date"]
    # Static fallback, then JavaScript updates it to the visitor's today.
    return f"""<p class="counter"><span id="day">Day {shipped}</span></p>
<script>
(function () {{
  var start = new Date("{start}T00:00:00");
  var now = new Date();
  var today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  var day = Math.floor((today - start) / 86400000) + 1;
  var el = document.getElementById("day");
  if (day < 1) el.textContent = "Starts {e(nice_date(start))}";
  else el.textContent = "Day " + day;
}})();
</script>"""


def hired_status(site, shipped):
    if site.get("hired"):
        return '<p class="hired yes">Hired by JPMorgan: <b>Yes!</b> The challenge is complete.</p>'
    # A ready-made post that tags @jpmorgan. Jamie Dimon has no personal X account.
    handle = (site.get("x_handle") or "").lstrip("@")
    who = f"@{handle}" if handle else "Someone"
    text = (f"{who} is shipping a free finance tool every day until @jpmorgan offers a job. "
            f"Day {shipped} and counting. Jamie Dimon, your move.")
    params = {"text": text}
    if site.get("base_url"):
        params["url"] = site["base_url"].rstrip("/") + "/"
    share = "https://x.com/intent/tweet?" + urllib.parse.urlencode(params)
    return f"""<p class="hired">Hired by JPMorgan: <b>Not yet</b></p>
<p class="small">Help me get Jamie Dimon's attention: <a href="{e(share)}">share the challenge on X</a>.</p>"""


def relative_link(link):
    """A site link like /tools/fee-drag/ as a path that also works from a
    local copy of the home page: tools/fee-drag/index.html."""
    if link.startswith("/"):
        link = link[1:]
        if link == "" or link.endswith("/"):
            link += "index.html"
    return link


def calculator_menu(tools):
    """The home page menu of calculators: every tool with a 'question', each
    name joined by a dotted leader to the question it answers."""
    calcs = [t for t in tools if t.get("question")]
    if not calcs:
        return ""
    newest = tools[-1]
    items = []
    for t in calcs:
        name = t["name"].removesuffix(" Calculator")
        new = '<span class="new">new</span>' if t is newest else ""
        items.append(f"""<li><a href="{e(relative_link(t['link']))}"><span class="item">{e(name)}</span>{new}"""
                     f"""<span class="leader" aria-hidden="true"></span><span class="q">{e(t['question'])}</span></a></li>""")
    count = len(calcs)
    words = ["no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten",
             "eleven", "twelve"]
    spelled = words[count] if count < len(words) else str(count)
    return f"""<h2 id="calculators">Calculators</h2>
<p class="small">Pick a question. Every calculator runs in your browser and keeps your numbers in its link, so you can bookmark or share exactly what you ran.</p>
<ol class="menu">
{chr(10).join(items)}
</ol>
<p class="menu-foot">{spelled.capitalize()} {"calculator" if count == 1 else "calculators"}. Expense ratio: 0.00%. Prices may go down as well as up.</p>
"""


# ------------------------------------------------------------ corporate actions

def ticker(site, tool):
    """A tool's symbol in the feed, e.g. GURU; the site's own for "site"."""
    if tool is None:
        return site.get("ticker") or "SITE"
    return tool.get("ticker") or "".join(w[0] for w in tool["name"].split()).upper()


def notices(site, tools, updates):
    """Every corporate action, newest first: each tool's listing (from
    tools.json) and each update (from updates.json, written newest first)."""
    by_slug = {t["slug"]: t for t in tools}
    out = []
    for t in tools:
        out.append({"date": t["date"], "tools": [t], "action": "listing",
                    "headline": f"{t['name']} lists on Day {t['day']}.",
                    "text": t["summary"],
                    "quip": LISTING_QUIPS[(t["day"] - 1) % len(LISTING_QUIPS)]})
    for u in updates:
        out.append(dict(u, tools=[by_slug.get(s) for s in u["tools"]]))
    # Newest date first; on one day, updates come after (so above) the listing.
    out.sort(key=lambda n: (n["date"], n["action"] != "listing"), reverse=True)
    seen = set()
    for n in out:
        base = n["date"] + "-" + "-".join(re.findall(r"[a-z0-9]+", n["headline"].lower())[:6])
        n["id"], k = base, 2
        while n["id"] in seen:
            n["id"], k = f"{base}-{k}", k + 1
        seen.add(n["id"])
    return out


def notice_html(site, n, root, here=False):
    """One notice. `root` leads back to the site root; `here` is True on the
    updates page itself, so its date links to its own anchor."""
    label, gloss = ACTIONS[n["action"]]
    syms = []
    for t in n["tools"]:
        if t is None:
            syms.append(f'<span class="sym">{e(ticker(site, None))}</span>')
        else:
            syms.append(f'<a class="sym" href="{root}tools/{e(t["slug"])}/index.html" '
                        f'title="{e(t["name"])}">{e(ticker(site, t))}</a>')
    where = "" if here else f"{root}updates/index.html"
    quip = f'\n<p class="quip">Analyst note: {e(n["quip"])}</p>' if n.get("quip") else ""
    return f"""<li class="notice" id="{e(n['id'])}">
<p class="meta"><a class="when" href="{where}#{e(n['id'])}">{e(nice_date(n['date']))}</a> {" ".join(syms)} <span class="act act-{e(n['action'])}" title="{e(gloss)}">{e(label)}</span></p>
<p class="what"><b>{e(n['headline'])}</b> {e(n['text'])}</p>{quip}
</li>"""


def tape(site, tools, notes, today=None):
    """A quote-board line: how many notices each symbol had in the last 7 days."""
    today = today or dt.date.today()
    since = today - dt.timedelta(days=6)
    counts = {}
    for n in notes:
        if since <= dt.date.fromisoformat(n["date"]) <= today:
            for t in n["tools"]:
                counts[ticker(site, t)] = counts.get(ticker(site, t), 0) + 1
    cells = []
    for sym in [ticker(site, t) for t in tools] + [ticker(site, None)]:
        c = counts.get(sym, 0)
        cells.append(f'<span class="up">{e(sym)}&nbsp;&#9650;{c}</span>' if c
                     else f'<span class="unch">{e(sym)}&nbsp;unch</span>')
    return (f'<p class="tape"><span class="tape-label">Notices, last 7 days:</span> '
            + " ".join(cells) + "</p>")


def updates_section(site, tools, notes):
    """The home page's latest corporate actions."""
    if not notes:
        return ""
    items = "\n".join(notice_html(site, n, "") for n in notes[:HOME_NOTICES])
    count = len(notes)
    return f"""<h2 id="updates">Corporate actions</h2>
<p class="small">The latest updates to every tool, announced the way listed companies announce theirs. Dividends are paid in features.</p>
{tape(site, tools, notes)}
<ol class="notices">
{items}
</ol>
<p class="menu-foot"><a href="updates/index.html">All {count} notices</a>. Dividend yield at a share price of $0: infinite.</p>
"""


def updates_page(site, tools, notes):
    items = "\n".join(notice_html(site, n, "../", here=True) for n in notes)
    glossary = "\n".join(f"<dt>{e(label)}</dt><dd>{e(gloss)}</dd>"
                          for label, gloss in ACTIONS.values())
    body = f"""<p class="crumbs"><a href="../index.html">{e(site['name'])}</a> &rsaquo; Corporate actions</p>
<header>
<h1>Corporate actions</h1>
<p class="tagline">Every update to every tool, newest first.</p>
</header>
{tape(site, tools, notes)}
<ol class="notices">
{items}
</ol>

<h2 id="glossary">What the notices mean</h2>
<dl class="glossary">
{glossary}
</dl>
<p class="small">Every tool is free, so every dividend is paid on a share price of $0. Get new notices <a href="../feed.xml">by RSS</a>.</p>"""
    return page(site, "Corporate actions", body, depth=1,
                description=f"Every update to every {site['name']} tool, newest first.",
                path="updates/", image=site.get("image", ""), image_alt=site.get("image_alt", ""))


def home(site, tools, notes):
    shipped = len(tools)
    newest = tools[-1] if tools else None
    follow = x_link(site, "Follow along on X")
    follow = follow.replace(" &middot; ", "") if follow else ""

    links = []
    if newest:
        links.append(f'<a href="tools/{e(newest["slug"])}/index.html">Latest tool: {e(newest["name"])}</a>')
    if notes:
        links.append('<a href="#updates">Corporate actions (latest updates)</a>')
    if any(t.get("question") for t in tools):
        links.append('<a href="#calculators">Calculators</a>')
    links.append('<a href="#all-tools">All tools, by day</a>')
    links.append('<a href="#how">How the challenge works</a>')
    if follow:
        links.append(follow)
    links.append('<a href="feed.xml">Get new tools and updates by RSS</a>')
    link_list = "\n".join(f"<li>{l}</li>" for l in links)

    rows = []
    for t in reversed(tools):
        rows.append(f"""<tr>
<td class="num">{t['day']}</td>
<td class="date">{e(nice_date(t['date']))}</td>
<td><a href="tools/{e(t['slug'])}/index.html">{e(t['name'])}</a><br><span class="small">{e(t['summary'])}<br><i>First planned update:</i> {e(t['planned_update'])}</span></td>
</tr>""")
    next_day = shipped + 1
    start = dt.date.fromisoformat(site["start_date"])
    next_date = start + dt.timedelta(days=next_day - 1)
    rows.insert(0, f"""<tr class="next">
<td class="num">{next_day}</td>
<td class="date">{e(nice_date(next_date.isoformat()))}</td>
<td>Coming next.</td>
</tr>""")
    table = "\n".join(rows)

    body = f"""<header>
<h1>{e(site['name'])}</h1>
<p class="tagline">{e(site['tagline'])}</p>
{day_counter(site, shipped)}
{hired_status(site, shipped)}
<p class="small">{shipped} {"tool" if shipped == 1 else "tools"} shipped so far. Started {e(nice_date(site['start_date']))}.</p>
</header>

<ul class="links">
{link_list}
</ul>

{calculator_menu(tools)}
{updates_section(site, tools, notes)}
<h2 id="all-tools">All tools, by day</h2>
<table>
<thead><tr><th class="num">Day</th><th class="date">Date</th><th>Tool</th></tr></thead>
<tbody>
{table}
</tbody>
</table>

<h2 id="how">How the challenge works</h2>
<p>Starting {e(nice_date(site['start_date']))}, I am releasing one small software tool for finance geeks every day {e(site['goal'])}.</p>
<p>Every tool is free. With each one I share:</p>
<ul>
<li><b>The tech stack</b> I used to build and run it.</li>
<li><b>What it cost</b> to build, and what it costs to keep running.</li>
<li><b>A starter prompt</b> you can paste into an AI coding assistant to build your own version.</li>
<li><b>Advice</b> I picked up while building it.</li>
<li><b>The first planned update</b>, so you know where it is heading.</li>
</ul>
<p>{follow + " to see each new tool the day it comes out." if follow else "New tools appear here every day."}</p>"""
    return page(site, site["name"], body, image=site.get("image", ""),
                image_alt=site.get("image_alt", ""))


def tool_page(site, tools, i, notes):
    t = tools[i]
    mine = [n for n in notes if t in n["tools"]]
    actions = "\n".join(notice_html(site, n, "../../") for n in mine)
    prev_t = tools[i - 1] if i > 0 else None
    next_t = tools[i + 1] if i + 1 < len(tools) else None
    stack = "\n".join(f"<li>{e(s)}</li>" for s in t["stack"])
    advice = "\n".join(f"<li>{e(a)}</li>" for a in t["advice"])
    link_label = t.get("link_label") or "Get the tool"
    code_line = (f'<p><a href="{e(t["code_link"])}">Read the code</a> and run your own copy.</p>\n'
                 if t.get("code_link") else "")

    tweet = f"Day {t['day']} of building a tiny finance tool every day {site['goal']}: {t['name']}. {t['summary']}"
    share_params = {"text": tweet}
    if site.get("base_url"):
        share_params["url"] = site["base_url"].rstrip("/") + f"/tools/{t['slug']}/"
    share = "https://x.com/intent/tweet?" + urllib.parse.urlencode(share_params)

    nav = []
    if prev_t:
        nav.append(f'<a href="../{e(prev_t["slug"])}/index.html">&larr; Day {prev_t["day"]}: {e(prev_t["name"])}</a>')
    nav.append('<a href="../../index.html">All tools</a>')
    if next_t:
        nav.append(f'<a href="../{e(next_t["slug"])}/index.html">Day {next_t["day"]}: {e(next_t["name"])} &rarr;</a>')

    body = f"""<p class="crumbs"><a href="../../index.html">{e(site['name'])}</a> &rsaquo; Day {t['day']}</p>
<header>
<h1>{e(t['name'])}</h1>
<p class="small">Day {t['day']} &middot; {e(nice_date(t['date']))}</p>
</header>

<p class="tagline">{e(t['summary'])}</p>
<p>{e(t['description'])}</p>
<p class="cta"><a href="{e(t['link'])}">{e(link_label)}</a> (free)</p>
{code_line}
<h2>First planned update</h2>
<p>{e(t['planned_update'])}</p>

<h2>Corporate actions</h2>
<p class="small">Every update to {e(t['name'])} since it listed, newest first. <a href="../../updates/index.html#glossary">What these mean</a>.</p>
<ol class="notices">
{actions}
</ol>

<h2>Tech stack</h2>
<ul>
{stack}
</ul>

<h2>What it cost</h2>
<table class="cost">
<tr><th>To build</th><td>{e(t['build_cost'])}</td></tr>
<tr><th>To run</th><td>{e(t['running_cost'])}</td></tr>
</table>

<h2>Starter prompt</h2>
<p class="small">Paste this into an AI coding assistant to build your own version.</p>
<pre id="prompt">{e(t['prompt'])}</pre>
<p><button type="button" id="copy">Copy prompt</button></p>
<script>
document.getElementById("copy").addEventListener("click", function () {{
  var btn = this;
  navigator.clipboard.writeText(document.getElementById("prompt").textContent).then(function () {{
    btn.textContent = "Copied";
    setTimeout(function () {{ btn.textContent = "Copy prompt"; }}, 2000);
  }});
}});
</script>

<h2>Advice</h2>
<ul>
{advice}
</ul>

<p><a href="{e(share)}">Share this tool on X</a></p>

<p class="nav">{" &middot; ".join(nav)}</p>"""
    return page(site, t["name"], body, depth=2, description=t["summary"],
                path=f"tools/{t['slug']}/", image=t.get("image", ""),
                image_alt=t.get("image_alt", ""))


def redirect(site, t):
    """A page at a tool's old address that sends visitors to the new one."""
    target = f"../{t['slug']}/index.html"
    base = (site.get("base_url") or "").rstrip("/")
    canonical = f'<link rel="canonical" href="{e(base)}/tools/{e(t["slug"])}/">\n' if base else ""
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>{e(t['name'])}</title>
<meta http-equiv="refresh" content="0; url={e(target)}">
{canonical}</head>
<body>
<p>This page moved to <a href="{e(target)}">{e(t['name'])}</a>.</p>
</body>
</html>
"""


def feed(site, tools, notes):
    base = (site.get("base_url") or "").rstrip("/")
    entries = []
    for t in tools:
        entries.append((t["date"], 0, tool_item(base, t)))
    for n in notes:
        if n["action"] != "listing":
            entries.append((n["date"], 1, update_item(site, base, n)))
    entries.sort(key=lambda x: (x[0], x[1]), reverse=True)
    items = [item for _, _, item in entries]
    return f"""<?xml version="1.0" encoding="utf-8"?>
<rss version="2.0">
<channel>
<title>{e(site['name'])}</title>
<link>{e(base + "/")}</link>
<description>{e(site['tagline'])}</description>
{chr(10).join(items)}
</channel>
</rss>
"""


def rss_date(iso):
    return dt.datetime.fromisoformat(iso + "T12:00:00+00:00").strftime('%a, %d %b %Y %H:%M:%S +0000')


def update_item(site, base, n):
    syms = " ".join(ticker(site, t) for t in n["tools"])
    text = n["text"] + (f" Analyst note: {n['quip']}" if n.get("quip") else "")
    return f"""<item>
<title>{e(syms)} {e(ACTIONS[n['action']][0].lower())}: {e(n['headline'])}</title>
<link>{e(base)}/updates/#{e(n['id'])}</link>
<guid isPermaLink="false">update-{e(n['id'])}</guid>
<pubDate>{rss_date(n['date'])}</pubDate>
<description>{e(text)}</description>
</item>"""


def tool_item(base, t):
    link = f"{base}/tools/{t['slug']}/"
    return f"""<item>
<title>Day {t['day']}: {e(t['name'])}</title>
<link>{e(link)}</link>
<guid isPermaLink="false">{e(t['slug'])}</guid>
<pubDate>{rss_date(t['date'])}</pubDate>
<description>{e(t['summary'])}</description>
</item>"""


def write(path, text):
    full = os.path.join(OUT, path)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "w") as f:
        f.write(text)


def copy_screener():
    """Copy the screener page and its public data to /tools/japanese-stock-screener/."""
    web = os.path.join(SCREENER, "web")
    if not os.path.isdir(web):
        print(f"Skipped /tools/japanese-stock-screener/: no screener checkout at {SCREENER}")
        return
    dest = os.path.join(OUT, SCREENER_PATH)
    if os.path.exists(dest):
        sys.exit(f"A tool page already uses /{SCREENER_PATH}/. Give that tools.json "
                 "entry a different slug, or point its link here instead.")
    shutil.copytree(web, dest)
    os.makedirs(os.path.join(dest, "data"))
    for name in SCREENER_DATA:
        shutil.copy(os.path.join(SCREENER, "data", name), os.path.join(dest, "data", name))
    bust_cache(dest)
    print("Copied the screener to /tools/japanese-stock-screener/")


def copy_apps():
    """Copy each app repo's web/ folder (see APPS) to /tools/<path>/."""
    for name, folder in sorted(APPS.items()):
        src = os.path.join(HERE, folder, "web")
        if not os.path.isdir(src):
            print(f"Skipped /tools/{name}/: no checkout of {folder} with a web/ folder here")
            continue
        dest = os.path.join(OUT, "tools", name)
        if os.path.exists(dest):
            sys.exit(f"{folder} and a tool page both want /tools/{name}/. "
                     "Give the tools.json entry a different slug.")
        shutil.copytree(src, dest)
        bust_cache(dest)
        print(f"Copied {folder}/web to /tools/{name}/")


def bust_cache(dest):
    """Add ?v=<hash> to the page's own .js/.css links, so browsers fetch the
    new files after each change instead of a cached copy."""
    names = sorted(n for n in os.listdir(dest) if n.endswith((".js", ".css")))
    if not names:
        return
    digest = hashlib.sha256()
    for n in names:
        with open(os.path.join(dest, n), "rb") as f:
            digest.update(f.read())
    version = digest.hexdigest()[:10]
    pattern = re.compile(r'(["\'])((?:\./)?(?:' + "|".join(map(re.escape, names)) + r'))\1')
    for n in os.listdir(dest):
        if n.endswith((".js", ".html")):
            path = os.path.join(dest, n)
            with open(path) as f:
                text = f.read()
            with open(path, "w") as f:
                f.write(pattern.sub(lambda m: f"{m[1]}{m[2]}?v={version}{m[1]}", text))


def main():
    site, tools, updates = load()
    check(site, tools)
    check_updates(site, tools, updates)
    tools.sort(key=lambda t: t["day"])
    notes = notices(site, tools, updates)
    shutil.rmtree(OUT, ignore_errors=True)
    os.makedirs(OUT)
    shutil.copy(os.path.join(HERE, "style.css"), os.path.join(OUT, "style.css"))
    copy_cards()  # first, so the pages can read each picture's size
    write("index.html", home(site, tools, notes))
    write("updates/index.html", updates_page(site, tools, notes))
    for i, t in enumerate(tools):
        write(f"tools/{t['slug']}/index.html", tool_page(site, tools, i, notes))
        for old in t.get("old_slugs", []):
            write(f"tools/{old}/index.html", redirect(site, t))
    write("feed.xml", feed(site, tools, notes))
    copy_screener()
    copy_apps()
    for who, img in [("site.json", site.get("image"))] + [(t["name"], t.get("image")) for t in tools]:
        if img and not os.path.isfile(os.path.join(OUT, img.lstrip("/"))):
            sys.exit(f"{who}: image {img} isn't in the built site. Make it with "
                     "cards/render.js and write its address, e.g. /cards/reverse-dcf.png")
    host = urllib.parse.urlparse(site.get("base_url") or "").hostname
    if host:
        write("CNAME", host + "\n")
    print(f"Built {len(tools)} tool page(s) into public/")


if __name__ == "__main__":
    main()
