"""Split conformal prediction: normalised scores, Mondrian groups, covariate-shift weights.

Guarantee (Vovk et al. 2005; Lei et al. 2018). Let ``s_i = |y_i - mu(x_i)| / sigma(x_i)``
on n calibration points that are exchangeable with the test point, and let ``q`` be the
``ceil((n + 1)(1 - alpha))``-th smallest score. Then for *any* models ``mu``/``sigma``::

    1 - alpha  <=  P(y_test in [mu - q*sigma, mu + q*sigma])  <=  1 - alpha + 1/(n + 1)

(upper bound when scores are a.s. distinct). Normalising by ``sigma`` makes intervals
*adaptive* (wide for hard bonds, tight for easy ones) without touching validity. Because
every coverage level reuses the same sorted scores, intervals are nested by construction.

Mondrian conformal applies the guarantee *within* each group (here: liquidity regime x
rating tier), so coverage cannot be bought by over-covering AAA while under-covering BBB.
Weighted conformal (Tibshirani et al. 2019) re-weights calibration scores by an estimated
density ratio ``w(x) = p_test(x) / p_cal(x)`` to restore validity under covariate shift --
here, liquid bonds used for calibration vs the illiquid bonds actually being valued.
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.model_selection import StratifiedKFold, cross_val_predict

_EPS = 1e-9


def conformal_rank(n: int, alpha: float) -> int:
    """1-based rank of the conformal quantile; may exceed n (=> infinite interval)."""
    return int(np.ceil((n + 1) * (1.0 - alpha) - _EPS))


def conformal_quantile(scores: np.ndarray, alpha: float) -> float:
    scores = np.asarray(scores, dtype=np.float64)
    k = conformal_rank(scores.size, alpha)
    if k > scores.size:
        return np.inf
    return float(np.partition(scores, k - 1)[k - 1])


def weighted_conformal_quantile(
    scores: np.ndarray, weights: np.ndarray, test_weights: np.ndarray, alpha: float
) -> np.ndarray:
    """Per-test-point quantile of ``sum_i p_i delta(s_i) + p_test delta(+inf)`` where
    ``p_i = w_i / (sum_j w_j + w_test)``. Equal weights reproduce ``conformal_quantile``."""
    order = np.argsort(scores, kind="stable")
    s = np.asarray(scores, dtype=np.float64)[order]
    cw = np.cumsum(np.asarray(weights, dtype=np.float64)[order])
    tw = np.asarray(test_weights, dtype=np.float64)
    need = (1.0 - alpha) * (cw[-1] + tw)
    k = np.searchsorted(cw, need - _EPS * (cw[-1] + tw), side="left")
    return np.where(k < s.size, s[np.minimum(k, s.size - 1)], np.inf)


class MondrianCalibrator:
    """Stores calibration scores per (fine, coarse) group with hierarchical fallback.

    A test point uses its fine group when that group holds >= ``min_group`` scores, else
    its coarse group, else the pooled set -- so no quantile is ever estimated from a
    handful of points, and the level actually used is reported for every prediction.
    """

    LEVELS = ("fine", "coarse", "pooled")

    def __init__(self, min_group: int = 40):
        self.min_group = min_group
        self.groups: dict[tuple[str, str], np.ndarray] = {}
        self.group_weights: dict[tuple[str, str], np.ndarray] = {}

    def fit(self, scores, fine_keys, coarse_keys, weights=None) -> MondrianCalibrator:
        scores = np.asarray(scores, dtype=np.float64)
        if not np.all(np.isfinite(scores)) or np.any(scores < 0):
            raise ValueError("conformity scores must be finite and non-negative")
        fine_keys = np.asarray(fine_keys, dtype=object)
        coarse_keys = np.asarray(coarse_keys, dtype=object)
        w = np.ones_like(scores) if weights is None else np.asarray(weights, dtype=np.float64)
        self.groups.clear()
        self.group_weights.clear()
        for level, keys in (("fine", fine_keys), ("coarse", coarse_keys)):
            for k in np.unique(keys):
                m = keys == k
                self.groups[(level, k)] = scores[m]
                self.group_weights[(level, k)] = w[m]
        self.groups[("pooled", "*")] = scores
        self.group_weights[("pooled", "*")] = w
        return self

    def resolve(self, fine_keys: Sequence, coarse_keys: Sequence) -> list[tuple[str, str]]:
        out = []
        for f, c in zip(fine_keys, coarse_keys, strict=True):
            for key in (("fine", f), ("coarse", c), ("pooled", "*")):
                if self.groups.get(key, np.empty(0)).size >= self.min_group or key[0] == "pooled":
                    out.append(key)
                    break
        return out

    def quantiles(self, alpha: float, keys: list[tuple[str, str]], test_weights=None) -> np.ndarray:
        q = np.empty(len(keys))
        keys_arr = np.array([f"{a}|{b}" for a, b in keys], dtype=object)
        tw = None if test_weights is None else np.asarray(test_weights, dtype=np.float64)
        for key in set(keys):
            m = keys_arr == f"{key[0]}|{key[1]}"
            scores = self.groups[key]
            if tw is None:
                q[m] = conformal_quantile(scores, alpha)
            else:
                q[m] = weighted_conformal_quantile(scores, self.group_weights[key], tw[m], alpha)
        return q

    def summary(self) -> list[dict]:
        return [
            {"level": lvl, "group": key, "n": int(s.size)}
            for (lvl, key), s in sorted(self.groups.items())
        ]


def density_ratio_weights(
    x_cal: np.ndarray, x_test: np.ndarray, seed: int = 0, clip: tuple[float, float] = (0.05, 20.0)
) -> tuple[np.ndarray, np.ndarray]:
    """Estimate ``w(x) = p_test(x) / p_cal(x)`` with a probabilistic classifier.

    Probabilities are *cross-fitted* (out-of-fold) so a point's own label never informs
    its weight, then converted with the odds ratio and corrected for class imbalance.
    Weights are clipped to bound variance (effective-sample-size protection).
    """
    x = np.vstack([x_cal, x_test])
    z = np.r_[np.zeros(len(x_cal)), np.ones(len(x_test))]
    clf = HistGradientBoostingClassifier(
        max_iter=150, learning_rate=0.05, max_leaf_nodes=15, min_samples_leaf=30,
        l2_regularization=1.0, random_state=seed,
    )  # fmt: skip
    n_splits = int(min(5, z.sum(), (1 - z).sum()))
    if n_splits < 2:
        return np.ones(len(x_cal)), np.ones(len(x_test))
    cv = StratifiedKFold(n_splits=n_splits, shuffle=True, random_state=seed)
    p = cross_val_predict(clf, x, z, cv=cv, method="predict_proba")[:, 1]
    p = np.clip(p, 1e-4, 1 - 1e-4)
    w = (p / (1 - p)) * (len(x_cal) / len(x_test))
    w = np.clip(w, *clip)
    return w[: len(x_cal)], w[len(x_cal) :]
