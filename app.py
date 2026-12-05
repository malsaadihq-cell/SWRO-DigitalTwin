"""Digital twin of the Rabigh pilot SWRO plant — interface foundation.

This is the SHELL only: the controls, the KPI slots, the chart slots, and
one clearly-marked seam where the model will plug in. There is no physics
here yet. Every result reads "—" until the pump / membrane / valve models
are connected, one block at a time.

Run:  streamlit run app.py
"""
from __future__ import annotations

import streamlit as st

# ---------------------------------------------------------------------
# What each simulation mode exposes.
#
# This one dict is the backbone of the page: it says, per mode, which
# controls are live, which KPIs are shown, and which charts are drawn.
# Adding or changing a mode is a data edit here, not new UI code.
# ---------------------------------------------------------------------
CONTROLS = {
    "frequency":      dict(label="VFD frequency", unit="Hz",  min=24.0, max=60.0,  default=60.0, step=0.5),
    "outlet_pressure": dict(label="Pump outlet pressure", unit="bar", min=30.0, max=70.0, default=55.0, step=0.5),
    "valve_resistance": dict(label="Brine valve resistance K", unit="bar per (m³/h)²", min=0.05, max=1.00, default=0.231, step=0.001, fmt="%.3f"),
    "feed_pressure":  dict(label="Feed pressure", unit="bar", min=30.0, max=70.0,  default=55.0, step=0.5),
    "valve_dp":       dict(label="Pressure drop across valve", unit="bar", min=1.0, max=80.0, default=54.0, step=1.0),
    "brine_flow":     dict(label="Brine flow to pass", unit="m³/h", min=0.0, max=20.0, default=13.5, step=0.1),
}

KPIS = {
    "recovery":      dict(label="Recovery", unit="%"),
    "flux":          dict(label="Permeate flux", unit="LMH"),
    "rejection":     dict(label="Salt rejection", unit="%"),
    "sec":           dict(label="Specific energy", unit="kWh/m³"),
    "feed_flow":     dict(label="Feed flow", unit="m³/h"),
    "permeate_flow": dict(label="Permeate flow", unit="m³/h"),
    "brine_flow":    dict(label="Brine flow", unit="m³/h"),
    "shaft_power":   dict(label="Shaft power", unit="kW"),
    "valve_flow":    dict(label="Brine flow", unit="m³/h"),
}

# (title, x-axis label, y-axis label)
CHARTS = {
    "flux_vs_p":       ("Permeate flux vs feed pressure", "Feed pressure (bar)", "Flux (LMH)"),
    "sec_vs_rec":      ("Specific energy vs recovery",    "Recovery (%)",        "SEC (kWh/m³)"),
    "rej_vs_p":        ("Salt rejection vs feed pressure", "Feed pressure (bar)", "Salt rejection (%)"),
    "flow_vs_freq":    ("Feed flow vs VFD frequency",     "Frequency (Hz)",      "Feed flow (m³/h)"),
    "power_vs_p":      ("Shaft power vs feed pressure",   "Feed pressure (bar)", "Shaft power (kW)"),
    "brine_vs_k":      ("Back-pressure vs valve resistance", "Valve resistance K", "Back-pressure (bar)"),
}

EXPERIMENTS_MODE = "Simulation & Experiments Comparison"
VALIDATION_MODE = "Validation"

MODES = {
    "Full system": dict(
        controls=["frequency", "valve_resistance"],
        kpis=["recovery", "flux", "rejection", "sec"],
        charts=["flux_vs_p", "sec_vs_rec", "rej_vs_p"],
        note="Both knobs are live. "
             "The model solves the operating point and every KPI.",
    ),
    EXPERIMENTS_MODE: dict(
        controls=[], kpis=[], charts=[],
        note="Load the lab workbook, pick an experiment: its frequency, valve resistance "
             "and feed conditions drive the full plant, and the simulated results are "
             "set beside the measured ones. Three plant parameters are fitted on a "
             "share of the accepted runs and checked on the rest.",
    ),
    VALIDATION_MODE: dict(
        controls=[], kpis=[], charts=[],
        note="Model against lab for every accepted run: calibration and test runs "
             "marked apart, ±10 % band. Same workbook and share slider as the other pages.",
    ),
    "Pump only": dict(
        controls=["frequency", "outlet_pressure"],
        kpis=["feed_flow", "shaft_power"],
        charts=["flow_vs_freq", "power_vs_p"],
        note="Danfoss APP 11/1500. Frequency sets flow; outlet pressure is a "
             "free input here (in the full system it is solved).",
    ),
    "Membrane only": dict(
        controls=["feed_pressure"],
        kpis=["permeate_flow", "flux", "rejection"],
        charts=["flux_vs_p", "rej_vs_p"],
        note="Drive the element with a feed pressure directly; the pump is out of the "
             "loop here. Feed TDS, temperature and flow come from the feed conditions "
             "below. Kw is the catalogue value (new element); salt transport is calibrated.",
    ),
    "Valve only": dict(
        controls=["valve_resistance", "brine_flow"],
        kpis=["valve_flow"],
        charts=["brine_vs_k"],
        note="The valve is a resistance K, measured from its effect (brine pressure ÷ "
             "brine flow²) because the hand-wheel position is not recorded. The model "
             "gives the back-pressure K·Q² (which sets the recovery).",
    ),
    "Architecture": dict(
        controls=[], kpis=[], charts=[],
        note="System overview — how the whole digital twin fits together.",
    ),
    "Flowcharts": dict(
        controls=[], kpis=[], charts=[],
        note="Logic flowcharts of every block: overview, pump, membrane, valve, calibration, full system and comparison.",
    ),
}

