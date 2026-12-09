# AI Delivery Team

A small team of AI agents that works like a digital delivery team. Each agent has one job, uses only the tools it is allowed, hands its work to the next agent, and **waits for a human to approve it before anything moves on**.

The same engine runs different teams. Teams and agents are defined in JSON files, so adapting it to a new job means adding files, not rewriting code.

> This is a portfolio prototype, not a government service. It uses public information only and must not be given personal or confidential data.

**Built with:** Python, Flask, SQLite, the Claude API (tool use and structured output), Mermaid.js, pytest

## The problem

Early delivery work, such as turning an idea into user stories, writing test cases or triaging bug reports, is important but repetitive, and it takes skilled people a long time. AI can draft this work quickly, but ordinary chatbots are hard to trust: they can make things up, ignore the format a team needs, and act without anyone checking.

This project explores how to get the speed of AI agents while keeping people in control.

## What it does

There are two teams built on the same engine.

**Discovery team:** turns a short service idea into a discovery pack.

1. **Business Analyst agent:** user needs, user stories with Given/When/Then acceptance criteria, assumptions, research questions and a user journey diagram.
2. **Test Analyst agent:** test cases linked to each story (including negative, accessibility and security tests) and a Gherkin feature file.
3. **Service Standard Reviewer agent:** a mock service assessment against the GOV.UK Service Standard and WCAG 2.2, citing the points it checked.

**Defect triage team:** turns messy bug reports into a release decision.

1. **Defect Triage agent:** removes duplicates and assigns severity and priority, with reasons.
2. **Release Advisor agent:** recommends release, release with conditions or hold, plans regression tests and drafts a plain-English message for stakeholders.

At the end of a run you can download everything, including the audit log, as a Markdown document.

## How it works

```mermaid
flowchart TD
  U["Human enters a brief"] --> G["Input checks: size limit and prompt-injection flags"]
  G --> A1["Agent 1"]
  A1 --> T1["Read-only tools, e.g. Service Standard lookup"]
  T1 --> A1
  A1 --> V1["Schema validation and quality checks"]
  V1 --> H1{"Human review"}
  H1 -->|Reject with feedback| A1
  H1 -->|Approve or edit| A2["Agent 2 receives only approved work"]
  A2 --> V2["Schema validation and quality checks"]
  V2 --> H2{"Human review"}
  H2 -->|Approve| D["Pack and audit log ready to download"]
```

Each agent runs an **agentic loop** with the Claude API:

1. It receives its role (system prompt), the brief and any work a human has already approved.
2. It can call the read-only tools in its config as many times as it needs.
3. It must finish by calling a `submit_work` tool whose input schema is the agent's output schema, so the result is always structured JSON.
4. The output is validated. If it does not match the schema, the errors go back to the agent so it can correct itself.
5. Automatic quality checks run (for example, "does every user story have a test case?") and are shown to the reviewer as passes or warnings.
6. The run pauses until a human approves, edits or rejects the work.

## Safeguards

| Risk | What the system does |
|---|---|
| AI acts without oversight | Every stage needs a human decision. Rejected work goes back with feedback, up to 3 attempts. |
| Made-up or badly formatted output | Structured output is forced through a schema, validated, and checked by content-level quality checks. |
| Wrong citations | The reviewer must look up Service Standard points and accessibility checks with tools, and a quality check confirms cited IDs are real. |
| Prompt injection | User text is wrapped in tags and treated as data. Suspicious instructions are flagged to the reviewer and logged. Evaluation cases test this. |
| Agents doing too much | Least privilege: each agent can only use the read-only tools listed in its config. No tool can change anything. |
| No accountability | An audit log records every agent action, tool use, token count and human decision. |
| Web security | CSRF tokens on every form, a Content Security Policy, escaped output, input size limits and secrets kept in `.env`. |

## Adapting it to a new job

The defect triage team was added with **no Python changes**, only new JSON files. To create another team:

1. Add an agent file to `agents/` with a role, the tools it may use and the output schema it must return.
2. Add a team file to `teams/` listing the agents in order.
3. Optionally add quality checks in `delivery_team/quality.py` and a mock script in `mock/`.

See [docs/ADAPTING.md](docs/ADAPTING.md) for a step-by-step guide.

## Quality

**Automated tests:** 41 pytest tests cover schema validation, guardrails, the agent loop (including self-correction and tool permissions), the approval workflow, the web pages, CSRF protection and output escaping. They run offline in mock mode.

**Evaluations:** `evals/run_evals.py` runs 6 cases through the agents, including 2 prompt-injection attempts, and reports completion, quality-check pass rate and safety results.

<!-- After running the evals with a real API key, replace this line with the summary from evals/results/. -->
*Evaluation results with the Claude API: to be added.*

## Screenshots

<!-- Add screenshots here: the home page, a stage waiting for review, the reviewer's findings and the audit log. -->

## Run it yourself

You need Python 3.11 or later.

```bash
git clone https://github.com/<your-username>/ai-delivery-team.git
cd ai-delivery-team
python3 -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env              # then add your ANTHROPIC_API_KEY
python app.py
```

Open http://127.0.0.1:5000. Without an API key the app runs in **mock mode**, where agents replay pre-written example answers, so you can try the whole workflow for free.

Run the tests and evaluations:

```bash
python -m pytest
python evals/run_evals.py
```

## Project structure

```
app.py                     Flask routes, CSRF and security headers
delivery_team/
  agent.py                 Agentic loop: tools, structured output, self-correction
  orchestrator.py          Stage-by-stage workflow with human approval and audit log
  tools.py                 Read-only tools and per-agent permissions
  schema.py                Small JSON Schema validator
  quality.py               Content-level quality checks
  guardrails.py            Input limits and prompt-injection flags
  config.py                Loads agents and teams from JSON
  llm.py                   Claude API client, or the offline mock
  db.py, export.py         SQLite storage and Markdown export
agents/                    One JSON file per agent
teams/                     One JSON file per team
data/                      Service Standard and WCAG 2.2 checklist used by the tools
mock/                      Pre-written answers for mock mode and tests
evals/                     Evaluation cases and runner
tests/                     pytest suite
```

## Limitations and next steps

- Agent calls run inside the web request, so a stage can take up to a minute. A background job queue (for example Celery or RQ) would be the next step.
- There is no sign-in, so the audit log records "human" rather than a named reviewer. A real service would use single sign-on.
- Editing agent output means editing JSON. A form-based editor would be more accessible.
- The tools use a plain-English summary of the Service Standard and WCAG, not the full documents. Retrieval over the full Service Manual would make reviews more thorough.
- Evaluation uses automatic checks. Judging the quality of the writing still needs a person.

## How I built this

I designed the agents, workflow and safeguards and used AI coding assistants (Claude) to build and test it faster. What worked, what went wrong and what I changed is recorded in [docs/BUILD_LOG.md](docs/BUILD_LOG.md).

## License

MIT
