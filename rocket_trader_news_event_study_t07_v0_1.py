#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""T07 — point-in-time news-intensity event study (research only, no orders).

Pre-registration: RESEARCH_T07_NEWS_EVENT_STUDY_PREREGISTRATION_v0_1.md.

Question: when a large-cap stock receives abnormally many Alpaca/Benzinga news
items before 15:30 ET, does the next close-to-close market-adjusted return
behave differently?  H1 volatility (|AR| larger), H2 signed drift, H3
continuation of the event-day move.  Holm family of 3, circular-shift
permutation within symbol (placebo timestamps), 2x cost practicality bar.

Output is aggregate-only (no headlines, no article ids) so public logs are safe.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import time
from datetime import datetime, time as dtime, timedelta, timezone
from pathlib import Path
from statistics import NormalDist
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

VERSION = "0.1"
EXPERIMENT_ID = "T07-NEWS-INTENSITY-v0.1"
PREREG = "RESEARCH_T07_NEWS_EVENT_STUDY_PREREGISTRATION_v0_1.md"
NY = ZoneInfo("America/New_York")
NEWS_URL = "https://data.alpaca.markets/v1beta1/news"

UNIVERSE = ("AAPL", "ABBV", "AMZN", "AVGO", "BAC", "COST", "CSCO", "CVX", "DIS", "GOOGL",
            "HD", "INTC", "JNJ", "JPM", "KO", "MA", "META", "MRK", "MSFT", "NFLX",
            "NVDA", "ORCL", "PEP", "PFE", "PG", "TSLA", "UNH", "V", "WMT", "XOM")
MARKET = "SPY"
YEARS = 3
CUTOFF_ET = dtime(15, 30)
BASELINE = 60
MIN_BASELINE = 40
Z_THRESHOLD = 2.0
MIN_COUNT = 3
STD_FLOOR = 1.0
PERM_REPS = 2000
MIN_SHIFT = 20
SEED = 20261203
ALPHA = 0.05
FAMILY = 3
COST_BPS_SIDE = 5.0
H1_MIN_RATIO = 1.25
MIN_EVENTS = 200


# ---------------------------------------------------------------- news ingest

def _norm_headline(h: str) -> str:
    return re.sub(r"[^a-z0-9 ]", "", (h or "").lower()).strip()[:120]


def fetch_news(symbols: Sequence[str], start: datetime, end: datetime, *,
               get: Optional[Callable[..., Any]] = None, sleep: Callable[[float], None] = time.sleep,
               max_pages: int = 20000) -> List[Dict[str, Any]]:
    """Page through Alpaca news (ascending). Returns minimal dicts {created_at, symbols, headline}."""
    if get is None:
        import requests
        key, sec = os.getenv("ALPACA_API_KEY"), os.getenv("ALPACA_SECRET_KEY")
        if not key or not sec:
            raise RuntimeError("Alpaca credentials missing")
        session = requests.Session()
        session.headers.update({"APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": sec})
        get = lambda params: session.get(NEWS_URL, params=params, timeout=30)  # noqa: E731
    out: List[Dict[str, Any]] = []
    token = None
    for _ in range(max_pages):
        params = {"symbols": ",".join(symbols), "start": start.isoformat().replace("+00:00", "Z"),
                  "end": end.isoformat().replace("+00:00", "Z"), "limit": 50, "sort": "asc",
                  "include_content": "false"}
        if token:
            params["page_token"] = token
        for attempt in range(6):
            r = get(params)
            if r.status_code == 429 or r.status_code >= 500:
                sleep(min(60, 2 ** attempt * 2))
                continue
            break
        if r.status_code != 200:
            raise RuntimeError(f"news HTTP {r.status_code}")
        body = r.json()
        for n in body.get("news") or []:
            out.append({"created_at": n.get("created_at"), "symbols": n.get("symbols") or [],
                        "headline": n.get("headline") or ""})
        token = body.get("next_page_token")
        if not token:
            return out
        sleep(0.31)  # stay under 200 requests/minute
    raise RuntimeError("news pagination exceeded max_pages")


def session_cutoffs(sessions: pd.DatetimeIndex, closes: Optional[pd.Series] = None) -> pd.Series:
    """15:30 ET decision cutoff per session (or 30 minutes before an early close), as UTC."""
    vals = []
    for d in sessions:
        c = datetime.combine(d.date(), CUTOFF_ET, tzinfo=NY)
        if closes is not None:
            early = closes.loc[d].to_pydatetime() - timedelta(minutes=30)
            c = min(c, early.astimezone(NY))
        vals.append(pd.Timestamp(c).tz_convert("UTC"))
    return pd.Series(vals, index=sessions)


