"""Transparent, rule-based crowd analytics. No trained model is used here.

Rules in plain language
-----------------------
* Status by occupancy:  <60% NORMAL, 60-75% BUSY, 75-90% CROWDED, >=90% CRITICAL.
* At-risk zone:         CROWDED/CRITICAL, or >=60% full while inflow is >=1.35x
                        outflow and the zone is still filling.
* Prediction:           linear trend of the last 6 minutes projected 10 minutes
                        ahead; flagged when the projection reaches 90%+.
* Alerts:               raised on the rising edge of a rule (with hysteresis so
                        values hovering near a threshold do not spam alerts).
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .venue import FLOWS, ZONE_BY_ID, clock_label

BUSY_THRESHOLD = 0.60
CROWDED_THRESHOLD = 0.75
CRITICAL_THRESHOLD = 0.90
HYSTERESIS = 0.03
PREDICTION_HORIZON_MIN = 10
MIN_RISING_SLOPE = 0.0005          # occupancy share per minute

SEVERITY_RANK = {"INFO": 0, "WARNING": 1, "HIGH": 2, "CRITICAL": 3}

LEVEL_RULES = (
    ("level1", BUSY_THRESHOLD, "WARNING", "is becoming crowded"),
    ("level2", CROWDED_THRESHOLD, "HIGH", "is crowded"),
    ("level3", CRITICAL_THRESHOLD, "CRITICAL", "is approaching its operating capacity"),
)

DEFAULT_ACTIONS = {
    "level1": "Place crowd-management staff in the area and keep walking paths clear.",
    "level2": "Slow new entries into the zone and divert people via nearby pathways.",
    "level3": "Stop inflow to the zone, open alternate routes and alert the safety lead.",
    "accumulation": "Place crowd-management staff in the area and keep walking paths clear.",
    "arrival_surge": "Open extra entry lanes and add screening staff to clear the entrance queue.",
}

ACTIONS = {
    ("accumulation", "Z04"): "Place crowd-management staff in the area and keep walking paths clear. Pause pit entry from the audience area.",
    ("accumulation", "Z03"): "Open additional audience entry lanes and guide arrivals towards the rear sections.",
    ("accumulation", "Z01"): "Open additional entry lanes and add screening staff at the gates.",
    ("accumulation", "Z05"): "Open extra service counters and direct overflow to seating zones.",
    ("level1", "Z02"): "Place crowd-management staff in the area and keep walking paths clear.",
    ("level2", "Z02"): "Pause entrance release for a few minutes and hold groups at the gates.",
    ("level3", "Z04"): "Halt pit entry, ease pressure at the barrier and prepare medical standby.",
    ("level3", "Z03"): "Close audience area inflow and redirect arrivals to the food court and concourse.",
}


def _action(rule: str, zone_id: str) -> str:
    return ACTIONS.get((rule, zone_id), DEFAULT_ACTIONS[rule])


# --------------------------------------------------------------------------- #
# Classification and enrichment
# --------------------------------------------------------------------------- #
def classify_occupancy(occupancy: float) -> str:
    if occupancy >= CRITICAL_THRESHOLD:
        return "CRITICAL"
    if occupancy >= CROWDED_THRESHOLD:
        return "CROWDED"
    if occupancy >= BUSY_THRESHOLD:
        return "BUSY"
    return "NORMAL"


def enrich_history(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out["occupancy"] = out["population"] / out["capacity"]
    out["net_flow"] = out["entering"] - out["leaving"]
    out["flow_ratio"] = out["entering"] / out["leaving"].clip(lower=1)
    out["status"] = out["occupancy"].map(classify_occupancy)
    return out


def _indicators(row: pd.Series) -> list[str]:
    msgs: list[str] = []
    occ = float(row["occupancy"])
    ratio = float(row["flow_ratio"])
    if occ >= CRITICAL_THRESHOLD:
        msgs.append("Occupancy is approaching the configured operating capacity.")
    elif occ >= CROWDED_THRESHOLD:
        msgs.append("Occupancy is above 75% of operating capacity.")
    if ratio >= 1.3 and occ >= 0.5:
        msgs.append(f"Inflow is {ratio:.1f}× outflow - the crowd is accumulating.")
    elif ratio <= 0.7 and occ >= 0.3:
        msgs.append("Outflow exceeds inflow - the zone is clearing.")
    if bool(row["predicted_risk"]):
        msgs.append(f"Projected to reach {float(row['predicted_occupancy']):.0%} "
                    f"within {PREDICTION_HORIZON_MIN} min if the current trend continues.")
    if float(row["speed_ratio"]) < 0.35 and occ >= 0.5:
        msgs.append("Movement is heavily restricted at this density.")
    if not msgs:
        msgs.append("No congestion indicators. Flow is within normal limits.")
    return msgs


def zone_snapshot(df: pd.DataFrame) -> pd.DataFrame:
    """Latest per-zone state with trend, projection and risk flags (indexed by zone_id)."""
    latest = int(df["tick"].max())
    snap = df[df["tick"] == latest].set_index("zone_id").copy()

    ref_tick = max(int(df["tick"].min()), latest - 5)
    ref = df[df["tick"] == ref_tick].set_index("zone_id")["occupancy"]
    snap["trend_5m"] = snap["occupancy"] - ref.reindex(snap.index)

    slopes: dict[str, float] = {}
    recent = df[df["tick"] >= latest - 5]
    for zid, grp in recent.groupby("zone_id"):
        if len(grp) >= 3:
            slopes[str(zid)] = float(np.polyfit(grp["tick"].to_numpy(dtype=float),
                                                grp["occupancy"].to_numpy(dtype=float), 1)[0])
        else:
            slopes[str(zid)] = 0.0
    snap["slope_per_min"] = pd.Series(slopes).reindex(snap.index).fillna(0.0)
    snap["predicted_occupancy"] = (
        snap["occupancy"] + snap["slope_per_min"] * PREDICTION_HORIZON_MIN
    ).clip(0.0, 1.0)

    snap["free_flow_speed"] = [ZONE_BY_ID[z].free_flow_speed for z in snap.index]
    snap["speed_ratio"] = snap["speed"] / snap["free_flow_speed"]
    snap["predicted_risk"] = (
        (snap["predicted_occupancy"] >= CRITICAL_THRESHOLD)
        & (snap["slope_per_min"] > MIN_RISING_SLOPE)
    )
    accumulating = (
        (snap["occupancy"] >= BUSY_THRESHOLD)
        & (snap["flow_ratio"] >= 1.35)
        & (snap["net_flow"] > 0)
    )
    snap["at_risk"] = snap["status"].isin(["CROWDED", "CRITICAL"]) | accumulating
    snap["indicators"] = pd.Series(
        [_indicators(snap.loc[z]) for z in snap.index], index=snap.index, dtype=object
    )
    return snap


# --------------------------------------------------------------------------- #
# Alerts
# --------------------------------------------------------------------------- #
def _evaluate(zones: dict[str, dict]):
    """Yield (rule, zone_id, is_on, is_off, severity, description, action)."""
    for zid, r in zones.items():
        zone = ZONE_BY_ID[zid]
        occ, cap = float(r["occupancy"]), int(r["capacity"])

        for rule, thr, severity, phrase in LEVEL_RULES:
            if rule == "level3":
                text = (f"Occupancy approaching operating capacity at {zone.name} "
                        f"({occ:.0%} of {cap:,}).")
            else:
                text = f"{zone.name} {phrase} ({occ:.0%} of its {cap:,}-person operating capacity)."
            yield (rule, zid, occ >= thr, occ < thr - HYSTERESIS,
                   severity, text, _action(rule, zid))

        ratio, net = float(r["flow_ratio"]), float(r["net_flow"])
        entering, leaving = int(r["entering"]), int(r["leaving"])
        is_on = occ >= 0.65 and ratio >= 1.2 and net >= 0.004 * cap and entering >= 5
        is_off = occ < 0.60 or ratio < 1.05
        severity = "HIGH" if occ >= 0.80 else "WARNING"
        text = (f"Increasing crowd accumulation near {zone.name}: {entering:,}/min in vs "
                f"{leaving:,}/min out (occupancy {occ:.0%}).")
        yield ("accumulation", zid, is_on, is_off, severity, text,
               _action("accumulation", zid))

    z1, z8, z9 = zones.get("Z01"), zones.get("Z08"), zones.get("Z09")
    if z1 and z8 and z9:
        arrivals = int(z1["entering"])
        departures = int(z8["leaving"]) + int(z9["leaving"])
        is_on = arrivals >= 100 and arrivals >= 1.5 * departures
        is_off = arrivals < 70 or arrivals < 1.2 * departures
        text = (f"Entrance flow exceeding exit flow: {arrivals:,} arrivals/min vs "
                f"{departures:,} departures/min.")
        yield ("arrival_surge", "Z01", is_on, is_off, "WARNING", text,
               _action("arrival_surge", "Z01"))


def build_alerts(df: pd.DataFrame) -> tuple[list[dict], list[dict]]:
    """Return (alert_events newest-first, currently active alerts)."""
    by_tick: dict[int, dict[str, dict]] = {}
    for rec in df.to_dict("records"):
        by_tick.setdefault(int(rec["tick"]), {})[str(rec["zone_id"])] = rec
    ticks = sorted(by_tick)
    first = ticks[0]

    states: dict[tuple[str, str], dict] = {}
    events: list[dict] = []

    for t in ticks:
        priming = (t == first and first > 0)   # do not invent alerts at window start
        for rule, zid, is_on, is_off, severity, text, action in _evaluate(by_tick[t]):
            state = states.setdefault((rule, zid), {"active": False, "off": 0, "event": None})
            if not state["active"]:
                if is_on:
                    event = {
                        "tick": t, "time": clock_label(t), "zone_id": zid,
                        "zone": ZONE_BY_ID[zid].name, "severity": severity,
                        "description": text, "action": action, "rule": rule,
                        "ongoing": False,
                    }
                    state.update(active=True, off=0, event=event)
                    if not priming:
                        events.append(event)
            elif is_off:
                state["off"] += 1
                if state["off"] >= 2:
                    state["active"] = False
            else:
                state["off"] = 0

    active = [s["event"] for s in states.values() if s["active"] and s["event"]]
    best_level: dict[str, int] = {}
    for ev in active:
        if ev["rule"].startswith("level"):
            lvl = int(ev["rule"][5:])
            best_level[ev["zone_id"]] = max(best_level.get(ev["zone_id"], 0), lvl)
    active = [ev for ev in active
              if not ev["rule"].startswith("level")
              or int(ev["rule"][5:]) == best_level[ev["zone_id"]]]
    for ev in active:
        ev["ongoing"] = True

    events.sort(key=lambda e: (e["tick"], SEVERITY_RANK[e["severity"]]), reverse=True)
    return events, active


# --------------------------------------------------------------------------- #
# Venue-level metrics
# --------------------------------------------------------------------------- #
def venue_metrics(df: pd.DataFrame, snap: pd.DataFrame, active: list[dict]) -> dict:
    latest = int(df["tick"].max())
    ref_tick = max(int(df["tick"].min()), latest - 5)
    totals = df.groupby("tick")["population"].sum()

    total_pop = int(totals.loc[latest])
    total_capacity = int(snap["capacity"].sum())
    occupancy = total_pop / total_capacity if total_capacity else 0.0

    weights = snap["population"].astype(float)
    wsum = float(weights.sum())
    avg_speed = float((snap["speed"] * weights).sum() / wsum) if wsum > 0 else 0.0
    pace = float((snap["speed_ratio"] * weights).sum() / wsum) if wsum > 0 else 1.0

    risk = snap[snap["at_risk"]].sort_values("occupancy", ascending=False)
    predicted = snap[snap["predicted_risk"]].sort_values("predicted_occupancy", ascending=False)
    counted = [a for a in active if SEVERITY_RANK[a["severity"]] >= SEVERITY_RANK["WARNING"]]

    return {
        "total_population": total_pop,
        "total_capacity": total_capacity,
        "population_delta_5m": int(total_pop - int(totals.loc[ref_tick])),
        "venue_occupancy": occupancy,
        "venue_status": classify_occupancy(occupancy),
        "risk_zones": risk["zone_name"].tolist(),
        "risk_count": int(len(risk)),
        "avg_speed": avg_speed,
        "pace": pace,
        "active_alert_count": len(counted),
        "critical_alerts": sum(1 for a in counted if a["severity"] == "CRITICAL"),
        "high_alerts": sum(1 for a in counted if a["severity"] == "HIGH"),
        "predicted_zones": [(str(r["zone_name"]), float(r["predicted_occupancy"]))
                            for _, r in predicted.iterrows()],
        "arrivals": int(snap.loc["Z01", "entering"]),
        "departures": int(snap.loc["Z08", "leaving"] + snap.loc["Z09", "leaving"]),
    }


def flow_levels(snap: pd.DataFrame) -> dict[str, float]:
    """Arrow intensity (0-1) for every movement link on the blueprint."""
    levels: dict[str, float] = {}
    for flow in FLOWS:
        row = snap.loc[flow.basis_zone]
        volume = float(row["leaving"] if flow.basis == "leaving" else row["entering"])
        reference = 0.035 * float(row["capacity"]) + 5.0
        levels[flow.flow_id] = float(min(1.0, max(0.06, volume * flow.share / reference)))
    return levels


def venue_series(df: pd.DataFrame) -> pd.DataFrame:
    """Venue-level arrivals (Main Entrance) and departures (Exit A + Exit B) per minute."""
    arrivals = df[df["zone_id"] == "Z01"].set_index("tick")["entering"]
    departures = df[df["zone_id"].isin(["Z08", "Z09"])].groupby("tick")["leaving"].sum()
    out = pd.DataFrame({"arrivals": arrivals, "departures": departures}).reset_index()
    out["time"] = out["tick"].map(clock_label)
    return out


def zone_series(df: pd.DataFrame, zone_id: str) -> pd.DataFrame:
    return df[df["zone_id"] == zone_id].sort_values("tick").reset_index(drop=True)


@dataclass
class Analysis:
    history: pd.DataFrame
    snapshot: pd.DataFrame
    metrics: dict
    alerts: list
    active_alerts: list
    flow_levels: dict


def run_analysis(raw_history: pd.DataFrame) -> Analysis:
    history = enrich_history(raw_history)
    snapshot = zone_snapshot(history)
    alerts, active = build_alerts(history)
    return Analysis(
        history=history,
        snapshot=snapshot,
        metrics=venue_metrics(history, snapshot, active),
        alerts=alerts,
        active_alerts=active,
        flow_levels=flow_levels(snapshot),
    )