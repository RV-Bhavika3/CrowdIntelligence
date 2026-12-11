"""Milestone 1 - Organiser Command Centre page."""
from __future__ import annotations
from crowd.shared_state import save_simulation_tick

import html
import time

import plotly.graph_objects as go
import streamlit as st

from crowd import venue
from crowd.analytics import (
    Analysis, classify_occupancy, run_analysis, venue_series, zone_series,
)
from crowd.simulator import DEFAULT_SEED, simulate_history
from ui import theme
from ui.blueprint import build_blueprint, zone_from_selection

CHART_CONFIG = {"displayModeBar": False}


# --------------------------------------------------------------------------- #
# Data
# --------------------------------------------------------------------------- #
@st.cache_data(show_spinner=False, max_entries=8)
def _analyse(tick: int, seed: int) -> Analysis:
    return run_analysis(simulate_history(tick, seed=seed))


def _auto_advance() -> None:
    """Advance the simulation by one minute when the refresh interval has elapsed."""
    now = time.time()
    if not st.session_state.get("auto_refresh", True):
        st.session_state["last_tick_ts"] = now
        return
    interval = float(st.session_state.get("refresh_seconds", 5))
    elapsed = now - st.session_state.get("last_tick_ts", now)
    if elapsed >= interval * 0.9:
        st.session_state["sim_tick"] += 1
        st.session_state["last_tick_ts"] = now


def _on_zone_pick() -> None:
    st.session_state["selected_zone"] = st.session_state["zone_picker"]
    st.session_state["chart_ver"] += 1       # drops any stale map selection
    st.session_state["last_click"] = None


# --------------------------------------------------------------------------- #
# Metric cards
# --------------------------------------------------------------------------- #
def _cards(m: dict) -> str:
    # 1. People present
    if m["arrivals"] > m["departures"] * 1.1 + 5:
        trend_text, trend_color = "Filling up", theme.CYAN
    elif m["departures"] > m["arrivals"] * 1.1 + 5:
        trend_text, trend_color = "Emptying", theme.BLUE
    else:
        trend_text, trend_color = "Stable", theme.MUTED
    card1 = theme.metric_card(
        "Estimated People Present", f"{m['total_population']:,}",
        f"of {m['total_capacity']:,} total operating capacity · "
        f"{m['population_delta_5m']:+,} in 5 min",
        trend_text, trend_color, "users")

    # 2. Venue occupancy
    status = m["venue_status"]
    sub2 = {"NORMAL": "Comfortable operating level", "BUSY": "Busy - monitor closely",
            "CROWDED": "Crowded - prepare crowd controls",
            "CRITICAL": "Critical - act immediately"}[status]
    card2 = theme.metric_card("Venue Occupancy", f"{m['venue_occupancy']:.0%}", sub2,
                              status.title(), theme.STATUS_COLORS[status], "gauge")

    # 3. Active risk zones
    n = m["risk_count"]
    if n == 0:
        sub3, p3, c3 = "All zones within safe limits", "Clear", theme.OK
    else:
        names = ", ".join(m["risk_zones"][:2]) + (f" +{n - 2} more" if n > 2 else "")
        sub3 = names
        p3, c3 = ("Watch", theme.WARN) if n <= 2 else ("Action needed", theme.HIGH)
    card3 = theme.metric_card("Active Risk Zones", str(n), sub3, p3, c3, "alert")

    # 4. Average crowd movement
    pace = m["pace"]
    if pace >= 0.70:
        p4, c4 = "Free flowing", theme.OK
    elif pace >= 0.45:
        p4, c4 = "Slowing", theme.WARN
    elif pace >= 0.30:
        p4, c4 = "Restricted", theme.HIGH
    else:
        p4, c4 = "Congested", theme.CRIT
    card4 = theme.metric_card("Average Crowd Movement", f"{m['avg_speed']:.2f} m/s",
                              f"Population-weighted · {pace:.0%} of free-flow pace",
                              p4, c4, "activity")

    # 5. Congestion alerts
    count = m["active_alert_count"]
    if m["critical_alerts"]:
        p5, c5 = "Critical", theme.CRIT
    elif m["high_alerts"]:
        p5, c5 = "Elevated", theme.HIGH
    elif count:
        p5, c5 = "Monitoring", theme.WARN
    else:
        p5, c5 = "Clear", theme.OK
    card5 = theme.metric_card("Congestion Alerts", str(count),
                              f"Active now · {m['critical_alerts']} critical · {m['high_alerts']} high",
                              p5, c5, "bell")

    # 6. Predicted congestion
    pz = m["predicted_zones"]
    if pz:
        value6 = f"{len(pz)} zone" + ("s" if len(pz) > 1 else "")
        sub6 = f"{pz[0][0]} → {pz[0][1]:.0%} in {10} min"
        p6, c6 = "Watch", theme.WARN
    else:
        value6, sub6, p6, c6 = "None", "No zone projected to reach 90%+ in 10 min", "Stable", theme.OK
    card6 = theme.metric_card("Predicted Congestion", value6, sub6, p6, c6, "trend")

    return theme.cards_grid([card1, card2, card3, card4, card5, card6])


