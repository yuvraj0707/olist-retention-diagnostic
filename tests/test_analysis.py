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


def test_normalize_strips_accents_case_and_punctuation():
    from ecomm.analysis_reviews import normalize

    assert normalize("  NÃO recebí o produto!!! ") == "nao recebi o produto"
    assert normalize(None) == ""
    assert normalize(float("nan")) == ""


def test_theme_tagger_finds_clear_cases():
    from ecomm.analysis_reviews import normalize, tag_themes

    assert "Never arrived / not received" in tag_themes(normalize("Não recebi o produto"))
    assert "Late delivery" in tag_themes(normalize("Muita demora na entrega"))
    assert "Defective or damaged" in tag_themes(normalize("Chegou quebrado"))
    assert "Missing or partial" in tag_themes(normalize("Recebi apenas uma unidade"))


def test_theme_tagger_known_false_positives_stay_fixed():
    from ecomm.analysis_reviews import normalize, tag_themes

    assert "Missing or partial" not in tag_themes(normalize("Falta de compromisso"))
    assert "Never arrived / not received" not in tag_themes(
        normalize("O produto não veio funcionando")
    )
    assert "Refund or return" not in tag_themes(normalize("Vou fazer uma reclamação"))
    assert tag_themes(normalize("Adorei, recomendo")) == []


def test_time_split_is_disjoint_complete_and_ordered():
    import pandas as pd

    from ecomm.analysis_reviews import time_split

    df = pd.DataFrame({"purchased_at": pd.date_range("2017-01-01", "2018-08-31", freq="7D")})
    tr, va, te = time_split(df)
    assert len(tr) + len(va) + len(te) == len(df)
    assert tr["purchased_at"].max() < va["purchased_at"].min()
    assert va["purchased_at"].max() < te["purchased_at"].min()


def test_bootstrap_ap_interval_is_ordered_and_reproducible():
    import numpy as np

    from ecomm.analysis_reviews import boot_ap

    rng = np.random.default_rng(0)
    y = rng.integers(0, 2, 400)
    p = np.clip(y * 0.4 + rng.random(400) * 0.6, 0, 1)
    lo, hi = boot_ap(y, p, n=200)
    assert 0 <= lo <= hi <= 1
    assert (lo, hi) == boot_ap(y, p, n=200)


def test_capture_and_lift_on_a_perfect_and_a_blind_ranking():
    import numpy as np

    from ecomm.analysis_repeat_model import capture_at, lift_at

    y = np.array([1] * 10 + [0] * 90)
    perfect = np.concatenate([np.ones(10), np.zeros(90)])
    assert capture_at(y, perfect, 0.10) == 1.0
    assert lift_at(y, perfect, 0.10) == 10.0
    flat = np.zeros(100)  # ties broken by position: the first 10 are the positives here
    assert capture_at(y, flat, 0.5) == 1.0
    reverse = np.concatenate([np.zeros(10), np.ones(90)])
    assert capture_at(y, reverse, 0.10) == 0.0


def test_model_time_split_is_disjoint_and_ordered():
    import pandas as pd

    from ecomm.analysis_repeat_model import time_split

    df = pd.DataFrame({"delivered_at": pd.date_range("2017-01-01", "2018-02-28", freq="3D")})
    tr, va, te = time_split(df)
    assert len(tr) + len(va) + len(te) == len(df)
    assert tr["delivered_at"].max() < va["delivered_at"].min() <= va["delivered_at"].max()
    assert va["delivered_at"].max() < te["delivered_at"].min()


def test_sample_size_matches_statsmodels_and_grows_for_small_effects():
    from statsmodels.stats.power import NormalIndPower
    from statsmodels.stats.proportion import proportion_effectsize

    from ecomm.ab_design import n_per_arm

    ours = n_per_arm(0.10, 0.02)
    ref = NormalIndPower().solve_power(
        proportion_effectsize(0.12, 0.10), alpha=0.05, power=0.8, ratio=1
    )
    assert abs(ours - ref) / ref < 0.03
    assert n_per_arm(0.02, 0.002) > n_per_arm(0.02, 0.005) > n_per_arm(0.02, 0.01)
    assert n_per_arm(0.02, 0.005, power=0.9) > n_per_arm(0.02, 0.005, power=0.8)


def test_break_even_and_srm():
    from ecomm.ab_design import break_even_uplift, srm_p

    assert break_even_uplift(1.0, 0.25, 100.0) == pytest.approx(0.04)
    assert srm_p(5000, 5010) > 0.5
    assert srm_p(5000, 5600) < 0.001


def test_simulation_power_and_peeking_behave_and_are_reproducible():
    from ecomm.ab_design import simulated_peeking, simulated_power

    assert simulated_power(0.02, 0.0, 4000, sims=2000) < 0.09
    assert simulated_power(0.02, 0.02, 4000, sims=2000) > 0.9
    naive = simulated_peeking(0.02, 5000, 5, 0.05, sims=2000)
    corrected = simulated_peeking(0.02, 5000, 5, 0.01, sims=2000)
    assert naive > corrected and corrected < 0.07
    assert simulated_power(0.02, 0.01, 3000, sims=500) == simulated_power(
        0.02, 0.01, 3000, sims=500
    )
