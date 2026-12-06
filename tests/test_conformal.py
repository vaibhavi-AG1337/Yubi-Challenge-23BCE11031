import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from illiquid.conformal import (
    MondrianCalibrator,
    conformal_quantile,
    conformal_rank,
    density_ratio_weights,
    weighted_conformal_quantile,
)


def test_rank_is_finite_sample_corrected():
    assert conformal_rank(19, 0.1) == 18  # ceil(20 * 0.9) -- not ceil(19 * 0.9) = 18 by luck
    assert conformal_rank(99, 0.1) == 90
    assert conformal_rank(9, 0.1) == 9
    assert conformal_rank(100, 0.05) == 96  # naive np.quantile would use 95.05 -> undercover


def test_quantile_is_infinite_when_rank_exceeds_n():
    assert conformal_quantile(np.arange(5.0), 0.05) == np.inf


def test_quantile_picks_the_kth_smallest():
    s = np.random.default_rng(1).permutation(np.arange(1.0, 20.0))
    assert conformal_quantile(s, 0.1) == 18.0


@settings(max_examples=100, deadline=None)
@given(st.integers(5, 400), st.floats(0.01, 0.6), st.integers(0, 10_000))
def test_weighted_with_equal_weights_equals_split(n, alpha, seed):
    s = np.random.default_rng(seed).exponential(size=n)
    w = weighted_conformal_quantile(s, np.ones(n), np.ones(3), alpha)
    assert np.all(w == conformal_quantile(s, alpha))


@pytest.mark.parametrize("alpha", [0.5, 0.2, 0.1, 0.05])
@pytest.mark.parametrize("n", [20, 60, 250])
def test_marginal_coverage_guarantee_both_bounds(n, alpha):
    """Exchangeable scores: 1-a <= P(cover) <= 1-a + 1/(n+1), checked over 20k worlds."""
    rng = np.random.default_rng(n * 100 + int(alpha * 100))
    trials = 20_000
    scores = rng.standard_t(3, size=(trials, n + 1)) ** 2  # heavy-tailed, continuous
    k = conformal_rank(n, alpha)
    q = np.partition(scores[:, :n], k - 1, axis=1)[:, k - 1]
    cover = (scores[:, n] <= q).mean()
    tol = 4 * np.sqrt(0.25 / trials)
    assert 1 - alpha - tol <= cover <= 1 - alpha + 1 / (n + 1) + tol


def test_intervals_nested_across_levels(rng):
    s = rng.exponential(size=300)
    qs = [conformal_quantile(s, a) for a in (0.5, 0.2, 0.1, 0.05, 0.01)]
    assert qs == sorted(qs)


def test_mondrian_fallback_hierarchy(rng):
    fine = np.array(["a|x"] * 50 + ["a|y"] * 10 + ["b|z"] * 5)
    coarse = np.array(["a"] * 60 + ["b"] * 5)
    cal = MondrianCalibrator(min_group=40).fit(rng.exponential(size=65), fine, coarse)
    keys = cal.resolve(["a|x", "a|y", "b|z", "c|new"], ["a", "a", "b", "c"])
    assert keys == [("fine", "a|x"), ("coarse", "a"), ("pooled", "*"), ("pooled", "*")]
    q = cal.quantiles(0.1, keys)
    assert np.all(np.isfinite(q))


def test_mondrian_group_coverage_is_per_group(rng):
    """Two groups with 10x different noise: pooled calibration over-covers the quiet group
    and under-covers the noisy one; Mondrian gets each right."""
    n = 4000
    g = rng.integers(0, 2, n)
    s = np.abs(rng.normal(size=n)) * np.where(g == 1, 10.0, 1.0)
    cal, test = slice(0, 2000), slice(2000, n)
    keys = np.where(g == 1, "noisy", "quiet").astype(object)
    m = MondrianCalibrator(min_group=40).fit(s[cal], keys[cal], np.full(2000, "all"))
    q = m.quantiles(0.1, m.resolve(keys[test], np.full(2000, "all")))
    cover = s[test] <= q
    for grp in (0, 1):
        assert abs(cover[g[test] == grp].mean() - 0.9) < 0.03
    pooled = s[test] <= conformal_quantile(s[cal], 0.1)
    assert pooled[g[test] == 1].mean() < 0.85


def test_calibrator_rejects_invalid_scores():
    with pytest.raises(ValueError):
        MondrianCalibrator().fit(np.array([1.0, np.nan]), ["a", "a"], ["a", "a"])
    with pytest.raises(ValueError):
        MondrianCalibrator().fit(np.array([1.0, -1.0]), ["a", "a"], ["a", "a"])


def test_density_ratio_weights(rng):
    x_cal = rng.normal(0, 1, (600, 2))
    same = rng.normal(0, 1, (600, 2))
    wc, _ = density_ratio_weights(x_cal, same)
    assert 0.6 < np.median(wc) < 1.6
    shifted = rng.normal(1.5, 1, (600, 2))
    wc2, _ = density_ratio_weights(x_cal, shifted)
    right = x_cal[:, 0] > 1.0
    assert np.median(wc2[right]) > 2 * np.median(wc2[~right])
