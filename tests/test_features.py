"""Leakage invariants of the feature engine."""

import copy

import numpy as np
import pandas as pd
import pytest

from illiquid.features import FEATURES, FeatureBuilder
from illiquid.panel import MarketPanel


@pytest.fixture(scope="module")
def panel(data):
    return MarketPanel(data)


def _queries(fb, rng, n=400, min_day=25):
    d, b = np.nonzero(fb.T)
    keep = d >= min_day
    pick = rng.choice(np.flatnonzero(keep), size=min(n, keep.sum()), replace=False)
    return b[pick], d[pick]


def _with_spreads(panel, fn):
    p2 = copy.copy(panel)
    p2.spread = fn(panel.spread.copy())
    p2.single = fn(panel.single.copy())
    return p2


def test_no_look_ahead(panel):
    """Features for day d must not change when everything from day d onwards is replaced."""
    rng = np.random.default_rng(1)
    fb = FeatureBuilder(panel)
    b, d = _queries(fb, rng)
    base = fb.build(b, d)
    for cut in np.unique(d)[:15]:
        m = d == cut

        def scramble(a, cut=cut):
            a[cut:] = np.where(np.isfinite(a[cut:]), rng.normal(0, 500, a[cut:].shape), np.nan)
            return a

        fb2 = FeatureBuilder(_with_spreads(panel, scramble))
        pd.testing.assert_frame_equal(base[m].reset_index(drop=True),
                                      fb2.build(b[m], d[m]).reset_index(drop=True))  # fmt: skip


def test_peer_statistics_are_leave_one_out(panel):
    """Changing the query bond's own history must not move its anchor or peer counts."""
    rng = np.random.default_rng(2)
    fb = FeatureBuilder(panel)
    b, d = _queries(fb, rng, n=60)
    for bi, di in zip(b, d, strict=True):

        def shift_own(a, bi=bi):
            a[:, bi] = a[:, bi] + 250.0
            return a

        fb2 = FeatureBuilder(_with_spreads(panel, shift_own))
        x1, x2 = fb.build([bi], [di]), fb2.build([bi], [di])
        for col in ("anchor", "bucket_n", "rating_n", "issuer_n", "secrat_n", "sector_n"):
            assert x1[col].iloc[0] == pytest.approx(x2[col].iloc[0], nan_ok=True), col


def test_embargo_hides_own_recent_trades(panel):
    rng = np.random.default_rng(3)
    fb = FeatureBuilder(panel)
    b, d = _queries(fb, rng, n=60, min_day=60)
    e = 30
    base = fb.build(b, d, embargo=e)
    for i, (bi, di) in enumerate(zip(b, d, strict=True)):

        def hide(a, bi=bi, di=di):
            a[di - e : di, bi] = np.nan
            return a

        x = FeatureBuilder(_with_spreads(panel, hide)).build([bi], [di], embargo=e)
        own = ["own_resid", "own_days", "own_n", "own_mean_resid", "own_mean_n"]
        np.testing.assert_allclose(x[own].to_numpy(float), base[own].iloc[[i]].to_numpy(float))
        assert np.all(base["own_days"].fillna(np.inf) > e)


def test_feature_frame_contract(panel):
    fb = FeatureBuilder(panel)
    b, d = _queries(fb, np.random.default_rng(4))
    x = fb.build(b, d)
    assert list(x.columns[2:]) == FEATURES
    assert np.isfinite(x["anchor"]).mean() > 0.99
    assert (x["own_days"].dropna() >= 1).all()


def test_query_on_dead_bond_raises(panel):
    fb = FeatureBuilder(panel)
    dead = np.flatnonzero(~np.isfinite(panel.tenor[-1]))
    if dead.size:
        with pytest.raises(ValueError):
            fb.build([dead[0]], [panel.tenor.shape[0] - 1])
