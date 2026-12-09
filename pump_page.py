"""Pump-only view.

Answers the examiner's recurring questions on the page itself:
  "where did the numbers come from?" -> sourced, page-cited characteristics
  "where are the laws?"              -> equations shown as maths
  "how did you get THIS number?"     -> laws with the current values plugged in
  "what does the point mean?"        -> a plain-language reading of the point
  "where is the twin?"               -> enter a real measured reading and see
                                        the gap to the manufacturer reference
"""
from __future__ import annotations

import altair as alt

import charts as C
import pandas as pd
import streamlit as st

from core import calibration, pump

LINE = "#285A7A"      # steel blue — manufacturer reference line / active block
MODEL = "#C2703A"     # warm amber — model operating point
MEASURED = "#6A4C93"  # muted purple — a real reading you entered
INK = "#201E1A"
GRID = "#D7D1C4"
SHADE = "#B4553A"     # forbidden-zone tint


# ---------------------------------------------------------------------
# KPIs
# ---------------------------------------------------------------------
def _kpi_row(r: pump.PumpResult) -> None:
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Feed flow (m³/h)", f"{r.flow:.2f}",
              help="Delivered flow: geometric flow D·n (137 cm³/rev, Danfoss p. 24) less "
                   "the internal leakage c·p, with c calibrated on the plant runs.")
    c2.metric("Shaft power (kW)", f"{r.shaft_power:.2f}",
              help="Absorbed power. Equation: P = 16.7 × Q × p_out / k (Danfoss manual, "
                   f"p. 26), k = {calibration.current().calc_factor:.1f} calibrated "
                   "(data sheet 475).")
    c3.metric("Shaft speed (rpm)", f"{r.rpm:.0f}",
              help="n = 29.6 × Hz: 4-pole motor (30 × Hz) with the slip of the Danfoss "
                   "power-table point (1480/1500, p. 26).")
    c4.metric("Specific energy (kWh/m³)", f"{r.specific_energy:.2f}",
              help="Shaft power divided by feed flow — energy to pump each "
                   "cubic metre of feed.")


# ---------------------------------------------------------------------
# Equations & sources
# ---------------------------------------------------------------------
def _equations_and_sources(r: pump.PumpResult) -> None:
    with st.expander("Equations, substitutions & sources", expanded=True):
        left, right = st.columns([1, 1])
        with left:
            st.markdown("**Laws used — with the current values plugged in**")
            st.latex(r.worked["rpm"])
            st.latex(r.worked["qgeo"])
            st.latex(r.worked["leak"])
            st.latex(r.worked["flow"])
            st.latex(r.worked["power"])
            st.latex(r.worked["sec"])
            st.caption(
                "Flow = geometric flow (137 cm³/rev, p. 24) less a leakage proportional to "
                "pressure; c and the power factor k are calibrated on the plant runs "
                f"({calibration.current().source}). Power equation from p. 26 (data-sheet "
                f"k = 475; calibrated k = {calibration.current().calc_factor:.1f}). Speed from the 4-pole motor (30 × Hz) and the slip of the "
                "p. 26 power-table point. The exact page for every value is in the table."
            )
        with right:
            st.markdown("**Characteristics — what each value is and where it comes from**")
            cal = calibration.current()
            rows = [{
                "Parameter": "leakage coeff. c",
                "What it is": ("Internal leakage per bar of outlet pressure: Q = D·n − c·p. "
                               f"At 60 bar the pump loses {cal.leak_coeff * 60:.2f} m³/h. Least-squares "
                               "slope through the origin of (D·n − measured Qf) against pressure"),
                "Value": f"{cal.leak_coeff:.4f}", "Unit": "m³/h per bar",
                "Source": "Calibrated — " + cal.source,
            }, {
                "Parameter": "power factor k",
                "What it is": ("k in P = 16.7·Q·p/k (bundles pump efficiency). Least-squares fit "
                               "through the origin of the measured power on 16.7·Qf·p"),
                "Value": f"{cal.calc_factor:.1f}", "Unit": "—",
                "Source": "Calibrated — " + cal.source,
            }] + [
                {"Parameter": k.replace("_", " "), "What it is": s.what,
                 "Value": f"{s.value:g}", "Unit": s.unit, "Source": s.source}
                for k, s in pump.CHARACTERISTICS.items()
            ]
            st.dataframe(
                pd.DataFrame(rows), hide_index=True, width='stretch',
                column_config={
                    "What it is": st.column_config.TextColumn(width="medium"),
                    "Source": st.column_config.TextColumn(width="large"),
                },
            )


