"""Membrane-only view — same structure as the pump page.

Answers the examiner on the page itself: sourced parameters with their
page, the solution-diffusion laws shown with the current values plugged
in, a manufacturer/-book reference curve with the operating point, and a
place to drop a real measured reading and read the gap as a diagnosis.
"""
from __future__ import annotations

import altair as alt

import charts as C
import pandas as pd
import streamlit as st

from core import calibration
from core import membrane as m

LINE = "#285A7A"      # steel blue — reference line / active block
MODEL = "#C2703A"     # warm amber — model operating point
MEASURED = "#6A4C93"  # muted purple — a real reading you entered
INK = "#201E1A"
GRID = "#D7D1C4"
SHADE = "#B4553A"


def _kpi_row(r: m.MembraneResult) -> None:
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Permeate flow (m³/h)", f"{r.permeate_flow:.2f}",
              help="Qp = J × area / 1000.  J = Kw(T) × NDP  (IWA 2021, p. 250).")
    c2.metric("Permeate flux (LMH)", f"{r.flux:.1f}",
              help="J = water permeability × net driving pressure.")
    c3.metric("Salt rejection (%)", f"{r.rejection*100:.2f}",
              help="1 − Cp/Cf, with Cp = Cfc·[(1 − σ) + Ks(T)/J]: IWA 2021 flux law (p. 259) "
                   "plus the Spiegler–Kedem convective term; σ and Ks calibrated to the plant.")
    c4.metric("Recovery (%)", f"{r.recovery*100:.1f}",
              help="R = Qp / Qf (feed flow you entered).")

    d1, d2, d3, d4 = st.columns(4)
    ratio = (r.brine_flow / r.permeate_flow) if r.permeate_flow > 0 else float("inf")
    d1.metric("Brine flow Qc (m³/h)", f"{r.brine_flow:.2f}",
              help="Qc = Qf − Qp. Must stay above the 2.7 m³/h minimum (ESS).")
    d2.metric("Conc./perm. ratio", ("—" if ratio == float("inf") else f"{ratio:.1f}"),
              help="Qc / Qp. Should stay above 5:1 to keep polarisation in check.")
    d3.metric("Net driving pressure (bar)", f"{r.ndp:.1f}",
              help="NDP = feed pressure − ΔPe/2 − Δπ − permeate pressure.")
    d4.metric("Osmotic Δπ (bar)", f"{r.delta_pi:.1f}",
              help="Feed-concentrate osmotic pressure the pressure must overcome.")


def _latex(worked: dict, keys) -> None:
    for k in keys:
        st.latex(worked[k])


