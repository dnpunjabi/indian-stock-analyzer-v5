"""
ApexQuant Read-Only MCP Server (Option A: stdio / SSH-stdio).

Exposes ApexQuant's deterministic/cached equity research engines to MCP-compatible
AI clients (Antigravity, Gemini CLI, Claude Desktop, Cursor) without opening any
public HTTP port or modifying existing app functionality.

Usage (local or over SSH from Windows laptop to Oracle VM):
    python -m backend.mcp_server
"""

import contextlib
import json
import sys
from typing import Any, Dict, List

try:
    from mcp.server.mcpserver import MCPServer
    mcp = MCPServer("ApexQuant")
except ImportError:
    from mcp.server.fastmcp import FastMCP  # type: ignore
    mcp = FastMCP("ApexQuant")


def _resolve_symbol(symbol: str) -> str:
    from backend.financial_utils import resolve_company_ticker
    try:
        res = resolve_company_ticker(symbol)
        return res.get("yf_ticker") or symbol.strip().upper()
    except Exception:
        s = symbol.strip().upper()
        return s if (s.endswith(".NS") or s.endswith(".BO")) else f"{s}.NS"


@mcp.tool()
def get_reverse_dcf(symbol: str) -> Dict[str, Any]:
    """
    Runs ApexQuant's 5-Year Reverse DCF & Expectations Engine for an Indian stock.
    Returns implied 5Y EPS growth, historical 5Y compounding, 5Y CFO/PAT cash realization,
    Bear/Base/Bull 5Y target prices & CAGRs, and Standard DCF vs Reverse DCF cross-check.
    """
    with contextlib.redirect_stdout(sys.stderr):
        from backend.valuation_expectations import generate_valuation_expectations
        data = generate_valuation_expectations(symbol)
        return {
            "symbol": data.get("symbol"),
            "company_name": data.get("company_name"),
            "cmp": data.get("cmp"),
            "current_pe": data.get("current_pe"),
            "trailing_eps": data.get("trailing_eps"),
            "implied_5y_growth_pct": data.get("implied_5y_growth_pct"),
            "historical_5y_growth_pct": data.get("historical_5y_growth_pct"),
            "dual_growth_hurdles": data.get("dual_growth_hurdles"),
            "discount_rate_pct": data.get("discount_rate_pct"),
            "terminal_pe": data.get("terminal_pe"),
            "margin_of_safety": data.get("margin_of_safety"),
            "cash_realization": {
                k: v for k, v in (data.get("cash_realization") or {}).items()
                if k not in ("pat_history", "cfo_history", "eps_history")
            },
            "scenarios": data.get("scenarios"),
            "layman_summary": data.get("layman_summary"),
        }


@mcp.tool()
def run_quant_screener(
    strategy: str = "hybrid",
    universe: str = "all",
    style: str = "all",
    horizon: str = "Long-term (3+ years)",
    risk_profile: str = "Moderate",
    limit: int = 20,
) -> Dict[str, Any]:
    """
    Runs ApexQuant's multi-factor Quant Screener across cached Nifty 500 profiles.
    strategy: 'hybrid' | 'bottom_up' | 'top_down'
    universe: 'all' | 'large' | 'mid' | 'small'
    style: 'all' | 'value' | 'growth' | 'contra'
    """
    with contextlib.redirect_stdout(sys.stderr):
        from backend.agent import run_ai_stock_screener
        results = run_ai_stock_screener(
            strategy=strategy,
            universe=universe,
            horizon=horizon,
            risk_profile=risk_profile,
            style=style,
        )
        capped = max(1, min(int(limit or 20), 50))
        compact_rows: List[Dict[str, Any]] = []
        for item in results[:capped]:
            compact_rows.append({
                "symbol": item.get("symbol"),
                "name": item.get("name"),
                "sector": item.get("sector"),
                "cap_type": item.get("cap_type"),
                "current_price": item.get("current_price"),
                "pe": item.get("pe"),
                "roe": item.get("roe"),
                "debt_to_equity": item.get("debt_to_equity"),
                "margin_of_safety": item.get("margin_of_safety"),
                "score": item.get("score"),
                "matched_styles": item.get("matched_styles"),
                "action": item.get("action"),
                "piotroski_score": item.get("piotroski_score"),
                "altman_z_score": item.get("altman_z_score"),
            })
        return {
            "strategy": strategy,
            "universe": universe,
            "style": style,
            "total_qualified": len(results),
            "returned": len(compact_rows),
            "stocks": compact_rows,
        }


