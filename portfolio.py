"""
portfolio.py — manual holdings + live valuation from Yahoo Finance.

Holdings are entered by the user (ticker + lots + average buy price) and stored
in holdings.json. Latest prices come from Yahoo (public data, no auth).
This is the data layer feeding analytics.py (beta, Monte Carlo) and advisor.py.

A daily snapshot of total market value is kept in snapshots.json so the
summary can show a day-over-day change once there is more than one day of data.
"""

import os
import json
import asyncio
from datetime import date
from typing import Optional
import chart

HOLDINGS_PATH = os.path.join(os.path.dirname(__file__), "holdings.json")
SNAPSHOT_PATH = os.path.join(os.path.dirname(__file__), "snapshots.json")
LOT_SIZE = 100   # IDX: 1 lot = 100 shares


# ── Holdings file I/O ─────────────────────────────────────────

def read_holdings() -> list:
    if not os.path.exists(HOLDINGS_PATH):
        return []
    try:
        return json.load(open(HOLDINGS_PATH))
    except Exception:
        return []


def write_holdings(holdings: list):
    with open(HOLDINGS_PATH, "w") as f:
        json.dump(holdings, f, indent=2)


def add_holding(ticker: str, lots: float, avg_price: float) -> list:
    ticker = ticker.strip().upper()
    holdings = [h for h in read_holdings() if h["ticker"] != ticker]   # replace if exists
    holdings.append({"ticker": ticker, "lots": float(lots), "avg_price": float(avg_price)})
    write_holdings(holdings)
    return holdings


def remove_holding(ticker: str) -> list:
    holdings = [h for h in read_holdings() if h["ticker"] != ticker.strip().upper()]
    write_holdings(holdings)
    return holdings


# ── Daily snapshots ───────────────────────────────────────────

def _read_snapshots() -> dict:
    if not os.path.exists(SNAPSHOT_PATH):
        return {}
    try:
        return json.load(open(SNAPSHOT_PATH))
    except Exception:
        return {}


def _write_snapshot(day: str, total_value: float):
    snaps = _read_snapshots()
    snaps[day] = {"total_value": total_value}
    with open(SNAPSHOT_PATH, "w") as f:
        json.dump(snaps, f, indent=2, sort_keys=True)


def _daily_change(today: str, total_value: float) -> Optional[dict]:
    snaps = _read_snapshots()
    prev_days = sorted(d for d in snaps if d < today)
    if not prev_days:
        return None
    prev = prev_days[-1]
    prev_val = snaps[prev].get("total_value", 0)
    if not prev_val:
        return None
    diff = total_value - prev_val
    return {"prev_date": prev, "value": round(diff, 2), "pct": round(diff / prev_val * 100, 2)}


# ── Valuation ─────────────────────────────────────────────────

async def _price_map(tickers: list) -> dict:
    """Fetch latest price for each ticker concurrently (max 4 at a time)."""
    sem = asyncio.Semaphore(4)

    async def one(t):
        async with sem:
            try:
                return t, await chart.fetch_quote(t)
            except Exception:
                return t, None

    return {t: p for t, p in await asyncio.gather(*[one(t) for t in tickers])}


async def build_summary() -> dict:
    holdings = read_holdings()
    notes = []
    if not holdings:
        return {"date": date.today().isoformat(), "total_value": 0, "total_cost": 0,
                "unrealized_pl": 0, "unrealized_pct": 0, "daily_change": None,
                "positions": [], "attribution": {"gainers": [], "losers": []},
                "notes": ["No holdings yet — add some above."]}

    prices = await _price_map([h["ticker"] for h in holdings])

    positions = []
    for h in holdings:
        last = prices.get(h["ticker"])
        if last is None:
            notes.append(f"Could not fetch a price for {h['ticker']} — skipped.")
            continue
        shares = h["lots"] * LOT_SIZE
        cost = h["avg_price"] * shares
        mkt_value = last * shares
        upl = mkt_value - cost
        positions.append({
            "ticker":         h["ticker"],
            "lots":           h["lots"],
            "shares":         shares,
            "avg_price":      h["avg_price"],
            "last_price":     last,
            "market_value":   mkt_value,
            "cost":           cost,
            "unrealized_pl":  upl,
            "unrealized_pct": round(upl / cost * 100, 2) if cost else 0.0,
        })

    total_value = sum(p["market_value"] for p in positions)
    total_cost  = sum(p["cost"] for p in positions)
    total_upl   = sum(p["unrealized_pl"] for p in positions)

    today = date.today().isoformat()
    change = _daily_change(today, total_value)
    _write_snapshot(today, total_value)

    gainers = sorted([p for p in positions if p["unrealized_pl"] > 0],
                     key=lambda p: p["unrealized_pl"], reverse=True)
    losers  = sorted([p for p in positions if p["unrealized_pl"] < 0],
                     key=lambda p: p["unrealized_pl"])
    gain_sum = sum(p["unrealized_pl"] for p in gainers)
    loss_sum = sum(p["unrealized_pl"] for p in losers)

    def _attr(rows, denom):
        return [{"ticker": p["ticker"], "pl": round(p["unrealized_pl"], 2),
                 "share_pct": round(p["unrealized_pl"] / denom * 100, 1) if denom else 0}
                for p in rows]

    positions.sort(key=lambda p: p["market_value"], reverse=True)

    return {
        "date":           today,
        "total_value":    round(total_value, 2),
        "total_cost":     round(total_cost, 2),
        "unrealized_pl":  round(total_upl, 2),
        "unrealized_pct": round(total_upl / total_cost * 100, 2) if total_cost else 0.0,
        "daily_change":   change,
        "positions":      positions,
        "attribution":    {"gainers": _attr(gainers, gain_sum), "losers": _attr(losers, loss_sum)},
        "notes":          notes,
    }