# --------------------------------------------------------------------------- #
# Charts
# --------------------------------------------------------------------------- #
def _occupancy_chart(snap, selected: str) -> go.Figure:
    d = snap.reset_index().sort_values("occupancy")
    colors = [theme.STATUS_COLORS[s] for s in d["status"]]
    outlines = [theme.CYAN if z == selected else "rgba(0,0,0,0)" for z in d["zone_id"]]
    fig = go.Figure(go.Bar(
        x=d["occupancy"], y=d["zone_name"], orientation="h",
        marker=dict(color=colors, line=dict(color=outlines, width=2)),
        text=[f"{v:.0%}" for v in d["occupancy"]], textposition="outside",
        textfont=dict(color=theme.TEXT, size=11), cliponaxis=False,
        customdata=d[["population", "capacity", "status"]].to_numpy(),
        hovertemplate=("<b>%{y}</b><br>Occupancy: %{x:.0%}<br>"
                       "Population: %{customdata[0]:,} / %{customdata[1]:,}<br>"
                       "Status: %{customdata[2]}<extra></extra>"),
    ))
    for x, label in ((0.60, "Busy"), (0.75, "Crowded"), (0.90, "Critical")):
        fig.add_vline(x=x, line_dash="dot", line_width=1, line_color="rgba(148,163,184,0.45)",
                      annotation_text=label, annotation_position="top",
                      annotation_font=dict(size=10, color=theme.MUTED))
    theme.style_figure(fig, height=370)
    fig.update_layout(showlegend=False, margin=dict(l=8, r=30, t=30, b=8), bargap=0.35)
    fig.update_xaxes(range=[0, 1.1], tickformat=".0%", dtick=0.25)
    return fig


def _flow_chart(result: Analysis, selected: str, scope: str) -> go.Figure:
    if scope == "Whole venue":
        s = venue_series(result.history).tail(60)
        a, b = s["arrivals"], s["departures"]
        names = ("Entering venue (Main Entrance)", "Leaving venue (Exit A + B)")
    else:
        s = zone_series(result.history, selected).tail(60)
        a, b = s["entering"], s["leaving"]
        names = (f"Entering {venue.ZONE_BY_ID[selected].name}",
                 f"Leaving {venue.ZONE_BY_ID[selected].name}")
    ticks = s["tick"].to_numpy()
    labels = s["time"].tolist()
    step = max(1, len(ticks) // 6)

    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=ticks, y=a, name=names[0], mode="lines", customdata=labels,
        line=dict(color=theme.CYAN, width=2.4, shape="spline", smoothing=0.6),
        fill="tozeroy", fillcolor=theme.rgba(theme.CYAN, 0.10),
        hovertemplate="%{customdata} · entering %{y:,}/min<extra></extra>"))
    fig.add_trace(go.Scatter(
        x=ticks, y=b, name=names[1], mode="lines", customdata=labels,
        line=dict(color=theme.BLUE, width=2.4, shape="spline", smoothing=0.6),
        fill="tozeroy", fillcolor=theme.rgba(theme.BLUE, 0.10),
        hovertemplate="%{customdata} · leaving %{y:,}/min<extra></extra>"))
    theme.style_figure(fig, height=335)
    fig.update_layout(hovermode="closest")
    fig.update_xaxes(tickmode="array", tickvals=ticks[::step], ticktext=labels[::step])
    fig.update_yaxes(title_text="People per minute", rangemode="tozero")
    return fig


