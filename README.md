# Tiny Investment Tools

The home page for the challenge: one free tool for finance geeks, every day until
@jpmorgan hires me, starting 10 Dec 2026. Plain HTML on purpose.

## Add today's tool

1. Copy the last entry in `tools.json` and paste it at the end of the list.
2. Change the fields:
   - `day`: the next number. `date`: that day's date (`YYYY-MM-DD`).
   - `slug`: the web address for the tool page, lowercase with dashes,
     e.g. `guru-trade-alerts` becomes `/tools/guru-trade-alerts/`.
     If you ever rename a slug, put the old one in `old_slugs` so old links
     still work.
   - `name`, `summary` (one line), `description` (a short paragraph).
   - `link` and `link_label`: where people get the tool.
   - `code_link` (optional): where the code lives, shown as "Read the code".
   - `planned_update`: the first update you plan for it, one sentence.
   - `stack`: a list, one item per technology.
   - `build_cost` and `running_cost`: plain text, e.g. `"$4 in API credits"`.
   - `prompt`: the starter prompt people can copy.
   - `advice`: a list, one tip per item.
   - `image` and `image_alt` (optional): a 1200x630 picture for the link
     preview on X, e.g. `"/tools/reverse-dcf/card.png"`, and a sentence
     describing it. Without one, X shows a small card with no picture.
3. Run `python3 build.py`. It tells you in plain words if anything is
   missing or the day and date don't line up.

The home page list, the day counter, the "coming next" row, the tool page
and the RSS feed all update from that one entry.

## Tools that are a web page

If today's tool is a page that runs in the browser, put its files in
`apps/<name>/` (an `index.html` plus any `.js` and `.css`). The build copies
the folder to `/tools/<name>/`, so set the tools.json `link` to
`/tools/<name>/` and give the entry a different `slug`, e.g. `<name>-about`.
The Reverse DCF Calculator in `apps/reverse-dcf/` works this way.

For its X preview picture, write the card as a page in `cards/<name>.html`
and run `node cards/render.js <name>` (needs Playwright and Chromium). It
saves `apps/<name>/card.png`; add the same meta tags to your page's
`index.html` as `apps/reverse-dcf/index.html` has.

## Change the name, X account or domain

Edit `site.json`:

- `name`: e.g. switch to `"Tiny Finance Tools"`.
- `x_handle`: your X username without the @. Once set, a "Follow along on X"
  link appears on every page.
- `base_url`: e.g. `"https://tinyinvestmenttools.com"` once you have the
  domain. It makes share links and the RSS feed use full addresses.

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

The site is live on GitHub Pages: every push to `main` runs
`.github/workflows/deploy.yml`, which builds and publishes it in about a minute.
To move to another static host later (Netlify, Cloudflare Pages, Vercel), set
the build command to `python3 build.py` and the output folder to `public`.
