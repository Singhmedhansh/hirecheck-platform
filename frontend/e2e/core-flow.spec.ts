import { expect, test, type Page } from "@playwright/test";

const API = "http://127.0.0.1:8100";
const GOOD = [
  "DEMO DATA — Acme Robotics is hiring a Backend Engineer Intern",
  "Location: Bengaluru",
  "Stipend: Rs 25,000 per month",
  "",
  "Requirements:",
  "- Python and SQL",
  "- FastAPI",
  "Nice to have: Docker",
  "",
  "Selection process: coding test and interview.",
  "Apply at https://acme-robotics.example/careers or email talent@acme-robotics.example",
].join("\n");
const SCAM = "DEMO DATA — Urgent hiring! Work from home data entry, earn Rs 45000 per week. Selection guaranteed, no interview. Pay Rs 1500 registration fee to UPI ID hrdesk123@ybl today only and share the OTP we send to activate your account.";

const sentCount = async (page: Page) => (await (await page.request.get(`${API}/__e2e/sent`)).json()).count as number;

test.describe.configure({ mode: "serial" });
test.setTimeout(240_000);

let page: Page;
let goodUrl = "";

test.beforeAll(async ({ browser }) => {
  test.setTimeout(600_000);
  page = await (await browser.newContext()).newPage();
  // `next dev` compiles each route on first visit; warm them so no test pays for it.
  for (const r of ["/", "/login", "/signup", "/onboarding", "/dashboard", "/verify", "/discover", "/profile", "/resume-studio", "/outreach", "/agent", "/approvals", "/applications", "/settings"]) {
    await page.goto(r, { waitUntil: "domcontentloaded" }).catch(() => {});
  }
});
test.afterAll(async () => page.context().close());

test("1. sign up and build a profile through the onboarding wizard", async () => {
  await page.goto("/signup");
  await page.getByLabel("Full name").fill("Asha Rao");
  await page.getByLabel("Email").fill("asha.e2e@example.com");
  await page.getByLabel("Password").fill("Sturdy-Pass-123");
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page.getByRole("heading", { name: "Set up your workspace" })).toBeVisible();

  // step 2: personal details
  await expect(page.getByLabel("Full name")).toHaveValue("Asha Rao");
  await page.getByLabel("City", { exact: true }).fill("Bengaluru");
  await page.getByLabel("Phone (optional)").fill("+91 98765 43210");
  await page.getByRole("button", { name: "Add education" }).click();
  await page.getByLabel("Institution").fill("RV College of Engineering");
  await page.getByLabel("Degree").fill("B.E.");
  await page.getByRole("button", { name: "Save and continue" }).click();

  // step 3: skills and projects
  for (const skill of ["Python", "SQL", "FastAPI", "Docker"]) {
    await page.getByRole("button", { name: "Add skill" }).click();
    await page.getByLabel("Skill name").last().fill(skill);
  }
  await page.getByRole("button", { name: "Add project" }).click();
  await page.getByLabel("Project name").fill("Campus Cab Pool");
  await page.getByLabel("Technologies (comma separated)").fill("Python, FastAPI, PostgreSQL");
  await page.getByLabel("Your contribution (one point per line)").fill("Built REST APIs with FastAPI and PostgreSQL\nWrote unit tests with pytest");
  await page.getByRole("button", { name: "Save and continue" }).click();

  // step 4: resume upload is optional
  await expect(page.getByText("Upload your resume (PDF or DOCX)")).toBeVisible();
  await page.getByRole("button", { name: "Save and continue" }).click();

  // step 5: preferences
  await page.getByLabel("Roles you want (comma separated)").fill("Backend Engineer Intern");
  await page.getByRole("button", { name: /^internship$/i }).click();
  await page.getByRole("button", { name: "Save and continue" }).click();

  // step 6: email is optional; step 7: review
  await page.getByRole("button", { name: "Continue without connecting" }).click();
  await expect(page.getByRole("heading", { name: "Review" })).toBeVisible();
  await expect(page.getByText("Campus Cab Pool", { exact: false }).or(page.getByText("1 project(s)"))).toBeVisible();
  await page.getByRole("button", { name: "Finish and open my workspace" }).click();
  await expect(page.getByRole("heading", { name: /Welcome back, Asha/ })).toBeVisible();
});

