import copy
import os
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# Tests always run offline in mock mode, before the app is imported.
os.environ["MOCK_MODE"] = "1"
os.environ.setdefault("DATABASE_PATH", str(ROOT / "instance" / "test-import.db"))


@pytest.fixture(autouse=True)
def fresh_database(tmp_path, monkeypatch):
    monkeypatch.setenv("MOCK_MODE", "1")
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "test.db"))
    from delivery_team import db

    db.init_db()
    yield


@pytest.fixture
def client():
    from app import app

    app.config["TESTING"] = True
    with app.test_client() as test_client:
        yield test_client


def csrf_from(response):
    import re

    match = re.search(r'name="csrf_token" value="([^"]+)"', response.get_data(as_text=True))
    assert match, "No CSRF token found on the page"
    return match.group(1)


class ScriptedClient:
    """A fake Anthropic client that returns a fixed list of responses in order.

    Each response is a list of blocks, or a (blocks, stop_reason) pair when a
    test needs a stop reason other than "tool_use", such as "max_tokens".
    """

    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []
        self.messages = SimpleNamespace(create=self._create)

    def _create(self, **kwargs):
        self.calls.append(copy.deepcopy(kwargs))
        blocks, stop_reason = self.responses.pop(0), "tool_use"
        if isinstance(blocks, tuple):
            blocks, stop_reason = blocks
        return SimpleNamespace(
            content=blocks, stop_reason=stop_reason, usage=SimpleNamespace(input_tokens=10, output_tokens=5)
        )


def tool_use(name, data, block_id="t1"):
    return SimpleNamespace(type="tool_use", id=block_id, name=name, input=data)


def text(value):
    return SimpleNamespace(type="text", text=value)
