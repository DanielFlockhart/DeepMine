// Run with DM_TEST_URL pointing at a disposable local dashboard and DM_SMOKE_CODE
// set to its bootstrap code. Without a code this only reads the public guide.
const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const path = require("node:path");
const fs = require("node:fs/promises");

const url = new URL(process.env.DM_TEST_URL || "http://127.0.0.1:8341/");
const code = process.env.DM_SMOKE_CODE;
if (code && url.hostname !== "127.0.0.1")
  throw Error("Use a disposable loopback console");
async function test() {
  const browser = await chromium.launch({
    channel: "chrome",
    headless: true,
    args: ["--enable-unsafe-swiftshader"],
  });
  try {
    const page = await browser.newPage({
      viewport: { width: 1360, height: 880 },
      reducedMotion: "reduce",
      permissions: ["clipboard-write", "clipboard-read"],
    });
    page.setDefaultTimeout(10000);
    const errors = [];
    page.on("pageerror", (e) => {
      console.log(String(e));
      errors.push(String(e));
    });
    const shot = async (file) => {
      if (process.env.DM_GUIDE_SHOTS)
        await page.screenshot({
          path: path.join(process.env.DM_GUIDE_SHOTS, file + ".png"),
        });
    };
    const button = (name) =>
      page.getByRole("button", { name, exact: true }).first();
    const link = (name) =>
      page.getByRole("link", { name, exact: true }).first();
    const docs = page.getByRole("heading", {
      name: "Documentation",
      exact: true,
    });
    const field = page.locator("#response-draft");
    const visible = async (id) => {
      await page.waitForFunction((id) => {
        const el = document.querySelector('[data-topic="' + id + '"]');
        if (!el) return false;
        const y = el.getBoundingClientRect().top;
        return y >= -1 && y < innerHeight * 0.7;
      }, id);
    };
    const checkWidth = async () =>
      assert(
        await page.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth,
        ),
        "Page overflows at " + page.viewportSize().width,
      );
    await page.goto(url.href);
    await link("Competitor documentation").click();
    await docs.waitFor();
    await shot("guide");
    await link("Inputs").click();
    await visible("inputs");
    await page.goBack();
    await visible("start");
    await page.goForward();
    await visible("inputs");
    await shot("inputs");
    await page.getByRole("img", { name: /Recorded Sword view/ }).waitFor();
    const [download] = await Promise.all([
      page.waitForEvent("download"),
      link("Full JSON").click(),
    ]);
    const sample = JSON.parse(await fs.readFile(await download.path(), "utf8"));
    assert.deepEqual(sample, require("./app/observation.json"));
    assert.deepEqual(Object.keys(sample).sort(), [
      "hud",
      "screen",
      "sounds",
      "view",
    ]);
    assert.equal(sample.screen, "play");
    assert.equal(sample.view.length, 19);
    assert.equal(sample.view[9][16], "P");
    assert.equal(sample.hud.hotbar.length, 9);
    assert.equal(
      sample.hud.hotbar[sample.hud.selected - 1].icon,
      "diamond_sword",
    );
    await page.getByText("Inspect the complete observation").click();
    await button("Copy one line").click();
    assert.deepEqual(
      JSON.parse(await page.evaluate(() => navigator.clipboard.readText())),
      sample,
    );
    const search = page.getByLabel("Search documentation");
    await search.fill("strafe");
    await page.locator('.guide-nav a[href="#docs/outputs"]').click();
    await page.waitForFunction(() =>
      document.activeElement?.textContent.startsWith("strafe"),
    );
    await page
      .locator('.guide-nav a[aria-current="location"][href="#docs/outputs"]')
      .waitFor();
    await shot("search-hit");
    await page.reload();
    await visible("outputs");
    await shot("outputs");
    const status = page.locator("#response-status");
    for (const [text, ok] of [
      ["null", false],
      ["{", false],
      ["{}", true],
      ...[
        { tick: 0 },
        { yaw: 1 },
        { pitch: 1 },
        { forward: 0.5 },
        { strafe: -2 },
        { attack: true, use: true },
        { move: [0, 8] },
        { glide: true },
        { slot: 0 },
        { slot: 10 },
        { slot: true },
        { sprint: "true" },
        { unknown: 1 },
        { mouseX: 601 },
        { mouseY: -601 },
        { mouseX: 2.3 },
        { sprint: true, sneak: true },
        { inventory: true, mouseX: 1 },
        { inventory: true, jump: true },
        { swap: true, drop: true },
      ].map((action) => [JSON.stringify(action), false]),
      [
        JSON.stringify({
          mouseX: -600,
          mouseY: 600,
          slot: 9,
          jump: true,
          forward: 1,
          strafe: -1,
        }),
        true,
      ],
      [JSON.stringify({ inventory: true }), true],
    ]) {
      await field.fill(text);
      assert.equal(await field.getAttribute("aria-invalid"), String(!ok), text);
    }
    await button("Try a conflict").click();
    assert.match(await status.textContent(), /Choose attack or use/);
    await button("Neutral").click();
    assert.deepEqual(JSON.parse(await field.inputValue()), {});
    await button("Move forward").click();
    await button("Inventory").click();
    assert.match(await status.textContent(), /Close the inventory/);
    await button("Swap to slot 3").click();
    assert.match(await status.textContent(), /Valid v2 controls/);
    assert.deepEqual(JSON.parse(await field.inputValue()), {
      mouseX: -72,
      mouseY: -18,
      slot: 3,
    });
    await shot("inventory");
    await button("Toggle inventory").click();
    assert.equal(await field.getAttribute("aria-invalid"), "false");
    await button("Play").click();
    await page.reload();
    await visible("outputs");
    for (const width of [320, 390, 760, 820, 950, 1024, 1120, 1440]) {
      await page.setViewportSize({ width, height: 830 });
      await checkWidth();
    }
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto(url.href + "#docs/outputs");
    await page.reload();
    await visible("outputs");
    await shot("mobile-outputs");
    await page.goto(url.href + "#docs/inputs");
    await visible("inputs");
    await shot("mobile-inputs");
    await page.locator(".guide-toggle").click();
    await search.fill("practice environment");
    await search.press("Enter");
    await visible("practice");
    await page.locator(".guide-toggle").click();
    await link("Quick start").click();
    await visible("start");
    await shot("mobile-guide");
    await button("Sign in").click();
    await button("Explore demo").click();
    await button("Documentation").click();
    await page.getByText(/Demo .*Ridgeline Open/).waitFor();
    assert.equal(
      await page.locator(".guide a[href='/api/starter.zip']").count(),
      0,
    );
    await checkWidth();
    await shot("demo-mobile");
    await page.setViewportSize({ width: 1340, height: 900 });
    await shot("demo");
    await button("Exit demo").click();
    await button("Continue").waitFor();
    assert.equal(new URL(page.url()).hash, "");
    console.log(
      "Public documentation, deep links, checker, sample download, copy, mobile navigation and tour passed.",
    );
    if (code) {
      const post = async (endpoint, data) => {
        const r = await page.request.post(
          new URL("/api/" + endpoint, url).href,
          { headers: { "X-DeepMine": "1" }, data },
        );
        assert.equal(r.ok(), true, await r.text());
        return r.json();
      };
      await post("login", {
        name: "GuideAdmin",
        password: "test-only-password",
        invite: code,
      });
      const state = await (
        await page.request.get(new URL("/api/state", url).href)
      ).json();
      const scenarios = state.scenarios.slice(0, 2);
      await post("cups", {
        name: "Short training",
        seconds: 123,
        deadline: 100,
        misses: 3,
        seeds: 1,
        scenarios,
      });
      await post("cups", {
        name: "Long training",
        seconds: 456,
        deadline: 30,
        misses: 7,
        seeds: 2,
        scenarios,
      });
      const invite = await post("invite", {});
      await post("logout", {});
      await link("Competitor documentation").click();
      await button("Sign in for starter ZIP").click();
      await page.getByLabel("Username").fill("Competitor");
      await page.getByLabel("Password").fill("test-only-password");
      await page.getByLabel("Invitation or setup code").fill(invite);
      await button("Continue").click();
      await docs.waitFor();
      assert.equal(new URL(page.url()).hash, "#docs");
      await page
        .getByLabel("Competition", { exact: true })
        .selectOption({ label: "Long training" });
      await page.getByText("456 s", { exact: true }).waitFor();
      await page
        .getByLabel("Competition", { exact: true })
        .selectOption({ label: "Short training" });
      await page.getByText("123 s", { exact: true }).waitFor();
      assert.match(await page.locator(".guide-rules").textContent(), /100 ms/);
      await page.getByText("Scenario rules (2)").click();
      await shot("signed");
      const [zip] = await Promise.all([
        page.waitForEvent("download"),
        link("Download starter ZIP").click(),
      ]);
      await button("Open My agents").click();
      await page.getByLabel("Agent name").fill("Bot");
      await page.getByLabel("Python ZIP").setInputFiles({
        name: "agent.zip",
        mimeType: "application/zip",
        buffer: await fs.readFile(await zip.path()),
      });
      await button("Submit ZIP").click();
      await page.getByText("Submitted", { exact: true }).waitFor();
      assert.equal(
        await page.getByText(/This entry uses the old protocol/).count(),
        0,
      );
      await link("Submission guide").click();
      await visible("upload");
      await button("Training").click();
      await link("Training guide").click();
      await visible("training");
      await page.setViewportSize({ width: 360, height: 800 });
      await checkWidth();
      console.log(
        "Real competitor role, competition limits, starter download and upload, My agents and Training shortcuts passed.",
      );
    }
    assert.deepEqual(errors, []);
  } finally {
    await browser.close();
  }
}
test().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
