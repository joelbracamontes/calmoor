import numpy as np
import pytest

from calmoor.fits import (
    coef_significance,
    effective_n,
    fallback_std,
    gain_only_fit,
    pooled_offset_plain,
    pooled_offset_with_threshold,
    weighted_linear_fit,
)


def test_pooled_offset_plain_equal_weights():
    result = pooled_offset_plain(diff=[1.0, 2.0, 3.0], std=[1.0, 1.0, 1.0])
    assert result["offset"] == pytest.approx(2.0)
    assert result["n"] == 3


def test_pooled_offset_plain_weights_by_inverse_variance():
    # w = [1/1^2, 1/2^2] = [1, 0.25]; offset = (1*0 + 0.25*10) / 1.25 = 2.0
    result = pooled_offset_plain(diff=[0.0, 10.0], std=[1.0, 2.0])
    assert result["offset"] == pytest.approx(2.0)


def test_pooled_offset_plain_empty_input():
    result = pooled_offset_plain(diff=[], std=[])
    assert np.isnan(result["offset"])
    assert result["n"] == 0


def test_pooled_offset_with_threshold_matches_plain_offset():
    diff, std = [0.0, 10.0], [1.0, 2.0]
    plain = pooled_offset_plain(diff, std)
    full = pooled_offset_with_threshold(diff, std, acc_ctd=0.01, acc_inst=0.02)
    assert full["offset"] == pytest.approx(plain["offset"])


def test_pooled_offset_with_threshold_is_quadrature_sum():
    # se = sqrt(1 / sum(w)) = sqrt(1 / 1.25)
    full = pooled_offset_with_threshold([0.0, 10.0], [1.0, 2.0], acc_ctd=0.01, acc_inst=0.02)
    se = np.sqrt(1.0 / 1.25)
    expected = np.sqrt(0.01**2 + 0.02**2 + se**2)
    assert full["threshold"] == pytest.approx(expected)


def test_effective_n_equal_weights_matches_count():
    assert effective_n([2.0, 2.0, 2.0, 2.0]) == pytest.approx(4.0)


def test_effective_n_one_dominant_weight_collapses_towards_one():
    # one weight 1000x the others: pool behaves like ~1 independent point
    # despite n=4 rows going in.
    n_eff = effective_n([1000.0, 1.0, 1.0, 1.0])
    assert n_eff == pytest.approx(1.0, abs=0.01)


def test_effective_n_never_exceeds_n():
    for w in ([1.0], [1.0, 2.0, 3.0], [5.0, 5.0, 0.001]):
        assert effective_n(w) <= len(w) + 1e-9


def test_effective_n_empty_input_is_nan():
    assert np.isnan(effective_n([]))


def test_pooled_offset_plain_reports_n_eff():
    result = pooled_offset_plain(diff=[1.0, 2.0, 3.0], std=[1.0, 1.0, 1.0])
    assert result["n_eff"] == pytest.approx(3.0)


def test_pooled_offset_with_threshold_reports_degraded_n_eff_for_lopsided_std():
    # one stop far more precise than the other two: n_eff should sit well
    # below the nominal n=3, matching the real dsG2 13890/pre case this was
    # modeled on (nominal n=5, n_eff ~1.2).
    result = pooled_offset_with_threshold(
        diff=[0.0057, -0.0022, -0.0042], std=[0.0004, 0.00012, 0.00125],
        acc_ctd=0.001, acc_inst=0.002,
    )
    assert result["n_eff"] < 2.0
    assert result["n"] == 3


def test_gain_only_fit_recovers_exact_gain():
    inst = np.array([1.0, 2.0, 3.0])
    ctd = 2.0 * inst
    m, rss = gain_only_fit(inst, ctd, w=np.ones(3))
    assert m == pytest.approx(2.0)
    assert rss == pytest.approx(0.0)


def test_weighted_linear_fit_recovers_exact_line():
    x = np.array([0.0, 1.0, 2.0, 3.0])
    y = 2.0 * x + 5.0
    m, b, se_m, se_b = weighted_linear_fit(x, y, w=np.ones(4))
    assert m == pytest.approx(2.0)
    assert b == pytest.approx(5.0)
    assert se_m == pytest.approx(0.0, abs=1e-9)
    assert se_b == pytest.approx(0.0, abs=1e-9)


def test_weighted_linear_fit_insufficient_dof_returns_nan_se():
    # n=2, 2 params -> dof=0 < 1, se must be nan rather than a bogus number
    m, b, se_m, se_b = weighted_linear_fit([0.0, 1.0], [1.0, 3.0], w=[1.0, 1.0])
    assert np.isnan(se_m)
    assert np.isnan(se_b)


def test_fallback_std_replaces_only_nan_entries():
    result = fallback_std([1.0, np.nan, 2.0], acc=5.0)
    np.testing.assert_array_equal(result, [1.0, 5.0, 2.0])


def test_coef_significance_t_crit_matches_known_table_values():
    # standard two-sided t-table values, p=0.05
    assert coef_significance(0, 1, n=5, n_params=2)["t_crit"] == pytest.approx(3.182, abs=0.001)
    assert coef_significance(0, 1, n=4, n_params=2)["t_crit"] == pytest.approx(4.303, abs=0.001)
    assert coef_significance(0, 1, n=100, n_params=2)["t_crit"] == pytest.approx(1.96, abs=0.03)


def test_coef_significance_flags_large_coef_relative_to_se():
    result = coef_significance(coef=0.1, se_coef=0.001, n=10, n_params=2)
    assert result["significant"] is True


def test_coef_significance_does_not_flag_coef_within_noise():
    result = coef_significance(coef=0.001, se_coef=0.01, n=10, n_params=2)
    assert result["significant"] is False


def test_coef_significance_requires_correct_t_crit_not_flat_two():
    # a coefficient 2.5x its own SE would pass a flat "abs(b) > 2*se_b" shortcut,
    # but should NOT pass a correct test at n=5 (t_crit=3.18, not 2) - this is
    # exactly the small-n over-sensitivity this function exists to fix.
    coef, se = 2.5, 1.0
    assert abs(coef) > 2 * se  # the old shortcut would call this significant
    result = coef_significance(coef, se, n=5, n_params=2)
    assert result["significant"] is False  # the correct test does not


def test_coef_significance_insufficient_dof_is_not_significant():
    result = coef_significance(coef=100.0, se_coef=0.001, n=2, n_params=2)
    assert result["significant"] is False
    assert np.isnan(result["t_crit"])
