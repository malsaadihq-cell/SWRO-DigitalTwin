"""Pump block — Danfoss APP 11 / 1500 (code 180B3211).

Design rule for this file: nothing is a bare number. Every characteristic
carries what it means and the exact manual page it comes from, and every
law is a named function whose docstring cites its source. That way the
app can show, next to each result, "this number means X, it came from
page Y, and it was used in this equation" — which is what the examiner
asks for.

Pump identity is confirmed: the manual's Technical-data table (p. 24)
lists code 180B3211 as APP 11 / 1500, and that same code is on the plant
nameplate. So we use that variant's numbers.

Delivered flow
--------------
The manufacturer gives the delivered flow as a straight line through the
origin (manual p. 25): 5.2 m³/h at 700 rpm to 11.1 m³/h at 1500 rpm
(p. 24). Internal leakage is already inside that line, so the model uses it
directly, with no leakage term of its own:

    Q = Q_r · n / n_r,   Q_r = 11.1 m³/h,   n_r = 1500 rpm

The manual gives no variation of the delivered flow with outlet pressure.
The displacement (137 cm³/rev) is kept only for the geometric-flow check:
a measured flow above D·n is physically impossible for this pump.

Manual = "2 HPP O&M Manual APP 11-13 Pumps" (Danfoss). Page numbers below
are the PDF page numbers of that file. The same tables are in the data
sheet 521B1215 (pp. 4–6).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

# Sources, with page numbers in the Danfoss manual
P24 = "Danfoss APP 11-13 manual, p. 24 — Technical data table (code 180B3211)"
P25 = "Danfoss APP 11-13 manual, p. 25 — Flow at different rpm"
P26 = "Danfoss APP 11-13 manual, p. 26 — Power requirements (APP 11/1500)"
MOTOR = ("Plant motor: 4-pole induction motor (120·f/4 = 30·f), direct-coupled; "
         "VFD at 60 Hz in normal operation")


# ---------------------------------------------------------------------
# A characteristic = value + unit + what it means + where it comes from
# ---------------------------------------------------------------------
@dataclass(frozen=True)
class Spec:
    value: float
    unit: str
    what: str      # plain-language meaning, for the examiner
    source: str


CHARACTERISTICS: dict[str, Spec] = {
    "rated_flow": Spec(
        11.1, "m³/h",
        "Delivered flow at the maximum continuous speed — end point of the "
        "manufacturer flow–speed line", P24 + "; " + P25),
    "rated_rpm": Spec(
        1500.0, "rpm",
        "Maximum continuous shaft speed — the speed of the rated flow", P24),
    "displacement": Spec(
        137.0, "cm³/rev",
        "Fluid volume per shaft revolution — used only for the geometric-flow "
        "check (a measured flow above D·n is impossible)", P24),
    "table_flow": Spec(
        11.4, "m³/h",
        "Flow of the power-table point (1480 rpm, 60 bar) — power check only", P26),
    "table_rpm": Spec(
        1480.0, "rpm",
        "Speed of the power-table point — 1.3 % below the 1500 rpm synchronous "
        "speed, used as the motor slip", P26),
    "table_pressure": Spec(
        60.0, "bar",
        "Outlet pressure of the power-table point", P26),
    "min_rpm": Spec(
        700.0, "rpm",
        "Minimum continuous shaft speed", P24),
    "outlet_min": Spec(
        30.0, "bar",
        "Lowest allowed discharge pressure", P24),
    "outlet_max": Spec(
        70.0, "bar",
        "Highest allowed discharge pressure (continuous)", P24),
    "inlet_min": Spec(
        2.0, "bar",
        "Lowest allowed suction pressure — below it, cavitation risk", P24),
    "inlet_max": Spec(
        5.0, "bar",
        "Highest allowed suction pressure (continuous)", P24),
    "power_ref": Spec(
        24.0, "kW",
        "Manufacturer shaft power at the power-table point (11.4 m³/h, 60 bar)", P24 + "; " + P26),
    "calc_factor": Spec(
        475.0, "—",
        "Constant in the Danfoss power equation; bundles pump efficiency, "
        "specific to this pump variant", P26),
    "hz_to_rpm": Spec(
        30.0, "rpm/Hz",
        "Synchronous speed per Hz of the 4-pole, direct-coupled motor "
        "(rpm = 120·f/4 = 30·f), before slip", MOTOR),
}


def spec(key: str) -> Spec:
    return CHARACTERISTICS[key]


def v(key: str) -> float:
    return CHARACTERISTICS[key].value


def slip_ratio() -> float:
    """Actual / synchronous speed at the Danfoss power-table point: 1480/1500
    (p. 26). To be replaced by the plant motor's nameplate speed once it is read."""
    return v("table_rpm") / (v("hz_to_rpm") * 50.0)


# ---------------------------------------------------------------------
# The laws. Each returns the number; simulate() also builds the worked
# string so the UI can show the substitution, not just the answer.
# ---------------------------------------------------------------------
def rpm_from_frequency(hz: float) -> float:
    """Shaft speed from VFD frequency: synchronous 30·f (4-pole motor)
    times the slip ratio of the Danfoss power-table point (1480/1500, p. 26):

        n = 30 · f · 1480/1500 = 29.6 · f
    """
    return hz * v("hz_to_rpm") * slip_ratio()


