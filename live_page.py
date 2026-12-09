"""Live reading — the plant (here a phone) sends readings, the twin analyses them.

Two views of one page:

    app screen   (Live reading in the sidebar)  — pairs with a sender by a channel
                 code, shows the live readings, KPIs, measured vs predicted,
                 alerts and trends, and sends setpoints back.
    phone        (?device=phone&ch=CODE)        — acts as the plant: a virtual
                 plant that sends one reading per second, or readings typed in
                 by hand; receives and applies the setpoints.

Readings and setpoints pass through the store of core/live.py. The edge
service at the skid (edge/edge_service.py) writes to the same store.
"""
from __future__ import annotations

import time
from urllib.parse import urlsplit

import altair as alt
import pandas as pd
import streamlit as st

import calib_ui as U
import charts as CH
from core import live as L
from core import modes as M

CSS = """
<style>
.lv-badge { display:inline-block; padding: 0.15rem 0.6rem; border-radius: 999px;
            font-size: 0.8rem; font-weight: 600; }
.lv-on  { background: #DCEFE6; color: #1E6B4A; }
.lv-off { background: #EEE6D8; color: #7A5A2A; }
.lv-tag { font-size: 0.7rem; font-weight: 600; letter-spacing: 0.06em; color: #C2703A; }
</style>
"""
LEVEL = {"ok": st.success, "warn": st.warning, "alarm": st.error}


# ---------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------
def _phone_url(ch: str) -> str:
    try:
        u = urlsplit(st.context.url)
        base = f"{u.scheme}://{u.netloc}{u.path or '/'}"
    except Exception:
        base = ""
    return f"{base}?device=phone&ch={ch}"


def _qr_svg(text: str) -> str | None:
    try:
        import segno
    except ImportError:
        return None
    return segno.make(text, error="m").svg_inline(scale=5, dark="#201E1A", light="#FBF9F4")


def _fmt(x, nd=2):
    return "—" if x is None else f"{x:.{nd}f}"


# ---------------------------------------------------------------------
# app screen
# ---------------------------------------------------------------------
def render() -> None:
    st.markdown(CSS, unsafe_allow_html=True)
    st.header("Live reading")
    st.caption("Plant readings as they arrive, analysed by the digital twin. In this "
               "simulation a phone acts as the plant and sends the instrument readings "
               "(PT-101, FT-101, AT-101, PT-201, FT-201, AT-201, FT-301, AIT-301, pump drive).")

    if "live_ch" not in st.session_state:
        st.session_state["live_ch"] = L.new_channel()
    ch = st.session_state["live_ch"]
    url = _phone_url(ch)

    with st.container(border=True):
        a, b = st.columns([1, 2.2])
        with a:
            svg = _qr_svg(url)
            if svg:
                st.markdown(f'<div style="text-align:center">{svg}</div>', unsafe_allow_html=True)
        with b:
            st.markdown(f"**Connect a phone** · channel **{ch}**")
            st.markdown("1. Scan the code with the phone camera (or open the link).\n"
                        "2. On the phone press **Send readings**.\n"
                        "3. The readings appear below every second; setpoints go back to the phone.")
            st.code(url, language=None)
            c1, c2 = st.columns(2)
            if c1.button("New channel", width="stretch"):
                st.session_state["live_ch"] = L.new_channel()
                st.rerun()
            if c2.button("Clear readings", width="stretch"):
                L.clear(ch)
                st.session_state.pop("live_pred", None)

    _live(ch)
    st.divider()
    _setpoints(ch)
    with st.expander("Data path"):
        st.markdown(
            "- **Sender** — the edge service at the skid polls the instruments every 1 s "
            "(Modbus RTU) and writes the readings to the store. In this simulation the phone "
            "is the sender.\n"
            "- **Store** — readings and setpoints, per channel (core/live.py).\n"
            "- **Digital twin** — reads the latest readings, computes the KPIs, solves the "
            "model at the same frequency, valve resistance and feed water, compares, and "
            "raises alerts.\n"
            "- **Setpoints** — the twin's pump frequency and valve resistance go back to the "
            "sender, which checks the limits before applying them.\n"
            "- The app never writes to the plant directly; every write passes through the "
            "sender.")


