import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
import pytest

from calmoor.temp import N_EFF_FLAG_THRESHOLD, _plot_one_temp_panel


def _panel(sub, acc_inst=0.002, min_press=800.0, check_t_dependence=False):
    fig, ax = plt.subplots()
    records = []
    _plot_one_temp_panel(ax, sub, serial="12345", acc_inst=acc_inst, sensor="s01",
                          min_press=min_press, records=records,
                          check_t_dependence=check_t_dependence)
    plt.close(fig)
    return records


def _rows(dip, press_list, diff_list, std_list, inst_temp=None, ctd_temp=None, n_matched=None):
    n = len(press_list)
    return pd.DataFrame({
        "group": ["microcat"] * n, "label": ["SM"] * n, "dip": [dip] * n,
        "bl_press": press_list, "temp_diff_paired": diff_list,
        "temp_std_paired": std_list,
        "temp_n_matched": n_matched if n_matched is not None else [float("nan")] * n,
        "inst_temp": inst_temp if inst_temp is not None else [4.0] * n,
        "ctd_temp": ctd_temp if ctd_temp is not None else [4.0] * n,
    })


def test_enough_deep_stops_does_not_use_fallback():
    sub = _rows("pre", [900.0, 1000.0, 1200.0], [0.001, 0.0012, 0.0011],
                [0.0005, 0.0005, 0.0005])
    records = _panel(sub)
    assert len(records) == 1
    assert records[0]["used_fallback"] is False


def test_fewer_than_two_deep_stops_falls_back_to_all():
    # only one stop above min_press=800; two more exist shallower - fallback should
    # pool all three rather than report nothing.
    sub = _rows("pre", [900.0, 500.0, 300.0], [0.001, 0.002, 0.0015],
                [0.0005, 0.0005, 0.0005])
    records = _panel(sub, min_press=800.0)
    assert len(records) == 1
    assert records[0]["used_fallback"] is True
    assert records[0]["n"] == 3


def test_still_nothing_reported_with_fewer_than_two_stops_total():
    sub = _rows("pre", [900.0], [0.001], [0.0005])
    records = _panel(sub)
    assert records == []


def test_n_eff_flags_a_pool_dominated_by_one_stop():
    # one stop far more precise than the other two - mirrors the real
    # dsG2 13890/pre case this feature was modeled on.
    sub = _rows("pre", [2028.0, 1522.0, 909.0], [0.0033, 0.0018, 0.0040],
                [0.0004, 0.00012, 0.0015])
    records = _panel(sub, min_press=0.0)
    assert len(records) == 1
    assert records[0]["n_eff"] < N_EFF_FLAG_THRESHOLD
    assert records[0]["dominated_by_one_stop"] is True


def test_n_eff_does_not_flag_balanced_weights():
    sub = _rows("post", [1439.0, 1063.0], [0.0057, -0.0022], [0.00043, 0.00041])
    records = _panel(sub, min_press=800.0)
    assert len(records) == 1
    assert records[0]["dominated_by_one_stop"] is False
    assert records[0]["n_eff"] > 1.9


def test_t_dependence_check_off_by_default():
    sub = _rows("pre", [900.0, 1000.0, 1200.0, 1400.0], [0.001, 0.0012, 0.0011, 0.0013],
                [0.0005] * 4)
    records = _panel(sub)  # check_t_dependence not passed -> default False
    assert "t_dependence_detected" not in records[0]


def test_t_dependence_detected_for_a_real_slope():
    # diff = 0.01 - 0.003*T exactly, tiny std -> an obvious, real T-dependent slope,
    # same shape/magnitude as the confirmed real TR1050 effect this session.
    temps = [0.8, 2.7, 4.5, 5.5, 7.1]
    diffs = [0.01 - 0.003 * t for t in temps]
    sub = _rows("pre", [900.0] * 5, diffs, [0.0002] * 5, ctd_temp=temps)
    records = _panel(sub, min_press=0.0, check_t_dependence=True)
    assert len(records) == 1
    assert records[0]["t_dependence_detected"] is True
    assert records[0]["t_dependence_slope"] == pytest.approx(-0.003, abs=1e-6)


def test_t_dependence_not_detected_for_flat_noisy_data():
    # no real relationship to ctd_temp, just scatter - should not be flagged.
    temps = [0.8, 2.7, 4.5, 5.5, 7.1]
    diffs = [0.001, -0.002, 0.0015, -0.001, 0.0008]
    sub = _rows("pre", [900.0] * 5, diffs, [0.002] * 5, ctd_temp=temps)
    records = _panel(sub, min_press=0.0, check_t_dependence=True)
    assert len(records) == 1
    assert records[0]["t_dependence_detected"] is False


def test_t_dependence_skipped_gracefully_with_too_few_points():
    sub = _rows("pre", [900.0, 1000.0], [0.001, -0.002], [0.0005, 0.0005],
                ctd_temp=[2.0, 5.0])
    records = _panel(sub, min_press=0.0, check_t_dependence=True)
    assert len(records) == 1
    assert "t_dependence_detected" not in records[0]
