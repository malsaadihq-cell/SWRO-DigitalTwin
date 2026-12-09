"""Full-system view — the coupled plant, run like a real operation.

Two knobs (VFD frequency, brine-valve resistance K) + the measured feed
conditions drive the whole plant. The page reports the four project KPIs
(recovery, flux, rejection, SEC), the stream states, the coupling, and
performance maps across the knobs, and the calibration and validation
of the model against the plant runs (calib_ui).
"""
from __future__ import annotations

import math

import altair as alt
import pandas as pd
import streamlit as st

import charts as C
from core import system as S

LINE = "#285A7A"
MODEL = "#C2703A"
INK = "#201E1A"
GRID = "#D7D1C4"


def _fmt(x, nd=2):
    return "—" if (x is None or not math.isfinite(x)) else f"{x:.{nd}f}"


def _kpis(r: S.SystemResult) -> None:
    st.markdown("**Project KPIs**")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Recovery (%)", _fmt(r.recovery * 100, 1),
              help="R = permeate / feed flow. Set mainly by the valve resistance K.")
    c2.metric("Permeate flux (LMH)", _fmt(r.flux, 1),
              help="Permeate flow per membrane area (40.9 m²).")
    c3.metric("Salt rejection (%)", _fmt(r.rejection * 100, 2) if r.permeate_flow > 0 else "—",
              help="1 − permeate TDS / feed TDS.")
    c4.metric("Specific energy (kWh/m³)", _fmt(r.sec, 1),
              help="Pump shaft power / permeate flow — energy per m³ of product.")

    st.markdown("**Operating point**")
    d1, d2, d3, d4 = st.columns(4)
    d1.metric("Operating pressure (bar)", _fmt(r.operating_pressure, 1),
              help="Feed-gauge pressure, solved from the pump–membrane–valve balance.")
    d2.metric("Feed flow (m³/h)", _fmt(r.feed_flow, 2),
              help="Pump delivery: geometric flow less the calibrated leakage.")
    d3.metric("Permeate flow (m³/h)", _fmt(r.permeate_flow, 2))
    d4.metric("Permeate TDS (mg/L)", _fmt(r.permeate_tds, 0) if r.permeate_flow > 0 else "—",
              help="Permeate quality from the calibrated salt transport.")

    e1, e2, e3, e4 = st.columns(4)
    e1.metric("Brine pressure (bar)", _fmt(r.valve_back_pressure, 1),
              help="Back-pressure across the valve, K·Qb².")
    e2.metric("Shaft power (kW)", _fmt(r.power, 2), help="Danfoss power relation.")
    e3.metric("Pump speed (rpm)", _fmt(S.pump.rpm_from_frequency(r.frequency), 0),
              help="29.6 × Hz. The Danfoss data stop at 1500 rpm (≈ 50.7 Hz).")
    e4.metric("Net driving pressure (bar)", _fmt(r.membrane.ndp, 1),
              help="Pressure left to push water through the membrane after the osmotic "
                   "pressure. Below about 10 bar the predictions lose accuracy.")


def _streams(r: S.SystemResult) -> None:
    st.markdown("**Stream states**")
    df = pd.DataFrame([
        {"Stream": "Feed", "Flow (m³/h)": f"{r.feed_flow:.2f}",
         "Pressure (bar)": f"{r.operating_pressure:.1f}", "TDS (mg/L)": f"{r.feed_tds:.0f}"},
        {"Stream": "Permeate", "Flow (m³/h)": f"{r.permeate_flow:.2f}",
         "Pressure (bar)": "~0", "TDS (mg/L)": f"{r.permeate_tds:.0f}"},
        {"Stream": "Brine", "Flow (m³/h)": f"{r.brine_flow:.2f}",
         "Pressure (bar)": _fmt(r.valve_back_pressure, 1),
         "TDS (mg/L)": f"{r.brine_tds:.0f}"},
    ])
    st.dataframe(df, hide_index=True, width='stretch')


