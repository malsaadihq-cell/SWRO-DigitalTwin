"""Calibration & validation — shared Streamlit pieces.

One workbook and one calibration for the whole app. The workbook can be
loaded on the Full system, Experiments comparison or Validation page; it is
kept in the session, so every page uses the same calibration.

    refresh()            app.py, every rerun: fit the workbook at the chosen share
    workbook_input(key)  uploader (or the name of the workbook already loaded)
    share_slider(key)    share of the accepted runs used for calibration
    cards(cal)           the three fitted values
    split_line(cal)      "5 calibration · 3 test · 5 rejected"
    accuracy_table(res)  mean |error| per output, calibration vs test runs
    run_table(res, cal)  every run: role, reason, error per output
    parity_grid(res)     model against lab, one small chart per output
"""
from __future__ import annotations

import altair as alt
import pandas as pd
import streamlit as st

import charts as CH
from core import calibration as C
from core import experiments as X
from core import membrane
from core import validation as V

TEST = "#2A9D8F"          # test runs (calibration runs use CH.LINE)
REJECTED = "#9A9A9A"
ROLE_TEXT = {"calibration": "Calibration", "test": "Test", "excluded": "Rejected"}
SHARE_MIN, SHARE_MAX, SHARE_STEP = 20, 90, 5
BAND = 10.0               # ± % band on the parity charts


# ---------------------------------------------------------------------------
# cached work
# ---------------------------------------------------------------------------
@st.cache_data(show_spinner=False)
def _parse(data: bytes):
    return X.load_workbook(data)


@st.cache_data(show_spinner=False)
def _fit(data: bytes, share: float):
    return C.fit(X.load_workbook(data), share)


@st.cache_data(show_spinner="Solving every run…")
def _compare(data: bytes, share: float):
    wb = X.load_workbook(data)
    return V.compare(wb, C.fit(wb, share))


# ---------------------------------------------------------------------------
# state
# ---------------------------------------------------------------------------
def share() -> float:
    return st.session_state.get("cal_share_v", round(C.DEFAULT_SHARE * 100)) / 100.0


def data() -> bytes | None:
    return st.session_state.get("wb_bytes")


def refresh() -> None:
    """Fit the loaded workbook at the chosen share and make it the model's calibration."""
    d = data()
    cal, err = None, ""
    if d:
        try:
            cal = _fit(d, share())
        except C.CalibrationError as e:
            err = str(e)
        except Exception as e:          # unreadable workbook
            err = f"{type(e).__name__}: {e}"
    st.session_state["calibration"] = cal
    st.session_state["cal_error"] = err
    C.use(cal)


def results():
    """Model against every run, or None when no workbook is loaded / fit failed."""
    d = data()
    if not d or st.session_state.get("calibration") is None:
        return None
    return _compare(d, share())


# ---------------------------------------------------------------------------
# inputs
# ---------------------------------------------------------------------------
def workbook_input(key: str) -> bool:
    """Uploader, or the loaded workbook's name. True when a workbook is loaded."""
    d = data()
    if d:
        wb = _parse(d)
        c1, c2 = st.columns([5, 1])
        c1.caption(f"Workbook: **{st.session_state.get('wb_name', 'workbook')}** — "
                   f"{wb.count} experiments on sheet “{wb.sheet}”.")
        if c2.button("Remove", key=f"{key}_rm", help="Go back to the stored calibration"):
            for k in ("wb_bytes", "wb_name"):
                st.session_state.pop(k, None)
            refresh()
            st.rerun()
        return True
    up = st.file_uploader("Experiment workbook (.xlsx)", type=["xlsx", "xlsm"], key=key,
                          label_visibility="collapsed")
    if up is None:
        return False
    try:
        _parse(up.getvalue())
    except X.WorkbookError as err:
        st.error(f"The workbook could not be read: {err}")
        return False
    except Exception as err:
        st.error(f"The file could not be opened as a workbook ({type(err).__name__}: {err}).")
        return False
    st.session_state["wb_bytes"] = up.getvalue()
    st.session_state["wb_name"] = up.name
    refresh()
    st.rerun()


def share_slider(key: str) -> None:
    """Share of the accepted runs used for calibration; the same value on every page."""
    if key not in st.session_state:
        st.session_state[key] = round(share() * 100)

    def _sync():
        st.session_state["cal_share_v"] = st.session_state[key]

    st.slider("Share of accepted runs used for calibration (%)", SHARE_MIN, SHARE_MAX,
              step=SHARE_STEP, key=key, on_change=_sync, disabled=data() is None,
              help="The rest of the accepted runs are kept for testing. At least 2 runs "
                   "calibrate and at least 1 tests. 60 Hz runs are taken first, spread "
                   "evenly across the feed-pressure range.")


