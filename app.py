
"""CrowdIntelligence - application entry point and navigation."""

from __future__ import annotations

import time

import streamlit as st

from crowd import venue
from crowd.simulator import START_TICK
from ui import theme
from views import (
    command_centre,
    zone_intelligence,
    live_camera,
    prediction_early_warning,
    crowd_ripple,
    safety_operations,
    visitor_dashboard,
)

st.set_page_config(
    page_title="CrowdIntelligence",
    page_icon="📡",
    layout="wide",
    initial_sidebar_state="expanded",
)


# --------------------------------------------------------------------------- #
# Visitor dashboard route
# --------------------------------------------------------------------------- #
if st.query_params.get("visitor") == "1":
    visitor_dashboard.render()
    st.stop()


# --------------------------------------------------------------------------- #
# Main navigation
# --------------------------------------------------------------------------- #
NAV_PAGES = [
    "Command Centre",
    "Zone Intelligence",
    "Live Camera Intelligence",
    "Prediction & Early Warning",
    "Crowd Ripple Intelligence",
    "Safety Operations & Analytics",
]

NAV_LABELS = {
    "Command Centre": ":material/dashboard: Command Centre",
    "Zone Intelligence": ":material/layers: Zone Intelligence",
    "Live Camera Intelligence": ":material/videocam: Live Camera Intelligence",
    "Prediction & Early Warning": ":material/query_stats: Prediction & Early Warning",
    "Crowd Ripple Intelligence": ":material/waves: Crowd Ripple Intelligence",
    "Safety Operations & Analytics": (
        ":material/shield: Safety Operations & Analytics"
    ),
}


# --------------------------------------------------------------------------- #
# Session state
# --------------------------------------------------------------------------- #
def init_state() -> None:
    defaults = {
        "sim_tick": START_TICK,
        "last_tick_ts": time.time(),
        "auto_refresh": True,
        "refresh_seconds": 5,
        "selected_zone": "Z04",
        "last_click": None,
        "chart_ver": 0,
        "nav_page": NAV_PAGES[0],
    }

    for key, value in defaults.items():
        st.session_state.setdefault(key, value)

    # Handle old navigation selections after combining the two modules.
    if st.session_state["nav_page"] not in NAV_PAGES:
        st.session_state["nav_page"] = NAV_PAGES[0]


def _step_once() -> None:
    st.session_state["sim_tick"] += 1
    st.session_state["last_tick_ts"] = time.time()


def _reset_simulation() -> None:
    st.session_state["sim_tick"] = START_TICK
    st.session_state["last_tick_ts"] = time.time()
    st.session_state["selected_zone"] = "Z04"
    st.session_state["last_click"] = None
    st.session_state["chart_ver"] += 1


# --------------------------------------------------------------------------- #
# Sidebar
# --------------------------------------------------------------------------- #
def render_sidebar() -> str:
    with st.sidebar:
        st.markdown(
            '<div class="ci-brand">'
            '<div class="ci-logo">◈</div><div>'
            '<div class="ci-brand-name">Crowd<span>Intelligence</span></div>'
            '<div class="ci-brand-tag">SAFETY · FLOW · PREDICTION</div>'
            '</div></div>'
            '<div class="ci-event">'
            '<div class="ci-event-label">EVENT</div>'
            f'<div class="ci-event-name">{venue.EVENT_NAME}</div>'
            '<div class="ci-event-status">'
            '<span class="ci-live-dot"></span>'
            'LIVE · simulated feed</div></div>'
            '<div class="ci-side-label">NAVIGATION</div>',
            unsafe_allow_html=True,
        )

        page = st.radio(
            "Navigation",
            NAV_PAGES,
            format_func=lambda p: NAV_LABELS[p],
            key="nav_page",
            label_visibility="collapsed",
        )

        st.markdown(
            '<div class="ci-side-label">SIMULATION CONTROLS</div>',
            unsafe_allow_html=True,
        )

        st.toggle("Auto-refresh", key="auto_refresh")

        st.selectbox(
            "Refresh interval (seconds)",
            [3, 5, 10],
            key="refresh_seconds",
        )

        st.button("Refresh now", on_click=_step_once)
        st.button("Restart simulation", on_click=_reset_simulation)

        st.markdown(
            '<div class="ci-side-foot">'
            'Milestone 1 prototype.<br>'
            'All figures are simulated; analytics are transparent rules, '
            'not a trained model. Each refresh advances the simulation '
            'by one minute.</div>',
            unsafe_allow_html=True,
        )

    return page


# --------------------------------------------------------------------------- #
# Main routing
# --------------------------------------------------------------------------- #
def main() -> None:
    init_state()
    theme.inject_css()

    page = render_sidebar()

    if page == "Command Centre":
        command_centre.render()

    elif page == "Zone Intelligence":
        zone_intelligence.render()

    elif page == "Live Camera Intelligence":
        live_camera.render()

    elif page == "Prediction & Early Warning":
        prediction_early_warning.render()

    elif page == "Crowd Ripple Intelligence":
        crowd_ripple.render()

    elif page == "Safety Operations & Analytics":
        safety_operations.render()


main()