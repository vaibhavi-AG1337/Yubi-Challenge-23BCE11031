# Design notes

Deep-dive companion to `SUBMISSION.md`: the formulation, every major decision and its
alternative, and the failure modes we tested for. Read this before the technical defense.

## 1. Problem formulation

Most Indian corporate bonds trade a handful of times a year, yet every holder needs a daily
mark (fund NAVs, collateral haircuts, retail quotes on a platform like Yubi). For a bond
with no recent trade we must output:

* a **point estimate** of its clean price, and
* **prediction intervals** at several confidence levels `1 - α` with the guarantee
  `P(next executable print ∈ interval) ≥ 1 - α`.

We deliberately define the interval as a *prediction interval for an executable print*,
not a confidence interval for an unobservable "fair value". A print is observable, so the
claim is testable on real data (next-trade backtest). A fair-value interval can never be
validated outside a simulation.

### Working in spread space

For a bond `b` on day `d` the clean price `P` comes from its yield `y` through the
deterministic pricer. We decompose

```
y(b, d) = G(T_bd, d) + s(b, d) / 10^4
```

where `G` is the government curve at the bond's remaining tenor (linear interpolation of
the published grid, flat extrapolation) and `s` is the **G-spread** in bps. The model only
predicts `s`. This removes the rates component, so a curve rally doesn't look like a credit
event, and it puts every bond, whatever its coupon or maturity, on one scale.

Price is strictly decreasing in yield, so the spread interval `[s_lo, s_hi]` maps to the
price interval `[P(s_hi), P(s_lo)]`, and **coverage is identical in both spaces**. This is
tested in `test_coverage_identical_in_price_and_spread_space`.

### Residual over a matrix anchor

```
s_hat(b, d) = anchor(b, d) + f(x(b, d))
```

* `anchor` = leave-one-out mean spread of the bond's **rating x tenor bucket** over the last
  20 business days. This is classic "matrix pricing". When the bucket is thin it falls back
  to the rating-level mean, then the market-level mean.
* `f` = gradient-boosted trees fitted to the residual `s - anchor`.

Why the residual: trees cannot extrapolate. If the whole market widens 60 bps (the stress
variant), a tree trained on levels would cap predictions at the old range. The anchor carries
level shifts; the trees learn the *relative* structure (issuer premium, liquidity,
seniority, curve shape). Under stress the model's error grows from 16.0 to 21.8 bps; matrix
pricing's grows from 36.3 to 55.5.

## 2. Features (all point-in-time, leave-one-out)

| family | features | why |
|---|---|---|
| anchor | bucket mean, source, count; rating-level mean; 20-day change in rating level | market level and momentum |
| premia | mean residual of the **issuer's other bonds**, sector x rating, sector (60 days) | an issuer's credit is shared by all its bonds; this is the main signal for an illiquid bond |
| own history | last own residual (level-adjusted), days since, own trade count, mean own residual (120 days) | stale but informative; level-adjusted so a market move since the trade is not mistaken for a premium |
| static | rating, tenor, coupon, log size, age, secured, frequency, sector, govt yield | structure |

Implementation: per-day group sums via `bincount`, then prefix sums along time, so any window
sum is `P[hi] - P[lo]`. Leave-one-out subtracts the bond's own contribution from the same
prefix arrays. Building features for 18k queries takes about 30 ms.

**Leakage guards (each has a test):**
1. *No look-ahead*: features for day `d` read rows `< d` only. The test scrambles every row
   `≥ d` and asserts the features are bit-identical.
2. *Leave-one-out*: shifting a bond's own history by 250 bps does not move its anchor or peer
   counts.
3. *Embargo*: with `embargo = e` the bond's own trades in `[d - e, d)` are invisible.
4. *End-to-end*: valuing as of date `t` gives bit-identical output whether or not trades and
   curves after `t` exist in the input files.

## 3. Model

* **Point**: `HistGradientBoostingRegressor(loss="absolute_error")`, which estimates the
  conditional median. It is robust to fat-finger prints and bid/ask bounce, and it is the
  right centre for a symmetric interval.