def _sparkline(result: Analysis, zone_id: str) -> go.Figure:
    s = zone_series(result.history, zone_id).tail(60)
    color = theme.STATUS_COLORS[str(s["status"].iloc[-1])]
    fig = go.Figure(go.Scatter(
        x=s["tick"], y=s["occupancy"], mode="lines", customdata=s["time"],
        line=dict(color=color, width=2.2), fill="tozeroy", fillcolor=theme.rgba(color, 0.12),
        hovertemplate="%{customdata} · %{y:.0%}<extra></extra>"))
    fig.add_hline(y=0.90, line_dash="dot", line_width=1, line_color="rgba(248,113,113,0.6)")
    theme.style_figure(fig, height=150)
    fig.update_layout(showlegend=False, margin=dict(l=4, r=4, t=6, b=4), hovermode="closest")
    fig.update_xaxes(visible=False)
    fig.update_yaxes(range=[0, 1.05], tickformat=".0%", dtick=0.5)
    return fig


# --------------------------------------------------------------------------- #
# HTML panels
# --------------------------------------------------------------------------- #
def _zone_panel_html(zone_id: str, snap) -> str:
    zone = venue.ZONE_BY_ID[zone_id]
    r = snap.loc[zone_id]
    status = str(r["status"])
    color = theme.STATUS_COLORS[status]
    occ = float(r["occupancy"])
    trend_pts = float(r["trend_5m"]) * 100.0
    tiles = [
        ("Estimated population", f"{int(r['population']):,}"),
        ("Max operating capacity", f"{zone.capacity:,}"),
        ("Occupancy", f"{occ:.0%}"),
        ("5-min trend", f"{trend_pts:+.1f} pts"),
        ("People entering", f"{int(r['entering']):,}/min"),
        ("People leaving", f"{int(r['leaving']):,}/min"),
        ("Avg movement speed", f"{float(r['speed']):.2f} m/s"),
        ("Net flow", f"{int(r['net_flow']):+,}/min"),
    ]
    tiles_html = "".join(
        f'<div class="ci-stat"><div class="ci-stat-label">{label}</div>'
        f'<div class="ci-stat-value">{value}</div></div>' for label, value in tiles)
    indicators = "".join(f"<li>{html.escape(t)}</li>" for t in r["indicators"])
    name = html.escape(zone.name)
    desc = html.escape(zone.description)
    width = min(occ, 1.0) * 100.0
    return (
        f'<div class="ci-zone-head"><div><div class="ci-zone-id">{zone_id} · ZONE DETAIL</div>'
        f'<div class="ci-zone-name">{name}</div></div>{theme.pill(status.title(), color)}</div>'
        f'<div class="ci-zone-desc">{desc}</div>'
        f'<div class="ci-occ-row"><span class="ci-occ-big" style="color:{color}">{occ:.0%}</span>'
        f'<span class="ci-occ-cap">of {zone.capacity:,} operating capacity</span></div>'
        f'<div class="ci-bar"><i style="width:{width:.1f}%;background:{color}"></i></div>'
        f'<div class="ci-stats">{tiles_html}</div>'
        f'<div class="ci-ind-title">RULE-BASED INDICATORS</div><ul class="ci-ind">{indicators}</ul>'
    )


def _alerts_html(events: list[dict]) -> str:
    if not events:
        return '<div class="ci-empty">No alerts in the current window.</div>'
    cards = []
    for ev in events:
        color = theme.SEVERITY_COLORS[ev["severity"]]
        live = '<span class="ci-alert-live">ACTIVE</span>' if ev.get("ongoing") else ""
        cards.append(
            f'<div class="ci-alert" style="border-left-color:{color}">'
            f'<div class="ci-alert-top"><span class="ci-sev" style="color:{color};'
            f'background:{theme.rgba(color, 0.14)}">{ev["severity"]}</span>'
            f'<span class="ci-alert-zone">{html.escape(ev["zone"])}</span>{live}'
            f'<span class="ci-alert-time">{ev["time"]}</span></div>'
            f'<div class="ci-alert-desc">{html.escape(ev["description"])}</div>'
            f'<div class="ci-alert-action"><b>Suggested action:</b> {html.escape(ev["action"])}</div>'
            f'</div>')
    return '<div class="ci-alerts">' + "".join(cards) + "</div>"


