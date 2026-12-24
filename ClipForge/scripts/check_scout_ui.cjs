// QA only. Fresh browser profile, localhost only, no personal browser state.
const path = require("node:path");
const assert = require("node:assert/strict");
const folder = path.join(process.env.LOCALAPPDATA, "ClipForge-Sumit", "samples", "phase3", "browser");
const { chromium } = require(path.join(folder, "node_modules", "playwright-core"));
(async () => {
  const browser = await chromium.launch({ channel: "chrome", headless: true });
  try {
    const context = await browser.newContext({ viewport: { width: 1440, height: 960 } });
    const page = await context.newPage();
    await context.grantPermissions(["clipboard-write"], { origin: "http://localhost:3000" });
    const errors = [];
    page.setDefaultTimeout(15000);
    page.on("pageerror", (e) => errors.push(e.message));
    page.on("console", (m) => {
      if (m.type() === "error") errors.push(m.text().slice(0, 150));
    });
    const getText = (t) => page.getByText(t, { exact: true }).first();
    const shot = async (name) => page.screenshot({ path: path.join(folder, name + ".png") });
    await page.goto("http://localhost:3000/", { waitUntil: "networkidle" });
    const input = page.getByPlaceholder("Paste a YouTube video link...");
    await input.fill("https://youtu.be/GsYvgIVEROU");
    await page
      .getByText(/Already processed/)
      .first()
      .waitFor();
    await shot("dashboard");
    await getText("Advanced Settings").click();
    await page.getByLabel("Caption text").selectOption("roman");
    await page.getByLabel("Processing profile").selectOption("quality");
    await page.reload({ waitUntil: "networkidle" });
    await getText("Advanced Settings").click();
    assert.equal(await page.getByLabel("Caption text").inputValue(), "roman");
    assert.equal(await page.getByLabel("Processing profile").inputValue(), "quality");
    await getText("Restore Defaults").click();
    await page.getByLabel("Caption style").selectOption("viral_bold");
    const options = page.getByText("AI intelligence", { exact: false }).first();
    await options.scrollIntoViewIfNeeded();
    await shot("advanced");
    if (process.argv[2] === "generate") {
      await getText("Advanced Settings").click();
      await input.fill("https://www.youtube.com/watch?v=GsYvgIVEROU");
      await page
        .getByText(/Already processed/)
        .first()
        .waitFor();
      await page.getByRole("button", { name: "Generate again", exact: true }).click();
      await page.waitForURL("**/results/*");
      console.log("run", page.url());
      await page.reload({ waitUntil: "networkidle" });
      await shot("progress");
    } else {
      await page.goto("http://localhost:3000/results/" + process.argv[2], { waitUntil: "networkidle" });
    }
    await getText("Download All").waitFor({ timeout: 300000 });
    const video = page.locator("video").first();
    await video.evaluate(async (v) => {
      v.muted = true;
      await v.play();
    });
    await page.waitForFunction(() => document.querySelector("video")?.currentTime > 0.55);
    await video.evaluate((v) => v.pause());
    console.log("video", await video.evaluate((v) => [v.videoWidth, v.videoHeight, v.currentTime]));
    await shot("results");
    await page
      .getByText(/Score details/)
      .first()
      .click();
    await page
      .getByText(/Post text/)
      .first()
      .click();
    await getText("Copy complete metadata").click();
    await getText("Copied to clipboard").waitFor();
    await page.getByLabel("Include text in ZIP").check();
    assert.match(await getText("Download All").getAttribute("href"), /metadata=true/);
    await shot("details");
    await page.setViewportSize({ width: 390, height: 844 });
    await shot("phone");
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    console.log("UI passed. Browser errors", errors);
    assert.deepEqual(errors, []);
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