def daily_counts(news: Iterable[Dict[str, Any]], symbols: Sequence[str], cutoffs: pd.Series) -> pd.DataFrame:
    """Count deduplicated items per symbol per session; item belongs to first session whose cutoff >= created_at."""
    cut = cutoffs.values.astype("datetime64[ns]")
    counts = pd.DataFrame(0, index=cutoffs.index, columns=list(symbols), dtype=float)
    seen = set()
    for n in news:
        ts = pd.Timestamp(n["created_at"]).tz_convert("UTC").tz_localize(None).to_datetime64()
        i = int(np.searchsorted(cut, ts, side="left"))
        if i >= len(cut):
            continue
        h = _norm_headline(n["headline"])
        for s in n["symbols"]:
            if s in counts.columns:
                key = (s, i, h)
                if h and key in seen:  # syndicated duplicate in same session
                    continue
                seen.add(key)
                counts.iat[i, counts.columns.get_loc(s)] += 1
    return counts


# ---------------------------------------------------------------- statistics

def event_flags(counts: pd.DataFrame) -> pd.DataFrame:
    prev = counts.shift(1).rolling(BASELINE, min_periods=MIN_BASELINE)
    mu, sd = prev.mean(), prev.std().clip(lower=STD_FLOOR)
    z = (counts - mu) / sd
    flags = (z > Z_THRESHOLD) & (counts >= MIN_COUNT)
    return flags.where(mu.notna(), other=False).astype(bool)


def abnormal_returns(close: pd.DataFrame, market: pd.Series) -> pd.DataFrame:
    r = close.pct_change()
    return r.sub(market.pct_change(), axis=0)


def statistics(flags: pd.DataFrame, ar_today: pd.DataFrame, ar_next: pd.DataFrame) -> Dict[str, float]:
    """Pooled panel statistics for one flag configuration."""
    valid = ar_next.notna() & ar_today.notna() & flags.notna()
    f = flags & valid
    nf = (~flags) & valid
    a_next, a_today = ar_next.values, ar_today.values
    fe, ne = f.values, nf.values
    n_ev = int(fe.sum())
    if n_ev == 0:
        return {"n_events": 0, "h1": float("nan"), "h2": float("nan"), "h3": float("nan")}
    abs_ev, abs_ne = np.abs(a_next[fe]).mean(), np.abs(a_next[ne]).mean()
    return {
        "n_events": n_ev,
        "n_controls": int(ne.sum()),
        "h1": float(abs_ev - abs_ne),
        "h1_ratio": float(abs_ev / abs_ne) if abs_ne > 0 else float("nan"),
        "h2": float(a_next[fe].mean()),
        "h3": float((np.sign(a_today[fe]) * a_next[fe]).mean()),
        "control_h2": float(a_next[ne].mean()),
        "control_h3": float((np.sign(a_today[ne]) * a_next[ne]).mean()),
        "sd_ar_next": float(np.nanstd(a_next[valid.values])),
    }


def permutation_pvalues(flags: pd.DataFrame, ar_today: pd.DataFrame, ar_next: pd.DataFrame,
                        reps: int = PERM_REPS, seed: int = SEED) -> Dict[str, Any]:
    """Circular-shift each symbol's event series independently (placebo timestamps).

    H1 one-sided (greater); H2, H3 two-sided (|stat|)."""
    obs = statistics(flags, ar_today, ar_next)
    rng = np.random.default_rng(seed)
    n = len(flags)
    fv = flags.values
    ge = {"h1": 0, "h2": 0, "h3": 0}
    for _ in range(reps):
        sh = np.empty_like(fv)
        for j in range(fv.shape[1]):
            k = int(rng.integers(MIN_SHIFT, n - MIN_SHIFT))
            sh[:, j] = np.roll(fv[:, j], k)
        st = statistics(pd.DataFrame(sh, index=flags.index, columns=flags.columns), ar_today, ar_next)
        ge["h1"] += st["h1"] >= obs["h1"]
        ge["h2"] += abs(st["h2"]) >= abs(obs["h2"])
        ge["h3"] += abs(st["h3"]) >= abs(obs["h3"])
    p = {k: (1 + v) / (1 + reps) for k, v in ge.items()}
    return {"observed": obs, "p_raw": p}


def holm(p: Dict[str, float]) -> Dict[str, float]:
    items = sorted(p.items(), key=lambda kv: kv[1])
    m, run, out = len(items), 0.0, {}
    for i, (k, v) in enumerate(items):
        run = max(run, min(1.0, (m - i) * v))
        out[k] = run
    return out


