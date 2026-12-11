
"""Milestone 2 - Zone Intelligence page."""

from __future__ import annotations

import html

import plotly.graph_objects as go
import streamlit as st

from crowd import venue
from crowd.analytics import run_analysis, zone_series
from crowd.simulator import DEFAULT_SEED, simulate_history
from ui import theme


CHART_CONFIG = {"displayModeBar": False}


# --------------------------------------------------------------------------- #
# Data
# --------------------------------------------------------------------------- #

@st.cache_data(show_spinner=False, max_entries=8)
def _analyse(tick: int, seed: int):
    """Run the existing crowd simulator and analytics."""
    return run_analysis(simulate_history(tick, seed=seed))


def _status_description(status: str) -> str:
    descriptions = {
        "NORMAL": "Occupancy is within the normal operating range.",
        "BUSY": "The zone is busy. Continue monitoring crowd movement.",
        "CROWDED": "The zone is crowded. Prevent unnecessary accumulation.",
        "CRITICAL": "The zone is near its configured operating capacity.",
    }
    return descriptions.get(status, "Status information unavailable.")


def _trend_description(change: float) -> tuple[str, str]:
    if change > 0.005:
        return "Increasing", theme.WARN
    if change < -0.005:
        return "Decreasing", theme.BLUE
    return "Stable", theme.MUTED


# --------------------------------------------------------------------------- #
# Charts
# --------------------------------------------------------------------------- #

def _chart_layout(fig: go.Figure, height: int = 300) -> go.Figure:
    fig.update_layout(
        height=height,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color=theme.TEXT, family="Arial"),
        margin=dict(l=10, r=10, t=20, b=10),
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="left",
            x=0,
        ),
        xaxis=dict(
            showgrid=False,
            zeroline=False,
            color=theme.MUTED,
        ),
        yaxis=dict(
            showgrid=True,
            gridcolor=theme.GRID,
            zeroline=False,
            color=theme.MUTED,
        ),
        hoverlabel=dict(
            bgcolor=theme.PANEL,
            font_color=theme.TEXT,
        ),
    )
    return fig


def _occupancy_trend(history, zone_id: str) -> go.Figure:
    data = zone_series(history, zone_id).tail(60)

    fig = go.Figure()

    fig.add_trace(go.Scatter(
        x=data["time"],
        y=data["occupancy"] * 100,
        mode="lines",
        name="Occupancy",
        line=dict(color=theme.CYAN, width=2.5),
        fill="tozeroy",
        fillcolor="rgba(34,211,238,0.08)",
        hovertemplate="%{y:.1f}%<extra></extra>",
    ))

    fig.add_hline(
        y=60,
        line_dash="dot",
        line_color=theme.WARN,
        annotation_text="Busy · 60%",
        annotation_font_color=theme.WARN,
    )

    fig.add_hline(
        y=75,
        line_dash="dot",
        line_color=theme.HIGH,
        annotation_text="Crowded · 75%",
        annotation_font_color=theme.HIGH,
    )

    fig.add_hline(
        y=90,
        line_dash="dot",
        line_color=theme.CRIT,
        annotation_text="Critical · 90%",
        annotation_font_color=theme.CRIT,
    )

    fig.update_yaxes(title="Occupancy (%)", range=[0, 105])
    fig.update_xaxes(title="Simulation time")

    return _chart_layout(fig, 330)


def _movement_chart(history, zone_id: str) -> go.Figure:
    data = zone_series(history, zone_id).tail(60)

    fig = go.Figure()

    fig.add_trace(go.Scatter(
        x=data["time"],
        y=data["entering"],
        mode="lines",
        name="Entering",
        line=dict(color=theme.CYAN, width=2),
    ))

    fig.add_trace(go.Scatter(
        x=data["time"],
        y=data["leaving"],
        mode="lines",
        name="Leaving",
        line=dict(color=theme.BLUE, width=2),
    ))

    fig.update_yaxes(title="People per minute")
    fig.update_xaxes(title="Simulation time")

    return _chart_layout(fig, 300)


def _comparison_chart(snapshot, selected_zone: str) -> go.Figure:
    data = snapshot.reset_index().copy()
    data = data.sort_values("occupancy", ascending=True)

    bar_colors = [
        theme.CYAN if row["zone_id"] == selected_zone
        else theme.STATUS_COLORS.get(row["status"], theme.MUTED)
        for _, row in data.iterrows()
    ]

    fig = go.Figure(go.Bar(
        x=data["occupancy"] * 100,
        y=data["zone_name"],
        orientation="h",
        marker=dict(color=bar_colors),
        text=[f"{value:.0%}" for value in data["occupancy"]],
        textposition="outside",
        hovertemplate="%{y}<br>Occupancy: %{x:.1f}%<extra></extra>",
    ))

    fig.add_vline(
        x=60,
        line_dash="dot",
        line_color=theme.WARN,
    )

    fig.add_vline(
        x=75,
        line_dash="dot",
        line_color=theme.HIGH,
    )

    fig.add_vline(
        x=90,
        line_dash="dot",
        line_color=theme.CRIT,
    )

    fig.update_xaxes(
        title="Operating capacity used (%)",
        range=[0, 110],
    )
    fig.update_yaxes(title="")

    return _chart_layout(fig, 390)


