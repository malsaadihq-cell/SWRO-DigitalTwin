"""Live reading — plant readings in, analysis out.

The readings follow the instrument list and bus map of the plant design
(tags PT-101, FT-101, AT-101, PT-201, FT-201, AT-201, FT-301, AIT-301 and the
pump drive). A sender (the edge service at the skid, or here a phone acting
as the plant) writes readings to a store; the app reads the store and treats
each reading as the plant:

    reading → derived values and KPIs → model at the same inputs →
    measured vs predicted → alerts → setpoints back to the sender

Store: one SQLite file shared by every session of the app. Readings and
setpoints are kept per channel (a short code that pairs one sender with one
app screen).

Pure Python: no Streamlit.
"""
from __future__ import annotations

import dataclasses
import json
import os
import random
import sqlite3
import tempfile
import threading
import time

from core import calibration as C
from core import membrane
from core import modes as M
from core import system as S

DB_PATH = os.environ.get("SWRO_LIVE_DB", os.path.join(tempfile.gettempdir(), "swro_live.db"))
KEEP = 2000                       # readings kept per channel
LOCK = threading.Lock()           # model calls that change module state run one at a time

# EC → TDS factors used for the plant workbook (feed and brine 0.66, permeate 0.50)
K_FEED, K_BRINE, K_PERM = 0.66, 0.66, 0.50
AREA = membrane.p("area")

# tag, key, label, unit
TAGS = [
    ("VFD",     "hz",         "Pump drive frequency",   "Hz"),
    ("VFD",     "kw",         "Pump drive power",       "kW"),
    ("PT-101",  "p_feed",     "Feed pressure",          "bar"),
    ("PT-201",  "p_brine",    "Brine pressure",         "bar"),
    ("FT-101",  "q_feed",     "Feed flow",              "m³/h"),
    ("FT-201",  "q_brine",    "Brine flow",             "m³/h"),
    ("FT-301",  "q_perm",     "Permeate flow",          "m³/h"),
    ("AT-101",  "ec_feed",    "Feed conductivity",      "mS/cm"),
    ("AT-101",  "t_feed",     "Feed temperature",       "°C"),
    ("AT-201",  "ec_brine",   "Brine conductivity",     "mS/cm"),
    ("AIT-301", "ec_perm",    "Permeate conductivity",  "µS/cm"),
]
KEYS = [t[1] for t in TAGS]

# compared outputs: key, label, unit
COMPARE = [
    ("p_feed", "Feed pressure", "bar"),
    ("q_feed", "Feed flow", "m³/h"),
    ("q_perm", "Permeate flow", "m³/h"),
    ("tds_perm", "Permeate TDS", "mg/L"),
    ("kw", "Pump power", "kW"),
]

# plant limits checked on every reading (pump envelope, element envelope)
P_MIN, P_MAX = 30.0, 70.0
BRINE_MIN = M.BRINE_MIN
RATIO_MIN = 5.0


# ---------------------------------------------------------------------
# Store
# ---------------------------------------------------------------------
def _db():
    con = sqlite3.connect(DB_PATH, timeout=5)
    con.execute("CREATE TABLE IF NOT EXISTS readings (id INTEGER PRIMARY KEY AUTOINCREMENT, "
                "ch TEXT, ts REAL, src TEXT, data TEXT)")
    con.execute("CREATE TABLE IF NOT EXISTS setpoints (id INTEGER PRIMARY KEY AUTOINCREMENT, "
                "ch TEXT, ts REAL, data TEXT, applied REAL)")
    con.execute("CREATE INDEX IF NOT EXISTS ix_r ON readings (ch, id)")
    return con


def new_channel() -> str:
    return f"{random.randint(1000, 9999)}"


def send_reading(ch: str, reading: dict, src: str = "phone") -> None:
    con = _db()
    with con:
        con.execute("INSERT INTO readings (ch, ts, src, data) VALUES (?, ?, ?, ?)",
                    (ch, time.time(), src, json.dumps(reading)))
        con.execute("DELETE FROM readings WHERE ch = ? AND id <= "
                    "(SELECT MAX(id) FROM readings WHERE ch = ?) - ?", (ch, ch, KEEP))
    con.close()


def readings(ch: str, n: int = 120) -> list[dict]:
    """Last n readings, oldest first: dicts with id, ts, src and the tag keys."""
    con = _db()
    rows = con.execute("SELECT id, ts, src, data FROM readings WHERE ch = ? "
                       "ORDER BY id DESC LIMIT ?", (ch, n)).fetchall()
    con.close()
    return [dict(id=i, ts=ts, src=src, **json.loads(d)) for i, ts, src, d in reversed(rows)]


def clear(ch: str) -> None:
    con = _db()
    with con:
        con.execute("DELETE FROM readings WHERE ch = ?", (ch,))
        con.execute("DELETE FROM setpoints WHERE ch = ?", (ch,))
    con.close()


