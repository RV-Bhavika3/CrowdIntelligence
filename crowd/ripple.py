
"""Crowd Ripple Intelligence - rule-based congestion exposure engine."""

from __future__ import annotations

from collections import deque

import pandas as pd

from . import venue


FLOW_TARGETS = {
    "ent_corr": "Z02",
    "corr_aud": "Z03",
    "aud_pit": "Z04",
    "aud_food": "Z05",
    "food_aud": "Z03",
    "aud_rest": "Z06",
    "rest_aud": "Z03",
    "aud_med": "Z07",
    "corr_exit_a": "Z08",
    "corr_exit_b": "Z09",
}

MAX_RIPPLE_DEPTH = 2
RIPPLE_DECAY = 0.72
CONGESTION_THRESHOLD = 0.60


def _clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, float(value)))


def _risk_level(score: float) -> str:
    if score >= 70:
        return "CRITICAL"
    if score >= 50:
        return "HIGH"
    if score >= 30:
        return "WATCH"
    return "LOW"


def _source_risk_level(occupancy: float) -> str:
    """Classify source risk using the same occupancy thresholds as analytics."""
    if occupancy >= 0.90:
        return "CRITICAL"
    if occupancy >= 0.75:
        return "HIGH"
    if occupancy >= 0.60:
        return "WATCH"
    return "LOW"


def _suggest_action(level: str) -> str:
    actions = {
        "CRITICAL": (
            "Prioritise this zone. Deploy crowd-management staff, "
            "assess incoming movement and coordinate an immediate response."
        ),
        "HIGH": (
            "Place crowd-management staff in the area, monitor incoming "
            "movement and keep walking paths clear."
        ),
        "WATCH": (
            "Monitor occupancy and movement closely. Prepare staff "
            "to respond if congestion increases."
        ),
        "LOW": (
            "Continue routine monitoring and maintain clear walking paths."
        ),
    }
    return actions[level]


def _latest_zone_data(history: pd.DataFrame) -> dict[str, dict]:
    required = {
        "tick", "zone_id", "population", "capacity",
        "entering", "leaving", "speed",
    }
    missing = required.difference(history.columns)

    if missing:
        raise ValueError(
            "History is missing required columns: "
            + ", ".join(sorted(missing))
        )

    if history.empty:
        raise ValueError("History is empty. No ripple analysis is possible.")

    latest = (
        history.sort_values("tick")
        .groupby("zone_id", as_index=False)
        .tail(1)
    )

    result = {}

    for row in latest.to_dict("records"):
        zone_id = row["zone_id"]

        if zone_id not in venue.ZONE_BY_ID:
            continue

        capacity = max(1, int(row["capacity"]))
        population = max(0, int(row["population"]))
        occupancy = _clamp(population / capacity)

        result[zone_id] = {
            "zone_id": zone_id,
            "zone_name": venue.ZONE_BY_ID[zone_id].name,
            "population": population,
            "capacity": capacity,
            "occupancy": occupancy,
            "remaining_capacity": max(0, capacity - population),
            "entering": max(0, int(row["entering"])),
            "leaving": max(0, int(row["leaving"])),
            "net_movement": int(row["entering"]) - int(row["leaving"]),
            "speed": float(row["speed"]),
            "tick": int(row["tick"]),
        }

    return result


def get_zone_network() -> dict:
    """Return all venue zones and directed internal movement links."""
    nodes = [
        {
            "zone_id": zone.zone_id,
            "name": zone.name,
            "capacity": zone.capacity,
        }
        for zone in venue.ZONES
    ]

    edges = []

    for flow in venue.FLOWS:
        target = FLOW_TARGETS.get(flow.flow_id)

        if target is None:
            continue

        edges.append({
            "flow_id": flow.flow_id,
            "source": flow.basis_zone,
            "target": target,
            "basis": flow.basis,
            "share": float(flow.share),
        })

    return {"nodes": nodes, "edges": edges}


