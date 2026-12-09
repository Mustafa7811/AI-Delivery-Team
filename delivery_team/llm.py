"""Choose between the real Claude API and the offline mock.

Mock mode is used when MOCK_MODE=1 or when no ANTHROPIC_API_KEY is set.
It replays pre-written responses from mock/, so the whole app and the test
suite can run without an API key and without spending money.
"""

import json
import os
from pathlib import Path
from types import SimpleNamespace

MOCK_DIR = Path(__file__).resolve().parent.parent / "mock"
DEFAULT_MODEL = "claude-sonnet-5-5"


def model_name():
    return os.environ.get("ANTHROPIC_MODEL", DEFAULT_MODEL)


def mock_mode():
    if os.environ.get("MOCK_MODE", "").strip() in ("1", "true", "yes"):
        return True
    return not os.environ.get("ANTHROPIC_API_KEY")


def get_client(agent_id):
    if mock_mode():
        return MockClient(agent_id)
    # Imported here so the app still runs in mock mode without the package.
    from anthropic import Anthropic

    return Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"], max_retries=2, timeout=120)


class MockClient:
    """Pretends to be the Anthropic client by replaying a script of turns."""

    def __init__(self, agent_id):
        path = MOCK_DIR / f"{agent_id}.json"
        if not path.exists():
            raise FileNotFoundError(
                f"No mock script for agent '{agent_id}'. Add mock/{agent_id}.json "
                "or set ANTHROPIC_API_KEY to use the real API."
            )
        with open(path, encoding="utf-8") as handle:
            self.turns = json.load(handle)["turns"]
        self.messages = SimpleNamespace(create=self._create)

    def _create(self, **kwargs):
        # The number of assistant turns so far tells us which scripted turn is next.
        turn_index = sum(1 for m in kwargs["messages"] if m["role"] == "assistant")
        turn = self.turns[min(turn_index, len(self.turns) - 1)]
        if "submit" in turn:
            block = SimpleNamespace(
                type="tool_use", id=f"mock_{turn_index}", name="submit_work", input=turn["submit"]
            )
        else:
            block = SimpleNamespace(
                type="tool_use", id=f"mock_{turn_index}", name=turn["tool"], input=turn.get("input", {})
            )
        return SimpleNamespace(
            content=[block],
            stop_reason="tool_use",
            usage=SimpleNamespace(input_tokens=0, output_tokens=0),
        )
