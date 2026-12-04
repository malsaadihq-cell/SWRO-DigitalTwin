"""Simulation & Experiments Comparison.

Replaces the old Validation page. One flow, top to bottom:

    1. Load the experiment workbook (.xlsx)
    2. Pick an experiment — the count is detected from the sheet
    3. Show that experiment's simulation inputs (Hz, valve %) and feed conditions
    4. Lab vs simulation for every predicted quantity, with the difference and % —
       numbers only, no pass/fail verdict
    5. The equations behind every simulated value, each linked both ways to its row

The full coupled plant (core.system.simulate) is driven by the two knobs and
the feed conditions taken from the workbook. The valve knob is the run's
measured resistance K = P_brine / Q_brine² (the hand-wheel position is never
recorded), so the brine pressure is an input in disguise and its comparison
row is labelled as such.

Three plant parameters (pump leakage c, salt reflection σ, plant Ks) are
fitted to the workbook's 60 Hz runs when it is loaded (core/calibration.py)
and checked on the other runs; the page shows which runs are which.
"""
from __future__ import annotations

import math

import streamlit as st

from core import calibration as C
from core import experiments as X
from core import membrane, pump, valve
from core import system as S

ACCENT = "#285A7A"   # app steel blue

# The "Fixed model values" card: the values that are the same for every run,
# each with its source. Set to False to hide it.
SHOW_MODEL_DEFAULTS = True

# key, label, unit, decimals
ROWS = [
    ("operating_pressure", "Feed (operating) pressure", "bar", 2),
    ("brine_pressure",     "Brine pressure",            "bar", 2),
    ("feed_flow",          "Feed flow",                 "m³/h", 2),
    ("permeate_flow",      "Permeate flow",             "m³/h", 3),
    ("brine_flow",         "Brine flow",                "m³/h", 2),
    ("recovery",           "Recovery",                  "%", 2),
    ("flux",               "Permeate flux",             "LMH", 2),
    ("permeate_tds",       "Permeate TDS",              "mg/L", 1),
    ("brine_tds",          "Brine TDS",                 "mg/L", 0),
    ("rejection",          "Salt rejection",            "%", 2),
    ("power",              "Shaft power",               "kW", 2),
    ("sec",                "Specific energy",           "kWh/m³", 2),
    ("beta",               "Polarisation factor β",     "–", 3),
]
BASIS_TEXT = {"measured": "measured", "derived": "from measurements",
              "workbook calc": "calculated in workbook",
              "workbook": "from workbook",
              "sets K": "measured · used to set K"}

