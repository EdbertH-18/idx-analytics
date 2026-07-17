"""
chart.py — Fetches OHLCV candle data from Yahoo Finance.

IDX stocks use the .JK suffix: BBCA → BBCA.JK

Key fix: Yahoo's API sometimes returns the latest trading day with close=None
(in-progress or recently closed). We fill it with regularMarketPrice from
the meta so the chart always shows the most recent candle.
"""

import httpx
from datetime import datetime, timezone
from typing import Optional

_UA = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"}


async def fetch_quote(stock: str) -> Optional[float]:
    """Latest price for one IDX ticker (lightweight — 5-day range)."""
    symbol = stock if stock.startswith("^") or stock.endswith(".JK") else f"{stock}.JK"
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
    async with httpx.AsyncClient(timeout=15) as http:
        resp = await http.get(url, params={"interval": "1d", "range": "5d"}, headers=_UA)
        resp.raise_for_status()
        raw = resp.json()
    result = raw.get("chart", {}).get("result", [])
    if not result:
        return None
    meta = result[0].get("meta", {})
    price = meta.get("regularMarketPrice")
    if price is None:
        closes = [c for c in result[0].get("indicators", {}).get("quote", [{}])[0]
                  .get("close", []) if c is not None]
        price = closes[-1] if closes else None
    return float(price) if price is not None else None


async def fetch_ohlcv(stock: str) -> list[dict]:
    # Index symbols (^JKSE = IHSG) and already-suffixed symbols pass through as-is
    symbol = stock if stock.startswith("^") or stock.endswith(".JK") else f"{stock}.JK"
    url    = f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"

    params = {
        "interval":       "1d",
        "range":          "2y",
        "includePrePost": False,
    }

    headers = {
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"
    }

    async with httpx.AsyncClient(timeout=15) as http:
        resp = await http.get(url, params=params, headers=headers)
        resp.raise_for_status()
        raw = resp.json()

    result = raw.get("chart", {}).get("result", [])
    if not result:
        raise ValueError(f"No chart data returned for {symbol}")

    r          = result[0]
    meta       = r.get("meta", {})
    timestamps = r.get("timestamp", [])
    quote      = r.get("indicators", {}).get("quote", [{}])[0]

    opens   = quote.get("open",   [])
    highs   = quote.get("high",   [])
    lows    = quote.get("low",    [])
    closes  = quote.get("close",  [])
    volumes = quote.get("volume", [])

    # Fallback price for the latest incomplete candle
    live_price = meta.get("regularMarketPrice")

    utc = timezone.utc
    candles = []

    for i, ts in enumerate(timestamps):
        o = opens[i]   if i < len(opens)   else None
        h = highs[i]   if i < len(highs)   else None
        l = lows[i]    if i < len(lows)    else None
        c = closes[i]  if i < len(closes)  else None
        v = volumes[i] if i < len(volumes) else None

        # For the last candle, use regularMarketPrice if close not finalised
        is_last = (i == len(timestamps) - 1)
        if c is None and is_last and live_price:
            c = live_price
            if o is None: o = live_price
            if h is None: h = live_price
            if l is None: l = live_price

        if None in (o, h, l, c):
            continue

        # Convert Unix timestamp to UTC date string
        date = datetime.fromtimestamp(ts, tz=utc).strftime('%Y-%m-%d')

        candles.append({
            "time":   date,
            "open":   round(float(o), 2),
            "high":   round(float(h), 2),
            "low":    round(float(l), 2),
            "close":  round(float(c), 2),
            "volume": int(v) if v else 0,
        })

    return sorted(candles, key=lambda x: x["time"])