def send_setpoint(ch: str, sp: dict) -> None:
    con = _db()
    with con:
        con.execute("INSERT INTO setpoints (ch, ts, data, applied) VALUES (?, ?, ?, NULL)",
                    (ch, time.time(), json.dumps(sp)))
    con.close()


def setpoints(ch: str, n: int = 5) -> list[dict]:
    """Last n setpoints, newest first."""
    con = _db()
    rows = con.execute("SELECT id, ts, data, applied FROM setpoints WHERE ch = ? "
                       "ORDER BY id DESC LIMIT ?", (ch, n)).fetchall()
    con.close()
    return [dict(id=i, ts=ts, applied=a, **json.loads(d)) for i, ts, d, a in rows]


def mark_applied(sp_id: int) -> None:
    con = _db()
    with con:
        con.execute("UPDATE setpoints SET applied = ? WHERE id = ?", (time.time(), sp_id))
    con.close()


# ---------------------------------------------------------------------
# Virtual plant (the phone acting as the plant)
# ---------------------------------------------------------------------
@dataclasses.dataclass
class PlantState:
    hz: float = 48.0
    valve_k: float = 0.53           # ≈ Balanced setpoint at the median feed
    feed_tds: float = 37250.0
    temperature: float = 29.0
    noise_pct: float = 1.0          # measurement noise, 1 σ, % of reading
    fouling_pct: float = 0.0        # water permeability loss, %
    pump_wear_pct: float = 0.0      # extra pump leakage, %
    salt_passage_pct: float = 0.0   # extra salt passage, %


def plant_solve(ps: PlantState) -> S.SystemResult:
    """Solve the plant with the disturbances applied (the 'real' plant of the simulation)."""
    with LOCK:
        cal = C.current()
        kw25 = membrane.KW25
        try:
            C.use(dataclasses.replace(cal, leak_coeff=cal.leak_coeff * (1 + ps.pump_wear_pct / 100)))
            membrane.KW25 = kw25 * (1 - ps.fouling_pct / 100)
            return S.simulate(ps.hz, ps.valve_k, ps.feed_tds, ps.temperature,
                              salt_passage=1 + ps.salt_passage_pct / 100)
        finally:
            membrane.KW25 = kw25
            C.use(cal)


def virtual_reading(ps: PlantState, rng: random.Random | None = None) -> dict:
    """One set of instrument readings from the virtual plant, with noise."""
    rng = rng or random
    r = plant_solve(ps)

    def n(x):
        return x * (1 + rng.gauss(0, ps.noise_pct / 100))

    return {
        "hz": round(ps.hz, 1),
        "kw": round(n(r.power), 2),
        "p_feed": round(n(r.operating_pressure), 2),
        "p_brine": round(n(r.valve_back_pressure), 2),
        "q_feed": round(n(r.feed_flow), 3),
        "q_brine": round(n(r.brine_flow), 3),
        "q_perm": round(n(r.permeate_flow), 4),
        "ec_feed": round(n(ps.feed_tds / K_FEED / 1000), 2),
        "t_feed": round(ps.temperature + rng.gauss(0, 0.05), 2),
        "ec_brine": round(n(r.brine_tds / K_BRINE / 1000), 2),
        "ec_perm": round(n(r.permeate_tds / K_PERM), 1),
    }


# ---------------------------------------------------------------------
# Analysis of one reading
# ---------------------------------------------------------------------
def derived(rd: dict) -> dict:
    """Values and KPIs from the readings alone."""
    qf, qb, qp = rd["q_feed"], rd["q_brine"], rd["q_perm"]
    cf = rd["ec_feed"] * 1000 * K_FEED
    cb = rd["ec_brine"] * 1000 * K_BRINE
    cp = rd["ec_perm"] * K_PERM
    return dict(
        tds_feed=cf, tds_brine=cb, tds_perm=cp,
        recovery=100 * qp / qf if qf else 0.0,
        flux=qp * 1000 / AREA,
        rejection=100 * (1 - cp / cf) if cf else 0.0,
        sec=rd["kw"] / qp if qp else float("inf"),
        valve_k=rd["p_brine"] / qb ** 2 if qb else float("nan"),
        flow_balance=100 * (qp + qb - qf) / qf if qf else 0.0,
        ratio=qb / qp if qp else float("inf"),
        qp_ok=qp > 0,
    )


def predict(rd: dict) -> S.SystemResult:
    """Model at the reading's own inputs: drive frequency, valve resistance, feed TDS, T."""
    d = derived(rd)
    with LOCK:
        return S.simulate(rd["hz"], d["valve_k"], d["tds_feed"], rd["t_feed"])


def predicted_values(r: S.SystemResult) -> dict:
    return dict(p_feed=r.operating_pressure, q_feed=r.feed_flow, q_perm=r.permeate_flow,
                tds_perm=r.permeate_tds, kw=r.power, p_brine=r.valve_back_pressure,
                recovery=100 * r.recovery, sec=r.sec)


