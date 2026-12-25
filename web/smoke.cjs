if (!process.env.DM_SMOKE_CODE)
  throw Error("Supply DM_SMOKE_CODE for an isolated test console");
const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const { parse } = require("yaml");
const { readFile } = require("node:fs/promises");

async function checkRankings(p) {
  const board = p.locator(".leaderboard");
  const elo = () => board.locator(".elo strong").allTextContents();
  await board.waitFor();
  assert.deepEqual(await elo(), ["1,526", "1,474"]);
  await p.getByRole("button", { name: "Rankings", exact: true }).click();
  await board.locator(".elo-trend").first().waitFor();
  assert.deepEqual(await elo(), ["1,526", "1,474"]);
  assert.deepEqual(await board.locator(".elo > span").allTextContents(), [
    "+15",
    "-15",
  ]);
  assert.deepEqual(await board.locator("td:first-child").allTextContents(), [
    "#1",
    "#2",
  ]);
  assert.equal(await board.locator(".elo-trend").count(), 2);
  await p.getByText("How Elo works").click();
  await p.getByText(/Each agent starts at 1,500/).waitFor();
  await p.setViewportSize({ width: 390, height: 844 });
  assert(
    await board.evaluate(
      (table) => table.scrollWidth <= table.parentElement.clientWidth,
    ),
  );
  await p.setViewportSize({ width: 1250, height: 840 });
  await p.getByRole("button", { name: "Overview", exact: true }).click();
}

async function checkPresets(p) {
  const template = p.getByLabel("Template");
  const { scenarios } = await (
    await p.request.get("http://127.0.0.1:8341/api/tour")
  ).json();
  assert.equal(scenarios.length, 23);
  assert.deepEqual(
    await template.locator("option").allTextContents(),
    scenarios.map((s) => s.name),
  );
  const inventory = p.locator(".inventory");
  await inventory.locator(".mc-player").waitFor();
  for (const scene of scenarios) {
    await template.selectOption({ label: scene.name });
    const gear = Object.values(scene.inventory);
    assert.equal(
      await inventory.locator("button[draggable=true]").count(),
      gear.length,
      scene.name,
    );
    assert.equal(await inventory.locator(".mc-missing").count(), 0, scene.name);
    assert.equal(
      await inventory.locator(".enchanted").count(),
      gear.filter((it) => Object.keys(it.enchantments).length).length,
      scene.name,
    );
    assert.equal(
      await p.getByLabel("ticks", { exact: true }).inputValue(),
      String(scene.ticks),
    );
    for (const flag of ["regen", "mine", "place"])
      assert.equal(
        await p.getByLabel(flag, { exact: true }).isChecked(),
        scene[flag],
      );
  }
  await p.getByRole("button", { name: "Show cave roof" }).click();
  await p.getByRole("button", { name: "Hide cave roof" }).click();
  await template.selectOption({ label: "Crystal" });
  assert.equal(await p.locator(".cave-roof").count(), 0);
  const crystal = scenarios.find((s) => s.name === "Crystal");
  await p.getByText("17 totems", { exact: true }).waitFor();
  await p.getByText("41 / 41 slots filled").waitFor();
  assert.deepEqual(await p.locator(".slot-details li").allTextContents(), [
    "Sharpness V",
    "Sweeping Edge III",
    "Fire Aspect II",
    "Knockback I",
    "Unbreaking III",
    "Mending",
  ]);
  await inventory.locator('[data-slot="legs"]').hover();
  await p
    .getByRole("tooltip", { name: /Blast Protection IV.*Swift Sneak III/ })
    .waitFor();
  await inventory.locator('[data-slot="legs"]').click();
  await p.locator(".slot-details").getByText("Blast Protection IV").waitFor();
  const downloading = p.waitForEvent("download");
  await p.getByRole("button", { name: "Export", exact: true }).click();
  const file = await downloading;
  const yaml = await readFile(await file.path(), "utf8");
  assert.deepEqual(parse(yaml), crystal);
  await template.selectOption({ label: "Sword" });
  await p.getByRole("button", { name: "Edit YAML" }).click();
  await p.getByLabel("Import scenario").setInputFiles({
    name: "crystal.yaml",
    mimeType: "text/yaml",
    buffer: Buffer.from(yaml),
  });
  await p.getByRole("button", { name: "Apply YAML" }).click();
  await p.getByText("17 totems", { exact: true }).waitFor();
  assert.equal(
    await template.locator("option:checked").textContent(),
    "Crystal",
  );
  assert.equal(
    await inventory
      .locator('button[aria-pressed="true"]')
      .getAttribute("data-slot"),
    "0",
  );
  await p.getByRole("button", { name: "Edit YAML" }).click();
  assert.deepEqual(
    parse(await p.getByLabel("Scenario YAML").inputValue()),
    crystal,
  );
  await p.getByRole("button", { name: "Cancel", exact: true }).click();
  await inventory.locator('[data-slot="35"]').click();
  await p.getByRole("button", { name: "Clear slot" }).click();
  await p.getByText("16 totems", { exact: true }).waitFor();
  await p.getByText("40 / 41 slots filled", { exact: true }).waitFor();
  await template.selectOption({ label: "Sword" });
}