@st.fragment(run_every=1.0)
def _live(ch: str) -> None:
    rds = L.readings(ch, 120)
    if not rds:
        st.markdown('<span class="lv-badge lv-off">Waiting for readings</span>',
                    unsafe_allow_html=True)
        st.info("No readings on this channel yet. Connect the phone and press "
                "**Send readings**.")
        return
    last = rds[-1]
    age = time.time() - last["ts"]
    live = age < 5
    badge = (f'<span class="lv-badge lv-on">● Live</span>' if live else
             f'<span class="lv-badge lv-off">Last reading {age:.0f} s ago</span>')
    st.markdown(f"{badge} &nbsp; {len(rds)} readings · source: {last['src']}",
                unsafe_allow_html=True)

    # live readings
    st.subheader("Live readings")
    cols = st.columns(4)
    for i, (tag, key, label, unit) in enumerate(L.TAGS):
        with cols[i % 4]:
            st.markdown(f'<div class="lv-tag">{tag}</div>', unsafe_allow_html=True)
            nd = 3 if unit == "m³/h" else 1 if unit in ("µS/cm",) else 2
            st.metric(f"{label} ({unit})", _fmt(last.get(key), nd))

    avg = L.average(rds, 10)
    d = L.derived(avg)
    st.subheader("Live KPIs")
    k = st.columns(4)
    k[0].metric("Recovery (%)", f"{d['recovery']:.1f}")
    k[1].metric("Permeate flux (LMH)", f"{d['flux']:.1f}")
    k[2].metric("Salt rejection (%)", f"{d['rejection']:.2f}")
    k[3].metric("Specific energy (kWh/m³)", f"{d['sec']:.1f}" if d["qp_ok"] else "—")
    st.caption(f"Mean of the last {min(10, len(rds))} readings. Valve resistance from the "
               f"readings: K = PT-201 / FT-201² = {d['valve_k']:.3f} bar/(m³/h)².")

    # measured vs predicted
    st.subheader("Measured vs predicted")
    r = L.predict(avg)
    pred = L.predicted_values(r)
    band = L.bands(U.results())
    rows = L.compare(avg, pred, band)
    df = pd.DataFrame([{
        "Output": x["label"], "Unit": x["unit"], "Measured": round(x["measured"], 3),
        "Model": round(x["predicted"], 3), "Difference (%)": round(x["dev"], 1),
        "Alert band (± %)": round(x["band"], 0),
        "State": "✓ OK" if x["state"] == "ok" else "⚠ Alert"} for x in rows])
    st.dataframe(df, hide_index=True, width="stretch")
    st.caption("Model solved at the measured frequency, valve resistance, feed salinity and "
               "temperature. Alert band = twice the largest difference on the validation "
               "test runs (at least 5 %).")
    for level, msg in L.diagnose(rows, avg):
        LEVEL[level](msg)

    # trends
    cache = st.session_state.setdefault("live_pred", {})
    pts = []
    for x in rds:
        if x["id"] not in cache:
            try:
                cache[x["id"]] = L.predicted_values(L.predict(x))
            except Exception:
                cache[x["id"]] = None
        p = cache[x["id"]]
        if p is None:
            continue
        t = pd.to_datetime(x["ts"], unit="s")
        pts += [dict(t=t, q="Permeate flow (m³/h)", s="Measured", v=x["q_perm"]),
                dict(t=t, q="Permeate flow (m³/h)", s="Model", v=p["q_perm"]),
                dict(t=t, q="Feed pressure (bar)", s="Measured", v=x["p_feed"]),
                dict(t=t, q="Feed pressure (bar)", s="Model", v=p["p_feed"])]
    if len(cache) > 600:
        for key in sorted(cache)[:-300]:
            cache.pop(key, None)
    if pts:
        st.subheader("Trends")
        tdf = pd.DataFrame(pts)
        cols = st.columns(2)
        for col, q in zip(cols, ["Feed pressure (bar)", "Permeate flow (m³/h)"]):
            ch_ = alt.Chart(tdf[tdf.q == q]).mark_line(strokeWidth=2).encode(
                x=alt.X("t:T", title=None, axis=alt.Axis(format="%H:%M:%S")),
                y=alt.Y("v:Q", title=q, scale=alt.Scale(zero=False)),
                color=alt.Color("s:N", title=None,
                                scale=alt.Scale(domain=["Measured", "Model"],
                                                range=[CH.LINE, "#C2703A"]),
                                legend=alt.Legend(orient="top")),
                strokeDash=alt.StrokeDash("s:N", legend=None,
                                          scale=alt.Scale(domain=["Measured", "Model"],
                                                          range=[[1, 0], [5, 3]])))
            col.altair_chart(CH.style(ch_, q, height=240), width="stretch")

    # setpoint status
    sps = L.setpoints(ch, 3)
    if sps:
        s = sps[0]
        state = ("applied" if s["applied"] else "waiting on the plant")
        st.caption(f"Last setpoint: {s['mode']} — {s['hz']:.1f} Hz, K = {s['valve_k']:.3f} "
                   f"({state}).")


