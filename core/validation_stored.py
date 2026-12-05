"""Stored validation results — the model against the Exp 1–13 workbook at the
default calibration share. Lets the Validation charts show before a workbook
is loaded (the workbook itself belongs to the WRC and is not in the repo)."""

# Snapshot of compare() for experiments_Data_1-13.xlsx at the default share
# (calibration = DEFAULT). Shown while no workbook is loaded; regenerate with
# tests/test_validation.py::test_stored_matches_workbook if the model changes.
STORED = [
    (1, 60.0, 'calibration', '',
     {'operating_pressure': 58.9502, 'feed_flow': 13.95, 'permeate_flow': 0.95, 'recovery': 6.81, 'permeate_tds': 338.0, 'power': 26.87, 'sec': 28.2842},
     {'operating_pressure': 55.0648, 'feed_flow': 14.0427, 'permeate_flow': 1.01, 'recovery': 7.1926, 'permeate_tds': 308.0388, 'power': 27.1861, 'sec': 26.9161}),
    (2, 60.0, 'excluded', 'measured feed flow 18.17 m³/h is above the geometric flow D·n = 14.60 m³/h',
     {'operating_pressure': 39.9896, 'feed_flow': 18.17, 'permeate_flow': 0.17, 'recovery': 0.9356, 'permeate_tds': 859.5, 'power': 23.75, 'sec': 139.7059},
     {'operating_pressure': 26.3377, 'feed_flow': 14.3328, 'permeate_flow': 0.0, 'recovery': 0.0, 'permeate_tds': 0.0, 'power': 13.2718, 'sec': None}),
    (3, 60.0, 'excluded', 'measured net driving pressure 8.9 bar is below 10 bar',
     {'operating_pressure': 40.6791, 'feed_flow': 14.2, 'permeate_flow': 0.2, 'recovery': 1.4085, 'permeate_tds': 680.5, 'power': 18.88, 'sec': 94.4},
     {'operating_pressure': 40.1294, 'feed_flow': 14.1935, 'permeate_flow': 0.3656, 'recovery': 2.5759, 'permeate_tds': 592.0905, 'power': 20.0251, 'sec': 54.7717}),
    (4, 60.0, 'calibration', '',
     {'operating_pressure': 45.0228, 'feed_flow': 14.28, 'permeate_flow': 0.53, 'recovery': 3.7115, 'permeate_tds': 448.0, 'power': 21.01, 'sec': 39.6415},
     {'operating_pressure': 44.8249, 'feed_flow': 14.1461, 'permeate_flow': 0.5673, 'recovery': 4.01, 'permeate_tds': 433.2302, 'power': 22.2935, 'sec': 39.3006}),
    (5, 60.0, 'calibration', '',
     {'operating_pressure': 51.7107, 'feed_flow': 14.1, 'permeate_flow': 0.85, 'recovery': 6.0284, 'permeate_tds': 334.0, 'power': 23.83, 'sec': 28.0353},
     {'operating_pressure': 51.7179, 'feed_flow': 14.0765, 'permeate_flow': 0.8733, 'recovery': 6.2042, 'permeate_tds': 330.8541, 'power': 25.5952, 'sec': 29.3074}),
    (6, 60.0, 'calibration', '',
     {'operating_pressure': 60.3291, 'feed_flow': 13.9, 'permeate_flow': 1.4, 'recovery': 10.0719, 'permeate_tds': 257.05, 'power': 27.0, 'sec': 19.2857},
     {'operating_pressure': 61.3742, 'feed_flow': 13.979, 'permeate_flow': 1.3624, 'recovery': 9.746, 'permeate_tds': 274.384, 'power': 30.1637, 'sec': 22.1403}),
    (7, 60.0, 'excluded', 'measured feed flow 14.70 m³/h is above the geometric flow D·n = 14.60 m³/h',
     {'operating_pressure': 64.8107, 'feed_flow': 14.7, 'permeate_flow': 1.45, 'recovery': 9.8639, 'permeate_tds': 238.75, 'power': 29.0, 'sec': 20.0},
     {'operating_pressure': 60.1372, 'feed_flow': 13.9915, 'permeate_flow': 1.2649, 'recovery': 9.0402, 'permeate_tds': 279.3701, 'power': 29.5821, 'sec': 23.3877}),
    (8, 60.0, 'excluded', 'measured net driving pressure 5.5 bar is below 10 bar',
     {'operating_pressure': 37.2317, 'feed_flow': 14.15, 'permeate_flow': 0.15, 'recovery': 1.0601, 'permeate_tds': 1015.0, 'power': 17.5, 'sec': 116.6667},
     {'operating_pressure': 37.4479, 'feed_flow': 14.2206, 'permeate_flow': 0.2475, 'recovery': 1.7401, 'permeate_tds': 805.9203, 'power': 18.7227, 'sec': 75.6621}),
    (9, 60.0, 'calibration', '',
     {'operating_pressure': 46.5396, 'feed_flow': 14.155, 'permeate_flow': 0.655, 'recovery': 4.6273, 'permeate_tds': 392.35, 'power': 21.4, 'sec': 32.6718},
     {'operating_pressure': 46.459, 'feed_flow': 14.1296, 'permeate_flow': 0.6423, 'recovery': 4.5456, 'permeate_tds': 395.6516, 'power': 23.0793, 'sec': 35.9334}),
    (10, 55.0, 'excluded', 'measured feed flow 13.65 m³/h is above the geometric flow D·n = 13.38 m³/h',
     {'operating_pressure': 59.2949, 'feed_flow': 13.65, 'permeate_flow': 1.15, 'recovery': 8.4249, 'permeate_tds': 323.0, 'power': 23.1, 'sec': 20.087},
     {'operating_pressure': 52.2162, 'feed_flow': 12.8549, 'permeate_flow': 0.8847, 'recovery': 6.8823, 'permeate_tds': 331.0425, 'power': 23.5992, 'sec': 26.6744}),
    (11, 55.0, 'test', '',
     {'operating_pressure': 51.7107, 'feed_flow': 12.55, 'permeate_flow': 0.85, 'recovery': 6.7729, 'permeate_tds': 366.0, 'power': 21.0, 'sec': 24.7059},
     {'operating_pressure': 53.562, 'feed_flow': 12.8413, 'permeate_flow': 0.9573, 'recovery': 7.4548, 'permeate_tds': 319.6794, 'power': 24.1818, 'sec': 25.2606}),
    (12, 55.0, 'test', '',
     {'operating_pressure': 64.8107, 'feed_flow': 12.675, 'permeate_flow': 1.425, 'recovery': 11.2426, 'permeate_tds': 278.25, 'power': 25.8, 'sec': 18.1053},
     {'operating_pressure': 63.9583, 'feed_flow': 12.7363, 'permeate_flow': 1.4029, 'recovery': 11.0146, 'permeate_tds': 267.3647, 'power': 28.6394, 'sec': 20.4151}),
    (13, 55.0, 'test', '',
     {'operating_pressure': 44.8159, 'feed_flow': 13.04, 'permeate_flow': 0.54, 'recovery': 4.1411, 'permeate_tds': 459.25, 'power': 18.5, 'sec': 34.2593},
     {'operating_pressure': 44.8259, 'feed_flow': 12.9295, 'permeate_flow': 0.585, 'recovery': 4.5244, 'permeate_tds': 431.2578, 'power': 20.3767, 'sec': 34.8327}),
]
