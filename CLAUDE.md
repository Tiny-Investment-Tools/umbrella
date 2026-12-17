# Notes for Claude

This repo is the Tiny Investment Tools (TIT) site: the home page, a page per
tool, the RSS feed and the X preview cards. It is not where tools live.

## Every app gets its own repo

Every app or tool built for Tiny Investment Tools goes in its own repo in the
Tiny-Investment-Tools GitHub organization, never in this one. That includes
small single-page tools. This repo keeps only the site around them.

For a new tool that is a web page, follow "Tools that are a web page" in
README.md:

- Its page goes in that repo's `web/` folder.
- Add it to `APPS` in `build.py` and give it a checkout step in
  `.github/workflows/deploy.yml`.
- Add its checkout folder to `.gitignore`.
- Point its tools.json `code_link` at the new repo.

If the new repo doesn't exist yet, ask the user to create it, or create it
only if they ask you to.

Its tools.json entry and its X card (`cards/<name>.html` and `.png`) still
live here.

## Announce every update

When a change to any tool or to the site is something its users would notice
(a feature, a fix, new data), add a notice at the top of `updates.json` as
described in "Announce an update" in README.md, in the same change set if
possible. Keep it truthful, plain and short; the quip can be playful.
