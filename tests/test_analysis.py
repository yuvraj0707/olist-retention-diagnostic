"""Pure unit tests (no data needed)."""

import pytest

from ecomm.analysis_revenue import decompose


def test_decomposition_adds_up_exactly():
    d = decompose(n0=100, a0=50.0, n1=180, a1=55.0)
    assert d["volume"] + d["aov"] == pytest.approx(d["delta"])
    assert d["delta"] == pytest.approx(180 * 55.0 - 100 * 50.0)


def test_decomposition_pure_volume_growth_has_no_aov_effect():
    d = decompose(n0=100, a0=50.0, n1=200, a1=50.0)
    assert d["aov"] == pytest.approx(0)
    assert d["volume"] == pytest.approx(5000)


def test_wilson_interval_contains_estimate():
    from ecomm.analysis_delivery import wilson

    lo, hi = wilson(30, 1000)
    assert lo < 0.03 < hi
    assert 0 <= lo and hi <= 1


def test_compare_detects_obvious_difference_and_ignores_none():
    from ecomm.analysis_delivery import compare

    big = compare(500, 1000, 100, 1000)
    assert big["lo"] > 0 and big["p"] < 0.001
    none = compare(100, 1000, 100, 1000)
    assert none["lo"] < 0 < none["hi"] and none["p"] > 0.5


def test_permutation_p_is_small_for_real_difference_and_large_for_none():
    import numpy as np

    from ecomm.analysis_delivery import permutation_p

    rng = np.random.default_rng(0)
    group = np.r_[np.ones(300), np.zeros(300)]
    y_signal = np.r_[rng.random(300) < 0.5, rng.random(300) < 0.1].astype(float)
    y_noise = (rng.random(600) < 0.2).astype(float)
    assert permutation_p(y_signal, group, n_perm=500) < 0.01
    assert permutation_p(y_noise, group, n_perm=500) > 0.05


def test_min_detectable_difference_shrinks_with_sample_size():
    from ecomm.analysis_delivery import min_detectable_diff

    assert min_detectable_diff(0.02, 1000, 10000) > min_detectable_diff(0.02, 5000, 50000)
