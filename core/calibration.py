"""Plant calibration — three physical parameters fitted to the plant's own runs.

The pump and membrane laws come from the manufacturer and from IWA 2021.
Three quantities are specific to THIS pump and THIS element and are not in
any data sheet, so they are fitted to measurements, then checked on runs
that were not used in the fit:

    1. Pump internal leakage coefficient c  [m³/h per bar]
           Q = D·n − c·p                      (D·n = geometric flow, p = outlet pressure)
       Fit:  c = Σ p_i·(D·n_i − Qf_i) / Σ p_i²   (least squares through the origin)

    2. Salt reflection coefficient σ          [—]   (Spiegler–Kedem, 1966)
    3. Plant salt permeability Ks,25          [L/m²·h]
           Cp = Cfc · [ (1 − σ) + Ks,25 · 1.03^(T−25) / J ]
       The second term is the IWA 2021 Step 6 law; the first is the salt
       carried with the water (convection), which keeps Cp from falling to
       zero at high flux. Fit: linear least squares of Cp/Cfc on 1.03^(T−25)/J.

Which runs are used
-------------------
Calibration runs: the plant's normal operating frequency (60 Hz) AND both
checks below pass. Test runs: every other frequency with both checks passed.
Both checks use measurements only, never the model, so the split does not
depend on the calibration it feeds:

    a. Qf ≤ D·n           a PD pump cannot deliver more than its geometric flow
    b. NDP_meas ≥ 10 bar  NDP_meas = (Pf + Pb)/2 − Δπ(Cf, Cc)  (well above osmotic)

Pure Python: no Streamlit. Pages call `use()` with the calibration of the
loaded workbook; everything else reads `current()`.
"""
from __future__ import annotations

from dataclasses import dataclass, field

NORMAL_HZ = 60.0          # plant's normal VFD frequency; other frequencies are tests
MIN_NDP = 10.0            # bar, check b
AREA = 40.9               # m², SWC4 MAX active area (spec sheet) — same as core.membrane


@dataclass
class RunFit:
    """One run in the fit table: the measured inputs to each fit."""
    number: int
    frequency: float
    role: str                 # "calibration" | "test" | "excluded"
    reason: str = ""          # why excluded
    pressure: float = 0.0     # outlet (feed) pressure, bar
    q_geo: float = 0.0        # D·n, m³/h
    q_feed: float = 0.0       # measured Qp + Qb, m³/h
    leak: float = 0.0         # D·n − Qf, m³/h
    flux: float = 0.0         # LMH
    cfc: float = 0.0          # mg/L
    cp: float = 0.0           # measured permeate TDS, mg/L
    ndp_meas: float = 0.0     # bar


@dataclass
class Calibration:
    leak_coeff: float         # c, m³/h per bar
    sigma: float              # σ, —
    ks25: float               # Ks at 25 °C, L/m²·h
    source: str
    calibration_runs: list[int] = field(default_factory=list)
    test_runs: list[int] = field(default_factory=list)
    excluded: dict = field(default_factory=dict)      # run → reason
    runs: list[RunFit] = field(default_factory=list)

    def role(self, number: int) -> str:
        if number in self.calibration_runs:
            return "calibration"
        if number in self.test_runs:
            return "test"
        return "excluded"


# Fitted with fit() to experiments_Data_1-13.xlsx (calibration runs 1, 4, 5, 6, 9).
# Used until a workbook is loaded on the experiments page; tests/test_calibration.py
# checks that these numbers are what fit() returns for that workbook.
DEFAULT = Calibration(
    leak_coeff=0.010098, sigma=0.99646, ks25=0.09618,
    source="experiments_Data_1-13.xlsx — calibration runs Exp 1, 4, 5, 6, 9 (60 Hz)",
    calibration_runs=[1, 4, 5, 6, 9], test_runs=[11, 12, 13],
)

_current: Calibration = DEFAULT


def current() -> Calibration:
    return _current


def use(cal: Calibration | None) -> None:
    """Make `cal` the calibration every block reads (None → DEFAULT)."""
    global _current
    _current = cal if cal is not None else DEFAULT


