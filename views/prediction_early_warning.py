
"""CrowdIntelligence - Prediction & Early Warning dashboard."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from crowd import venue
from crowd.analytics import (
    PREDICTION_HORIZON_MIN,
    SEVERITY_RANK,
    run_analysis,
)
from crowd.simulator import DEFAULT_SEED, simulate_history
from ui import theme


BUSY_THRESHOLD = 0.60
CROWDED_THRESHOLD = 0.75
CRITICAL_THRESHOLD = 0.90

CHART_CONFIG = {"displayModeBar": False}


@st.cache_data(show_spinner=False, max_entries=8)
def _analyse(tick: int, seed: int):
    """Generate simulation history and run the existing analytics."""
    history = simulate_history(tick, seed=seed)
    return run_analysis(history)


def _make_forecast_chart(snapshot: pd.DataFrame) -> go.Figure:
    """Compare current and projected occupancy for every zone."""
    data = snapshot.reset_index().copy()
    data = data.sort_values("occupancy", ascending=True)

    fig = go.Figure()

    fig.add_trace(go.Bar(
        y=data["zone_name"],
        x=data["occupancy"] * 100,
        name="Current occupancy",
        orientation="h",
        marker_color=theme.CYAN,
        hovertemplate="%{y}<br>Current: %{x:.1f}%<extra></extra>",
    ))

    fig.add_trace(go.Bar(
        y=data["zone_name"],
        x=data["predicted_occupancy"] * 100,
        name=f"Projected in {PREDICTION_HORIZON_MIN} min",
        orientation="h",
        marker_color=theme.BLUE,
        hovertemplate="%{y}<br>Projected: %{x:.1f}%<extra></extra>",
    ))

    thresholds = [
        (60, "Busy · 60%", theme.WARN, 1.12),
        (75, "Crowded · 75%", theme.HIGH, 1.04),
        (90, "Critical · 90%", theme.CRIT, 0.96),
    ]

    for threshold, label, color, label_height in thresholds:
        fig.add_vline(
            x=threshold,
            line_dash="dot",
            line_color=color,
            line_width=1.5,
        )

        fig.add_annotation(
            x=threshold,
            y=label_height,
            xref="x",
            yref="paper",
            text=label,
            showarrow=False,
            xanchor="center",
            yanchor="bottom",
            font=dict(color=color, size=10),
            bgcolor="rgba(7,13,24,0.85)",
        )

    fig.update_layout(
        barmode="group",
        xaxis_title="Operating capacity (%)",
        yaxis_title="",
        xaxis=dict(range=[0, 105]),
        legend=dict(orientation="h", y=1.30, x=0),
        margin=dict(t=115, b=45),
    )

    return theme.style_figure(fig, height=460)


def _make_trend_chart(history: pd.DataFrame) -> go.Figure:
    """Show recent venue occupancy."""
    totals = (
        history.groupby("tick")
        .agg(
            population=("population", "sum"),
            capacity=("capacity", "sum"),
        )
        .reset_index()
    )

    totals["occupancy"] = (
        totals["population"] / totals["capacity"] * 100
    )

    recent = totals.tail(30).copy()

    fig = go.Figure()

    fig.add_trace(go.Scatter(
        x=recent["tick"],
        y=recent["occupancy"],
        name="Historical occupancy",
        mode="lines",
        line=dict(color=theme.CYAN, width=2.5),
        hovertemplate="Minute %{x}<br>Occupancy: %{y:.1f}%<extra></extra>",
    ))

    for threshold, label, color in [
        (90, "Critical · 90%", theme.CRIT),
        (75, "Crowded · 75%", theme.HIGH),
        (60, "Busy · 60%", theme.WARN),
    ]:
        fig.add_hline(
            y=threshold,
            line_dash="dot",
            line_color=color,
            annotation_text=label,
        )

    fig.update_layout(
        xaxis_title="Simulation minute",
        yaxis_title="Venue occupancy (%)",
        yaxis=dict(range=[0, 105]),
    )

    return theme.style_figure(fig, height=300)


def _render_metrics(metrics: dict, snapshot: pd.DataFrame) -> None:
    """Display venue-level and projected risk metrics."""
    projected = snapshot["predicted_occupancy"]

    projected_crowded = int(
        (
            (projected >= CROWDED_THRESHOLD)
            & (projected < CRITICAL_THRESHOLD)
        ).sum()
    )

    projected_critical = int(
        (projected >= CRITICAL_THRESHOLD).sum()
    )

    cols = st.columns(5)

    cols[0].metric(
        "Estimated people present",
        f"{metrics['total_population']:,}",
        f"{metrics['population_delta_5m']:+,} in 5 min",
    )

    cols[1].metric(
        "Current venue occupancy",
        f"{metrics['venue_occupancy']:.1%}",
        metrics["venue_status"],
    )

    cols[2].metric(
        "Active risk zones",
        str(metrics["risk_count"]),
        "Require closer monitoring",
    )

    cols[3].metric(
        "Projected crowded zones",
        str(projected_crowded),
        "75% to below 90%",
    )

    cols[4].metric(
        "Projected critical zones",
        str(projected_critical),
        "90% or above",
    )


def _render_zone_table(snapshot: pd.DataFrame) -> None:
    """Show current and projected conditions for each zone."""
    data = snapshot.reset_index().copy()

    data["Current occupancy"] = data["occupancy"].map(
        lambda value: f"{value:.1%}"
    )

    data["Projected occupancy"] = data["predicted_occupancy"].map(
        lambda value: f"{value:.1%}"
    )

    data["5-minute change"] = data["trend_5m"].map(
        lambda value: f"{value:+.1%}"
    )

    data["Trend"] = data["slope_per_min"].map(
        lambda value: "Rising" if value > 0.0005
        else "Falling" if value < -0.0005
        else "Stable"
    )

    def assess_risk(row):
        projected = row["predicted_occupancy"]

        if projected >= CRITICAL_THRESHOLD:
            return "PROJECTED CRITICAL"
        if projected >= CROWDED_THRESHOLD:
            return "PROJECTED CROWDED"
        if row["at_risk"]:
            return "AT RISK"
        if row["status"] == "BUSY":
            return "MONITOR"
        return "NORMAL"

    data["Risk"] = data.apply(assess_risk, axis=1)

    display = data[
        [
            "zone_id",
            "zone_name",
            "Current occupancy",
            "Projected occupancy",
            "5-minute change",
            "Trend",
            "status",
            "Risk",
        ]
    ].rename(columns={
        "zone_id": "Zone ID",
        "zone_name": "Zone",
        "status": "Current status",
    })

    st.dataframe(
        display,
        use_container_width=True,
        hide_index=True,
    )


def _render_warnings(analysis) -> None:
    """Display forecast risks, active alerts and suggested actions."""
    st.subheader("Early warning indicators")

    projected = analysis.snapshot[
        analysis.snapshot["predicted_occupancy"] >= CROWDED_THRESHOLD
    ].sort_values("predicted_occupancy", ascending=False)

    predicted_critical = analysis.snapshot[
        analysis.snapshot["predicted_occupancy"] >= CRITICAL_THRESHOLD
    ].sort_values("predicted_occupancy", ascending=False)

    risk_zones = analysis.snapshot[
        analysis.snapshot["at_risk"]
    ].sort_values("occupancy", ascending=False)

    if projected.empty and risk_zones.empty:
        st.success(
            "No zones currently meet the configured early-warning "
            "risk conditions. Continue monitoring."
        )

    if not projected.empty:
        st.markdown(
            f"**Zones projected to reach crowded or critical levels "
            f"in {PREDICTION_HORIZON_MIN} minutes**"
        )

        for zone_id, row in projected.iterrows():
            projected_value = row["predicted_occupancy"]

            if projected_value >= CRITICAL_THRESHOLD:
                st.error(
                    f"**{zone_id} · {row['zone_name']}** — "
                    f"Projected occupancy: {projected_value:.1%} "
                    "(CRITICAL)."
                )
            else:
                st.warning(
                    f"**{zone_id} · {row['zone_name']}** — "
                    f"Projected occupancy: {projected_value:.1%} "
                    "(CROWDED)."
                )

    if not risk_zones.empty:
        st.markdown("**Zones currently at risk**")

        for zone_id, row in risk_zones.iterrows():
            indicators = row["indicators"]
            suggested_action = (
                indicators[0] if indicators
                else "Monitor the zone and verify conditions."
            )

            st.info(
                f"**{zone_id} · {row['zone_name']}** — "
                f"{row['status']} at {row['occupancy']:.1%} occupancy. "
                f"Suggested action: {suggested_action}"
            )

    st.divider()
    st.subheader("Active alerts and recommended actions")

    alerts = sorted(
        analysis.active_alerts,
        key=lambda item: SEVERITY_RANK.get(item["severity"], 0),
        reverse=True,
    )

    if not alerts:
        st.success("There are no active rule-based alerts.")
    else:
        for alert in alerts:
            message = (
                f"**{alert['severity']} · {alert['zone']}**  \n"
                f"{alert['description']}  \n"
                f"**Recommended action:** {alert['action']}"
            )

            if alert["severity"] == "CRITICAL":
                st.error(message)
            elif alert["severity"] in ("HIGH", "WARNING"):
                st.warning(message)
            else:
                st.info(message)


def render() -> None:
    """Render the Prediction & Early Warning page."""
    st.markdown(
        theme.page_header(
            "Prediction & Early Warning",
            "Rule-based congestion forecasts · Zone risk assessment · Early alerts",
            theme.pill("SIMULATION ANALYTICS", theme.CYAN),
        ),
        unsafe_allow_html=True,
    )

    tick = int(st.session_state.get("sim_tick", 108))
    analysis = _analyse(tick, DEFAULT_SEED)

    if analysis.history.empty or analysis.snapshot.empty:
        st.error("Prediction data is currently unavailable.")
        return

    st.caption(
        f"Event: {venue.EVENT_NAME} · "
        f"Simulation time: {venue.clock_label(tick)} · "
        f"Forecast horizon: {PREDICTION_HORIZON_MIN} minutes"
    )

    st.info(
        "Forecasts are rule-based estimates using recent simulated occupancy "
        "and flow data. They are not trained AI predictions or guarantees "
        "of future crowd conditions."
    )

    _render_metrics(analysis.metrics, analysis.snapshot)

    st.divider()

    left, right = st.columns([1.5, 1])

    with left:
        st.markdown(
            theme.panel_title(
                "Zone-wise occupancy forecast",
                f"Current vs projected · {PREDICTION_HORIZON_MIN} minutes",
            ),
            unsafe_allow_html=True,
        )

        st.plotly_chart(
            _make_forecast_chart(analysis.snapshot),
            use_container_width=True,
            config=CHART_CONFIG,
        )

    with right:
        st.markdown(
            theme.panel_title(
                "Recent venue occupancy",
                "Historical simulation data",
            ),
            unsafe_allow_html=True,
        )

        st.plotly_chart(
            _make_trend_chart(analysis.history),
            use_container_width=True,
            config=CHART_CONFIG,
        )

    st.divider()

    st.subheader("Zone-wise prediction details")
    _render_zone_table(analysis.snapshot)

    st.divider()

    _render_warnings(analysis)

    st.divider()

    st.caption(
        "Important: Thresholds and recommended actions are configurable "
        "prototype rules. Organisers must verify conditions and make all "
        "operational safety decisions. Camera calibration and real-world "
        "validation are required before operational use."
    )