# --------------------------------------------------------------------------- #
# Zone information
# --------------------------------------------------------------------------- #

def _zone_information(zone_id: str, snapshot) -> None:
    row = snapshot.loc[zone_id]
    zone = venue.ZONE_BY_ID[zone_id]

    status = str(row["status"])
    occupancy = float(row["occupancy"])
    population = int(row["population"])
    capacity = int(row["capacity"])

    trend, trend_color = _trend_description(float(row["trend_5m"]))

    st.markdown(
        theme.panel_title("Zone overview", zone.name),
        unsafe_allow_html=True,
    )

    st.markdown(
        f"""
        <div style="
            background:{theme.PANEL};
            border:1px solid rgba(148,163,184,0.14);
            border-radius:14px;
            padding:18px;
            margin-bottom:14px;
        ">
            <div style="display:flex;justify-content:space-between;
                        align-items:center;gap:12px;">
                <div>
                    <div style="color:{theme.MUTED};font-size:12px;">
                        ZONE IDENTIFIER
                    </div>
                    <div style="color:{theme.TEXT};font-size:21px;
                                font-weight:700;">
                        {html.escape(zone_id)}
                    </div>
                </div>
                <div style="
                    background:{theme.STATUS_COLORS.get(status, theme.MUTED)}22;
                    color:{theme.STATUS_COLORS.get(status, theme.MUTED)};
                    padding:7px 12px;
                    border-radius:20px;
                    font-size:12px;
                    font-weight:700;">
                    {html.escape(status)}
                </div>
            </div>
            <div style="color:{theme.MUTED};font-size:13px;
                        margin-top:12px;">
                {html.escape(zone.description)}
            </div>
            <div style="margin-top:20px;color:{theme.MUTED};
                        font-size:12px;">
                CURRENT OCCUPANCY
            </div>
            <div style="font-size:32px;color:{theme.TEXT};
                        font-weight:750;">
                {occupancy:.1%}
            </div>
            <div style="height:8px;background:rgba(148,163,184,0.15);
                        border-radius:10px;margin-top:8px;overflow:hidden;">
                <div style="
                    height:100%;
                    width:{min(100, occupancy * 100):.1f}%;
                    background:{theme.STATUS_COLORS.get(status, theme.CYAN)};
                    border-radius:10px;">
                </div>
            </div>
            <div style="display:flex;justify-content:space-between;
                        color:{theme.MUTED};font-size:12px;margin-top:8px;">
                <span>{population:,} people present</span>
                <span>Capacity: {capacity:,}</span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    c1, c2 = st.columns(2)

    with c1:
        st.metric(
            "Movement speed",
            f"{float(row['speed']):.2f} m/s",
            help="Simulated average movement speed.",
        )

    with c2:
        st.metric(
            "5-minute trend",
            trend,
            help="Change in occupancy share over the previous five minutes.",
        )

    st.markdown(
        theme.panel_title("Zone condition", "Current analytics"),
        unsafe_allow_html=True,
    )

    st.markdown(
        f"""
        <div style="
            background:{theme.PANEL};
            border:1px solid rgba(148,163,184,0.12);
            border-radius:12px;
            padding:14px;
            margin-bottom:10px;">
            <div style="font-size:13px;color:{theme.TEXT};">
                {html.escape(_status_description(status))}
            </div>
            <div style="font-size:12px;color:{trend_color};margin-top:9px;">
                Occupancy trend: {html.escape(trend)}
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    indicators = []

    if bool(row["at_risk"]):
        indicators.append(
            "This zone currently meets the system's configured risk rules."
        )

    if bool(row["predicted_risk"]):
        indicators.append(
            "The current trend projects critical occupancy within the "
            "10-minute prediction horizon."
        )

    if float(row["net_flow"]) > 0:
        indicators.append("More people are entering than leaving.")
    elif float(row["net_flow"]) < 0:
        indicators.append("More people are leaving than entering.")
    else:
        indicators.append("Entering and leaving counts are balanced.")

    for message in indicators:
        st.info(message)

    st.caption(
        "Risk indicators and projections are rule-based estimates from "
        "simulated data. They are not confirmed real-world safety conditions."
    )


# --------------------------------------------------------------------------- #
# Main page
# --------------------------------------------------------------------------- #

def render() -> None:
    tick = int(st.session_state.get("sim_tick", 108))
    result = _analyse(tick, DEFAULT_SEED)

    snapshot = result.snapshot
    history = result.history

    st.markdown(
        theme.page_header(
            "Zone Intelligence",
            "Detailed zone monitoring · occupancy · movement · trend analysis",
            f'<span class="ci-chip">SIM TIME</span>'
            f'<span class="ci-chip">{html.escape(venue.clock_label(tick))}</span>',
        ),
        unsafe_allow_html=True,
    )

    # Zone selection
    selected_zone = st.selectbox(
        "Select a venue zone",
        options=list(venue.ZONE_IDS),
        format_func=lambda zid: f"{zid} — {venue.ZONE_BY_ID[zid].name}",
        key="zi_zone_picker",
    )

    row = snapshot.loc[selected_zone]

    # Summary cards
    st.markdown(
        theme.panel_title("Selected zone metrics", venue.ZONE_BY_ID[selected_zone].name),
        unsafe_allow_html=True,
    )

    cards = st.columns(4, gap="medium")

    card_data = [
        (
            "People present",
            f"{int(row['population']):,}",
            f"Capacity: {int(row['capacity']):,}",
            "Live estimate",
            theme.CYAN,
            "users",
        ),
        (
            "Occupancy",
            f"{float(row['occupancy']):.1%}",
            "Share of operating capacity",
            str(row["status"]).title(),
            theme.STATUS_COLORS.get(str(row["status"]), theme.MUTED),
            "gauge",
        ),
        (
            "Movement speed",
            f"{float(row['speed']):.2f} m/s",
            "Simulated average speed",
            "Movement",
            theme.BLUE,
            "activity",
        ),
        (
            "Net movement",
            f"{int(row['net_flow']):+}",
            "Entering minus leaving",
            "Per minute",
            theme.MUTED,
            "arrow-left-right",
        ),
    ]

    for col, item in zip(cards, card_data):
        with col:
            st.markdown(
                theme.metric_card(*item),
                unsafe_allow_html=True,
            )

    # Detailed information
    left, right = st.columns([1.1, 1], gap="large")

    with left:
        _zone_information(selected_zone, snapshot)

    with right:
        st.markdown(
            theme.panel_title("Occupancy trend", "Last 60 simulation minutes"),
            unsafe_allow_html=True,
        )
        st.plotly_chart(
            _occupancy_trend(history, selected_zone),
            use_container_width=True,
            config=CHART_CONFIG,
            key="zi_occupancy_trend",
        )

        st.markdown(
            theme.panel_title("People entering vs leaving", "Per minute"),
            unsafe_allow_html=True,
        )
        st.plotly_chart(
            _movement_chart(history, selected_zone),
            use_container_width=True,
            config=CHART_CONFIG,
            key="zi_movement_chart",
        )

    # All-zone comparison
    st.markdown(
        theme.panel_title(
            "Venue zone comparison",
            "Occupancy across all nine zones",
        ),
        unsafe_allow_html=True,
    )

    st.plotly_chart(
        _comparison_chart(snapshot, selected_zone),
        use_container_width=True,
        config=CHART_CONFIG,
        key="zi_comparison_chart",
    )

    st.caption(
        "The selected zone is highlighted in cyan. Other zones are coloured "
        "according to their current occupancy classification."
    )

    # Movement summary
    st.markdown(
        theme.panel_title("Movement summary", "Selected zone · current simulation tick"),
        unsafe_allow_html=True,
    )

    movement_cols = st.columns(3)

    movement_values = [
        ("Entering", int(row["entering"]), theme.CYAN),
        ("Leaving", int(row["leaving"]), theme.BLUE),
        ("Net change", int(row["net_flow"]), theme.MUTED),
    ]

    for col, (label, value, color) in zip(movement_cols, movement_values):
        with col:
            st.markdown(
                f"""
                <div style="
                    background:{theme.PANEL};
                    border:1px solid rgba(148,163,184,0.12);
                    border-radius:12px;
                    padding:15px;">
                    <div style="color:{theme.MUTED};font-size:12px;">
                        {label.upper()}
                    </div>
                    <div style="color:{color};font-size:25px;
                                font-weight:700;margin-top:5px;">
                        {value:+,}
                    </div>
                    <div style="color:{theme.MUTED};font-size:11px;">
                        people per minute
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

    st.markdown("")
    st.info(
        "Pathway-level connectivity and congestion propagation will be "
        "developed further in the Crowd Ripple Intelligence module. "
        "This page currently reports zone-level movement estimates."
    )