@mcp.tool()
def get_stock_profile_summary(symbol: str) -> Dict[str, Any]:
    """
    Fetches a stock's cached ApexQuant fundamental, technical, DCF, shareholding,
    earnings quality, and multi-factor score summary from SQLite.
    """
    with contextlib.redirect_stdout(sys.stderr):
        from backend.agent import get_db
        resolved = _resolve_symbol(symbol)
        base_sym = resolved.replace(".NS", "").replace(".BO", "")
        with get_db() as conn:
            cur = conn.cursor()
            cur.execute(
                "SELECT symbol, profile_json FROM cached_profiles WHERE symbol = ? OR symbol = ? LIMIT 1",
                (resolved, f"{base_sym}.NS"),
            )
            row = cur.fetchone()
            if not row:
                return {"error": f"No cached profile found for {symbol} ({resolved})."}
            p = json.loads(row["profile_json"] or "{}")

        tech = p.get("technicals") or {}
        eq = p.get("earnings_quality") or {}
        dcf = p.get("dcf_model") or {}
        return {
            "symbol": row["symbol"],
            "company_name": p.get("company_name"),
            "sector": p.get("sector"),
            "industry": p.get("industry"),
            "fundamentals": p.get("fundamentals"),
            "technicals": {
                k: tech.get(k)
                for k in (
                    "current_price", "price_change_pct", "sma_20", "sma_50", "sma_200",
                    "rsi", "adx", "high_52w", "low_52w", "trend_50_vs_200",
                    "breakout_status", "chg_1m", "chg_3m", "chg_6m", "chg_1y",
                )
                if k in tech
            },
            "dcf_model": {
                "wacc": dcf.get("wacc"),
                "intrinsic_value": dcf.get("intrinsic_value"),
                "current_price": dcf.get("current_price"),
                "margin_of_safety": dcf.get("margin_of_safety"),
                "valuation_rating": dcf.get("valuation_rating"),
            },
            "earnings_quality": {k: v for k, v in eq.items() if k != "piotroski_details"},
            "shareholding": p.get("shareholding"),
            "score_metrics": p.get("score_metrics"),
        }