test("2. verify a demo job message and read the evidence report", async () => {
  await page.goto("/verify");
  await page.getByLabel(/Message or job description/).fill(GOOD);
  await page.getByRole("button", { name: "Read this text" }).click();
  await expect(page.getByText("Check the details before verifying", { exact: true })).toBeVisible();
  await expect(page.getByLabel("Employer", { exact: true })).toHaveValue("Acme Robotics");
  goodUrl = page.url();
  await page.getByRole("button", { name: "Verify opportunity" }).click();
  await expect(page.getByText(/\d of \d checks completed/)).toBeVisible();
  await expect(page.getByText("Evidence-support score", { exact: true })).toBeVisible();
  await expect(page.getByText(/not a probability/i).first()).toBeVisible();
  await expect(page.getByRole("heading", { name: "Evidence ledger" })).toBeVisible();
  await expect(page.getByText("Tier 1 · Official source").first()).toBeVisible();
});

test("3. a scam message is flagged with the exact words and held back", async () => {
  await page.goto("/verify");
  await page.getByLabel(/Message or job description/).fill(SCAM);
  await page.getByRole("button", { name: "Read this text" }).click();
  await page.getByRole("button", { name: "Verify opportunity" }).click();
  await expect(page.getByRole("alert").filter({ hasText: "Serious warning signs were found" })).toBeVisible();
  await expect(page.getByText(/UPI ID hrdesk123@ybl/).first()).toBeVisible();
  await expect(page.getByText("Held back from automatic preparation")).toBeVisible();
});

test("4. compare with the profile, then build a truthful resume and export it", async () => {
  await page.goto(goodUrl);
  await page.getByRole("button", { name: /Compare with my profile/ }).click();
  await expect(page.getByText("How your confirmed profile fits this listing")).toBeVisible();
  await expect(page.getByText("Skill gap", { exact: true })).toBeVisible();

  const id = new URL(goodUrl).searchParams.get("opportunity")!;
  await page.goto(`/resume-studio?opportunity=${id}`);
  await page.getByRole("button", { name: "Generate draft" }).click();
  await expect(page.getByText("Facts used", { exact: true })).toBeVisible();
  await expect(page.getByText("Campus Cab Pool").first()).toBeVisible();
  await expect(page.getByText(/NOT added/)).toHaveCount(0); // every skill the job asks for is in the confirmed profile, so nothing is flagged as missing
  await page.getByLabel(/I have read this resume/).check();
  await page.getByRole("button", { name: "Mark as factually reviewed" }).click();
  await page.getByRole("button", { name: "Export DOCX and PDF" }).click();
  const pdfLink = page.getByRole("link", { name: "PDF" });
  await expect(pdfLink).toBeVisible();
  const href = (await pdfLink.getAttribute("href")) ?? "";
  const res = await page.request.get(new URL(href, page.url()).toString());
  expect(res.headers()["content-type"]).toBe("application/pdf");
  expect((await res.body()).subarray(0, 5).toString()).toBe("%PDF-");
});

test("5. a recruiter email is a draft until the user approves that exact email", async () => {
  const id = new URL(goodUrl).searchParams.get("opportunity")!;
  await page.goto(`/outreach?opportunity=${id}`);
  await page.getByRole("button", { name: /Use the address from the listing/ }).click();
  await page.getByRole("button", { name: "Draft email" }).click();
  await expect(page.getByText("Draft. Nothing has been sent.", { exact: true })).toBeVisible();
  expect(await sentCount(page)).toBe(0);

  await page.getByRole("button", { name: "Approve and send" }).click();
  const dialog = page.getByRole("dialog", { name: "Confirm sending" });
  await expect(dialog).toContainText("talent@acme-robotics.example");
  expect(await sentCount(page)).toBe(0); // opening the confirmation is not sending
  await dialog.getByRole("button", { name: "Approve and send" }).click();
  await expect(page.getByText("Sent.").first()).toBeVisible();
  expect(await sentCount(page)).toBe(1);
  await expect(page.getByRole("button", { name: /Approve and send/ })).toHaveCount(0); // a sent email cannot be sent again
});

