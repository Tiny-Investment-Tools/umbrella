"""Build the static site from site.json, tools.json and calculators/ into public/.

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
import subprocess
import sys
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "public")
# The screener lives in its own repo. The deploy workflow checks it out
# here; locally, clone it next to this repo or set SCREENER_DIR.
SCREENER = os.environ.get("SCREENER_DIR") or os.path.join(HERE, "screener")
SCREENER_PATH = "tools/japanese-stock-screener"  # the page lives at /tools/japanese-stock-screener/
SCREENER_DATA = ["screener.json", "fields.json", "meta.json"]
# The calculators are one project and live in this repo. calculators.json
# describes them, shared.js and shared.css are what they have in common, and
# each one's own page is in calculators/<path>/, published at /tools/<path>/.
CALCULATORS = os.path.join(HERE, "calculators")
COMPANIES = os.path.join(CALCULATORS, "companies.json")  # made every night by companies.py
# Guru Trade Alerts has no page to copy, but its history says when the bot last
# spotted a new report, for the live board on the home page. It needs the full
# git history, not a shallow clone.
GURU = os.environ.get("GURU_DIR") or os.path.join(HERE, "guru-trades")
# Link preview pictures for X: cards/<name>.png is published at /cards/<name>.png.
CARDS = os.path.join(HERE, "cards")
REQUIRED = ["date", "slug", "name", "summary", "description", "link", "stack",
            "build_cost", "running_cost", "prompt", "advice"]
CALCULATOR_REQUIRED = ["path", "date", "ticker", "name", "short", "question", "summary",
                       "example", "description", "prompt", "advice"]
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
    "merger": ("Merger", "Separate tools become one project."),
    "spin-off": ("Spin-off", "Part of the site moves out into a repo of its own."),
    "name-change": ("Name change", "Same thing, better name."),
    "guidance": ("Guidance", "A change to the plan."),
}
# Analyst notes for new listings, used in turn.
LISTING_QUIPS = [
    "Issue price $0. The order book was quiet.",
    "Oversubscribed by one founder.",
    "Lock-up period: none. Help yourself.",
    "Opened at $0 and closed at $0. Volatility was contained.",
    "The underwriter was also the founder, the analyst and the intern.",
    "Priced to sell. Sold to everyone. Revenue: nil.",
    "Greenshoe option exercised. Nobody knows what that means.",
]
HOME_NOTICES = 5  # latest notices shown on the home page
HOME_DONE = 5  # latest finished plans shown under "What's next"


def e(s):
    return html.escape(str(s), quote=True)


def nice_date(iso):
    d = dt.date.fromisoformat(iso)
    return f"{d.day} {d.strftime('%b %Y')}"


def when(iso):
    """A date that the visitor's browser turns into "14 hours ago" (see AGO)."""
    return f'<time datetime="{e(iso)}">on {e(nice_date(iso[:10]))}</time>'


AGO = """<script>
document.querySelectorAll("time[datetime]").forEach(function (el) {
  var mins = Math.floor((Date.now() - new Date(el.getAttribute("datetime"))) / 60000);
  if (isNaN(mins) || mins < 0) return;
  var n = mins < 60 ? mins : mins < 2880 ? Math.floor(mins / 60) : Math.floor(mins / 1440);
  var unit = mins < 60 ? "minute" : mins < 2880 ? "hour" : "day";
  el.title = el.textContent;
  el.textContent = n + " " + unit + (n === 1 ? "" : "s") + " ago";
});
</script>"""


def linked(text):
    """Text from site.json with [words](https://address) turned into links."""
    return re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", r'<a href="\2">\1</a>', e(text))


def load():
    with open(os.path.join(HERE, "site.json")) as f:
        site = json.load(f)
    with open(os.path.join(HERE, "tools.json")) as f:
        tools = json.load(f)
    updates = []
    if os.path.exists(os.path.join(HERE, "updates.json")):
        with open(os.path.join(HERE, "updates.json")) as f:
            updates = json.load(f)
    with open(os.path.join(CALCULATORS, "calculators.json")) as f:
        project = json.load(f)
    return site, tools, updates, project


def is_date(text):
    try:
        dt.date.fromisoformat(text)
        return True
    except (TypeError, ValueError):
        return False


