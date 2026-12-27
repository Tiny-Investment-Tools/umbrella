# Tiny Investment Tools

The hub for my personal projects: small, free tools for finance geeks. New ones
arrive when they're ready. Plain HTML on purpose.

The home page has a live board (what is running now), every project, what's next
for each, the latest updates and a short About section.

The calculators are one project and live here, in `calculators/`. A project that
runs on its own (a bot, a scheduled job, a data feed), like Guru Trade Alerts or
the Japanese stock screener, has its own repo.

## Add a calculator

1. Make a folder, `calculators/<path>/`. The calculator will be published at
   `/tools/<path>/`. Copy the closest existing one to start from:
   - `page.html`: what goes between the title and the footer. The build adds the
     title, the links to the other calculators, the footer and the preview tags.
   - `app.js`: its maths and what it shows.
   - `app.css` (optional): only what `calculators/shared.css` doesn't cover.
2. Add an entry to a group in `calculators/calculators.json`:
   - `path`: the folder's name. `date`: the day it launched (`YYYY-MM-DD`).
   - `ticker`, `name`, and `short`: the name without "Calculator".
   - `question`: the question it answers, shown under its title.
   - `summary` (one line), `description` (a short paragraph), and `example`: a
     result from its starting numbers, to finish the sentence "For example: ...".
   - `prompt` and `advice`: the starter prompt and the tips, for its notes page.
   - `image` and `image_alt`: see "Preview pictures for X" below.
3. Run `python3 build.py`.

It then shows on the Calculators page, in the strip at the top of every
calculator, on the home page and in the RSS feed, with a "new listing" notice
and a page of notes at `/tools/<path>-about/`.

`calculators/shared.js` holds what they have in common: reading numbers typed as
1.2bn, $62k or 0.2 + 0.75, keeping the inputs in the page address, arrow-key
nudges, the copy buttons and the footnotes. Change it once and every calculator
gets it. The tech stack, costs and `plans` are also shared, at the top of
`calculators.json`; a plan's `for` lists the paths it is about.

Once a calculator is published, don't rename its folder or the ids of its input
boxes. They are in the links people have saved and shared.

## Company figures for the stock calculators

Reverse DCF and Expected Return can fill themselves in for a US company. The
figures come from SEC filings, through `calculators/companies.py`:

- The "Refresh company figures" workflow runs it every morning and commits the
  result as `calculators/companies.json`, one company a line. The site picks it
  up at its next build. Without that file, the calculators leave the box out.
- It needs a repository secret named `SEC_CONTACT_EMAIL` (**Settings → Secrets
  and variables → Actions**): the SEC asks scripts to give a contact email and
  refuses them without one. It goes only to the SEC.
- Cash flow, earnings and dividends are for the last 12 months: the last full
  year, plus this year so far, minus the same part of last year.
- Companies label the same figure in different ways, and some filings have slips
  in them, so figures are checked against each other (debt against the interest
  paid, say). When they don't fit or there's no clear answer, a figure is left
  empty and the visitor is asked to type it in.
- Banks and insurers get no cash flow or debt. Foreign companies that file a
  20-F have no figures, and nor do companies with nothing recent in the SEC's
  data. In December 2026 that included several big utilities, such as Duke
  Energy. They stay in the file as `"none"`, so the page can say so.
- If a run finds far fewer companies than before, it fails and keeps the old file.

To use the box in another calculator, put `<!-- company -->` in its `page.html`
and call `TIT.company` in its `app.js`. Run the tests with
`python3 calculators/test_companies.py`.

## Add a project

1. Copy the last entry in `tools.json` and paste it at the end of the list.
2. Change the fields:
   - `date`: the day it launched (`YYYY-MM-DD`). The home page lists the
     newest first.
   - `slug`: the web address for the tool page, lowercase with dashes,
     e.g. `guru-trade-alerts` becomes `/tools/guru-trade-alerts/`.
     If you ever rename a slug, put the old one in `old_slugs` so old links
     still work.
   - `name`, `summary` (one line), `description` (a short paragraph).
   - `link` and `link_label`: where people get the tool.
   - `code_link` (optional): where the code lives, shown as "Read the code".
   - `plans` (optional): what's next for it. See "Plan what's next" below.
   - `stack`: a list, one item per technology.
   - `build_cost` and `running_cost`: plain text, e.g. `"$4 in API credits"`.
   - `prompt`: the starter prompt people can copy.
   - `advice`: a list, one tip per item.
   - `ticker` (optional): the tool's symbol in the corporate actions feed,
     up to 4 capital letters, e.g. `"GURU"`. Without one, its initials are used.
   - `image` and `image_alt` (optional): the picture for the link preview
     on X, e.g. `"/cards/guru-trade-alerts-senate.png"`, and a sentence describing it.
     Without one, X shows a small card with no picture. See "Preview
     pictures for X" below.