test("6. the agent prepares an application, and the user approves a hand-off", async () => {
  await page.goto("/discover");
  await page.getByLabel("Board token").fill("acme");
  await page.getByLabel("Employer name").fill("Acme Robotics");
  await page.getByRole("button", { name: "Save board" }).click();
  await expect(page.getByText("greenhouse:acme")).toBeVisible();

  await page.goto("/agent");
  await page.getByLabel("Minimum match score").fill("30");
  await page.getByLabel("Minimum credibility score").fill("40");
  await page.getByLabel(/Prepare only/).uncheck();
  await page.getByRole("button", { name: "Save settings" }).click();
  await page.getByRole("button", { name: "Start agent run" }).click();
  await expect(page.getByText("Waiting for your approval").first()).toBeVisible({ timeout: 90_000 });
  await expect(page.getByText("Backend Engineer Intern at Acme Robotics")).toBeVisible();
  expect(await sentCount(page)).toBe(1); // the agent proposed an email but sent nothing

  await page.getByRole("link", { name: /Review what was prepared/ }).click();
  await expect(page.getByText("Open the official application", { exact: false }).first()).toBeVisible();
  await page.evaluate(() => { window.open = () => null; }); // the official page is third-party; never open it in tests
  const handoff = page.locator("section").filter({ hasText: "Open the official application" }).first();
  await handoff.getByRole("button", { name: "Approve and open the official page" }).click();
  await expect(handoff).toHaveCount(0); // it left the waiting list...
  await page.getByRole("tab", { name: "History" }).click();
  await expect(page.getByText("Executed").first()).toBeVisible(); // ...and is recorded as executed
  expect(await sentCount(page)).toBe(1); // approving the hand-off did not approve the email
});

test("7. the tracker keeps hand-off, submitted and user-confirmed apart", async () => {
  await page.goto("/applications");
  const ready = page.getByRole("region", { name: "Ready" });
  const applied = page.getByRole("region", { name: "Applied" });
  await expect(ready.getByText("Handoff ready")).toBeVisible();
  await expect(applied.getByText("Handoff ready")).toHaveCount(0);
  await expect(page.getByText(/^Submitted$/)).toHaveCount(0); // nothing was submitted through an API

  await ready.getByRole("button", { name: /Backend Engineer Intern/ }).click();
  await expect(page.getByText("Finish on the employer’s site", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "I submitted it" }).click();
  await page.getByRole("button", { name: "Close" }).click();
  await expect(page.getByRole("region", { name: "Applied" }).getByText("User confirmed submitted")).toBeVisible();
});

test("8. another account cannot see this user's data", async ({ browser }) => {
  const ctx = await browser.newContext();
  const other = await ctx.newPage();
  await other.goto("/signup");
  await other.getByLabel("Full name").fill("Ben Iyer");
  await other.getByLabel("Email").fill("ben.e2e@example.com");
  await other.getByLabel("Password").fill("Sturdy-Pass-123");
  await other.getByRole("button", { name: "Create account" }).click();
  await expect(other.getByRole("heading", { name: "Set up your workspace" })).toBeVisible();
  const mine = await other.request.get("/api/v1/opportunities");
  expect(await mine.json()).toEqual([]);
  const stolen = await other.request.get(`/api/v1/opportunities/${new URL(goodUrl).searchParams.get("opportunity")}`);
  expect(stolen.status()).toBe(404);
  await ctx.close();
});
