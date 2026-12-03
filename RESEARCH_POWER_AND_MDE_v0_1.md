# Statistical power and minimum detectable effect (MDE) — v0.1

**Date:** 2026-12-03 · **Origin:** finding F1 relayed from MDV PS (Handoff note 2026-12-03), verified here with `research/minimum_detectable_effect_v0_1.py`.

## The calculation
For a one-sided test on daily excess returns, the smallest annualized information ratio (IR, Sharpe of the excess return) detectable with 80% power is approximately `(z(1−α/m) + z(0.80)) / √years`, where m is the Holm family size (Bonferroni bound for the strictest step).

| Design used in this repository | Years | Family | Minimum detectable IR |
|---|---|---|---|
| Full 10-year window, single test | 10 | 1 | 0.79 |
| Full 10-year window, Holm family 5 | 10 | 5 | 1.00 |
| 2-year final holdout, single test | 2 | 1 | 1.76 |
| 2-year holdout, Holm family 5 (T02/T05) | 2 | 5 | **2.24** |
| 2-year holdout, Holm family 9 (T06) | 2 | 9 | **2.39** |
| 2-year holdout, family 97 (ETF v0.5) | 2 | 97 | **2.92** |
| 2005–2026 combined, single test | 20 | 1 | 0.56 |

Years of independent data needed for 80% power: IR 0.3 → 69 (single test) / 112 (family 5); IR 0.5 → 25 / 40; IR 1.0 → 6 / 10.

## What this means
1. Every return test run so far could only have detected IR ≥ ~2.2. Realistic edges in liquid ETFs are IR 0.2–0.6. **The "0 approved" results mean "no huge edge", not "no edge".** They remain valid as negative results at that resolution and must not be re-tested hoping for a different answer.
2. Large risk effects are detectable: the T05-HIST drawdown test passed because cutting maximum drawdown from −42% to −11% is a large effect.
3. Research that can validate realistic edges must increase independent observations: pooled cross-sectional panels (many assets × many events), longer histories, or anytime-valid forward monitoring (e-values) that accumulates evidence month by month without inflating false positives.

## Mandatory rule from now on
Every pre-registration states its MDE (in the units of its primary statistic) **before** running. A test whose MDE exceeds any plausible effect must be redesigned or explicitly labelled "screen for large effects only".