3. Run `python3 build.py`. It tells you in plain words if anything is missing.

The home page list, the live board, the tool page, the RSS feed and a "new
listing" notice in the corporate actions feed all update from that one entry.

## Plan what's next

Each project's `plans` is its roadmap, one sentence per plan. They're in
`tools.json`, or in `calculators/calculators.json` for the calculators:

```json
"plans": [
  {"text": "Add inflation, so you can see the cost in today's money."},
  {"text": "US Senate trades.", "done": "2026-12-15"}
]
```

Open plans show as empty boxes under "What's next" on the home page and on the
tool's own page. When you ship one, add `done` with the date to tick it off, and
announce it (see below). The home page keeps the latest 5 ticked ones.

## The live board

The board at the top of the home page shows real numbers, worked out each time
the site builds:

- The screener's company count and last refresh, from its `data/meta.json`.
- How many new reports Guru Trade Alerts spotted in the last 7 days, from the
  history of its `state.json`. This needs the repo's full git history.
- How many projects and updates have shipped, and how many plans are open.

To add another project that keeps running on its own, write a small function
that returns its latest news and add it to `LIVE` in `build.py`. A project whose
repo isn't checked out is left off the board.

## Announce an update

Updates to any tool (or to the site) are announced as "corporate actions",
the way listed companies announce theirs. They show on the home page (the
latest 5), on the tool's own page, at `/updates/` and in the RSS feed.

Add an entry at the top of `updates.json`, newest first:

- `date`: the day it shipped (`YYYY-MM-DD`).
- `tools`: a list of tool slugs from tools.json, or `["site"]` for the site
  itself. For a calculator, use its path plus `-about`, e.g. `"fee-drag-about"`,
  or `"calculators"` for all of them. One update can cover several tools.
- `action`: what kind of update it is:
  - `dividend`: a new feature.
  - `special-dividend`: a bigger one than usual.
  - `acquisition`: a new source of data.
  - `restatement`: a fix to something that was wrong.
  - `merger`: separate tools become one project.
  - `spin-off`: something moves into its own repo.
  - `name-change`: a rename.
  - `guidance`: a change to the plan.
- `headline`: one short sentence, e.g. `"Company names next to tickers."`
- `text`: one or two sentences on what changed for the people using it.
- `quip` (optional): an "Analyst note" in the deadpan voice of a market
  announcement, e.g. `"Terms were not disclosed. The Senate was not consulted."`

Run `python3 build.py`; it tells you if a slug or action is wrong. New tools
don't need an entry here: their "new listing" notice comes from their own entry.

## Preview pictures for X

When someone posts a link to a tool, X shows a large picture under it. X no
longer prints the page title on it, only the domain in the bottom-left
corner, so the picture itself says what the tool is.

1. Copy one of the cards in `cards/` (e.g. `cards/reverse-dcf.html`) to
   `cards/<name>.html` and change the words. They share `cards/card.css`.
2. Run `node cards/render.js <name>` (needs Playwright and Chromium). It
   saves `cards/<name>.png`, 1200x630 shown at double resolution.
3. Set `image` to `/cards/<name>.png` and write `image_alt` in its entry.

Every PNG in `cards/` is published at `/cards/`. X keeps a copy of a card
for about a week, so if you change a picture after posting, use a new file
name.

## Change the name, About section, X account or domain

Edit `site.json`:

- `name`: e.g. switch to `"Tiny Finance Tools"`.
- `x_handle`: your X username without the @. Once set, a "Follow along on X"
  link appears on every page.
- `base_url`: the site's address. It makes share links and the RSS feed use
  full addresses.
- `github_url`: where "All the code on GitHub" points.
- `about`: the About section on the home page, one item per paragraph. Write
  links as `[words](https://address)`.
- `image` and `image_alt`: the picture X shows under a link to the home
  page, made from `cards/projects.html`.

## Preview and publish

```
python3 build.py
python3 -m http.server -d public 8000
```

Then open http://localhost:8000. Only Python 3 is needed, nothing to install.

## The screener at /tools/japanese-stock-screener

The Japanese stock screener lives in its own repo,
[natural-language-japanese-equities-screener](https://github.com/Tiny-Investment-Tools/natural-language-japanese-equities-screener).
When the site builds, it copies that repo's `web/` page and its public data
files into `/tools/japanese-stock-screener/`. The deploy workflow fetches the repo by itself and
also runs every night at 03:00 Japan time, after the data refresh, so the page
always has the latest numbers. To preview it locally, clone the screener repo
into a folder named `screener` here (it's ignored by git) and build as usual.
For Guru Trade Alerts on the live board, clone `guru-trades` here the same way.

The site is live on GitHub Pages: every push to `main` runs
`.github/workflows/deploy.yml`, which builds and publishes it in about a minute.
To move to another static host later (Netlify, Cloudflare Pages, Vercel), set
the build command to `python3 build.py` and the output folder to `public`.