def check_plans(label, plans):
    problems = []
    for plan in plans:
        if not isinstance(plan, dict) or not plan.get("text"):
            problems.append(f"{label}: each plan needs a 'text'")
        elif "done" in plan and not is_date(plan["done"]):
            problems.append(f"{label}: a plan's 'done' must be a date like 2026-12-15")
    return problems


def check(tools):
    """Stop the build with a plain message if tools.json has a mistake."""
    problems = []
    slugs = set()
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
        if t.get("date") and not is_date(t["date"]):
            problems.append(f"{label}: date must look like 2026-12-10")
        problems += check_plans(label, t.get("plans", []))
    if problems:
        sys.exit("tools.json has problems:\n  " + "\n  ".join(problems))


def check_calculators(project):
    """Stop the build with a plain message if calculators.json has a mistake."""
    problems = check_plans("plans", project.get("plans", []))
    paths = []
    for c in (c for g in project["groups"] for c in g["calculators"]):
        label = c.get("name") or c.get("path") or "a calculator"
        for key in CALCULATOR_REQUIRED:
            if c.get(key) in ("", [], None):
                problems.append(f"{label}: missing '{key}'")
        if c.get("date") and not is_date(c["date"]):
            problems.append(f"{label}: date must look like 2026-12-12")
        if c.get("path"):
            if c["path"] in paths:
                problems.append(f"{label}: path '{c['path']}' is used twice")
            paths.append(c["path"])
            for name in ("page.html", "app.js"):
                if not os.path.isfile(os.path.join(CALCULATORS, c["path"], name)):
                    problems.append(f"{label}: no calculators/{c['path']}/{name}")
    for plan in project.get("plans", []):
        for path in plan.get("for", []) if isinstance(plan, dict) else []:
            if path not in paths:
                problems.append(f"plans: '{path}' isn't a calculator's path")
    if problems:
        sys.exit("calculators/calculators.json has problems:\n  " + "\n  ".join(problems))


def expand_calculators(site, project):
    """Turn calculators.json into tools like those in tools.json. Returns the
    project itself and its calculators, in page order. Each one's slug is its
    path plus -about: that's its page of notes, next to the calculator."""
    calculators = []
    for group in project["groups"]:
        for c in group["calculators"]:
            path = c["path"]
            calculators.append(dict(
                c, slug=f"{path}-about", link=f"/tools/{path}/", link_label="Open the calculator",
                code_link=f"{site['github_url']}/umbrella/tree/main/calculators/{path}",
                plans=[p for p in project.get("plans", []) if path in p.get("for", [])],
                **{key: project[key] for key in ("stack", "build_cost", "running_cost")}))
    return dict(project, slug="calculators", url="calculators/"), calculators


def home_of(t):
    """Where a tool's page is, from the site root."""
    return t.get("url") or f"tools/{t['slug']}/"


def check_updates(tools, updates):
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
                problems.append(f"{label}: '{slug}' isn't a tool's slug, a calculator's path plus -about, \"calculators\" or \"site\"")
        if u.get("action") and u["action"] not in kinds:
            problems.append(f"{label}: action must be one of {', '.join(kinds)}")
        if not is_date(u.get("date")):
            problems.append(f"{label}: date must look like 2026-12-17")
    if problems:
        sys.exit("updates.json has problems:\n  " + "\n  ".join(problems))


# ------------------------------------------------------------------ templates

def page(site, title, body, depth=0, description="", path="", image="", image_alt="",
         css=(), js=()):
    root = "../" * depth
    full_title = title if title == site["name"] else f"{title} - {site['name']}"
    desc = description or site["tagline"]
    url = (site.get("base_url") or "").rstrip("/")
    og_url = f'<meta property="og:url" content="{e(url + "/" + path)}">\n' if url else ""
    card = social_card(site, image, image_alt or full_title)
    styles = "".join(f'<link rel="stylesheet" href="{e(src)}">\n' for src in css)
    scripts = "".join(f'<script src="{e(src)}"></script>\n' for src in js)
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
{styles}<link rel="alternate" type="application/rss+xml" title="{e(site['name'])}" href="{root}feed.xml">
</head>
<body>
{body}
<footer>
<p><a href="{root}index.html">{e(site['name'])}</a> &middot; <a href="{root}updates/index.html">Corporate actions</a> &middot; <a href="{e(site['github_url'])}">GitHub</a> &middot; {x_link(site)}<a href="{root}feed.xml">RSS feed</a></p>
<p>Every tool here is free. Nothing on this site is investment advice.</p>
</footer>
{scripts}</body>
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
    tags += f'<meta property="og:image" content="{e(src)}">\n'
    size = png_size(os.path.join(OUT, image.lstrip("/")))
    if size:
        tags += (f'<meta property="og:image:width" content="{size[0]}">\n'
                 f'<meta property="og:image:height" content="{size[1]}">\n')
    return tags + f"""<meta property="og:image:alt" content="{e(alt)}">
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


# ---------------------------------------------------------------- live board

def screener_live():
    """What the screener's nightly refresh last did, or None without a checkout."""
    try:
        with open(os.path.join(SCREENER, "data", "meta.json")) as f:
            meta = json.load(f)
    except OSError:
        return None
    return f"{meta['companies']:,} Japanese companies on file, refreshed {when(meta['built_at'])}"


