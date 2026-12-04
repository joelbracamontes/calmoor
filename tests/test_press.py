import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from calmoor.press import N_EFF_FLAG_THRESHOLD, _plot_one_press_panel


def _panel(sub, min_press=800.0):
    fig, ax = plt.subplots()
    records = []
    _plot_one_press_panel(ax, sub, serial="12345", min_press=min_press, records=records)
    plt.close(fig)
    return records


def _rows(dip, sensor, press_list, diff_list, std_list, n_matched=None):
    n = len(press_list)
    return pd.DataFrame({
        "group": ["microcat"] * n, "label": ["SM"] * n, "dip": [dip] * n,
        "sensor": [sensor] * n, "ctd_press": press_list,
        "press_diff_paired": diff_list, "press_std_paired": std_list,
        "press_n_matched": n_matched if n_matched is not None else [float("nan")] * n,
    })


def test_enough_deep_stops_does_not_use_fallback():
    sub = _rows("pre", "s01", [900.0, 1000.0, 1200.0], [1.0, 1.2, 1.1], [0.3, 0.3, 0.3])
    records = _panel(sub)
    assert len(records) == 1
    assert records[0]["used_fallback"] is False


def test_fewer_than_two_deep_stops_falls_back_to_all():
    sub = _rows("pre", "s01", [900.0, 500.0, 300.0], [1.0, 2.0, 1.5], [0.3, 0.3, 0.3])
    records = _panel(sub, min_press=800.0)
    assert len(records) == 1
    assert records[0]["used_fallback"] is True
    assert records[0]["n"] == 3


def test_still_nothing_reported_with_fewer_than_two_stops_total():
    sub = _rows("pre", "s01", [900.0], [1.0], [0.3])
    records = _panel(sub)
    assert records == []


def test_n_eff_flags_a_pool_dominated_by_one_stop():
    sub = _rows("pre", "s01", [2028.0, 1522.0, 909.0], [3.3, 1.8, 4.0], [0.4, 0.12, 1.5])
    records = _panel(sub, min_press=0.0)
    assert len(records) == 1
    assert records[0]["n_eff"] < N_EFF_FLAG_THRESHOLD
    assert records[0]["dominated_by_one_stop"] is True


def test_n_eff_does_not_flag_balanced_weights():
    sub = _rows("post", "s01", [1439.0, 1063.0], [5.7, -2.2], [0.43, 0.41])
    records = _panel(sub, min_press=800.0)
    assert len(records) == 1
    assert records[0]["dominated_by_one_stop"] is False
    assert records[0]["n_eff"] > 1.9