# --------------------------------------------------------------------------- #
# Page
# --------------------------------------------------------------------------- #
def _dashboard() -> None:
    _auto_advance()
    tick = int(st.session_state["sim_tick"])
    save_simulation_tick(tick)
    result = _analyse(tick, DEFAULT_SEED)
    snap, metrics = result.snapshot, result.metrics

    # Header
    right = (f'<div class="ci-clock"><span>SIM TIME</span><b>{venue.clock_label(tick)}</b></div>'
             f'<span class="ci-chip">{venue.event_phase(tick)}</span>'
             f'<span class="ci-chip">{venue.minutes_to_next_milestone(tick)}</span>')
    st.markdown(theme.page_header(
        "Command Centre",
        "Live crowd overview · simulated feed · rule-based analytics", right),
        unsafe_allow_html=True)

    # Metric cards
    st.markdown(_cards(metrics), unsafe_allow_html=True)

    # Resolve map click BEFORE drawing, so the highlight is never one refresh behind.
    chart_key = f"blueprint_{st.session_state['chart_ver']}"
    clicked = zone_from_selection(st.session_state.get(chart_key))
    if clicked and clicked != st.session_state.get("last_click"):
        st.session_state["selected_zone"] = clicked
        st.session_state["last_click"] = clicked
    selected = st.session_state["selected_zone"]
    st.session_state["zone_picker"] = selected

    # Map + zone detail
    left, right_col = st.columns([2.15, 1], gap="medium")
    with left:
        with st.container(key="panel_map"):
            st.markdown(theme.panel_title("Live venue blueprint",
                                          "Click a zone on the map, or use the zone selector"),
                        unsafe_allow_html=True)
            st.markdown(theme.status_legend(), unsafe_allow_html=True)
            fig = build_blueprint(snap, result.flow_levels, selected)
            st.plotly_chart(fig, key=chart_key, on_select="rerun",
                            selection_mode="points", config=CHART_CONFIG)
    with right_col:
        with st.container(key="panel_zone"):
            st.selectbox("Inspect zone", options=list(venue.ZONE_IDS),
                         format_func=lambda z: venue.ZONE_BY_ID[z].name,
                         key="zone_picker", on_change=_on_zone_pick)
            st.markdown(_zone_panel_html(selected, snap), unsafe_allow_html=True)
            st.markdown(theme.panel_title("Occupancy trend", "last 60 min"),
                        unsafe_allow_html=True)
            st.plotly_chart(_sparkline(result, selected), key="zone_spark", config=CHART_CONFIG)

    # Charts
    c1, c2 = st.columns(2, gap="medium")
    with c1:
        with st.container(key="panel_occ"):
            st.markdown(theme.panel_title("Crowd occupancy by zone",
                                          "% of operating capacity"), unsafe_allow_html=True)
            st.plotly_chart(_occupancy_chart(snap, selected), key="occ_chart",
                            config=CHART_CONFIG)
    with c2:
        with st.container(key="panel_flow"):
            st.markdown(theme.panel_title("People entering vs leaving",
                                          "last 60 min · per minute"), unsafe_allow_html=True)
            scope = st.radio("Scope", ["Whole venue", "Selected zone"], horizontal=True,
                             key="flow_scope", label_visibility="collapsed")
            st.plotly_chart(_flow_chart(result, selected, scope), key="flow_chart",
                            config=CHART_CONFIG)

    # Alerts
    with st.container(key="panel_alerts"):
        st.markdown(theme.panel_title("Recent alerts",
                                      "rule-based · newest first"), unsafe_allow_html=True)
        mode = st.radio("Alert filter", ["All alerts", "High & critical only"], horizontal=True,
                        key="alert_filter", label_visibility="collapsed")
        events = result.alerts
        if mode != "All alerts":
            events = [e for e in events if e["severity"] in ("HIGH", "CRITICAL")]
        st.markdown(_alerts_html(events[:6]), unsafe_allow_html=True)


def render() -> None:
    """Render the Command Centre; auto-refreshes as a fragment so the sidebar stays still."""
    auto = bool(st.session_state.get("auto_refresh", True))
    seconds = float(st.session_state.get("refresh_seconds", 5))
    fragment = st.fragment(run_every=seconds if auto else None)(_dashboard)
    fragment()