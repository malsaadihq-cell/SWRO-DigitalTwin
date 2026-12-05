"""Validation (core/validation.py): every runnable run is solved and keeps its role."""
from pathlib import Path

import pytest

from core import calibration as C
from core import experiments as X
from core import validation as V

WORKBOOK = Path(__file__).parent / "data" / "experiments_Data_1-13.xlsx"


@pytest.mark.skipif(not WORKBOOK.exists(), reason="project workbook not in tests/data")
def test_compare_roles_and_test_accuracy():
    wb = X.load_workbook(WORKBOOK.read_bytes())
    cal = C.fit(wb)
    res = V.compare(wb, cal)
    roles = {r.number: r.role for r in res}
    assert [n for n, r in roles.items() if r == "test"] == cal.test_runs
    assert C.current() is C.DEFAULT                     # compare() leaves the calibration as it was
    for key in ("operating_pressure", "feed_flow", "permeate_flow", "permeate_tds"):
        assert V.max_abs_error(res, "test", key) < 13.0


def test_error_sign():
    r = V.RunResult(1, 60, "test", "", {"x": 10.0}, {"x": 11.0})
    assert r.error("x") == pytest.approx(10.0)
    assert r.error("missing") is None


@pytest.mark.skipif(not WORKBOOK.exists(), reason="project workbook not in tests/data")
def test_stored_matches_workbook():
    res = {r.number: r for r in V.compare(X.load_workbook(WORKBOOK.read_bytes()), C.DEFAULT)}
    for s in V.stored():
        r = res[s.number]
        assert s.role == r.role
        for key, _, _ in V.OUTPUTS:
            if s.sim[key] is not None:
                assert s.sim[key] == pytest.approx(r.sim[key], rel=1e-3)


@pytest.mark.skipif(not WORKBOOK.exists(), reason="project workbook not in tests/data")
def test_stored_off_matches_workbook():
    wb = X.load_workbook(WORKBOOK.read_bytes())
    res = {r.number: r for r in V.compare(wb, C.fit(wb, 0.0))}
    for s in V.stored(calibrated=False):
        assert s.role == res[s.number].role
        if s.sim["permeate_flow"] is not None:
            assert s.sim["permeate_flow"] == pytest.approx(res[s.number].sim["permeate_flow"], rel=1e-3)


def test_off_uses_data_sheet_values():
    from core import membrane
    cal = C.off()
    assert (cal.leak_coeff, cal.sigma, cal.ks25) == (0.0, 1.0, membrane.KS25)
    assert cal.calibration_runs == []
    assert [r.number for r in V.stored(False) if r.role == "test"] == cal.test_runs


def test_stored_split_is_default():
    st = V.stored()
    assert [r.number for r in st if r.role == "calibration"] == C.DEFAULT.calibration_runs
    assert [r.number for r in st if r.role == "test"] == C.DEFAULT.test_runs
