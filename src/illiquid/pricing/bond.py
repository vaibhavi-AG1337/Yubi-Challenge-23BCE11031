"""Fixed-coupon bond analytics: cash flows, accrued interest, price <-> yield, risk.

Conventions (documented in docs/DESIGN.md):

* Face value 100; prices are per 100 of face. ``clean = dirty - accrued``.
* Settlement is the valuation date (T+0); coupon dates are unadjusted.
* Yields are annual rates compounded at the coupon frequency ("street convention"):
  ``dirty = sum_j CF_j / (1 + y/f) ** (w + j)`` where ``w`` is the fraction of the current
  coupon period still to run (actual days). Zero-coupon bonds use annual compounding over
  ACT/365F years.
* A flow paid *on* the settlement date belongs to the seller (accrued resets to zero).

Every public method is vectorised over arrays of settlement dates / yields / prices so a
single bond can be priced across thousands of scenarios with one call.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass

import numpy as np
from scipy.optimize import brentq

from illiquid.pricing.daycount import DayCount, days_between, to_dates, year_fraction
from illiquid.pricing.schedule import VALID_FREQUENCIES, coupon_schedule

FACE = 100.0
# Conventions under which a regular coupon is exactly coupon/frequency (day count used for
# accrual and stubs only). Under the ACT/* "actual" conventions the coupon follows the days.
FIXED_COUPON_CONVENTIONS = frozenset(
    {DayCount.ACT_ACT_ICMA, DayCount.THIRTY_360, DayCount.THIRTY_E_360}
)
_YIELD_FLOOR = -0.5
_YIELD_CAP = 5.0


@dataclass(frozen=True, slots=True)
class BondSpec:
    isin: str
    coupon: float  # annual rate as a decimal (0.0825 = 8.25 %)
    frequency: int  # coupons per year; 0 = zero-coupon
    issue_date: np.datetime64
    maturity_date: np.datetime64
    day_count: DayCount = DayCount.ACT_365F

    def __post_init__(self) -> None:
        if self.frequency not in VALID_FREQUENCIES:
            raise ValueError(f"{self.isin}: invalid frequency {self.frequency}")
        if not (0.0 <= self.coupon < 1.0):
            raise ValueError(f"{self.isin}: coupon {self.coupon} out of range [0, 1)")
        if not to_dates(self.maturity_date) > to_dates(self.issue_date):
            raise ValueError(f"{self.isin}: maturity must be after issue")


class BondPricer:
    """Analytics for one bond, vectorised across settlement dates and yields."""

    def __init__(self, spec: BondSpec):
        self.spec = spec
        self.f = spec.frequency
        bounds = coupon_schedule(spec.issue_date, spec.maturity_date, spec.frequency)
        self.period_start = bounds[:-1]
        self.pay_date = bounds[1:]
        self.accrual_start = np.maximum(self.period_start, to_dates(spec.issue_date))
        self.issue = to_dates(spec.issue_date)
        self.maturity = to_dates(spec.maturity_date)
        k_all = np.arange(self.pay_date.size)
        if self.f == 0:
            self.coupon_amount = np.zeros(1)
        elif spec.day_count in FIXED_COUPON_CONVENTIONS:
            # Regular periods pay exactly c/f; only a stub is prorated by the day count.
            full = self._yf(self.period_start, self.pay_date, k_all)
            part = self._yf(self.accrual_start, self.pay_date, k_all)
            self.coupon_amount = FACE * spec.coupon / self.f * (part / full)
        else:
            # Actual-day coupons (e.g. Indian corporate bonds under ACT/365F).
            self.coupon_amount = (
                FACE * spec.coupon * self._yf(self.accrual_start, self.pay_date, k_all)
            )
        self.cashflow = self.coupon_amount.copy()
        self.cashflow[-1] += FACE
        self._period_days = days_between(self.period_start, self.pay_date)

    # ------------------------------------------------------------------ helpers
    def _yf(self, start, end, k) -> np.ndarray:
        return year_fraction(
            start,
            end,
            self.spec.day_count,
            ref_start=self.period_start[k],
            ref_end=self.pay_date[k],
            frequency=self.f or None,
        )

    def _next_index(self, settle: np.ndarray) -> np.ndarray:
        """Index of the next payment strictly after ``settle``; validates the domain."""
        if np.any(settle < self.issue) or np.any(settle >= self.maturity):
            bad = settle[(settle < self.issue) | (settle >= self.maturity)][0]
            raise ValueError(
                f"{self.spec.isin}: settlement {bad} outside life [{self.issue}, {self.maturity})"
            )
        return np.searchsorted(self.pay_date, settle, side="right")

    def _prepare(self, settle, y):
        settle = np.atleast_1d(to_dates(settle))
        y = np.atleast_1d(np.asarray(y, dtype=np.float64))
        settle, y = np.broadcast_arrays(settle, y)
        return settle, y

    # ------------------------------------------------------------------ analytics
    def accrued(self, settle) -> np.ndarray:
        settle = np.atleast_1d(to_dates(settle))
        if self.f == 0:
            self._next_index(settle)
            return np.zeros(settle.shape)
        k = self._next_index(settle)
        a = self.accrual_start[k]
        frac = self._yf(a, settle, k) / self._yf(a, self.pay_date[k], k)
        return self.coupon_amount[k] * frac

    def _discount_terms(self, settle: np.ndarray, y: np.ndarray):
        """Return (exponent matrix, masked cash-flow matrix, base) for coupon bonds."""
        k = self._next_index(settle)
        w = days_between(settle, self.pay_date[k]) / self._period_days[k]
        j = np.arange(self.pay_date.size)
        rel = j[None, :] - k[:, None]
        mask = rel >= 0
        expo = np.where(mask, w[:, None] + rel, 0.0)
        cf = np.where(mask, self.cashflow[None, :], 0.0)
        base = 1.0 + y / self.f
        return expo, cf, base

    def risk(self, settle, y) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Dirty price and its first and second derivatives with respect to yield."""
        settle, y = self._prepare(settle, y)
        singularity = -float(self.f) if self.f else -1.0
        if np.any(y <= singularity):
            raise ValueError("yield below the compounding singularity")
        if self.f == 0:
            self._next_index(settle)
            t = days_between(settle, self.maturity) / 365.0
            p = FACE * (1.0 + y) ** (-t)
            return p, -t * p / (1.0 + y), t * (t + 1.0) * p / (1.0 + y) ** 2
        expo, cf, base = self._discount_terms(settle, y)
        disc = np.exp(-expo * np.log(base)[:, None])
        pv = cf * disc
        p = pv.sum(axis=1)
        d1 = -(pv * expo).sum(axis=1) / (self.f * base)
        d2 = (pv * expo * (expo + 1.0)).sum(axis=1) / (self.f * base) ** 2
        return p, d1, d2

    def dirty_price(self, settle, y) -> np.ndarray:
        return self.risk(settle, y)[0]

    def clean_price(self, settle, y) -> np.ndarray:
        settle, y = self._prepare(settle, y)
        return self.dirty_price(settle, y) - self.accrued(settle)

    def modified_duration(self, settle, y) -> np.ndarray:
        p, d1, _ = self.risk(settle, y)
        return -d1 / p

    def convexity(self, settle, y) -> np.ndarray:
        p, _, d2 = self.risk(settle, y)
        return d2 / p

    def ytm_from_clean(self, settle, clean, tol: float = 1e-12, max_iter: int = 60) -> np.ndarray:
        """Yield to maturity for given clean prices; NaN where no yield in [-50 %, 500 %]."""
        settle, clean = self._prepare(settle, clean)
        target = clean + self.accrued(settle)
        y = np.full(target.shape, self.spec.coupon if self.spec.coupon > 0 else 0.07)
        active = np.isfinite(target)
        lo = max(_YIELD_FLOOR, -0.99 * self.f) if self.f else _YIELD_FLOOR
        # Price is convex and strictly decreasing in yield, so Newton converges globally
        # after at most one overshoot; we still clip and fall back to bracketing below.
        # Each element is frozen the moment it converges: its result then depends only on
        # its own inputs, never on which other trades share the batch (batch-invariant,
        # bit-reproducible numerics).
        for _ in range(max_iter):
            idx = np.flatnonzero(active)
            if idx.size == 0:
                break
            p, d1, _ = self.risk(settle[idx], y[idx])
            step = (p - target[idx]) / d1
            y[idx] = np.clip(y[idx] - step, lo, _YIELD_CAP)
            active[idx[np.abs(step) < tol]] = False
        bad = active | ~np.isfinite(y) | ~np.isfinite(target)
        for i in np.flatnonzero(bad):
            y[i] = self._bracket(settle[i], target[i], lo)
        return y

    def _bracket(self, settle, target: float, lo: float) -> float:
        def f(rate: float) -> float:
            return float(self.dirty_price(settle, rate)[0]) - target

        f_lo, f_hi = f(lo), f(_YIELD_CAP)
        if not (np.isfinite(target) and f_lo >= 0.0 >= f_hi):
            return np.nan
        return brentq(f, lo, _YIELD_CAP, xtol=1e-14, rtol=1e-14, maxiter=200)


