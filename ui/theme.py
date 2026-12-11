
"""Dashboard styling: palette, CSS injection and small HTML component helpers."""
from __future__ import annotations

import html

import plotly.graph_objects as go
import streamlit as st

# --------------------------------------------------------------------------- #
# Palette
# --------------------------------------------------------------------------- #
BG = "#070D18"
PANEL = "#0D1627"
CYAN = "#22D3EE"
BLUE = "#3B82F6"
TEXT = "#E6EDF7"
MUTED = "#8FA3BF"
GRID = "rgba(148,163,184,0.10)"

OK = "#34D399"
WARN = "#FBBF24"
HIGH = "#FB923C"
CRIT = "#F87171"

STATUS_COLORS = {"NORMAL": OK, "BUSY": WARN, "CROWDED": HIGH, "CRITICAL": CRIT}
SEVERITY_COLORS = {"INFO": CYAN, "WARNING": WARN, "HIGH": HIGH, "CRITICAL": CRIT}


def rgba(hex_color: str, alpha: float) -> str:
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return f"rgba({r},{g},{b},{alpha})"


# --------------------------------------------------------------------------- #
# CSS
# --------------------------------------------------------------------------- #
_CSS = """
<style>
:root{--bg:#070D18;--panel:#0D1627;--bd:rgba(148,163,184,.16);--cyan:#22D3EE;--blue:#3B82F6;--text:#E6EDF7;--mute:#8FA3BF;}
html,body,.stApp{font-family:"Segoe UI",Inter,system-ui,-apple-system,Roboto,sans-serif;}
.stApp{background:var(--bg);}
[data-testid="stHeader"]{background:transparent;}
footer{visibility:hidden;}
.block-container{padding-top:1.4rem;padding-bottom:2rem;max-width:1680px;}

section[data-testid="stSidebar"]{background:#09111F;border-right:1px solid var(--bd);}
section[data-testid="stSidebar"] .block-container{padding-top:1.2rem;}
section[data-testid="stSidebar"] .stButton>button{width:100%;background:#0F1A2E;border:1px solid var(--bd);color:var(--text);border-radius:8px;}
section[data-testid="stSidebar"] .stButton>button:hover{border-color:var(--cyan);color:var(--cyan);}
section[data-testid="stSidebar"] div[role="radiogroup"]{gap:3px;}
section[data-testid="stSidebar"] div[role="radiogroup"]>label{width:100%;padding:9px 12px;border-radius:9px;border:1px solid transparent;cursor:pointer;}
section[data-testid="stSidebar"] div[role="radiogroup"]>label:hover{background:rgba(34,211,238,.06);}
section[data-testid="stSidebar"] div[role="radiogroup"]>label>div:first-child{display:none;}
section[data-testid="stSidebar"] div[role="radiogroup"]>label:has(input:checked){background:rgba(34,211,238,.10);border-color:rgba(34,211,238,.35);}
section[data-testid="stSidebar"] div[role="radiogroup"]>label:has(input:checked) p{color:var(--cyan);font-weight:600;}

.ci-brand{display:flex;align-items:center;gap:10px;margin-bottom:.9rem;}
.ci-logo{width:36px;height:36px;border-radius:10px;display:flex;align-items:center;justify-content:center;background:rgba(34,211,238,.10);border:1px solid rgba(34,211,238,.45);color:var(--cyan);font-size:1.2rem;}
.ci-brand-name{font-size:1.08rem;font-weight:650;color:var(--text);line-height:1.1;}
.ci-brand-name span{color:var(--cyan);}
.ci-brand-tag{font-size:.6rem;letter-spacing:.14em;color:var(--mute);margin-top:3px;}
.ci-event{border:1px solid var(--bd);background:#0D1627;border-radius:12px;padding:10px 12px;margin-bottom:1rem;}
.ci-event-label{font-size:.6rem;letter-spacing:.14em;color:var(--mute);}
.ci-event-name{font-size:.86rem;font-weight:600;color:var(--text);margin:2px 0 6px;}
.ci-event-status{font-size:.72rem;color:var(--mute);display:flex;align-items:center;gap:7px;}
.ci-live-dot{width:8px;height:8px;border-radius:50%;background:#34D399;box-shadow:0 0 0 3px rgba(52,211,153,.18);display:inline-block;}
.ci-side-label{font-size:.62rem;letter-spacing:.14em;color:var(--mute);margin:1rem 0 .35rem;}
.ci-side-foot{font-size:.68rem;color:var(--mute);line-height:1.5;margin-top:1.2rem;border-top:1px solid var(--bd);padding-top:.8rem;}

.ci-pagehead{display:flex;justify-content:space-between;align-items:flex-end;gap:16px;flex-wrap:wrap;margin-bottom:.9rem;}
.ci-title{font-size:1.5rem;font-weight:650;color:var(--text);line-height:1.2;}
.ci-subtitle{font-size:.82rem;color:var(--mute);margin-top:3px;}
.ci-head-right{display:flex;gap:8px;align-items:center;flex-wrap:wrap;}
.ci-chip{font-size:.72rem;color:var(--mute);border:1px solid var(--bd);padding:4px 10px;border-radius:8px;background:var(--panel);}
.ci-clock{display:flex;flex-direction:column;align-items:flex-end;margin-right:6px;}
.ci-clock span{font-size:.6rem;letter-spacing:.14em;color:var(--mute);}
.ci-clock b{font-size:1.3rem;color:var(--cyan);font-variant-numeric:tabular-nums;font-weight:650;}

.ci-cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(205px,1fr));gap:12px;margin:.2rem 0 1rem;}
.ci-card{background:linear-gradient(180deg,#0F1A2E 0%,#0C1526 100%);border:1px solid var(--bd);border-radius:14px;padding:14px 16px;}
.ci-card-top{display:flex;justify-content:space-between;align-items:center;color:var(--mute);}
.ci-card-label{font-size:.66rem;letter-spacing:.09em;font-weight:600;text-transform:uppercase;}
.ci-card-icon{color:var(--cyan);display:flex;opacity:.9;}
.ci-card-value{font-size:1.85rem;font-weight:650;color:var(--text);margin:.4rem 0 .1rem;line-height:1.1;font-variant-numeric:tabular-nums;}
.ci-card-sub{font-size:.74rem;color:var(--mute);min-height:2.3em;line-height:1.35;}
.ci-pill{display:inline-flex;align-items:center;gap:6px;padding:2px 10px;border-radius:999px;font-size:.7rem;font-weight:600;letter-spacing:.03em;border:1px solid;margin-top:.45rem;white-space:nowrap;}

div[class*="st-key-panel"]{background:var(--panel);border:1px solid var(--bd);border-radius:14px;padding:1rem 1.1rem;}
.ci-panel-title{display:flex;justify-content:space-between;align-items:baseline;gap:10px;flex-wrap:wrap;margin-bottom:.4rem;}
.ci-panel-title b{font-size:.78rem;letter-spacing:.1em;color:var(--text);font-weight:650;text-transform:uppercase;}
.ci-panel-title span{font-size:.72rem;color:var(--mute);}
.ci-legend{display:flex;gap:16px;flex-wrap:wrap;font-size:.72rem;color:var(--mute);margin:.2rem 0 .3rem;}
.ci-legend i{display:inline-block;width:9px;height:9px;border-radius:50%;margin-right:6px;}
.ci-legend em{font-style:normal;color:var(--cyan);}

.ci-zone-head{display:flex;justify-content:space-between;align-items:flex-start;gap:8px;margin-top:.5rem;}
.ci-zone-id{font-size:.62rem;letter-spacing:.14em;color:var(--mute);}
.ci-zone-name{font-size:1.25rem;font-weight:650;color:var(--text);line-height:1.2;}
.ci-zone-desc{font-size:.76rem;color:var(--mute);margin:.25rem 0 .7rem;}
.ci-occ-row{display:flex;align-items:baseline;gap:10px;}
.ci-occ-big{font-size:2.1rem;font-weight:650;font-variant-numeric:tabular-nums;}
.ci-occ-cap{font-size:.74rem;color:var(--mute);}
.ci-bar{height:8px;background:rgba(148,163,184,.18);border-radius:99px;overflow:hidden;margin:.35rem 0 .9rem;}
.ci-bar i{display:block;height:100%;border-radius:99px;}
.ci-stats{display:grid;grid-template-columns:1fr 1fr;gap:8px;}
.ci-stat{background:#0A1322;border:1px solid var(--bd);border-radius:10px;padding:8px 10px;}
.ci-stat-label{font-size:.62rem;letter-spacing:.08em;color:var(--mute);text-transform:uppercase;}
.ci-stat-value{font-size:1.02rem;font-weight:600;color:var(--text);font-variant-numeric:tabular-nums;margin-top:2px;}
.ci-ind-title{font-size:.62rem;letter-spacing:.14em;color:var(--mute);margin:.9rem 0 .3rem;}
ul.ci-ind{margin:0;padding-left:1.05rem;color:#C5D2E6;font-size:.78rem;line-height:1.5;}

.ci-alerts{display:grid;grid-template-columns:repeat(auto-fit,minmax(340px,1fr));gap:10px;margin-top:.4rem;}
.ci-alert{background:#0A1322;border:1px solid var(--bd);border-left:3px solid var(--cyan);border-radius:10px;padding:10px 12px;}
.ci-alert-top{display:flex;align-items:center;gap:8px;flex-wrap:wrap;}
.ci-sev{font-size:.62rem;font-weight:700;letter-spacing:.08em;padding:2px 8px;border-radius:6px;}
.ci-alert-zone{font-size:.82rem;font-weight:600;color:var(--text);}
.ci-alert-time{margin-left:auto;font-size:.72rem;color:var(--mute);font-variant-numeric:tabular-nums;}
.ci-alert-live{font-size:.6rem;letter-spacing:.1em;color:var(--cyan);border:1px solid rgba(34,211,238,.4);border-radius:6px;padding:1px 6px;}
.ci-alert-desc{font-size:.8rem;color:#C5D2E6;margin:.45rem 0 .3rem;line-height:1.4;}
.ci-alert-action{font-size:.74rem;color:var(--mute);line-height:1.4;}
.ci-alert-action b{color:var(--cyan);font-weight:600;}
.ci-empty{color:var(--mute);font-size:.82rem;padding:.6rem 0;}

.ci-soon{border:1px dashed rgba(34,211,238,.35);background:rgba(34,211,238,.04);border-radius:16px;padding:2rem 2rem 1.6rem;max-width:760px;margin-top:.6rem;}
.ci-soon-badge{display:inline-block;font-size:.66rem;letter-spacing:.14em;color:var(--cyan);border:1px solid rgba(34,211,238,.45);border-radius:999px;padding:3px 12px;margin-bottom:.9rem;}
.ci-soon h3{margin:0 0 .4rem;color:var(--text);font-size:1.25rem;font-weight:650;}
.ci-soon p{color:var(--mute);font-size:.88rem;line-height:1.55;margin:0 0 .8rem;}
.ci-soon ul{color:#C5D2E6;font-size:.84rem;line-height:1.7;padding-left:1.1rem;margin:0;}
</style>
"""

