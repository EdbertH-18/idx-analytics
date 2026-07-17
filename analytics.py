"""
analytics.py — portfolio math: beta vs IHSG and a Monte Carlo simulation.

Price history comes from chart.fetch_ohlcv() (Yahoo Finance); the IHSG index
is fetched as ^JKSE. All math is stdlib (statistics + random) — no numpy.

Risk profiles scale market exposure; the non-exposed remainder is parked at a
deposit-like risk-free rate:
  aman       → 50% exposure  (defensive)
  base       → 100% exposure (current mix as-is)
  aggressive → 150% exposure (leverage / concentration proxy)
"""

import asyncio
import math
import random
import statistics
from datetime import datetime, timedelta
from typing import Optional
import chart

IHSG_SYMBOL = "^JKSE"
RISK_FREE_ANNUAL = 0.055          # IDR deposit rate proxy
TRADING_DAYS = 252
MIN_OVERLAP = 30                  # min shared trading days to compute beta

PROFILES = {
    "aman":       0.5,
    "base":       1.0,
    "aggressive": 1.5,
}


# ── Returns ───────────────────────────────────────────────────

def _returns_by_date(candles: list[dict], days: int = 365) -> dict[str, float]:
    """Daily close-to-close returns keyed by date, limited to the last `days`."""
    cutoff = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")
    recent = [c for c in candles if c["time"] >= cutoff]
    rets = {}
    for prev, cur in zip(recent, recent[1:]):
        if prev["close"]:
            rets[cur["time"]] = cur["close"] / prev["close"] - 1
    return rets


async def _fetch_returns(symbol: str) -> dict[str, float]:
    try:
        return _returns_by_date(await chart.fetch_ohlcv(symbol))
    except Exception:
        return {}


# ── Beta vs IHSG (req 9) ──────────────────────────────────────

def _cov(xs: list, ys: list) -> float:
    # statistics.covariance is 3.10+ and the venv may run 3.9 — compute manually
    mx, my = statistics.mean(xs), statistics.mean(ys)
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / (len(xs) - 1)


def _beta(stock_rets: dict, index_rets: dict) -> Optional[float]:
    dates = sorted(set(stock_rets) & set(index_rets))
    if len(dates) < MIN_OVERLAP:
        return None
    s = [stock_rets[d] for d in dates]
    m = [index_rets[d] for d in dates]
    var_m = statistics.variance(m)
    if not var_m:
        return None
    return round(_cov(s, m) / var_m, 2)


async def compute_betas(positions: list[dict]) -> dict:
    """Per-holding beta + value-weighted portfolio beta."""
    sem = asyncio.Semaphore(4)

    async def guarded(sym):
        async with sem:
            return await _fetch_returns(sym)

    tickers = [p["ticker"] for p in positions]
    results = await asyncio.gather(_fetch_returns(IHSG_SYMBOL),
                                   *[guarded(t) for t in tickers])
    index_rets, stock_rets = results[0], dict(zip(tickers, results[1:]))
    if not index_rets:
        raise ValueError("Could not fetch IHSG (^JKSE) history from Yahoo Finance")

    total_value = sum(p["market_value"] for p in positions) or 1
    rows, weighted, covered = [], 0.0, 0.0
    for p in positions:
        b = _beta(stock_rets.get(p["ticker"], {}), index_rets)
        w = p["market_value"] / total_value
        rows.append({"ticker": p["ticker"], "beta": b, "weight_pct": round(w * 100, 1)})
        if b is not None:
            weighted += b * w
            covered += w

    return {
        "index": IHSG_SYMBOL,
        "portfolio_beta": round(weighted / covered, 2) if covered else None,
        "coverage_pct": round(covered * 100, 1),   # weight share with enough history
        "holdings": rows,
    }


# ── Portfolio return series (feeds Monte Carlo) ───────────────