def _setpoints(ch: str) -> None:
    st.subheader("Setpoints to the plant")
    rds = L.readings(ch, 10)
    avg = L.average(rds, 10) if rds else None
    tds = avg["ec_feed"] * 1000 * L.K_FEED if avg else 37250.0
    T = avg["t_feed"] if avg else 29.0
    a, b = st.columns([1, 1])
    with a:
        mode = st.selectbox("Twin mode", [m for m in M.MODE_NAMES if m != "Manual"],
                            key="live_mode")
        target = 10.0
        if mode == "Target":
            target = st.slider("Target recovery (%)", 4.0, 14.0, 10.0, 0.5, key="live_target")
        st.caption(M.GOALS[mode])
    sp = L.setpoint_for(mode, tds, T, target)
    with b:
        c = st.columns(2)
        c[0].metric("Pump frequency (Hz)", f"{sp['hz']:.1f}")
        c[1].metric("Valve resistance K", f"{sp['valve_k']:.3f}")
        c = st.columns(2)
        c[0].metric("Predicted pressure (bar)", f"{sp['p_feed']:.1f}")
        c[1].metric("Predicted recovery (%)", f"{sp['recovery']:.1f}")
    st.caption(f"For the measured feed water: {tds:,.0f} mg/L, {T:.1f} °C."
               + (f" {sp['note']}" if sp["note"] else ""))
    if st.button("Send setpoints to the plant", type="primary", disabled=not sp["ok"]):
        L.send_setpoint(ch, sp)
        st.toast("Setpoints sent.")


# ---------------------------------------------------------------------
# phone (the plant)
# ---------------------------------------------------------------------
def _apply(sp: dict) -> None:
    st.session_state["ph_hz"] = float(sp["hz"])
    st.session_state["ph_k"] = float(min(max(sp["valve_k"], 0.10), 1.00))
    L.mark_applied(sp["id"])


