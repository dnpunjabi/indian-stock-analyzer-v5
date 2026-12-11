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
    Returns the full 11-Screener Quant Suite & Stage 1-4 Diagnostic (Weinstein Stage,
    30-week MA slope, VCP, High-Tight Flag, 3-Weeks Tight, Flat Base, Episodic Pivot,
    Pocket Pivot, Oliver Kell, Cup with Handle, RS New High, Undercut & Rally) plus
    cached CANSLIM score if available. Matches /api/screener/stage-diagnostic/{symbol}.
    """
    with contextlib.redirect_stdout(sys.stderr):
        import asyncio
        from backend.agent import get_db
        from backend.main import get_stage_diagnostic

        resolved = _resolve_symbol(symbol)
        base_sym = resolved.replace(".NS", "").replace(".BO", "")

        diag = asyncio.run(get_stage_diagnostic(resolved))
        if not isinstance(diag, dict) or diag.get("status") != "success":
            msg = diag.get("message") if isinstance(diag, dict) else "Unknown error"
            return {"error": f"11-screener diagnostic failed for {symbol} ({resolved}): {msg}"}

        canslim_data = None
        with get_db() as conn:
            cur = conn.cursor()
            cur.execute(
                "SELECT canslim_json FROM vcp_screener_cache WHERE symbol = ? OR symbol = ? LIMIT 1",
                (resolved, base_sym),
            )
            row = cur.fetchone()
            if row and row["canslim_json"]:
                canslim_data = json.loads(row["canslim_json"])

        return {
            "symbol": diag.get("symbol", resolved),
            "stage": diag.get("stage"),
            "stage_label": diag.get("stage_label"),
            "metrics": diag.get("metrics"),
            "screener_status": diag.get("screener_status"),
            "screener_audit": diag.get("screener_audit"),
            "canslim": canslim_data,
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


@mcp.tool()
def get_full_dossier_context(symbol: str) -> Dict[str, Any]:
    """
    Returns the complete Institutional Dossier context for a stock in one call:
    fundamentals, technicals, Tripartite DCF valuation, Reverse DCF & Expectations,
    and Stage 1-4 / 11-Screener qualification summary.
    """
    with contextlib.redirect_stdout(sys.stderr):
        profile = get_stock_profile_summary(symbol)
        reverse_dcf = get_reverse_dcf(symbol)
        screeners = get_11_screener_status(symbol)

        qualified_screeners = []
        if isinstance(screeners.get("screener_status"), dict):
            qualified_screeners = [
                k for k, v in screeners["screener_status"].items()
                if isinstance(v, dict) and v.get("qualified")
            ]

        return {
            "symbol": profile.get("symbol") or reverse_dcf.get("symbol") or _resolve_symbol(symbol),
            "profile": profile,
            "reverse_dcf": reverse_dcf,
            "stage_and_screeners": {
                "stage": screeners.get("stage"),
                "stage_label": screeners.get("stage_label"),
                "qualified_screeners": qualified_screeners,
                "metrics": screeners.get("metrics"),
                "canslim": screeners.get("canslim"),
                "error": screeners.get("error"),
            },
        }


@mcp.tool()
def get_vsa_and_delivery_audit(symbol: str) -> Dict[str, Any]:
    """
    Returns Price-Volume Dynamics & Volume Spread Analysis (VSA) audit for a stock:
    VSA pattern diagnosis, deliverable volume Z-score, Point of Control (POC),
    bulk/block deals, corporate actions, and recent 5-day price-volume bars.
    """
    with contextlib.redirect_stdout(sys.stderr):
        import asyncio
        from backend.main import get_stock_volume_dynamics

        resolved = _resolve_symbol(symbol)
        try:
            res = asyncio.run(get_stock_volume_dynamics(symbol=resolved, generate_ai=False))
        except Exception as e:
            return {"error": f"Volume dynamics audit failed for {symbol} ({resolved}): {e}"}

        bars = res.get("candlesticks") or []
        vprofile = res.get("volume_profile") or []
        return {
            "symbol": res.get("symbol", resolved),
            "vsa_diagnose": res.get("vsa_diagnose"),
            "poc_price": res.get("poc_price"),
            "ai_summary": res.get("ai_summary"),
            "bulk_deals": (res.get("bulk_deals") or [])[:10],
            "corporate_actions": res.get("corporate_actions") or [],
            "recent_5d_bars": bars[-5:] if bars else [],
            "volume_profile": vprofile,
        }


@mcp.tool()
def audit_portfolio_health() -> Dict[str, Any]:
    """
    Performs a single-call batch health audit across all active portfolio holdings:
    aggregates position size, P&L %, Standard DCF MoS, Reverse DCF verdict & implied
    growth, Piotroski/Altman-Z quality, and flags valuation or balance-sheet risks.
    """
    with contextlib.redirect_stdout(sys.stderr):
        from backend.agent import get_db
        from backend.daily_wrapup import fetch_portfolio_summary
        from backend.valuation_expectations import generate_valuation_expectations

        portfolio = fetch_portfolio_summary() or {}
        if not portfolio.get("active"):
            return {"active": False, "holdings": [], "risk_flags": []}

        # Aggregate duplicate lots by symbol
        agg: Dict[str, Dict[str, Any]] = {}
        for h in (portfolio.get("enriched_holdings") or []):
            sym = h.get("symbol")
            if not sym:
                continue
            if sym not in agg:
                agg[sym] = {
                    "symbol": sym,
                    "name": h.get("name") or sym,
                    "qty": 0.0,
                    "cost": 0.0,
                    "value": 0.0,
                    "day_change_pct": h.get("day_change_pct") or 0.0,
                }
            agg[sym]["qty"] += float(h.get("qty") or 0.0)
            agg[sym]["cost"] += float(h.get("cost") or 0.0)
            agg[sym]["value"] += float(h.get("value") or 0.0)

        total_val = float(portfolio.get("total_value") or 0.0)
        audited_holdings: List[Dict[str, Any]] = []
        risk_flags: List[Dict[str, Any]] = []

        with get_db() as conn:
            cur = conn.cursor()
            for sym, pos in sorted(agg.items(), key=lambda kv: kv[1]["value"], reverse=True):
                qty = pos["qty"]
                cost = pos["cost"]
                val = pos["value"]
                weight_pct = round((val / total_val) * 100.0, 2) if total_val > 0 else 0.0
                pnl_pct = round(((val - cost) / cost) * 100.0, 2) if cost > 0 else None

                # Cached profile lookup (fast, no network)
                cur.execute("SELECT profile_json FROM cached_profiles WHERE symbol = ? LIMIT 1", (sym,))
                row = cur.fetchone()
                p = json.loads(row["profile_json"]) if row and row["profile_json"] else {}
                f = p.get("fundamentals") or {}
                eq = p.get("earnings_quality") or {}
                dcf = p.get("dcf_model") or {}
                sm = p.get("score_metrics") or {}

                # Reverse DCF lookup (uses expectations_cache when available)
                rev_summary: Dict[str, Any] = {}
                try:
                    rev = generate_valuation_expectations(sym) or {}
                    mos_obj = rev.get("margin_of_safety") or {}
                    base_scen = (rev.get("scenarios") or {}).get("base") or {}
                    rev_summary = {
                        "verdict": mos_obj.get("label") or mos_obj.get("status"),
                        "implied_5y_growth_pct": rev.get("implied_5y_growth_pct"),
                        "historical_5y_growth_pct": rev.get("historical_5y_growth_pct"),
                        "cash_realization_pct": (rev.get("cash_realization") or {}).get("cfo_pat_ratio_pct"),
                        "base_5y_cagr_pct": base_scen.get("cagr_pct"),
                    }
                except Exception:
                    pass

                piotroski = eq.get("piotroski_score")
                altman_z = eq.get("altman_z_score")
                dcf_mos = dcf.get("margin_of_safety")
                pe = f.get("pe_ratio")

                flags = []
                if altman_z is not None and altman_z < 1.81:
                    flags.append(f"Low Altman-Z ({altman_z:.2f})")
                if piotroski is not None and piotroski < 4:
                    flags.append(f"Weak Piotroski ({piotroski}/9)")
                if dcf_mos is not None and dcf_mos < -20:
                    flags.append(f"Overvalued vs DCF ({dcf_mos:.1f}% MoS)")
                if pe is not None and pe > 60:
                    flags.append(f"Rich P/E ({pe:.1f}x)")

                if flags:
                    risk_flags.append({"symbol": sym, "weight_pct": weight_pct, "flags": flags})

                audited_holdings.append({
                    "symbol": sym,
                    "name": pos["name"],
                    "weight_pct": weight_pct,
                    "value": round(val, 2),
                    "pnl_pct": pnl_pct,
                    "day_change_pct": round(pos["day_change_pct"], 2),
                    "pe_ratio": pe,
                    "roce": f.get("roce"),
                    "dcf_mos_pct": dcf_mos,
                    "piotroski_score": piotroski,
                    "altman_z_score": altman_z,
                    "apex_score": sm.get("total_score"),
                    "apex_action": sm.get("action"),
                    "reverse_dcf": rev_summary,
                    "flags": flags,
                })

        return {
            "total_value": round(total_val, 2),
            "total_invested": round(float(portfolio.get("total_cost") or 0.0), 2),
            "total_pnl_pct": round(float(portfolio.get("total_return_pct") or 0.0), 2),
            "unique_holdings": len(audited_holdings),
            "risk_flags_count": len(risk_flags),
            "risk_flags": risk_flags,
            "holdings": audited_holdings,
        }


@mcp.tool()
def get_alerts_summary() -> Dict[str, Any]:
    """
    Returns a read-only summary of all active and triggered ApexQuant alerts
    stored in SQLite.
    """
    with contextlib.redirect_stdout(sys.stderr):
        from backend.agent import get_db

        with get_db() as conn:
            cur = conn.cursor()
            cur.execute(
                "SELECT id, ticker, condition_type, operator, value, status, triggered, trigger_date, ai_context "
                "FROM alerts ORDER BY triggered DESC, id DESC"
            )
            rows = [dict(r) for r in cur.fetchall()]

        active = [r for r in rows if not r.get("triggered")]
        triggered = [r for r in rows if r.get("triggered")]
        return {
            "total_alerts": len(rows),
            "active_count": len(active),
            "triggered_count": len(triggered),
            "triggered_alerts": triggered[:25],
            "active_alerts": active[:50],
        }


# ---------------------------------------------------------------------------
# Option 2: Native MCP Resources & Prompts
# ---------------------------------------------------------------------------

@mcp.resource("apexquant://portfolio")
def resource_portfolio() -> str:
    """Live JSON snapshot of current ApexQuant Portfolio holdings and Watchlist."""
    return json.dumps(get_portfolio_and_watchlist(), indent=2, default=str)


@mcp.resource("apexquant://alerts")
def resource_alerts() -> str:
    """Live JSON snapshot of active and triggered ApexQuant alerts."""
    return json.dumps(get_alerts_summary(), indent=2, default=str)


@mcp.prompt()
def morning_market_briefing() -> str:
    """Generates a daily morning portfolio, alerts, and top quant screener briefing."""
    return (
        "Run `audit_portfolio_health`, `get_alerts_summary`, and "
        "`run_quant_screener(strategy='hybrid', style='all', limit=10)` using ApexQuant. "
        "Synthesize a crisp morning briefing with: "
        "(1) Portfolio P&L, top/bottom daily movers, and any risk flags; "
        "(2) Triggered alerts needing attention today; and "
        "(3) Top 5 qualifying Hybrid Quant Screener ideas grouped by style."
    )


@mcp.prompt()
def stock_deep_dive(symbol: str = "") -> str:
    """Produces an institutional buy/hold/wait research memo for an Indian stock."""
    target = symbol.strip() or "<THE STOCK SYMBOL SPECIFIED BY THE USER (or ask the user if none was provided)>"
    return (
        f"Run `get_full_dossier_context(symbol='{target}')` and "
        f"`get_vsa_and_delivery_audit(symbol='{target}')` using ApexQuant "
        "(using the stock symbol the user provided alongside this prompt, or ask for one if missing). "
        f"Produce a structured institutional research memo for {target} covering: "
        "(1) Fundamental Quality & Balance Sheet (ROCE, D/E, Piotroski, Altman-Z); "
        "(2) Standard DCF vs. 5-Year Reverse DCF Expectations & Bear/Base/Bull CAGR; "
        "(3) Stage 1-4 Cycle & 11-Screener Technical Qualification; "
        "(4) Volume Spread Analysis (VSA), Delivery Z-Score, and Point of Control (POC); and "
        "(5) Clear Actionable Verdict (Accumulate / Hold / Wait for Pullback) with key price levels."
    )


@mcp.prompt()
def portfolio_rebalance_check() -> str:
    """Audits portfolio holdings for overvaluation, weak quality, and rotation candidates."""
    return (
        "Run `audit_portfolio_health()` and `run_quant_screener(strategy='bottom_up', style='all', limit=10)` "
        "using ApexQuant. Identify: "
        "(1) Overweight or richly valued holdings with negative DCF Margin of Safety or low Base 5Y CAGR; "
        "(2) Any holdings with Piotroski/Altman-Z risk flags; and "
        "(3) High-conviction rotation or accumulation candidates from the Bottom-Up screener."
    )


if __name__ == "__main__":
    mcp.run()