@mcp.tool()
def get_11_screener_status(symbol: str) -> Dict[str, Any]:
    """
    Returns the 11-Screener Quant Suite / VCP & CANSLIM diagnostics (Weinstein Stage,
    VCP setup, CANSLIM score, etc.) for a given stock. Reads from SQLite cache first,
    and falls back to live on-demand calculation if not cached.
    """
    with contextlib.redirect_stdout(sys.stderr):
        import asyncio
        from backend.agent import get_db, get_complete_financial_profile
        from backend.main import fetch_history_df
        from backend.swing_utils import detect_vcp_pattern, calculate_canslim_score

        resolved = _resolve_symbol(symbol)
        base_sym = resolved.replace(".NS", "").replace(".BO", "")
        vcp_data = None
        canslim_data = None
        updated_at = None
        source = "cache"

        with get_db() as conn:
            cur = conn.cursor()
            cur.execute(
                "SELECT symbol, vcp_json, canslim_json, updated_at FROM vcp_screener_cache WHERE symbol = ? OR symbol = ? LIMIT 1",
                (resolved, base_sym),
            )
            row = cur.fetchone()
            if row:
                vcp_data = json.loads(row["vcp_json"] or "{}")
                canslim_data = json.loads(row["canslim_json"] or "{}")
                updated_at = row["updated_at"]

        if vcp_data is None:
            source = "live_on_demand"
            try:
                df = asyncio.run(fetch_history_df(resolved, period="6mo", interval="1d"))
                if df is not None and not df.empty:
                    vcp_data = detect_vcp_pattern(df)
                    with get_db() as conn:
                        canslim_data = calculate_canslim_score(base_sym, db_conn=conn, df=df)
            except Exception as e:
                vcp_data = {"error": f"Live calculation failed: {e}"}

        # Also include Weinstein stage & technical summary from profile cache/engine
        tech_summary = {}
        try:
            p = get_complete_financial_profile(resolved) or {}
            t = p.get("technicals") or {}
            tech_summary = {
                "stage": t.get("stage"),
                "stage_diagnosis": t.get("stage_diagnosis"),
                "rsi": t.get("rsi"),
                "adx": t.get("adx"),
                "sma_20": t.get("sma_20"),
                "sma_50": t.get("sma_50"),
                "sma_200": t.get("sma_200"),
                "relative_volume": t.get("relative_volume"),
            }
        except Exception:
            pass

        if vcp_data is None and not tech_summary:
            return {"error": f"No 11-screener or CANSLIM diagnostics available for {symbol} ({resolved})."}

        return {
            "symbol": resolved,
            "source": source,
            "updated_at": updated_at,
            "technical_stage": tech_summary,
            "vcp_and_screeners": vcp_data or {},
            "canslim": canslim_data or {},
        }


@mcp.tool()
def get_portfolio_and_watchlist() -> Dict[str, Any]:
    """
    Returns a read-only summary of current ApexQuant Portfolio holdings and Watchlist items.
    """
    with contextlib.redirect_stdout(sys.stderr):
        from backend.agent import get_db
        from backend.daily_wrapup import fetch_portfolio_summary

        portfolio = {}
        try:
            portfolio = fetch_portfolio_summary() or {}
        except Exception as e:
            portfolio = {"error": str(e)}

        watchlist: List[Dict[str, Any]] = []
        try:
            with get_db() as conn:
                cur = conn.cursor()
                cur.execute("SELECT symbol, name, sector, added_price, added_date FROM watchlist_items ORDER BY id DESC")
                watchlist = [dict(r) for r in cur.fetchall()]
        except Exception as e:
            watchlist = [{"error": str(e)}]

        holdings_out = []
        for h in (portfolio.get("enriched_holdings") or []):
            qty = h.get("qty") or 0
            cost = h.get("cost") or 0.0
            val = h.get("value") or 0.0
            avg_price = round(cost / qty, 2) if qty else None
            curr_price = round(val / qty, 2) if qty else None
            pnl_pct = round((val - cost) / cost * 100.0, 2) if cost > 0 else None
            holdings_out.append({
                "symbol": h.get("symbol"),
                "name": h.get("name"),
                "quantity": qty,
                "avg_price": avg_price,
                "current_price": curr_price,
                "cost": round(cost, 2),
                "value": round(val, 2),
                "pnl_pct": pnl_pct,
                "day_change_pct": round(h.get("day_change_pct") or 0.0, 2),
            })

        return {
            "portfolio": {
                "active": portfolio.get("active", False),
                "total_value": round(portfolio.get("total_value") or 0.0, 2),
                "total_invested": round(portfolio.get("total_cost") or 0.0, 2),
                "total_pnl": round(portfolio.get("total_return_val") or 0.0, 2),
                "total_pnl_pct": round(portfolio.get("total_return_pct") or 0.0, 2),
                "total_daily_change_val": round(portfolio.get("total_daily_change_val") or 0.0, 2),
                "total_daily_change_pct": round(portfolio.get("total_daily_change_pct") or 0.0, 2),
                "holdings_count": len(holdings_out),
                "holdings": holdings_out,
            },
            "watchlist_count": len(watchlist),
            "watchlist": watchlist,
        }


if __name__ == "__main__":
    mcp.run()