CSS = f"""
<style>
.fx-step {{ display:flex; align-items:baseline; gap:.6rem; margin:1.6rem 0 .5rem; }}
.fx-step b {{ color:{ACCENT}; font-size:1.05rem; }}
.fx-step span {{ font-size:1.25rem; font-weight:650; }}
.fx-grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(240px,1fr)); gap:12px; }}
.fx-box {{ border:1px solid rgba(128,128,128,.28); border-radius:10px; padding:14px 16px; }}
.fx-box.drive {{ border-left:4px solid {ACCENT}; }}
.fx-box h4 {{ margin:0 0 .15rem; font-size:.95rem; }}
.fx-box p.sub {{ margin:0 0 .7rem; font-size:.82rem; opacity:.7; }}
.fx-kv {{ display:flex; justify-content:space-between; align-items:baseline;
          padding:.3rem 0; border-top:1px dashed rgba(128,128,128,.25); }}
.fx-kv:first-of-type {{ border-top:0; }}
.fx-kv .k {{ font-size:.9rem; opacity:.85; }}
.fx-kv .v {{ font-size:1.35rem; font-weight:650; font-variant-numeric:tabular-nums; }}
.fx-kv .v small {{ font-size:.8rem; font-weight:500; opacity:.7; margin-left:.25rem; }}
.fx-wrap {{ overflow-x:auto; }}
table.fx-cmp {{ width:100%; border-collapse:collapse; font-variant-numeric:tabular-nums; }}
table.fx-cmp th {{ text-align:right; font-size:.8rem; font-weight:600; opacity:.75;
                   padding:.5rem .6rem; border-bottom:2px solid rgba(128,128,128,.35); }}
table.fx-cmp th:first-child, table.fx-cmp td:first-child {{ text-align:left; }}
table.fx-cmp td {{ text-align:right; padding:.55rem .6rem;
                   border-bottom:1px solid rgba(128,128,128,.18); white-space:nowrap; }}
table.fx-cmp tr {{ scroll-margin-top:5rem; }}
table.fx-cmp tr:target td {{ background:rgba(40,90,122,.12); }}
table.fx-cmp td .u {{ opacity:.6; font-size:.8rem; margin-left:.2rem; }}
table.fx-cmp td .basis {{ display:block; font-size:.72rem; opacity:.6; }}
table.fx-cmp td.sim {{ font-weight:650; color:{ACCENT}; }}
table.fx-cmp td.pct {{ font-weight:650; }}
a.fx-jump, a.fx-back {{ font-size:.78rem; text-decoration:none; color:{ACCENT};
           border:1px solid {ACCENT}; border-radius:6px; padding:.18rem .5rem; }}
a.fx-jump:hover, a.fx-back:hover {{ background:{ACCENT}; color:#fff; }}
a.fx-jump:focus-visible, a.fx-back:focus-visible {{ outline:2px solid {ACCENT}; outline-offset:2px; }}
.fx-eqhead {{ display:flex; justify-content:space-between; align-items:center; gap:1rem;
              margin-top:1.4rem; padding-top:.9rem; border-top:1px solid rgba(128,128,128,.25);
              scroll-margin-top:5rem; }}
.fx-eqhead span {{ font-weight:650; font-size:1.05rem; }}
.fx-eqhead span em {{ font-style:normal; opacity:.6; font-weight:500; font-size:.85rem; }}
</style>
"""


# ---------------------------------------------------------------------------
# cached work
# ---------------------------------------------------------------------------
@st.cache_data(show_spinner=False)
def _parse(data: bytes):
    return X.load_workbook(data)


@st.cache_data(show_spinner=False)
def _fit(data: bytes):
    return C.fit(X.load_workbook(data))


@st.cache_data(show_spinner="Solving the coupled plant…")
def _solve(freq: float, k: float, tds: float, temp: float, cal_key: tuple):
    # cal_key = (c, σ, Ks25): part of the cache key, so a new calibration re-solves
    r = S.simulate(freq, k, tds, temp)
    # the membrane result at the solved point (element inlet pressure) comes
    # with the system result, so its IWA 2021 working can be shown
    vr = valve.simulate(k, r.brine_flow)
    return r, r.membrane, vr


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def _step(n: int, title: str) -> None:
    st.markdown(f'<div class="fx-step"><b>{n}</b><span>{title}</span></div>',
                unsafe_allow_html=True)


def _ok(x) -> bool:
    return x is not None and isinstance(x, (int, float)) and math.isfinite(x)


def _fmt(x, d: int) -> str:
    return f"{x:,.{d}f}" if _ok(x) else "—"


def _sim_values(r, mr) -> dict:
    return {
        "operating_pressure": r.operating_pressure,
        "brine_pressure": r.valve_back_pressure,
        "feed_flow": r.feed_flow,
        "permeate_flow": r.permeate_flow,
        "brine_flow": r.brine_flow,
        "recovery": r.recovery * 100.0,
        "flux": r.flux,
        "permeate_tds": r.permeate_tds,
        "brine_tds": r.brine_tds,
        "rejection": r.rejection * 100.0,
        "power": r.power,
        "sec": r.sec,
        "beta": mr.beta,
    }