def theoretical_flow(rpm: float) -> float:
    """Geometric flow, displacement × speed (p. 24). Not the delivered flow —
    used only as the physical upper bound in the experiment checks:

        Q_geo [m³/h] = displacement [cm³/rev] × rpm × 60 / 1e6
    """
    return v("displacement") * rpm * 60.0 / 1e6


def nominal_flow(rpm: float, outlet_bar: float | None = None) -> float:
    """Delivered flow, manufacturer flow–speed line (pp. 24–25):

        Q = Q_r · n / n_r = 11.1 · n / 1500

    Leakage is inside the manufacturer line. `outlet_bar` is accepted for
    call compatibility and not used: the manual gives no pressure effect.
    """
    return v("rated_flow") * rpm / v("rated_rpm")


def shaft_power(flow_m3h: float, outlet_bar: float) -> float:
    """Absorbed power, Danfoss equation (manual p. 26):

        P [kW] = 16.7 × Q [m³/h] × p_out [bar] / calc_factor

    calc_factor = 475 for APP 11/1500 bundles the pump efficiency.
    (Checks out: 16.7 × 11.4 × 60 / 475 = 24 kW, the p. 26 power-table point.)
    """
    return 16.7 * flow_m3h * outlet_bar / v("calc_factor")


# ---------------------------------------------------------------------
# Result of one simulated operating point
# ---------------------------------------------------------------------
@dataclass
class PumpResult:
    frequency_hz: float
    rpm: float
    outlet_pressure: float
    inlet_pressure: float

    geometric_flow: float         # D·n, upper-bound check only
    flow: float                   # delivered flow, manufacturer line

    shaft_power: float
    specific_energy: float        # kWh per m³ of feed

    kpis: dict = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    worked: dict = field(default_factory=dict)   # LaTeX bodies, no $$


def flow_worked(frequency_hz: float) -> dict:
    """LaTeX of the speed and delivered-flow laws with values substituted."""
    rpm = rpm_from_frequency(frequency_hz)
    flow = nominal_flow(rpm)
    return {
        "rpm": (rf"n = 30\,f\,\frac{{1480}}{{1500}} = 30\times {frequency_hz:.1f}\times 0.987"
                rf" = {rpm:.0f}\ \mathrm{{rpm}}"),
        "flow": (rf"Q = Q_r\,\frac{{n}}{{n_r}} = {v('rated_flow'):.1f}\times\frac{{{rpm:.0f}}}{{1500}}"
                 rf" = {flow:.2f}\ \mathrm{{m^3/h}}"),
    }


def simulate(frequency_hz: float, outlet_pressure: float,
             inlet_pressure: float = 3.0) -> PumpResult:
    """Solve the pump block for one setting."""
    rpm = rpm_from_frequency(frequency_hz)
    flow = nominal_flow(rpm)
    power = shaft_power(flow, outlet_pressure)
    sec = (power / flow) if flow else math.inf

    worked = flow_worked(frequency_hz)
    worked.update({
        "power": (rf"P = \frac{{16.7\,Q\,p_{{out}}}}{{k}}"
                  rf" = \frac{{16.7 \times {flow:.2f} \times {outlet_pressure:.1f}}}{{475}}"
                  rf" = {power:.2f}\ \mathrm{{kW}}"),
        "sec": (rf"e = \frac{{P}}{{Q}} = \frac{{{power:.2f}}}{{{flow:.2f}}}"
                rf" = {sec:.2f}\ \mathrm{{kWh/m^3}}"),
    })

    result = PumpResult(
        frequency_hz=frequency_hz, rpm=rpm, outlet_pressure=outlet_pressure,
        inlet_pressure=inlet_pressure,
        geometric_flow=theoretical_flow(rpm), flow=flow,
        shaft_power=power, specific_energy=sec,
        worked=worked,
    )
    result.kpis = {
        "flow": flow,
        "shaft_power": power,
        "rpm": rpm,
        "specific_energy": sec,
    }
    result.warnings = _check_limits(rpm, outlet_pressure, inlet_pressure)
    return result


def _check_limits(rpm: float, outlet: float, inlet: float) -> list[str]:
    w = []
    if rpm < v("min_rpm") or rpm > v("rated_rpm"):
        w.append(f"speed {rpm:.0f} rpm is outside the "
                 f"{v('min_rpm'):.0f}–{v('rated_rpm'):.0f} rpm range (manual p. 24)")
    if outlet < v("outlet_min") or outlet > v("outlet_max"):
        w.append(f"outlet pressure {outlet:.1f} bar is outside the "
                 f"{v('outlet_min'):.0f}–{v('outlet_max'):.0f} bar range (manual p. 24)")
    if inlet < v("inlet_min"):
        w.append(f"inlet pressure {inlet:.1f} bar is below the "
                 f"{v('inlet_min'):.0f} bar minimum — cavitation risk (manual p. 24)")
    return w


