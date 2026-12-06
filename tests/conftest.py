from __future__ import annotations

import os

os.environ.setdefault("OMP_NUM_THREADS", "2")

import numpy as np
import pytest

from illiquid.data.generator import generate_market, make_config
from illiquid.data.schema import validate
from illiquid.model import ModelConfig
from illiquid.pipeline import ValuationConfig, value_book

SMALL = {"n_issuers": 90, "n_days": 150}
FAST_MODEL = ModelConfig(max_iter=120, n_folds=3)


def small_market(seed: int = 3, variant: str = "baseline", **kw):
    return generate_market(make_config(variant, seed, **{**SMALL, **kw}))


def fast_config(**kw) -> ValuationConfig:
    return ValuationConfig(model=FAST_MODEL, **kw)


@pytest.fixture(scope="session")
def market():
    return small_market()


@pytest.fixture(scope="session")
def data(market):
    return validate(market.bonds, market.trades, market.curve, market.truth)


@pytest.fixture(scope="session")
def result(data):
    return value_book(data, fast_config())


@pytest.fixture
def rng():
    return np.random.default_rng(0)
