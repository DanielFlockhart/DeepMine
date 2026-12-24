if (!process.env.DM_SMOKE_CODE)
  throw Error("Supply DM_SMOKE_CODE for an isolated test console");
const { chromium } = require("playwright");
(async () => {
  const b = await chromium.launch({
    channel: "chrome",
    headless: true,
    args: ["--enable-unsafe-swiftshader"],
  });
  try {
    const p = await b.newPage({ viewport: { width: 1250, height: 840 } });
    p.setDefaultTimeout(8000);
    p.on("pageerror", console.log);
    await p.goto("http://127.0.0.1:8341/");
    let click = async (name) =>
      p.getByRole("button", { name, exact: true }).first().click();
    await click("Explore demo");
    await p.waitForTimeout(900);
    await p.locator(".hero canvas").waitFor();
    await click("Watch latest duel");
    await p
      .getByText("Timeline", { exact: true })
      .or(p.locator("input[type=range]"))
      .first()
      .waitFor();
    await click("Scenarios");
    await p.locator(".map canvas").waitFor();
    await p.setViewportSize({ width: 390, height: 844 });
    await p.locator(".map canvas").waitFor();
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
    await p
      .getByLabel("Python ZIP")
      .setInputFiles({
        name: "test.zip",
        mimeType: "application/zip",
        buffer: await starter.body(),
      });
    await click("Replace with ZIP");
    await p.getByText("Agent uploaded", { exact: false }).first().waitFor();
    await p.getByText("Source SHA-256", { exact: false }).first().waitFor();
    await p.setViewportSize({ width: 390, height: 844 });
    if (
      await p.evaluate(() => document.documentElement.scrollWidth > innerWidth)
    )
      throw Error("Upload mobile overflow");
    console.log("browser smoke passed");
  } finally {
    await b.close();
  }
})();
