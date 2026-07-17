"""
main.py — FastAPI routes for IDX Screener & Portfolio Risk Analytics.
Run: uvicorn main:app --reload
"""

import os
import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException

load_dotenv()   # reads GEMINI_API_KEY / GEMINI_MODEL from .env
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

import chart
import screener as screener_mod
import portfolio as portfolio_mod
import analytics as analytics_mod
import advisor as advisor_mod


app = FastAPI(title="IDX Analytics")
app.mount("/static", StaticFiles(directory="static"), name="static")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── Pydantic models ───────────────────────────────────────────

class HoldingBody(BaseModel):
    ticker:    str
    lots:      float
    avg_price: float

class TickerBody(BaseModel):
    ticker: str

class AdviceBody(BaseModel):
    profile: str = ""   # "", "aggressive", "base", or "aman"


def _page(name: str) -> HTMLResponse:
    path = os.path.join(os.path.dirname(__file__), "static", name)
    return HTMLResponse(open(path).read())


# ── Pages ─────────────────────────────────────────────────────

@app.get("/")
async def home():
    return _page("index.html")

@app.get("/screener")
async def screener_page():
    return _page("screener.html")


# ── Screener (TradingView, public) ────────────────────────────

@app.get("/screener-data")
async def get_screener():
    try:
        return await screener_mod.fetch_screener()
    except httpx.RequestError as e:
        raise HTTPException(status_code=502, detail=f"Could not reach TradingView: {e}")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ── Chart (Yahoo Finance, public) ─────────────────────────────

@app.get("/chart/{stock}")
async def get_chart(stock: str):
    try:
        return await chart.fetch_ohlcv(stock.upper())
    except httpx.RequestError as e:
        raise HTTPException(status_code=502, detail=f"Could not reach Yahoo Finance: {e}")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ── Portfolio (manual holdings, valued from Yahoo) ────────────

@app.get("/portfolio")
async def portfolio_list():
    return {"holdings": portfolio_mod.read_holdings()}

@app.post("/portfolio/add")
async def portfolio_add(body: HoldingBody):
    if not body.ticker.strip():
        raise HTTPException(status_code=400, detail="Ticker cannot be empty")
    if body.lots <= 0 or body.avg_price <= 0:
        raise HTTPException(status_code=400, detail="Lots and average price must be positive")
    return {"holdings": portfolio_mod.add_holding(body.ticker, body.lots, body.avg_price)}

@app.post("/portfolio/remove")
async def portfolio_remove(body: TickerBody):
    return {"holdings": portfolio_mod.remove_holding(body.ticker)}

@app.get("/portfolio/summary")
async def portfolio_summary():
    try:
        return await portfolio_mod.build_summary()
    except httpx.RequestError as e:
        raise HTTPException(status_code=502, detail=f"Could not reach Yahoo Finance: {e}")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/portfolio/beta")
async def portfolio_beta():
    try:
        summary = await portfolio_mod.build_summary()
        return await analytics_mod.compute_betas(summary["positions"])
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/portfolio/montecarlo")
async def portfolio_montecarlo(profile: str = "base"):
    try:
        summary = await portfolio_mod.build_summary()
        return await analytics_mod.run_simulation(summary["positions"], profile)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/portfolio/advice")
async def portfolio_advice(body: AdviceBody):
    try:
        summary = await portfolio_mod.build_summary()
        try:
            betas = await analytics_mod.compute_betas(summary["positions"])
        except Exception:
            betas = None   # advice still works without beta context
        return await advisor_mod.get_advice(summary, betas, body.profile or None)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except httpx.HTTPStatusError as e:
        raise HTTPException(status_code=e.response.status_code,
                            detail=f"Gemini API returned {e.response.status_code}: {e.response.text[:300]}")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