# ---------------------------------------------------------------------
# Measured reading (optional, entered by hand — never assumed)
# ---------------------------------------------------------------------
def _measured_inputs() -> dict:
    with st.expander("Compare with a measured field reading (optional)", expanded=False):
        st.caption("Enter a real reading you took at the plant. Leave the fields "
                   "blank until you have one — nothing here is assumed or generated.")
        c1, c2, c3, c4 = st.columns(4)
        f = c1.number_input("Frequency (Hz)", value=None, min_value=0.0,
                            max_value=60.0, step=0.5, placeholder="—")
        q = c2.number_input("Feed flow (m³/h)", value=None, min_value=0.0,
                            step=0.1, placeholder="—")
        p = c3.number_input("Outlet pressure (bar)", value=None, min_value=0.0,
                            step=0.5, placeholder="—")
        w = c4.number_input("Shaft power (kW)", value=None, min_value=0.0,
                            step=0.1, placeholder="—")
    measured = {}
    if f is not None:
        measured["frequency_hz"] = f
    if q is not None:
        measured["flow"] = q
    if p is not None:
        measured["outlet_pressure"] = p
    if w is not None:
        measured["power"] = w
    return measured


# ---------------------------------------------------------------------
# Chart building blocks
# ---------------------------------------------------------------------
def _xscale(dom):
    return alt.Scale(domain=dom, nice=False)


def _envelope(field, lo, hi, dom, label_hi=""):
    """Zones outside the manufacturer range (shared style, charts.py)."""
    return C.zone_x(dom[0] - 1e9, lo, dom) + C.zone_x(hi, dom[1] + 1e9, dom, label_hi)


def _dot(df, x, y, color, shape, tips):
    return alt.Chart(df).mark_point(
        shape=shape, size=200, color=color, filled=True,
        stroke="#FFFFFF", strokeWidth=1.4,
    ).encode(x=alt.X(f"{x}:Q"), y=alt.Y(f"{y}:Q"), tooltip=tips)


def _style(layer, title):
    return (layer.properties(title=title, height=300)
            .configure(background="transparent")
            .configure_view(strokeWidth=0)
            .configure_title(color=INK, fontSize=15, anchor="start")
            .configure_axis(labelColor=INK, titleColor=INK, labelFontSize=12,
                            titleFontSize=13, gridColor=GRID, domainColor=INK,
                            tickColor=INK))


RPM_TOP = 1860   # x-axis top: covers 60 Hz (≈1776 rpm), the plant's normal speed


def _curve_flow(r, measured):
    dom = [660, RPM_TOP]
    rated = pump.v("rated_rpm")
    ref = pd.DataFrame(pump.flow_reference(r.outlet_pressure, hi_rpm=RPM_TOP, points=49),
                       columns=["rpm", "flow"])
    oem = pd.DataFrame(pump.manufacturer_reference(), columns=["rpm", "flow"])
    line = alt.Chart(ref).mark_line(color=LINE, strokeWidth=3, clip=True).encode(
        x=alt.X("rpm:Q", title="Speed (rpm)", scale=_xscale(dom)),
        y=alt.Y("flow:Q", title="Flow (m³/h)"))
    maker = alt.Chart(oem).mark_line(color="#8A8A8A", strokeWidth=2, strokeDash=[6, 4],
                                     clip=True).encode(x="rpm:Q", y="flow:Q")
    layers = _envelope("rpm", pump.v("min_rpm"), rated, dom, "beyond Danfoss data") + [maker, line]
    layers.append(_dot(pd.DataFrame([{"rpm": r.rpm, "flow": r.flow}]),
                       "rpm", "flow", MODEL, "circle",
                       [alt.Tooltip("rpm:Q", format=".0f", title="model rpm"),
                        alt.Tooltip("flow:Q", format=".2f", title="model flow")]))
    if measured.get("frequency_hz") and measured.get("flow"):
        mrpm = pump.rpm_from_frequency(measured["frequency_hz"])
        layers.append(_dot(pd.DataFrame([{"rpm": mrpm, "flow": measured["flow"]}]),
                           "rpm", "flow", MEASURED, "diamond",
                           [alt.Tooltip("rpm:Q", format=".0f", title="measured rpm"),
                            alt.Tooltip("flow:Q", format=".2f", title="measured flow")]))
    return _style(alt.layer(*layers),
                  f"Flow vs speed at {r.outlet_pressure:.0f} bar")


