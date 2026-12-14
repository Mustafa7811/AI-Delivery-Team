# Build log

How I designed, built and tested this project, and how I used AI along the way. Organised by version.

## How I work with AI on this project

- **Claude (chat):** research the problem and design the agents, workflow and safeguards.
- **Claude Code:** build features, write tests and fix bugs, guided by the rules in `CLAUDE.md`.
- **Me:** decide what to build, test it with my own scenarios, review every change and make the final call.

## Version 1: a working multi-agent engine

**Goal:** prove that a team of AI agents can produce useful delivery work while a human stays in control.

**What was built:** a Flask app where specialist agents (business analyst, test analyst, service standard reviewer, defect triage, release advisor) each use their own tools, return structured output checked against a schema, and wait for a human to approve, edit or reject their work. Includes an audit log, prompt-injection safeguards, automatic quality checks, 41 automated tests and an evaluation suite.

**How I tested it:** ran both teams with the real Claude API using my own scenarios, including 10 messy bug reports for a car service booking site.

**What worked:**
- Duplicate reports were merged, and the double-charge bug was rated critical.
- The release advisor correctly recommended holding the release and cited the right accessibility checks.
- It suggested a realistic fix (disable the Pay button after one click and use an idempotency key).
- Every automatic quality check passed.

**Problems I found:**

| Finding | Impact | Plan |
|---|---|---|
| Stopping a run left the stage showing "Waiting for your review" | The page contradicted itself | Fix in version 1.1 |
| Agents assume every service is public sector | Wrong context for a private business, e.g. "legal accessibility duties" | Make the sector a team setting |
| The triage agent asks for more information on almost every defect | Noisy and less useful | Only ask when it would change severity or the fix |
| About 21,000 tokens and 40 seconds per triage run | Cost and wait time are hidden from the user | Show cost and time per run |

## Version 2 (planned)

- Agents take real actions after approval, such as creating Jira tickets.
- The reviewer sends weak work back to the analyst automatically before a human sees it.
- A coordinator agent decides which specialists a brief needs.
- Fixes for the findings above.

## Lessons learned

- Asking for structured output through a tool schema is far more reliable than describing the format in a prompt.
- Testing with my own messy data found problems that the built-in examples did not.