class BondBook:
    """A universe of bonds; vectorised analytics for (bond index, settle, value) triples."""

    def __init__(self, specs: Sequence[BondSpec]):
        self.specs = list(specs)
        self.pricers = [BondPricer(s) for s in self.specs]
        self.index = {s.isin: i for i, s in enumerate(self.specs)}

    def __len__(self) -> int:
        return len(self.specs)

    def _apply(self, fn: Callable, bond_idx, settle, values=None) -> np.ndarray:
        """Group rows by bond and call ``fn(pricer, settle_rows, value_rows)`` per bond."""
        bond_idx = np.asarray(bond_idx, dtype=np.int64)
        settle = np.broadcast_to(to_dates(settle), bond_idx.shape)
        values = np.broadcast_to(
            np.asarray(0.0 if values is None else values, float), bond_idx.shape
        )
        out = np.full(bond_idx.shape, np.nan)
        order = np.argsort(bond_idx, kind="stable")
        uniq, starts = np.unique(bond_idx[order], return_index=True)
        ends = np.append(starts[1:], order.size)
        for b, s, e in zip(uniq, starts, ends, strict=True):
            rows = order[s:e]
            out[rows] = fn(self.pricers[b], settle[rows], values[rows])
        return out

    def ytm_from_clean(self, bond_idx, settle, clean) -> np.ndarray:
        return self._apply(BondPricer.ytm_from_clean, bond_idx, settle, clean)

    def clean_from_yield(self, bond_idx, settle, y) -> np.ndarray:
        return self._apply(BondPricer.clean_price, bond_idx, settle, y)

    def dirty_from_yield(self, bond_idx, settle, y) -> np.ndarray:
        return self._apply(BondPricer.dirty_price, bond_idx, settle, y)

    def modified_duration(self, bond_idx, settle, y) -> np.ndarray:
        return self._apply(BondPricer.modified_duration, bond_idx, settle, y)

    def accrued(self, bond_idx, settle) -> np.ndarray:
        return self._apply(lambda p, s, _v: p.accrued(s), bond_idx, settle)