def _curve_power(r, measured):
    dom = [26, 74]
    ref = pd.DataFrame(pump.power_curve(r.rpm), columns=["pressure", "power"])
    line = alt.Chart(ref).mark_line(color=LINE, strokeWidth=3).encode(
        x=alt.X("pressure:Q", title="Outlet pressure (bar)", scale=_xscale(dom)),
        y=alt.Y("power:Q", title="Shaft power (kW)"))
    layers = _envelope("pressure", pump.v("outlet_min"), pump.v("outlet_max"), dom) + [line]
    layers.append(_dot(pd.DataFrame([{"pressure": r.outlet_pressure, "power": r.shaft_power}]),
                       "pressure", "power", MODEL, "circle",
                       [alt.Tooltip("pressure:Q", format=".1f", title="model p_out"),
                        alt.Tooltip("power:Q", format=".2f", title="model power")]))
    if measured.get("outlet_pressure") and measured.get("power"):
        layers.append(_dot(pd.DataFrame([{"pressure": measured["outlet_pressure"],
                                          "power": measured["power"]}]),
                           "pressure", "power", MEASURED, "diamond",
                           [alt.Tooltip("pressure:Q", format=".1f", title="measured p_out"),
                            alt.Tooltip("power:Q", format=".2f", title="measured power")]))
    return _style(alt.layer(*layers), f"Power vs pressure at {r.rpm:.0f} rpm  ·  Danfoss p. 26")


def _chart_limits():
    with st.expander("Limits of these charts", expanded=False):
        st.markdown(
            "- **Solid line = model** (D·n − c·p) at the current outlet pressure; the power "
            "line is drawn at the current speed. The amber point sits on both.\n"
            "- **Dashed grey line = Danfoss flow–speed line**, 700–1500 rpm, for reference. "
            "The plant runs at about 1630 rpm (55 Hz) and 1780 rpm (60 Hz), beyond the "
            "Danfoss data, in the shaded zone; the leakage c is calibrated at these speeds.\n"
            "- **Speed is not measured.** rpm = 29.6 × Hz uses the slip of the Danfoss rated "
            "point; the plant motor's real slip may differ.\n"
            "- **Power** follows the Danfoss equation with the power factor k calibrated on "
            "the plant runs (data sheet: k = 475)."
        )


# ---------------------------------------------------------------------
# Interpretation & assumptions
# ---------------------------------------------------------------------
def _interpretation(r, measured):
    st.markdown("**Reading the operating point**")
    render = {"ok": st.success, "warn": st.warning, "info": st.info}
    for level, text in pump.interpret(r, measured):
        render[level](text)


def _assumptions():
    with st.expander("Assumptions & limits", expanded=False):
        st.markdown(
            "- **Steady state** — one settled operating point, no startup or transients.\n"
            "- **Positive-displacement** — flow is the geometric flow D·n less an internal "
            "leakage proportional to the outlet pressure, c·p.\n"
            "- **Efficiency** is bundled inside the power factor k (calibrated; data sheet "
            "475); it is not modelled separately.\n"
            "- **Manufacturer reference is valid only within the Danfoss range** — "
            "700–1500 rpm and 30–70 bar. The shaded bands mark the outside.\n"
            "- **Calibrated to this pump.** c and k are fitted to a share of the plant runs "
            "and checked on the rest (comparison page)."
        )


# ---------------------------------------------------------------------
# Page
# ---------------------------------------------------------------------
def render(controls: dict, feed: dict) -> None:
    r = pump.simulate(
        frequency_hz=controls.get("frequency", 60.0),
        outlet_pressure=controls.get("outlet_pressure", 55.0),
        inlet_pressure=feed.get("suction", 3.0),
    )

    if r.warnings:
        st.warning("Outside the manufacturer envelope:  " + "  •  ".join(r.warnings))

    st.subheader("Key performance indicators")
    _kpi_row(r)

    st.divider()
    st.subheader("Where these numbers come from")
    _equations_and_sources(r)

    st.divider()
    st.subheader("Performance curves — pump vs Danfoss reference")
    measured = _measured_inputs()
    st.markdown(
        "**Legend** — :blue[━ solid] model, D·n − c·p  ·  ┅ grey dashed: Danfoss flow–speed "
        "line (pp. 24–25)  ·  :orange[● amber] model point  ·  :violet[◆ purple] your measured "
        "reading  ·  shaded = outside the Danfoss range (speed 700–1500 rpm, outlet 30–70 bar)"
    )
    left, right = st.columns(2)
    left.altair_chart(_curve_flow(r, measured), theme=None, width='stretch')
    right.altair_chart(_curve_power(r, measured), theme=None, width='stretch')
    st.caption("The plant's normal point (60 Hz ≈ 1776 rpm) lies beyond the Danfoss data; "
               "there the flow rests on the calibrated leakage. A measured point below the "
               "line means more leakage than at calibration (wear).")
    _chart_limits()

    st.divider()
    _interpretation(r, measured)
    _assumptions()
