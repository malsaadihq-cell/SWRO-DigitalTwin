"""Shared chart style for every block page.

One look across the app: the same colours, the same axis style, and one way
of shading a forbidden or out-of-data zone — a tinted band with a dashed edge
and, where the band is wide enough, a short label written inside it.
"""
from __future__ import annotations

import altair as alt
import pandas as pd

LINE = "#285A7A"       # model line
MODEL = "#C2703A"      # current model point
MEASURED = "#6A4C93"   # a reading the user entered
REF = "#8A8A8A"        # manufacturer reference line
INK = "#201E1A"
GRID = "#D7D1C4"
SHADE = "#B4553A"      # zones outside a limit
SHADE_OPACITY = 0.12
LABEL_MIN_FRACTION = 0.14   # a band narrower than this share of the axis gets no label


def xscale(dom):
    return alt.Scale(domain=dom, nice=False)


def yscale(dom, zero=True):
    return alt.Scale(domain=dom, nice=False) if dom else alt.Scale(zero=zero)


def zone_x(lo, hi, dom, label=""):
    """Vertical band lo ≤ x ≤ hi, clipped to the axis domain."""
    a, b = max(lo, dom[0]), min(hi, dom[1])
    if b <= a:
        return []
    layers = [alt.Chart(pd.DataFrame({"a": [a], "b": [b]})).mark_rect(
        color=SHADE, opacity=SHADE_OPACITY).encode(x=alt.X("a:Q", scale=xscale(dom)), x2="b:Q")]
    edges = [v for v in (lo, hi) if dom[0] < v < dom[1]]
    if edges:
        layers.append(alt.Chart(pd.DataFrame({"a": edges})).mark_rule(
            color=SHADE, strokeDash=[4, 4], opacity=0.7).encode(x=alt.X("a:Q", scale=xscale(dom))))
    if label and (b - a) / (dom[1] - dom[0]) >= LABEL_MIN_FRACTION:
        layers.append(alt.Chart(pd.DataFrame({"a": [(a + b) / 2], "t": [label]})).mark_text(
            color=SHADE, fontSize=11, baseline="top", dy=4).encode(
            x=alt.X("a:Q", scale=xscale(dom)), y=alt.value(4), text="t:N"))
    return layers


def zone_y(lo, hi, ydom, label=""):
    """Horizontal band lo ≤ y ≤ hi, clipped to the axis domain."""
    a, b = max(lo, ydom[0]), min(hi, ydom[1])
    if b <= a:
        return []
    layers = [alt.Chart(pd.DataFrame({"a": [a], "b": [b]})).mark_rect(
        color=SHADE, opacity=SHADE_OPACITY).encode(y=alt.Y("a:Q", scale=xscale(ydom)), y2="b:Q")]
    edges = [v for v in (lo, hi) if ydom[0] < v < ydom[1]]
    if edges:
        layers.append(alt.Chart(pd.DataFrame({"a": edges})).mark_rule(
            color=SHADE, strokeDash=[4, 4], opacity=0.7).encode(y=alt.Y("a:Q", scale=xscale(ydom))))
    if label:
        layers.append(alt.Chart(pd.DataFrame({"a": [b], "t": [label]})).mark_text(
            color=SHADE, fontSize=11, align="left", baseline="top", dx=6, dy=4).encode(
            x=alt.value(0), y=alt.Y("a:Q", scale=xscale(ydom)), text="t:N"))
    return layers


def dot(df, x, y, color=MODEL, shape="circle", tips=None, size=200):
    return alt.Chart(df).mark_point(
        shape=shape, size=size, color=color, filled=True, stroke="#FFFFFF", strokeWidth=1.4,
    ).encode(x=alt.X(f"{x}:Q"), y=alt.Y(f"{y}:Q"), tooltip=tips or [])


def style(layer, title, height=300):
    return (layer.properties(title=title, height=height)
            .configure(background="transparent")
            .configure_view(strokeWidth=0)
            .configure_title(color=INK, fontSize=15, anchor="start")
            .configure_axis(labelColor=INK, titleColor=INK, labelFontSize=12,
                            titleFontSize=13, gridColor=GRID, domainColor=INK, tickColor=INK))