# ---------------------------------------------------------------------------
# 3 — inputs
# ---------------------------------------------------------------------------
def _inputs(e: X.Experiment) -> None:
    def kv(k, v, u):
        return f'<div class="fx-kv"><span class="k">{k}</span><span class="v">{v}<small>{u}</small></span></div>'

    drive = (
        '<div class="fx-box drive"><h4>Simulation inputs — the two knobs</h4>'
        f'<p class="sub">Taken from {e.label}; these set the operating point.</p>'
        + kv("VFD frequency", _fmt(e.frequency, 1), "Hz")
        + kv("Valve resistance K", _fmt(e.valve_resistance, 3), "bar/(m³/h)²")
        + f'<p class="sub" style="margin:.4rem 0 0">K = brine pressure ÷ brine flow² = '
          f'{_fmt(e.raw.get("brine_pressure"), 2)} ÷ {_fmt(e.raw.get("brine_flow"), 2)}² — '
          'the hand-wheel position is not recorded, so the valve enters by its effect.</p>'
        + '</div>'
    )
    cond = (
        '<div class="fx-box drive"><h4>Feed conditions</h4>'
        f'<p class="sub">Also from {e.label}; they enter the membrane model.</p>'
        + kv("Feed salinity (TDS)", _fmt(e.feed_tds, 0), "mg/L")
        + kv("Feed temperature", _fmt(e.feed_temperature, 1), "°C")
        + '</div>'
    )
    cal = C.current()
    fixed = (
        '<div class="fx-box"><h4>Fixed model values</h4>'
        '<p class="sub">Same for every run.</p>'
        + kv("Feed − brine gauge ΔP", f"{S.DP_GAUGES:.2f}", "bar")
        + '<p class="sub" style="margin:0 0 .3rem">Measured: median of the first campaign '
          '(Exp 1–9)</p>'
        + kv("Water permeability K<sub>w,25</sub>", f"{membrane.KW25:.3f}", "L/m²·h·bar")
        + '<p class="sub" style="margin:0 0 .3rem">SWC4 MAX standard test (IWA 2021 Step 3) '
          '— the installed element is new</p>'
        + kv("Pump leakage c", f"{cal.leak_coeff:.4f}", "m³/h per bar")
        + kv("Salt reflection σ", f"{cal.sigma:.5f}", "–")
        + kv("Plant K<sub>s,25</sub>", f"{cal.ks25:.4f}", "L/m²·h")
        + f'<p class="sub" style="margin:0 0 .3rem">Calibrated: {cal.source}</p>'
        + '</div>'
    )
    cards = drive + cond + (fixed if SHOW_MODEL_DEFAULTS else "")
    st.markdown(f'<div class="fx-grid">{cards}</div>', unsafe_allow_html=True)
    st.caption("Pressure, flows, salinities and energy are solved by the model from these "
               "inputs. Because K is formed from the measured brine pressure, the simulated "
               "brine pressure follows it closely by construction — that row is not a test.")
    if e.notes:
        with st.expander("Conversions applied when reading the workbook"):
            for n in e.notes:
                st.markdown(f"- {n}")


# ---------------------------------------------------------------------------
# 4 — comparison
# ---------------------------------------------------------------------------
def _comparison(sim: dict, lab: dict) -> None:
    body = []
    for key, label, unit, d in ROWS:
        s, lv = sim.get(key), lab.get(key)
        L = lv.value if lv else None
        if _ok(s) and _ok(L):
            diff = s - L
            pct = f"{100.0 * diff / abs(L):+.1f} %" if L != 0 else "—"
            diff_s = f"{diff:+,.{d}f}"
        else:
            pct, diff_s = "—", "—"
        basis = BASIS_TEXT.get(lv.basis, "") if lv else ""
        body.append(
            f'<tr id="cmp-{key}">'
            f'<td>{label}<span class="u">{unit}</span></td>'
            f'<td>{_fmt(L, d)}<span class="basis">{basis}</span></td>'
            f'<td class="sim">{_fmt(s, d)}</td>'
            f'<td>{diff_s}</td>'
            f'<td class="pct">{pct}</td>'
            f'<td><a class="fx-jump" href="#eq-{key}" target="_self">Equation ↓</a></td>'
            '</tr>'
        )
    head = ("<tr><th>Quantity</th><th>Lab</th><th>Simulation</th>"
            "<th>Difference<br>(sim − lab)</th><th>% of lab</th><th></th></tr>")
    st.markdown(f'<div class="fx-wrap"><table class="fx-cmp">{head}{"".join(body)}</table></div>',
                unsafe_allow_html=True)
    st.caption("% of lab = 100 · (simulation − lab) / |lab|. A positive value means the "
               "simulation is above the lab figure. Under each lab value: whether it was "
               "measured directly, formed from this experiment's measurements, calculated "
               "inside the workbook, or used to set the valve resistance K (so not a test).")


