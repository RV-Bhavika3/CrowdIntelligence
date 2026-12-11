"""Venue geometry, zone definitions and movement links.

This module is the single source of truth for the floor-plan coordinate system.
Coordinates are in abstract plan units: x runs 0-100 (left to right) and
y runs 0-70 (entrance at the bottom, stage at the top).
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from functools import lru_cache

Point = tuple[float, float]

# --------------------------------------------------------------------------- #
# Event configuration
# --------------------------------------------------------------------------- #
EVENT_NAME = "LIVE CONCERT – BENGALURU"
EVENT_START_HOUR = 18          # simulation minute 0 == 18:00
EVENT_LENGTH_MIN = 300         # 18:00 -> 23:00, then the simulation loops
SHOW_START_MIN = 120           # 20:00
SHOW_END_MIN = 240             # 22:00


def clock_label(tick: int) -> str:
    """Wall-clock label (HH:MM) for a simulation tick (1 tick = 1 minute)."""
    minute = EVENT_START_HOUR * 60 + (int(tick) % EVENT_LENGTH_MIN)
    return f"{minute // 60:02d}:{minute % 60:02d}"


def event_phase(tick: int) -> str:
    minute = int(tick) % EVENT_LENGTH_MIN
    if minute < SHOW_START_MIN:
        return "Pre-show · gates open"
    if minute < SHOW_END_MIN:
        return "Show in progress"
    return "Post-show · egress"


def minutes_to_next_milestone(tick: int) -> str:
    minute = int(tick) % EVENT_LENGTH_MIN
    if minute < SHOW_START_MIN:
        return f"Show starts in {SHOW_START_MIN - minute} min"
    if minute < SHOW_END_MIN:
        return f"Show ends in {SHOW_END_MIN - minute} min"
    return f"Venue closes in {EVENT_LENGTH_MIN - minute} min"


# --------------------------------------------------------------------------- #
# Data classes
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class Zone:
    zone_id: str
    name: str
    short_label: str            # label on the blueprint (may contain <br>)
    description: str
    polygon: tuple[Point, ...]
    capacity: int               # maximum operating capacity (people)
    free_flow_speed: float      # m/s when the zone is empty
    churn: float                # share of occupants moving on per minute
    label_xy: Point
    dot_xy: Point
    bar_xy: Point | None
    bar_width: float


@dataclass(frozen=True)
class Flow:
    """A movement link drawn as one or more arrows on the blueprint."""
    flow_id: str
    basis_zone: str             # zone whose rate drives arrow intensity
    basis: str                  # "leaving" or "entering"
    share: float                # fraction of the basis rate on this link
    segments: tuple[tuple[Point, Point], ...]
    kind: str                   # "inbound" | "internal" | "outbound"


# --------------------------------------------------------------------------- #
# Geometry helpers
# --------------------------------------------------------------------------- #
def _stage_pit_polygon() -> tuple[Point, ...]:
    """Stage-front pit: flat edge at the stage, curved (semi-elliptical) front."""
    cx, cy, rx, ry = 50.0, 56.0, 22.0, 9.0
    pts: list[Point] = [(28.0, 66.0), (72.0, 66.0), (72.0, 56.0)]
    steps = 16
    for i in range(1, steps):
        ang = math.pi * i / steps
        pts.append((cx + rx * math.cos(ang), cy - ry * math.sin(ang)))
    pts.append((28.0, 56.0))
    return tuple(pts)


def point_in_polygon(x: float, y: float, poly: tuple[Point, ...]) -> bool:
    inside = False
    n = len(poly)
    j = n - 1
    for i in range(n):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if (yi > y) != (yj > y):
            x_cross = (xj - xi) * (y - yi) / (yj - yi) + xi
            if x < x_cross:
                inside = not inside
        j = i
    return inside


def polygon_centroid(poly: tuple[Point, ...]) -> Point:
    area = cx = cy = 0.0
    n = len(poly)
    for i in range(n):
        x0, y0 = poly[i]
        x1, y1 = poly[(i + 1) % n]
        cross = x0 * y1 - x1 * y0
        area += cross
        cx += (x0 + x1) * cross
        cy += (y0 + y1) * cross
    area *= 0.5
    if abs(area) < 1e-9:
        return (sum(p[0] for p in poly) / n, sum(p[1] for p in poly) / n)
    return (cx / (6.0 * area), cy / (6.0 * area))


def inset_polygon(poly: tuple[Point, ...], factor: float) -> tuple[Point, ...]:
    """Scale a polygon about its centroid (used for the inner architectural outline)."""
    cx, cy = polygon_centroid(poly)
    return tuple((cx + (x - cx) * factor, cy + (y - cy) * factor) for x, y in poly)


# --------------------------------------------------------------------------- #
# Zones
# --------------------------------------------------------------------------- #
ZONES: tuple[Zone, ...] = (
    Zone(
        "Z01", "Main Entrance", "MAIN ENTRANCE",
        "Public arrival gates, ticket scanning and security screening.",
        ((34, 2), (66, 2), (66, 5), (62, 8), (38, 8), (34, 5)),
        1500, 1.10, 0.12, (50, 5.8), (36.4, 6.0), (50, 3.5), 20.0,
    ),
    Zone(
        "Z02", "Central Corridor", "CENTRAL CORRIDOR",
        "Main concourse linking the entrance, audience area and both exits.",
        ((22, 12), (24, 10), (76, 10), (78, 12), (78, 16), (76, 18), (24, 18), (22, 16)),
        2000, 1.35, 0.15, (50, 14.7), (26, 16), (50, 11.6), 22.0,
    ),
    Zone(
        "Z03", "Main Audience Area", "MAIN AUDIENCE AREA",
        "General standing area facing the stage.",
        ((22, 25), (30, 44), (70, 44), (78, 25), (74, 22), (26, 22)),
        12000, 0.90, 0.03, (50, 36.5), (33, 41), (50, 30.5), 26.0,
    ),
    Zone(
        "Z04", "Main Stage", "MAIN STAGE",
        "Stage-front pit directly in front of the main stage.",
        _stage_pit_polygon(),
        3000, 0.70, 0.02, (50, 54.2), (30.5, 64), (50, 50.6), 18.0,
    ),
    Zone(
        "Z05", "Food Court", "FOOD COURT",
        "Food and beverage stalls with seating.",
        ((4, 24), (18, 24), (18, 50), (12, 58), (4, 58)),
        2000, 0.80, 0.10, (11, 46), (6.4, 55), (11, 42.2), 9.0,
    ),
    Zone(
        "Z06", "Restrooms", "RESTROOMS",
        "Restroom block on the east side of the audience area.",
        ((82, 24), (96, 24), (96, 38), (92, 42), (82, 42)),
        600, 0.90, 0.15, (89, 37.5), (84.3, 40.2), (89, 33), 9.0,
    ),
    Zone(
        "Z07", "Medical Assistance", "MEDICAL<br>ASSISTANCE",
        "First-aid post and medical response point.",
        ((82, 48), (96, 48), (96, 62), (86, 62), (82, 58)),
        150, 1.00, 0.08, (89.5, 55.6), (93.4, 59.8), (89, 50.6), 9.0,
    ),
    Zone(
        "Z08", "Exit A", "EXIT A",
        "West emergency and egress exit.",
        ((5, 6), (19, 6), (19, 17), (5, 17)),
        800, 1.30, 0.20, (12, 13.2), (7.3, 15.4), (12, 8.4), 9.0,
    ),
    Zone(
        "Z09", "Exit B", "EXIT B",
        "East emergency and egress exit.",
        ((81, 6), (95, 6), (95, 17), (81, 17)),
        800, 1.30, 0.20, (88, 13.2), (92.7, 15.4), (88, 8.4), 9.0,
    ),
)

ZONE_BY_ID: dict[str, Zone] = {z.zone_id: z for z in ZONES}
ZONE_IDS: tuple[str, ...] = tuple(z.zone_id for z in ZONES)
TOTAL_CAPACITY: int = sum(z.capacity for z in ZONES)


def zone_at(x: float, y: float) -> str | None:
    """Return the zone id containing a plan coordinate, or None."""
    for zone in ZONES:
        if point_in_polygon(x, y, zone.polygon):
            return zone.zone_id
    return None


@lru_cache(maxsize=1)
def hit_points() -> tuple[tuple[str, float, float], ...]:
    """Dense grid of points inside every zone; used as invisible click targets."""
    step = 1.8
    out: list[tuple[str, float, float]] = []
    for zone in ZONES:
        xs = [p[0] for p in zone.polygon]
        ys = [p[1] for p in zone.polygon]
        x = min(xs) + step / 2
        while x <= max(xs):
            y = min(ys) + step / 2
            while y <= max(ys):
                if point_in_polygon(x, y, zone.polygon):
                    out.append((zone.zone_id, round(x, 2), round(y, 2)))
                y += step
            x += step
    return tuple(out)


# --------------------------------------------------------------------------- #
# Architectural geometry (walls, doors, pathways, stage fittings)
# --------------------------------------------------------------------------- #
VENUE_OUTLINE: tuple[Point, ...] = (
    (5, 1), (95, 1), (99, 5), (99, 65), (95, 69), (5, 69), (1, 65), (1, 5),
)

# Wall polylines with gaps left for the three doors.
WALL_PATHS: tuple[tuple[Point, ...], ...] = (
    ((56, 1), (95, 1), (99, 5), (99, 8)),
    ((99, 14), (99, 65), (95, 69), (5, 69), (1, 65), (1, 14)),
    ((1, 8), (1, 5), (5, 1), (44, 1)),
)

DOOR_FRAMES: tuple[tuple[Point, Point], ...] = (
    ((44, 0.2), (44, 1.8)), ((56, 0.2), (56, 1.8)),
    ((98.2, 8), (99.8, 8)), ((98.2, 14), (99.8, 14)),
    ((0.2, 8), (1.8, 8)), ((0.2, 14), (1.8, 14)),
)

PATHWAYS: tuple[tuple[Point, ...], ...] = (
    ((40, 8), (60, 8), (60, 10), (40, 10)),
    ((33, 18), (43, 18), (43, 22), (33, 22)),
    ((57, 18), (67, 18), (67, 22), (57, 22)),
    ((44, 44), (56, 44), (56, 47.2), (44, 47.2)),
    ((18, 30), (26, 30), (26, 38), (18, 38)),
    ((74, 28), (82, 28), (82, 36.5), (74, 36.5)),
    ((72, 42), (76, 41), (84, 48), (81, 50.5)),
    ((19, 12), (22, 12), (22, 16), (19, 16)),
    ((78, 12), (81, 12), (81, 16), (78, 16)),
)

STAGE_PLATFORM: tuple[Point, ...] = ((33, 59.5), (67, 59.5), (67, 65), (33, 65))
SPEAKER_STACKS: tuple[tuple[float, float, float, float], ...] = (
    (29.2, 60.2, 31.6, 64.6),
    (68.4, 60.2, 70.8, 64.6),
)
FOH_DESK: tuple[float, float, float, float] = (46.0, 23.6, 54.0, 26.0)

# --------------------------------------------------------------------------- #
# Movement links (arrow intensity is driven by simulated flow rates)
# --------------------------------------------------------------------------- #
FLOWS: tuple[Flow, ...] = (
    Flow("in_gate", "Z01", "entering", 1.0,
         (((47, -3.5), (47, 2.3)), ((53, -3.5), (53, 2.3))), "inbound"),
    Flow("ent_corr", "Z01", "leaving", 1.0,
         (((41, 6.2), (41, 12.8)), ((59, 6.2), (59, 12.8))), "internal"),
    Flow("corr_aud", "Z02", "leaving", 0.70,
         (((38, 16.5), (38, 26)), ((62, 16.5), (62, 26))), "internal"),
    Flow("aud_pit", "Z03", "leaving", 0.35,
         (((46, 40), (46, 48.6)), ((54, 40), (54, 48.6))), "internal"),
    Flow("aud_food", "Z03", "leaving", 0.30, (((26, 33), (15, 33)),), "internal"),
    Flow("food_aud", "Z05", "leaving", 0.90, (((15, 36), (27, 36)),), "internal"),
    Flow("aud_rest", "Z03", "leaving", 0.20, (((74, 31), (83.5, 31)),), "internal"),
    Flow("rest_aud", "Z06", "leaving", 0.90, (((83.5, 34), (75, 34)),), "internal"),
    Flow("aud_med", "Z03", "leaving", 0.03, (((72, 43), (83, 49.5)),), "internal"),
    Flow("corr_exit_a", "Z02", "leaving", 0.25, (((27, 15.5), (17.5, 15.5)),), "internal"),
    Flow("corr_exit_b", "Z02", "leaving", 0.25, (((73, 15.5), (82.5, 15.5)),), "internal"),
    Flow("out_a", "Z08", "leaving", 1.0, (((6, 10.2), (-1.8, 10.2)),), "outbound"),
    Flow("out_b", "Z09", "leaving", 1.0, (((94, 10.2), (101.8, 10.2)),), "outbound"),
)