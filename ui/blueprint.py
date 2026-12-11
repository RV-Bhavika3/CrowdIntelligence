"""Architectural top-down venue blueprint built with Plotly shapes and traces."""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go

from crowd import venue
from ui import theme

X_RANGE = (-4.0, 104.0)
Y_RANGE = (-6.0, 73.0)
FLOOR = "#0B1527"


def _closed_path(points) -> str:
    return "M " + " L ".join(f"{x:.2f},{y:.2f}" for x, y in points) + " Z"


def _open_path(points) -> str:
    return "M " + " L ".join(f"{x:.2f},{y:.2f}" for x, y in points)


def _poly(points, fill: str, line_color: str, line_width: float,
          dash: str = "solid", layer: str = "between") -> dict:
    return dict(type="path", path=_closed_path(points), fillcolor=fill,
                line=dict(color=line_color, width=line_width, dash=dash), layer=layer)


def build_blueprint(snapshot: pd.DataFrame, levels: dict[str, float],
                    selected_zone: str, height: int = 640,
                    show_flows: bool = True) -> go.Figure:
    """Draw the venue digital twin.

    snapshot: per-zone state indexed by zone_id (population, occupancy, status, ...).
    levels:   arrow intensity (0-1) per movement link.
    """
    shapes: list[dict] = []
    annotations: list[dict] = []

    # --- Floor, walls and doors ------------------------------------------- #
    shapes.append(_poly(venue.VENUE_OUTLINE, FLOOR, "rgba(0,0,0,0)", 0, layer="below"))
    for pts in venue.WALL_PATHS:
        shapes.append(dict(type="path", path=_open_path(pts), fillcolor="rgba(0,0,0,0)",
                           line=dict(color="#3A6EA5", width=5), layer="between"))
    shapes.append(_poly(venue.inset_polygon(venue.VENUE_OUTLINE, 0.972), "rgba(0,0,0,0)",
                        "rgba(56,189,248,0.20)", 1, dash="dot"))
    for (x0, y0), (x1, y1) in venue.DOOR_FRAMES:
        shapes.append(dict(type="line", x0=x0, y0=y0, x1=x1, y1=y1,
                           line=dict(color=theme.CYAN, width=3), layer="between"))

    # --- Connecting pathways ---------------------------------------------- #
    for pts in venue.PATHWAYS:
        shapes.append(_poly(pts, "rgba(148,163,184,0.07)", "rgba(148,163,184,0.28)", 1, dash="dot"))

    # --- Stage fittings ----------------------------------------------------- #
    shapes.append(_poly(venue.STAGE_PLATFORM, "#14263F", theme.BLUE, 1.6))
    for x0, y0, x1, y1 in venue.SPEAKER_STACKS:
        shapes.append(dict(type="rect", x0=x0, y0=y0, x1=x1, y1=y1, fillcolor="#1B2E4B",
                           line=dict(color="rgba(148,163,184,0.45)", width=1), layer="between"))
    fx0, fy0, fx1, fy1 = venue.FOH_DESK
    shapes.append(dict(type="rect", x0=fx0, y0=fy0, x1=fx1, y1=fy1, fillcolor="#13233D",
                       line=dict(color="rgba(148,163,184,0.45)", width=1), layer="between"))
    annotations.append(dict(x=50, y=62.3, text="STAGE", showarrow=False,
                            font=dict(size=11, color="#7FB2E5")))
    annotations.append(dict(x=50, y=24.8, text="FOH", showarrow=False,
                            font=dict(size=8, color=theme.MUTED)))

    # --- Zones --------------------------------------------------------------- #
    dot_x, dot_y, dot_colors = [], [], []
    pulse_x, pulse_y, pulse_colors = [], [], []
    zone_custom: dict[str, list] = {}

    for zone in venue.ZONES:
        row = snapshot.loc[zone.zone_id]
        status = str(row["status"])
        color = theme.STATUS_COLORS[status]
        occ = float(row["occupancy"])
        pop = int(row["population"])

        shapes.append(_poly(zone.polygon, theme.rgba(color, 0.07 + 0.30 * min(occ, 1.0)),
                            theme.rgba(color, 0.85), 2))
        shapes.append(_poly(venue.inset_polygon(zone.polygon, 0.93), "rgba(0,0,0,0)",
                            theme.rgba(color, 0.30), 1, dash="dot"))

        if zone.bar_xy is not None:
            bx, by = zone.bar_xy
            half, h = zone.bar_width / 2.0, 0.35
            shapes.append(dict(type="rect", x0=bx - half, x1=bx + half, y0=by - h, y1=by + h,
                               fillcolor="rgba(148,163,184,0.25)", line=dict(width=0),
                               layer="between"))
            shapes.append(dict(type="rect", x0=bx - half, x1=bx - half + zone.bar_width * min(occ, 1.0),
                               y0=by - h, y1=by + h, fillcolor=color, line=dict(width=0),
                               layer="between"))

        lx, ly = zone.label_xy
        annotations.append(dict(
            x=lx, y=ly, showarrow=False, align="center",
            text=(f"<b>{zone.short_label}</b><br>"
                  f"<span style='color:{theme.TEXT}'>{pop:,}</span> · "
                  f"<span style='color:{color}'>{occ:.0%}</span>"),
            font=dict(size=10, color="#C9D6EA"),
        ))

        dot_x.append(zone.dot_xy[0])
        dot_y.append(zone.dot_xy[1])
        dot_colors.append(color)
        if status == "CRITICAL":
            pulse_x.append(zone.dot_xy[0])
            pulse_y.append(zone.dot_xy[1])
            pulse_colors.append(theme.rgba(color, 0.28))

        zone_custom[zone.zone_id] = [zone.zone_id, zone.name, pop, occ * 100.0, status.title()]

    # --- Selected zone highlight ---------------------------------------------- #
    if selected_zone in venue.ZONE_BY_ID:
        sel = venue.ZONE_BY_ID[selected_zone]
        # Bright orange outer glow and strong inner border make the selection
        # visible against every zone fill and the dark venue floor.
        shapes.append(_poly(
            venue.inset_polygon(sel.polygon, 1.025),
            "rgba(0,0,0,0)",
            "rgba(255,140,0,0.38)",
            12,
        ))
        shapes.append(_poly(
            sel.polygon,
            "rgba(0,0,0,0)",
            "#FF8C00",
            4.5,
        ))

    # --- Movement arrows --------------------------------------------------------- #
    if show_flows:
        for flow in venue.FLOWS:
            level = levels.get(flow.flow_id, 0.1)
            base = theme.BLUE if flow.kind == "outbound" else theme.CYAN
            for (x0, y0), (x1, y1) in flow.segments:
                annotations.append(dict(
                    x=x1, y=y1, ax=x0, ay=y0, xref="x", yref="y", axref="x", ayref="y",
                    text="", showarrow=True, arrowhead=3, arrowsize=1.0,
                    arrowwidth=1.2 + 2.6 * level,
                    arrowcolor=theme.rgba(base, 0.28 + 0.67 * level),
                ))

    # --- Plan captions ------------------------------------------------------------- #
    annotations.append(dict(x=-2, y=71.5, xanchor="left", showarrow=False,
                            text="GROUND LEVEL · DIGITAL TWIN (SIMULATED DATA)",
                            font=dict(size=10, color=theme.MUTED)))
    annotations.append(dict(x=102, y=71.5, xanchor="right", showarrow=False,
                            text="N ↑", font=dict(size=11, color=theme.MUTED)))

    fig = go.Figure()

    if pulse_x:
        fig.add_trace(go.Scatter(x=pulse_x, y=pulse_y, mode="markers", hoverinfo="skip",
                                 marker=dict(size=24, color=pulse_colors), showlegend=False))
    fig.add_trace(go.Scatter(x=dot_x, y=dot_y, mode="markers", hoverinfo="skip",
                             marker=dict(size=11, color=dot_colors,
                                         line=dict(color="#07101E", width=2)),
                             showlegend=False))

    hx, hy, hc = [], [], []
    for zid, x, y in venue.hit_points():
        hx.append(x)
        hy.append(y)
        hc.append(zone_custom[zid])
    fig.add_trace(go.Scatter(
        x=hx, y=hy, mode="markers", name="", showlegend=False, customdata=hc,
        marker=dict(size=20, color="rgba(34,211,238,0.01)"),
        selected=dict(marker=dict(opacity=1)),
        unselected=dict(marker=dict(opacity=1)),
        hovertemplate=("<b>%{customdata[1]}</b><br>Population: %{customdata[2]:,}"
                       "<br>Occupancy: %{customdata[3]:.0f}%"
                       "<br>Status: %{customdata[4]}<extra></extra>"),
    ))

    fig.update_layout(
        shapes=shapes, annotations=annotations, height=height,
        margin=dict(l=0, r=0, t=0, b=0), showlegend=False,
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        clickmode="event+select", hovermode="closest",
        font=dict(family="Segoe UI, Inter, system-ui, sans-serif", color=theme.MUTED),
        hoverlabel=dict(bgcolor=theme.PANEL, bordercolor=theme.CYAN,
                        font=dict(color=theme.TEXT, size=12)),
    )
    fig.update_xaxes(range=list(X_RANGE), showgrid=True, gridcolor="rgba(56,189,248,0.06)",
                     dtick=5, zeroline=False, showticklabels=False, showline=False,
                     fixedrange=True)
    fig.update_yaxes(range=list(Y_RANGE), showgrid=True, gridcolor="rgba(56,189,248,0.06)",
                     dtick=5, zeroline=False, showticklabels=False, showline=False,
                     fixedrange=True, scaleanchor="x", scaleratio=1)
    return fig


def zone_from_selection(event) -> str | None:
    """Extract a zone id from a Streamlit Plotly selection event (None if nothing selected)."""
    if not event:
        return None
    try:
        points = event["selection"]["points"]
    except (KeyError, TypeError, AttributeError):
        return None
    for point in points or []:
        custom = point.get("customdata") if hasattr(point, "get") else None
        if isinstance(custom, (list, tuple)) and custom and custom[0] in venue.ZONE_BY_ID:
            return str(custom[0])
        if isinstance(custom, str) and custom in venue.ZONE_BY_ID:
            return custom
        x, y = point.get("x"), point.get("y")
        if x is not None and y is not None:
            zone_id = venue.zone_at(float(x), float(y))
            if zone_id:
                return zone_id
    return None