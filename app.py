"""Digital twin of the Rabigh pilot SWRO plant — app shell.

Sidebar (logo, navigation, the controls of the current page, plant
calibration, team) and the page router. Each block has its own page module.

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
LIVE_MODE = "Live reading"
HOME_MODE = "Home"

MODES = {
    HOME_MODE: dict(
        controls=[], kpis=[], charts=[],
        note="Project overview.",
    ),
    "Full system": dict(
        controls=["frequency", "valve_resistance"],
        kpis=["recovery", "flux", "rejection", "sec"],
        charts=["flux_vs_p", "sec_vs_rec", "rej_vs_p"],
        note="Set the frequency and the valve; the model solves the operating point.",
    ),
    EXPERIMENTS_MODE: dict(
        controls=[], kpis=[], charts=[],
        note="Model against the lab runs: calibration, validation and one run in detail.",
    ),
    LIVE_MODE: dict(
        controls=[], kpis=[], charts=[],
        note="A phone acts as the plant and sends live readings; the twin analyses them.",
    ),
    "Pump only": dict(
        controls=["frequency", "outlet_pressure"],
        kpis=["feed_flow", "shaft_power"],
        charts=["flow_vs_freq", "power_vs_p"],
        note="Danfoss APP 11/1500: flow and power at a frequency and outlet pressure.",
    ),
    "Membrane only": dict(
        controls=["feed_pressure"],
        kpis=["permeate_flow", "flux", "rejection"],
        charts=["flux_vs_p", "rej_vs_p"],
        note="Hydranautics SWC4 MAX: permeate flow and quality at a feed pressure.",
    ),
    "Valve only": dict(
        controls=["valve_resistance", "brine_flow"],
        kpis=["valve_flow"],
        charts=["brine_vs_k"],
        note="Brine globe valve: back-pressure K·Q² from the measured resistance K.",
    ),
    "Architecture": dict(
        controls=[], kpis=[], charts=[],
        note="How the digital twin fits together.",
    ),
    "Flowcharts": dict(
        controls=[], kpis=[], charts=[],
        note="Calculation flowchart of every block.",
    ),
}

# The sidebar shows the working (simulation) blocks and the documentation pages as
# two separate groups with a gap between them.
DOC_MODES = ["Architecture", "Flowcharts"]
SIM_MODES = [m for m in MODES if m not in DOC_MODES and m != HOME_MODE]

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


# Navigation: (group, [modes]); labels shown in the sidebar
NAV = [
    (None, [HOME_MODE]),
    ("Model", ["Full system", "Pump only", "Membrane only", "Valve only"]),
    ("Plant data", [EXPERIMENTS_MODE, LIVE_MODE]),
    ("Documentation", ["Architecture", "Flowcharts"]),
]
NAV_LABEL = {
    HOME_MODE: "Home",
    "Full system": "Full system", "Pump only": "Pump", "Membrane only": "Membrane",
    "Valve only": "Valve", EXPERIMENTS_MODE: "Simulation vs experiments",
    LIVE_MODE: "Live reading", "Architecture": "Architecture", "Flowcharts": "Flowcharts",
}
TEAM = ["Ali Saeed Alzahrani", "Abdulrahman Ahmed Alsharif", "Mohnd Ali Alsaadi",
        "Anas Alhazmi"]
SUPERVISOR = "Prof. Dr. Mohamed Rady"
LOGO = "assets/kau_logo.png"

SIDEBAR_CSS = """
<style>
section[data-testid="stSidebar"] [data-testid="stSidebarUserContent"] {padding-top: 0;}
section[data-testid="stSidebar"] .stButton { margin-bottom: -0.55rem; }
section[data-testid="stSidebar"] .stButton button {
    justify-content: flex-start; border: none; box-shadow: none;
    padding: 0.28rem 0.7rem; min-height: 2.1rem; border-radius: 6px;
}
section[data-testid="stSidebar"] .stButton button > div { justify-content: flex-start; width: 100%; }
section[data-testid="stSidebar"] .stButton button p { font-size: 0.93rem; text-align: left; width: 100%; }
section[data-testid="stSidebar"] [data-testid="stSidebarHeader"] { height: 1.2rem; min-height: 0; padding: 0.4rem 1rem 0; }
section[data-testid="stSidebar"] [data-testid="stBaseButton-secondary"] { background: transparent; }
section[data-testid="stSidebar"] [data-testid="stBaseButton-secondary"]:hover {
    background: rgba(40, 90, 122, 0.10); color: #201E1A; }
.sb-group { font-size: 0.72rem; font-weight: 600; letter-spacing: 0.07em; text-transform: uppercase;
    color: #6B6558; margin: 1.0rem 0 0.35rem 0.1rem; }
.sb-title { text-align: center; line-height: 1.25; margin: 0.2rem 0 0.2rem; }
.sb-title b { font-size: 1.08rem; }
.sb-title span { font-size: 0.8rem; color: #6B6558; }
.sb-team { font-size: 0.8rem; line-height: 1.5; color: #45413A; }
.sb-team b { font-size: 0.72rem; letter-spacing: 0.07em; text-transform: uppercase; color: #6B6558; }
</style>
"""


def _group(title: str) -> None:
    st.sidebar.markdown(f'<div class="sb-group">{title}</div>', unsafe_allow_html=True)


def _go(mode: str) -> None:
    st.session_state["mode"] = mode


def _brand() -> None:
    sb = st.sidebar
    sb.markdown(SIDEBAR_CSS, unsafe_allow_html=True)
    import os
    if os.path.exists(LOGO):
        _, mid, _ = sb.columns([1, 1.3, 1])
        mid.image(LOGO, width="stretch")
    sb.markdown('<div class="sb-title"><b>SWRO Digital Twin</b><br/>'
                '<span>Rabigh pilot plant · King Abdulaziz University</span></div>',
                unsafe_allow_html=True)


def _nav() -> str:
    mode = st.session_state.setdefault("mode", HOME_MODE)
    if mode not in MODES:
        mode = st.session_state["mode"] = HOME_MODE
    for group, items in NAV:
        if group:
            _group(group)
        for m in items:
            st.sidebar.button(NAV_LABEL[m], key=f"nav_{m}", on_click=_go, args=(m,),
                              type="primary" if m == mode else "secondary",
                              width="stretch")
    return st.session_state["mode"]


def _team() -> None:
    st.sidebar.divider()
    names = "<br/>".join(TEAM)
    st.sidebar.markdown(f'<div class="sb-team"><b>Team</b><br/>{names}<br/><br/>'
                        f'<b>Supervisor</b><br/>{SUPERVISOR}</div>', unsafe_allow_html=True)


def sidebar() -> tuple[str, dict, dict]:
    _brand()
    mode = _nav()
    if mode != HOME_MODE:
        st.sidebar.caption(MODES[mode]["note"])
    mode_, controls, feed = _controls(mode)
    _team()
    return mode_, controls, feed


def _controls(mode: str) -> tuple[str, dict, dict]:
    if mode in DOC_MODES or mode in (LIVE_MODE, HOME_MODE):
        return mode, {}, {}
    if mode == EXPERIMENTS_MODE:
        import calib_ui
        calib_ui.sidebar_controls(uploader=False)
        return mode, {}, {}

    if mode in ("Pump only", "Membrane only", "Valve only"):
        import calib_ui
        calib_ui.off_note_sidebar()

    keys = MODES[mode]["controls"]
    controls: dict = {}

    op_keys = [k for k in keys if k in OPERATING_CONTROLS]
    wi_keys = [k for k in keys if k in WHATIF_CONTROLS]

    if op_keys:
        _group("Operating point")
        for key in op_keys:
            controls[key] = _slider(key)
            if key == "frequency":
                from core import pump as _pump
                st.sidebar.caption(f"≈ {_pump.rpm_from_frequency(controls[key]):.0f} rpm "
                                   f"(rated max {_pump.v('rated_rpm'):.0f})")

    if wi_keys:
        _group("Condition — what-if")
        for key in wi_keys:
            controls[key] = _slider(key)
        st.sidebar.caption("100% is a healthy pump; lower it to simulate wear "
                           "and watch the operating point drop off the curve.")

    # Feed conditions are membrane / full-system inputs; shown openly, only
    # where they are actually used. (The pump's suction lives with the pump.)
    feed = {}
    if mode in ("Membrane only", "Full system"):
        _group("Feed conditions")
        # defaults = medians of the plant's own runs (13 runs, two campaigns)
        feed = dict(
            tds=st.sidebar.number_input("Feed TDS (mg/L)", value=37250, step=250),
            temperature=st.sidebar.number_input("Feed temperature (°C)", value=29.0, step=0.5),
        )
        if mode == "Membrane only":
            feed["feed_flow"] = st.sidebar.number_input("Feed flow (m³/h)", value=14.1, step=0.1)
        else:
            feed["feed_flow"] = 14.1
    if mode == "Full system":
        import calib_ui
        calib_ui.sidebar_controls()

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
    phone = st.query_params.get("device") == "phone"
    st.set_page_config(
        page_title="SWRO Digital Twin — Rabigh Pilot",
        page_icon=LOGO,
        layout="centered" if phone else "wide",
        initial_sidebar_state="collapsed" if phone else "auto",
    )


    # Plant calibration (pump leakage, membrane salt transport): fitted to the loaded
    # workbook at the chosen share, else the stored default. The workbook and the
    # share slider are kept in the session (calib_ui), so every page agrees.
    import calib_ui
    calib_ui.refresh()

    # A phone opened with ?device=phone acts as the plant for the Live reading block.
    if phone:
        import live_page
        live_page.render_phone(st.query_params.get("ch", ""))
        return

    mode, controls, feed = sidebar()

    if mode != HOME_MODE:
        st.title("SWRO Digital Twin — Rabigh Pilot Plant")
        st.caption("Steady-state model of the single-element seawater RO pilot plant · "
                   "King Abdulaziz University, Rabigh · Water Research Center")

    if mode == HOME_MODE:
        import home_page
        home_page.render(TEAM, SUPERVISOR, LOGO, _go)
        return

    # Architecture overview is its own page (no plant schematic needed).
    if mode == "Architecture":
        import architecture_page
        architecture_page.render()
        return
    if mode == "Flowcharts":
        import flowcharts_page
        flowcharts_page.render()
        return
    if mode == LIVE_MODE:
        import live_page
        live_page.render()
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
