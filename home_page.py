"""Home page — project overview: the plant, the model, its accuracy, the pages, the team."""
from __future__ import annotations

import base64
import os

import streamlit as st

import calib_ui as U
import schematic
from core import calibration as C
from core import validation as V

CSS = """
<style>
.hm-hero { display: flex; align-items: center; gap: 1.6rem; margin: 0.4rem 0 0.6rem; }
.hm-hero img { height: 112px; }
.hm-hero h1 { font-size: 2.3rem; line-height: 1.15; margin: 0; padding: 0; }
.hm-hero p { color: #6B6558; margin: 0.35rem 0 0; font-size: 1.0rem; }
.hm-card { background: #FBF9F4; border: 1px solid #D7D1C4; border-radius: 10px;
           padding: 0.9rem 1rem; min-height: 122px; margin-bottom: 0.4rem; }
.hm-card .t { font-size: 0.72rem; font-weight: 600; letter-spacing: 0.07em;
              text-transform: uppercase; color: #C2703A; }
.hm-card .n { font-size: 1.05rem; font-weight: 600; margin: 0.15rem 0 0.25rem; }
.hm-card .d { font-size: 0.88rem; color: #45413A; line-height: 1.45; }
.hm-team { font-size: 0.95rem; line-height: 1.7; }
.hm-team b { font-size: 0.72rem; letter-spacing: 0.07em; text-transform: uppercase; color: #6B6558; }
</style>
"""

PLANT = [
    ("Pump", "Danfoss APP 11/1500",
     "Positive-displacement high-pressure pump on a VFD. Sets the feed flow."),
    ("Membrane", "Hydranautics SWC4 MAX",
     "One 8-inch spiral-wound seawater element, 40.9 m². Makes the permeate."),
    ("Valve", "1½″ globe valve, brine line",
     "Throttles the brine. Sets the operating pressure and the recovery."),
]

PAGES = [
    ("Full system", "Model", "Full system",
     "Pump, membrane and valve solved together: operating modes, KPIs and performance maps."),
    ("Simulation & Experiments Comparison", "Plant data", "Simulation vs experiments",
     "Calibration and validation of the model against the plant runs."),
    ("Live reading", "Plant data", "Live reading",
     "A phone acts as the plant and sends live readings; the twin analyses them."),
    ("Pump only", "Model", "Pump", "Flow and power at a frequency and outlet pressure."),
    ("Membrane only", "Model", "Membrane", "Permeate flow and quality, IWA 2021 design procedure."),
    ("Valve only", "Model", "Valve", "Back-pressure from the measured valve resistance."),
]

ACC = [("operating_pressure", "Feed pressure"), ("permeate_flow", "Permeate flow"),
       ("permeate_tds", "Permeate salinity"), ("power", "Shaft power")]


def _logo_tag(path: str) -> str:
    if not os.path.exists(path):
        return ""
    data = base64.b64encode(open(path, "rb").read()).decode()
    return f'<img src="data:image/png;base64,{data}" alt="KAU"/>'


def _card(tag: str, name: str, text: str) -> str:
    return (f'<div class="hm-card"><div class="t">{tag}</div><div class="n">{name}</div>'
            f'<div class="d">{text}</div></div>')


def render(team: list[str], supervisor: str, logo: str, go) -> None:
    st.markdown(CSS, unsafe_allow_html=True)
    st.markdown(
        f'<div class="hm-hero">{_logo_tag(logo)}<div>'
        f'<h1>SWRO Digital Twin</h1>'
        f'<p>Seawater reverse-osmosis pilot plant · Water Research Center · '
        f'King Abdulaziz University, Rabigh</p></div></div>', unsafe_allow_html=True)
    st.markdown("A steady-state digital twin of the pilot plant. From the operator settings "
                "(VFD frequency, brine valve) and the feed water, it predicts the pressures, "
                "flows, permeate quality and energy use of the plant.")

    st.markdown(f'<div style="max-width:720px;margin:0.6rem auto 0.4rem;">'
                f'{schematic.system_svg("all")}</div>', unsafe_allow_html=True)

    st.subheader("The plant")
    cols = st.columns(3)
    for col, (tag, name, text) in zip(cols, PLANT):
        col.markdown(_card(tag, name, text), unsafe_allow_html=True)

    st.subheader("Model accuracy")
    res = U.results()
    cal = C.current()
    n_test = sum(r.role == "test" for r in res)
    cols = st.columns(len(ACC))
    for col, (key, label) in zip(cols, ACC):
        m = V.mean_abs_error(res, "test", key)
        col.metric(label, f"{100 - m:.1f} %" if m is not None else "—")
    how = (f"calibrated on {len(cal.calibration_runs)} runs" if cal.calibration_runs
           else "calibration off")
    st.caption(f"Accuracy = 100 − mean difference on the {n_test} test runs, which are not "
               f"used in the calibration ({how}).")

    st.subheader("Pages")
    for i in range(0, len(PAGES), 3):
        cols = st.columns(3)
        for col, (mode, tag, label, text) in zip(cols, PAGES[i:i + 3]):
            with col:
                st.markdown(_card(tag, label, text), unsafe_allow_html=True)
                st.button(f"Go to {label}", key=f"home_{mode}", on_click=go, args=(mode,),
                          width="stretch")

    st.subheader("Team")
    st.markdown('<div class="hm-team"><b>Students</b><br/>' + "<br/>".join(team) +
                f'<br/><br/><b>Supervisor</b><br/>{supervisor}<br/><br/>'
                '<b>Department</b><br/>Department of Mechanical Engineering, '
                'Faculty of Engineering – Rabigh, King Abdulaziz University</div>',
                unsafe_allow_html=True)
