"""Tools the agents can call.

Each agent is only given the tools listed in its JSON config (least privilege).
Every tool is read-only: agents can look things up but cannot change anything.
Only a human can approve work, so there is no tool for that.
"""

import json
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def _load(name):
    with open(DATA_DIR / name, encoding="utf-8") as handle:
        return json.load(handle)


def lookup_service_standard(point_numbers=None):
    """Return the requested Service Standard points (all of them if none are given)."""
    points = _load("service_standard.json")["points"]
    if point_numbers:
        wanted = {int(n) for n in point_numbers if str(n).isdigit()}
        points = [p for p in points if p["number"] in wanted]
    if not points:
        return "No matching points. Valid point numbers are 1 to 14."
    return "\n".join(f"Point {p['number']}: {p['title']}. {p['summary']}" for p in points)


def get_accessibility_checklist():
    """Return the WCAG 2.2 AA checklist used by this prototype."""
    checks = _load("accessibility_checklist.json")["checks"]
    return "\n".join(f"{c['id']}: {c['check']}" for c in checks)


REGISTRY = {
    "lookup_service_standard": {
        "function": lambda args: lookup_service_standard(args.get("point_numbers")),
        "definition": {
            "name": "lookup_service_standard",
            "description": (
                "Look up points of the GOV.UK Service Standard by number (1 to 14). "
                "Leave point_numbers empty to get all 14 points. Use this before "
                "citing a point, so that your citations are accurate."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "point_numbers": {
                        "type": "array",
                        "items": {"type": "integer", "minimum": 1, "maximum": 14},
                        "description": "Point numbers to look up.",
                    }
                },
            },
        },
    },
    "get_accessibility_checklist": {
        "function": lambda args: get_accessibility_checklist(),
        "definition": {
            "name": "get_accessibility_checklist",
            "description": (
                "Get the WCAG 2.2 AA accessibility checklist used by this team. "
                "Use it to check work for accessibility risks."
            ),
            "input_schema": {"type": "object", "properties": {}},
        },
    },
}


def definitions_for(tool_names):
    """Return the tool definitions for one agent, ignoring unknown names."""
    return [REGISTRY[name]["definition"] for name in tool_names if name in REGISTRY]


def call(name, args, allowed):
    """Run a tool, but only if this agent is allowed to use it."""
    if name not in allowed or name not in REGISTRY:
        return f"Tool '{name}' is not available to this agent.", True
    try:
        return REGISTRY[name]["function"](args or {}), False
    except Exception as error:  # a tool failure should not crash the run
        return f"Tool '{name}' failed: {error}", True