def _steps(r: m.MembraneResult) -> None:
    """The seven IWA 2021 design steps (report Ch. 4, Section 4.3), each with the
    current values substituted."""
    w = r.step_worked
    st.caption(
        "Single-element solution-diffusion model from IWA 2021, Chapter 9, laid out "
        "as the seven steps of report Chapter 4. Only the element-level laws are "
        "used; the book\u2019s 72-element plant example is not. Steps 1, 2 and 4 are "
        "the design path (flux & recovery \u2192 pressure) evaluated at the solved "
        "point; Steps 5\u20137 are what the model actually solves at your feed pressure."
    )

    with st.expander("Step 1 — Preliminary concentrations", expanded=False):
        st.caption(f"IWA 2021, p. 249 · evaluated at the solved recovery "
                   f"R = {r.recovery*100:.1f} % and feed TDS {r.feed_tds:,.0f} mg/L.")
        _latex(w["step1"], ("cc", "cfc", "cp"))

    with st.expander("Step 2 — Flux and flow per element", expanded=False):
        st.caption("IWA 2021, p. 250 · the solved flux is taken as J_avg. The plant is "
                   "one element, so the number-of-elements and pressure-vessel "
                   "calculations reduce to 1 and are omitted.")
        _latex(w["step2"], ("qe",))

    with st.expander("Step 3 — Membrane permeabilities (Kw, Ks) from standard test",
                     expanded=False):
        st.caption("IWA 2021, p. 250–252 · the permeabilities are not hand-entered — "
                   "they are computed from the element's standard-test performance on the "
                   "spec sheet (25 °C, 32 000 mg/L, 55 bar, 10 % recovery).")
        _latex(w["step3"], ("ccs", "ndps", "jws", "kw", "cps", "ks"))

    with st.expander("Step 4 — Preliminary feed pressure", expanded=False):
        st.caption("IWA 2021, p. 253–254 · feed pressure needed for the chosen flux. "
                   "At the solved flux it returns the applied feed pressure "
                   f"({r.feed_pressure:.1f} bar) — Step 4 is the inverse of Step 5.")
        _latex(w["step4"], ("ndp", "cc", "pi_f", "pi_c", "pi_fc", "dpi", "pfeed"))

    with st.expander("Step 5 — Flows, recovery and concentration-polarisation β",
                     expanded=True):
        st.caption("IWA 2021, p. 254–258 · solved by iteration on the recovery: assume R "
                   "→ Cc, Δπ, NDP → J, Qp → new R, repeat until it settles. β and Qc/Qp "
                   "are checks (β < 1.2, Qc/Qp > 5).")
        st.markdown(f"*Water permeability at T = {r.temperature:.0f} \u00b0C*")
        _latex(w["step5"], ("kwT",))
        st.markdown("*Iteration result*")
        _latex(w["step5"], ("cc", "ndp", "flux", "qp", "rec", "qc"))
        st.markdown("*Checks*")
        _latex(w["step5"], ("beta", "ratio"))

    with st.expander("Step 6 — Permeate quality (constant SR vs flux effect)", expanded=False):
        st.caption("IWA 2021, p. 259 · two formulations side by side.")
        st.markdown("*Salt transport of the installed element — calibrated to the plant*")
        st.caption(f"Catalogue Ks,25 from Step 3 = {m.KS25:.4f} L/m²·h. The plant values "
                   f"σ = {m.salt_params()[0]:.5f} and Ks,25 = {m.salt_params()[1]:.4f} L/m²·h "
                   f"are fitted to the 60 Hz runs ({calibration.current().source}).")
        _latex(w["step6"], ("ksT",))
        c1, c2 = st.columns(2)
        with c1:
            st.metric("Constant SR — Cp (mg/L)", f"{r.permeate_tds_const_sr:.1f}")
            st.latex(w["step6"]["cp_const"])
        with c2:
            st.metric("Flux effect — Cp (mg/L) · used", f"{r.permeate_tds:.1f}")
            st.latex(w["step6"]["cp_flux"])
        _latex(w["step6"], ("rej",))
        st.caption("The constant-SR form ignores the operating point. The flux-effect form "
                   "follows solution-diffusion: the salt that diffuses across (Ks) is "
                   "diluted by the water flux J, so permeate quality worsens at low "
                   "pressure and high temperature. The (1 − σ) term (Spiegler–Kedem, 1966) "
                   "is the salt carried with the water; it sets the floor that Cp approaches "
                   "at high flux.")

    with st.expander("Step 7 — Cross-flow velocity", expanded=False):
        st.caption("IWA 2021, p. 261 · spacer geometry after Vrouwenvelder (2009). "
                   "The IWA 2021 design example gives 0.22 m/s.")
        _latex(w["step7"], ("w", "aeff", "vfc"))


def _parameters() -> None:
    with st.expander("Parameters \u2014 what each value is and where it comes from",
                     expanded=False):
        cal = calibration.current()
        src = "Calibrated — " + cal.source
        rows = [
            {"Parameter": "sigma", "What it is": ("Salt reflection coefficient (Spiegler–Kedem): "
             "1 − σ is the fraction of salt carried with the water. Intercept of the straight-line "
             "fit of Cp/Cfc against 1.03^(T−25)/J"), "Value": f"{cal.sigma:.5f}", "Unit": "–",
             "Source": src},
            {"Parameter": "Ks25 (plant)", "What it is": ("Salt permeability of the installed element at "
             f"25 °C, used in Step 6 (catalogue value from Step 3: {m.KS25:.4f}). Slope of the same fit"),
             "Value": f"{cal.ks25:.4f}", "Unit": "L/m²·h", "Source": src},
        ] + [
            {"Parameter": k, "What it is": s_.what,
             "Value": f"{s_.value:g}", "Unit": s_.unit, "Source": s_.source}
            for k, s_ in m.PARAMS.items()
        ]
        st.dataframe(
            pd.DataFrame(rows), hide_index=True, width='stretch',
            column_config={
                "What it is": st.column_config.TextColumn(width="medium"),
                "Source": st.column_config.TextColumn(width="large"),
            },
        )


