"""Validation — the model against every run of the workbook.

For each run with the four inputs (frequency, valve resistance, feed TDS and
temperature) the coupled plant is solved and set beside the lab values. Each
run carries its role from the calibration: calibration, test or excluded.
The test runs were not used in the fit, so their error is the honest one.

Pure Python: no Streamlit.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from core import calibration as C
from core import experiments as X
from core import membrane
from core import system as S

# key, label, unit — the outputs the model predicts and the lab measures
OUTPUTS = [
    ("operating_pressure", "Feed pressure", "bar"),
    ("feed_flow", "Feed flow", "m³/h"),
    ("permeate_flow", "Permeate flow", "m³/h"),
    ("recovery", "Recovery", "%"),
    ("permeate_tds", "Permeate TDS", "mg/L"),
    ("power", "Shaft power", "kW"),
    ("sec", "Specific energy", "kWh/m³"),
]
# outputs not covered by the calibration (none: c, σ, Ks25 and k cover them all)
NOT_CALIBRATED: set[str] = set()


def _ok(x) -> bool:
    return isinstance(x, (int, float)) and math.isfinite(x)


def sim_values(r, mr) -> dict:
    """Model outputs keyed like experiments.lab_results()."""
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


@dataclass
class RunResult:
    number: int
    frequency: float
    role: str                 # calibration | test | excluded
    reason: str
    lab: dict                 # key → value (None if not available)
    sim: dict                 # key → value

    def error(self, key: str) -> float | None:
        """100·(sim − lab)/|lab|, or None."""
        s, l = self.sim.get(key), self.lab.get(key)
        return 100.0 * (s - l) / abs(l) if _ok(s) and _ok(l) and l else None


def compare(workbook: X.Workbook, cal: C.Calibration) -> list[RunResult]:
    """Solve every runnable run with calibration `cal`."""
    prev = C.current()
    C.use(cal)
    try:
        out = []
        for e in workbook.experiments:
            if not all(_ok(x) for x in (e.frequency, e.valve_resistance, e.feed_tds,
                                        e.feed_temperature)):
                continue
            r = S.simulate(e.frequency, e.valve_resistance, e.feed_tds, e.feed_temperature)
            lab = {k: v.value for k, v in
                   X.lab_results(e, area=membrane.p("area")).items()}
            out.append(RunResult(e.number, e.frequency, cal.role(e.number),
                                 cal.excluded.get(e.number, ""), lab,
                                 sim_values(r, r.membrane)))
        return out
    finally:
        C.use(prev)


def mean_abs_error(results: list[RunResult], role: str, key: str) -> float | None:
    v = [abs(x) for x in (r.error(key) for r in results if r.role == role) if x is not None]
    return sum(v) / len(v) if v else None


def max_abs_error(results: list[RunResult], role: str, key: str) -> float | None:
    v = [abs(x) for x in (r.error(key) for r in results if r.role == role) if x is not None]
    return max(v) if v else None


def stored(calibrated: bool = True) -> list[RunResult]:
    """The model against the Exp 1–13 workbook (no workbook needed): default share,
    or calibration off."""
    from core.validation_stored import STORED, STORED_OFF
    return [RunResult(n, f, role, reason, dict(lab), dict(sim))
            for n, f, role, reason, lab, sim in (STORED if calibrated else STORED_OFF)]