def guru_reports(commit):
    """Every filing and trade report the bot had seen as of a commit."""
    state = json.loads(git(GURU, "show", f"{commit}:state.json"))
    return (set(state.get("house_ptr", [])) | set(state.get("senate_ptr", []))
            | {f"{cik}:{filing}" for cik, filing in state.get("13f", {}).items()})


def git(folder, *args):
    return subprocess.run(["git", "-C", folder, *args], check=True,
                          capture_output=True, text=True).stdout


def guru_live():
    """How many new reports the bot spotted in the last 7 days and when it
    spotted the latest, from the history of state.json. None without a checkout."""
    if not os.path.isdir(os.path.join(GURU, ".git")):
        return None
    log = [line.split() for line in
           git(GURU, "log", "--format=%H %cI", "--", "state.json").splitlines()]
    since = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=7)
    new, latest = set(), None
    for (commit, date), (before, _) in zip(log, log[1:]):
        recent = dt.datetime.fromisoformat(date) >= since
        if latest and not recent:
            break
        found = guru_reports(commit) - guru_reports(before)
        if found and not latest:
            latest = date
        if recent:
            new |= found
    if not latest:
        return None
    if not new:
        return f"Watching for new trade reports, last one spotted {when(latest)}"
    reports = "trade report" if len(new) == 1 else "trade reports"
    return f"{len(new)} new {reports} spotted in the last 7 days, the latest {when(latest)}"


# Tools that keep working on their own, and where their latest news comes from.
LIVE = {
    "japanese-stock-screener-about": screener_live,
    "guru-trade-alerts": guru_live,
}


def live_board(site, tools, projects, updates):
    """The board at the top of the home page: what is running and what's next."""
    rows = []
    for t in reversed(tools):
        news = LIVE[t["slug"]]() if t["slug"] in LIVE else None
        if news:
            rows.append((sym_html(site, t, ""), news))
        elif t["slug"] in LIVE:
            print(f"Left {t['name']} off the live board: no checkout of its repo here")
    since = nice_date(min(t["date"] for t in tools))
    rows.append((sym_html(site, None, ""),
                 f'{len(tools)} tools live and <a href="#updates">{len(updates)} updates</a> '
                 f"shipped since {e(since)}"))
    ahead = sum(1 for t in projects for plan in t.get("plans", []) if "done" not in plan)
    if ahead:
        rows.append(('<span class="sym">NEXT</span>',
                     f'<a href="#next">{ahead} improvement{"" if ahead == 1 else "s"} planned</a>, '
                     "and more tools on the way"))
    lines = "\n".join(f"<tr><td>{sym}</td><td>{text}</td></tr>" for sym, text in rows)
    return f"""<table class="board">
<caption><span class="dot"></span> Live</caption>
{lines}
</table>"""


# ------------------------------------------------------------------- roadmap

def plan_html(plan, prefix=""):
    if "done" in plan:
        return (f'<li class="done">{prefix}{e(plan["text"])} '
                f'<span class="small">Done {e(nice_date(plan["done"]))}.</span></li>')
    return f"<li>{prefix}{e(plan['text'])}</li>"


def plan_label(t, plan, calculators, root):
    """What a plan is for: its project, or the calculators it names."""
    named = [c for c in calculators if c["path"] in plan.get("for", [])]
    links = [f'<a href="{root}tools/{e(c["path"])}/index.html">{e(c["short"])}</a>' for c in named]
    return (" and ".join(links) or f'<a href="{root}{e(home_of(t))}index.html">{e(t["name"])}</a>') + ": "