async function checkInventory(p) {
  const inventory = p.getByRole("group", { name: "Player inventory" });
  const slot = (id) => inventory.locator(`[data-slot="${id}"]`);
  const equipped = (main, off = "") =>
    inventory
      .locator(
        `canvas.mc-player[data-mainhand="${main}"][data-offhand="${off}"]`,
      )
      .waitFor();
  await equipped("diamond_sword");
  assert.equal(await inventory.getByRole("button").count(), 41);
  const positions = await inventory
    .locator("button")
    .evaluateAll((buttons) =>
      Object.fromEntries(
        buttons.map((b) => [b.dataset.slot, [b.offsetLeft, b.offsetTop]]),
      ),
    );
  const [left, top] = positions[9];
  assert.equal(positions.head[0], left);
  assert(positions.head[1] < positions.feet[1]);
  assert.equal(positions.feet[1], positions.offhand[1]);
  assert(positions.offhand[1] < top);
  assert(positions[27][1] < positions[0][1]);
  for (const start of [9, 18, 27, 0]) {
    for (let i = 0; i < 9; i++) {
      assert.deepEqual(positions[start + i], [
        positions[9 + i][0],
        positions[start][1],
      ]);
    }
  }
  const template = p.getByLabel("Template");
  await template.selectOption({ label: "UHC" });
  await equipped("diamond_sword", "shield");
  const player = inventory.locator("canvas.mc-player");
  const pose = () => player.evaluate((canvas) => canvas.toDataURL());
  await p.mouse.move(0, 0);
  const resting = await pose();
  await slot(0).hover();
  await p.waitForFunction(
    (resting) => document.querySelector(".mc-player").toDataURL() !== resting,
    resting,
  );
  await slot(5).dragTo(slot(0));
  await equipped("cobblestone", "shield");
  await slot(0).dragTo(slot("offhand"));
  await equipped("shield", "cobblestone");
  await p.getByRole("button", { name: "Clear slot" }).click();
  await equipped("shield");
  await template.selectOption({ label: "Trident" });
  await equipped("trident");
  await template.selectOption({ label: "Spear" });
  await equipped("diamond_spear", "shield");
  assert(
    await player.evaluate((c) => {
      const { data } = c.getContext("2d").getImageData(0, 0, c.width, c.height);
      let filled = 0;
      for (let i = 0; i < data.length; i += 4) {
        if (!data[i + 3]) continue;
        const x = (i / 4) % c.width,
          y = Math.floor(i / 4 / c.width);
        if (!x || !y || x === c.width - 1 || y === c.height - 1) return false;
        filled++;
      }
      return filled > c.width * c.height * 0.25;
    }),
  );
  await template.selectOption({ label: "Netherite pot" });
  await equipped("netherite_sword", "totem_of_undying");
  await slot(9).hover();
  await p
    .getByRole("tooltip", {
      name: /Splash Potion of Healing.*Instant Health II/,
    })
    .waitFor();
  await slot(0).click();
  const enchantments = p.getByLabel("Enchantments (JSON)");
  await p.mouse.move(0, 0);
  await p.evaluate(
    () =>
      new Promise((done) =>
        requestAnimationFrame(() => requestAnimationFrame(done)),
      ),
  );
  const enchanted = await pose();
  await enchantments.fill("{}");
  await enchantments.blur();
  await p.waitForFunction(
    (before) => document.querySelector(".mc-player").toDataURL() !== before,
    enchanted,
  );
  await enchantments.fill('{"sharpness":5}');
  await enchantments.blur();
  await p.locator(".slot-details").getByText("Sharpness V").waitFor();
  await slot(0).dragTo(slot(9));
  await equipped("splash_potion", "totem_of_undying");
  assert.equal(await p.getByLabel("Item ID").inputValue(), "netherite_sword");
  assert.equal(await enchantments.inputValue(), '{"sharpness":5}');
  await slot(0).click();
  assert.equal(
    await p.getByLabel("Potion", { exact: true }).inputValue(),
    "strong_healing",
  );
  await slot(1).dragTo(slot(35));
  assert.equal(await p.getByLabel("Count", { exact: true }).inputValue(), "16");
  assert.match(await slot(1).getAttribute("aria-label"), /Empty/);
  await p.getByRole("button", { name: "Clear slot" }).click();
  assert.match(await slot(35).getAttribute("aria-label"), /Empty/);
  await slot(35).click();
  await p.keyboard.press("ArrowDown");
  assert.equal(await slot(8).getAttribute("aria-pressed"), "true");
  await p.keyboard.press("3");
  assert.equal(await p.getByLabel("Item ID").inputValue(), "golden_carrot");
  await p.keyboard.press("Tab");
  assert(
    await p.getByLabel("Item ID").evaluate((e) => document.activeElement === e),
  );
}