def _measured_inputs() -> dict:
    with st.expander("Compare with a measured field reading (optional)", expanded=False):
        st.caption("Enter a real reading you took at the plant. Leave blank until you "
                   "have one — nothing here is assumed or generated.")
        c1, c2, c3, c4 = st.columns(4)
        pf = c1.number_input("Feed pressure (bar)", value=None, min_value=0.0,
                             step=0.5, placeholder="—")
        qp = c2.number_input("Permeate flow (m³/h)", value=None, min_value=0.0,
                             step=0.05, placeholder="—")
        cp = c3.number_input("Permeate TDS (mg/L)", value=None, min_value=0.0,
                             step=5.0, placeholder="—")
        tm = c4.number_input("Temperature (°C)", value=None, min_value=0.0,
                             step=0.5, placeholder="—")
    out = {}
    if pf is not None:
        out["feed_pressure"] = pf
    if qp is not None:
        out["permeate_flow"] = qp
    if cp is not None:
        out["permeate_tds"] = cp
    if tm is not None:
        out["temperature"] = tm
    return out


def _xscale(dom):
    return alt.Scale(domain=dom, nice=False)


def _envelope(lo_forbidden, dom, label="above element max"):
    """Zone above the element's maximum pressure (shared style, charts.py)."""
    return C.zone_x(lo_forbidden, dom[1] + 1e9, dom, label)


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


def _curve_flux(r, feed, measured):
    dom = [30, 85]
    ref = pd.DataFrame(m.flux_reference(feed["tds"], feed["temperature"],
                                        feed["feed_flow"]),
                       columns=["pressure", "flux"])
    line = alt.Chart(ref).mark_line(color=LINE, strokeWidth=3, clip=True).encode(
        x=alt.X("pressure:Q", title="Feed pressure (bar)", scale=_xscale(dom)),
        y=alt.Y("flux:Q", title="Flux (LMH)"))
    layers = _envelope(m.ENVELOPE["max_pressure"][0], dom) + [line]
    layers.append(_dot(pd.DataFrame([{"pressure": r.feed_pressure, "flux": r.flux}]),
                       "pressure", "flux", MODEL, "circle",
                       [alt.Tooltip("pressure:Q", format=".1f", title="model p_feed"),
                        alt.Tooltip("flux:Q", format=".1f", title="model flux")]))
    if measured.get("feed_pressure") and measured.get("permeate_flow"):
        jm = measured["permeate_flow"] * 1000.0 / m.p("area")
        layers.append(_dot(pd.DataFrame([{"pressure": measured["feed_pressure"], "flux": jm}]),
                           "pressure", "flux", MEASURED, "diamond",
                           [alt.Tooltip("pressure:Q", format=".1f", title="measured p_feed"),
                            alt.Tooltip("flux:Q", format=".1f", title="measured flux")]))
    return _style(alt.layer(*layers), "Flux vs feed pressure  ·  IWA 2021")