def bands(results) -> dict:
    """Alert band per output: twice the largest test-run difference of the validation,
    at least 5 %."""
    from core import validation as V
    key = {"p_feed": "operating_pressure", "q_feed": "feed_flow", "q_perm": "permeate_flow",
           "tds_perm": "permeate_tds", "kw": "power"}
    out = {}
    for k, vk in key.items():
        m = V.max_abs_error(results, "test", vk)
        out[k] = max(5.0, 2 * m) if m is not None else 15.0
    return out


def compare(rd: dict, pred: dict, band: dict) -> list[dict]:
    d = derived(rd)
    meas = dict(rd, tds_perm=d["tds_perm"])
    rows = []
    for k, label, unit in COMPARE:
        m, p = meas[k], pred[k]
        dev = 100 * (m - p) / p if p else 0.0
        state = "ok" if abs(dev) <= band[k] else "alert"
        rows.append(dict(key=k, label=label, unit=unit, measured=m, predicted=p,
                         dev=dev, band=band[k], state=state))
    return rows


def diagnose(rows: list[dict], rd: dict) -> list[tuple[str, str]]:
    """(level, message) from the deviations and the plant limits."""
    dev = {r["key"]: r for r in rows}
    d = derived(rd)
    msgs = []
    if dev["q_feed"]["state"] == "alert" and dev["q_feed"]["dev"] < 0:
        msgs.append(("warn", "Pump delivers less flow than the model at this frequency and "
                             "pressure — pump wear or internal leakage."))
    if dev["q_perm"]["state"] == "alert" and dev["q_perm"]["dev"] < 0 \
            and dev["p_feed"]["state"] == "ok":
        msgs.append(("warn", "Permeate flow is below the model at the same pressure — lower "
                             "membrane permeability (fouling or scaling)."))
    if dev["tds_perm"]["state"] == "alert" and dev["tds_perm"]["dev"] > 0:
        msgs.append(("warn", "Permeate salinity is above the model — higher salt passage "
                             "(membrane or seal)."))
    if dev["kw"]["state"] == "alert" and dev["kw"]["dev"] > 0:
        msgs.append(("warn", "Pump power is above the model — lower pump efficiency."))
    if abs(d["flow_balance"]) > 5:
        msgs.append(("warn", f"Flow balance off by {d['flow_balance']:+.1f} %: "
                             "FT-101 ≠ FT-201 + FT-301 — check the flow meters."))
    if not (P_MIN <= rd["p_feed"] <= P_MAX):
        msgs.append(("alarm", f"Feed pressure {rd['p_feed']:.1f} bar outside "
                              f"{P_MIN:.0f}–{P_MAX:.0f} bar."))
    if rd["q_brine"] < BRINE_MIN:
        msgs.append(("alarm", f"Brine flow {rd['q_brine']:.2f} m³/h below "
                              f"{BRINE_MIN:.1f} m³/h."))
    if d["ratio"] < RATIO_MIN:
        msgs.append(("alarm", f"Brine/permeate ratio {d['ratio']:.1f} below {RATIO_MIN:.0f}."))
    if not msgs:
        msgs.append(("ok", "Plant follows the model; all readings inside the limits."))
    return msgs


# ---------------------------------------------------------------------
# Setpoints from the twin
# ---------------------------------------------------------------------
def setpoint_for(mode: str, feed_tds: float, temperature: float,
                 target_pct: float = 10.0) -> dict:
    with LOCK:
        f, k, r, note = M.recommend(mode, feed_tds, temperature, target_pct)
    return dict(mode=mode, hz=round(f, 1), valve_k=round(k, 4),
                p_feed=r.operating_pressure, q_perm=r.permeate_flow,
                recovery=100 * r.recovery, sec=r.sec, q_brine=r.brine_flow,
                ok=bool(M.feasible(r)), note=note)


def check_setpoint(sp: dict) -> tuple[bool, str]:
    """Edge-side limit check before a setpoint is applied."""
    if not (P_MIN <= sp["p_feed"] <= P_MAX):
        return False, f"predicted feed pressure {sp['p_feed']:.1f} bar outside {P_MIN:.0f}–{P_MAX:.0f} bar"
    if sp["q_brine"] < BRINE_MIN:
        return False, f"predicted brine flow {sp['q_brine']:.2f} m³/h below {BRINE_MIN:.1f}"
    return True, "within limits"


def average(rds: list[dict], n: int = 10) -> dict | None:
    """Mean of the last n readings (smooths the instrument noise)."""
    rds = [r for r in rds[-n:] if all(r.get(k) is not None for k in KEYS)]
    if not rds:
        return None
    return {k: sum(r[k] for r in rds) / len(rds) for k in KEYS}
