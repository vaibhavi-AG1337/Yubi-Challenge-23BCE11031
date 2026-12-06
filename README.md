# Illiquid bond valuation with distribution-free confidence intervals

**Problem 2: Illiquid Asset Valuation & Uncertainty Calibration.**
This engine prices fixed-income instruments that rarely trade. For each bond it outputs a
clean price, yield and G-spread, plus **conformal prediction intervals**. The 90%
interval contains the next executable print at least 90% of the time. That guarantee holds
in finite samples, without distributional assumptions, and is verified empirically below.

CPU only (no GPU). The end-to-end demo runs in about 20 s.

---

## Quick start: one command

```bash
make run          # docker build + generate sample market + value + backtest + quote (< 3 min)
make test         # all 107 tests (unit, property-based, invariant, statistical) in the container
```

Then open the report in a browser: `open out/report.html` (macOS), `xdg-open out/report.html`
(Linux), `start out\report.html` (Windows), or double-click the file. A preview of what it
contains is in [Sample report](#sample-report-from-make-run) below.

Without `make` (for example on Windows), the same thing is:

```bash
docker build -t yubi-illiquid .
docker run --rm -v "$PWD/out:/app/out" yubi-illiquid              # = make run
docker run --rm --entrypoint pytest yubi-illiquid -q -n 4           # = make test (107 tests)
```

On Windows PowerShell, write the volume as `-v "${PWD}/out:/app/out"`.

`make run` builds the pinned image and runs `illiquid demo`, which:

1. loads `data/sample/` (or generates it if missing);
2. values all 1,441 live bonds as of the valuation date;
3. runs a next-trade backtest;
4. writes `out/predictions.csv`, `out/metrics.json`, `out/report.html`,
   `out/rejects.csv` and the report's charts as PNGs in `out/figures/`;
5. prints a sample quote (last digits vary slightly by CPU architecture; see
   [Reproducibility](#reproducibility)):

```
SYN00000001  ISSUER-0000  AAA  PSU
  valuation date     2026-10-30   regime: illiquid   tenor 0.47y
  clean price        100.3540   (dirty 103.7566, accrued 3.4027)
  yield / G-spread   5.507 %  /  15.8 bps   (mod. duration 0.44)
   90% interval      price [100.2827, 100.4254]   spread [0.2, 31.3] bps
   ...
  evidence           anchor=25.2 bps (source 0), bucket obs=151, issuer obs=13, own trades=2, ...
```

| Command | What it does |
|---|---|
| `make test` | Full test suite (107 tests: unit, property-based, invariant, statistical) inside the container |
| `make docker-bench` | 80-world statistical benchmark + 10× scaling run, inside the container (`docker run --rm -e OMP_NUM_THREADS=1 -v "$PWD/bench:/app/bench" yubi-illiquid bench --out bench --workers 8`) |
| `make local-run` / `local-test` / `local-bench` | Same, without Docker (needs [uv](https://docs.astral.sh/uv/)) |
| `make lint` | ruff check + format check |

**Run it on your own data** (CSV contract below):

```bash
docker run --rm -v /path/to/your/data:/data -v "$PWD/out:/app/out" yubi-illiquid \
    run --data /data --out out --coverage 0.8,0.9,0.99 --backtest-days 20
docker run --rm -v "$PWD/out:/app/out" yubi-illiquid quote <ISIN> --predictions out/predictions.csv
```

## Headline results

These come from 80 independent synthetic markets: 20 seeds × 4 market variants. Each
market has about 1,600 bonds and a year of trades, with hidden ground truth.

![Coverage across 20 seeds](bench/coverage_by_seed.png)

**Coverage of the 90% interval for illiquid bonds**, measured against the hidden next
print. The mean is over 20 seeds.

| market variant | **conformal (ours)** | naive Gaussian | ours, worst rating tier | Gaussian, worst rating tier |
|---|---|---|---|---|
| baseline | **91.3%** | 84.9% | 90.7% | 73.4% |
| nonlinear spreads | **90.3%** | 84.0% | 89.9% | 72.0% |
| heavy tails + 3% bad prints | **91.2%** | 97.5% (2× wider) | 90.5% | 95.2% |
| sector credit shock | **91.8%** | 80.6% | 90.8% | 67.1% |

![Accuracy by market variant](bench/accuracy_by_variant.png)

**Accuracy on illiquid bonds**: MAE against the hidden fair spread, mean over 20 seeds.

| method | baseline | stress |
|---|---|---|
| **model** | **16.0 bps** | **21.8 bps** |
| issuer curve | 26.0 | 33.4 |
| last trade carried forward | 23.5 | 42.5 |
| matrix pricing (rating × tenor) | 36.3 | 55.5 |

**Next-trade backtest against actual prints**, which needs no hidden truth: 90% coverage of
92.2% with the bond's own recent trades hidden, and 90.0% without. The full tables are in
[`bench/SUMMARY.md`](bench/SUMMARY.md).

## Sample report (from `make run`)

These are the charts from `out/report.html` for the committed sample market
(`data/sample/`, seed 42; 638 illiquid bonds scored against hidden truth). `make run`
regenerates them in `out/figures/`. The HTML report also has every chart's underlying
table, the liquid-regime results, the backtest tables and stage timings.

| | |
|---|---|
| ![Calibration](docs/img/calibration.png) | ![Coverage by rating tier](docs/img/tier_coverage.png) |
| **Calibration.** Conformal intervals (blue) sit on the diagonal: 51/80/92/95% at nominal 50/80/90/95. Naive Gaussian intervals (orange), built from the same point model, are off at 64/87/90/94%. Their 90% looks fine overall here, but the tier chart shows why. | **Coverage within each rating tier.** Gaussian intervals are systematically wrong by credit quality: 99.5% on AAA–AA+, 83% on A+ and below. Conformal stays at 87–97% in this single run, with 78–346 bonds per tier so a few points of noise; the 20-seed mean per tier is 90.7–91.7%. |
| ![Accuracy](docs/img/accuracy.png) | ![Adaptivity](docs/img/adaptivity.png) |
| **Point accuracy** against the hidden fair spread, compared with the industry heuristics. | **Adaptivity.** Interval width tracks actual error: bonds with fewer comparables get wider bands. |

![Example bonds](docs/img/examples.png)

**Individual illiquid bonds.** Estimate (dot), 90% price interval (bar), the hidden fair
price (black tick) and the hidden next print (orange ×) that the interval must cover.

## Architecture: execution flow

```mermaid
flowchart LR
    A[bonds.csv<br/>trades.csv<br/>curve.csv] --> B[schema.validate<br/>quarantine bad rows]
    B --> C[MarketPanel<br/>YTM → G-spread per trade<br/>bond × day panel]
    C --> D[FeatureBuilder<br/>point-in-time, leave-one-out<br/>prefix-sum aggregates]
    D --> E{issuer-disjoint split}
    E -->|60% issuers| F[SpreadModel<br/>median booster + cross-fitted scale booster]
    E -->|40% issuers| G[Calibration set<br/>embargoed, 1 print per bond]
    F --> G
    G --> H[Mondrian conformal<br/>regime × rating tier]
    F --> I[Value live bonds<br/>spread ± q·σ]
    H --> I
    I --> J[Pricer: spread → yield → clean price<br/>bounds swap, coverage preserved]
    J --> K[predictions.csv · metrics.json · report.html]
```

| module | responsibility |
|---|---|
| `pricing/` | day counts (6 conventions), schedules (stubs, EOM), vectorised pricer, YTM, duration/convexity, government curve |
| `data/schema.py` | input contract; structural errors are fatal, row errors are quarantined with a reason |
| `data/generator.py` | synthetic market with hidden fair values; 4 variants |
| `panel.py` | trades → G-spreads → bond × day panel (median and single print) |
| `features.py` | leakage-free comparable features (anchor, issuer/sector premia, own history) |
| `model.py` | point (median) and scale boosters |
| `conformal.py` | split / Mondrian / weighted conformal, finite-sample quantiles |
| `pipeline.py` | `Valuer.fit(cutoff)` → `predict`; valuation run; next-trade backtest |
| `evaluation.py` | coverage with Wilson CIs, interval score, paired-bootstrap accuracy gains |
| `report.py`, `cli.py`, `bench.py` | HTML report, CLI, statistical benchmark |

Design rationale, the maths and known limitations are in
[`docs/DESIGN.md`](docs/DESIGN.md). The AI-assistance log is in
[`docs/AI_AUDIT.md`](docs/AI_AUDIT.md).

## Input contract

| file | required columns | optional |
|---|---|---|
| `bonds.csv` | `isin, issuer, sector, rating, coupon_pct, frequency (0/1/2/4/12), day_count, issue_date, maturity_date` | `issue_size_cr, secured` |
| `trades.csv` | `trade_date, isin, clean_price` (per 100 face) | `size_cr` |
| `curve.csv` | `date, tenor_years, yield_pct` (government curve; defines the business-day calendar) | |
| `truth.csv` | synthetic only: enables the ground-truth evaluation | |

* Ratings such as `CRISIL AA+ (CE)` or `ICRA A-/Stable` are normalised. Short-term ratings
  (`A1+`) are rejected.
* Day-count aliases (`ACT/365`, `30/360 Bond Basis`, ...) are parsed.
* The valuation date defaults to the last curve date. Only trades strictly before it are
  used.

## Tests: what is proven

`tests/` holds 107 tests and runs in about 30 s with `-n 4`.

- **Financial maths**:
  - property-based (Hypothesis) price ↔ yield round trip to 1e-9 over random bonds,
    conventions and yields;
  - price strictly decreasing and convex;
  - analytic duration equals finite difference;
  - par bond prices at 100 on coupon dates;
  - short stubs, EOM, ISDA leap-year split, 30/360 vs 30E/360 edge dates;
  - the coupon on the settlement date belongs to the seller;
  - an unreachable price gives NaN.
- **Conformal**:
  - finite-sample guarantee, *both* bounds, over 20k simulated worlds per (n, α);
  - nestedness;
  - Mondrian fixes per-group coverage where pooled fails;
  - weighted reduces to split with equal weights.
- **Leakage invariants**:
  - scrambling the future leaves features bit-identical;
  - leave-one-out anchors;
  - the embargo hides own trades;
  - valuing as of *t* is bit-identical with or without post-*t* data in the files.
- **Pipeline invariants**:
  - determinism;
  - issuer-disjoint calibration;
  - the point lies inside nested intervals in both price and spread space;
  - price-space coverage equals spread-space coverage;
  - unseen sector or new issue with no history is still priced;
  - 40 garbage rows are quarantined and the run completes;
  - with 5% fat-finger prints, coverage holds.
- **Statistical** (6 independent worlds): mean coverage within 4 pp of nominal at
  50/80/90/95%; the model beats matrix pricing in every world; interval width correlates
  with error.
- **Submission**: `SUBMISSION.md` stays at or under 800 words.

## Reproducibility

* Base images are pinned by digest (`python:3.12-slim-bookworm`, `uv 0.13.13`).
* Every dependency is pinned exactly in `pyproject.toml` and by hash in `uv.lock`.
  `uv sync --frozen` fails on drift.
* All randomness is seeded. The YTM solver freezes each element at convergence, so results
  are bit-identical regardless of batch composition.
* **Same CPU architecture means bit-identical results; different architectures differ in the
  last digits.** On Apple Silicon Docker builds an ARM64 image. Its floating-point results
  differ from x86-64 in the last bits, and absolute-error boosting (sign gradients)
  magnifies those into small differences in the output. Example from the sample run: quote
  100.3635 on ARM64 vs 100.3540 on x86-64, and illiquid 90% coverage 90.8% vs 92.2%. The
  numbers in this README come from x86-64, the same as CI. The statistical conclusions do
  not depend on architecture, and all 107 tests pass on both.
* CI (`.github/workflows/ci.yml`) runs lint, the tests, `make run` timed against the
  3-minute budget, and the tests inside the image.

## Assumptions

* Settlement equals the valuation date. Coupon dates are unadjusted (no holiday calendar).
* Fixed-coupon bullets only: no calls or puts, floaters or amortisers.
* Prints with under 3 months to maturity are excluded from spread estimation, because a
  0.0001 price tick is worth tens of bps there. Such bonds are still quoted but flagged
  `in_scope = False`.
* The sample market is synthetic: ISINs are prefixed `SYN` and issuers are `ISSUER-nnnn`.
  The engine itself is data-agnostic.