_ICONS = {
    "users": '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/>',
    "gauge": '<path d="M12 14l4-4"/><path d="M3.34 19a10 10 0 1 1 17.32 0"/>',
    "alert": '<path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"/><line x1="12" y1="9" x2="12" y2="13"/><line x1="12" y1="17" x2="12.01" y2="17"/>',
    "activity": '<polyline points="22 12 18 12 15 21 9 3 6 12 2 12"/>',
    "bell": '<path d="M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9"/><path d="M13.73 21a2 2 0 0 1-3.46 0"/>',
    "trend": '<polyline points="23 6 13.5 15.5 8.5 10.5 1 18"/><polyline points="17 6 23 6 23 12"/>',
    "arrow-left-right": '<path d="m16 3 4 4-4 4"/><path d="M20 7H4"/><path d="m8 21-4-4 4-4"/><path d="M4 17h16"/>',
}


def inject_css() -> None:
    st.markdown(_CSS, unsafe_allow_html=True)


# --------------------------------------------------------------------------- #
# HTML helpers (single-line strings: Streamlit's Markdown treats indentation as code)
# --------------------------------------------------------------------------- #
def icon_svg(name: str) -> str:
    return ('<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
            'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
            + _ICONS[name] + "</svg>")


def pill(text: str, color: str) -> str:
    return (f'<span class="ci-pill" style="color:{color};border-color:{rgba(color, 0.45)};'
            f'background:{rgba(color, 0.10)}">● {html.escape(text)}</span>')


