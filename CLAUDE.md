# SWRO Digital Twin — Pilot Plant (Water Research Center, Rabigh)

## Project goal
Phase-1 digital twin of a pilot seawater reverse osmosis plant with a 
SINGLE membrane element. Streamlit app with three physical blocks 
(pump, membrane, valve) coupled through a system module that solves 
the operating feed pressure.

## Primary reference
Salinas-Rodríguez et al., "Process design of reverse osmosis systems",
IWA Publishing 2021, **Chapter 9** (cited as "IWA 2021" everywhere — never "CH9").
This is the authoritative source for all RO equations, iteration
logic, and design checks. Any deviation from IWA 2021 must be flagged.

The IWA 2021 worked example (72-element, 6-per-vessel, 40% recovery plant)
is NOT our plant. We are a single element at R≈10%. Only the 
single-element solution-diffusion laws apply.

## Hardware
- Pump: Danfoss APP 11 / 1500 (axial-piston positive-displacement, code 180B3211)
  - Delivered flow Q = D·n − c·p, D = 137 cm³/rev (p. 24); leakage coefficient
    c CALIBRATED on the plant runs (core/calibration.py); calc factor k = 475 (p. 26)
  - Manufacturer line Q = 11.1·n/1500 (pp. 24–25) shown only as a reference
  - 4-pole motor, 30·f synchronous, slip 1480/1500 (p. 26) → 29.6·f;
    normal operation 60 Hz ≈ 1776 rpm (above the 1500 rpm max — flagged);
    55 Hz runs were frequency tests. No rpm reading exists at the plant.
- Membrane: Hydranautics SWC4 MAX (single element, 8"×40", 40.9 m²)
  - SR = 99.8% (99.7% min), Kw ≈ 0.99 L/m²·bar·h, Ks ≈ 0.056 L/m²·h (at 25°C)
  - Installed element is NEW: Kw at the standard-test value, no ageing
  - Salt transport CALIBRATED: Cp = Cfc·[(1 − σ) + Ks(T)/J] (IWA 2021 Step 6 +
    Spiegler–Kedem convective term); σ and plant Ks25 fitted on the 60 Hz runs
  - Max pressure drop per element 15 psi (≈1.0 bar)
- Valve: brine outlet 198-VBR-001 (NORITON 1½″, CF8M, Class 600), turned by
  hand, position NOT measured → described by its measured resistance
  K = P_brine / Q_brine² (bar per (m³/h)²); no Cv curve is assumed
- Gauges: feed = pump discharge ("HP discharge PG"), brine = brine strainer;
  measured gap between them ≈ 4.5 bar (median Exp 1–9)
- Operating target: Cf = 41,000 mg/L, T = 25 °C, R ≈ 10%

## Calibration (core/calibration.py) — part of the modelling
- Three plant parameters: pump leakage c, salt reflection σ, plant Ks25
- Run checks from measurements only: Qf ≤ D·n, (Pf+Pb)/2 − Δπ ≥ 10 bar
- runs that fail a check are REJECTED automatically
- share slider s (default 60 %): k = round(s·N) accepted runs calibrate (2 ≤ k ≤ N−1),
  60 Hz first, spread evenly over feed pressure; the rest → test. Deterministic.
- one workbook + one share for the whole app: calib_ui.py (session state), upload and
  slider in the SIDEBAR (Full system, Comparison, Validation); app.py calls
  calib_ui.refresh() every rerun
- sidebar toggle "Calibration on": OFF = data-sheet values (c = 0, σ = 1, catalogue Ks25;
  calibration.fit(wb, 0) / calibration.off()), every accepted run is a test run
- no workbook loaded → pages show core/validation_stored.py (snapshots: default share
  and calibration off; tests check them — regenerate with python -m tests.make_stored)
- core/validation.py: model vs lab for every run; drawn in experiments_page step 2
  (parity charts) and in the Full system calibration & validation section
- Fitted when a workbook is loaded on the experiments page; DEFAULT = fit of
  experiments_Data_1-13.xlsx (cal Exp 1,4,5,6,9; test Exp 11,12,13)
- Report the TEST-run accuracy, never the calibration-run accuracy, as the result
- IWA 2021 tests run with catalogue salt transport (σ = 1, catalogue Ks25)

## Repository layout
- `core/` — physics models, each block self-contained
  - `pump.py`, `membrane.py`, `valve.py` — standalone component models
  - `calibration.py` — fits the three plant parameters (c, σ, Ks25) to the workbook runs
  - `charts.py` — shared chart style and limit-zone shading for every block page
  - `system.py` — couples the three; solves the single operating pressure
  - `modes.py` — operating-mode definitions
  - `experiments.py` — reads the lab workbook (sheet "Readings")
- `*_page.py` — Streamlit UI for each block; `experiments_page.py` is
  "Full system - with Experiments" (lab vs simulation)
- `app.py` — main Streamlit entry point
- `schematic.py` — P&ID-style flow diagram

## Coding conventions
- Every physical constant is a `Spec(value, unit, what, source)`, never a bare number
- Every physics function has a docstring citing the IWA 2021 page it comes from
- Source tags: `ESS` = Hydranautics spec sheet, `IWA` = IWA 2021 Ch. 9,
  `Danfoss` = pump manufacturer manual
- Use SI units internally; convert only at the UI layer

## Run
    pip install -r requirements.txt
    streamlit run app.py

## Do not
- Change physics constants without updating the `source` field and 
  stating the new reference
- Replace the single-element formulation with the multi-element plant
  formulation from IWA 2021 — our plant is one element
- Fit model parameters to the same experiments used to judge the model
- Add new dependencies without updating `requirements.txt`

## Pump power factor (calibrated)
- P = 16.7·Q·p/k; k calibrated (calibration.calc_factor, least squares through the
  origin of measured power on 16.7·Qf·p); data sheet k = 475 (Calibration OFF).

## App shell
- Sidebar: KAU logo (assets/kau_logo.png), navigation buttons (Model / Plant data /
  Documentation), page controls, plant calibration, team names.
- home_page.py: Home (default page): plant, model accuracy on the test runs, page links, team.
- Live reading (simulation): live_page.py + core/live.py. A phone opened at
  ?device=phone&ch=CODE acts as the plant (virtual plant with fouling / pump wear /
  salt passage / noise, or manual readings) and writes readings (tags of the plant
  instrument list) every 1 s to a SQLite store (SWRO_LIVE_DB, temp dir). The app
  page reads the store: KPIs, model at the same inputs, measured vs predicted,
  alerts (band = 2 × max test-run difference, ≥ 5 %), trends, setpoints back.
- edge/edge_service.py: next step — Modbus RTU poller writing to the same store.