def whats_next(projects, calculators, follow):
    """The home page's roadmap: open plans first, then the latest finished ones."""
    plans = [(t, plan) for t in reversed(projects) for plan in t.get("plans", [])]
    todo = [x for x in plans if "done" not in x[1]]
    done = sorted((x for x in plans if "done" in x[1]), key=lambda x: x[1]["done"], reverse=True)
    items = "\n".join(plan_html(plan, plan_label(t, plan, calculators, ""))
                      for t, plan in todo + done[:HOME_DONE])
    hear = f"{follow} or <a href=\"feed.xml\">by RSS</a>" if follow else 'Follow <a href="feed.xml">by RSS</a>'
    return f"""<h2 id="next">What's next</h2>
<ul class="plans">
{items}
</ul>
<p class="section-foot">New projects land when they're ready. {hear} to hear first.</p>
"""


# ------------------------------------------------------------ corporate actions

def ticker(site, tool):
    """A tool's symbol in the feed, e.g. GURU; the site's own for "site"."""
    if tool is None:
        return site.get("ticker") or "SITE"
    return tool.get("ticker") or "".join(w[0] for w in tool["name"].split()).upper()


def sym_html(site, tool, root):
    """A tool's symbol, linked to its page; or the site's own for None."""
    if tool is None:
        return f'<span class="sym">{e(ticker(site, None))}</span>'
    return (f'<a class="sym" href="{root}{e(home_of(tool))}index.html" '
            f'title="{e(tool["name"])}">{e(ticker(site, tool))}</a>')


def notices(tools, project, updates):
    """Every corporate action, newest first: each tool's listing (from its own
    entry) and each update (from updates.json, written newest first)."""
    by_slug = {t["slug"]: t for t in tools + [project]}
    out = []
    for i, t in enumerate(tools):
        out.append({"date": t["date"], "tools": [t], "action": "listing",
                    "headline": f"{t['name']} is now listed.",
                    "text": t["summary"],
                    "quip": LISTING_QUIPS[i % len(LISTING_QUIPS)]})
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
    syms = [sym_html(site, t, root) for t in n["tools"]]
    where = "" if here else f"{root}updates/index.html"
    quip = f'\n<p class="quip">Analyst note: {e(n["quip"])}</p>' if n.get("quip") else ""
    return f"""<li class="notice" id="{e(n['id'])}">
<p class="meta"><a class="when" href="{where}#{e(n['id'])}">{e(nice_date(n['date']))}</a> {" ".join(syms)} <span class="act act-{e(n['action'])}" title="{e(gloss)}">{e(label)}</span></p>
<p class="what"><b>{e(n['headline'])}</b> {e(n['text'])}</p>{quip}
</li>"""


def tape(site, tools, notes):
    """A quote-board line: how many notices each symbol has had so far."""
    cells = []
    for t in tools + [None]:
        count = sum(1 for n in notes if t in n["tools"])
        if count:
            cells.append(f'<span class="up">{e(ticker(site, t))}&nbsp;&#9650;{count}</span>')
    return ('<p class="tape"><span class="tape-label">Notices so far:</span> '
            + " ".join(cells) + "</p>")


def updates_section(site, notes):
    """The home page's latest corporate actions."""
    if not notes:
        return ""
    items = "\n".join(notice_html(site, n, "") for n in notes[:HOME_NOTICES])
    count = len(notes)
    return f"""<h2 id="updates">Corporate actions</h2>
<p class="small">The latest updates to every tool, announced the way listed companies announce theirs. Dividends are paid in features.</p>
<ol class="notices">
{items}
</ol>
<p class="section-foot"><a href="updates/index.html">All {count} notices</a>. Dividend yield at a share price of $0: infinite.</p>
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


def project_row(site, t, calculators):
    """A project on the home page. The Calculators row lists each calculator."""
    inside = ""
    if t["slug"] == "calculators":
        inside = "\n<ul class=\"inside\">\n" + "\n".join(
            f'<li><a href="tools/{e(c["path"])}/index.html">{e(c["short"])}</a>: {e(c["question"])}</li>'
            for c in calculators) + "\n</ul>"
    return f"""<tr>