# ---------------------------------------------------------------------------
# outputs
# ---------------------------------------------------------------------------
def split_line(cal: C.Calibration) -> str:
    acc = len(cal.calibration_runs) + len(cal.test_runs)
    nums = lambda xs: ", ".join(str(n) for n in xs) or "—"
    return (f"**{len(cal.calibration_runs)} calibration** (Exp {nums(cal.calibration_runs)}) · "
            f"**{len(cal.test_runs)} test** (Exp {nums(cal.test_runs)}) · "
            f"**{len(cal.excluded)} rejected** (Exp {nums(sorted(cal.excluded))}) — "
            f"{acc} of {acc + len(cal.excluded)} runs passed the checks.")


def status() -> None:
    """One line: which calibration the model is using."""
    cal = C.current()
    err = st.session_state.get("cal_error")
    if err:
        st.warning(f"The loaded workbook could not be calibrated ({err}). "
                   "The model uses the stored calibration.")
    if data() is None or st.session_state.get("calibration") is None:
        st.caption(f"Model uses the **stored calibration** — {cal.source}. "
                   "Load the workbook to recalibrate and to change the share.")
    else:
        st.markdown(split_line(cal))


def cards(cal: C.Calibration) -> None:
    a, b, c = st.columns(3)
    a.metric("Pump leakage c (m³/h per bar)", f"{cal.leak_coeff:.4f}",
             help="Q = D·n − c·p. Leakage at 60 bar = "
                  f"{cal.leak_coeff * 60:.2f} m³/h.")
    b.metric("Salt reflection σ (–)", f"{cal.sigma:.5f}",
             help="Cp = Cfc·[(1 − σ) + Ks(T)/J] (Spiegler–Kedem with IWA 2021 Step 6).")
    c.metric("Plant Ks,25 (L/m²·h)", f"{cal.ks25:.4f}",
             help=f"Catalogue Ks,25 = {membrane.KS25:.4f} L/m²·h.")


def checks_text() -> str:
    return ("Automatic rejection (measurements only, no model): "
            "a. measured feed flow Qp + Qb ≤ pump geometric flow D·n; "
            f"b. measured net driving pressure (Pf + Pb)/2 − Δπ ≥ {C.MIN_NDP:.0f} bar.")


def fit_explainer(cal: C.Calibration) -> None:
    w = C.worked(cal)
    with st.expander("How the runs are chosen and the three values fitted"):
        st.markdown(f"**1. Rejection.** {checks_text()}")
        st.markdown("**2. Split.** k = round(share × accepted runs), at least 2, at most "
                    "N − 1. 60 Hz runs (normal operation) are taken first, so the test runs "
                    "are at another frequency where possible; inside each group the runs are "
                    "picked evenly across the feed-pressure range, lowest and highest "
                    "included. The same share always gives the same split.")
        st.markdown("**3. Fit.** Leakage: least squares through the origin on D·n − Qf "
                    "against feed pressure:")
        st.latex(w["leak"])
        st.markdown("Salt transport: linear least squares of Cp/Cfc on 1.03^(T−25)/J:")
        st.latex(w["salt"])


def accuracy_table(res: list[V.RunResult]) -> None:
    rows = []
    for key, label, unit in V.OUTPUTS:
        row = {"Output": label + (" (not calibrated)" if key in V.NOT_CALIBRATED else "")}
        for role, name in (("calibration", "Calibration runs"), ("test", "Test runs")):
            m, x = V.mean_abs_error(res, role, key), V.max_abs_error(res, role, key)
            row[f"{name} — mean |error|"] = f"{m:.1f} %" if m is not None else "—"
            row[f"{name} — max |error|"] = f"{x:.1f} %" if x is not None else "—"
        rows.append(row)
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    st.caption("Error = 100 · (model − lab) / |lab|. The test runs were not used in the fit, "
               "so their error is the honest measure of the model.")


def run_table(res: list[V.RunResult], cal: C.Calibration) -> None:
    by_num = {r.number: r for r in res}
    rows = []
    for rf in cal.runs:
        r = by_num.get(rf.number)
        row = {"Run": f"Exp {rf.number}", "Hz": f"{rf.frequency:.0f}",
               "Feed (bar)": f"{rf.pressure:.1f}" if rf.pressure else "—",
               "Role": ROLE_TEXT[rf.role], "Reason": rf.reason}
        for key, label, _ in V.OUTPUTS:
            e = r.error(key) if r else None
            row[label] = f"{e:+.1f} %" if e is not None else "—"
        rows.append(row)
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")