def _coupling(r: S.SystemResult) -> None:
    with st.expander("How the plant is solved (coupling)", expanded=False):
        st.caption("The three blocks share one unknown — the operating pressure. The pump "
                   "fixes the feed flow; the membrane turns part of it into permeate; the valve "
                   "must pass the brine and develops the back-pressure K·Qb². One pressure "
                   "balances all, with the measured gauge-to-gauge loss ΔP_gauges in between.")
        for key in ("rpm", "qfeed", "balance", "pressure", "brine_p"):
            if key in r.worked:
                st.latex(r.worked[key])
        st.latex(r.worked["recovery"])
        st.latex(r.worked["sec"])


P_MAX_PUMP = S.pump.v("outlet_max")                      # 70 bar
F_RATED = S.pump.v("rated_rpm") / S.pump.rpm_from_frequency(1.0)   # ≈ 50.7 Hz


def _ok(s):
    """A swept point that has a real steady state (the solver found the balance)."""
    return s.converged and math.isfinite(s.operating_pressure)


def _span(xs):
    return (min(xs), max(xs)) if xs else None


def _maps(r, sweep_v, sweep_f) -> None:
    st.markdown("**Performance maps** — the amber dot is the current point; only steady "
                "states are drawn; shaded zones are outside a plant limit.")
    kdom = list(S.K_SWEEP)
    ok_v = [s for s in sweep_v if _ok(s)]
    tips_k = alt.Tooltip("k:Q", format=".3f", title="K")
    # K ranges for the zones
    no_perm = _span([s.valve_resistance for s in sweep_v if s.permeate_flow <= 0])
    over_p = _span([s.valve_resistance for s in sweep_v
                    if not _ok(s) or s.operating_pressure > P_MAX_PUMP])
    zones_k = []
    if no_perm:
        zones_k += C.zone_x(kdom[0] - 1, no_perm[1], kdom, "no permeate")
    if over_p:
        zones_k += C.zone_x(over_p[0], kdom[1] + 1, kdom, "pressure > 70 bar")

    # 1) operating pressure vs K
    pv = pd.DataFrame([{"k": s.valve_resistance, "p": s.operating_pressure} for s in ok_v])
    ydom = [0, 85]
    c1 = C.style(alt.layer(
        *C.zone_y(P_MAX_PUMP, 1e9, ydom, "above pump max (70 bar)"),
        alt.Chart(pv).mark_line(color=C.LINE, strokeWidth=3, clip=True).encode(
            x=alt.X("k:Q", title="Valve resistance K (bar per (m³/h)²)", scale=C.xscale(kdom)),
            y=alt.Y("p:Q", title="Operating pressure (bar)", scale=C.xscale(ydom))),
        C.dot(pd.DataFrame([{"k": r.valve_resistance, "p": r.operating_pressure}]), "k", "p",
              tips=[tips_k, alt.Tooltip("p:Q", format=".1f", title="pressure")])),
        "Operating pressure vs valve resistance")

    # 2) recovery vs K
    rv = pd.DataFrame([{"k": s.valve_resistance, "rec": s.recovery * 100} for s in ok_v])
    c2 = C.style(alt.layer(
        *zones_k,
        alt.Chart(rv).mark_line(color=C.LINE, strokeWidth=3, clip=True).encode(
            x=alt.X("k:Q", title="Valve resistance K (bar per (m³/h)²)", scale=C.xscale(kdom)),
            y=alt.Y("rec:Q", title="Recovery (%)")),
        C.dot(pd.DataFrame([{"k": r.valve_resistance, "rec": r.recovery * 100}]), "k", "rec",
              tips=[tips_k, alt.Tooltip("rec:Q", format=".1f", title="recovery %")])),
        "Recovery vs valve resistance")

    # 3) SEC vs recovery — within the pump limit solid, beyond it grey dashed
    pts = [s for s in ok_v if s.permeate_flow > 0 and s.recovery >= 0.01 and math.isfinite(s.sec)]
    sr = pd.DataFrame([{"rec": s.recovery * 100, "sec": s.sec,
                        "zone": "within" if s.operating_pressure <= P_MAX_PUMP else "beyond"}
                       for s in pts])
    layers3 = []
    if not sr.empty:
        enc = dict(x=alt.X("rec:Q", title="Recovery (%)"),
                   y=alt.Y("sec:Q", title="SEC (kWh/m³)", scale=alt.Scale(zero=False)))
        layers3.append(alt.Chart(sr[sr.zone == "within"]).mark_line(
            color=C.LINE, strokeWidth=3).encode(**enc))
        beyond = sr[sr.zone == "beyond"]
        if not beyond.empty:
            # join the two pieces so the dashed part starts where the solid one ends
            edge = sr[sr.zone == "within"].tail(1)
            layers3.append(alt.Chart(pd.concat([edge, beyond])).mark_line(
                color=C.REF, strokeWidth=2.5, strokeDash=[6, 4]).encode(**enc))
    if r.permeate_flow > 0 and math.isfinite(r.sec) and r.recovery >= 0.01:
        layers3.append(C.dot(pd.DataFrame([{"rec": r.recovery * 100, "sec": r.sec}]), "rec", "sec",
                             tips=[alt.Tooltip("rec:Q", format=".1f", title="recovery %"),
                                   alt.Tooltip("sec:Q", format=".1f", title="SEC")]))
    c3 = C.style(alt.layer(*layers3), "Specific energy vs recovery (valve swept)") if layers3 else None

    # 4) permeate flow vs frequency (valve untouched)
    fdom = [24, 60]
    ok_f = [s for s in sweep_f if _ok(s)]
    pf = pd.DataFrame([{"f": s.frequency, "qp": s.permeate_flow} for s in ok_f])
    over_pf = _span([s.frequency for s in sweep_f if not _ok(s) or s.operating_pressure > P_MAX_PUMP])
    zones_f = C.zone_x(F_RATED, fdom[1] + 1, fdom, "> 1500 rpm")
    if over_pf:
        zones_f += C.zone_x(over_pf[0], fdom[1] + 1, fdom)
    c4 = C.style(alt.layer(
        *zones_f,
        alt.Chart(pf).mark_line(color=C.LINE, strokeWidth=3, clip=True).encode(
            x=alt.X("f:Q", title="VFD frequency (Hz)", scale=C.xscale(fdom)),
            y=alt.Y("qp:Q", title="Permeate flow (m³/h)")),
        C.dot(pd.DataFrame([{"f": r.frequency, "qp": r.permeate_flow}]), "f", "qp",
              tips=[alt.Tooltip("f:Q", format=".1f", title="Hz"),
                    alt.Tooltip("qp:Q", format=".2f", title="permeate")])),
        "Production vs frequency (valve untouched)")

    a, b = st.columns(2)
    a.altair_chart(c1, theme=None, width='stretch')
    b.altair_chart(c2, theme=None, width='stretch')
    a, b = st.columns(2)
    if c3 is not None:
        a.altair_chart(c3, theme=None, width='stretch')
    b.altair_chart(c4, theme=None, width='stretch')
    st.caption("Shaded on the K charts: left = no permeate (pressure below the osmotic "
               "pressure), right = operating pressure above the 70 bar pump limit. "
               "Close the valve (raise K) → pressure, recovery and product rise and SEC falls, "
               "until the 70 bar pump limit; on the SEC curve the grey dashed part is beyond "
               "that limit. Raise the frequency with the valve untouched → more feed, higher "
               "pressure and more product; above ≈ 50.7 Hz the pump runs beyond the Danfoss "
               "data (the plant's normal 60 Hz is there). Below about 10 bar of net driving "
               "pressure the predictions lose accuracy.")