<td class="date">{e(nice_date(t['date']))}</td>
<td><a href="{e(home_of(t))}index.html">{e(t['name'])}</a> <span class="sym">{e(ticker(site, t))}</span><br><span class="small">{e(t['summary'])}</span>{inside}</td>
</tr>"""


def home(site, tools, projects, calculators, notes, updates):
    newest = tools[-1]
    follow = x_link(site, "Follow along on X").replace(" &middot; ", "")

    links = [f'<a href="tools/{e(newest["slug"])}/index.html">Latest tool: {e(newest["name"])}</a>',
             '<a href="calculators/index.html">Calculators</a>',
             '<a href="#next">What\'s next</a>',
             '<a href="#updates">Corporate actions (latest updates)</a>',
             '<a href="#about">About me</a>',
             f'<a href="{e(site["github_url"])}">All the code on GitHub</a>']
    if follow:
        links.append(follow)
    links.append('<a href="feed.xml">Get new projects and updates by RSS</a>')
    link_list = "\n".join(f"<li>{l}</li>" for l in links)

    rows = "\n".join(project_row(site, t, calculators) for t in reversed(projects))
    about = "\n".join(f"<p>{linked(p)}</p>" for p in site["about"])

    body = f"""<header>
<h1>{e(site['name'])}</h1>
<p class="tagline">{e(site['tagline'])}</p>
</header>

{live_board(site, tools, projects, updates)}

<ul class="links">
{link_list}
</ul>

<h2 id="projects">Projects</h2>
<table>
<thead><tr><th class="date">Launched</th><th>Project</th></tr></thead>
<tbody>
{rows}
</tbody>
</table>

{whats_next(projects, calculators, follow)}
{updates_section(site, notes)}
<h2 id="how">What comes with each project</h2>
<p>Every project is free to use, and you can <a href="{e(site['github_url'])}">read the code on GitHub</a>, including this site's. With each one I also share:</p>
<ul>
<li><b>The tech stack</b> I used to build and run it.</li>
<li><b>What it cost</b> to build, and what it costs to keep running.</li>
<li><b>A starter prompt</b> you can paste into an AI coding assistant to build your own version.</li>
<li><b>Advice</b> I picked up while building it.</li>
<li><b>The roadmap</b>, so you know where it is heading.</li>
</ul>

<h2 id="about">About me</h2>
{about}
{AGO}"""
    return page(site, site["name"], body, image=site.get("image", ""),
                image_alt=site.get("image_alt", ""))


def roadmap_html(t, calculators=()):
    """A tool's own plans, open ones first, or nothing if it has none. The
    Calculators page passes its calculators, to say which each plan is for."""
    plans = "\n".join(plan_html(plan, plan_label(t, plan, calculators, "../") if calculators else "")
                      for plan in
                      sorted(t.get("plans", []), key=lambda plan: "done" in plan))
    return f"""<h2 id="roadmap">Roadmap</h2>
<ul class="plans">
{plans}
</ul>

""" if plans else ""


def tool_page(site, tools, i, notes, project=None):
    """The page of notes about tools[i]. `project` is the one it is part of."""
    t = tools[i]
    mine = [n for n in notes if t in n["tools"]]
    actions = "\n".join(notice_html(site, n, "../../") for n in mine)
    prev_t = tools[i - 1] if i > 0 else None
    next_t = tools[i + 1] if i + 1 < len(tools) else None
    stack = "\n".join(f"<li>{e(s)}</li>" for s in t["stack"])
    advice = "\n".join(f"<li>{e(a)}</li>" for a in t["advice"])
    link_label = t.get("link_label") or "Get the tool"
    code_line = (f'<p><a href="{e(t["code_link"])}">Read the code on GitHub</a></p>\n'
                 if t.get("code_link") else "")

    handle = (site.get("x_handle") or "").lstrip("@")
    tweet = f"{t['name']}{f' by @{handle}' if handle else ''}: {t['summary']} Free to use."
    share_params = {"text": tweet}
    if site.get("base_url"):
        share_params["url"] = site["base_url"].rstrip("/") + f"/tools/{t['slug']}/"
    share = "https://x.com/intent/tweet?" + urllib.parse.urlencode(share_params)

    nav = []
    if prev_t:
        nav.append(f'<a href="../{e(prev_t["slug"])}/index.html">&larr; {e(prev_t["name"])}</a>')
    nav.append(f'<a href="../../{e(home_of(project))}index.html">All {e(project["name"].lower())}</a>' if project
               else '<a href="../../index.html#projects">All projects</a>')
    if next_t:
        nav.append(f'<a href="../{e(next_t["slug"])}/index.html">{e(next_t["name"])} &rarr;</a>')

    inside = (f'<a href="../../{e(home_of(project))}index.html">{e(project["name"])}</a> &rsaquo; '
              if project else "")
    body = f"""<p class="crumbs"><a href="../../index.html">{e(site['name'])}</a> &rsaquo; {inside}{e(t['name'])}</p>
