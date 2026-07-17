# IDX Screener & Portfolio Risk Analytics

A small FastAPI app for Indonesian (IDX) stocks. Screen for volume-spike movers,
enter a portfolio, and get quantitative risk analytics on it — all from public
data sources.

- **Screener** — volume-spike / momentum scan via the TradingView scanner API.
- **Portfolio** — enter holdings (ticker + lots + average price); prices are
  pulled live from Yahoo Finance.
- **Risk analytics** — per-position and portfolio P/L, **beta vs the IHSG index**,
  and a **Monte Carlo simulation** (log-return GBM, standard library only) that
  estimates the probability and timing of recovering to break-even under three
  risk profiles.
- **AI advisor** *(optional)* — Google Gemini generates per-position actions
  (HOLD / ADD / REDUCE / CUT) and a strategy recommendation from the P/L and
  beta figures.

Backend is a flat set of single-purpose async modules wired together in
`main.py`; the frontend is dependency-free HTML/JS (one page per feature, a
shared navbar injected by `nav.js`). No database — state is small JSON files.

## Stack

FastAPI · httpx (async) · Lightweight Charts · Yahoo Finance & TradingView
(public endpoints) · Google Gemini REST API.

## Setup

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # optional: add a Gemini API key for the AI advisor
```

## Run

```bash
uvicorn main:app --reload
```

Open http://localhost:8000 — add a few holdings and the analytics populate
automatically. The **Screener** tab works with no configuration.

## Layout

| File | Role |
|---|---|
| `main.py` | FastAPI routes |
| `screener.py` | TradingView scanner (volume-spike filter) |
| `chart.py` | Yahoo Finance OHLCV + latest-quote helpers |
| `portfolio.py` | Manual holdings, valued live from Yahoo |
| `analytics.py` | Beta vs IHSG + Monte Carlo (stdlib math) |
| `advisor.py` | Gemini REST advisor |
| `static/` | `index.html` (portfolio), `screener.html`, `nav.js` |

## Notes

Uses public market data for educational/analytical purposes. The AI output is
not financial advice.