# The sidebar shows the working (simulation) blocks and the documentation pages as
# two separate groups with a gap between them.
DOC_MODES = ["Architecture", "Flowcharts"]
SIM_MODES = [m for m in MODES if m not in DOC_MODES]

PLACEHOLDER = "—"


# ---------------------------------------------------------------------
# The model seam. Empty on purpose.
# ---------------------------------------------------------------------
def run_model(mode: str, controls: dict, feed: dict):
    """Where the pump / membrane / valve models will connect.

    Returns None for now, which tells the whole page to render its empty
    state. When we build a block, this returns a result object and the
    KPIs and charts fill themselves in — no other UI code changes.
    """
    return None


# ---------------------------------------------------------------------
# UI pieces
# ---------------------------------------------------------------------
def _slider(key: str) -> float:
    c = CONTROLS[key]
    return st.sidebar.slider(
        f"{c['label']} ({c['unit']})",
        min_value=c["min"], max_value=c["max"],
        value=c["default"], step=c["step"], format=c.get("fmt"),
    )


# controls that set the operating point vs. controls that inject a fault
OPERATING_CONTROLS = ["frequency", "outlet_pressure", "feed_pressure",
                      "valve_resistance", "valve_dp", "brine_flow"]
WHATIF_CONTROLS: list[str] = []


def _pick_sim() -> None:
    """A simulation block was clicked: clear the documentation group."""
    if st.session_state.get("mode_sim"):
        st.session_state["mode_doc"] = None
    elif not st.session_state.get("mode_doc"):
        st.session_state["mode_sim"] = "Full system"   # clicking the active one again


def _pick_doc() -> None:
    """A documentation page was clicked: clear the simulation group."""
    if st.session_state.get("mode_doc"):
        st.session_state["mode_sim"] = None
    else:
        st.session_state["mode_sim"] = "Full system"   # clicking the active one again


def sidebar() -> tuple[str, dict, dict]:
    st.sidebar.header("Controls")
    if "mode_sim" not in st.session_state and "mode_doc" not in st.session_state:
        st.session_state["mode_sim"] = "Full system"
    sim = st.sidebar.segmented_control("Simulation mode", options=SIM_MODES,
                                       key="mode_sim", on_change=_pick_sim)
    st.sidebar.markdown('<div style="height:1.4rem"></div>', unsafe_allow_html=True)
    doc = st.sidebar.segmented_control("Documentation", options=DOC_MODES,
                                       key="mode_doc", on_change=_pick_doc)
    mode = sim or doc or "Full system"
    st.sidebar.caption(MODES[mode]["note"])

    if mode in DOC_MODES or mode in (EXPERIMENTS_MODE, VALIDATION_MODE):
        return mode, {}, {}

    keys = MODES[mode]["controls"]
    controls: dict = {}

    op_keys = [k for k in keys if k in OPERATING_CONTROLS]
    wi_keys = [k for k in keys if k in WHATIF_CONTROLS]

    if op_keys:
        st.sidebar.divider()
        st.sidebar.markdown("**Operating point**")
        for key in op_keys:
            controls[key] = _slider(key)
            if key == "frequency":
                from core import pump as _pump
                st.sidebar.caption(f"≈ {_pump.rpm_from_frequency(controls[key]):.0f} rpm "
                                   f"(rated max {_pump.v('rated_rpm'):.0f})")

    if wi_keys:
        st.sidebar.divider()
        st.sidebar.markdown("**Condition — what-if**")
        for key in wi_keys:
            controls[key] = _slider(key)
        st.sidebar.caption("100% is a healthy pump; lower it to simulate wear "
                           "and watch the operating point drop off the curve.")

    # Feed conditions are membrane / full-system inputs; shown openly, only
    # where they are actually used. (The pump's suction lives with the pump.)
    feed = {}
    if mode in ("Membrane only", "Full system"):
        st.sidebar.divider()
        st.sidebar.markdown("**Feed conditions**")
        # defaults = medians of the plant's own runs (13 runs, two campaigns)
        feed = dict(
            tds=st.sidebar.number_input("Feed TDS (mg/L)", value=37250, step=250),
            temperature=st.sidebar.number_input("Feed temperature (°C)", value=29.0, step=0.5),
            feed_flow=st.sidebar.number_input("Feed flow (m³/h)", value=14.1, step=0.1),
        )
        st.sidebar.caption("Defaults are the medians of the plant's own runs; replace them "
                           "with your on-site readings.")

    return mode, controls, feed