<header>
<h1>{e(t['name'])}</h1>
<p class="small">Launched {e(nice_date(t['date']))}</p>
</header>

<p class="tagline">{e(t['summary'])}</p>
<p>{e(t['description'])}</p>
<p class="cta"><a href="{e(t['link'])}">{e(link_label)}</a> (free)</p>
{code_line}
{roadmap_html(t)}<h2>Corporate actions</h2>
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


# --------------------------------------------------------------- calculators

def calculators_page(site, project, calculators, notes):
    """/calculators/: every calculator, grouped by what it helps with."""
    by_path = {c["path"]: c for c in calculators}
    groups = []
    for group in project["groups"]:
        items = "\n".join(f"""<li>
<p><a class="open" href="../tools/{e(c['path'])}/index.html">{e(c['name'])}</a> <span class="sym">{e(c['ticker'])}</span></p>
<p class="ask">{e(c['question'])}</p>
<p class="small">For example: {e(c['example'])} <a href="../{e(home_of(by_path[c['path']]))}index.html">How it was built</a>.</p>
</li>""" for c in group["calculators"])
        groups.append(f"""<h2>{e(group['title'])}</h2>
<ul class="shelf">
{items}
</ul>""")
    mine = [n for n in notes if any(t is project or t in calculators for t in n["tools"])]
    actions = "\n".join(notice_html(site, n, "../") for n in mine[:HOME_NOTICES])
    stack = "\n".join(f"<li>{e(x)}</li>" for x in project["stack"])
    body = f"""<p class="crumbs"><a href="../index.html">{e(site['name'])}</a> &rsaquo; {e(project['name'])}</p>
<header>
<h1>{e(project['name'])}</h1>
<p class="tagline">{e(project['tagline'])}</p>
</header>

<p>{e(project['description'])}</p>

{chr(10).join(groups)}

{roadmap_html(project, calculators)}<h2>Corporate actions</h2>
<p class="small">The latest updates to the calculators, newest first. <a href="../updates/index.html">All notices</a>.</p>
<ol class="notices">
{actions}
</ol>

<h2>How they're built</h2>
<ul>
{stack}
</ul>
<table class="cost">
<tr><th>To build</th><td>{e(project['build_cost'])}</td></tr>
<tr><th>To run</th><td>{e(project['running_cost'])}</td></tr>
</table>
<p><a href="{e(site['github_url'])}/umbrella/tree/main/calculators">Read the code on GitHub</a>. Each calculator also has a page with the prompt that builds it and what I learned making it.</p>"""
    return page(site, project["name"], body, depth=1, description=project["summary"],
                path="calculators/", image=project.get("image", ""),
                image_alt=project.get("image_alt", ""))


def calculator_page(site, project, calculators, t):
    """/tools/<path>/: the calculator itself, around its own page.html."""
    folder = os.path.join(CALCULATORS, t["path"])
    with open(os.path.join(folder, "page.html")) as f:
        content = f.read().strip().replace("<!-- company -->\n", company_box())
    tabs = " ".join(
        f'<b aria-current="page">{e(c["short"])}</b>' if c is t
        else f'<a href="../{e(c["path"])}/index.html">{e(c["short"])}</a>' for c in calculators)
    body = f"""<p class="crumbs"><a href="../../index.html">{e(site['name'])}</a> &rsaquo; <a href="../../calculators/index.html">{e(project['name'])}</a> &rsaquo; {e(t['short'])}</p>
<nav class="calcs" aria-label="{e(project['name'])}">{tabs}</nav>
<header>
<h1>{e(t['name'])}</h1>
<p class="tagline">{e(t['question'])}</p>
</header>

{content}

<p class="nav"><a href="../{e(t['slug'])}/index.html">About this tool: stack, cost and starter prompt</a> &middot; <a href="../../calculators/index.html">All calculators</a></p>
<p id="found" class="small" hidden></p>"""
    css, js = ["../../calculators/" + versioned("shared.css")], ["../../calculators/" + versioned("shared.js")]
    if os.path.isfile(os.path.join(folder, "app.css")):
        css.append(versioned("app.css", t["path"]))
    js.append(versioned("app.js", t["path"]))
    return page(site, t["name"], body, depth=2, description=t["summary"],
                path=f"tools/{t['path']}/", image=t.get("image", ""),
                image_alt=t.get("image_alt", ""), css=css, js=js)


