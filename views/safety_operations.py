
"""Compact Safety Operations & Analytics dashboard."""

from __future__ import annotations

import html

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from crowd import venue
from crowd.analytics import run_analysis, SEVERITY_RANK
from crowd.simulator import DEFAULT_SEED, simulate_history
from ui import theme


SEVERITY_COLORS = {
    "INFO": theme.BLUE,
    "WARNING": theme.WARN,
    "HIGH": theme.HIGH,
    "CRITICAL": theme.CRIT,
}


@st.cache_data(show_spinner=False, max_entries=8)
def _get_history(tick: int, seed: int):
    return simulate_history(tick, seed=seed)


def _render_header(tick: int):
    st.markdown(
        theme.page_header(
            "Safety Operations & Analytics",
            "Live alerts · Organiser response · Venue performance",
            (
                '<span class="ci-chip">OPERATIONS CENTRE</span>'
                f'<span class="ci-chip">{venue.clock_label(tick)}</span>'
            ),
        ),
        unsafe_allow_html=True,
    )


def _render_metrics(analysis):
    metrics = analysis.metrics
    columns = st.columns(5)

    values = [
        ("Venue occupancy", f"{metrics['venue_occupancy']:.1%}"),
        ("People inside", f"{metrics['total_population']:,}"),
        ("Active alerts", str(metrics["active_alert_count"])),
        ("Zones at risk", str(metrics["risk_count"])),
        ("Predicted risk zones", str(len(metrics["predicted_zones"]))),
    ]

    for col, (label, value) in zip(columns, values):
        with col:
            st.metric(label, value)


