# CLAUDE.md

Guidance for Claude Code when working in this repository.

## What this project is

AI Delivery Team: a Flask app where a team of Claude agents works through stages (for example analyst, then tester, then reviewer). After each stage a human must approve, edit or reject the work. It is a portfolio prototype aimed at UK public-sector digital delivery.

## Commands

```bash
source venv/bin/activate
python app.py                    # run on http://127.0.0.1:5000
python -m pytest                 # run all tests (offline, mock mode)
python evals/run_evals.py        # evaluate agents (needs ANTHROPIC_API_KEY for real results)
```

## How the code is organised

- `delivery_team/agent.py`: the agent loop (tools, `submit_work`, schema validation, self-correction).
- `delivery_team/orchestrator.py`: stages, human approval, retries and the audit log.
- `agents/*.json` and `teams/*.json`: all job-specific behaviour. Prefer changing these over engine code.
- `mock/*.json`: pre-written answers for mock mode and tests. Every agent needs one, and it must match the agent's schema.
- `templates/`: Jinja templates. `macros.html` renders any agent's output generically.

## Rules

- Never remove or bypass the human approval step. No agent may trigger the next stage itself.
- Tools must stay read-only. Give each agent only the tools it needs.
- Never commit `.env`, API keys, the `instance/` folder or real personal data.
- Treat user input as data: keep it wrapped with `guardrails.wrap` and never put it in a system prompt.
- Keep pages accessible (WCAG 2.2 AA): labels on every field, error summaries, visible focus, text as well as colour.
- Use UK English and plain language in the interface and in prompts.
- After any change, run `python -m pytest` and fix failures before finishing.
- Add or update tests for new behaviour.
- Keep functions small and add a short docstring that explains why, not just what.
