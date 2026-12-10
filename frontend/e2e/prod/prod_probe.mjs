// Production probe used for docs/audit/PRODUCT_AUDIT.md. Drives HireCheck's own public UI with a dedicated throwaway account.
// Run: node docs/audit/prod_probe.mjs   (from frontend/ so @playwright/test resolves)
import { chromium, devices } from "@playwright/test";
import { randomBytes } from "node:crypto";
import fs from "node:fs";

const BASE = "https://hirecheck-platform.vercel.app";
const OUT = "C:/Users/singh/hirecheck-platform/docs/audit/screenshots/";
const password = "Aud1t-" + randomBytes(9).toString("hex");
const GENUINE = "Tata Consultancy Services is hiring Assistant System Engineer freshers in Bengaluru. Requirements: B.E/B.Tech, Python or Java, SQL. Selection process: online test and interview. Apply at https://www.tcs.com/careers. TCS never charges any fee for recruitment. Beware of fraudulent job offers and never share your OTP or password with anyone.";
const SCAM = "Urgent hiring! Work from home data entry, earn Rs 45000 per week. Selection guaranteed, no interview. Pay Rs 1500 registration fee to UPI ID hrdesk123@ybl today only and share the OTP we send to activate your account.";
const report = { base: BASE, started: new Date().toISOString(), consoleErrors: [], failedRequests: [], steps: [] };

async function run(label, ctxOpts) {
  const email = `audit.${label}.${Date.now()}@example.com`;
  const browser = await chromium.launch();
  const ctx = await browser.newContext(ctxOpts);
  const page = await ctx.newPage();
  page.on("console", (m) => { if (m.type() === "error") report.consoleErrors.push({ label, text: m.text().slice(0, 300), url: page.url() }); });
  page.on("requestfailed", (r) => report.failedRequests.push({ label, url: r.url().slice(0, 200), failure: r.failure()?.errorText }));
  page.on("response", (r) => { if (r.status() >= 400 && !r.url().includes("favicon")) report.failedRequests.push({ label, url: r.url().slice(0, 200), status: r.status() }); });
  const step = async (name, fn) => { const t = Date.now(); try { const v = await fn(); report.steps.push({ label, name, ok: true, ms: Date.now() - t, ...(v ? { info: v } : {}) }); } catch (e) { report.steps.push({ label, name, ok: false, ms: Date.now() - t, error: String(e.message).split("\n")[0].slice(0, 300) }); } };
  page.setDefaultTimeout(90000);
  await step("landing", async () => { await page.goto(BASE, { waitUntil: "domcontentloaded" }); await page.screenshot({ path: `${OUT}${label}-landing.png`, fullPage: true }); const w = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth); return { horizontalOverflowPx: w }; });
  await step("signup", async () => { await page.goto(BASE + "/signup"); await page.getByLabel("Full name").fill("Audit Probe"); await page.getByLabel("Email").fill(email); await page.getByLabel("Password").fill(password); await page.getByRole("button", { name: "Create account" }).click(); await page.waitForURL(/onboarding|dashboard/, { timeout: 120000 }); 
    await page.getByLabel("City", { exact: true }).fill("Bengaluru");
    await page.getByRole("button", { name: "Add education" }).click(); await page.getByLabel("Institution").fill("Test Institute"); await page.getByLabel("Degree").fill("B.E.");
    await page.getByRole("button", { name: "Save and continue" }).click();
    await page.getByRole("button", { name: "Add skill" }).click(); await page.getByLabel("Skill name").last().fill("Python");
    await page.getByRole("button", { name: "Save and continue" }).click();
    await page.getByRole("button", { name: "Save and continue" }).click();
    await page.getByLabel("Roles you want (comma separated)").fill("Backend Engineer Intern"); await page.getByRole("button", { name: /^internship$/i }).click();
    await page.getByRole("button", { name: "Save and continue" }).click();
    await page.getByRole("button", { name: "Continue without connecting" }).click();
    await page.getByRole("button", { name: "Finish and open my workspace" }).click();
    await page.waitForURL(/dashboard/, { timeout: 60000 }); await page.screenshot({ path: `${OUT}${label}-after-signup.png` }); return { url: page.url() }; });
  for (const [name, text] of [["genuine", GENUINE], ["scam", SCAM]]) {
    await step(`verify-${name}`, async () => {
      await page.goto(BASE + "/verify");
      await page.getByLabel(/Message or job description/).fill(text);
      await page.getByRole("button", { name: "Read this text" }).click();
      await page.getByRole("button", { name: "Verify opportunity" }).waitFor();
      await page.getByRole("button", { name: "Verify opportunity" }).click();
      await page.getByText(/\d of \d checks completed/).waitFor({ timeout: 120000 });
      const verdict = await page.locator("h2").first().innerText();
      const body = await page.locator("main").innerText();
      await page.screenshot({ path: `${OUT}${label}-verify-${name}.png`, fullPage: true });
      return { verdict, coverage: (body.match(/\d of \d checks completed/) || [""])[0] };
    });
  }
  for (const p of ["dashboard", "discover", "profile", "resume-studio", "outreach", "agent", "approvals", "applications", "settings"]) {
    await step(`page-${p}`, async () => { const r = await page.goto(`${BASE}/${p}`); await page.waitForLoadState("networkidle").catch(() => {}); await page.screenshot({ path: `${OUT}${label}-${p}.png` }); const w = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth); return { http: r?.status(), overflowPx: w, url: page.url() }; });
  }
  await browser.close();
}
await run("desktop", { viewport: { width: 1366, height: 850 } });
await run("mobile", { ...devices["Pixel 7"] });
report.finished = new Date().toISOString();
fs.writeFileSync("C:/Users/singh/hirecheck-platform/docs/audit/prod_probe_result.json", JSON.stringify(report, null, 2));
console.log(JSON.stringify(report.steps.map((s) => `${s.label}/${s.name}: ${s.ok ? "ok" : "FAIL " + s.error} ${s.ms}ms ${s.info ? JSON.stringify(s.info) : ""}`), null, 1));
console.log("console errors:", report.consoleErrors.length, "failed requests:", report.failedRequests.length);