# ---------------------------------------------------------------------
# Measured-only quantities for the run checks
# ---------------------------------------------------------------------
def _measured(e) -> dict | None:
    from core import membrane, pump
    g = e.raw.get
    need = ("frequency", "feed_pressure", "brine_pressure", "permeate_flow",
            "brine_flow", "permeate_tds", "feed_tds", "feed_temp")
    if any(g(k) is None for k in need) or not (g("permeate_flow") + g("brine_flow")):
        return None
    qf = g("permeate_flow") + g("brine_flow")
    rec = g("permeate_flow") / qf
    cc = membrane.brine_conc(g("feed_tds"), rec)
    cfc = (g("feed_tds") + cc) / 2.0
    pifc = (membrane.osmotic(g("feed_tds")) + membrane.osmotic(cc)) / 2.0
    dpi = pifc * (1.0 - membrane.p("pp_factor"))
    q_geo = pump.theoretical_flow(pump.rpm_from_frequency(g("frequency")))
    return dict(
        pressure=g("feed_pressure"), q_geo=q_geo, q_feed=qf, leak=q_geo - qf,
        flux=g("permeate_flow") * 1000.0 / AREA, cfc=cfc, cp=g("permeate_tds"),
        temp=g("feed_temp"),
        ndp_meas=(g("feed_pressure") + g("brine_pressure")) / 2.0 - dpi,
    )


def screen(e) -> str:
    """'' if the run passes both checks, else the reason it is excluded."""
    m = _measured(e)
    if m is None:
        return "missing readings"
    if m["q_feed"] > m["q_geo"]:
        return (f"measured feed flow {m['q_feed']:.2f} m³/h is above the geometric "
                f"flow D·n = {m['q_geo']:.2f} m³/h")
    if m["ndp_meas"] < MIN_NDP:
        return (f"measured net driving pressure {m['ndp_meas']:.1f} bar is below "
                f"{MIN_NDP:.0f} bar")
    return ""


# ---------------------------------------------------------------------
# The fit
# ---------------------------------------------------------------------
class CalibrationError(ValueError):
    pass


def fit(workbook) -> Calibration:
    """Fit c, σ and Ks,25 to the calibration runs of a loaded workbook."""
    runs: list[RunFit] = []
    cal, test, excl = [], [], {}
    rows = {}
    for e in workbook.experiments:
        m = _measured(e)
        reason = screen(e)
        f = e.frequency or 0.0
        if reason:
            role = "excluded"
            excl[e.number] = reason
        elif abs(f - NORMAL_HZ) < 0.5:
            role = "calibration"
            cal.append(e.number)
        else:
            role = "test"
            test.append(e.number)
        if m:
            rows[e.number] = m
        runs.append(RunFit(e.number, f, role, reason,
                           **{k: m[k] for k in RunFit.__dataclass_fields__
                              if m and k in m}))

    if len(cal) < 2:
        raise CalibrationError(
            f"Only {len(cal)} run(s) at {NORMAL_HZ:.0f} Hz pass the checks; at least "
            f"2 are needed to fit the three plant parameters.")

    # 1. leakage, least squares through the origin
    sp2 = sum(rows[n]["pressure"] ** 2 for n in cal)
    c = sum(rows[n]["pressure"] * rows[n]["leak"] for n in cal) / sp2

    # 2–3. Cp/Cfc = a + b·x,  x = 1.03^(T−25)/J,  a = 1 − σ,  b = Ks,25
    xs = [1.03 ** (rows[n]["temp"] - 25.0) / rows[n]["flux"] for n in cal]
    ys = [rows[n]["cp"] / rows[n]["cfc"] for n in cal]
    k = len(cal)
    mx, my = sum(xs) / k, sum(ys) / k
    sxx = sum((x - mx) ** 2 for x in xs)
    if sxx <= 0:
        raise CalibrationError("The calibration runs all have the same flux; σ and "
                               "Ks cannot be separated.")
    b = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx
    a = my - b * mx

    nums = ", ".join(str(n) for n in cal)
    return Calibration(
        leak_coeff=c, sigma=1.0 - a, ks25=b,
        source=f"loaded workbook — calibration runs Exp {nums} ({NORMAL_HZ:.0f} Hz)",
        calibration_runs=cal, test_runs=test, excluded=excl, runs=runs,
    )


def worked(cal: Calibration | None = None) -> dict:
    """LaTeX of the three fitted values, for the pages."""
    c = cal or current()
    return {
        "leak": (rf"c = \frac{{\sum p_i\,(D n_i - Q_{{f,i}})}}{{\sum p_i^2}}"
                 rf" = {c.leak_coeff:.4f}\ \mathrm{{m^3/h\ per\ bar}}"),
        "salt": (rf"\frac{{C_p}}{{C_{{fc}}}} = (1-\sigma) + K_{{s,25}}\,\frac{{1.03^{{T-25}}}}{{J}}"
                 rf"\ \Rightarrow\ \sigma = {c.sigma:.5f},\ K_{{s,25}} = {c.ks25:.4f}"
                 rf"\ \mathrm{{L/m^2 h}}"),
    }