def _validation() -> None:
    import calib_ui as U
    from core import calibration as CAL
    st.subheader("Calibration & validation")
    st.caption("The KPIs above use this plant calibration. To recalibrate, load the workbook "
               "and set the calibration share in the sidebar (**Plant calibration**).")
    U.status()
    U.cards(CAL.current())
    U.source_caption()
    U.parity_grid(U.results(), keys=["permeate_flow", "operating_pressure", "permeate_tds"])
    U.accuracy_table(U.results())
    st.caption("All outputs and every run: Simulation & Experiments Comparison, step 2.")


def _assumptions():
    with st.expander("Assumptions & limits", expanded=False):
        st.markdown(
            "- **Steady state**, single element; the plant is solved for one operating "
            "pressure that balances the pump, membrane and valve.\n"
            "- **Two controls only** — VFD frequency and the brine valve — matching the plant.\n"
            "- **The valve is described by its measured resistance K** (brine pressure ÷ "
            "brine flow²). The hand-wheel position is not recorded, so no opening %, Cv "
            "curve or cavitation model is assumed.\n"
            f"- **Gauge-to-gauge loss ΔP_gauges = {S.DP_GAUGES:.2f} bar** — measured median "
            "of Exp 1–9, between the pump-discharge gauge and the brine-strainer gauge.\n"
            "- **Pump, membrane and valve** use the Danfoss / ESS / IWA 2021 laws and the "
            "measured valve resistance. Four plant parameters — pump leakage c, salt "
            "reflection σ, plant Ks and pump power factor k — are calibrated on a share of the accepted plant runs "
            "and checked on the rest (section above and the comparison page).\n"
            "- Feed salinity and temperature come from your readings; feed salinity is a grab "
            "sample.\n"
            "- At seawater salinity the valve throttles 30–60 bar across one seat, so "
            "cavitation is expected in normal operation (CF8M body). It is a wear note, not "
            "part of the calculation."
        )