# ---------------------------------------------------------------------
# Interpretation — reads the operating point and says what it means.
# Levels: "ok" (on spec), "info" (neutral / measurement note), "warn"
# (a real degradation signature). No data is invented; measured values
# come only from what the user typed.
# ---------------------------------------------------------------------
FLOW_TOL = 3.0   # % band around the flow reference counted as "on spec"
POWER_TOL = 5.0  # % band around the power reference counted as "on spec"


def interpret(r: PumpResult, measured: dict | None = None) -> list[tuple[str, str]]:
    msgs: list[tuple[str, str]] = []

    # --- what the model point itself means -----------------------------
    msgs.append(("info",
        "The model point sits on the Danfoss reference by construction. Enter a "
        "measured field reading to compare the real pump against it."))

    if not measured:
        return msgs

    # --- measured flow vs the manufacturer reference -------------------
    f = measured.get("frequency_hz")
    qm = measured.get("flow")
    if f and qm:
        rpm_m = rpm_from_frequency(f)
        ref = nominal_flow(rpm_m)
        gap = (qm - ref) / ref * 100.0 if ref else 0.0
        if abs(gap) <= FLOW_TOL:
            msgs.append(("ok",
                f"Measured flow ({qm:.2f} m³/h) matches the Danfoss reference within "
                f"{gap:+.1f}% at {rpm_m:.0f} rpm — the pump is delivering as specified."))
        elif gap < 0:
            msgs.append(("warn",
                f"Measured flow is {abs(gap):.1f}% BELOW the reference at {rpm_m:.0f} rpm "
                f"→ volumetric loss: internal slip or wear, suction starvation or "
                f"cavitation, or a clogged inlet filter."))
        elif qm > theoretical_flow(rpm_m):
            msgs.append(("warn",
                f"Measured flow ({qm:.2f} m³/h) is above the geometric flow "
                f"D·n = {theoretical_flow(rpm_m):.2f} m³/h at {rpm_m:.0f} rpm. A "
                f"positive-displacement pump cannot deliver more than D·n, so a flow "
                f"reading is off — check the flow-meter calibration."))
        else:
            msgs.append(("info",
                f"Measured flow is {gap:.1f}% ABOVE the manufacturer line but below the "
                f"geometric flow D·n — less internal leakage than the catalogue pump, or "
                f"a flow meter reading high."))

    # --- measured power vs the manufacturer reference -----------------
    pm = measured.get("power")
    pp = measured.get("outlet_pressure")
    if pm and pp:
        q_for_power = qm if qm else r.flow
        ref_p = shaft_power(q_for_power, pp)
        gap = (pm - ref_p) / ref_p * 100.0 if ref_p else 0.0
        if abs(gap) <= POWER_TOL:
            msgs.append(("ok",
                f"Measured power ({pm:.2f} kW) matches the Danfoss reference within "
                f"{gap:+.1f}% for this flow and pressure."))
        elif gap > 0:
            msgs.append(("warn",
                f"Measured power is {gap:.1f}% ABOVE the reference for this flow and "
                f"pressure → extra losses (friction, bearing or seal wear) or a higher "
                f"actual pressure than assumed."))
        else:
            msgs.append(("info",
                f"Measured power is {abs(gap):.1f}% below the reference — a lighter load "
                f"than modelled, or a power-reading issue worth checking."))

    return msgs


# ---------------------------------------------------------------------
# Reference curves for plotting (manufacturer lines to compare against)
# ---------------------------------------------------------------------
def flow_reference(points: int = 33,
                   hi_rpm: float | None = None) -> list[tuple[float, float]]:
    """Manufacturer flow line (pp. 24–25): (rpm, flow), from the minimum speed
    up to `hi_rpm` (default: the 1500 rpm maximum continuous speed). Points
    above 1500 rpm extend the line beyond the manufacturer data."""
    lo, hi = v("min_rpm"), (v("rated_rpm") if hi_rpm is None else hi_rpm)
    return [(lo + (hi - lo) * i / (points - 1),
             nominal_flow(lo + (hi - lo) * i / (points - 1)))
            for i in range(points)]


def power_curve(rpm: float, points: int = 33) -> list[tuple[float, float]]:
    """Power line (p. 26) at a fixed SPEED: (outlet pressure, shaft power).
    The flow is fixed by the speed, so the line is straight in pressure and
    passes through the model point."""
    lo, hi = v("outlet_min"), v("outlet_max")
    q = nominal_flow(rpm)
    return [(lo + (hi - lo) * i / (points - 1),
             shaft_power(q, lo + (hi - lo) * i / (points - 1)))
            for i in range(points)]


def power_reference(flow_m3h: float, points: int = 33) -> list[tuple[float, float]]:
    """Power line (p. 26) at a fixed flow: (outlet pressure, shaft power)."""
    lo, hi = v("outlet_min"), v("outlet_max")
    return [(lo + (hi - lo) * i / (points - 1),
             shaft_power(flow_m3h, lo + (hi - lo) * i / (points - 1)))
            for i in range(points)]
