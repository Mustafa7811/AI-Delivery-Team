"""Automatic quality checks that run before a human reviews an agent's work.

The schema check guarantees the shape of the output. These checks look at the
content, for example "does every user story have at least one test case?".
They do not block the work. They are shown to the human reviewer as passes
or warnings, and the evaluation script uses them to score the agents.

Agents choose their checks by name in their JSON config ("quality_checks").
"""

import json
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def _checklist_ids():
    with open(DATA_DIR / "accessibility_checklist.json", encoding="utf-8") as handle:
        return {c["id"] for c in json.load(handle)["checks"]}


def unique_story_ids(output, previous):
    ids = [s["id"] for s in output.get("user_stories", [])]
    dupes = sorted({i for i in ids if ids.count(i) > 1})
    return (not dupes, "Every user story has a unique ID." if not dupes else f"Duplicate story IDs: {dupes}")


def diagram_is_flowchart(output, previous):
    text = output.get("journey_diagram", "").strip().lower()
    ok = text.startswith(("flowchart", "graph"))
    return (ok, "Journey diagram is a Mermaid flowchart." if ok else "Journey diagram does not start with 'flowchart' or 'graph'.")


def tests_cover_all_stories(output, previous):
    stories = {s["id"] for s in previous.get("analyst", {}).get("user_stories", [])}
    covered = {t["story_id"] for t in output.get("test_cases", [])}
    missing = sorted(stories - covered)
    return (not missing, "Every user story has at least one test case." if not missing else f"Stories with no test case: {missing}")


def story_ids_exist(output, previous):
    stories = {s["id"] for s in previous.get("analyst", {}).get("user_stories", [])}
    unknown = sorted({t["story_id"] for t in output.get("test_cases", [])} - stories)
    return (not unknown, "Every test case links to a real story." if not unknown else f"Test cases link to unknown stories: {unknown}")


def has_accessibility_tests(output, previous):
    count = sum(1 for t in output.get("test_cases", []) if t.get("type") == "accessibility")
    return (count >= 2, f"{count} accessibility test case(s) (at least 2 expected).")


def has_negative_tests(output, previous):
    count = sum(1 for t in output.get("test_cases", []) if t.get("type") == "negative")
    return (count >= 1, f"{count} negative test case(s) (at least 1 expected).")


def valid_checklist_ids(output, previous):
    valid = _checklist_ids()
    bad = sorted({r["checklist_id"] for r in output.get("accessibility_risks", [])} - valid)
    return (not bad, "All accessibility risks cite real checklist IDs." if not bad else f"Unknown checklist IDs cited: {bad}")


def rating_matches_findings(output, previous):
    ratings = [f["rating"] for f in output.get("findings", [])]
    overall = output.get("overall_rating")
    if "red" in ratings and overall == "green":
        return (False, "Overall rating is green but at least one finding is red.")
    return (True, "Overall rating is consistent with the findings.")


def unique_defect_ids(output, previous):
    ids = [d["id"] for d in output.get("defects", [])]
    dupes = sorted({i for i in ids if ids.count(i) > 1})
    return (not dupes, "Every defect has a unique ID." if not dupes else f"Duplicate defect IDs: {dupes}")


def actions_reference_known_defects(output, previous):
    known = {d["id"] for d in previous.get("defect_triage", {}).get("defects", [])}
    unknown = sorted({a["defect_id"] for a in output.get("actions", [])} - known)
    return (not unknown, "Every action links to a triaged defect." if not unknown else f"Actions reference unknown defects: {unknown}")


def hold_if_critical(output, previous):
    defects = previous.get("defect_triage", {}).get("defects", [])
    critical = [d["id"] for d in defects if d.get("severity") == "critical"]
    if critical and output.get("recommendation") == "release":
        return (False, f"Recommends release while critical defects are open: {critical}")
    return (True, "Recommendation is consistent with the severity of open defects.")


CHECKS = {
    "unique_story_ids": unique_story_ids,
    "diagram_is_flowchart": diagram_is_flowchart,
    "tests_cover_all_stories": tests_cover_all_stories,
    "story_ids_exist": story_ids_exist,
    "has_accessibility_tests": has_accessibility_tests,
    "has_negative_tests": has_negative_tests,
    "valid_checklist_ids": valid_checklist_ids,
    "rating_matches_findings": rating_matches_findings,
    "unique_defect_ids": unique_defect_ids,
    "actions_reference_known_defects": actions_reference_known_defects,
    "hold_if_critical": hold_if_critical,
}


def run_checks(agent, output, previous_by_agent):
    """Return a list of {"name", "passed", "message"} for this agent's checks."""
    results = []
    for name in agent.get("quality_checks", []):
        check = CHECKS.get(name)
        if not check:
            results.append({"name": name, "passed": False, "message": f"Unknown check '{name}'."})
            continue
        try:
            passed, message = check(output, previous_by_agent)
        except Exception as error:
            passed, message = False, f"Check failed to run: {error}"
        results.append({"name": name, "passed": bool(passed), "message": message})
    return results
