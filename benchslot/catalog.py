"""Read the fictional policy handbook and schedule through bounded tools."""
import json
import re
from pathlib import Path

from .guards import check_output

DATA = Path(__file__).resolve().parents[1] / "data"
ACTIVITIES = ("textiles", "cycles", "housewares")


class ToolError(Exception):
    """A local tool failed or a record failed validation."""


def read_record(root, filename, key):
    try:
        path = root / filename
        with path.open("rb") as stream:
            raw = stream.read(16_385)
        if len(raw) > 16_384:
            raise ValueError("oversized data")
        data = json.loads(raw)
        value = data.get(key)
        if value is not None and not isinstance(value, dict):
            raise ValueError("invalid record")
        return value
    except (OSError, ValueError, AttributeError, RecursionError) as exc:
        raise ToolError("The local data file could not be read.") from exc


def find_policy(root, activity):
    """Retrieve one policy by the model's activity classification."""
    row = read_record(root, "handbook.json", activity)
    if row is None:
        raise ToolError("No handbook entry is available for this activity.")
    source, guidance = row.get("source"), row.get("guidance")
    if not isinstance(source, str) or not re.fullmatch(r"H-[0-9]{2}", source):
        raise ToolError("The handbook source ID is invalid.")
    if (
        not isinstance(guidance, str) or not guidance
        or len(guidance.encode("utf-8")) > 260 or not check_output(guidance)
    ):
        raise ToolError("The handbook text failed the output guard.")
    return source, guidance


def check_slot(root, slot):
    """Retrieve a schedule slot and validate its activity, status and citation."""
    row = read_record(root, "schedule.json", slot)
    if row is None:
        return None
    source, label = row.get("source"), row.get("label")
    if (
        source != f"S-{slot}"
        or not isinstance(label, str)
        or not re.fullmatch(r"(Saturday|Sunday) (?:[01][0-9]|2[0-3]):[0-5][0-9]", label)
        or row.get("activity") not in ACTIVITIES
        or type(row.get("open")) is not bool
    ):
        raise ToolError("The schedule record failed validation.")
    return row
