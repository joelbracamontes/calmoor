import numpy as np
import pytest

from calmoor.fits import (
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
