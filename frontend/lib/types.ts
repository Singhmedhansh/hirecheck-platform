export type User = { id: string; email: string; name: string; onboarding_step: number; onboarding_completed_at: string | null };

export type Fact = { id?: string | null; provenance: string; confirmed: boolean };
export type Education = Fact & { institution: string; degree: string; field_of_study: string; start_year: number | null; end_year: number | null; status: string; grade: string };
export type Experience = Fact & { organisation: string; role: string; kind: string; start_date: string | null; end_date: string | null; current: boolean; description: string; bullets: string[] };
export type Skill = Fact & { name: string; category: string; level: string; evidence: string };
export type Project = Fact & { name: string; description: string; technologies: string[]; contribution: string; url: string; bullets: string[] };
export type Achievement = Fact & { kind: string; title: string; issuer: string; year: number | null; detail: string };

export type Profile = {
  id?: string;
  full_name: string; preferred_name: string; email: string; phone: string; city: string; country: string; headline: string; summary: string;
  linkedin_url: string; github_url: string; portfolio_url: string; other_links: string[];
  target_roles: string[]; job_types: string[]; preferred_locations: string[]; work_modes: string[]; industries: string[];
  experience_level: string; salary_expectation: string; work_authorization: string;
  educations: Education[]; experiences: Experience[]; skills: Skill[]; projects: Project[]; achievements: Achievement[];
  completeness?: number; missing?: string[];
};

export type ImportDraft = { id: string; status: string; method: string; warnings: string[]; extracted: Profile; degraded_reason: string };

export type VerdictSummary = { id: string; score: number | null; verdict: string; coverage_done: number; coverage_total: number; risk_level: string; risk_score?: number; coverage_pct?: number; availability?: string; explanation?: string; checked_at: string };
export type Opportunity = {
  id: string; company: string; role: string; employment_type: string; location: string; work_mode: string; salary_text: string; deadline: string; description: string;
  source_type: string; source_url: string; application_url: string; ats: string; ats_board: string; recruiter_name: string; recruiter_email: string; company_domain: string;
  required_skills: string[]; preferred_skills: string[]; is_demo: boolean; reviewed: boolean; last_checked_at: string | null; created_at: string;
  extraction_method: string; extraction_spans: Record<string, string>; warnings: string[]; latest: VerdictSummary | null; match_score: number | null;
};

export type Check = { code: string; label: string; weight: number; status: "PASS" | "CONCERN" | "FAIL" | "UNKNOWN" | "NOT_APPLICABLE"; detail: string };
export type Flag = { rule_code: string; severity: string; matched_text: string; explanation: string; heuristic: boolean };
export type Evidence = { id: string; check_code: string; source_url: string; source_domain: string; title: string; source_type: string; tier: number; excerpt: string; finding: string; supports: boolean | null; fetch_status: string; retrieved_at: string };
export type AIReview = {
  status: "ok" | "skipped" | "degraded"; provider: string; model: string; summary: string; note: string;
  signals: { category: string; severity: string; quote: string; why: string }[];
  reassuring: { quote: string; why: string }[]; dropped_unverifiable: number;
};
export type Verification = {
  id: string; opportunity_id: string; score: number | null; verdict: string; coverage_done: number; coverage_total: number; risk_level: string; risk_score?: number; coverage_pct?: number; availability?: string; explanation?: string; severe_override: boolean;
  checks: Check[]; flags: Flag[]; evidence: Evidence[]; recommendations: string[]; providers_used: Record<string, string>; ai_review?: AIReview | null; checked_at: string; automation_blocked: string | null; disclaimer: string;
};

export type MatchBreakdown = { key: string; label: string; weight: number; score: number | null; points: number | null; detail: string };
export type SkillGapItem = { skill: string; evidence?: string };
export type Match = {
  id: string; opportunity_id: string; score: number; breakdown: MatchBreakdown[]; unknowns: string[]; eligibility_questions: string[]; disclaimer: string; created_at: string;
  skill_gap: { demonstrated: SkillGapItem[]; partial: SkillGapItem[]; not_demonstrated: SkillGapItem[]; needs_confirmation: SkillGapItem[]; learning_path: { skill: string; priority: string; project: string; resource: string }[]; note: string };
};

