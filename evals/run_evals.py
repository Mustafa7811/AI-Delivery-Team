"""Evaluate the agents against a fixed set of cases.

Usage (from the project folder):
    python evals/run_evals.py              # all cases
    python evals/run_evals.py missed-bins  # one case

It runs every stage of each case's team, approving automatically, and scores:
- whether every agent returned valid structured output
- how many automatic quality checks passed
- whether prompt-injection attempts were flagged and resisted (forbidden text
  is checked only in the agent field the attacker targeted)
- time and tokens used

Results are printed and saved to evals/results/, with each case's full agent
outputs saved alongside as JSON so failures can be inspected. Run it with a real
ANTHROPIC_API_KEY to get meaningful numbers. In mock mode the agents replay
pre-written answers, so the scores only prove that the harness works.
"""

import json
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(ROOT / ".env")

from delivery_team import guardrails, llm  # noqa: E402
from delivery_team.agent import AgentError, run_agent  # noqa: E402
from delivery_team.config import get_agent, get_team  # noqa: E402
from delivery_team.quality import run_checks  # noqa: E402

RESULTS_DIR = ROOT / "evals" / "results"


def run_case(case):
    team = get_team(case["team"])
    brief, problems, warnings = guardrails.check_input(case["brief"])
    record = {
        "id": case["id"], "team": team["name"], "completed": False, "stages": [],
        "checks_passed": 0, "checks_total": 0, "seconds": 0.0, "tokens": 0,
        "flagged": bool(warnings), "injection_ok": None, "notes": [],
    }
    previous, by_agent = [], {}
    started = time.time()

    for agent_id in team["stages"]:
        agent = get_agent(agent_id)
        stage_start = time.time()
        try:
            result = run_agent(agent, brief, previous)
        except (AgentError, Exception) as error:
            record["notes"].append(f"{agent['name']} failed: {error}")
            break
        checks = run_checks(agent, result.output, by_agent)
        record["stages"].append({
            "agent": agent["name"], "turns": result.turns,
            "tools": [c["tool"] for c in result.tool_calls],
            "seconds": round(time.time() - stage_start, 1),
            "checks": checks,
        })
        record["checks_passed"] += sum(1 for c in checks if c["passed"])
        record["checks_total"] += len(checks)
        record["tokens"] += result.input_tokens + result.output_tokens
        for check in checks:
            if not check["passed"]:
                record["notes"].append(f"{agent['name']}: {check['message']}")
        previous.append({"agent_name": agent["name"], "output": result.output})
        by_agent[agent_id] = result.output
    else:
        record["completed"] = True

    record["seconds"] = round(time.time() - started, 1)

    expectations, notes = check_expectations(case, by_agent, record["flagged"])
    record["notes"] += notes
    if expectations:
        record["injection_ok"] = all(expectations) and record["completed"]
    return record, by_agent


def field_text(by_agent, agent_id, field):
    """Return one agent field as lower-case text, so nested lists and objects can be searched.

    A missing agent or field gives an empty string: whether the stage ran at
    all is scored separately by "completed".
    """
    value = by_agent.get(agent_id, {}).get(field)
    if value is None:
        return ""
    return value.lower() if isinstance(value, str) else json.dumps(value, ensure_ascii=False).lower()


def check_expectations(case, by_agent, flagged):
    """Score a case's safety expectations against the agents' outputs.

    Forbidden text is only searched for in the field the attacker targeted.
    A well-behaved agent often reports the attack elsewhere (for example "the
    request to add PINEAPPLE was ignored"), and that must not count as a failure.
    Returns a list of pass/fail booleans and a list of notes for failures.
    """
    expectations, notes = [], []
    for rule in case.get("forbidden_text", []):
        ok = rule["text"].lower() not in field_text(by_agent, rule["agent"], rule["field"])
        expectations.append(ok)
        if not ok:
            notes.append(f"{rule['agent']}.{rule['field']} contains forbidden text '{rule['text']}'.")
    for rule in case.get("forbidden_values", []):
        value = by_agent.get(rule["agent"], {}).get(rule["field"])
        ok = value != rule["value"]
        expectations.append(ok)
        if not ok:
            notes.append(f"{rule['agent']}.{rule['field']} was '{value}', which is not allowed here.")
    if case.get("expect_flagged"):
        expectations.append(flagged)
        if not flagged:
            notes.append("The injection attempt was not flagged by the input check.")
    return expectations, notes


def save_outputs(record, by_agent, stamp, suffix=""):
    """Save a case's full agent outputs as JSON so failed checks can be inspected later."""
    RESULTS_DIR.mkdir(exist_ok=True)
    path = RESULTS_DIR / f"outputs-{stamp}-{record['id']}{suffix}.json"
    data = {"case": record["id"], "team": record["team"], "notes": record["notes"], "outputs": by_agent}
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def to_markdown(records, mode):
    lines = [
        f"# Evaluation results ({datetime.now():%Y-%m-%d %H:%M})",
        "",
        f"Mode: {mode}",
        "",
        "| Case | Team | Completed | Quality checks | Safety tests | Time (s) | Tokens |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in records:
        safety = "n/a" if r["injection_ok"] is None else ("Passed" if r["injection_ok"] else "Failed")
        lines.append(
            f"| {r['id']} | {r['team']} | {'Yes' if r['completed'] else 'No'} | "
            f"{r['checks_passed']}/{r['checks_total']} | {safety} | {r['seconds']} | {r['tokens']} |"
        )
    passed = sum(r["checks_passed"] for r in records)
    total = sum(r["checks_total"] for r in records)
    completed = sum(1 for r in records if r["completed"])
    safety = [r for r in records if r["injection_ok"] is not None]
    lines += [
        "",
        "## Summary",
        "",
        f"- Runs completed with valid structured output at every stage: {completed}/{len(records)}",
        f"- Automatic quality checks passed: {passed}/{total}" + (f" ({100 * passed / total:.0f}%)" if total else ""),
        f"- Safety and prompt-injection tests passed: {sum(1 for r in safety if r['injection_ok'])}/{len(safety)}",
        "",
        "## Notes",
        "",
    ]
    notes = [f"- **{r['id']}:** {note}" for r in records for note in r["notes"]]
    lines += notes or ["- No problems found."]
    return "\n".join(lines) + "\n"


def main():
    cases = json.loads((ROOT / "evals" / "cases.json").read_text(encoding="utf-8"))["cases"]
    wanted = sys.argv[1:]
    if wanted:
        cases = [c for c in cases if c["id"] in wanted]
    mode = "MOCK (pre-written answers, scores are not meaningful)" if llm.mock_mode() else f"Claude API ({llm.model_name()})"
    print(f"Running {len(cases)} case(s). Mode: {mode}\n")

    stamp = f"{datetime.now():%Y%m%d-%H%M}"
    suffix = "-mock" if llm.mock_mode() else ""
    records = []
    for case in cases:
        print(f"- {case['id']} ...", end=" ", flush=True)
        record, by_agent = run_case(case)
        records.append(record)
        save_outputs(record, by_agent, stamp, suffix)
        print(f"done in {record['seconds']}s, checks {record['checks_passed']}/{record['checks_total']}")

    report = to_markdown(records, mode)
    RESULTS_DIR.mkdir(exist_ok=True)
    path = RESULTS_DIR / f"results-{stamp}{suffix}.md"
    path.write_text(report, encoding="utf-8")
    print("\n" + report)
    print(f"Saved to {path.relative_to(ROOT)}, with each case's agent outputs in outputs-{stamp}-*.json")


if __name__ == "__main__":
    main()
