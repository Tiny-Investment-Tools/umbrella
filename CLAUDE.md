# Notes for Claude

This repo is the Tiny Investment Tools (TIT) site: the home page, a page per
tool, the RSS feed and the X preview cards. The calculators live here too, in
`calculators/`.

## Where a project's code goes

- **A calculator** (a page that works everything out in the browser, with no
  data to refresh) goes in `calculators/<path>/` in this repo. Follow "Add a
  calculator" in README.md. Work on the calculators as a set: put anything more
  than one of them needs in `calculators/shared.js` or `shared.css`, and when a
  change makes sense for all of them, make it to all of them. The one scheduled
  job here is `calculators/companies.py`, which makes the company figures the
  stock calculators fill in. Never guess a figure there: leave it empty.
- **A project that runs on its own** (a bot, a scheduled job, a data feed, a
  server), like Guru Trade Alerts or the Japanese stock screener, gets its own
  repo in the Tiny-Investment-Tools GitHub organization. If the repo doesn't
  exist yet, ask the user to create it, or create it only if they ask you to.
  Its tools.json entry and X card (`cards/<name>.html` and `.png`) still live
  here. If it has a web page, the page goes in that repo's `web/` folder; see
  how `build.py` copies the screener's.

A calculator's address never changes, and nor do the names of its inputs in the
page address: people have saved and shared links to their own numbers.

## Always a next update

What's next lists only what's still to come, never finished items. When you ship
a planned update, think of a new one for that project and put it in the old
one's place in `plans`, in the same change set. Pick something its users would
want that can be built from the data and tools it already has, and check it
isn't there already.

## Announce every update

When a change to any tool or to the site is something its users would notice
(a feature, a fix, new data), add a notice at the top of `updates.json` as
described in "Announce an update" in README.md, in the same change set if
possible. Keep it truthful, plain and short; the quip can be playful.
