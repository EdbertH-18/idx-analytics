"""
advisor.py — AI portfolio advice via Gemini.

Calls the Gemini REST API directly with httpx (no SDK). Needs in .env:
  GEMINI_API_KEY=...
  GEMINI_MODEL=gemini-2.5-flash   (optional, this is the default)

Input context = portfolio summary (P/L per position) + beta vs IHSG.
Output is structured JSON:
  { strategy: {recommended, rationale}, actions: [{ticker, action, reason}], overall_note }
"""

import os
import json
import httpx
from typing import Optional

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

VALID_PROFILES = ("aggressive", "base", "aman")

_SYSTEM_PROMPT = """You are an Indonesian stock (IDX) portfolio risk advisor. You get a
portfolio snapshot: positions with unrealized P/L and beta vs the IHSG index.

Respond ONLY with JSON matching this schema:
{
  "strategy": {"recommended": "aggressive" | "base" | "aman", "rationale": "<=2 sentences"},
  "actions": [{"ticker": "XXXX", "action": "HOLD" | "ADD" | "REDUCE" | "CUT", "reason": "<=2 sentences"}],
  "overall_note": "<=3 sentences on the portfolio as a whole"
}

Rules:
- One action entry per position, cover every position.
- High portfolio beta + large unrealized loss argues for the "aman" (defensive) strategy;
  low beta with gains can support "aggressive".
- A losing, high-beta position argues for REDUCE/CUT; a winning position argues for HOLD/ADD.
- If the user forces a strategy profile, keep "recommended" equal to it and tailor actions to it.
- Reasons must be concrete (reference the P/L % or beta), in English, no disclaimers.
- This is educational risk analysis, not financial advice.
"""


def _api_key() -> str:
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not key:
        raise ValueError("GEMINI_API_KEY is not set in .env")
    return key


def _build_context(summary: dict, betas: dict, profile: Optional[str]) -> str:
    beta_map = {h["ticker"]: h["beta"] for h in betas.get("holdings", [])} if betas else {}
    positions = [{
        "ticker":         p["ticker"],
        "market_value":   round(p["market_value"], 2),
        "avg_price":      p["avg_price"],
        "last_price":     p["last_price"],
        "unrealized_pl":  round(p["unrealized_pl"], 2),
        "unrealized_pct": p["unrealized_pct"],
        "beta":           beta_map.get(p["ticker"]),
    } for p in summary["positions"]]

    ctx = {
        "total_value":    summary["total_value"],
        "total_cost":     summary["total_cost"],
        "unrealized_pl":  summary["unrealized_pl"],
        "unrealized_pct": summary["unrealized_pct"],
        "daily_change":   summary.get("daily_change"),
        "portfolio_beta": (betas or {}).get("portfolio_beta"),
        "positions":      positions,
    }
    forced = f"\nThe user FORCES the strategy profile: {profile}." if profile else ""
    return f"Portfolio snapshot:\n{json.dumps(ctx, indent=1)}{forced}"


async def get_advice(summary: dict, betas: Optional[dict] = None,
                     profile: Optional[str] = None) -> dict:
    key = _api_key()
    if profile and profile not in VALID_PROFILES:
        raise ValueError(f"profile must be one of {VALID_PROFILES}")
    if not summary.get("positions"):
        raise ValueError("No positions to advise on — add holdings first")

    model = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")
    payload = {
        "system_instruction": {"parts": [{"text": _SYSTEM_PROMPT}]},
        "contents": [{"role": "user",
                      "parts": [{"text": _build_context(summary, betas, profile)}]}],
        "generationConfig": {"response_mime_type": "application/json", "temperature": 0.3},
    }

    async with httpx.AsyncClient(timeout=60) as http:
        resp = await http.post(GEMINI_URL.format(model=model),
                               params={"key": key}, json=payload)
    resp.raise_for_status()
    raw = resp.json()

    try:
        text = raw["candidates"][0]["content"]["parts"][0]["text"]
        advice = json.loads(text)
    except (KeyError, IndexError, json.JSONDecodeError) as e:
        raise ValueError(f"Unexpected Gemini response shape: {e} — raw: {json.dumps(raw)[:500]}")

    advice["model"] = model
    return advice