def render(controls: dict, feed: dict) -> None:
    from core import modes as M

    freq_manual = controls.get("frequency", 60.0)
    k_manual = controls.get("valve_resistance", M.K_DEFAULT)
    tds = feed.get("tds", 41000.0)
    temp = feed.get("temperature", 28.0)

    st.subheader("Operating mode")
    mode = st.segmented_control("mode", M.MODE_NAMES, default="Manual",
                                label_visibility="collapsed") or "Manual"
    target_pct = None
    if mode == "Target":
        target_pct = st.number_input("Target recovery (%)", min_value=1.0,
                                     max_value=20.0, value=10.0, step=0.5)
    with st.expander("What the modes do", expanded=False):
        for name in M.MODE_NAMES:
            st.markdown(f"**{name}** — {M.GOALS[name]}")
        st.caption("The modes search the valve resistance at a fixed frequency (44–50 Hz, so the "
                   "pump stays within its 1500 rpm rating) and keep only points inside the "
                   "plant limits: pressure ≤ 70 bar, brine flow ≥ 2.7 m³/h and concentrate/"
                   "permeate ratio ≥ 5. The recommendation is advisory: the operator turns the "
                   "hand-wheel until the brine gauge shows the stated pressure.")

    note = ""
    if mode == "Manual":
        freq, k = freq_manual, k_manual
    else:
        freq, k, rec, note = M.recommend(mode, tds, temp, target_pct or 10.0)
        msg = (f"**{mode}** → recommended setpoints: VFD **{freq:.0f} Hz**, valve resistance "
               f"**K = {k:.3f}** — turn the hand-wheel until the brine gauge reads "
               f"**{rec.valve_back_pressure:.1f} bar**.  _{M.GOALS[mode]}_  "
               "(The sidebar knobs are overridden in this mode.)")
        if note:
            msg += f"\n\n{note}"
        st.info(msg)

    r = S.simulate(freq, k, tds, temp)

    if r.warnings:
        st.warning("Notes:  " + "  •  ".join(r.warnings))

    st.subheader("Plant KPIs")
    st.caption("Calibrated model — the model-against-lab charts are in **Calibration & "
               "validation** at the bottom of this page; workbook and calibration share in "
               "the sidebar.")
    _kpis(r)

    st.divider()
    _streams(r)
    _coupling(r)

    st.divider()
    sweep_v = S.sweep_valve(freq, tds, temp, points=60)
    sweep_f = S.sweep_frequency(k, tds, temp, points=49)
    _maps(r, sweep_v, sweep_f)

    st.divider()
    _validation()

    st.divider()
    _assumptions()
