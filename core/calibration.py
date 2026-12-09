"""Plant calibration — four physical parameters fitted to the plant's own runs.

The pump and membrane laws come from the manufacturer and from IWA 2021.
Four quantities are specific to THIS pump and THIS element, so they are
fitted to measurements, then checked on runs that were not used in the fit:

    1. Pump internal leakage coefficient c  [m³/h per bar]
           Q = D·n − c·p                      (D·n = geometric flow, p = outlet pressure)
       Fit:  c = Σ p_i·(D·n_i − Qf_i) / Σ p_i²   (least squares through the origin)

    2. Salt reflection coefficient σ          [—]   (Spiegler–Kedem, 1966)
    3. Plant salt permeability Ks,25          [L/m²·h]
           Cp = Cfc · [ (1 − σ) + Ks,25 · 1.03^(T−25) / J ]
       The second term is the IWA 2021 Step 6 law; the first is the salt
       carried with the water (convection), which keeps Cp from falling to
       zero at high flux. Fit: linear least squares of Cp/Cfc on 1.03^(T−25)/J.

    4. Pump power factor k                    [—]   (Danfoss power equation)
           P = 16.7·Q·p / k                   (data sheet: k = 475)
       Fit:  k = Σ x_i² / Σ x_i·P_i,  x_i = 16.7·Qf_i·p_i   (least squares through
       the origin of P on x, with the measured Qf, p and power of each run)

Which runs are used
-------------------
1. Automatic rejection. A run is rejected if its measurements fail either
   check below. Both checks use measurements only, never the model, so the
   rejection does not depend on the calibration it feeds:

    a. Qf ≤ D·n           a PD pump cannot deliver more than its geometric flow
    b. NDP_meas ≥ 10 bar  NDP_meas = (Pf + Pb)/2 − Δπ(Cf, Cc)  (well above osmotic)

   Share 0 = calibration OFF: the data-sheet values are used (c = 0, i.e. the
   pump delivers its geometric flow D·n; σ = 1 and the catalogue Ks25, i.e.
   pure IWA 2021 Step 6; k = 475, the Danfoss calc-factor), and every accepted run is a test run. This shows
   what the calibration adds.

2. Split of the accepted runs. A share s of the accepted runs (user slider,
   default 60 %) is used for calibration, the rest for testing:
       k = round(s · N), at least 2 and at most N − 1
   Runs at the plant's normal frequency (60 Hz) are taken first, so the test
   runs are at a different frequency whenever possible. Inside each group the
   k runs are picked evenly across the feed-pressure range (lowest and highest
   included), so the fit covers the whole range. No random choice: the same
   share always gives the same split.

Pure Python: no Streamlit. Pages call `use()` with the calibration of the
loaded workbook; everything else reads `current()`.
"""
from __future__ import annotations

from dataclasses import dataclass, field

NORMAL_HZ = 60.0          # plant's normal VFD frequency; other frequencies are tests
MIN_NDP = 10.0            # bar, check b
DEFAULT_SHARE = 0.60      # share of accepted runs used for calibration
AREA = 40.9               # m², SWC4 MAX active area (spec sheet) — same as core.membrane
CALC_FACTOR = 475.0       # Danfoss calc-factor, APP 11/1500 (manual p. 26) — data-sheet k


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
    power: float = 0.0        # measured shaft power, kW


@dataclass
class Calibration:
    leak_coeff: float         # c, m³/h per bar
    sigma: float              # σ, —
    ks25: float               # Ks at 25 °C, L/m²·h
    source: str
    calc_factor: float = CALC_FACTOR   # k in P = 16.7·Q·p/k
    share: float = DEFAULT_SHARE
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