(async () => {
  const b = await chromium.launch({
    channel: "chrome",
    headless: true,
    args: ["--enable-unsafe-swiftshader"],
  });
  try {
    const p = await b.newPage({ viewport: { width: 1250, height: 840 } });
    p.setDefaultTimeout(8000);
    const errors = [];
    p.on("pageerror", (e) => errors.push(String(e)));
    await p.goto("http://127.0.0.1:8341/");
    let click = async (name) =>
      p.getByRole("button", { name, exact: true }).first().click();
    await click("Explore demo");
    await p.waitForTimeout(900);
    await p.locator(".hero canvas").waitFor();
    await checkRankings(p);
    await click("Watch latest duel");
    await p
      .getByText("Timeline", { exact: true })
      .or(p.locator("input[type=range]"))
      .first()
      .waitFor();
    await click("Scenarios");
    await p.locator(".map canvas").waitFor();
    await checkPresets(p);
    await checkInventory(p);
    await p.getByLabel("Template").selectOption({ label: "Crystal" });
    await p.setViewportSize({ width: 390, height: 844 });
    await p.locator('.inventory [data-slot="head"]').click();
    await p
      .locator(".slot-details")
      .getByText("Aqua Affinity", { exact: true })
      .waitFor();
    await p.locator(".map canvas").waitFor();
    const hotbar = await p
      .locator(".inventory button")
      .evaluateAll((buttons) =>
        buttons
          .filter((b) => Number(b.dataset.slot) < 9)
          .map((b) => b.offsetTop),
      );
    assert.equal(new Set(hotbar).size, 1);
    if (
      await p.evaluate(() => document.documentElement.scrollWidth > innerWidth)
    )
      throw Error("Mobile overflow");
    await p.setViewportSize({ width: 1250, height: 840 });
    await click("Exit demo");
    for (let [key, value] of Object.entries({
      name: "localadmin",
      password: "testlocal12345",
      invite: process.env.DM_SMOKE_CODE,
    }))
      await p.locator("[name=" + key + "]").fill(value);
    await click("Continue");
    await click("New competition");
    await p.getByLabel("name", { exact: true }).fill("Test cup");
    await click("Create competition");
    await p
      .getByText("Competition created", { exact: false })
      .first()
      .waitFor();
    await click("My agents");
    await p
      .locator("textarea")
      .fill(
        (await p.locator("textarea").inputValue()).replace(
          "<64 hex characters>",
          "a".repeat(64),
        ),
      );
    await click("Submit agent");
    await p.getByText("Agent submitted", { exact: false }).first().waitFor();
    const starter = await p.request.get(
      "http://127.0.0.1:8341/api/starter.zip",
    );
    if (!starter.ok()) throw Error("starter unavailable");
    await p.getByLabel("Agent name").fill("SmokeZIP");
    await p.getByLabel("Version", { exact: true }).fill("1.1");
    await p.getByLabel("Python ZIP").setInputFiles({
      name: "test.zip",
      mimeType: "application/zip",
      buffer: await starter.body(),
    });
    await click("Replace with ZIP");
    await p.getByText("Agent uploaded", { exact: false }).first().waitFor();
    await p.getByText("Source SHA-256", { exact: false }).first().waitFor();
    await click("Rankings");
    await p.getByText(/after their first rated duel/).waitFor();
    assert.equal(await p.locator(".elo strong").innerText(), "1,500");
    assert.equal(
      await p.locator(".leaderboard tbody td").first().innerText(),
      "—",
    );
    await click("My agents");
    await p.setViewportSize({ width: 390, height: 844 });
    if (
      await p.evaluate(() => document.documentElement.scrollWidth > innerWidth)
    )
      throw Error("Upload mobile overflow");
    assert.deepEqual(errors, []);
    console.log("browser smoke passed");
  } finally {
    await b.close();
  }
})();