def render_phone(ch: str) -> None:
    st.markdown(CSS, unsafe_allow_html=True)
    st.markdown("### SWRO pilot plant — sender")
    st.caption(f"Channel **{ch}** · this phone acts as the plant and sends its readings to "
               "the digital twin.")
    if not ch:
        st.error("No channel in the link. Open the link shown on the Live reading page.")
        return

    for k, v in (("ph_hz", 48.0), ("ph_k", 0.53), ("ph_tds", 37250), ("ph_t", 29.0),
                 ("ph_foul", 0), ("ph_wear", 0), ("ph_salt", 0), ("ph_noise", 1.0)):
        st.session_state.setdefault(k, v)
    st.toggle("Send readings (every 1 s)", key="ph_run")
    tab_v, tab_m = st.tabs(["Virtual plant", "Manual readings"])
    with tab_v:
        st.slider("Pump drive frequency (Hz)", 40.0, 60.0, step=0.5, key="ph_hz")
        st.slider("Brine valve resistance K", 0.10, 1.00, step=0.01, key="ph_k")
        c = st.columns(2)
        c[0].number_input("Feed TDS (mg/L)", step=250, key="ph_tds")
        c[1].number_input("Feed temperature (°C)", step=0.5, key="ph_t")
        with st.expander("Plant condition (what the twin should detect)"):
            st.slider("Membrane fouling — permeability loss (%)", 0, 60, key="ph_foul")
            st.slider("Pump wear — extra internal leakage (%)", 0, 500, step=25, key="ph_wear")
            st.slider("Salt passage increase (%)", 0, 200, step=10, key="ph_salt")
            st.slider("Instrument noise (%)", 0.0, 3.0, step=0.5, key="ph_noise")
    with tab_m:
        st.caption("Type the readings from the plant instruments and send them once.")
        if "ph_base" not in st.session_state:
            st.session_state["ph_base"] = L.virtual_reading(
                L.PlantState(noise_pct=0.0), None)
        base = st.session_state["ph_base"]
        vals = {}
        cols = st.columns(2)
        for i, (tag, key, label, unit) in enumerate(L.TAGS):
            vals[key] = cols[i % 2].number_input(f"{tag} {label} ({unit})",
                                                 value=float(base[key]), key=f"ph_m_{key}",
                                                 format="%.3f")
        if st.button("Send this reading", type="primary", width="stretch"):
            L.send_reading(ch, vals, src="phone (manual)")
            st.toast("Reading sent.")
    _phone_loop(ch)


def _state() -> L.PlantState:
    g = st.session_state.get
    return L.PlantState(hz=g("ph_hz", 48.0), valve_k=g("ph_k", 0.53),
                        feed_tds=float(g("ph_tds", 37250)), temperature=float(g("ph_t", 29.0)),
                        noise_pct=g("ph_noise", 1.0), fouling_pct=g("ph_foul", 0),
                        pump_wear_pct=g("ph_wear", 0), salt_passage_pct=g("ph_salt", 0))


@st.fragment(run_every=1.0)
def _phone_loop(ch: str) -> None:
    if st.session_state.pop("ph_rerun", False):
        st.rerun()
    sps = [s for s in L.setpoints(ch, 3) if not s["applied"]]
    if sps:
        sp = sps[0]
        ok, why = L.check_setpoint(sp)
        with st.container(border=True):
            st.markdown(f"**Setpoint from the twin** — {sp['mode']}: {sp['hz']:.1f} Hz, "
                        f"K = {sp['valve_k']:.3f}")
            st.caption(f"Limit check: {why}.")

            def _go(sp=sp):
                _apply(sp)
                st.session_state["ph_rerun"] = True
            st.button("Apply setpoint", on_click=_go, disabled=not ok, type="primary",
                      width="stretch", key=f"ph_apply_{sp['id']}")

    if st.session_state.get("ph_run"):
        rd = L.virtual_reading(_state())
        L.send_reading(ch, rd, src="phone (virtual plant)")
        st.markdown('<span class="lv-badge lv-on">● Sending</span>', unsafe_allow_html=True)
        st.dataframe(pd.DataFrame([{"Tag": t, "Reading": label, "Value": rd[k], "Unit": u}
                                   for t, k, label, u in L.TAGS]),
                     hide_index=True, width="stretch")
    else:
        st.markdown('<span class="lv-badge lv-off">Paused</span>', unsafe_allow_html=True)
