import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import fs from "node:fs/promises";
import net from "node:net";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright";

const root = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const tmp = await fs.mkdtemp(path.join(os.tmpdir(), "northline-ui-"));
const release = process.argv.includes("--record");
const baseState = process.env.DESK_STATE || path.join(root, ".state");
const server = net.createServer();
await new Promise((r) => server.listen(0, "127.0.0.1", r));
const port = server.address().port;
await new Promise((r) => server.close(r));
const url = `http://127.0.0.1:${port}`;
let api, browser;
try {
  for (const name of ["demo", "checks", "components"])
    await fs.cp(path.join(baseState, name), path.join(tmp, name), {
      recursive: true,
    });
  api = spawn(
    path.join(root, ".venv/bin/python"),
    ["-m", "desk.cli", "serve", "--port", String(port)],
    { cwd: root, env: { ...process.env, DESK_STATE: tmp }, stdio: "ignore" },
  );
  let ready = false;
  for (let i = 0; i < 100; i++) {
    try {
      ready = (await fetch(url + "/api/v1/health/ready")).ok;
    } catch {}
    if (ready) break;
    await new Promise((r) => setTimeout(r, 100));
  }
  assert.ok(ready, "local API ready");
  browser = await chromium.launch({ headless: true });
  const context = await browser.newContext({
    viewport: { width: 1440, height: 970 },
    reducedMotion: "reduce",
    recordVideo: release
      ? { dir: tmp, size: { width: 1280, height: 860 } }
      : undefined,
  });
  const page = await context.newPage();
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.goto(url);
  await page.locator("svg.chart").waitFor();
  assert.equal(await page.locator("#view").inputValue(), "demo");
  if (release)
    await page.screenshot({ path: path.join(root, "docs/overview.png") });
  async function go(section, title = section) {
    await page
      .locator("nav")
      .getByRole("button", { name: section, exact: true })
      .click();
    await page
      .getByRole("heading", { level: 1, name: title, exact: true })
      .waitFor();
  }
  for (const [name, title] of [
    ["Research lab", "Research lab"],
    ["Portfolio", "Portfolio allocations"],
    ["Order monitor", "Execution monitor"],
    ["Cost analysis", "Cost analysis"],
    ["Financial intelligence", "Financial intelligence"],
    ["Market replay", "Market replay"],
    ["Multi-asset lab", "Multi-asset lab"],
  ])
    await go(name, title);
  for (const tab of ["ETF baskets", "Digital assets", "Prediction markets"]) {
    await page.getByRole("button", { name: tab, exact: true }).click();
    await page.getByRole("heading", { name: tab, exact: true }).waitFor();
  }
  await go("Operations", "Desk operations");
  await page
    .getByRole("button", { name: "fix-protocol-trading-gateway", exact: true })
    .click();
  await page
    .getByRole("heading", { name: "fix-protocol-trading-gateway", exact: true })
    .waitFor();
  await page.locator("#view").selectOption("session");
  await go("Trading terminal");
  const roles = JSON.parse(
    await fs.readFile(path.join(tmp, "roles.json"), "utf8"),
  );
  async function access(role) {
    await page.locator("#auth").click();
    await page.getByLabel("Role token").fill(roles[role]);
    await page.getByRole("button", { name: "Use token" }).click();
  }
  await access("proposer");
  await page
    .getByRole("button", { name: "Create proposal", exact: true })
    .click();
  await page.getByText("Awaiting review", { exact: true }).waitFor();
  await page.getByRole("button", { name: "Approve exact proposal" }).click();
  await page.locator("#alert").filter({ hasText: "FORBIDDEN" }).waitFor();
  await access("approver");
  await page.getByRole("button", { name: "Approve exact proposal" }).click();
  await page.getByText("Approved", { exact: true }).waitFor();
  await access("operator");
  await page.getByRole("button", { name: "Reserve orders" }).click();
  await page.getByText("Consumed", { exact: true }).waitFor();
  await go("Order monitor", "Execution monitor");
  await page.getByRole("button", { name: "Execute next slice" }).click();
  await page.getByText("PARTIALLY_FILLED", { exact: true }).first().waitFor();
  await page.getByRole("button", { name: "Request cancel" }).click();
  await page.getByText("CANCEL_PENDING", { exact: true }).first().waitFor();
  await page.getByRole("button", { name: "Confirm cancel" }).click();
  await page.getByText("CANCELED", { exact: true }).first().waitFor();
  await go("Cost analysis");
  assert.match(await page.locator("main").innerText(), /\$0\.10/);
  await page.setViewportSize({ width: 390, height: 844 });
  await go("Overview", "Desk overview");
  assert.ok(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth + 1,
    ),
    "mobile overflow",
  );
  assert.deepEqual(errors, []);
  const video = page.video();
  await context.close();
  if (release) await video.saveAs(path.join(root, "docs/walkthrough.webm"));
  console.log(
    "Browser checks passed: all workspaces, operator roles, partial fill, cancel, TCA and mobile layout.",
  );
} finally {
  if (browser) await browser.close();
  if (api) {
    api.kill();
    if (api.exitCode === null) await new Promise((r) => api.once("close", r));
  }
  await fs.rm(tmp, { recursive: true, force: true });
}
