"""Statistical acceptance tests across independent synthetic worlds (each seed draws a
new market). Per-world coverage fluctuates (all test bonds share one valuation day), so
the assertion is on the cross-seed mean with a tolerance."""

import numpy as np
import pytest
from conftest import fast_config, small_market

from illiquid.data.schema import validate
from illiquid.pipeline import value_book

SEEDS = range(100, 106)


@pytest.fixture(scope="module")
def worlds():
    out = []
    for seed in SEEDS:
        m = small_market(seed=seed, n_issuers=140)
        res = value_book(validate(m.bonds, m.trades, m.curve), fast_config(seed=seed))
        df = res.predictions.merge(m.truth, on="isin")
        out.append(df[df["in_scope"] & ~df["no_market_data"]])
    return out


@pytest.mark.slow
@pytest.mark.parametrize(("tag", "nominal"), [("50", 0.5), ("80", 0.8), ("90", 0.9),
                                              ("95", 0.95)])  # fmt: skip
def test_mean_coverage_near_nominal(worlds, tag, nominal):
    covs = [
        np.mean((w["trade_spread_bps"] >= w[f"spread_lo_{tag}"])
                & (w["trade_spread_bps"] <= w[f"spread_hi_{tag}"]))
        for w in worlds
    ]  # fmt: skip
    assert abs(np.mean(covs) - nominal) < 0.04, covs


@pytest.mark.slow
def test_model_beats_matrix_pricing_on_illiquid_bonds(worlds):
    for w in worlds:
        il = w[w["regime"] == "illiquid"]
        model = np.mean(np.abs(il["spread_bps"] - il["fair_spread_bps"]))
        matrix = np.mean(np.abs(il["base_matrix_bps"] - il["fair_spread_bps"]))
        assert model < 0.8 * matrix


@pytest.mark.slow
def test_intervals_are_adaptive(worlds):
    """Wider intervals where errors are larger (positive rank correlation)."""
    from scipy.stats import spearmanr

    rhos = []
    for w in worlds:
        width = w["spread_hi_90"] - w["spread_lo_90"]
        err = np.abs(w["trade_spread_bps"] - w["spread_bps"])
        rhos.append(spearmanr(width, err).statistic)
    assert np.mean(rhos) > 0.15