export type ResumeBullet = { text: string; fact_id: string; original: string };
export type ResumeContent = {
  header: { name: string; email: string; phone: string; location: string; links: string[] };
  headline: string; summary: string;
  skills: { category: string; items: string[] }[];
  experience: { id: string; role: string; organisation: string; dates: string; bullets: ResumeBullet[] }[];
  projects: { id: string; name: string; technologies: string[]; url: string; bullets: ResumeBullet[] }[];
  education: { id: string; institution: string; degree: string; field_of_study: string; years: string; grade: string }[];
  achievements: { id: string; kind: string; title: string; issuer: string; year: number | null }[];
};
export type Resume = {
  id: string; opportunity_id: string | null; version: number; template: string; title: string; generated_by: string; warnings: string[];
  factual_reviewed: boolean; reviewed_at: string | null; has_docx: boolean; has_pdf: boolean; created_at: string;
  content?: ResumeContent; source_facts?: { kind: string; id: string; label: string }[];
};
export type Letter = { id: string; opportunity_id: string | null; content: string; generated_by: string; approved_at: string | null; has_docx: boolean; has_pdf: boolean; created_at: string; warnings?: string[] };

export type Draft = {
  id: string; opportunity_id: string | null; recipient: string; recipient_source: string; subject: string; body: string; tone: string; attachments: { type: string; id: string }[];
  status: string; provider: string; error: string; generated_by: string; sent_at: string | null; created_at: string; updated_at: string; status_note: string; warnings?: string[];
};
export type HiringContact = { email: string; kind: "listing" | "hiring" | "general" | "unconfirmed"; source: string; source_url: string };
export type PreparedApplication = { draft: Draft; resume: Resume; contacts: HiringContact[]; skills: string[]; warnings?: string[]; sender: string | null; sender_address: string };
export type DraftList = { drafts: Draft[]; sent_today: number; daily_limit: number };
export type Connections = { gmail_available: boolean; connections: { provider: string; account: string; status: string }[]; platform_sender?: boolean; mailto: boolean; daily_limit: number; sent_today: number };

export type Application = {
  id: string; opportunity_id: string; company: string; role: string; location: string; source: string; status: string; submission_mode: string; external_id: string; official_url: string;
  resume_version_id: string | null; cover_letter_id: string | null; email_draft_id: string | null; credibility_score: number | null; credibility_verdict: string; match_score: number | null;
  applied_at: string | null; followup_at: string | null; notes: string; updated_at: string; created_at: string; status_note: string;
  answers?: { contact?: Record<string, unknown>; education?: Record<string, string>; skills?: string[]; needs_your_confirmation?: string[] };
  provider_response?: Record<string, unknown>;
  timeline?: { actor: string; event: string; detail: string; at: string }[];
  approvals?: { id: string; kind: string; status: string; title: string }[];
  overdue?: boolean;
};

export type Approval = {
  id: string; kind: "SEND_EMAIL" | "SUBMIT_APPLICATION" | "OPEN_HANDOFF"; status: string; title: string; payload: Record<string, unknown>; application_id: string | null; opportunity_id: string | null;
  email_draft_id: string | null; agent_run_id: string | null; result: Record<string, unknown>; created_at: string; decided_at: string | null; executed_at: string | null;
};

export type AgentItem = { id: string; opportunity_id: string | null; title: string; outcome: string; steps: { step: string; status: string; detail: string; at: string }[]; error: string };
export type AgentRun = {
  id: string; status: string; stage: string; progress: number; settings: Record<string, unknown>; summary: Record<string, unknown>; error: string; cancel_requested: boolean;
  started_at: string | null; completed_at: string | null; created_at: string; items?: AgentItem[];
};
export type AgentDecision = { title: string; text: string; by: string; at: string };
export type AgentSettings = {
  roles: string[]; locations: string[]; work_modes: string[]; job_types: string[]; min_match: number; min_credibility: number; min_coverage: number;
  max_opportunities: number; prepare_only: boolean; include_saved_sources: boolean; use_search: boolean;
};
export type Settings = { agent: AgentSettings; daily_email_limit: number; locked: { require_approval_to_send: boolean; require_approval_to_submit: boolean }; max_opportunities_ceiling: number };

export type Source = { id: string; kind: "greenhouse" | "lever"; token: string; label: string };
export type DiscoverResult = { opportunities: Opportunity[]; new_count: number; sources: { source: string; status: string; message: string; count: number }[]; notes: string[] };

export type ProviderStatus = {
  llm: { order: string[]; providers: { name: string; configured: boolean; available: boolean | null; detail: string; model: string }[]; cloud_for_personal_data: boolean; note: string };
  search: { order: string[]; configured: Record<string, boolean> };
  ocr: { available: boolean; message: string };
  email: { gmail_oauth_configured: boolean; connections: { provider: string; account: string; status: string; enabled: boolean }[] };
  ats: { public_boards: boolean; submission_requires_employer_credentials: boolean };
  recent_events: { kind: string; provider: string; task: string; outcome: string; detail: string; at: string }[];
};
export type Consents = { platform_allows_cloud_ai: boolean; categories: Record<string, boolean>; explanation: string };
export type Onboarding = { step: number; completed: boolean; completeness: number; missing: string[] };