# Fitted with fit() to experiments_Data_1-13.xlsx at the default share: 8 runs
# accepted, 5 used for calibration (1, 4, 5, 6, 9 — all at 60 Hz), 3 for testing.
# Used until a workbook is loaded on the experiments page; tests/test_calibration.py
# checks that these numbers are what fit() returns for that workbook.
DEFAULT = Calibration(
    leak_coeff=0.010098, sigma=0.99646, ks25=0.09618, calc_factor=513.45,
    source="experiments_Data_1-13.xlsx — 5 of 8 accepted runs (Exp 1, 4, 5, 6, 9; 60 Hz)",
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
        temp=g("feed_temp"), power=g("power") or 0.0,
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


def _spread(items: list, k: int) -> list:
    """k items picked evenly along a sorted list, both ends included."""
    m = len(items)
    if k <= 0:
        return []
    if k >= m:
        return list(items)
    if k == 1:
        return [items[m // 2]]
    return [items[round(i * (m - 1) / (k - 1))] for i in range(k)]


def split(accepted: list[tuple[int, float, float]], share: float) -> tuple[list[int], list[int]]:
    """(calibration, test) run numbers from accepted (number, Hz, feed bar) runs."""
    n = len(accepted)
    k = min(max(round(share * n), 2), n - 1)
    normal = sorted((a for a in accepted if abs(a[1] - NORMAL_HZ) < 0.5), key=lambda a: a[2])
    other = sorted((a for a in accepted if abs(a[1] - NORMAL_HZ) >= 0.5), key=lambda a: a[2])
    pick = _spread(normal, k) if k <= len(normal) else normal + _spread(other, k - len(normal))
    cal = sorted(a[0] for a in pick)
    test = sorted(a[0] for a in accepted if a[0] not in cal)
    return cal, test


OFF_SOURCE = "calibration off — data-sheet values (c = 0, σ = 1, catalogue Ks25, k = 475)"


def off(test_runs: list[int] | None = None, excluded: dict | None = None,
        runs: list | None = None) -> Calibration:
    """No calibration: data-sheet values only (Danfoss geometric flow, IWA 2021 Step 6)."""
    from core import membrane
    return Calibration(leak_coeff=0.0, sigma=1.0, ks25=membrane.KS25,
                       calc_factor=CALC_FACTOR, share=0.0,
                       source=OFF_SOURCE, calibration_runs=[],
                       test_runs=list(test_runs if test_runs is not None
                                      else DEFAULT.calibration_runs + DEFAULT.test_runs),
                       excluded=dict(excluded or {}), runs=list(runs or []))


def fit(workbook, share: float = DEFAULT_SHARE) -> Calibration:
    """Reject bad runs, split the rest by `share`, fit c, σ, Ks,25 and k on the calibration runs.
    share ≤ 0 → calibration off (data-sheet values, every accepted run is a test run)."""
    excl, rows, accepted, freq = {}, {}, [], {}
    for e in workbook.experiments:
        m = _measured(e)
        freq[e.number] = e.frequency or 0.0
        if m:
            rows[e.number] = m
        reason = screen(e)
        if reason:
            excl[e.number] = reason
        else:
            accepted.append((e.number, freq[e.number], m["pressure"]))

    if share <= 0:
        acc = sorted(a[0] for a in accepted)
        runs = [RunFit(e.number, freq[e.number], "test" if e.number in acc else "excluded",
                       excl.get(e.number, ""),
                       **{k: rows[e.number][k] for k in RunFit.__dataclass_fields__
                          if e.number in rows and k in rows[e.number]})
                for e in workbook.experiments]
        return off(acc, excl, runs)

    if len(accepted) < 3:
        raise CalibrationError(
            f"Only {len(accepted)} run(s) pass the checks; at least 3 are needed "
            f"(2 to fit the plant parameters, 1 to test them).")
    cal, test = split(accepted, share)

    runs = []
    for e in workbook.experiments:
        n = e.number
        role = "calibration" if n in cal else "test" if n in test else "excluded"
        m = rows.get(n)
        runs.append(RunFit(n, freq[n], role, excl.get(n, ""),
                           **{k: m[k] for k in RunFit.__dataclass_fields__ if m and k in m}))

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

    # 4. power factor, least squares through the origin of P on 16.7·Qf·p
    pw = [n for n in cal if rows[n]["power"] > 0]
    if pw:
        xp = {n: 16.7 * rows[n]["q_feed"] * rows[n]["pressure"] for n in pw}
        kf = sum(xp[n] ** 2 for n in pw) / sum(xp[n] * rows[n]["power"] for n in pw)
    else:
        kf = CALC_FACTOR

    nums = ", ".join(str(n) for n in cal)
    return Calibration(
        leak_coeff=c, sigma=1.0 - a, ks25=b, calc_factor=kf, share=share,
        source=f"loaded workbook — {len(cal)} of {len(accepted)} accepted runs (Exp {nums})",
        calibration_runs=cal, test_runs=test, excluded=excl, runs=runs,
    )


def worked(cal: Calibration | None = None) -> dict:
    """LaTeX of the four fitted values, for the pages."""
    c = cal or current()
    return {
        "leak": (rf"c = \frac{{\sum p_i\,(D n_i - Q_{{f,i}})}}{{\sum p_i^2}}"
                 rf" = {c.leak_coeff:.4f}\ \mathrm{{m^3/h\ per\ bar}}"),
        "salt": (rf"\frac{{C_p}}{{C_{{fc}}}} = (1-\sigma) + K_{{s,25}}\,\frac{{1.03^{{T-25}}}}{{J}}"
                 rf"\ \Rightarrow\ \sigma = {c.sigma:.5f},\ K_{{s,25}} = {c.ks25:.4f}"
                 rf"\ \mathrm{{L/m^2 h}}"),
        "power": (rf"k = \frac{{\sum x_i^2}}{{\sum x_i P_i}},\ x_i = 16.7\,Q_{{f,i}}\,p_i"
                  rf"\ \Rightarrow\ k = {c.calc_factor:.1f}"),
    }
