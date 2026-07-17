"""
screener.py — proxies TradingView scanner for IDX volume spike stocks.

Filters:
  - price change > 0
  - volume change > 200% (2x average)
  - Value.Traded > 1B IDR
  - change_from_open > 0
  - primary listing only
"""

import httpx

TV_URL = "https://scanner.tradingview.com/indonesia/scan"

PAYLOAD = {
    "columns": [
        "ticker-view",
        "sector.tr",
        "market",
        "sector",
        "volume_change",
        "change_from_open",
        "close",
        "type",
        "typespecs",
        "pricescale",
        "minmov",
        "fractional",
        "minmove2",
        "currency",
        "Value.Traded",
        "fundamental_currency_code",
        "volume",
    ],
    "filter": [
        {"left": "change",           "operation": "greater", "right": 0},
        {"left": "volume_change",    "operation": "greater", "right": 200},
        {"left": "Value.Traded",     "operation": "greater", "right": 1000000000},
        {"left": "change_from_open", "operation": "greater", "right": 0},
        {"left": "is_primary",       "operation": "equal",   "right": True},
    ],
    "ignore_unknown_fields": False,
    "options": {"lang": "en"},
    "range": [0, 100],
    "sort": {"sortBy": "volume_change", "sortOrder": "desc"},
    "symbols": {},
    "markets": ["indonesia"],
    "filter2": {
        "operator": "and",
        "operands": [
            {
                "operation": {
                    "operator": "or",
                    "operands": [
                        {"operation": {"operator": "and", "operands": [
                            {"expression": {"left": "type",      "operation": "equal", "right": "stock"}},
                            {"expression": {"left": "typespecs", "operation": "has",   "right": ["common"]}},
                        ]}},
                        {"operation": {"operator": "and", "operands": [
                            {"expression": {"left": "type",      "operation": "equal", "right": "stock"}},
                            {"expression": {"left": "typespecs", "operation": "has",   "right": ["preferred"]}},
                        ]}},
                        {"operation": {"operator": "and", "operands": [
                            {"expression": {"left": "type", "operation": "equal", "right": "dr"}},
                        ]}},
                        {"operation": {"operator": "and", "operands": [
                            {"expression": {"left": "type",      "operation": "equal", "right": "fund"}},
                            {"expression": {"left": "typespecs", "operation": "has_none_of", "right": ["etf", "mutual", "closedend"]}},
                        ]}},
                    ],
                }
            },
            {"expression": {"left": "typespecs", "operation": "has_none_of", "right": ["pre-ipo"]}},
        ],
    },
}

HEADERS = {
    "User-Agent":   "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
    "Origin":       "https://www.tradingview.com",
    "Referer":      "https://www.tradingview.com/",
    "Content-Type": "application/json",
}

# Column index map (0-based within d array)
# 0  ticker-view (dict)
# 1  sector.tr
# 2  market
# 3  sector
# 4  volume_change
# 5  change_from_open
# 6  close
# 7  type
# 8  typespecs
# 9  pricescale
# 10 minmov
# 11 fractional
# 12 minmove2
# 13 currency
# 14 Value.Traded
# 15 fundamental_currency_code
# 16 volume


async def fetch_screener() -> list[dict]:
    async with httpx.AsyncClient(timeout=20) as http:
        resp = await http.post(TV_URL, json=PAYLOAD, headers=HEADERS)
        resp.raise_for_status()
        raw = resp.json()

    def _get(lst, i, default=None):
        try:
            v = lst[i]
            return v if v is not None else default
        except (IndexError, TypeError):
            return default

    results = []
    for item in raw.get("data", []):
        symbol = item.get("s", "")
        d      = item.get("d", [])
        if not symbol:
            continue

        info          = _get(d, 0, {})
        if not isinstance(info, dict):
            info = {}

        code          = symbol.split(":")[-1]
        sector        = _get(d, 3, "") or ""
        volume_change = float(_get(d, 4, 0) or 0)
        change_pct    = float(_get(d, 5, 0) or 0)
        price         = float(_get(d, 6, 0) or 0)
        value_traded  = float(_get(d, 14, 0) or 0)
        volume        = int(_get(d, 16, 0) or 0)

        results.append({
            "code":          code,
            "name":          info.get("description", code),
            "sector":        sector,
            "price":         price,
            "change_pct":    change_pct,
            "volume_change": volume_change,
            "value_traded":  value_traded,
            "volume":        volume,
            "logoid":        info.get("logoid", ""),
        })

    return results
