# Adapting the engine to a new job

The engine does not know what a business analyst or a tester is. It only knows how to run a list of agents, give each one its tools, check its output and wait for a human. Everything job-specific lives in JSON files.

## 1. Create the agents

Add one file per agent to `agents/`. The file name must match the `id`.

```json
{
  "id": "research_synthesiser",
  "name": "Research Synthesiser agent",
  "role_summary": "Groups user research notes into themes and pain points.",
  "tools": [],
  "max_tokens": 3000,
  "quality_checks": [],
  "system_prompt": "You are a user researcher... (what the agent does and the rules it must follow)",
  "output_schema": {
    "type": "object",
    "required": ["themes", "pain_points"],
    "properties": {
      "themes": {"type": "array", "minItems": 2, "items": {"type": "string"}},
      "pain_points": {"type": "array", "items": {"type": "string"}}
    }
  },
  "display": {}
}
```

- **tools:** choose from the read-only tools in `delivery_team/tools.py`. Leave the list empty if the agent does not need any.
- **output_schema:** the exact JSON the agent must return. The web page and the Markdown export display it automatically.
- **display (optional):** `"mermaid": ["field"]` draws a diagram, `"code": ["field"]` shows a code block, and `"rating": ["field"]` shows a coloured tag.

## 2. Create the team

Add a file to `teams/`:

```json
{
  "id": "user_research",
  "order": 3,
  "name": "User research team",
  "description": "What the team produces, in one or two sentences.",
  "input_label": "Paste your interview notes",
  "input_hint": "Remove names and personal details first.",
  "example_input": "An example input to try.",
  "stages": ["research_synthesiser", "next_agent_id"]
}
```

Restart the app and the new team appears on the home page.

## 3. Add a mock script (so tests and mock mode work)

Add `mock/<agent_id>.json` with an example answer:

```json
{"turns": [{"submit": { ...an output that matches the schema... }}]}
```

The test `test_every_agent_has_a_valid_mock_script` checks that it matches the schema.

## 4. Optional: add quality checks

Write a function in `delivery_team/quality.py` that returns `(passed, message)`, add it to `CHECKS`, and list its name in the agent's `quality_checks`.

## 5. Run the tests

```bash
python -m pytest
```

## A prompt you can give Claude Code

> Read CLAUDE.md and docs/ADAPTING.md. Add a new team called "User research team" with two agents: a Research Synthesiser that groups anonymised interview notes into themes, pain points and quotes, and an Opportunity Writer that turns approved themes into "How might we" statements and candidate user stories. Follow the existing JSON format, add mock scripts and one quality check that every user story links to a theme. Do not change the engine code. Run the tests and show me the results.