def _curve_rejection(r, feed, measured):
    dom = [30, 85]
    data = [(pf, rj) for pf, rj in m.rejection_reference(
        feed["tds"], feed["temperature"], feed["feed_flow"]) if rj is not None]
    ref = pd.DataFrame(data, columns=["pressure", "rejection"])
    line = alt.Chart(ref).mark_line(color=LINE, strokeWidth=3, clip=True).encode(
        x=alt.X("pressure:Q", title="Feed pressure (bar)", scale=_xscale(dom)),
        y=alt.Y("rejection:Q", title="Salt rejection (%)",
                scale=alt.Scale(zero=False)))
    layers = _envelope(m.ENVELOPE["max_pressure"][0], dom) + [line]
    if r.flux > 0:   # no permeate → rejection is undefined, so no point is drawn
        layers.append(_dot(pd.DataFrame([{"pressure": r.feed_pressure,
                                          "rejection": r.rejection*100}]),
                           "pressure", "rejection", MODEL, "circle",
                           [alt.Tooltip("pressure:Q", format=".1f", title="model p_feed"),
                            alt.Tooltip("rejection:Q", format=".2f",
                                        title="model rejection %")]))
    if measured.get("feed_pressure") and measured.get("permeate_tds") and feed["tds"] > 0:
        rj = (1 - measured["permeate_tds"] / feed["tds"]) * 100.0
        layers.append(_dot(pd.DataFrame([{"pressure": measured["feed_pressure"], "rejection": rj}]),
                           "pressure", "rejection", MEASURED, "diamond",
                           [alt.Tooltip("pressure:Q", format=".1f", title="measured p_feed"),
                            alt.Tooltip("rejection:Q", format=".2f", title="measured rejection %")]))
    return _style(alt.layer(*layers), "Salt rejection vs feed pressure")


def _curve_flux_vs_temp(r, feed):
    dom = [15, 48]
    ref = pd.DataFrame(m.flux_vs_temperature(r.feed_pressure, feed["tds"],
                                             feed["feed_flow"]),
                       columns=["temp", "flux"])
    line = alt.Chart(ref).mark_line(color=LINE, strokeWidth=3, clip=True).encode(
        x=alt.X("temp:Q", title="Feed temperature (°C)", scale=_xscale(dom)),
        y=alt.Y("flux:Q", title="Flux (LMH)"))
    dot = _dot(pd.DataFrame([{"temp": feed["temperature"], "flux": r.flux}]),
               "temp", "flux", MODEL, "circle",
               [alt.Tooltip("temp:Q", format=".1f", title="temp"),
                alt.Tooltip("flux:Q", format=".1f", title="flux")])
    zone = C.zone_x(m.ENVELOPE["max_temp"][0], dom[1] + 1e9, dom, "above ESS max")
    return _style(alt.layer(*zone, line, dot), "Flux vs feed temperature  (≈3%/°C)")


def _curve_flux_vs_salinity(r, feed):
    dom = [30000, 50000]
    ref = pd.DataFrame(m.flux_vs_salinity(r.feed_pressure, feed["temperature"],
                                          feed["feed_flow"]),
                       columns=["tds", "flux"])
    line = alt.Chart(ref).mark_line(color=LINE, strokeWidth=3, clip=True).encode(
        x=alt.X("tds:Q", title="Feed TDS (mg/L)", scale=_xscale(dom),
                axis=alt.Axis(format=",.0f")),
        y=alt.Y("flux:Q", title="Flux (LMH)"))
    dot = _dot(pd.DataFrame([{"tds": feed["tds"], "flux": r.flux}]),
               "tds", "flux", MODEL, "circle",
               [alt.Tooltip("tds:Q", format=",.0f", title="feed TDS"),
                alt.Tooltip("flux:Q", format=".1f", title="flux")])
    return _style(alt.layer(line, dot), "Flux vs feed salinity")


def _chart_limits():
    with st.expander("Limits of these charts", expanded=False):
        st.markdown(
            "- **One input moves, the rest are held** at the sidebar values (feed TDS, "
            "temperature, feed flow). Each line is the model, not measured "
            "data.\n"
            "- **Feed pressure here is an input**, not the plant's: in the plant it is set "
            "by the pump and the valve together (see the experiments page).\n"
            "- **Near the osmotic pressure (≈ 30–32 bar at the plant's ≈ 37,000 mg/L) the "
            "curves are steep**: a 1 bar error in pressure or osmotic pressure changes the "
            "flux a lot and the rejection sharply. Below it the model gives no permeate "
            "and the rejection line stops (flux < 2 LMH is not drawn).\n"
            "- **Osmotic pressure uses the 0.8 bar per 1000 mg/L rule of thumb** (IWA 2021 "
            "p. 251) and polarisation (β) is not added to it, so at high flux the curves "
            "slightly overstate flux and rejection.\n"
            "- **One lumped element**: average feed-concentrate values are used; nothing is "
            "resolved along the element.\n"
            "- **Sensitivity charts** span 15–48 °C and 30,000–50,000 mg/L; the plant runs "
            "near 29 °C and 37,000 mg/L, so their ends are extrapolations."
        )