# ---------------------------------------------------------------------------
# 5 — equations
# ---------------------------------------------------------------------------
def _equations(r, mr, vr) -> dict:
    sw, s5, s6 = r.worked, mr.step_worked.get("step5", {}), mr.step_worked.get("step6", {})
    P = r.operating_pressure
    cf = pump.v("calc_factor")
    power_tex = (rf"P_{{shaft}} = \frac{{16.7\,Q_f\,P}}{{{cf:g}}} = "
                 rf"\frac{{16.7\times {r.feed_flow:.2f}\times {P:.2f}}}{{{cf:g}}}"
                 rf" = {r.power:.2f}\ \mathrm{{kW}}")
    dpg = S.DP_GAUGES

    def pick(d, *keys):
        return [d[k] for k in keys if k in d]

    return {
        "operating_pressure": (
            "Solved, not set. The pump delivers its flow at this pressure; the membrane splits it at "
            f"pressure P; the valve must pass the brine. P is found by bisection where the "
            f"valve back-pressure K·Qb² equals the brine-gauge pressure P − ΔP_gauges "
            f"(ΔP_gauges = {dpg:.2f} bar, measured median).",
            pick(sw, "pressure", "brine_p", "p_mem")),
        "brine_pressure": (
            "Valve back-pressure at the solved brine flow. K came from this run's measured "
            "brine pressure, so this value tracks the lab figure by construction.",
            pick(vr.worked, "dp") + pick(sw, "brine_p")),
        "feed_flow": (
            "Positive-displacement pump: geometric flow at the shaft speed of the 4-pole "
            "motor, less the internal leakage c·p (c calibrated on the 60 Hz runs).",
            pick(sw, "rpm", "qgeo", "leak", "qfeed")),
        "permeate_flow": (
            "IWA 2021 Step 5 at the element inlet pressure: water permeability at T, net driving "
            "pressure, flux, then permeate flow.",
            pick(sw, "p_mem") + pick(s5, "kwT", "ndp", "flux", "qp")),
        "brine_flow": (
            "Mass balance on the element.",
            pick(sw, "balance") + pick(s5, "qc")),
        "recovery": ("Permeate over feed.", pick(sw, "recovery")),
        "flux": ("IWA 2021 Step 5 — solution-diffusion water flux.", pick(s5, "kwT", "ndp", "flux")),
        "permeate_tds": (
            "IWA 2021 Step 6 flux law plus the convective term of Spiegler–Kedem: plant Ks(T) "
            "diluted by the flux J, plus the fraction (1 − σ) carried with the water. σ and "
            "Ks are calibrated on the 60 Hz runs.",
            pick(s6, "ksT", "cp_flux")),
        "brine_tds": ("IWA 2021 Step 5 — concentration build-up at the solved recovery.",
                      pick(s5, "cc")),
        "rejection": ("IWA 2021 Step 6.", pick(s6, "cp_flux", "rej")),
        "power": ("Danfoss absorbed-power equation at the solved pressure "
                  "(calc-factor includes pump efficiency).", [power_tex]),
        "sec": ("Shaft power per m³ of permeate.", pick(sw, "sec")),
        "beta": ("IWA 2021 Step 5 — concentration-polarisation factor.", pick(s5, "qc", "beta")),
    }


