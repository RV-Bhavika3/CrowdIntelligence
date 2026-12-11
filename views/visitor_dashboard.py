"""CrowdIntelligence - light, mobile-first visitor dashboard."""

from __future__ import annotations

import html
import streamlit as st

from crowd import venue
from crowd.analytics import run_analysis
from crowd.shared_state import load_simulation_tick
from crowd.simulator import DEFAULT_SEED, START_TICK, simulate_history
from ui.blueprint import build_blueprint, zone_from_selection


STATUS_COLORS = {
    "NORMAL": "#16834A",
    "BUSY": "#A96800",
    "CROWDED": "#C65B16",
    "CRITICAL": "#C62828",
}
STATUS_BACKGROUNDS = {
    "NORMAL": "#E8F6EE",
    "BUSY": "#FFF4D9",
    "CROWDED": "#FFF0E5",
    "CRITICAL": "#FDECEC",
}


@st.cache_data(show_spinner=False, max_entries=8)
def _get_analysis(tick: int):
    history = simulate_history(tick, seed=DEFAULT_SEED)
    return run_analysis(history)


def _safe(value) -> str:
    return html.escape(str(value))


def _status_message(status: str) -> str:
    messages = {
        "NORMAL": "Comfortable crowd levels",
        "BUSY": "Getting busy — plan your visit",
        "CROWDED": "Crowded — consider another area",
        "CRITICAL": "Very crowded — avoid entering this area",
    }
    return messages.get(status, "Status unavailable")


def _status_badge(status: str) -> str:
    color = STATUS_COLORS.get(status, "#64748B")
    background = STATUS_BACKGROUNDS.get(status, "#F1F5F9")
    return (
        f'<span class="status-badge" style="color:{color};'
        f'background:{background}">{_safe(status)}</span>'
    )