def company_box():
    """The box that fills a calculator in from a company's SEC filings, for a
    page.html that asks for it. Nothing until companies.py has made its file."""
    if not os.path.isfile(COMPANIES):
        return ""
    return f"""<div class="company" data-src="../../calculators/{versioned("companies.json")}">
<p><label for="co">Fill in a US company:</label> <input id="co" type="text" placeholder="AAPL or Apple" autocapitalize="off" spellcheck="false"> <span class="small">then press Enter or pick one</span></p>
<p id="co-picks" class="small"></p>
<p id="co-said" class="small" role="status"></p>
</div>
"""


def versioned(name, folder=""):
    """app.js?v=<hash of the file>, so browsers fetch it again when it changes."""
    with open(os.path.join(CALCULATORS, folder, name), "rb") as f:
        return f"{name}?v={hashlib.sha256(f.read()).hexdigest()[:10]}"


def write_calculators(site, project, calculators, notes):
    write("calculators/index.html", calculators_page(site, project, calculators, notes))
    for name in ("shared.js", "shared.css", "companies.json"):
        if not os.path.isfile(os.path.join(CALCULATORS, name)):
            print("Left the company box off the stock calculators: no calculators/companies.json yet")
            continue
        shutil.copy(os.path.join(CALCULATORS, name), os.path.join(OUT, "calculators", name))
    for i, t in enumerate(calculators):
        write(f"tools/{t['slug']}/index.html", tool_page(site, calculators, i, notes, project))
        write(f"tools/{t['path']}/index.html", calculator_page(site, project, calculators, t))
        for name in ("app.js", "app.css"):
            src = os.path.join(CALCULATORS, t["path"], name)
            if os.path.isfile(src):
                shutil.copy(src, os.path.join(OUT, "tools", t["path"], name))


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
<title>New {'calculator' if 'path' in t else 'project'}: {e(t['name'])}</title>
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
    site, tools, updates, project = load()
    check(tools)
    check_calculators(project)
    project, calculators = expand_calculators(site, project)
    # Oldest first; launched on the same day, in the order they're written.
    projects = sorted(tools + [project], key=lambda t: t["date"])
    everything = sorted(tools + calculators, key=lambda t: t["date"])
    tools.sort(key=lambda t: t["date"])
    check_updates(everything + [project], updates)
    notes = notices(everything, project, updates)
    shutil.rmtree(OUT, ignore_errors=True)
    os.makedirs(OUT)
    shutil.copy(os.path.join(HERE, "style.css"), os.path.join(OUT, "style.css"))
    copy_cards()  # first, so the pages can read each picture's size
    write("index.html", home(site, everything, projects, calculators, notes, updates))
    write("updates/index.html", updates_page(site, everything + [project], notes))
    for i, t in enumerate(tools):
        write(f"tools/{t['slug']}/index.html", tool_page(site, tools, i, notes))
        for old in t.get("old_slugs", []):
            write(f"tools/{old}/index.html", redirect(site, t))
    write_calculators(site, project, calculators, notes)
    write("feed.xml", feed(site, everything, notes))
    copy_screener()
    for who, img in [("site.json", site.get("image"))] + [(t["name"], t.get("image")) for t in everything + [project]]:
        if img and not os.path.isfile(os.path.join(OUT, img.lstrip("/"))):
            sys.exit(f"{who}: image {img} isn't in the built site. Make it with "
                     "cards/render.js and write its address, e.g. /cards/reverse-dcf.png")
    host = urllib.parse.urlparse(site.get("base_url") or "").hostname
    if host:
        write("CNAME", host + "\n")
    print(f"Built {len(tools)} tools and {len(calculators)} calculators into public/")


if __name__ == "__main__":
    main()