def _equation_section(eqs: dict, lab: dict) -> None:
    for key, label, unit, _ in ROWS:
        intro, lines = eqs.get(key, ("", []))
        st.markdown(
            f'<div class="fx-eqhead" id="eq-{key}"><span>{label} <em>{unit}</em></span>'
            f'<a class="fx-back" href="#cmp-{key}" target="_self">↑ Back to comparison</a></div>',
            unsafe_allow_html=True)
        if intro:
            st.caption(intro)
        for tex in lines:
            st.latex(tex)
        lv = lab.get(key)
        if lv and lv.how:
            st.caption("Lab side, formed from this experiment's readings:")
            st.latex(lv.how)


# NDP below which the runs so far show large permeate errors (+54 %, +73 %); an
# observation from the data, used only to warn — never fed into the model.
LOW_NDP_BAR = 10.0


def _validity(e: X.Experiment, r, mr, lab) -> None:
    """Flags that say, for THIS run, whether the comparison below can be trusted."""
    p_star = mr.delta_pi + S.DP_GAUGES / 2.0          # feed pressure where NDP = 0
    if mr.ndp <= 0 or r.permeate_flow <= 0:
        st.error(
            f"**Outside the model's range — no permeate predicted.** The solved feed pressure "
            f"({r.operating_pressure:.1f} bar) is below the ≈ {p_star:.1f} bar needed to "
            f"overcome the osmotic pressure (net driving pressure {mr.ndp:.1f} bar). This "
            f"happens when the valve resistance is low (K = {e.valve_resistance:.3f}): the "
            f"valve builds too little back-pressure. The real element still gave "
            f"{lab['permeate_flow'].value or 0:.3f} m³/h, so permeate flow, flux, recovery, "
            f"permeate TDS and rejection rows (−100 %) are not a meaningful comparison here.")
    elif mr.ndp < LOW_NDP_BAR:
        st.warning(
            f"**Low driving pressure ({mr.ndp:.1f} bar).** The feed pressure is only "
            f"{r.operating_pressure - p_star:.1f} bar above the ≈ {p_star:.1f} bar osmotic "
            f"threshold, so a small error in pressure or salinity makes a large relative "
            f"error in permeate flow and quality.")
    q_lab = lab["feed_flow"].value
    q_geo = pump.theoretical_flow(pump.rpm_from_frequency(e.frequency))
    if q_lab and q_lab > q_geo:
        st.warning(
            f"**Lab flows exceed the pump's capacity.** Permeate + brine = {q_lab:.2f} m³/h, "
            f"but the pump's geometric flow at {e.frequency:.0f} Hz is {q_geo:.2f} m³/h "
            f"(137 cm³/rev × {pump.rpm_from_frequency(e.frequency):.0f} rpm), and a "
            f"positive-displacement pump cannot deliver more. A flow reading is likely off, "
            f"so the flow-based rows of this run are suspect.")