async def portfolio_return_series(positions: list[dict]) -> list[float]:
    """Value-weighted daily returns over dates shared by all fetchable holdings."""
    sem = asyncio.Semaphore(4)

    async def guarded(sym):
        async with sem:
            return await _fetch_returns(sym)

    tickers = [p["ticker"] for p in positions]
    fetched = await asyncio.gather(*[guarded(t) for t in tickers])
    per_stock = {t: r for t, r in zip(tickers, fetched) if r}
    if not per_stock:
        raise ValueError("No price history available for any holding")

    usable = [p for p in positions if p["ticker"] in per_stock]
    total = sum(p["market_value"] for p in usable) or 1
    weights = {p["ticker"]: p["market_value"] / total for p in usable}

    dates = set.intersection(*(set(r) for r in per_stock.values()))
    return [sum(per_stock[t][d] * weights[t] for t in per_stock)
            for d in sorted(dates)]


# ── Monte Carlo (reqs 7–8) ────────────────────────────────────

def monte_carlo(returns: list[float], current_value: float, cost_basis: float,
                profile: str = "base", n_paths: int = 2000,
                horizon: int = TRADING_DAYS, seed: Optional[int] = None) -> dict:
    """Simulate portfolio value paths; report percentile bands and recovery odds.

    Recovery = path touching cost_basis (break-even on invested capital).
    """
    if len(returns) < MIN_OVERLAP:
        raise ValueError(f"Not enough return history ({len(returns)} days) to simulate")

    exposure = PROFILES.get(profile, PROFILES["base"])
    # Calibrate on log returns (GBM-style) — arithmetic means badly overstate
    # compounded growth for high-volatility small caps
    log_rets = [math.log1p(r) for r in returns if r > -1]
    mu, sigma = statistics.mean(log_rets), statistics.stdev(log_rets)
    rf_daily = math.log1p(RISK_FREE_ANNUAL) / TRADING_DAYS
    cash = max(1 - exposure, 0)
    mu_p = exposure * mu + cash * rf_daily
    sigma_p = exposure * sigma

    rng = random.Random(seed)
    step = 5   # keep response payload small: sample bands every 5 trading days
    sample_days = list(range(0, horizon + 1, step))

    finals, recovery_days = [], []
    sampled = {d: [] for d in sample_days}

    for _ in range(n_paths):
        v, recovered_at = current_value, None
        if 0 in sampled:
            sampled[0].append(v)
        for day in range(1, horizon + 1):
            v *= math.exp(rng.gauss(mu_p, sigma_p))
            if recovered_at is None and v >= cost_basis:
                recovered_at = day
            if day in sampled:
                sampled[day].append(v)
        finals.append(v)
        if recovered_at is not None:
            recovery_days.append(recovered_at)

    def pct(values, q):
        return round(statistics.quantiles(values, n=100)[q - 1], 2)

    bands = [{"day": d,
              "p10": pct(sampled[d], 10),
              "p50": pct(sampled[d], 50),
              "p90": pct(sampled[d], 90)} for d in sample_days]

    already_even = current_value >= cost_basis
    return {
        "profile":        profile,
        "exposure":       exposure,
        "n_paths":        n_paths,
        "horizon_days":   horizon,
        "current_value":  round(current_value, 2),
        "cost_basis":     round(cost_basis, 2),
        "daily_mu":       round(mu_p, 6),
        "daily_sigma":    round(sigma_p, 6),
        "annual_return_est": round((math.exp(mu_p * TRADING_DAYS) - 1) * 100, 1),
        "annual_vol_est":    round(sigma_p * (TRADING_DAYS ** 0.5) * 100, 1),
        "bands":          bands,
        "final_p10":      pct(finals, 10),
        "final_p50":      pct(finals, 50),
        "final_p90":      pct(finals, 90),
        "already_break_even": already_even,
        "recovery_prob_pct":  100.0 if already_even else round(len(recovery_days) / n_paths * 100, 1),
        "median_recovery_days": (0 if already_even else
                                 (int(statistics.median(recovery_days)) if recovery_days else None)),
    }


async def run_simulation(positions: list[dict], profile: str = "base") -> dict:
    returns = await portfolio_return_series(positions)
    current_value = sum(p["market_value"] for p in positions)
    cost_basis = sum(p["cost"] for p in positions)
    return monte_carlo(returns, current_value, cost_basis, profile)
