**Submission Header:** Problem 2 – Illiquid Asset Valuation & Uncertainty Calibration
**Candidate Name:** _<VAIBHAVI AGRAWAL>_
**Institution & Roll Identifier:** _VIT | <23BCE11031>_
**GitHub Repository Link:** _<https://github.com/vaibhavi-AG1337/Yubi-Challenge-23BCE11031.git>_
**Target Commit Hash:** _<96b3b81335c66b1f73ad58b4a18c341605aa604a>_

## 1. Problem Definition
Most Indian corporate bonds trade a few times a year, yet holders need daily marks for
NAVs, collateral and quotes. For a bond with no recent trade, output a price **and** an
interval that provably contains the next executable print with probability ≥ 1−α.

## 2. Solution Approach with Use Case
**Use case:** a fund's valuation desk must mark 1,441 bonds tonight; 713 have not traded
in 30 business days. The desk:
1. Drops `bonds.csv`, `trades.csv`, `curve.csv` into a folder and runs `illiquid run`. Bad
   rows are quarantined with reasons, not fatal.
2. The engine converts prints to G-spreads (YTM minus government curve) and predicts each
   spread as a rating×tenor anchor plus a learned residual from issuer, sector and
   own-history comparables.
3. **Conformal** 50/80/90/95% intervals map from spread to clean price, preserving coverage.
4. The desk reads per-ISIN quote cards, feeds `predictions.csv` downstream and audits
   calibration in the HTML report.

**Trade-offs.** Conformal over Bayesian/GP: valid under *any* model, whereas GP intervals
need the Gaussian model to be right. Spread over price: removes rates. Residual over
anchor: trees cannot extrapolate market-wide shocks; the anchor carries them.

## 3. User Interface Design
CLI: `illiquid run | quote <ISIN> | backtest | bench`. Quote cards show price, yield,
spread, duration, nested intervals and the evidence used. The HTML report charts
calibration, per-tier coverage, accuracy and adaptivity.

## 4. System Architecture & Technical Approach
`y = G(T,d) + s/10⁴`, `ŝ = anchor + f(x)`. `f` is a gradient-boosted median regressor; a
second booster on out-of-fold |residuals| gives the scale σ(x). Score `|y−ŝ|/σ`; threshold =
⌈(n+1)(1−α)⌉-th score; interval `ŝ ± qσ`. **Mondrian** groups (liquidity regime × rating
tier, fallback when n<40) give per-group guarantees.
Features are point-in-time and leave-one-out, from day×group **prefix sums**: 18k queries
in 30 ms. Trees suit tabular, NaN-heavy data and fit in CPU-seconds. The pricer
handles 6 day-count conventions, stubs, EOM, analytic duration and a vectorised Newton YTM.

## 5. Invariants, Concurrency & Edge Conditions
Guaranteed and tested (107 tests):
* **No look-ahead**: valuing as of *t* is bit-identical with or without post-*t* data.
* **Issuer-disjoint calibration** on **embargoed**, single-print targets, matching an
  illiquid bond's information set and target.
* Finite-sample coverage bounds (both sides, 20k simulated worlds); nested intervals; point
  inside every band; price-space coverage = spread-space coverage.
* Pricing: price↔yield round trip to 1e-9 (property-based), monotone and convex, par on
  coupon dates.
* **Concurrency/determinism**: output is bit-identical at 1, 4 and 16 threads and across
  batch compositions; benchmark worlds run in parallel processes.
* Adversarial: 5% fat-finger prints, garbage rows, unseen sector, brand-new issue,
  near-maturity bonds, unreachable prices (NaN, never garbage).

## 6. Empirical Benchmarks & Performance Metrics
**Data:** 80 synthetic markets (20 seeds × baseline/nonlinear/heavy-tail/credit-shock), each
with 300 issuers, ~1,600 bonds, 260 days, median 0.03 trades per bond-day, 0.5–3% bad
prints, hidden fair values. 90% coverage, illiquid bonds:

| variant | conformal | naive Gaussian | Gaussian, A+ & below |
|---|---|---|---|
| baseline | **91.3%** | 84.9% | 73.4% |
| credit shock | **91.8%** | 80.6% | 67.1% |

Illiquid MAE vs fair spread: **16.0 bps**; matrix pricing 36.3, last trade 23.5, issuer
curve 26.0 (credit shock: 21.8 vs 55.5). Next-trade backtest on actual prints: 92.2% at
90%. Per core: 1.35M prices/s, 370k YTM solves/s, quote p50 8.2 ms / p99 9.4 ms, full run
8.4 s. **Environment:** Linux x86-64 (Xeon 8480C), Python 3.12, NumPy 2.5, scikit-learn
1.9, `OMP_NUM_THREADS=1`. Tables: `bench/SUMMARY.md`.

## 7. Trade-Off Analysis & Scalability Limits
* **Space vs speed:** prefix-sum panels cost O(days × groups) memory but make each
  leave-one-out feature an O(1) lookup.
* **Flexibility vs speed:** NumPy/scikit-learn, not a compiled pricer; hot paths vectorised.
* Coverage is per group, not per bond (conditional coverage is impossible
  distribution-free); the 60-day calibration window adapts slowly after shocks.
* At 10× (16.5k bonds, 236k trades): 49 s; booster fitting 69%, per-bond repricing 20%.
  Fix: weekly refits with daily recalibration (validity needs only fresh scores), vectorised
  cash-flow pricing; at 100×, incremental rolling accumulators and stateless quote workers.

## 8. AI Assistance Audit Log
Tool: Claude Code (Claude Opus 5.5). Seven genuine AI defects, all caught by tests, are
logged in `docs/AI_AUDIT.md`.
**Example:** the AI calibrated on each bond-day's *median* print, but intervals claim to
cover a *single* print. Medians are less noisy, so liquid 95% intervals covered only about
92%. **Fix:** calibrate on single prints; coverage returned to nominal across 20 seeds.
**Example 2:** a vectorised Newton solver gave batch-dependent results, breaking the
bit-exact look-ahead test. **Fix:** freeze each element at convergence.
