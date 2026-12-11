
"""Shared simulation state for organiser and visitor dashboards."""

import json
from pathlib import Path

STATE_FILE = Path(__file__).resolve().parent / "shared_state.json"


def save_simulation_tick(tick: int) -> None:
    """Save the organiser's current simulation tick."""
    temporary_file = STATE_FILE.with_suffix(".tmp")

    data = {"sim_tick": int(tick)}

    temporary_file.write_text(
        json.dumps(data),
        encoding="utf-8",
    )

    temporary_file.replace(STATE_FILE)


def load_simulation_tick(default_tick: int) -> int:
    """Read the latest shared simulation tick."""
    try:
        data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        return int(data["sim_tick"])
    except (FileNotFoundError, OSError, ValueError, KeyError, TypeError):
        return int(default_tick)