def _edge_strength(edge: dict, source_data: dict) -> float:
    if edge["basis"] == "entering":
        movement = source_data["entering"]
    else:
        movement = source_data["leaving"]

    weighted_flow = movement * edge["share"]
    reference_flow = max(1.0, source_data["capacity"] * 0.02)

    return _clamp(weighted_flow / reference_flow)


def analyse_ripple(
    history: pd.DataFrame,
    source_zone_id: str,
    max_depth: int = MAX_RIPPLE_DEPTH,
) -> dict:
    """Analyse potential congestion exposure from a selected source zone."""

    if source_zone_id not in venue.ZONE_BY_ID:
        raise ValueError(f"Unknown source zone: {source_zone_id}")

    max_depth = max(1, min(int(max_depth), 3))
    zone_data = _latest_zone_data(history)

    if source_zone_id not in zone_data:
        raise ValueError(
            f"No simulation data is available for {source_zone_id}."
        )

    network = get_zone_network()
    source_data = zone_data[source_zone_id]

    source_pressure = _clamp(
        (source_data["occupancy"] - CONGESTION_THRESHOLD)
        / (1.0 - CONGESTION_THRESHOLD)
    )

    outgoing = {}

    for edge in network["edges"]:
        outgoing.setdefault(edge["source"], []).append(edge)

    best_exposure = {}
    queue = deque([
        (source_zone_id, source_pressure, 0, [source_zone_id])
    ])

    while queue:
        current_id, incoming_pressure, depth, path = queue.popleft()

        if depth >= max_depth or incoming_pressure <= 0:
            continue

        current_data = zone_data.get(current_id)

        if current_data is None:
            continue

        for edge in outgoing.get(current_id, []):
            target_id = edge["target"]

            if target_id in path or target_id not in zone_data:
                continue

            target_data = zone_data[target_id]
            strength = _edge_strength(edge, current_data)

            receiving_factor = (
                0.60 + 0.40 * target_data["occupancy"]
            )

            next_pressure = (
                incoming_pressure
                * (0.55 + 0.45 * strength)
                * receiving_factor
                * RIPPLE_DECAY
            )

            score = round(_clamp(next_pressure) * 100, 1)
            next_depth = depth + 1
            next_path = path + [target_id]

            previous = best_exposure.get(target_id)

            if previous is None or score > previous["exposure_score"]:
                level = _risk_level(score)

                reasons = [
                    (
                        f"Connected to {venue.ZONE_BY_ID[current_id].name} "
                        f"through a configured movement link."
                    ),
                    (
                        f"Receiving-zone occupancy is "
                        f"{target_data['occupancy']:.1%}."
                    ),
                    (
                        f"Connection movement strength is "
                        f"{strength:.0%}."
                    ),
                ]

                best_exposure[target_id] = {
                    **target_data,
                    "exposure_score": score,
                    "risk_level": level,
                    "depth": next_depth,
                    "path": next_path,
                    "connection_strength": round(strength * 100, 1),
                    "suggested_action": _suggest_action(level),
                    "exposure_reason": " ".join(reasons),
                }

            if next_depth < max_depth:
                queue.append((
                    target_id,
                    next_pressure,
                    next_depth,
                    next_path,
                ))

    affected_zones = sorted(
        best_exposure.values(),
        key=lambda item: item["exposure_score"],
        reverse=True,
    )

    source_level = _source_risk_level(source_data["occupancy"])

    return {
        "source": {
            **source_data,
            "risk_level": source_level,
            "pressure_score": round(source_pressure * 100, 1),
        },
        "network": network,
        "affected_zones": affected_zones,
        "affected_count": len(affected_zones),
        "high_risk_count": sum(
            item["risk_level"] in {"HIGH", "CRITICAL"}
            for item in affected_zones
        ),
        "max_depth": max_depth,
        "model_type": "Rule-based potential exposure analysis",
        "limitations": (
            "Exposure scores indicate potential spillover, not actual "
            "person movement or a validated prediction of future occupancy."
        ),
    }