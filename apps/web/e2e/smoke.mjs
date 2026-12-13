// One smoke test per screen: starts the built app on the bundled sample and checks each page renders
// its key parts. Run after `npm run build`:  npm run smoke   (SCREENSHOTS=dir to save screenshots)
import { spawn } from "node:child_process";
import { createRequire } from "node:module";

const { chromium } = createRequire(import.meta.url)("playwright"); // CI installs it; the dev container has it globally

const PORT = process.env.PORT || "3123";
const base = `http://127.0.0.1:${PORT}`;
const app = spawn("node_modules/.bin/next", ["start", "-p", PORT], { env: { ...process.env, PL_DATA: "fixture" }, stdio: "inherit" });
const fail = (m) => { console.error("FAIL", m); app.kill(); process.exit(1); };

for (let i = 0; i < 60; i++) {
  try { if ((await fetch(base)).ok) break; } catch { /* not up yet */ }
  await new Promise((r) => setTimeout(r, 500));
}
const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1200, height: 900 } });
const errors = [];
page.on("pageerror", (e) => errors.push(String(e)));

await page.goto(base);
if (!(await page.getByRole("heading", { name: "Plants" }).isVisible())) fail("home: no Plants heading");
const link = page.getByRole("link", { name: "Sample Plant (synthetic)" });
if (!(await link.isVisible())) fail("home: sample plant not listed");
// the list shows the date of the latest ledger run, not the upload's data date
if (!(await page.getByRole("cell", { name: "2026-05-26" }).isVisible())) fail("home: ledger date 2026-05-26 not shown");
if (process.env.SCREENSHOTS) await page.screenshot({ path: `${process.env.SCREENSHOTS}/home.png`, fullPage: true });

await link.click();
await page.waitForURL(/\/plants\//);
const h1 = await page.locator("h1").innerText();
if (!/the plant lost ₹/.test(h1)) fail(`plant: unexpected heading ${h1}`);
for (const h of ["Where the money went", "Repair list", "Wash plan", "Curtailment instructions", "DSM weeks to query"]) {
  if (!(await page.getByRole("heading", { name: new RegExp(h) }).isVisible())) fail(`plant: missing section ${h}`);
}
if ((await page.locator("svg rect").count()) < 100) fail("plant: chart has too few bars");
if (await page.getByText(/claimable/i).count()) fail("plant: the word claimable must not appear");
if (await page.getByText("cerc-dsm-2024-solar-fy2027", { exact: true }).count()) fail("plant: raw rule id shown instead of its title");
if (!(await page.getByText(/paid|received/).first().isVisible())) fail("plant: DSM weeks should say paid or received");
if (process.env.SCREENSHOTS) await page.screenshot({ path: `${process.env.SCREENSHOTS}/plant.png`, fullPage: true });

// public DSM audit: our recomputation beside ERPC's printed weekly account for TALCHER SOLAR
await page.goto(base);
await page.getByRole("link", { name: "TALCHER SOLAR" }).click();
await page.waitForURL(/\/audits\//);
const ah1 = await page.locator("h1").innerText();
if (!/matches the ERPC account/.test(ah1)) fail(`audit: unexpected heading ${ah1}`);
if (!(await page.getByText("₹2,13,866 paid").first().isVisible())) fail("audit: official net ₹2,13,866 paid not shown");
if ((await page.locator("tbody tr").count()) !== 7) fail("audit: expected 7 day rows");
if (!(await page.getByText(/stays text-checked/).isVisible())) fail("audit: rule-status note missing");
if (process.env.SCREENSHOTS) await page.screenshot({ path: `${process.env.SCREENSHOTS}/audit.png`, fullPage: true });
const anf = await page.goto(`${base}/audits/NOPE`);
if (anf.status() !== 404) fail(`missing audit should 404, got ${anf.status()}`);
for (const path of ["/audits/%E0%A4%A", "/plants/%E0%A4%A"]) {
  const bad = await page.goto(`${base}${path}`);
  if (bad.status() !== 404) fail(`malformed address ${path} should 404, got ${bad.status()}`);
}

// CSV downloads
for (const [path, head] of [["/plants/IN-RJ-SAMPLE-01/download?list=repairs", "string_box,"], ["/plants/IN-RJ-SAMPLE-01/download?list=washes", "inverter,"],
  ["/audits/erpc-2025-11-17-talcher-solar/download", "date,official_net_inr"]]) {
  const r = await fetch(base + path);
  const t = (await r.text()).replace(/^\ufeff/, "");
  if (!r.ok || !t.startsWith(head) || !(r.headers.get("content-type") || "").startsWith("text/csv")) fail(`csv ${path}: ${r.status} ${t.slice(0, 40)}`);
}

const nf = await page.goto(`${base}/plants/NOPE`);
if (nf.status() !== 404) fail(`missing plant should 404, got ${nf.status()}`);
if (errors.length) fail(`page errors: ${errors.join("; ")}`);
await browser.close();
app.kill();
console.log("smoke: home, plant, public audit and not-found screens OK");
process.exit(0);