def _interpretation(r, measured):
    st.markdown("**Reading the operating point**")
    render = {"ok": st.success, "warn": st.warning, "info": st.info}
    for level, text in m.interpret(r, measured):
        render[level](text)


def _assumptions():
    with st.expander("Assumptions & limits", expanded=False):
        st.markdown(
            "- **Steady state**, and **one lumped element** — the average feed-concentrate "
            "concentration is used rather than resolving along the element.\n"
            "- **Seawater single element**: the plant is one element, so only the "
            "element-level laws are used, not the book's multi-element plant example.\n"
            "- **Osmotic pressure** from the 0.8 bar / 1000 mg/L rule of thumb; can be "
            "replaced by a seawater correlation later.\n"
            "- **Concentration polarisation (β)** is reported as a check only; its effect "
            "on the driving pressure is neglected in this first version.\n"
            "- **Kw** is the value the book derives from the element standard test; the "
            "element is new, so no ageing is applied.\n"
            "- **Salt transport (σ, Ks) is calibrated to the plant** on the 60 Hz runs and "
            "checked on the 55 Hz runs (experiments page). The plant Ks is ≈ 1.7 × the "
            "catalogue value (ESS: ±15 % between elements).\n"
            "- **Temperature correction** is ~3 % per °C."
        )


def render(controls: dict, feed: dict) -> None:
    r = m.simulate(
        feed_pressure=controls.get("feed_pressure", 55.0),
        feed_tds=feed.get("tds", 37250.0),
        temperature=feed.get("temperature", 29.0),
        feed_flow=feed.get("feed_flow", 14.1),
    )

    if not r.converged:
        st.warning("The recovery iteration did not settle — check the feed flow and pressure.")
    if r.warnings:
        st.warning("Outside the element envelope:  " + "  •  ".join(r.warnings))

    st.subheader("Key performance indicators")
    _kpi_row(r)

    st.divider()
    st.subheader("Where these numbers come from")
    _steps(r)
    _parameters()

    st.divider()
    st.subheader("Performance curves — element vs reference")
    measured = _measured_inputs()
    st.markdown(
        "**Legend** — :blue[━ line] model (ESS / IWA 2021, salt transport calibrated)  ·  "
        ":orange[● point] model operating point  ·  "
        ":violet[◆ purple] your measured reading  ·  shaded = above the element's max "
        "pressure (82.7 bar) or temperature (45 °C)"
    )
    a1, a2 = st.columns(2)
    a1.altair_chart(_curve_flux(r, feed, measured), theme=None, width='stretch')
    a2.altair_chart(_curve_rejection(r, feed, measured), theme=None, width='stretch')
    if r.flux <= 0:
        st.warning(f"No permeate at {r.feed_pressure:.1f} bar: the net driving pressure is "
                   f"{r.ndp:.1f} bar (the feed pressure does not overcome the osmotic "
                   f"pressure {r.delta_pi:.1f} bar). Flux, rejection and permeate quality are "
                   f"not defined here, so no point is drawn on the rejection chart.")
    st.caption("Flux rises only once the feed pressure beats the osmotic pressure. The "
               "installed element is new, so the amber point sits on both lines.")

    _chart_limits()
    st.markdown("**Sensitivity to the feed conditions you measure** — the amber dot is the "
                "current point; these help you read and normalise field data.")
    b1, b2 = st.columns(2)
    b1.altair_chart(_curve_flux_vs_temp(r, feed), theme=None, width='stretch')
    b2.altair_chart(_curve_flux_vs_salinity(r, feed), theme=None, width='stretch')

    st.divider()
    _interpretation(r, measured)
    _assumptions()
