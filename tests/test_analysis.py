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
