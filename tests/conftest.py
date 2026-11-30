"""Shared fixtures: a tiny synthetic caldip output tree, matching the real
outputs_uncertainty/*_detailed_statistics.csv column schema."""
import pandas as pd
import pytest

from calmoor import extract_stats as es

_COLUMNS = [
    "serial", "instrument_type", "bl_press", "stop",
    "temp_diff", "temp_std", "temp_diff_paired", "temp_std_paired",
    "temp_n_matched", "temp_n_dropped",
    "cond_diff", "cond_std", "cond_diff_paired", "cond_std_paired",
    "cond_n_matched", "cond_n_dropped",
    "press_diff", "press_std", "press_diff_paired", "press_std_paired",
    "press_n_matched", "press_n_dropped",
    "temp_status", "cond_status", "press_status",
    "temp_flag", "cond_flag", "press_flag",
    "date", "time_start", "time_end", "time", "t_start", "t_end",
    "ctd_temp", "ctd_cond", "ctd_press",
    "inst_temp", "inst_cond", "inst_press",
    "N", "label",
]

# (serial, bl_press, temp_diff, cond_diff, press_diff, N, label)
_ROWS_S01 = [
    ("13874", 500, 0.010, -0.020, 1.0, 10, "TR1050"),
    ("7514", 1000, 0.020, 0.030, -0.5, 12, "SBE37"),
]
_ROWS_S02 = [
    ("13874", 500, 0.015, -0.021, 1.1, 10, "TR1050"),
    ("7514", 1000, 0.025, 0.031, -0.6, 12, "SBE37"),
]


def _row(serial, bl_press, temp_diff, cond_diff, press_diff, n, label):
    """One synthetic data row - only the columns tests actually check carry
    real values, everything else is a plausible filler value."""
    return {
        "serial": serial, "instrument_type": "microcat", "bl_press": bl_press, "stop": 1,
        "temp_diff": temp_diff, "temp_std": 0.001, "temp_diff_paired": temp_diff, "temp_std_paired": 0.001,
        "temp_n_matched": n, "temp_n_dropped": 0,
        "cond_diff": cond_diff, "cond_std": 0.001, "cond_diff_paired": cond_diff, "cond_std_paired": 0.001,
        "cond_n_matched": n, "cond_n_dropped": 0,
        "press_diff": press_diff, "press_std": 0.1, "press_diff_paired": press_diff, "press_std_paired": 0.1,
        "press_n_matched": n, "press_n_dropped": 0,
        "temp_status": "T OK", "cond_status": "C OK", "press_status": "P OK",
        "temp_flag": 1, "cond_flag": 1, "press_flag": 1,
        "date": "2026-03-30", "time_start": "21:58:43", "time_end": "22:00:43",
        "time": "2026-03-30 21:59:43", "t_start": "2026-03-30 21:58:43", "t_end": "2026-03-30 22:00:43",
        "ctd_temp": 2.72, "ctd_cond": 32.22, "ctd_press": bl_press,
        "inst_temp": 2.72 + temp_diff, "inst_cond": 32.22 + cond_diff, "inst_press": bl_press + press_diff,
        "N": n, "label": label,
    }


@pytest.fixture
def caldip_tree(tmp_path, monkeypatch):
    """A synthetic {CALDIP_BASE}/{year}/outputs_uncertainty/{cast}_{sensor}_detailed_statistics.csv
    tree with two years ("2026_1", "2026_2") and two sensors (s01, s02) for year
    2026_1, one sensor (s01) for 2026_2 - covers pre/post stacking and
    sensor="both" stacking."""
    out = tmp_path / "2026_1" / "outputs_uncertainty"
    out.mkdir(parents=True)
    pd.DataFrame([_row(*r) for r in _ROWS_S01], columns=_COLUMNS).to_csv(
        out / "castA_s01_detailed_statistics.csv", index=False
    )
    pd.DataFrame([_row(*r) for r in _ROWS_S02], columns=_COLUMNS).to_csv(
        out / "castA_s02_detailed_statistics.csv", index=False
    )
    out = tmp_path / "2026_2" / "outputs_uncertainty"
    out.mkdir(parents=True)
    post_rows = [
        ("13874", 500, 0.050, -0.040, 2.0, 11, "TR1050"),
        ("7514", 1000, 0.040, 0.050, -0.7, 13, "SBE37"),
    ]
    pd.DataFrame([_row(*r) for r in post_rows], columns=_COLUMNS).to_csv(
        out / "castA_s01_detailed_statistics.csv", index=False
    )

    monkeypatch.setattr(es, "CALDIP_BASE", tmp_path)
    return tmp_path
