"""Point model (spread residual over the matrix anchor) and difficulty (scale) model.

* **Point**: gradient-boosted trees with absolute-error loss -> conditional *median* of the
  residual. The median is robust to fat-finger prints and to the bid/ask bounce in trade
  prints, and it is the right target for a symmetric interval centre.
* **Scale**: a second booster trained on *out-of-fold* absolute residuals (cross-fitted,
  grouped by issuer). In-sample residuals are optimistically small -- fitting the scale
  model on them would make every interval too narrow before conformal even starts.

Why trees rather than a neural net or a GP: tabular, heterogeneous, NaN-laden features at
~10^4 rows is the regime where boosted trees dominate; they train in seconds on a CPU and
handle missing comparables natively. GPs scale O(n^3) and their intervals are only valid
if the Gaussian model is right -- conformal gives validity regardless of the model.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.model_selection import GroupKFold

from illiquid.features import CATEGORICAL, FEATURES


@dataclass(frozen=True)
class ModelConfig:
    max_iter: int = 300
    learning_rate: float = 0.05
    max_leaf_nodes: int = 31
    min_samples_leaf: int = 40
    l2_regularization: float = 1.0
    n_folds: int = 5
    scale_floor_bps: float = 2.0
    seed: int = 0


class SpreadModel:
    def __init__(self, cfg: ModelConfig | None = None):
        self.cfg = cfg or ModelConfig()
        self.point: HistGradientBoostingRegressor | None = None
        self.scale: HistGradientBoostingRegressor | None = None
        self.oof_resid: np.ndarray | None = None
        self.in_sample_resid_std: float = np.nan

    def _booster(self, loss: str) -> HistGradientBoostingRegressor:
        c = self.cfg
        return HistGradientBoostingRegressor(
            loss=loss,
            max_iter=c.max_iter,
            learning_rate=c.learning_rate,
            max_leaf_nodes=c.max_leaf_nodes,
            min_samples_leaf=c.min_samples_leaf,
            l2_regularization=c.l2_regularization,
            categorical_features=[FEATURES.index(f) for f in CATEGORICAL],
            early_stopping=False,
            random_state=c.seed,
        )

    @staticmethod
    def _x(X: pd.DataFrame) -> np.ndarray:
        return X[FEATURES].to_numpy(np.float64)

    def fit(self, X: pd.DataFrame, y: np.ndarray, groups: np.ndarray) -> SpreadModel:
        x = self._x(X)
        y = np.asarray(y, dtype=np.float64)
        oof = np.full(y.size, np.nan)
        n_folds = int(min(self.cfg.n_folds, np.unique(groups).size))
        for tr, te in GroupKFold(n_splits=n_folds).split(x, y, groups):
            oof[te] = y[te] - self._booster("absolute_error").fit(x[tr], y[tr]).predict(x[te])
        self.point = self._booster("absolute_error").fit(x, y)
        self.in_sample_resid_std = float(np.std(y - self.point.predict(x)))
        self.scale = self._booster("squared_error").fit(x, np.log1p(np.abs(oof)))
        self.oof_resid = oof
        return self

    def predict(self, X: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
        """Return (median residual over anchor, scale) in bps."""
        if self.point is None or self.scale is None:
            raise RuntimeError("model is not fitted")
        x = self._x(X)
        mu = self.point.predict(x)
        sigma = np.maximum(np.expm1(self.scale.predict(x)), self.cfg.scale_floor_bps)
        return mu, sigma