def mde_bps(sd_ar: float, n_events: int, alpha: float = ALPHA, family: int = FAMILY, power: float = 0.8) -> float:
    N = NormalDist()
    return 1e4 * (N.inv_cdf(1 - alpha / family / 2) + N.inv_cdf(power)) * sd_ar / math.sqrt(max(n_events, 1))


def decide(res: Dict[str, Any]) -> Dict[str, Any]:
    obs, ph = res["observed"], res["p_holm"]
    hurdle = 2 * 2 * COST_BPS_SIDE / 1e4  # 2x round-trip cost
    enough = obs["n_events"] >= MIN_EVENTS
    return {
        "enough_events": enough,
        "H1_volatility_pass": bool(enough and ph["h1"] < ALPHA and obs["h1_ratio"] >= H1_MIN_RATIO),
        "H2_drift_pass": bool(enough and ph["h2"] < ALPHA and abs(obs["h2"]) > hurdle),
        "H3_continuation_pass": bool(enough and ph["h3"] < ALPHA and abs(obs["h3"]) > hurdle),
        "allowed_use": "risk-reduction input only (H1); any H2/H3 pass requires a separate forward pre-registration",
    }


def run_study(close: pd.DataFrame, market: pd.Series, counts: pd.DataFrame, reps: int = PERM_REPS) -> Dict[str, Any]:
    close, counts = close.align(counts, join="inner", axis=0)
    market = market.reindex(close.index)
    ar = abnormal_returns(close, market)
    ar_next = ar.shift(-1)
    flags = event_flags(counts)
    res = permutation_pvalues(flags, ar, ar_next, reps=reps)
    res["p_holm"] = holm(res["p_raw"])
    obs = res["observed"]
    res["mde_bps_signed"] = round(mde_bps(obs.get("sd_ar_next", float("nan")), obs["n_events"]), 1)
    res["decision"] = decide(res)
    res["events_per_symbol"] = {s: int(v) for s, v in flags.sum().items()}
    res["sessions"] = int(len(close))
    res["mean_items_per_symbol_day"] = round(float(counts.values.mean()), 3)
    return res


# ---------------------------------------------------------------- orchestration

def _session_date(ts: pd.Series) -> pd.DatetimeIndex:
    return pd.DatetimeIndex((pd.to_datetime(ts, utc=True) + pd.Timedelta(hours=12)).dt.date.astype("datetime64[ns]"))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--output", required=True)
    ap.add_argument("--reps", type=int, default=PERM_REPS)
    a = ap.parse_args()
    import exchange_calendars as xcals
    from rocket_trader_equity_multiyear_research_v0_4 import fetch_daily_bars, historical_request_end

    end = historical_request_end()
    frames = {}
    for s in (*UNIVERSE, MARKET):
        f = fetch_daily_bars(s, years=YEARS + 1, feed_name="SIP", end=end)
        frames[s] = pd.Series(f["close"].values, index=_session_date(f["timestamp"]))
    close = pd.DataFrame({s: frames[s] for s in UNIVERSE}).dropna()
    start_session = close.index[-1] - pd.DateOffset(years=YEARS) - pd.Timedelta(days=100)  # +baseline warmup
    close = close[close.index >= start_session]
    cal = xcals.get_calendar("XNYS")
    sessions = close.index
    closes = pd.Series([cal.session_close(pd.Timestamp(d.date())) for d in sessions], index=sessions)
    cut = session_cutoffs(sessions, closes)
    news_start = (cut.iloc[0] - pd.Timedelta(days=5)).to_pydatetime()
    news = fetch_news(UNIVERSE, news_start, cut.iloc[-1].to_pydatetime())
    counts = daily_counts(news, UNIVERSE, cut)
    res = run_study(close, frames[MARKET], counts, reps=a.reps)
    out = {"experiment_id": EXPERIMENT_ID, "version": VERSION, "preregistration": PREREG,
           "mode": "RESEARCH_ONLY", "orders_enabled": False, "news_items_fetched": len(news),
           "window": [str(sessions[0].date()), str(sessions[-1].date())], **res}
    Path(a.output).parent.mkdir(parents=True, exist_ok=True)
    Path(a.output).write_text(json.dumps(out, indent=2, default=float))
    print("ROCKET_TRADER_T07_SUMMARY " + json.dumps({k: out[k] for k in (
        "window", "news_items_fetched", "sessions", "mean_items_per_symbol_day", "observed", "p_raw", "p_holm",
        "mde_bps_signed", "decision")}, default=float))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