def _limitations() -> None:
    st.markdown(
        "- **Low valve resistance → no prediction.** When K is small the valve builds little "
        "back-pressure, the feed pressure falls toward the osmotic pressure "
        "(≈ 32 bar at ≈ 37,000 mg/L), and the model predicts no permeate while the real "
        "element still makes a little. For the plant's typical feed (≈ 37,250 mg/L, 29 °C) "
        "this happens below K ≈ 0.16 at 60 Hz and K ≈ 0.19 at 55 Hz (Exp 2 of the first "
        "campaign: K = 0.106). Saltier or colder feed raises the threshold.\n"
        "- **Near that threshold the errors are large** — at a net driving pressure of a "
        "few bar, a small error in pressure or salinity changes the permeate flow and "
        "quality a lot. The model is reliable only well above the osmotic pressure.\n"
        "- **K is taken from the same run.** The valve enters by its measured resistance, "
        "so the brine-pressure row is not an independent test, and the feed-pressure "
        "prediction leans on it. A true test of the valve law needs K from one run used to "
        "predict another at a different frequency with the hand-wheel untouched.\n"
        "- **Calibration on few runs.** c, σ and Ks are fitted to five 60 Hz runs and "
        "checked on three 55 Hz runs, all with one element and one feed water. More runs, "
        "and runs at other conditions, are what make the check stronger.\n"
        "- **Pump above its rated speed.** The plant runs at 60 Hz (≈ 1780 rpm; 55 Hz "
        "≈ 1630 rpm in the frequency tests), beyond the 1500 rpm of the Danfoss data; the "
        "leakage is calibrated at these speeds. Shaft speed is not measured.\n"
        "- **Fixed gauge loss.** ΔP = 4.48 bar is the median of the first campaign; the "
        "measured value varies from run to run (3.5–8.6 bar), which shifts the predicted "
        "pressure.\n"
        "- **Plant salt permeability.** The calibrated Ks is ≈ 1.7 × the catalogue value "
        "(spec sheet: ±15 % between elements) — a real property of this element at these "
        "early hours of operation, or a seal or conductivity issue; to be rechecked with "
        "later runs. Kw is the catalogue value.\n"
        "- **Salinity from conductivity.** TDS = EC × k with fixed k (0.66 feed and brine, "
        "0.50 permeate); errors in k pass straight into the osmotic pressure and the "
        "permeate TDS.\n"
        "- **Simplified membrane physics** (IWA 2021): one lumped element, osmotic pressure by "
        "the 0.8 bar / 1000 mg/L rule, polarisation reported but not added to the osmotic "
        "pressure, steady state only.\n"
        "- **Lab-side derived values.** Feed flow, recovery and flux on the lab side are "
        "formed from the permeate and brine flow meters, so a flow-meter error appears in "
        "all of them."
    )


def _full_steps(mr) -> None:
    titles = {"step1": "Step 1 — preliminary concentrations",
              "step2": "Step 2 — design flux → permeate flow",
              "step3": "Step 3 — permeabilities Kw, Ks at 25 °C",
              "step4": "Step 4 — preliminary feed pressure",
              "step5": "Step 5 — flows, recovery, β (iterated)",
              "step6": "Step 6 — permeate quality",
              "step7": "Step 7 — cross-flow velocity"}
    with st.expander("Full membrane working — IWA 2021 Steps 1–7 at the solved pressure"):
        st.caption("Steps 1, 2 and 4 are design relations shown at the solved point; "
                   "Steps 5–7 are what the model solves.")
        for k, t in titles.items():
            lines = mr.step_worked.get(k) or {}
            if lines:
                st.markdown(f"**{t}**")
                for body in lines.values():
                    st.latex(body)


# ---------------------------------------------------------------------------
# 2 — calibration and validation summary
# ---------------------------------------------------------------------------
SUMMARY = [("operating_pressure", "Feed pressure"), ("feed_flow", "Feed flow"),
           ("permeate_flow", "Permeate flow"), ("recovery", "Recovery"),
           ("permeate_tds", "Permeate TDS")]
ROLE_TEXT = {"calibration": "Calibration", "test": "Test", "excluded": "Excluded"}


def _cal_key() -> tuple:
    c = C.current()
    return (c.leak_coeff, c.sigma, c.ks25)


def _errors(wb) -> dict[int, dict]:
    """% error (sim − lab)/lab for the summary outputs, every runnable experiment."""
    out = {}
    for e in wb.experiments:
        if not all(_ok(x) for x in (e.frequency, e.valve_resistance, e.feed_tds,
                                    e.feed_temperature)):
            continue
        r, mr, _ = _solve(e.frequency, e.valve_resistance, e.feed_tds,
                          e.feed_temperature, _cal_key())
        sim, lab = _sim_values(r, mr), X.lab_results(e, area=membrane.p("area"))
        out[e.number] = {k: (100.0 * (sim[k] - lab[k].value) / abs(lab[k].value)
                             if _ok(sim[k]) and lab[k] and _ok(lab[k].value) and lab[k].value
                             else None) for k, _ in SUMMARY}
    return out