def _parity(res, key, label, unit, show_rejected):
    pts = []
    for r in res:
        if r.role == "excluded" and not show_rejected:
            continue
        lab, sim = r.lab.get(key), r.sim.get(key)
        if not (V._ok(lab) and V._ok(sim)):
            continue
        pts.append(dict(run=f"Exp {r.number}", role=ROLE_TEXT[r.role], lab=lab, model=sim,
                        error=f"{r.error(key):+.1f} %" if r.error(key) is not None else "—"))
    if not pts:
        return None
    df = pd.DataFrame(pts)
    lo, hi = min(df.lab.min(), df.model.min()), max(df.lab.max(), df.model.max())
    pad = 0.08 * (hi - lo or abs(hi) or 1.0)
    dom = [lo - pad, hi + pad]
    xs = pd.DataFrame({"x": [dom[0], dom[1]]})
    xs["lo"], xs["hi"] = xs.x * (1 - BAND / 100), xs.x * (1 + BAND / 100)
    sc = alt.Scale(domain=dom, nice=False)
    ax_x = alt.X("x:Q", scale=sc, title=f"Lab ({unit})")
    band = alt.Chart(xs).mark_area(color=CH.LINE, opacity=0.08, clip=True).encode(
        x=ax_x, y=alt.Y("lo:Q", scale=sc), y2="hi:Q")
    line = alt.Chart(xs).mark_line(color=CH.REF, strokeWidth=1.2, clip=True).encode(
        x=ax_x, y=alt.Y("x:Q", scale=sc, title=f"Model ({unit})"))
    dom_roles = [ROLE_TEXT[k] for k in ("calibration", "test", "excluded")]
    pts_l = alt.Chart(df).mark_point(filled=True, size=110, stroke="#FFFFFF",
                                     strokeWidth=1.2, opacity=0.95).encode(
        x=alt.X("lab:Q", scale=sc), y=alt.Y("model:Q", scale=sc),
        color=alt.Color("role:N", scale=alt.Scale(domain=dom_roles,
                                                  range=[CH.LINE, TEST, REJECTED]),
                        legend=None),
        shape=alt.Shape("role:N", scale=alt.Scale(domain=dom_roles,
                                                  range=["circle", "triangle-up", "cross"]),
                        legend=None),
        tooltip=["run", "role", alt.Tooltip("lab:Q", format=".3g"),
                 alt.Tooltip("model:Q", format=".3g"), "error"])
    title = label + (" — not calibrated" if key in V.NOT_CALIBRATED else "")
    return CH.style(alt.layer(band, line, pts_l),
                    title, height=280)


def _legend(show_rejected: bool) -> None:
    item = ('<span style="display:inline-flex;align-items:center;gap:.35rem;margin-right:1.2rem">'
            '<svg width="14" height="14" viewBox="0 0 14 14">{}</svg>{}</span>')
    html = (item.format(f'<circle cx="7" cy="7" r="5.5" fill="{CH.LINE}"/>', "Calibration run")
            + item.format(f'<polygon points="7,1.5 13,12.5 1,12.5" fill="{TEST}"/>',
                          "Test run (not used in the fit)")
            + (item.format(f'<path d="M7 2v10M2 7h10" stroke="{REJECTED}" stroke-width="3"/>',
                           "Rejected run") if show_rejected else "")
            + item.format(f'<rect x="1" y="4" width="12" height="6" fill="{CH.LINE}" '
                          f'opacity=".15"/>', f"±{BAND:.0f} % band"))
    st.markdown(f'<div style="font-size:.88rem;margin:.2rem 0 .4rem">{html}</div>',
                unsafe_allow_html=True)


def parity_grid(res: list[V.RunResult], show_rejected: bool = False,
                keys: list[str] | None = None, columns: int = 3) -> None:
    _legend(show_rejected)
    outs = [o for o in V.OUTPUTS if keys is None or o[0] in keys]
    for i in range(0, len(outs), columns):
        cols = st.columns(columns)
        for col, (key, label, unit) in zip(cols, outs[i:i + columns]):
            ch = _parity(res, key, label, unit, show_rejected)
            with col:
                if ch is None:
                    st.caption(f"{label}: no data.")
                else:
                    st.altair_chart(ch, width="stretch")
    st.caption("Diagonal line: model = lab. A point above the line means the model is "
               "higher than the measurement.")
