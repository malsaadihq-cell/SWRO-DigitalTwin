"""Validation page — the model against every accepted run.

Model against lab for each output, calibration runs and test runs marked
apart, with a ±10 % band. The share slider and the workbook are the same
ones used by the Full system and the Experiments comparison pages.
"""
from __future__ import annotations

import streamlit as st

import calib_ui as U
from core import calibration as C


def render(controls: dict | None = None, feed: dict | None = None) -> None:
    st.header("Validation")
    st.caption("The coupled model is solved with each run's frequency, valve resistance and "
               "feed conditions, and set against what the plant measured.")

    if not U.workbook_input("wb_validation"):
        st.info("Load the experiment workbook (sheet “Readings”, one column per experiment) "
                "to draw the validation charts.")
        return
    U.share_slider("share_validation")
    U.status()
    res = U.results()
    if res is None:
        return
    cal = C.current()

    U.cards(cal)
    show_rej = st.toggle("Show rejected runs", value=False,
                         help="Runs that failed a measurement check. Not used for "
                              "calibration or testing.")
    U.parity_grid(res, show_rejected=show_rej)

    st.subheader("Accuracy")
    U.accuracy_table(res)

    with st.expander("Every run"):
        U.run_table(res, cal)
    U.fit_explainer(cal)
    st.caption("Shaft power and SEC are not calibrated: the workbook power is hand-calculated "
               "for Exp 1–5, calibrated against the site reading for Exp 6–9 and read from the "
               "VFD for Exp 10–13.")
