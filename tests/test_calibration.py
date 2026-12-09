"""Plant calibration (core/calibration.py).

1. fit() recovers known parameters from synthetic runs made with the model laws.
2. The run checks use measurements only.
3. The stored DEFAULT equals the fit of the project workbook, when it is present.
"""
from pathlib import Path

import pytest

from core import calibration as C
from core import experiments as X
from core import membrane, pump

WORKBOOK = Path(__file__).parent / "data" / "experiments_Data_1-13.xlsx"


def _run(n, hz, p_feed, c, sigma, ks25, qp=0.6, t=29.0, cf=37_000.0):
    """A synthetic run that obeys the model laws exactly."""
    qf = pump.theoretical_flow(pump.rpm_from_frequency(hz)) - c * p_feed
    rec = qp / qf
    cc = membrane.brine_conc(cf, rec)
    cfc = (cf + cc) / 2
    j = qp * 1000 / C.AREA
    cp = cfc * ((1 - sigma) + ks25 * 1.03 ** (t - 25) / j)
    e = X.Experiment(n, f"Exp {n}")
    e.raw = dict(frequency=hz, feed_pressure=p_feed, brine_pressure=p_feed - 4.5,
                 permeate_flow=qp, brine_flow=qf - qp, permeate_tds=cp,
                 feed_tds=cf, feed_temp=t)
    return e


def test_fit_recovers_known_parameters():
    truth = dict(c=0.012, sigma=0.997, ks25=0.08)
    runs = [_run(i + 1, 60.0, p, truth["c"], truth["sigma"], truth["ks25"], qp=q)
            for i, (p, q) in enumerate([(48, 0.5), (52, 0.7), (58, 0.9), (62, 1.1)])]
    runs.append(_run(5, 55.0, 55, truth["c"], truth["sigma"], truth["ks25"], qp=0.8))
    cal = C.fit(X.Workbook("Readings", runs, {}), share=0.8)
    assert cal.leak_coeff == pytest.approx(truth["c"], rel=1e-6)
    assert cal.sigma == pytest.approx(truth["sigma"], abs=1e-6)
    assert cal.ks25 == pytest.approx(truth["ks25"], rel=1e-6)
    assert cal.calibration_runs == [1, 2, 3, 4]
    assert cal.test_runs == [5]


def test_screen_excludes_by_measurement():
    over = _run(1, 60.0, 50, -0.2, 0.997, 0.08)          # Qf above D·n
    assert "geometric flow" in C.screen(over)
    low = _run(2, 60.0, 34, 0.01, 0.997, 0.08)           # NDP below 10 bar
    assert "net driving pressure" in C.screen(low)
    assert C.screen(_run(3, 60.0, 55, 0.01, 0.997, 0.08)) == ""


def test_split_takes_60hz_first_spread_over_pressure():
    acc = [(1, 60, 40), (2, 60, 45), (3, 60, 50), (4, 60, 55), (5, 60, 60),
           (6, 55, 42), (7, 55, 52), (8, 55, 62)]
    assert C.split(acc, 0.60) == ([1, 2, 3, 4, 5], [6, 7, 8])
    assert C.split(acc, 0.40) == ([1, 3, 5], [2, 4, 6, 7, 8])      # ends kept
    assert C.split(acc, 0.75) == ([1, 2, 3, 4, 5, 7], [6, 8])     # one 55 Hz run: the middle one
    assert C.split(acc, 0.10) == ([1, 5], [2, 3, 4, 6, 7, 8])      # at least 2
    assert len(C.split(acc, 1.00)[1]) == 1                          # at least 1 test


def test_too_few_runs_raises():
    with pytest.raises(C.CalibrationError):
        C.fit(X.Workbook("Readings", [_run(1, 60.0, 55, 0.01, 0.997, 0.08)], {}))


@pytest.mark.skipif(not WORKBOOK.exists(), reason="project workbook not in tests/data")
def test_default_is_the_workbook_fit():
    cal = C.fit(X.load_workbook(WORKBOOK.read_bytes()))
    assert cal.calibration_runs == C.DEFAULT.calibration_runs
    assert cal.test_runs == C.DEFAULT.test_runs
    assert cal.leak_coeff == pytest.approx(C.DEFAULT.leak_coeff, rel=1e-3)
    assert cal.sigma == pytest.approx(C.DEFAULT.sigma, abs=1e-5)
    assert cal.ks25 == pytest.approx(C.DEFAULT.ks25, rel=1e-3)
    assert cal.calc_factor == pytest.approx(C.DEFAULT.calc_factor, rel=1e-3)
