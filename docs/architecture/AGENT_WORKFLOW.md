# Agent workflow
States: discover, verify, match, prepare resume, draft outreach, awaiting approval, hand-off ready. Each step is persisted with status and detail. Opportunities whose verification is High Risk, Insufficient, or below the user's thresholds are held back from automation. Nothing is emailed or submitted without an explicit approval of the exact content; "hand-off ready" is never recorded as "submitted" (the user confirms submission themselves). Gmail OAuth only, no passwords or guessed addresses; duplicate sends are prevented and "sent" is recorded only when the provider confirms.

## Goal mode
The user types a goal. `planner.make_plan` asks the model for roles, city, employers and a match threshold; the values are validated against a fixed employer list. After the first search `decide_next` either stops or changes the plan once. The model sees the goal, job titles and outcomes, never the profile. It cannot change the credibility and evidence gates, and it cannot send. Each decision is stored and labelled "Decided by AI" or "Built-in rule" (used when no AI provider answers).

For each match the agent looks for a hiring address the employer has published. If there is one it writes the application email; otherwise it proposes the employer's official page. Both wait in the approval queue.
