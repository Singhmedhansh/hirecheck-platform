# HireCheck user guide

## First run

1. **Create an account** (email + password). You are guided through a short setup: personal details and education → skills and experience → *optional* resume upload → job preferences → *optional* email connection → review.
2. If you upload a resume, HireCheck reads it on the server and shows what it found. Items from the resume are marked **Needs your confirmation**. Tick *Confirmed* on what is right and fix or delete the rest. **Unconfirmed items are never used in anything HireCheck writes for you.**

## Verify an opportunity

*Verify opportunity* → paste a message, enter a link, upload a PDF/DOCX/screenshot, or enter details.

1. HireCheck shows what it extracted. **Correct anything wrong**: the checks use exactly what you confirm. Blank means "not found", never guessed.
2. Press **Verify opportunity**. The report shows:
   - a verdict and an **evidence-support score** (or "—" if there was not enough evidence), always with **coverage** ("5 of 7 checks completed");
   - each check as *Supported / Concern / Contradicted / Unknown / Not applicable*;
   - **risk signals** quoting the exact words that triggered them;
   - an **evidence ledger**: every source with its tier, excerpt, link and retrieval time.
3. **Read the limits.** The score is not the chance a job is real. *Unknown* means a check could not be completed, not that the job is fake. A new company or missing reviews is never treated as proof of fraud. A website that matches the company name does not prove a recruiter is authorised.

Notes: LinkedIn and Indeed links cannot be opened automatically (their rules forbid it). Paste the text and keep the link as a reference. Screenshots need Tesseract OCR on this computer; otherwise you are asked to paste the text.

## Discover jobs, match and skill gap

- Add an employer's public **Greenhouse** board token (`boards.greenhouse.io/<token>`) or **Lever** site name (`jobs.lever.co/<name>`), then search. If the server has a web-search provider, search results are added as *leads*.
- Each result shows a **match score** (how well your confirmed profile fits) that is separate from credibility. Open a role to see the breakdown, which requirements are *unknown* (not scored as failures), questions only you can answer, and a skill-gap with a practical learning path. Gaps are **never** written into your resume.

## Resume studio and cover letters

Choose a job, **Generate draft**. The resume reorders and selects your confirmed facts for the role and warns about skills the job wants that you have not shown. Edit any bullet, tick that you have **reviewed it for factual accuracy**, then export DOCX and PDF. AI wording is optional; a rewrite that adds a number, date or skill is rejected automatically.

## Recruiter outreach

Create a draft, entering a recipient **and where the address came from**. HireCheck never guesses addresses and has no bulk sending. Edit it, then **Approve and send** (one email, one recipient, confirmation dialog) or **Open in my email app**, which is clearly marked **not sent**. If Gmail/SMTP is connected, sending is limited per day. A timeout is shown as *send status unknown* with a way to record what happened.

## Application agent and approvals

Set your preferences and thresholds, then **Start agent run**. It discovers, verifies, matches and prepares packs, showing each step per job. Risky or thinly-evidenced listings are held back for manual review. **Prepare only** (default) stops at the pack; turn it off to have emails and applications *proposed*. Every proposal waits in **Approval queue** with the exact recipient, text, files or destination. Approving one never approves another.

- With no employer credentials (the normal case) approval opens the **official application page**; the tracker shows **Handoff ready** until *you* press *I submitted it*.
- Only an employer-side API response can set **Submitted**.

## Tracker and your data

Board or list view, status updates, notes, follow-up reminders (dashboard), timeline, duplicate warning. *Settings* lets you export all your data, delete it while keeping your account, or delete the account.

## Troubleshooting

| Message | Meaning |
|---|---|
| "No search provider is configured" | The operator has not added Tavily/Brave keys. Employer boards and manual entry still work. |
| "Cloud AI is off for personal data" | Your resume is processed with built-in rules (or a local model). This is the default and is deliberate. |
| "Review the resume for factual accuracy before exporting" | Tick the review box in Resume studio. |
| "No sending account is connected" | Connect Gmail/SMTP in Settings, or use *Open in my email app*. |
