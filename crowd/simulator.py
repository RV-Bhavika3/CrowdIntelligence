"""Reproducible crowd simulation.

The simulation is a pure function of (tick, seed): the same tick always yields
the same numbers, so values never jump randomly on refresh. Each zone follows a
smooth, event-driven occupancy profile (arrival wave, show plateau, egress)
plus small deterministic variation. Flows are derived from the population
change so that  entering - leaving == change in population  always holds.
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

from .venue import EVENT_LENGTH_MIN, ZONES, Zone, clock_label

DEFAULT_SEED = 2026
START_TICK = 108            # 19:48 - pre-show arrival wave in full swing
DEFAULT_WINDOW = 240        # minutes of history kept for charts and alerts


def _sig(x: float) -> float:
    return 1.0 / (1.0 + math.exp(-x))


def _bump(m: float, centre: float, width: float) -> float:
    return math.exp(-(((m - centre) / width) ** 2))


# Target occupancy (share of operating capacity) by minute of the event.
_PROFILES = {
    "Z01": lambda m: 0.08 + 0.74 * _bump(m, 95, 32),
    "Z02": lambda m: 0.12 + 0.55 * _bump(m, 100, 35) + 0.50 * _bump(m, 255, 22),
    "Z03": lambda m: 0.82 * _sig((m - 85) / 18) * (1 - _sig((m - 238) / 10)) + 0.02,
    "Z04": lambda m: 0.92 * _sig((m - 100) / 14) * (1 - _sig((m - 236) / 9)) + 0.01,
    "Z05": lambda m: 0.18 + 0.50 * _bump(m, 100, 28) + 0.38 * _bump(m, 175, 18),
    "Z06": lambda m: (0.10 + 0.30 * _bump(m, 105, 30)
                      + 0.55 * _bump(m, 178, 14) + 0.25 * _bump(m, 245, 20)),
    "Z07": lambda m: 0.05 + 0.22 * _bump(m, 150, 70),
    "Z08": lambda m: 0.03 + 0.78 * _bump(m, 252, 16),
    "Z09": lambda m: 0.03 + 0.64 * _bump(m, 255, 18),
}


def _noise(zone_index: int, tick: int) -> float:
    """Smooth, deterministic variation (about +/-2% of capacity)."""
    phi = 1.3 * zone_index
    return 0.012 * math.sin(0.55 * tick + phi) + 0.008 * math.sin(1.7 * tick + 2.1 * phi)


def _occupancy_target(zone: Zone, zone_index: int, tick: int) -> float:
    minute = tick % EVENT_LENGTH_MIN
    value = _PROFILES[zone.zone_id](minute) + _noise(zone_index, tick)
    return min(1.0, max(0.0, value))


def simulate_history(end_tick: int, window: int = DEFAULT_WINDOW,
                     seed: int = DEFAULT_SEED) -> pd.DataFrame:
    """Simulate every zone for ticks [end_tick - window, end_tick].

    Returns a long-format DataFrame with columns:
    tick, time, zone_id, zone_name, population, capacity, entering, leaving, speed.
    """
    end_tick = max(0, int(end_tick))
    first = max(0, end_tick - window)
    start = max(0, first - 1)

    rows: list[dict] = []
    for zi, zone in enumerate(ZONES):
        pops = {t: int(round(zone.capacity * _occupancy_target(zone, zi, t)))
                for t in range(start, end_tick + 1)}
        for t in range(first, end_tick + 1):
            pop = pops[t]
            net = pop - pops.get(t - 1, pop)
            rng = np.random.default_rng([seed, zi, t])

            base_leave = (zone.churn * max(pop, 0.02 * zone.capacity)
                          * (1.0 + rng.normal(0.0, 0.06)))
            leaving = max(0, int(round(base_leave)))
            entering = max(0, leaving + net)
            leaving = entering - net            # keeps entering - leaving == net

            occ = pop / zone.capacity
            speed = (zone.free_flow_speed * max(0.08, 1.0 - 0.92 * occ ** 1.6)
                     * (1.0 + rng.normal(0.0, 0.03)))

            rows.append({
                "tick": t,
                "time": clock_label(t),
                "zone_id": zone.zone_id,
                "zone_name": zone.name,
                "population": pop,
                "capacity": zone.capacity,
                "entering": int(entering),
                "leaving": int(leaving),
                "speed": round(float(speed), 2),
            })

    return pd.DataFrame(rows).sort_values(["tick", "zone_id"]).reset_index(drop=True)