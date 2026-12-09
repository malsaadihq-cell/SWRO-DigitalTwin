"""Edge service — next step of the project (not used by the simulation).

Runs on the PC at the skid. Every 1 s it polls the RS-485 bus (Modbus RTU),
converts the readings to engineering units and writes them to the same store
the app reads (core/live.py), under the tags of the bus map. It also reads the
setpoints the app saves, checks the limits and writes them to the pump drive.

    pip install pymodbus pyserial
    python -m edge.edge_service --port COM3 --channel 1234

Register numbers of the instruments come from each device's Modbus manual and
are filled in REGISTERS before use. Drive registers are those of the drive
settings (holding registers, 0-based). The valve setpoint (resistance K) is
turned into an FCV-201 position once the characteristic of the new control
valve is known; until then only the pump frequency is written.
"""
from __future__ import annotations

import argparse
import time

from core import live as L

# Modbus address of each device on the bus
ADDR = {"VFD": 1, "AI-001": 2, "AO-001": 3, "FT-101": 4, "AT-101": 5, "FT-201": 6,
        "AT-201": 7, "FT-301": 8, "AIT-301": 9, "FCV-201": 10}

# reading key → (device, register, kind); kind: "ma_bar" = 4–20 mA on AI-001 scaled
# to 0–100 bar, "float" = 32-bit float from the device manual, "x0.1" = 0.1 units
REGISTERS = {
    "hz":       ("VFD", 16129, "x0.1"),      # 16-13 output frequency, 0.1 Hz
    "kw":       ("VFD", 16099, "x0.01"),     # 16-10 power (scale per drive manual)
    "p_feed":   ("AI-001", 0, "ma_bar"),     # PT-101 on channel 0
    "p_brine":  ("AI-001", 1, "ma_bar"),     # PT-201 on channel 1
    "q_feed":   ("FT-101", None, "float"),   # register from the device manual
    "q_brine":  ("FT-201", None, "float"),
    "q_perm":   ("FT-301", None, "float"),
    "ec_feed":  ("AT-101", None, "float"),
    "t_feed":   ("AT-101", None, "float"),
    "ec_brine": ("AT-201", None, "float"),
    "ec_perm":  ("AIT-301", None, "float"),
}

CTW_RUN = 0x047C
REG_CTW, REG_REF = 49999, 50009              # control word, speed reference (0–16384)
MAX_HZ = 60.0                                 # drive parameter 3-03 Max reference


def _ma_to_bar(raw: int) -> float:
    ma = raw / 1000.0                         # module returns µA (check the manual)
    return (ma - 4.0) / 16.0 * 100.0


def read_all(client) -> dict | None:
    out = {}
    for key, (dev, reg, kind) in REGISTERS.items():
        if reg is None:
            return None                       # register not filled in yet
        unit = ADDR[dev]
        if kind == "float":
            rr = client.read_holding_registers(reg, count=2, slave=unit)
            out[key] = client.convert_from_registers(
                rr.registers, data_type=client.DATATYPE.FLOAT32)
        else:
            rr = client.read_holding_registers(reg, count=1, slave=unit)
            v = rr.registers[0]
            out[key] = (_ma_to_bar(v) if kind == "ma_bar" else
                        v * 0.1 if kind == "x0.1" else v * 0.01)
    return out


def write_speed(client, hz: float) -> None:
    ref = int(max(0.0, min(hz / MAX_HZ, 1.0)) * 16384)
    client.write_register(REG_CTW, CTW_RUN, slave=ADDR["VFD"])
    client.write_register(REG_REF, ref, slave=ADDR["VFD"])


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", required=True)
    ap.add_argument("--channel", required=True)
    a = ap.parse_args()
    from pymodbus.client import ModbusSerialClient
    client = ModbusSerialClient(port=a.port, baudrate=19200, parity="E", stopbits=1,
                                bytesize=8, timeout=0.5)
    client.connect()
    hz_set = None
    while True:
        t0 = time.time()
        rd = read_all(client)
        if rd:
            L.send_reading(a.channel, rd, src="edge service")
        new = [s for s in L.setpoints(a.channel, 1) if not s["applied"]]
        if new:
            ok, _ = L.check_setpoint(new[0])
            if ok:
                hz_set = new[0]["hz"]
                L.mark_applied(new[0]["id"])
        if hz_set is not None:
            write_speed(client, hz_set)       # re-sent every cycle (drive timeout 1 s)
        time.sleep(max(0.0, 1.0 - (time.time() - t0)))


if __name__ == "__main__":
    main()