def _calibration(wb, cal: C.Calibration) -> None:
    def kv(k, v, u):
        return f'<div class="fx-kv"><span class="k">{k}</span><span class="v">{v}<small>{u}</small></span></div>'
    st.caption("Three quantities belong to this pump and this element and are in no data "
               "sheet. They are fitted to the runs at the plant's normal frequency "
               f"({C.NORMAL_HZ:.0f} Hz) and checked on the runs at other frequencies. A run "
               "enters neither group if its measurements fail a physical check.")
    cards = (
        '<div class="fx-box drive"><h4>Pump — internal leakage</h4>'
        '<p class="sub">Q = D·n − c·p</p>'
        + kv("Leakage coefficient c", f"{cal.leak_coeff:.4f}", "m³/h per bar")
        + kv("Leakage at 60 bar", f"{cal.leak_coeff*60:.2f}", "m³/h")
        + '</div>'
        '<div class="fx-box drive"><h4>Membrane — salt transport</h4>'
        '<p class="sub">C<sub>p</sub> = C<sub>fc</sub>[(1 − σ) + K<sub>s</sub>(T)/J]</p>'
        + kv("Reflection coefficient σ", f"{cal.sigma:.5f}", "–")
        + kv("Plant K<sub>s,25</sub>", f"{cal.ks25:.4f}", "L/m²·h")
        + kv("Catalogue K<sub>s,25</sub>", f"{membrane.KS25:.4f}", "L/m²·h")
        + '</div>'
    )
    st.markdown(f'<div class="fx-grid">{cards}</div>', unsafe_allow_html=True)
    w = C.worked(cal)
    with st.expander("How the three values are fitted"):
        st.markdown("**Leakage** — least squares through the origin on D·n − Q<sub>f</sub> "
                    "against the feed pressure:", unsafe_allow_html=True)
        st.latex(w["leak"])
        st.markdown("**Salt transport** — linear least squares of C<sub>p</sub>/C<sub>fc</sub> "
                    "on 1.03<sup>T−25</sup>/J (C<sub>fc</sub> from the measured recovery):",
                    unsafe_allow_html=True)
        st.latex(w["salt"])
        st.markdown(
            "**Run checks** (measurements only, no model): "
            "a. measured feed flow ≤ geometric flow D·n; "
            f"b. measured net driving pressure (P<sub>f</sub>+P<sub>b</sub>)/2 − Δπ ≥ "
            f"{C.MIN_NDP:.0f} bar.", unsafe_allow_html=True)

    errs = _errors(wb)
    rows = []
    for rf in cal.runs:
        er = errs.get(rf.number, {})
        cells = "".join(f"<td>{er[k]:+.1f} %</td>" if er.get(k) is not None else "<td>—</td>"
                        for k, _ in SUMMARY)
        note = f'<span class="basis">{rf.reason}</span>' if rf.reason else ""
        rows.append(f"<tr><td>Exp {rf.number}</td><td>{rf.frequency:.0f} Hz</td>"
                    f"<td>{ROLE_TEXT[rf.role]}{note}</td>{cells}</tr>")
    for role in ("calibration", "test"):
        nums = [rf.number for rf in cal.runs if rf.role == role]
        if not nums:
            continue
        cells = []
        for k, _ in SUMMARY:
            v = [abs(errs[n][k]) for n in nums if errs.get(n, {}).get(k) is not None]
            cells.append(f"<td><b>{100 - sum(v)/len(v):.1f} %</b></td>" if v else "<td>—</td>")
        rows.append(f'<tr><td colspan="3"><b>Accuracy — {ROLE_TEXT[role].lower()} runs '
                    f'({len(nums)})</b></td>{"".join(cells)}</tr>')
    head = ("<tr><th>Run</th><th>Hz</th><th>Role</th>"
            + "".join(f"<th>{lbl}</th>" for _, lbl in SUMMARY) + "</tr>")
    st.markdown(f'<div class="fx-wrap"><table class="fx-cmp">{head}{"".join(rows)}</table></div>',
                unsafe_allow_html=True)
    st.caption("Each cell: 100 · (simulation − lab) / |lab|. Accuracy = 100 − mean |error| "
               "over the group. The test-run accuracy is the honest figure: those runs were "
               "not used in the fit. Excluded runs are shown for completeness.")