def _render_response_centre(analysis):
    """Compact alert list with a clearly identified organiser checklist."""

    st.markdown(
        theme.panel_title(
            "Live Response Centre",
            "Current alerts and recommended safety responses",
        ),
        unsafe_allow_html=True,
    )

    active = sorted(
        analysis.active_alerts,
        key=lambda alert: SEVERITY_RANK.get(alert["severity"], 0),
        reverse=True,
    )

    if not active:
        st.success("No active safety alerts. Continue monitoring the venue.")
        return

    counts = {
        level: sum(
            1 for alert in active if alert["severity"] == level
        )
        for level in ("CRITICAL", "HIGH", "WARNING", "INFO")
    }

    count_cols = st.columns(4)

    for col, level in zip(
        count_cols, ("CRITICAL", "HIGH", "WARNING", "INFO")
    ):
        with col:
            col.metric(level, counts[level])

    st.markdown(
        """
        <div style="
            background:rgba(34,211,238,0.09);
            border:1px solid rgba(34,211,238,0.35);
            border-left:4px solid #22D3EE;
            border-radius:10px;
            padding:13px 16px;
            margin:14px 0 12px 0;">
            <div style="
                color:#22D3EE;
                font-size:13px;
                font-weight:800;
                letter-spacing:0.8px;">
                ORGANISER ACTION CHECKLIST
            </div>
            <div style="
                color:#DCE7F5;
                font-size:12px;
                margin-top:5px;">
                Review each alert and its recommended response.
                Tick <b>Completed</b> only after the action has been carried out.
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    completed = 0

    for index, alert in enumerate(active):
        severity = alert["severity"]
        color = SEVERITY_COLORS.get(severity, theme.MUTED)

        action_key = (
            f"safety_action_{alert['rule']}_"
            f"{alert['zone_id']}_{alert['tick']}"
        )

        with st.container(border=True):
            left, right = st.columns([5, 1.35])

            with left:
                st.markdown(
                    f"<span style='color:{color};font-weight:800;"
                    f"font-size:11px'>{html.escape(severity)}</span>"
                    f" &nbsp; **{html.escape(str(alert['zone']))}**",
                    unsafe_allow_html=True,
                )

            with right:
                done = st.checkbox(
                    "Completed",
                    key=action_key,
                )

                if done:
                    completed += 1

            with st.expander("View alert details and recommended action"):
                st.write(alert["description"])
                st.markdown("**Recommended organiser response**")
                st.info(alert["action"])
                st.caption(
                    f"Alert time: {alert['time']} · Rule: {alert['rule']}"
                )

    st.progress(completed / len(active))

    st.caption(
        f"{completed} of {len(active)} organiser actions marked as completed."
        " Completion status is held in the current Streamlit session."
    )


def _make_occupancy_chart(snapshot):
    display = snapshot.reset_index()

    status_map = {
        "NORMAL": "INFO",
        "BUSY": "WARNING",
        "CROWDED": "HIGH",
        "CRITICAL": "CRITICAL",
    }

    fig = go.Figure()

    fig.add_trace(
        go.Bar(
            x=display["zone_name"],
            y=display["occupancy"] * 100,
            marker_color=[
                SEVERITY_COLORS.get(
                    status_map.get(status, "INFO"),
                    theme.BLUE,
                )
                for status in display["status"]
            ],
            hovertemplate=(
                "%{x}<br>Occupancy: %{y:.1f}%<extra></extra>"
            ),
        )
    )

    for threshold, label in [
        (60, "Busy"),
        (75, "Crowded"),
        (90, "Critical"),
    ]:
        fig.add_hline(
            y=threshold,
            line_dash="dash",
            line_color="rgba(148,163,184,0.55)",
            annotation_text=f"{label} · {threshold}%",
            annotation_position="top right",
        )

    fig.update_layout(
        height=330,
        template="plotly_dark",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        margin=dict(l=10, r=15, t=35, b=75),
        yaxis_title="Occupancy (%)",
        xaxis_title="",
        showlegend=False,
    )

    fig.update_yaxes(range=[0, 105])

    return fig


def _render_zone_analytics(analysis):
    st.markdown(
        theme.panel_title(
            "Zone Status",
            "Current occupancy, movement and 10-minute projection",
        ),
        unsafe_allow_html=True,
    )

    display = analysis.snapshot.reset_index().copy()

    table = display[
        [
            "zone_id",
            "zone_name",
            "population",
            "occupancy",
            "status",
            "entering",
            "leaving",
            "predicted_occupancy",
        ]
    ].copy()

    table["occupancy"] = table["occupancy"].map(
        lambda value: f"{value:.1%}"
    )

    table["predicted_occupancy"] = table[
        "predicted_occupancy"
    ].map(lambda value: f"{value:.1%}")

    table = table.rename(
        columns={
            "zone_id": "ID",
            "zone_name": "Zone",
            "population": "People",
            "occupancy": "Occupancy",
            "status": "Status",
            "entering": "In/min",
            "leaving": "Out/min",
            "predicted_occupancy": "10-min forecast",
        }
    )

    st.dataframe(
        table,
        use_container_width=True,
        hide_index=True,
    )

    with st.expander("View occupancy comparison chart"):
        st.plotly_chart(
            _make_occupancy_chart(analysis.snapshot),
            use_container_width=True,
            config={"displayModeBar": False},
        )


def _render_flow_analytics(analysis):
    metrics = analysis.metrics

    st.markdown(
        theme.panel_title(
            "Movement Analytics",
            "Venue arrivals, departures and movement performance",
        ),
        unsafe_allow_html=True,
    )

    columns = st.columns(4)

    values = [
        ("Arrivals / min", metrics["arrivals"]),
        ("Departures / min", metrics["departures"]),
        ("Average speed", f"{metrics['avg_speed']:.2f} m/s"),
        ("Population change", f"{metrics['population_delta_5m']:+,}"),
    ]

    for col, (label, value) in zip(columns, values):
        with col:
            col.metric(label, value)

    with st.expander("View movement trends"):
        arrival_series = (
            analysis.history[
                analysis.history["zone_id"] == "Z01"
            ][["tick", "entering"]]
            .rename(columns={"entering": "arrivals"})
        )

        departure_series = (
            analysis.history[
                analysis.history["zone_id"].isin(["Z08", "Z09"])
            ]
            .groupby("tick")["leaving"]
            .sum()
            .reset_index(name="departures")
        )

        flow = arrival_series.merge(
            departure_series,
            on="tick",
            how="left",
        ).fillna(0)

        fig = go.Figure()

        fig.add_trace(
            go.Scatter(
                x=flow["tick"],
                y=flow["arrivals"],
                mode="lines",
                name="Arrivals",
                line=dict(color=theme.CYAN, width=2.5),
            )
        )

        fig.add_trace(
            go.Scatter(
                x=flow["tick"],
                y=flow["departures"],
                mode="lines",
                name="Departures",
                line=dict(color=theme.WARN, width=2.5),
            )
        )

        fig.update_layout(
            height=280,
            template="plotly_dark",
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            margin=dict(l=10, r=10, t=20, b=35),
            xaxis_title="Simulation minute",
            yaxis_title="People per minute",
            legend=dict(orientation="h", y=1.12),
        )

        st.plotly_chart(
            fig,
            use_container_width=True,
            config={"displayModeBar": False},
        )


def _render_history_and_reports(analysis):
    st.markdown(
        theme.panel_title(
            "History & Reports",
            "Review previous alerts and export venue data",
        ),
        unsafe_allow_html=True,
    )

    left, right = st.columns([2, 1], gap="large")

    events = analysis.alerts

    with left:
        st.markdown("**Alert history**")

        if not events:
            st.info("No alert events in the current simulation window.")
        else:
            rows = [
                {
                    "Time": event["time"],
                    "Zone": event["zone"],
                    "Severity": event["severity"],
                    "Description": event["description"],
                }
                for event in events
            ]

            st.dataframe(
                pd.DataFrame(rows),
                use_container_width=True,
                hide_index=True,
            )

    with right:
        st.markdown("**Download reports**")

        snapshot_csv = (
            analysis.snapshot.reset_index()
            .to_csv(index=False)
            .encode("utf-8")
        )

        alerts_csv = (
            pd.DataFrame(events)
            .to_csv(index=False)
            .encode("utf-8")
        )

        st.download_button(
            "Download zone analytics CSV",
            data=snapshot_csv,
            file_name="crowdintelligence_zone_analytics.csv",
            mime="text/csv",
            use_container_width=True,
        )

        st.download_button(
            "Download alert history CSV",
            data=alerts_csv,
            file_name="crowdintelligence_alert_history.csv",
            mime="text/csv",
            use_container_width=True,
        )

    st.caption(
        "Reports contain simulation data and rule-generated alerts, "
        "not verified real-world incident records."
    )


def render() -> None:
    """Render the compact Safety Operations & Analytics dashboard."""

    tick = int(st.session_state.get("sim_tick", 108))

    history = _get_history(tick, DEFAULT_SEED)
    analysis = run_analysis(history)

    _render_header(tick)
    _render_metrics(analysis)

    st.divider()

    _render_response_centre(analysis)

    st.divider()

    _render_zone_analytics(analysis)

    with st.expander("Additional venue movement analytics"):
        _render_flow_analytics(analysis)

    st.divider()

    _render_history_and_reports(analysis)

    st.caption(
        "Safety Operations & Analytics · Rule-based simulation · "
        f"Simulation time: {venue.clock_label(tick)}"
    )