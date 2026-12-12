// Render a social preview image: node cards/render.js <name> [<name> ...]
// Reads cards/<name>.html and writes cards/<name>.png at 1200x630 (saved at
// 2x, 2400x1260, so it stays sharp on high-resolution screens). The build
// publishes it at /cards/<name>.png.
// Needs Playwright with Chromium.
const path = require("path");
const { chromium } = require("playwright");

(async () => {
  const names = process.argv.slice(2);
  if (!names.length) { console.error("Usage: node cards/render.js <name> [<name> ...]"); process.exit(1); }
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1200, height: 630 }, deviceScaleFactor: 2 });
  for (const name of names) {
    await page.goto("file://" + path.join(__dirname, name + ".html"));
    const out = path.join(__dirname, name + ".png");
    await page.screenshot({ path: out });
    console.log("Wrote " + out);
  }
  await browser.close();
})();
