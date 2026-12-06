"""Translation keys must match between strings.json and every translation file."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from scripts.check_translations import compare, flatten, placeholders

ROOT = Path(__file__).resolve().parents[1]
ANALOG_KEYS = ("analog_current", "analog_voltage", "temperature", "temperature_channel")
LIMIT_ATTRIBUTES = ("nominal_min", "nominal_max", "out_of_range")


def test_repository_translations_match() -> None:
    """The shipped translations carry the same keys as the source strings."""
    result = subprocess.run(
        [sys.executable, "scripts/check_translations.py"],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    assert "keys match" in result.stdout


def test_flatten_turns_a_tree_into_dotted_keys() -> None:
    """Nested sections become dotted paths, which is what the field names use."""
    tree = {"config": {"step": {"user": {"title": "T"}}, "error": {"x": "Y"}}}
    assert flatten(tree) == {
        "config.step.user.title": "T",
        "config.error.x": "Y",
    }


def test_compare_reports_missing_extra_and_placeholders() -> None:
    """Every kind of drift is named separately, so the author knows what to fix."""
    reference = {"a": "Hi {name}", "b": "B", "c": "C"}
    candidate = {"a": "Привет {name}", "b": "B2", "d": "D"}
    missing, extra, mismatched = compare(reference, candidate)
    assert missing == ["c"]
    assert extra == ["d"]
    assert mismatched == []
    assert compare({"a": "{x}"}, {"a": "{y}"})[2] == ["a"]


def test_placeholders_ignore_text_around_them() -> None:
    """Only the braces matter, not the surrounding words."""
    assert placeholders("Relay {channel} of {count}") == {"channel", "count"}


def test_the_marking_step_does_not_mention_a_product_id() -> None:
    """A family without the register must not promise a Product ID value."""
    for name in ("strings.json", "translations/en.json", "translations/ru.json"):
        tree = json.loads((ROOT / "custom_components/eletechsup" / name).read_text("utf-8"))
        description = tree["config"]["step"]["model_by_marking"]["description"]
        assert "product ID" not in description.lower()
        assert "Product ID" not in description


def test_analog_attribute_labels_are_translated() -> None:
    """The limit attributes carry a label in every language, while keys stay stable."""
    for name in ("strings.json", "translations/en.json", "translations/ru.json"):
        tree = json.loads((ROOT / "custom_components/eletechsup" / name).read_text("utf-8"))
        for key in ANALOG_KEYS:
            attributes = tree["entity"]["sensor"][key]["state_attributes"]
            assert tuple(attributes) == LIMIT_ATTRIBUTES

    russian = json.loads(
        (ROOT / "custom_components/eletechsup/translations/ru.json").read_text("utf-8")
    )
    labels = russian["entity"]["sensor"]["temperature"]["state_attributes"]
    assert labels["nominal_min"]["name"] == "Номинальный минимум"
    assert labels["out_of_range"]["name"] == "Вне диапазона"
