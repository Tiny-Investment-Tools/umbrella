// Render a social preview image: node cards/render.js <app-name>
// Reads cards/<app-name>.html and writes apps/<app-name>/card.png at 1200x630
// (saved at 2x, 2400x1260, so it stays sharp on high-resolution screens).
// Needs Playwright with Chromium.
const path = require("path");
const { chromium } = require("playwright");

(async () => {
  const name = process.argv[2];
  if (!name) { console.error("Usage: node cards/render.js <app-name>"); process.exit(1); }
  const root = path.resolve(__dirname, "..");
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1200, height: 630 }, deviceScaleFactor: 2 });
  await page.goto("file://" + path.join(root, "cards", name + ".html"));
  const out = path.join(root, "apps", name, "card.png");
  await page.screenshot({ path: out });
  await browser.close();
  console.log("Wrote " + out);
})();
