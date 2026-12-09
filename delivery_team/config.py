"""Load agent and team definitions from JSON files.

This is what makes the system adaptable: to give the engine a new job,
add agent files to agents/ and a team file to teams/. No Python changes.
"""

import json
from pathlib import Path

from .tools import REGISTRY

ROOT = Path(__file__).resolve().parent.parent
AGENTS_DIR = ROOT / "agents"
TEAMS_DIR = ROOT / "teams"

AGENT_FIELDS = ["id", "name", "role_summary", "system_prompt", "output_schema"]
TEAM_FIELDS = ["id", "name", "description", "input_label", "stages"]


class ConfigError(Exception):
    pass


def _read_folder(folder):
    items = {}
    for path in sorted(folder.glob("*.json")):
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
        if data.get("id") != path.stem:
            raise ConfigError(f"{path.name}: 'id' must match the file name ({path.stem}).")
        items[data["id"]] = data
    return items


def load_agents():
    agents = _read_folder(AGENTS_DIR)
    for agent_id, agent in agents.items():
        missing = [f for f in AGENT_FIELDS if f not in agent]
        if missing:
            raise ConfigError(f"Agent '{agent_id}' is missing: {', '.join(missing)}")
        unknown_tools = [t for t in agent.get("tools", []) if t not in REGISTRY]
        if unknown_tools:
            raise ConfigError(f"Agent '{agent_id}' uses unknown tools: {unknown_tools}")
        if agent["output_schema"].get("type") != "object":
            raise ConfigError(f"Agent '{agent_id}': output_schema must be an object.")
        agent.setdefault("tools", [])
        agent.setdefault("max_tokens", 4000)
        agent.setdefault("display", {})
    return agents


def load_teams():
    agents = load_agents()
    teams = _read_folder(TEAMS_DIR)
    for team_id, team in teams.items():
        missing = [f for f in TEAM_FIELDS if f not in team]
        if missing:
            raise ConfigError(f"Team '{team_id}' is missing: {', '.join(missing)}")
        unknown = [s for s in team["stages"] if s not in agents]
        if unknown:
            raise ConfigError(f"Team '{team_id}' uses unknown agents: {unknown}")
        if not team["stages"]:
            raise ConfigError(f"Team '{team_id}' needs at least one stage.")
    return dict(sorted(teams.items(), key=lambda item: (item[1].get("order", 99), item[0])))


def get_team(team_id):
    teams = load_teams()
    if team_id not in teams:
        raise ConfigError(f"Unknown team '{team_id}'.")
    return teams[team_id]


def get_agent(agent_id):
    agents = load_agents()
    if agent_id not in agents:
        raise ConfigError(f"Unknown agent '{agent_id}'.")
    return agents[agent_id]
