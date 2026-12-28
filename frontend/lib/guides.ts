export type GuideId = "verify" | "profile" | "discover" | "resume" | "apply" | "agent" | "approvals" | "outreach" | "tracker";
export type Guide = { id: GuideId; href: string; screen: string; title: string; summary: string; steps: { title: string; body: string }[] };

/** One walkthrough per feature. The landing page and the "Watch how this page works" panel inside the app both use these. */
export const GUIDES: Guide[] = [
  {
    id: "verify", href: "/verify", screen: "Verify opportunity", title: "Check if a job is real",
    summary: "Paste a message, a link or a file. HireCheck compares each claim with official sources and shows you the proof.",
    steps: [
      { title: "Paste what you received", body: "Add the message, job link, PDF or Word file, then press “Read this text”." },
      { title: "Confirm the details", body: "Fix the employer or role if needed, then press “Verify opportunity”." },
      { title: "Read the evidence", body: "Each check says Supported, Concern or Unknown, and links to its source." },
      { title: "See the result", body: "You get a credibility score, a risk level and the reasons for both." },
    ],
  },
  {
    id: "profile", href: "/profile", screen: "My profile", title: "Build your profile once",
    summary: "Your profile is the only source for resumes, emails and job matches, so nothing gets made up.",
    steps: [
      { title: "Import your resume", body: "Upload a PDF or Word file, or type your details in." },
      { title: "Tick what is correct", body: "Only the items you confirm are ever used." },
      { title: "Set your job preferences", body: "Add roles, places and work type, then press “Save profile”." },
    ],
  },
  {
    id: "discover", href: "/discover", screen: "Discover jobs", title: "Find jobs that fit you",
    summary: "Search employer job boards and the web together. Results are ranked against your skills.",
    steps: [
      { title: "Choose where to look", body: "Add employers with one click, or save any company’s job board." },
      { title: "Press Search", body: "Your roles, skills and location are already filled in from your profile." },
      { title: "Compare the matches", body: "Each job shows a match score. Press “Verify” before you trust it." },
    ],
  },
  {
    id: "resume", href: "/resume-studio", screen: "Resume builder", title: "Get a resume made for each job",
    summary: "The builder picks and orders your real experience for one job, and shows what you are missing.",
    steps: [
      { title: "Pick a job", body: "Choose the job under “Tailor for” and press “Generate draft”." },
      { title: "See how well it fits", body: "Matching skills move to the top. Missing ones are listed, never added." },
      { title: "Edit and review", body: "Change any line, then confirm that everything is true." },
      { title: "Export it", body: "Download your resume as a PDF and a Word file." },
    ],
  },
  {
    id: "apply", href: "/apply", screen: "Apply by email", title: "Email your application to the hiring team",
    summary: "HireCheck writes the email, attaches your tailored resume and sends it after you approve.",
    steps: [
      { title: "Choose the job", body: "Turn on AI writing if you want it, then press “Prepare my application”." },
      { title: "Check who it goes to", body: "HireCheck looks for an address the employer has published. It never guesses one." },
      { title: "Read the email and resume", body: "Edit anything you like. Claims that are not in your profile are rejected." },
      { title: "Approve and send", body: "Confirm it is accurate. The email goes out and the tracker updates." },
    ],
  },
  {
    id: "agent", href: "/agent", screen: "AI agent", title: "Let the AI agent do the legwork",
    summary: "Give it one goal. It searches, checks for fraud, tailors your resume and prepares each application.",
    steps: [
      { title: "Type your goal", body: "For example, “Find software internships in Bengaluru”. Then press “Start the agent”." },
      { title: "Watch it plan", body: "It explains which employers and roles it chose, and why." },
      { title: "Follow every job", body: "Each job is checked, matched and prepared. Risky ones are held back." },
      { title: "Decide what goes out", body: "Finished applications wait for you in the Approval queue." },
    ],
  },
  {
    id: "approvals", href: "/approvals", screen: "Approval queue", title: "Approve everything before it leaves",
    summary: "The agent cannot send or submit anything by itself. Each action waits here for you.",
    steps: [
      { title: "Open a request", body: "See the recipient, where the address came from, the message and the resume." },
      { title: "Confirm it is true", body: "Tick the box once you have read the email and its attachment." },
      { title: "Approve or reject", body: "Approving one request never approves another." },
    ],
  },
  {
    id: "outreach", href: "/outreach", screen: "Recruiter outreach", title: "Write to a recruiter you know of",
    summary: "Use this when you already have a contact and want to send a short introduction or a follow-up.",
    steps: [
      { title: "Add the recruiter", body: "Enter their address and where you got it." },
      { title: "Pick a tone", body: "Choose professional, concise or warm, then press “Draft email”." },
      { title: "Send it your way", body: "Send from your connected mailbox, or open it in your own email app." },
    ],
  },
  {
    id: "tracker", href: "/applications", screen: "Application tracker", title: "Keep track of every application",
    summary: "One board shows where each application stands, with its resume, email and history.",
    steps: [
      { title: "See it all on one board", body: "Applications you send from HireCheck appear here on their own." },
      { title: "Update the status", body: "Open a card to record an interview, an offer or a rejection." },
      { title: "Set a follow-up date", body: "Your Overview page reminds you when it is due." },
    ],
  },
];

export const guide = (id: GuideId) => GUIDES.find((g) => g.id === id)!;
