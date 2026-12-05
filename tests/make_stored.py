"""Regenerate core/validation_stored.py from the project workbook (tests/data).

    python -m tests.make_stored
"""
from pathlib import Path

from core import calibration as C
from core import experiments as X
from core import validation as V

ROOT = Path(__file__).resolve().parents[1]
WB = ROOT / "tests" / "data" / "experiments_Data_1-13.xlsx"


def _block(name, res):
    keys = [k for k, _, _ in V.OUTPUTS]
    out = [f"{name} = ["]
    for r in res:
        lab = {k: (round(r.lab[k], 4) if V._ok(r.lab.get(k)) else None) for k in keys}
        sim = {k: (round(r.sim[k], 4) if V._ok(r.sim.get(k)) else None) for k in keys}
        out.append(f"    ({r.number}, {r.frequency!r}, {r.role!r}, {r.reason!r},\n"
                   f"     {lab!r},\n     {sim!r}),")
    out.append("]")
    return "\n".join(out)


def main():
    wb = X.load_workbook(WB.read_bytes())
    on = V.compare(wb, C.fit(wb, C.DEFAULT_SHARE))
    off = V.compare(wb, C.fit(wb, 0.0))
    text = ('"""Stored validation results — the model against the Exp 1–13 workbook, with\n'
            'the default calibration (STORED) and with the calibration off (STORED_OFF).\n'
            'Lets the charts show before a workbook is loaded (the workbook belongs to the\n'
            'WRC and is not in the repo). Regenerate: python -m tests.make_stored\n"""\n\n'
            + _block("STORED", on) + "\n\n" + _block("STORED_OFF", off) + "\n")
    (ROOT / "core" / "validation_stored.py").write_text(text)


if __name__ == "__main__":
    main()
