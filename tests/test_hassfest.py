"""Translation rules hassfest enforces but the local key checker does not."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

COMPONENT = Path(__file__).resolve().parents[1] / "custom_components" / "eletechsup"
FILES = [COMPONENT / "strings.json", COMPONENT / "translations" / "en.json"]
IDS = ["strings", "en"]

#: The same rule hassfest uses for translation keys.
SLUG = re.compile(r"^(?!.+[_-]{2})(?![_-])[a-z0-9-_]+(?<![_-])$")


def _load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.mark.parametrize("path", FILES, ids=IDS)
def test_state_translation_keys_are_slugs(path: Path) -> None:
    """An enum value such as ``N`` cannot carry a translation; only slugs can."""
    for platform, entities in _load(path)["entity"].items():
        for key, entity in entities.items():
            for state in entity.get("state", {}):
                assert SLUG.match(state), (platform, key, state)


@pytest.mark.parametrize("path", FILES, ids=IDS)
def test_an_issue_has_a_title_and_one_body(path: Path) -> None:
    """Hassfest wants a title, and either a description or a fix flow, not both."""
    for key, issue in _load(path)["issues"].items():
        assert "title" in issue, key
        assert ("description" in issue) != ("fix_flow" in issue), key


@pytest.mark.parametrize("path", FILES, ids=IDS)
def test_fix_flow_steps_have_titles(path: Path) -> None:
    """A repairs dialog without a step title shows a bare step id."""
    for key, issue in _load(path)["issues"].items():
        for step, body in issue.get("fix_flow", {}).get("step", {}).items():
            assert "title" in body, (key, step)