* **Scale**: a second booster on `log1p(|out-of-fold residual|)`, cross-fitted with
  `GroupKFold` by issuer. Fitting the scale model on in-sample residuals would make every
  interval too narrow before conformal even starts.
* **Why trees**: tabular, heterogeneous, NaN-heavy features with about 10^4 rows; native
  missing-value and categorical handling; seconds on a CPU; no GPU. A GP gives intervals
  that are only valid if its Gaussian model is right, and it costs O(n³). Conformal gives
  validity with *any* model.
* **Training augmentation**: each training row hides the bond's own last `e ∈ {0, 5, 15, 30,
  60, 120}` days (random), so one model serves fresh and stale information sets.

## 4. Conformal calibration

Normalised score `r = |y - mu| / sigma`, threshold = `⌈(n+1)(1-α)⌉`-th smallest score.
Finite-sample guarantee for exchangeable data:
`1-α ≤ P(cover) ≤ 1-α + 1/(n+1)`. Both bounds are tested over 20k simulated worlds.

Decisions that make the exchangeability assumption plausible:

| decision | failure it prevents |
|---|---|
| **Issuer-disjoint** train/calibration split (40% of issuers held out) | a random split by trade leaks the shared issuer effect, so calibration residuals look too small and intervals under-cover on new names |
| **Embargoed calibration** (bond's own last 30 days hidden) | calibration on liquid bonds with fresh prices would size intervals for the wrong information set |
| **One draw per bond** from the last 60 days | heavy traders dominating the score distribution; stale market regimes |
| **Single print as target** (not the daily median) | the median of several prints is less noisy than the single print the interval claims to cover, so it under-sizes intervals (this happened; see AI audit) |
| **Mondrian** by liquidity regime x rating tier, min 40 per group, fallback to regime, then pooled | marginal coverage hiding under-coverage in weak credits |

Methods (`--method`): `split` (pooled), `mondrian` (default), `weighted` (Tibshirani et al.
2019 covariate-shift weights from a cross-fitted classifier on bond characteristics only).
In our benchmark `weighted` gives no gain over Mondrian and more run-to-run variance. The
embargo already aligns the information sets, so the remaining shift is small. We keep it as
an option and report this honestly.

**Reproducibility across machines.** On one CPU architecture, runs are bit-identical. Between
x86-64 and ARM64 (Apple Silicon Docker), floating-point reductions differ in the last bits,
and absolute-error boosting magnifies that into small output differences. In the sample run,
illiquid 90% coverage is 92.2% on x86-64 vs 90.8% on ARM64. The variation is far smaller
than the run-to-run sampling spread below.

**Why marginal coverage still varies run to run (±4%)**: every test bond is valued on the
same day, so they share that day's market shock and their misses are correlated. The
guarantee holds on average over calibration draws, which the 20-seed benchmark confirms
(90% nominal: 90.3 to 91.8% mean coverage for illiquid bonds across 4 market regimes).

## 5. Pricing engine

* Day counts: ACT/365F, ACT/360, ACT/ACT-ISDA (split at year boundaries), ACT/ACT-ICMA,
  30/360 bond basis, 30E/360.
* Schedules: backward from maturity, short first stub, end-of-month roll, unadjusted dates.
* Coupons: fixed `c/f` per regular period under ICMA and 30/360 conventions. Actual-day
  coupons under ACT/365F, ACT/360 and ACT/ACT-ISDA (Indian SEBI practice). Accrued interest
  = coupon x accrued fraction of the period.
* Yield: street convention, compounding at the coupon frequency, fractional first period.
  Zero-coupon bonds use annual compounding over ACT/365F.
* YTM: vectorised Newton with analytic derivative. Price is convex and decreasing, so it
  converges globally after at most one overshoot. Each element is frozen at convergence
  (batch-invariant results), with a Brent fallback. Returns NaN, never garbage, when no
  yield in [-50%, 500%] reproduces the price.
* Throughput (one core, 10y semi-annual bond): about 1.35M price evaluations per second and
  370k YTM solves per second, with max round-trip error 5e-16 (see `bench/SUMMARY.md`).

Out of scope (stated, not hidden): embedded options (call/put), floating-rate notes,
amortisation, holiday calendars and business-day adjustment, ex-coupon/record-date
conventions, T+1 settlement (valuation date = settlement date).

## 6. Synthetic market and why it is not circular

The generator (`src/illiquid/data/generator.py`) builds a parametric spread surface with
latent random effects: rating curve, sector, issuer effect plus random walk, bond
idiosyncrasy, size and age liquidity premia, a market credit factor. Trade arrival is
Poisson with log-normal intensity, and executions carry bid/ask, size-dependent noise and
optional fat-finger prints. The model never sees the generator's parameters. It learns
from prints only, through features of a different functional form. Four variants test
robustness: `baseline`, `nonlinear` (rating cliff, sector x tenor and size x rating
interactions), `heavy_tail` (Student-t(2.5) noise + 3% bad prints), and `stress` (an
IL&FS-style NBFC spread shock 80% of the way into the window).

The **next-trade backtest** needs no hidden truth, so it is the metric to run on real
NSE/BSE reported-trade data.

## 7. Scaling (measured; see `bench/SUMMARY.md`)

Measured single-threaded (`OMP_NUM_THREADS=1`, Xeon Platinum 8480C):

| stage | 1x (1.6k bonds, 21k trades) | 10x (16.5k bonds, 236k trades) |
|---|---|---|
| panel (YTM solve for every trade) | 0.43 s | 4.4 s |
| features (training set) | 0.02 s | 0.26 s |
| model fit (7 boosters) | 6.9 s | **34.2 s** |
| calibration | 0.02 s | 0.15 s |
| predict + reprice every bond | 1.0 s | **9.6 s** |
| **total** | 8.4 s | 49.2 s |

Bottlenecks at 10x: (a) booster fitting, 69%; (b) repricing, 20%, because a per-bond Python
loop prices nine price points (point + 4 levels x 2 bounds) per bond. Feature building and
calibration are negligible thanks to the prefix-sum design. A single quote takes p50 8.2 ms
and p99 9.4 ms; batch quoting runs at 31.5k bonds/s.

Remediation at 10x and beyond:
1. Cut cross-fitting to 3 folds, or fit the scale model on a subsample. This is near-linear
   savings with negligible quality loss. Repricing: pad cash-flow matrices per frequency
   bucket and price all bonds in one vectorised call instead of a per-bond loop (or move
   the kernel to numba/Rust). This is the second bottleneck.
2. Separate the **daily calibration** (cheap: rebuild features and rescore) from **weekly
   refits** of the boosters. Conformal validity only needs fresh calibration scores, not a
   fresh model.
3. Memory: the dense day x bond panel is O(D·B) floats (about 30 arrays). At 100x bonds,
   switch to a sparse event store (CSR by day) plus per-group rolling accumulators updated
   incrementally (O(trades) per day).
4. Serving: the fitted model and calibrator are immutable, so quoting is embarrassingly
   parallel (stateless workers behind a queue). A single quote costs a few milliseconds,
   dominated by the sklearn predict overhead.

## 8. Known limitations and next steps

* Coverage is **marginal** within each Mondrian group, not conditional on every bond.
  Conditional coverage per bond is impossible distribution-free.
* Regime shifts: calibration uses the last 60 days. After a sudden shock, intervals adapt
  only as new calibration prints arrive. Next step: **adaptive conformal inference** (Gibbs
  & Candès 2021) to update `α_t` online from realised misses.
* Liquid bonds in stress: carrying the last trade forward (11.0 bps MAE) slightly beats the
  model (11.8 bps), because the model's pooled market features lag a sector shock.
  Remediation: a stronger own-recent-trade feature with exponential decay.
* Real data: issuer and sector mappings, rating actions (ratings are static here), and
  credit-enhanced (CE) structures would need their own features.
