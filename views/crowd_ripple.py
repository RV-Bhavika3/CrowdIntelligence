
"""Crowd Ripple Intelligence - visual crowd digital twin dashboard."""

from __future__ import annotations

import html
import math

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from crowd import venue
from crowd.analytics import run_analysis
from crowd.ripple import analyse_ripple
from crowd.simulator import DEFAULT_SEED, simulate_history
from ui import blueprint, theme


CHART_CONFIG = {"displayModeBar": False}

RISK_COLORS = {
    "LOW": theme.OK,
    "WATCH": theme.WARN,
    "HIGH": theme.HIGH,
    "CRITICAL": theme.CRIT,
}


@st.cache_data(show_spinner=False, max_entries=8)
def _get_history(tick: int, seed: int):
    return simulate_history(tick, seed=seed)


def _closed_path(points) -> str:
    return "M " + " L ".join(
        f"{x:.2f},{y:.2f}" for x, y in points
    ) + " Z"


def _rotate_point(x, y, angle):
    """Rotate a point around the origin."""
    cosine = math.cos(angle)
    sine = math.sin(angle)
    return (
        x * cosine - y * sine,
        x * sine + y * cosine,
    )


def _crowd_points(zone, occupancy: float):
    """Create a density-scaled grid of representative people."""

    polygon = zone.polygon

    min_x = min(point[0] for point in polygon)
    max_x = max(point[0] for point in polygon)
    min_y = min(point[1] for point in polygon)
    max_y = max(point[1] for point in polygon)

    # Spacing controls the number of possible people.
    # A smaller spacing creates a denser visual simulation.
    step = 2.5

    candidates = []
    x = min_x + step / 2

    while x <= max_x:
        y = min_y + step / 2

        while y <= max_y:
            if venue.point_in_polygon(x, y, polygon):
                lx, ly = zone.label_xy
                dx, dy = zone.dot_xy

                near_label = (
                    abs(x - lx) < 6.5
                    and abs(y - ly) < 4.5
                )

                near_dot = (
                    abs(x - dx) < 2.2
                    and abs(y - dy) < 2.2
                )

                near_bar = False

                if zone.bar_xy is not None:
                    bx, by = zone.bar_xy
                    near_bar = (
                        abs(x - bx) < zone.bar_width / 2 + 1
                        and abs(y - by) < 1.8
                    )

                if not near_label and not near_dot and not near_bar:
                    candidates.append((round(x, 2), round(y, 2)))

            y += step
        x += step

    if not candidates:
        return []

    # Occupancy controls the percentage of available positions filled.
    # This naturally gives large zones more markers than small zones.
    occupancy = max(0.0, min(float(occupancy), 1.0))
    count = round(len(candidates) * occupancy)

    # Even very lightly occupied zones should show a few people.
    if occupancy > 0:
        count = max(1, count)

    count = min(count, len(candidates))

    if count == 0:
        return []

    # Spread markers throughout the zone instead of clustering them.
    if count == 1:
        indices = [len(candidates) // 2]
    else:
        indices = [
            round(i * (len(candidates) - 1) / (count - 1))
            for i in range(count)
        ]

    return [candidates[index] for index in indices]


def _person_geometry(x, y, angle):
    """Return head, body, arms and legs for one small human silhouette."""

    # The feet position is the anchor point.
    # Coordinates are kept deliberately small for the venue map.
    parts = {
        "head": [(0, 0.78)],
        "body": [
            (0, 0.28),
            (0, 0.65),
            (None, None),
            (0, 0.58),
            (-0.24, 0.36),
            (None, None),
            (0, 0.58),
            (0.24, 0.36),
        ],
        "legs": [
            (0, 0.28),
            (-0.19, 0),
            (None, None),
            (0, 0.28),
            (0.19, 0),
        ],
    }

    transformed = {}

    for part, coordinates in parts.items():
        result = []

        for px, py in coordinates:
            if px is None:
                result.append((None, None))
                continue

            rx, ry = _rotate_point(px, py, angle)
            result.append((x + rx, y + ry))

        transformed[part] = result

    return transformed


def _add_crowd_markers(fig, snapshot):
    """Draw varied human silhouettes based on simulated zone occupancy."""

    for zone in venue.ZONES:
        row = snapshot.loc[zone.zone_id]
        occupancy = float(row["occupancy"])
        status = str(row["status"])

        color = theme.STATUS_COLORS.get(status, theme.CYAN)
        people = _crowd_points(zone, occupancy)

        if not people:
            continue

        head_x = []
        head_y = []

        body_x = []
        body_y = []

        leg_x = []
        leg_y = []

        # A deterministic orientation pattern avoids identical-looking rows.
        for index, (x, y) in enumerate(people):
            angle = math.radians(((index * 37) % 25) - 12)

            person = _person_geometry(x, y, angle)

            head = person["head"][0]
            head_x.append(head[0])
            head_y.append(head[1])

            for px, py in person["body"]:
                body_x.append(px)
                body_y.append(py)

            body_x.append(None)
            body_y.append(None)

            for px, py in person["legs"]:
                leg_x.append(px)
                leg_y.append(py)

            leg_x.append(None)
            leg_y.append(None)

        # Head circles.
        fig.add_trace(go.Scatter(
            x=head_x,
            y=head_y,
            mode="markers",
            marker=dict(
                size=4.2,
                color=color,
                line=dict(
                    color="rgba(255,255,255,0.65)",
                    width=0.45,
                ),
            ),
            hoverinfo="skip",
            showlegend=False,
            cliponaxis=False,
        ))

        # Torso and arms.
        fig.add_trace(go.Scatter(
            x=body_x,
            y=body_y,
            mode="lines",
            line=dict(
                color=color,
                width=1.5,
            ),
            hoverinfo="skip",
            showlegend=False,
            connectgaps=False,
            cliponaxis=False,
        ))

        # Legs.
        fig.add_trace(go.Scatter(
            x=leg_x,
            y=leg_y,
            mode="lines",
            line=dict(
                color=color,
                width=1.4,
            ),
            hoverinfo="skip",
            showlegend=False,
            connectgaps=False,
            cliponaxis=False,
        ))

    return fig


def _add_ripple_overlays(fig, result: dict, source_zone_id: str):
    """Highlight affected zones without duplicating original flow arrows."""

    source_zone = venue.ZONE_BY_ID[source_zone_id]

    fig.add_shape(
        type="path",
        path=_closed_path(
            venue.inset_polygon(source_zone.polygon, 1.045)
        ),
        fillcolor="rgba(34,211,238,0.045)",
        line=dict(
            color=theme.CYAN,
            width=4,
            dash="solid",
        ),
        layer="above",
    )

    for item in result["affected_zones"]:
        zone = venue.ZONE_BY_ID[item["zone_id"]]
        color = RISK_COLORS[item["risk_level"]]

        if item["depth"] == 1:
            dash_style = "dash"
            line_width = 3
        else:
            dash_style = "dot"
            line_width = 2.5

        fig.add_shape(
            type="path",
            path=_closed_path(
                venue.inset_polygon(zone.polygon, 1.025)
            ),
            fillcolor="rgba(0,0,0,0)",
            line=dict(
                color=color,
                width=line_width,
                dash=dash_style,
            ),
            layer="above",
        )

    return fig


def _render_header(tick: int):
    st.markdown(
        theme.page_header(
            "Crowd Ripple Intelligence",
            "Live crowd distribution · congestion propagation · impact analysis",
            (
                '<span class="ci-chip">SIMULATED LIVE</span>'
                f'<span class="ci-chip">'
                f'{html.escape(venue.clock_label(tick))}</span>'
            ),
        ),
        unsafe_allow_html=True,
    )


def _render_metrics(result: dict):
    source = result["source"]
    cards = st.columns(4)

    values = [
        (
            "Source occupancy",
            f"{source['occupancy']:.1%}",
            "Current source-zone occupancy",
        ),
        (
            "Source pressure",
            f"{source['pressure_score']:.1f}/100",
            "Rule-based pressure score",
        ),
        (
            "Affected zones",
            str(result["affected_count"]),
            "Potentially exposed zones",
        ),
        (
            "High-risk zones",
            str(result["high_risk_count"]),
            "High or critical exposure",
        ),
    ]

    for col, (label, value, help_text) in zip(cards, values):
        with col:
            st.metric(label, value, help=help_text)


def _render_map(snapshot, flow_levels, result, selected_zone):
    st.markdown(
        theme.panel_title(
            "Live venue crowd simulation",
            "Original venue blueprint · occupancy-based human distribution",
        ),
        unsafe_allow_html=True,
    )

    fig = blueprint.build_blueprint(
        snapshot,
        flow_levels,
        selected_zone,
        height=660,
    )

    fig = _add_ripple_overlays(
        fig,
        result,
        selected_zone,
    )

    fig = _add_crowd_markers(fig, snapshot)

    st.plotly_chart(
        fig,
        use_container_width=True,
        config=CHART_CONFIG,
        key="ripple_venue_blueprint",
    )

    legend_items = [
        ("Source zone", theme.CYAN),
        ("Level 1 ripple", theme.WARN),
        ("Level 2 ripple", theme.BLUE),
        ("Crowd figures", theme.OK),
    ]

    columns = st.columns(4)

    for col, (label, color) in zip(columns, legend_items):
        with col:
            st.markdown(
                f"""
                <div style="
                    display:flex;
                    align-items:center;
                    gap:7px;
                    color:{theme.MUTED};
                    font-size:11px;
                    margin-top:5px;">
                    <span style="
                        height:10px;
                        width:10px;
                        border-radius:50%;
                        background:{color};
                        display:inline-block;">
                    </span>
                    {html.escape(label)}
                </div>
                """,
                unsafe_allow_html=True,
            )

    st.caption(
        "Human silhouettes represent simulated crowd distribution, "
        "not individually tracked camera detections. Marker density "
        "reflects zone occupancy and available floor area."
    )


def _render_source_panel(source: dict):
    level = source["risk_level"]
    color = RISK_COLORS[level]

    st.markdown(
        theme.panel_title(
            "Congestion source",
            source["zone_name"],
        ),
        unsafe_allow_html=True,
    )

    st.markdown(
        f"""
        <div style="
            background:{theme.PANEL};
            border:1px solid rgba(148,163,184,0.14);
            border-left:4px solid {color};
            border-radius:12px;
            padding:17px;">
            <div style="display:flex;justify-content:space-between;
                        align-items:center;">
                <span style="font-size:12px;color:{theme.MUTED};">
                    SOURCE CONDITION
                </span>
                <b style="font-size:12px;color:{color};">{level}</b>
            </div>
            <div style="font-size:31px;font-weight:750;
                        color:{theme.TEXT};margin-top:12px;">
                {source['occupancy']:.1%}
            </div>
            <div style="font-size:12px;color:{theme.MUTED};">
                {source['population']:,} / {source['capacity']:,} people
            </div>
            <div style="height:8px;background:rgba(148,163,184,0.15);
                        border-radius:10px;margin-top:12px;overflow:hidden;">
                <div style="height:100%;
                            width:{source['occupancy'] * 100:.1f}%;
                            background:{color};"></div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    first, second, third = st.columns(3)

    with first:
        st.metric("Entering / min", f"{source['entering']:,}")

    with second:
        st.metric("Leaving / min", f"{source['leaving']:,}")

    with third:
        st.metric("Remaining capacity", f"{source['remaining_capacity']:,}")


def _render_impact_table(result: dict):
    affected = result["affected_zones"]

    st.markdown(
        theme.panel_title(
            "Ripple impact analysis",
            "Ranked exposure across connected venue zones",
        ),
        unsafe_allow_html=True,
    )

    if not affected:
        st.success(
            "No connected zones currently show measurable ripple exposure. "
            "Continue routine monitoring."
        )
        return

    rows = []

    for rank, item in enumerate(affected, start=1):
        rows.append({
            "Priority": rank,
            "Affected zone": item["zone_name"],
            "Ripple level": f"Level {item['depth']}",
            "Occupancy": f"{item['occupancy']:.1%}",
            "People present": f"{item['population']:,}",
            "Remaining capacity": f"{item['remaining_capacity']:,}",
            "Exposure": f"{item['exposure_score']:.1f}/100",
            "Risk": item["risk_level"],
        })

    st.dataframe(
        pd.DataFrame(rows),
        use_container_width=True,
        hide_index=True,
    )


def _render_recommendations(result: dict):
    affected = result["affected_zones"]

    st.markdown(
        theme.panel_title(
            "Recommended organiser actions",
            "Response guidance for potentially exposed zones",
        ),
        unsafe_allow_html=True,
    )

    if not affected:
        st.info(
            "No additional ripple response is currently indicated. "
            "Continue routine monitoring."
        )
        return

    for item in affected:
        level = item["risk_level"]

        with st.expander(
            f"{item['zone_name']} · {level} · "
            f"Exposure {item['exposure_score']:.1f}/100",
            expanded=(item["exposure_score"] >= 30),
        ):
            left, right = st.columns([1, 2])

            with left:
                st.metric(
                    "Current occupancy",
                    f"{item['occupancy']:.1%}",
                )
                st.metric(
                    "Remaining capacity",
                    f"{item['remaining_capacity']:,}",
                )

            with right:
                st.markdown("**Why this zone is exposed**")
                st.write(item["exposure_reason"])

                st.markdown("**Suggested organiser response**")
                st.info(item["suggested_action"])

                st.caption(
                    "Potential path: " + " → ".join(item["path"])
                )


def _render_model_explanation(result: dict):
    st.markdown(
        theme.panel_title(
            "How the ripple model works",
            "Transparent rule-based analysis",
        ),
        unsafe_allow_html=True,
    )

    columns = st.columns(4)

    steps = [
        (
            "01",
            "Source pressure",
            "Measures occupancy pressure in the selected source zone.",
        ),
        (
            "02",
            "Movement links",
            "Follows configured directional connections between zones.",
        ),
        (
            "03",
            "Receiving capacity",
            "Considers the current occupancy of connected zones.",
        ),
        (
            "04",
            "Ripple decay",
            "Reduces exposure as the analysis moves through the network.",
        ),
    ]

    for col, (number, heading, description) in zip(columns, steps):
        with col:
            st.markdown(
                f"""
                <div style="
                    min-height:145px;
                    background:{theme.PANEL};
                    border:1px solid rgba(148,163,184,0.13);
                    border-radius:12px;
                    padding:14px;">
                    <div style="font-size:11px;color:{theme.CYAN};
                                font-weight:700;">STEP {number}</div>
                    <div style="font-size:15px;color:{theme.TEXT};
                                font-weight:700;margin-top:9px;">
                        {heading}
                    </div>
                    <div style="font-size:12px;color:{theme.MUTED};
                                margin-top:8px;">
                        {description}
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

    st.warning(
        "Exposure scores indicate potential spillover, not actual person "
        "movement or a validated prediction of future occupancy. The "
        "current simulator generates zone populations independently."
    )


def render() -> None:
    """Render the Crowd Ripple Intelligence dashboard."""

    tick = int(st.session_state.get("sim_tick", 108))
    history = _get_history(tick, DEFAULT_SEED)

    analytics_result = run_analysis(history)

    snapshot = analytics_result.snapshot
    flow_levels = analytics_result.flow_levels

    _render_header(tick)

    st.info(
        "Choose a source zone to investigate how congestion pressure "
        "could affect other connected areas of the venue."
    )

    selected_zone = st.selectbox(
        "Select congestion source zone",
        options=list(venue.ZONE_IDS),
        format_func=lambda zone_id: (
            f"{zone_id} — {venue.ZONE_BY_ID[zone_id].name}"
        ),
        key="ripple_source_zone",
    )

    result = analyse_ripple(
        history,
        selected_zone,
    )

    _render_metrics(result)

    st.divider()

    _render_map(
        snapshot,
        flow_levels,
        result,
        selected_zone,
    )

    st.divider()

    _render_source_panel(result["source"])

    st.divider()

    _render_impact_table(result)

    st.divider()

    _render_recommendations(result)

    st.divider()

    _render_model_explanation(result)

    st.caption(
        f"Simulation time: {venue.clock_label(tick)} · "
        f"Maximum analysis depth: {result['max_depth']} connection levels · "
        f"{result['model_type']}"
    )