def _visitor_css() -> None:
    st.markdown(
        """
        <style>
        .stApp, [data-testid="stAppViewContainer"] {
            background: #F5F7FB !important;
            color: #172033 !important;
        }
        [data-testid="stHeader"] { background: #F5F7FB !important; }
        [data-testid="stMain"] { background: #F5F7FB !important; }
        .block-container {
            max-width: 1180px;
            padding-top: 1.5rem;
            padding-bottom: 2.5rem;
        }
        [data-testid="stMarkdownContainer"] p,
        [data-testid="stMarkdownContainer"] li,
        [data-testid="stCaptionContainer"] {
            color: #526174;
        }
        h1, h2, h3, h4, label {
            color: #172033 !important;
        }
        .visitor-hero {
            background: linear-gradient(120deg,#FFFFFF,#EAF4FF);
            border: 1px solid #D9E5F2;
            border-radius: 22px;
            padding: 27px;
            margin: 8px 0 24px 0;
            box-shadow: 0 8px 24px rgba(25,50,80,.05);
        }
        .visitor-eyebrow {
            color: #1769AA;
            font-size: 11px;
            font-weight: 800;
            letter-spacing: 1.7px;
            text-transform: uppercase;
        }
        .visitor-heading {
            color: #172033;
            font-size: clamp(29px,5vw,43px);
            font-weight: 850;
            line-height: 1.12;
            margin: 13px 0 8px 0;
        }
        .visitor-subtitle {
            color: #526174;
            font-size: 14px;
            line-height: 1.6;
        }
        .visitor-live {
            display: inline-flex;
            align-items: center;
            gap: 7px;
            border: 1px solid #B9E7CF;
            background: #E8F7EF;
            color: #16834A;
            border-radius: 30px;
            padding: 7px 12px;
            font-size: 11px;
            font-weight: 800;
            letter-spacing: .7px;
        }
        .visitor-dot {
            width: 7px; height: 7px;
            background: #16A765; border-radius: 50%;
            display: inline-block;
        }
        .visitor-section {
            color: #172033;
            font-size: 20px;
            font-weight: 800;
            margin: 22px 0 4px 0;
        }
        .visitor-muted {
            color: #64748B;
            font-size: 12px;
            margin-bottom: 13px;
        }
        .visitor-card {
            background: #FFFFFF;
            border: 1px solid #E1E8F0;
            border-radius: 16px;
            padding: 17px;
            min-height: 112px;
            box-shadow: 0 3px 12px rgba(25,50,80,.035);
        }
        .visitor-card-label {
            color: #64748B;
            font-size: 10px;
            font-weight: 800;
            letter-spacing: .8px;
            text-transform: uppercase;
        }
        .visitor-card-value {
            color: #172033;
            font-size: 29px;
            font-weight: 850;
            margin-top: 8px;
        }
        .status-badge {
            display: inline-block;
            border-radius: 20px;
            padding: 5px 10px;
            font-size: 10px;
            font-weight: 800;
            letter-spacing: .4px;
        }
        .visitor-zone-grid {
            display: grid;
            grid-template-columns: repeat(auto-fit,minmax(205px,1fr));
            gap: 12px;
            margin-top: 12px;
        }
        .visitor-zone-card, .visitor-facility-card {
            background: #FFFFFF;
            border: 1px solid #E1E8F0;
            border-radius: 15px;
            padding: 15px;
            box-shadow: 0 3px 12px rgba(25,50,80,.03);
        }
        .visitor-zone-name {
            color: #172033;
            font-size: 14px;
            font-weight: 800;
            margin-bottom: 7px;
        }
        .visitor-zone-description {
            color: #64748B;
            font-size: 11px;
            min-height: 28px;
            line-height: 1.5;
            margin-bottom: 11px;
        }
        .visitor-zone-track {
            background: #E8EDF4;
            height: 7px;
            border-radius: 10px;
            overflow: hidden;
            margin-top: 11px;
        }
        .visitor-zone-fill { height: 7px; border-radius: 10px; }
        .visitor-info-card {
            background: #FFFFFF;
            border: 1px solid #E1E8F0;
            border-radius: 15px;
            padding: 16px;
            min-height: 100px;
        }
        .visitor-info-title {
            color: #172033;
            font-weight: 800;
            font-size: 14px;
            margin-bottom: 6px;
        }
        .visitor-info-text {
            color: #64748B;
            font-size: 12px;
            line-height: 1.55;
        }
        .visitor-footer {
            text-align: center;
            color: #718096;
            font-size: 11px;
            padding: 25px 5px 5px 5px;
        }
        div[data-testid="stMetric"] {
            background: #FFFFFF;
            border: 1px solid #E1E8F0;
            border-radius: 13px;
            padding: 12px;
        }
        div[data-testid="stAlert"] { border-radius: 12px; }
        @media(max-width:600px) {
            .block-container { padding-left: 1rem; padding-right: 1rem; }
            .visitor-hero { padding: 21px; }
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def _find_facilities():
    """Return facilities only when their names are present in venue configuration."""
    keywords = {
        "entrance": "🚪",
        "exit": "🚶",
        "restroom": "🚻",
        "toilet": "🚻",
        "medical": "🏥",
        "first aid": "🩺",
        "food": "🍽️",
        "water": "💧",
        "help": "ℹ️",
        "security": "🛡️",
    }
    found = []
    for zone_id in venue.ZONE_IDS:
        zone = venue.ZONE_BY_ID[zone_id]
        name = zone.name.lower()
        for keyword, emoji in keywords.items():
            if keyword in name:
                found.append((emoji, zone.name, zone_id))
                break
    return found


def _render_visitor_dashboard() -> None:
    tick = load_simulation_tick(START_TICK)
    result = _get_analysis(tick)
    snapshot = result.snapshot
    metrics = result.metrics

    status = str(metrics["venue_status"])
    occupancy = float(metrics["venue_occupancy"])
    status_color = STATUS_COLORS.get(status, "#64748B")

    # Event welcome header
    st.markdown(
        f'<div class="visitor-hero">'
        f'<div style="display:flex;justify-content:space-between;'
        f'align-items:center;gap:12px;flex-wrap:wrap">'
        f'<div class="visitor-eyebrow">CrowdIntelligence · Your event companion</div>'
        f'<div class="visitor-live"><span class="visitor-dot"></span> VENUE STATUS</div>'
        f'</div>'
        f'<div class="visitor-heading">Enjoy the show.</div>'
        f'<div class="visitor-subtitle">Check crowd conditions, find facilities '
        f'and move around the venue with confidence.</div>'
        f'<div style="color:#64748B;font-size:11px;margin-top:17px;'
        f'letter-spacing:.8px">{_safe(venue.EVENT_NAME)}</div>'
        f'</div>',
        unsafe_allow_html=True,
    )

    st.markdown(
        '<div class="visitor-section">Live venue overview</div>'
        '<div class="visitor-muted">A quick view of crowd conditions across the venue.</div>',
        unsafe_allow_html=True,
    )

    a, b, c = st.columns(3, gap="small")
    with a:
        st.markdown(
            f'<div class="visitor-card"><div class="visitor-card-label">'
            f'Venue occupancy</div><div class="visitor-card-value">'
            f'{occupancy:.0%}</div><div style="color:{status_color};'
            f'font-size:11px;font-weight:800;margin-top:4px">'
            f'{_safe(status)}</div></div>',
            unsafe_allow_html=True,
        )
    with b:
        st.markdown(
            f'<div class="visitor-card"><div class="visitor-card-label">'
            f'Estimated people present</div><div class="visitor-card-value">'
            f'{int(metrics["total_population"]):,}</div>'
            f'<div style="color:#64748B;font-size:11px;margin-top:4px">'
            f'Estimated attendance</div></div>',
            unsafe_allow_html=True,
        )
    with c:
        st.markdown(
            f'<div class="visitor-card"><div class="visitor-card-label">'
            f'Zones needing attention</div><div class="visitor-card-value">'
            f'{int(metrics["risk_count"])}</div>'
            f'<div style="color:#64748B;font-size:11px;margin-top:4px">'
            f'Crowded or busy areas</div></div>',
            unsafe_allow_html=True,
        )

    st.progress(min(max(occupancy, 0.0), 1.0))
    st.caption(_status_message(status))

    # Venue map and destination selector
    st.markdown(
        '<div class="visitor-section">Find your destination</div>'
        '<div class="visitor-muted">Choose an area or select a zone directly on the map.</div>',
        unsafe_allow_html=True,
    )

    selected_key = "visitor_selected_zone"
    destination_key = "visitor_destination"
    st.session_state.setdefault(selected_key, "Z04")
    st.session_state.setdefault(destination_key, st.session_state[selected_key])

    chart_key = "visitor_blueprint"
    clicked = zone_from_selection(st.session_state.get(chart_key))
    if (
        clicked
        and clicked in venue.ZONE_IDS
        and clicked != st.session_state.get(selected_key)
    ):
        st.session_state[selected_key] = clicked
        st.session_state[destination_key] = clicked

    if st.session_state[destination_key] not in venue.ZONE_IDS:
        st.session_state[destination_key] = venue.ZONE_IDS[0]

    destination = st.selectbox(
        "Choose a destination",
        options=list(venue.ZONE_IDS),
        format_func=lambda zone_id: (
            f"{zone_id} · {venue.ZONE_BY_ID[zone_id].name}"
        ),
        key=destination_key,
    )
    st.session_state[selected_key] = destination

    fig = build_blueprint(snapshot, result.flow_levels, destination, height=390, show_flows=False)

    # Visitor-only map adjustment: give Main Entrance more room.
    entrance_path = "M 34.00,2.00 L 66.00,2.00 L 66.00,5.00 L 62.00,8.00 L 38.00,8.00 L 34.00,5.00 Z"
    expanded_entrance_path = "M 28.00,1.50 L 72.00,1.50 L 72.00,6.00 L 64.00,9.50 L 36.00,9.50 L 28.00,6.00 Z"

    for shape in fig.layout.shapes:
        if shape.type == "path" and shape.path == entrance_path:
            shape.path = expanded_entrance_path

    for annotation in fig.layout.annotations:
        if "MAIN ENTRANCE" in str(annotation.text).upper():
            annotation.y = 5.0
            annotation.x = 52

    # Keep the existing venue blueprint, while matching the visitor light theme.
    fig.update_layout(
        paper_bgcolor="#FFFFFF",
        plot_bgcolor="#FFFFFF",
        font_color="#243247",
        margin=dict(l=10, r=10, t=25, b=10),
    )
    st.plotly_chart(
        fig,
        key=chart_key,
        on_select="rerun",
        selection_mode="points",
        config={"displayModeBar": False, "responsive": True},
        width="stretch",
    )

    selected_zone = venue.ZONE_BY_ID[destination]
    selected_row = snapshot.loc[destination]
    selected_status = str(selected_row["status"])
    selected_color = STATUS_COLORS.get(selected_status, "#64748B")
    selected_occupancy = float(selected_row["occupancy"])

    with st.container(border=True):
        st.markdown(
            f'<div style="display:flex;justify-content:space-between;'
            f'align-items:center;gap:12px;flex-wrap:wrap">'
            f'<div><div style="color:#64748B;font-size:10px;'
            f'letter-spacing:1px;font-weight:800">YOUR SELECTED AREA · '
            f'{_safe(destination)}</div>'
            f'<div style="color:#172033;font-size:21px;font-weight:850;'
            f'margin-top:5px">{_safe(selected_zone.name)}</div></div>'
            f'{_status_badge(selected_status)}</div>'
            f'<div style="color:#64748B;font-size:12px;margin-top:9px">'
            f'{_safe(selected_zone.description)}</div>'
            f'<div style="font-size:29px;font-weight:850;color:{selected_color};'
            f'margin-top:14px">{selected_occupancy:.0%}</div>'
            f'<div style="color:#64748B;font-size:11px">of operating capacity</div>',
            unsafe_allow_html=True,
        )
        st.progress(min(max(selected_occupancy, 0.0), 1.0))
        left, right = st.columns(2)
        left.metric("Estimated people", f'{int(selected_row["population"]):,}')
        right.metric("Operating capacity", f"{selected_zone.capacity:,}")
        st.caption(_status_message(selected_status))

    # Compare zones
    st.markdown(
        '<div class="visitor-section">Crowd status by area</div>'
        '<div class="visitor-muted">Compare areas before deciding where to go.</div>',
        unsafe_allow_html=True,
    )

    zone_cards = []
    for zone_id in venue.ZONE_IDS:
        zone = venue.ZONE_BY_ID[zone_id]
        row = snapshot.loc[zone_id]
        zone_status = str(row["status"])
        zone_occupancy = float(row["occupancy"])
        color = STATUS_COLORS.get(zone_status, "#64748B")
        zone_cards.append(
            f'<div class="visitor-zone-card">'
            f'<div class="visitor-zone-name">{_safe(zone.name)}</div>'
            f'<div class="visitor-zone-description">{_safe(zone.description)}</div>'
            f'<div style="display:flex;justify-content:space-between;'
            f'align-items:center;gap:8px">'
            f'<span style="color:#172033;font-size:20px;font-weight:850">'
            f'{zone_occupancy:.0%}</span>{_status_badge(zone_status)}</div>'
            f'<div class="visitor-zone-track"><div class="visitor-zone-fill" '
            f'style="width:{min(max(zone_occupancy, 0.0), 1.0) * 100:.1f}%;'
            f'background:{color}"></div></div></div>'
        )
    st.markdown(
        '<div class="visitor-zone-grid">' + "".join(zone_cards) + '</div>',
        unsafe_allow_html=True,
    )

    # Facility finder, based only on configured venue zones
    st.markdown(
        '<div class="visitor-section">Facilities and services</div>'
        '<div class="visitor-muted">Facility locations are shown when configured in the venue layout.</div>',
        unsafe_allow_html=True,
    )
    facilities = _find_facilities()
    if facilities:
        facility_columns = st.columns(2)
        for index, (emoji, name, zone_id) in enumerate(facilities):
            row = snapshot.loc[zone_id]
            with facility_columns[index % 2]:
                st.markdown(
                    f'<div class="visitor-facility-card">'
                    f'<div style="font-size:19px">{emoji}</div>'
                    f'<div class="visitor-info-title">{_safe(name)}</div>'
                    f'<div class="visitor-info-text">{_safe(zone_id)} · '
                    f'{_safe(row["status"])} · {float(row["occupancy"]):.0%} occupied'
                    f'</div></div>',
                    unsafe_allow_html=True,
                )
    else:
        st.info(
            "Facility locations have not been configured in this venue yet. "
            "Please ask event staff for directions."
        )

    # Visitor guidance and emergency assistance
    st.markdown(
        '<div class="visitor-section">Visitor safety and assistance</div>'
        '<div class="visitor-muted">A few simple reminders to help keep everyone safe.</div>',
        unsafe_allow_html=True,
    )
    guide_left, guide_right = st.columns(2)
    with guide_left:
        st.markdown(
            '<div class="visitor-info-card"><div class="visitor-info-title">'
            '🧭­ Moving around</div><div class="visitor-info-text">'
            'Check the crowd status before entering an area. Avoid pushing, '
            'move calmly and follow the directions of event staff.</div></div>',
            unsafe_allow_html=True,
        )
    with guide_right:
        st.markdown(
            '<div class="visitor-info-card"><div class="visitor-info-title">'
            '🆘 Need help?</div><div class="visitor-info-text">'
            'For a medical or safety concern, contact the nearest event staff, '
            'security team or medical assistance point. Follow official announcements.'
            '</div></div>',
            unsafe_allow_html=True,
        )

    with st.expander("Event information"):
        st.write(f"**Event:** {venue.EVENT_NAME}")
        st.write(
            "For schedules, entry requirements and official announcements, "
            "refer to information provided by the event organiser."
        )
        st.write(
            "This prototype does not currently publish verified event timings "
            "or emergency contact numbers."
        )

    st.markdown(
        '<div class="visitor-footer">CrowdIntelligence · Visitor Experience'
        '<br>Demonstration prototype. Follow instructions from event staff.'
        '<br>All displayed crowd figures are simulated and are not live camera counts.'
        '</div>',
        unsafe_allow_html=True,
    )


def render() -> None:
    """Render the visitor dashboard with periodic simulation updates."""
    _visitor_css()
    fragment = st.fragment(run_every=5)(_render_visitor_dashboard)
    fragment()