def metric_card(label: str, value: str, sub: str, pill_text: str, pill_color: str, icon: str) -> str:
    return ('<div class="ci-card"><div class="ci-card-top">'
            f'<span class="ci-card-label">{html.escape(label)}</span>'
            f'<span class="ci-card-icon">{icon_svg(icon)}</span></div>'
            f'<div class="ci-card-value">{html.escape(value)}</div>'
            f'<div class="ci-card-sub">{html.escape(sub)}</div>'
            f'{pill(pill_text, pill_color)}</div>')


def cards_grid(cards: list[str]) -> str:
    return '<div class="ci-cards">' + "".join(cards) + "</div>"


def page_header(title: str, subtitle: str, right_html: str = "") -> str:
    return ('<div class="ci-pagehead"><div>'
            f'<div class="ci-title">{html.escape(title)}</div>'
            f'<div class="ci-subtitle">{html.escape(subtitle)}</div></div>'
            f'<div class="ci-head-right">{right_html}</div></div>')


def panel_title(title: str, hint: str = "") -> str:
    return ('<div class="ci-panel-title">'
            f'<b>{html.escape(title)}</b><span>{html.escape(hint)}</span></div>')


def status_legend() -> str:
    items = "".join(
        f'<span><i style="background:{color}"></i>{name.title()}</span>'
        for name, color in STATUS_COLORS.items()
    )
    return f'<div class="ci-legend">{items}<span><em>→</em> Crowd movement (brighter = heavier flow)</span></div>'


def style_figure(fig: go.Figure, height: int = 320) -> go.Figure:
    """Apply the dashboard's dark theme to a Plotly figure."""
    fig.update_layout(
        template="plotly_dark",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Segoe UI, Inter, system-ui, sans-serif", color=MUTED, size=12),
        margin=dict(l=8, r=12, t=28, b=8),
        height=height,
        hoverlabel=dict(bgcolor=PANEL, bordercolor=CYAN, font=dict(color=TEXT, size=12)),
        legend=dict(orientation="h", x=0, y=1.14, bgcolor="rgba(0,0,0,0)"),
    )
    fig.update_xaxes(gridcolor=GRID, zerolinecolor=GRID, linecolor=GRID)
    fig.update_yaxes(gridcolor=GRID, zerolinecolor=GRID, linecolor=GRID)
    return fig