def kpi_row(mode: str, result) -> None:
    keys = MODES[mode]["kpis"]
    cols = st.columns(len(keys))
    for col, key in zip(cols, keys):
        spec = KPIS[key]
        value = PLACEHOLDER
        if result is not None:
            value = result.get(key, PLACEHOLDER)
        col.metric(f"{spec['label']} ({spec['unit']})", value)


def chart_slot(chart_key: str, result) -> None:
    title, xlab, ylab = CHARTS[chart_key]
    with st.container(border=True):
        st.markdown(f"**{title}**")
        if result is None:
            st.caption(f"{ylab}  vs  {xlab}")
            st.markdown(
                "<div style='height:150px;display:flex;align-items:center;"
                "justify-content:center;color:#7b8a8f;'>"
                "No data yet — connect the model to populate this chart."
                "</div>",
                unsafe_allow_html=True,
            )
        else:
            # When a model is connected it hands back plottable data and
            # this branch draws it. Left empty until then.
            st.line_chart(result["charts"][chart_key])


def charts_section(mode: str, result) -> None:
    chart_keys = MODES[mode]["charts"]
    cols = st.columns(len(chart_keys))
    for col, ckey in zip(cols, chart_keys):
        with col:
            chart_slot(ckey, result)


# ---------------------------------------------------------------------
# Page
# ---------------------------------------------------------------------
def main() -> None:
    st.set_page_config(
        page_title="SWRO Digital Twin — Rabigh Pilot",
        page_icon="💧",
        layout="wide",
    )

    st.title("SWRO Digital Twin — Rabigh Pilot Plant")
    st.caption("Phase 1 · steady-state model of the pilot single-element "
               "seawater RO skid · King Abdulaziz University — Water Research "
               "Center, Rabigh.")

    # Plant calibration (pump leakage, membrane salt transport): fitted to the loaded
    # workbook at the chosen share, else the stored default. The workbook and the
    # share slider are kept in the session (calib_ui), so every page agrees.
    import calib_ui
    calib_ui.refresh()

    mode, controls, feed = sidebar()

    # Architecture overview is its own page (no plant schematic needed).
    if mode == "Architecture":
        import architecture_page
        architecture_page.render()
        return
    if mode == "Flowcharts":
        import flowcharts_page
        flowcharts_page.render()
        return

    # Whole-plant schematic, with the current block highlighted.
    import schematic
    st.markdown(
        f'<div style="max-width:720px;margin:0.25rem auto 0.5rem;">'
        f'{schematic.system_svg(schematic.MODE_TO_BLOCK.get(mode, "all"))}'
        f'</div>',
        unsafe_allow_html=True,
    )

    # Built blocks get their own rich, fully-sourced page.
    if mode == "Pump only":
        import pump_page
        pump_page.render(controls, feed)
        return
    if mode == "Membrane only":
        import membrane_page
        membrane_page.render(controls, feed)
        return
    if mode == "Valve only":
        import valve_page
        valve_page.render(controls, feed)
        return
    if mode == "Full system":
        import system_page
        system_page.render(controls, feed)
        return
    if mode == VALIDATION_MODE:
        import validation_page
        validation_page.render(controls, feed)
        return
    if mode == EXPERIMENTS_MODE:
        import experiments_page
        experiments_page.render(controls, feed)
        return

    # Unbuilt blocks still show the interface foundation (empty state).
    st.info(
        "Interface foundation. The controls on the left are live; the KPIs "
        "and charts fill in once this block's model is connected. The pump and "
        "membrane blocks are done — try those modes."
    )
    st.subheader("Key performance indicators")
    kpi_row(mode, None)

    st.subheader("Performance maps")
    charts_section(mode, None)


if __name__ == "__main__":
    main()
