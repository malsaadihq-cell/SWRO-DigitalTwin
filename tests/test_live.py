"""Live reading (core/live.py): store, virtual plant, analysis."""
import random

import pytest

from core import live as L
from core import validation as V


@pytest.fixture(autouse=True)
def _db(tmp_path, monkeypatch):
    monkeypatch.setattr(L, "DB_PATH", str(tmp_path / "live.db"))


def _rows(**dist):
    rng = random.Random(0)
    rds = [L.virtual_reading(L.PlantState(**dist), rng) for _ in range(10)]
    avg = L.average(rds)
    return L.compare(avg, L.predicted_values(L.predict(avg)), L.bands(V.stored())), avg


def test_store_round_trip():
    L.send_reading("1", {"hz": 48}, src="test")
    L.send_reading("2", {"hz": 50}, src="test")
    assert [r["hz"] for r in L.readings("1")] == [48]
    L.send_setpoint("1", {"mode": "Balanced", "hz": 48})
    sp = L.setpoints("1")[0]
    assert sp["applied"] is None
    L.mark_applied(sp["id"])
    assert L.setpoints("1")[0]["applied"] is not None


def test_healthy_plant_follows_model():
    rows, avg = _rows()
    assert all(r["state"] == "ok" for r in rows)
    assert L.diagnose(rows, avg)[0][0] == "ok"


@pytest.mark.parametrize("dist, word", [
    ({"fouling_pct": 50}, "permeability"),
    ({"pump_wear_pct": 400}, "Pump delivers less"),
    ({"salt_passage_pct": 150}, "salt passage"),
])
def test_disturbances_are_detected(dist, word):
    rows, avg = _rows(**dist)
    assert any(word in m for _, m in L.diagnose(rows, avg))


def test_setpoint_within_limits():
    sp = L.setpoint_for("Balanced", 37250, 29.0)
    assert L.check_setpoint(sp)[0]
