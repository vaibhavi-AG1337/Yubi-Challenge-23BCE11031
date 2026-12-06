# AI assistance audit log

**Tools used:** Claude Code (Anthropic), running the Claude Opus 5.5 model, used as a
pair-programmer for code generation, test writing and documentation drafts. No other LLM
was used. Every design decision below was reviewed, and every fix was verified by a test
that failed before the fix and passes after.

The entries are real defects introduced by AI-generated code during this build, in the
order they were found.

---

### 1. Calibrating on the wrong target: median vs single print (subtle, statistical)

* **What the AI wrote:** calibration scores computed against each bond-day's *median*
  traded spread, the same target used for training.
* **Symptom:** liquid-regime 95% intervals covered only about 92% in the first end-to-end run.
* **Diagnosis:** a conformal guarantee holds only if calibration scores and test scores
  measure the *same random quantity*. The interval claims to cover a *single executable
  print*. For bonds that trade several times a day, the median of several prints has much
  less noise than one print, so calibration residuals were systematically too small, and
  only for the most liquid bonds.
* **Fix:** the panel now keeps one single print per bond-day (`MarketPanel.single`). Training
  still uses the robust median, and calibration and the backtest score single prints
  (`FeatureBuilder.observed_single`). Liquid coverage moved to nominal (91.6% at 90% over
  20 seeds).

### 2. Batch-dependent Newton iterations broke reproducibility (subtle, numerical)

* **What the AI wrote:** a vectorised YTM solver that kept iterating *all* elements until
  the *whole batch* converged.
* **Symptom:** `test_valuation_ignores_the_future` failed. Valuing as of date *t* gave
  different prices depending on whether trades *after* *t* were present in the file, with
  differences of about 4 bps.
* **Diagnosis:** features matched to 1e-12 but not bitwise. Extra Newton iterations on
  already-converged trades changed the last bits, and the grouping by bond meant future
  trades changed how many iterations ran. Absolute-error boosting uses sign gradients, so a
  1e-12 perturbation can flip a sign and grow tree by tree into a 4 bps difference. Not a
  real look-ahead, but non-reproducible output, which is just as bad for an audit trail.
* **Fix:** each element is frozen the moment its own step is below tolerance, so every
  result depends only on its own inputs. The test now passes bit-for-bit.

### 3. Ground truth measured against a different curve than the model

* **What the AI wrote:** the generator defined "true" spreads against its latent continuous
  Nelson–Siegel curve. The engine measures G-spread against the *published* curve (a rounded
  tenor grid, linearly interpolated), which is the market convention.
* **Symptom:** `test_coverage_identical_in_price_and_spread_space` failed. Price-space and
  spread-space coverage disagreed slightly, although they must be equivalent.
* **Fix:** the generator builds `GovtCurve` from the curve it publishes and defines fair
  yields against it, so truth and model use one definition.

### 4. Weighted conformal learned the *date*, not the covariate shift

* **What the AI wrote:** a density-ratio classifier fitted on *all* model features.
* **Symptom:** `--method weighted` produced infinite intervals for most bonds.
* **Diagnosis:** every test row shares the valuation date, so date-level features (curve
  level, rating-level spread, momentum) are constant across the test set. The classifier
  separated calibration from test rows almost perfectly, and the extreme weights made the
  weighted quantile infinite.
* **Fix:** the shift model uses bond characteristics and liquidity only (`SHIFT_FEATURES`).
  A test now requires finite, nested intervals.

### 5. 30/360 coupons computed from the day count

* **What the AI wrote:** coupon amount = rate × year fraction for every convention.
* **Symptom:** a par bond under 30/360 with monthly coupons did not price at 100 on a coupon
  date. Bond basis counts 31 Jan to 28 Feb as 28/360, not 30/360.
* **Fix:** under ICMA and 30/360 conventions a regular coupon is exactly `c/f` (day count
  for accrual and stubs only). Actual-day coupons are kept for ACT/365F, ACT/360 and
  ACT/ACT-ISDA (Indian SEBI practice). Accrued interest = coupon × accrued fraction.

### 6. Yields of bonds days from maturity treated as spread observations

* **Symptom:** own-residual features reached more than 1,000 bps.
* **Diagnosis:** with a few days left, a 0.0001 price tick (or a bad print) moves the yield
  by tens or hundreds of bps, so those spreads are noise.
* **Fix:** prints with under 3 months to maturity are excluded from the spread panel, and
  such bonds are flagged `in_scope = False`.

### 7. A pandas attribute trap (minor)

An exploratory script used `bonds.isin` to mean the ISIN column. On a DataFrame that is the
`.isin()` *method*, and the script crashed with `TypeError`. The codebase always indexes
`df["isin"]`.
