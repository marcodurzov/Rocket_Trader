# T07 — News-intensity event study — pre-registration v0.1

**Registered:** 2026-12-03, before any T07 data was downloaded. **Code:** `rocket_trader_news_event_study_t07_v0_1.py` (offline tests `..._test.py`). **Program link:** hypothesis H07 (`RESEARCH_HYPOTHESIS_PROGRAM.md`), mandatory design in `HISTORY.md` "Financial/political/social/news event validation". **Prior-work search:** HISTORY, Handoff journal and remote branches checked — H07 has never been tested; news branches are observers only.

## Motivation
The user asked whether the engine can read news early and anticipate rises/falls. This is the first point-in-time test of whether *abnormal news attention* on a stock carries information about the next day. Raw news remains forbidden from opening or enlarging positions regardless of the outcome.

## Data (fixed)
- Universe: 30 US large caps — AAPL ABBV AMZN AVGO BAC COST CSCO CVX DIS GOOGL HD INTC JNJ JPM KO MA META MRK MSFT NFLX NVDA ORCL PEP PFE PG TSLA UNH V WMT XOM. Market proxy SPY. Survivorship bias acknowledged (today's large caps).
- Prices: Alpaca SIP daily bars, split/dividend adjusted, last 3 years ending at the latest completed session (+100 days of baseline warm-up).
- News: Alpaca `/v1beta1/news` (Benzinga), `created_at` timestamps, headlines only for deduplication; nothing published.

## Event definition (fixed)
- Decision cutoff 15:30 ET per session (30 min before an early close). An item belongs to the first session whose cutoff is ≥ `created_at`.
- Per symbol/session count, deduplicating identical normalized headlines within the same session.
- Event: count > mean + 2·max(sd, 1) of the previous 60 sessions (≥ 40 required), and count ≥ 3.

## Outcome
Abnormal return AR = stock return − SPY return. Event-day AR_t (close t−1 → close t) and next-day AR_{t+1} (close t → close t+1). Caveat: a real decision at 15:30–15:50 would not know the final close of t; H3 is therefore an upper bound.

## Hypotheses (Holm family of 3, α = 0.05)
- **H1 volatility:** mean |AR_{t+1}| on event days − non-event days > 0 (one-sided).
- **H2 drift:** mean AR_{t+1} on event days ≠ 0 (two-sided).
- **H3 continuation:** mean sign(AR_t)·AR_{t+1} on event days ≠ 0 (two-sided; negative = reversal).

Null distribution: 2,000 placebo series built by circularly shifting each symbol's event series independently by ≥ 20 sessions (preserves clustering and autocorrelation). Seed 20261203.

## Pass criteria
- At least 200 events.
- H1 passes if Holm p < 0.05 **and** event/non-event |AR| ratio ≥ 1.25.
- H2/H3 pass if Holm p < 0.05 **and** |effect| > 20 bps (2× a 5 bps/side round trip).

## Minimum detectable effect (stated before running)
With σ(AR) ≈ 1.5% and ≈ 900 events: signed MDE ≈ (z₀.₉₉₂ + z₀.₈)·1.5%/√900 ≈ **16 bps** for H2/H3, below the 20 bps practicality bar, so the design can detect any economically useful drift. The realized MDE is reported from the data.

## Allowed use of results
- H1 pass → may feed a **risk-reduction** input only (e.g. skip new entries or reduce size the day after abnormal news), via a separate shadow pre-registration.
- H2/H3 pass → only motivates a separate forward (out-of-sample) pre-registration; no execution.
- Any fail is recorded in the Handoff and not re-tuned (thresholds, windows and universe are frozen).
