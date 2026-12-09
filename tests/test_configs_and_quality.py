import json

from delivery_team.config import load_agents, load_teams
from delivery_team.llm import MOCK_DIR
from delivery_team.quality import CHECKS, run_checks
from delivery_team.schema import validate


def test_all_teams_and_agents_load():
    teams = load_teams()
    assert {"discovery", "defect_triage"} <= set(teams)
    assert list(teams)[0] == "discovery"


def test_every_agent_has_a_valid_mock_script():
    for agent_id, agent in load_agents().items():
        script = json.loads((MOCK_DIR / f"{agent_id}.json").read_text())
        submits = [t["submit"] for t in script["turns"] if "submit" in t]
        assert submits, f"{agent_id} mock never submits"
        assert validate(submits[-1], agent["output_schema"]) == [], agent_id


def test_every_quality_check_name_exists():
    for agent in load_agents().values():
        for name in agent.get("quality_checks", []):
            assert name in CHECKS, f"{agent['id']} uses unknown check {name}"


def test_missing_story_coverage_is_caught():
    tester = load_agents()["tester"]
    previous = {"analyst": {"user_stories": [{"id": "US-01"}, {"id": "US-02"}]}}
    output = {"test_cases": [
        {"id": "TC-01", "story_id": "US-01", "type": "accessibility"},
        {"id": "TC-02", "story_id": "US-99", "type": "functional"},
    ]}
    results = {r["name"]: r for r in run_checks(tester, output, previous)}
    assert not results["tests_cover_all_stories"]["passed"]
    assert "US-02" in results["tests_cover_all_stories"]["message"]
    assert not results["story_ids_exist"]["passed"]
    assert not results["has_accessibility_tests"]["passed"]


def test_release_is_flagged_when_critical_defects_are_open():
    advisor = load_agents()["release_advisor"]
    previous = {"defect_triage": {"defects": [{"id": "DEF-01", "severity": "critical"}]}}
    output = {"recommendation": "release", "actions": [{"defect_id": "DEF-01"}]}
    results = {r["name"]: r for r in run_checks(advisor, output, previous)}
    assert not results["hold_if_critical"]["passed"]
    assert results["actions_reference_known_defects"]["passed"]