# ---------------------------------------------------------------------------
# page
# ---------------------------------------------------------------------------
def render(controls: dict | None = None, feed: dict | None = None) -> None:
    st.markdown(CSS, unsafe_allow_html=True)
    st.header("Simulation & experiments comparison")
    st.caption("Drive the full coupled plant with the settings and feed conditions of one "
               "lab experiment, then set the simulated results beside what the plant measured.")

    # 1 — workbook
    _step(1, "Load the experiment workbook")
    up = st.file_uploader("Experiment workbook (.xlsx)", type=["xlsx", "xlsm"],
                          label_visibility="collapsed")
    if up is None:
        st.info("Upload the workbook with the “Readings” sheet — one column per "
                "experiment (Exp 1, Exp 2, …). The number of experiments is read from it.")
        return
    try:
        wb = _parse(up.getvalue())
    except X.WorkbookError as err:
        st.error(f"The workbook could not be read: {err}")
        return
    except Exception as err:  # corrupt file, not an xlsx, …
        st.error(f"The file could not be opened as a workbook ({type(err).__name__}: {err}).")
        return

    # 2 — calibration
    _step(2, "Plant calibration and validation")
    try:
        cal = _fit(up.getvalue())
    except C.CalibrationError as err:
        cal = None
        st.warning(f"The plant parameters could not be fitted to this workbook ({err}). "
                   "The model uses the stored calibration instead.")
    st.session_state["calibration"] = cal
    C.use(cal)
    if cal:
        _calibration(wb, cal)

    # 3 — experiment
    _step(3, "Choose the experiment")
    st.caption(f"{wb.count} experiments found on sheet “{wb.sheet}”.")
    labels = [e.label for e in wb.experiments]
    pills = getattr(st, "pills", None)
    if pills:
        choice = pills("Experiment", labels, selection_mode="single", default=labels[0],
                       label_visibility="collapsed") or labels[0]
    else:
        choice = st.selectbox("Experiment", labels, label_visibility="collapsed")
    e = wb.experiments[labels.index(choice)]
    role = C.current().role(e.number)
    if cal:
        st.caption(f"{e.label} is a **{ROLE_TEXT[role].lower()}** run"
                   + (" — it was used to fit the plant parameters." if role == "calibration" else
                      " — it was not used in the fit." if role == "test" else
                      f" — {C.current().excluded.get(e.number, 'it fails a run check')}."))

    # 4 — inputs
    _step(4, f"Simulation inputs for {e.label}")
    _inputs(e)
    if not all(_ok(x) for x in (e.frequency, e.valve_resistance, e.feed_tds, e.feed_temperature)):
        st.error(f"{e.label} is missing an input (frequency, brine pressure / flow, feed TDS "
                 "or temperature), so it cannot be simulated.")
        return

    r, mr, vr = _solve(e.frequency, e.valve_resistance, e.feed_tds, e.feed_temperature,
                       _cal_key())
    if not r.converged:
        st.info("The solver found no pressure balance inside 0.1–82.7 bar for these "
                "inputs; the values below are at the nearest bound.")
    if r.warnings:
        with st.expander("Model notes at this operating point"):
            for w in r.warnings:
                st.markdown(f"- {w}")

    sim = _sim_values(r, mr)
    lab = X.lab_results(e, area=membrane.p("area"))

    # 5 — comparison
    _step(5, "Lab vs simulation")
    _validity(e, r, mr, lab)
    _comparison(sim, lab)

    # 6 — equations
    _step(6, "How each simulated value was calculated")
    st.caption(f"Every line is the model's own equation with {e.label}'s numbers substituted.")
    _equation_section(_equations(r, mr, vr), lab)
    st.markdown("")
    _full_steps(mr)

    # 7 — limits
    _step(7, "Limits of the simulation")
    _limitations()
