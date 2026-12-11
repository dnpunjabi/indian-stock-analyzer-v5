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


def _audit_log(tool_name: str, args: Dict[str, Any], ok: bool = True, detail: str = "") -> None:
    """Best-effort audit trail for MCP tool invocations in SQLite."""
    try:
        from backend.agent import get_db
        with get_db() as conn:
            cur = conn.cursor()
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS mcp_audit_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    tool_name TEXT NOT NULL,
                    args_json TEXT,
                    ok INTEGER DEFAULT 1,
                    detail TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            cur.execute(
                "INSERT INTO mcp_audit_log (tool_name, args_json, ok, detail) VALUES (?, ?, ?, ?)",
                (tool_name, json.dumps(args, default=str)[:500], 1 if ok else 0, detail[:300]),
            )
            conn.commit()
    except Exception:
        pass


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
        fund = p.get("fundamentals") or {}
        sm = p.get("score_metrics") or {}

        # Compact 1Y / 3Y / 5Y P/E Matrix from cached pe_bands
        pe_hist = ((p.get("pe_bands") or {}).get("pe_history") or [])
        pe_vals = [float(x["pe"]) for x in pe_hist if isinstance(x, dict) and x.get("pe") and float(x["pe"]) > 0]

        def _pe_stats(arr: List[float]) -> Dict[str, Any]:
            if not arr:
                return {"median": None, "min": None, "max": None}
            s = sorted(arr)
            n = len(s)
            med = s[n // 2] if n % 2 == 1 else (s[n // 2 - 1] + s[n // 2]) / 2.0
            return {"median": round(med, 1), "min": round(s[0], 1), "max": round(s[-1], 1)}

        s1 = _pe_stats(pe_vals[-12:])
        s3 = _pe_stats(pe_vals[-36:])
        s5 = _pe_stats(pe_vals[-60:])
        pe_matrix = {
            "current_pe": fund.get("pe_ratio"),
            "sector_pe": sm.get("sector_pe"),
            "pe_1y_median": s1["median"], "pe_1y_min": s1["min"], "pe_1y_max": s1["max"],
            "pe_3y_median": s3["median"], "pe_3y_min": s3["min"], "pe_3y_max": s3["max"],
            "pe_5y_median": s5["median"], "pe_5y_min": s5["min"], "pe_5y_max": s5["max"],
        }

        return {
            "symbol": row["symbol"],
            "company_name": p.get("company_name"),
            "sector": p.get("sector"),
            "industry": p.get("industry"),
            "fundamentals": fund,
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
            "pe_matrix": pe_matrix,
            "earnings_quality": {k: v for k, v in eq.items() if k != "piotroski_details"},
            "shareholding": p.get("shareholding"),
            "score_metrics": sm,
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


@mcp.prompt()
def idea_hunter() -> str:
    """Finds top-down sector leaders, multi-confluence setups, and FII/DII smart money ideas."""
    return (
        "Run `get_sector_radar(limit_per_sector=3)`, `run_quant_screener(strategy='hybrid', style='all', limit=15)`, "
        "`run_11_quant_screener(screener='multi_confluence', limit=10)`, and "
        "`get_smart_money_fii_dii(mode='fii', opportunity_filter='EARLY', limit=15)` using ApexQuant. "
        "Synthesize the top 5 high-conviction ideas where sector leadership, fundamental quality, "
        "multi-screener technical setup, and FII accumulation align."
    )


@mcp.prompt()
def pre_trade_sanity_check(symbol: str = "") -> str:
    """Runs TradePsych, 11-Screener Stage, Reverse DCF, and VSA before placing a trade."""
    target = symbol.strip() or "<THE STOCK SYMBOL SPECIFIED BY THE USER (or ask if missing)>"
    return (
        f"Run `check_trade_psychology(symbol='{target}', action='BUY', horizon='swing')`, "
        f"`get_11_screener_status(symbol='{target}')`, `get_reverse_dcf(symbol='{target}')`, and "
        f"`get_vsa_and_delivery_audit(symbol='{target}')` using ApexQuant "
        "(using the stock symbol the user provided alongside this prompt, or ask for one if missing). "
        "Deliver a crisp Go / No-Go pre-trade verdict with behavioral risks, Stage 1-4 status, "
        "pivot/stop-loss levels, and VSA accumulation/distribution check."
    )


@mcp.prompt()
def compare_rivals(symbols: str = "") -> str:
    """Compares 2-5 rival stocks head-to-head across Battleground, Reverse DCF, and 5Y CAGR."""
    target = symbols.strip() or "<THE 2-5 COMMA-SEPARATED SYMBOLS SPECIFIED BY THE USER (or ask if missing)>"
    return (
        f"Run `compare_stocks_battleground(symbols='{target}')` and call `get_reverse_dcf` and "
        "`get_returns_and_drawdown` for each stock using ApexQuant "
        "(using the symbols provided by the user, or ask for 2-5 comma-separated symbols if missing). "
        "Present a side-by-side comparison table and declare a clear winner for Value, Growth, and Momentum."
    )


@mcp.prompt()
def tax_and_events_review() -> str:
    """Reviews portfolio STCG/LTCG tax harvesting, fuzzy swaps, upcoming events, and alerts."""
    return (
        "Run `get_portfolio_tax_and_swaps(include_transactions=False)`, "
        "`get_events_and_earnings(days=30)`, and `get_alerts_summary()` using ApexQuant. "
        "Summarize: (1) STCG/LTCG liability and top tax-loss harvesting candidates; "
        "(2) Highest-conviction same-sector Fuzzy Swaps; and "
        "(3) Upcoming 30-day splits/dividends/earnings affecting portfolio or watchlist stocks."
    )


@mcp.prompt()
def smart_money_breakouts() -> str:
    """Finds early FII/DII accumulation stocks that are also breaking out in VCP/Stage 2."""
    return (
        "Run `get_smart_money_fii_dii(mode='both', opportunity_filter='ALL', limit=25)`, "
        "`run_11_quant_screener(screener='vcp', limit=15)`, and "
        "`get_confluence_story_and_setups(limit=5)` using ApexQuant. "
        "Highlight overlapping stocks where FII/DII buying meets live VCP/CANSLIM or Stage 2 breakouts, "
        "including pivot, stop-loss, and target levels."
    )


@mcp.prompt()
def oversold_quality_hunt() -> str:
    """Scans for oversold mid/large-cap stocks (RSI < 35) with strong Reverse DCF MoS."""
    return (
        "Run `run_nl_rule_scanner(condition_type='RSI', operator='<', value='35', universe='all', limit=15)` "
        "and `run_quant_screener(strategy='bottom_up', style='contra', limit=15)` using ApexQuant, "
        "then check `get_reverse_dcf` on the top 3 overlapping candidates to separate true "
        "mean-reversion bargains from value traps."
    )


@mcp.prompt()
def ipo_and_movers_pulse() -> str:
    """Summarizes active/upcoming IPOs, today's market movers, and leading sectors."""
    return (
        "Run `get_ipo_tracker(include_upcoming=True, limit=15)`, `get_market_movers()`, and "
        "`get_sector_radar(limit_per_sector=3)` using ApexQuant. "
        "Give a crisp market pulse covering: (1) Bidding-open & high-score recent IPOs; "
        "(2) Top gainers, losers, and breadth; and (3) Strongest/weakest sectors."
    )


# ---------------------------------------------------------------------------
# Option 3: Controlled Write / Action Tools
# ---------------------------------------------------------------------------

@mcp.tool()
def add_to_watchlist(symbol: str, watchlist_id: int = 1) -> Dict[str, Any]:
    """
    Adds an Indian stock to the ApexQuant Watchlist (SQLite watchlist_items).
    Resolves the ticker and populates company name, sector, and current price.
    """
    with contextlib.redirect_stdout(sys.stderr):
        import sqlite3
        from datetime import datetime
        from backend.agent import get_db, get_complete_financial_profile

        resolved = _resolve_symbol(symbol)
        company_name = resolved
        sector = "General Equities"
        added_price = 0.0
        today_str = datetime.now().strftime("%d %b, '%y")

        try:
            p = get_complete_financial_profile(resolved) or {}
            company_name = p.get("company_name") or resolved
            sector = p.get("sector") or "General Equities"
            t = p.get("technicals") or {}
            f = p.get("fundamentals") or {}
            added_price = float(t.get("current_price") or f.get("current_price") or 0.0)
        except Exception:
            pass

        try:
            with get_db() as conn:
                cur = conn.cursor()
                cur.execute(
                    "SELECT id FROM watchlist_items WHERE watchlist_id = ? AND symbol = ? LIMIT 1",
                    (watchlist_id, resolved),
                )
                if cur.fetchone():
                    _audit_log("add_to_watchlist", {"symbol": resolved, "watchlist_id": watchlist_id}, True, "already_exists")
                    return {"status": "already_exists", "symbol": resolved, "message": f"{resolved} is already in watchlist {watchlist_id}."}

                cur.execute(
                    "INSERT INTO watchlist_items (watchlist_id, symbol, name, sector, quantity, purchase_price, in_portfolio, added_price, added_date) "
                    "VALUES (?, ?, ?, ?, 0.0, 0.0, 0, ?, ?)",
                    (watchlist_id, resolved, company_name, sector, added_price, today_str),
                )
                conn.commit()
            _audit_log("add_to_watchlist", {"symbol": resolved, "watchlist_id": watchlist_id}, True, f"added@{added_price}")
            return {
                "status": "added",
                "watchlist_id": watchlist_id,
                "symbol": resolved,
                "name": company_name,
                "sector": sector,
                "added_price": added_price,
                "added_date": today_str,
            }
        except sqlite3.IntegrityError:
            _audit_log("add_to_watchlist", {"symbol": resolved}, True, "already_exists")
            return {"status": "already_exists", "symbol": resolved, "message": f"{resolved} is already in watchlist {watchlist_id}."}
        except Exception as e:
            _audit_log("add_to_watchlist", {"symbol": resolved}, False, str(e))
            return {"error": f"Failed to add {resolved} to watchlist: {e}"}


@mcp.tool()
def create_price_alert(
    symbol: str,
    condition_type: str = "PRICE",
    operator: str = "<=",
    value: float = 0.0,
) -> Dict[str, Any]:
    """
    Creates a custom ApexQuant alert persisted to SQLite (alerts table).
    condition_type: 'PRICE' | 'RSI' | 'SMA50' | 'SMA200' | 'PERCENT_CHANGE'
    operator: '<=' | '>=' | '<' | '>' | 'CROSS_ABOVE' | 'CROSS_BELOW'
    """
    with contextlib.redirect_stdout(sys.stderr):
        import uuid
        from backend.agent import get_db

        resolved = _resolve_symbol(symbol)
        cond = (condition_type or "PRICE").strip().upper()
        op = (operator or "<=").strip().upper()
        alert_id = str(uuid.uuid4())[:8]

        try:
            with get_db() as conn:
                cur = conn.cursor()
                cur.execute(
                    "INSERT INTO alerts (id, ticker, condition_type, operator, value) VALUES (?, ?, ?, ?, ?)",
                    (alert_id, resolved, cond, op, float(value)),
                )
                conn.commit()
            _audit_log("create_price_alert", {"symbol": resolved, "condition": cond, "op": op, "value": value}, True, alert_id)
            return {
                "status": "created",
                "id": alert_id,
                "ticker": resolved,
                "condition_type": cond,
                "operator": op,
                "value": float(value),
            }
        except Exception as e:
            _audit_log("create_price_alert", {"symbol": resolved, "condition": cond, "op": op, "value": value}, False, str(e))
            return {"error": f"Failed to create alert for {resolved}: {e}"}


@mcp.tool()
def trigger_whatsapp_digest(digest_type: str = "screener", preview_only: bool = True) -> Dict[str, Any]:
    """
    Generates or dispatches an ApexQuant WhatsApp digest on demand.
    digest_type: 'screener' (Quant Screener Delta Digest) | 'wrapup' (Daily Portfolio Wrap-up)
    preview_only: True (default, safe preview without sending WhatsApp) | False (send live)
    """
    with contextlib.redirect_stdout(sys.stderr):
        import asyncio
        dtype = (digest_type or "screener").strip().lower()
        try:
            if dtype == "screener":
                from backend.screener_digest import generate_screener_digest_messages, send_screener_digest
                if preview_only:
                    res = generate_screener_digest_messages(update_history=False)
                else:
                    res = asyncio.run(send_screener_digest(update_history=True))
            elif dtype == "wrapup":
                from backend.daily_wrapup import generate_daily_wrapup_message, send_daily_wrapup
                if preview_only:
                    res = {"status": "preview", "message": generate_daily_wrapup_message()}
                else:
                    res = asyncio.run(send_daily_wrapup())
            else:
                return {"error": f"Unsupported digest_type '{digest_type}'. Use 'screener' or 'wrapup'."}

            _audit_log("trigger_whatsapp_digest", {"digest_type": dtype, "preview_only": preview_only}, True)
            return {"digest_type": dtype, "preview_only": preview_only, "result": res}
        except Exception as e:
            _audit_log("trigger_whatsapp_digest", {"digest_type": dtype, "preview_only": preview_only}, False, str(e))
            return {"error": f"WhatsApp digest failed ({dtype}): {e}"}


@mcp.tool()
def generate_stock_dossier_pdf(
    symbol: str,
    format: str = "full",
    force_refresh: bool = False,
) -> Dict[str, Any]:
    """
    Generates or retrieves the 6-Page Institutional Research Dossier (format='full')
    or 1-Page Executive Tear Sheet (format='tearsheet') PDF on the server.
    Uses L1 disk cache (5 min market hours, 4 hours off-hours) unless force_refresh=True.
    """
    with contextlib.redirect_stdout(sys.stderr):
        import os
        import time
        from backend.pdf_generator import (
            _is_nse_market_hours,
            cleanup_stale_reports,
            generate_stock_research_dossier_pdf,
            generate_stock_tearsheet_pdf,
        )

        resolved = _resolve_symbol(symbol)
        clean_sym = resolved.replace(".NS", "").replace(".BO", "")
        fmt = (format or "full").strip().lower()
        is_tearsheet = fmt in ("tearsheet", "ts", "1page", "summary")
        canonical_fmt = "tearsheet" if is_tearsheet else "full"

        reports_dir = os.path.join("data", "reports", "stocks")
        os.makedirs(reports_dir, exist_ok=True)
        try:
            cleanup_stale_reports(reports_dir, max_age_secs=86400)
        except Exception:
            pass

        suffix = "Executive_TearSheet.pdf" if is_tearsheet else "Institutional_Dossier.pdf"
        pdf_path = os.path.join(reports_dir, f"{clean_sym}_{suffix}")
        cache_ttl = 300 if _is_nse_market_hours() else 14400

        needs_gen = bool(force_refresh) or not os.path.exists(pdf_path)
        if not needs_gen:
            if (time.time() - os.path.getmtime(pdf_path)) > cache_ttl:
                needs_gen = True

        status = "cached"
        try:
            if needs_gen:
                status = "generated"
                if is_tearsheet:
                    generate_stock_tearsheet_pdf(clean_sym, pdf_path)
                else:
                    generate_stock_research_dossier_pdf(clean_sym, pdf_path)

            if not os.path.exists(pdf_path):
                _audit_log("generate_stock_dossier_pdf", {"symbol": clean_sym, "format": canonical_fmt}, False, "missing_output")
                return {"error": f"PDF file was not created for {clean_sym}."}

            size_kb = round(os.path.getsize(pdf_path) / 1024.0, 1)
            _audit_log("generate_stock_dossier_pdf", {"symbol": clean_sym, "format": canonical_fmt}, True, f"{status}:{size_kb}KB")
            return {
                "status": status,
                "symbol": clean_sym,
                "format": canonical_fmt,
                "filename": f"{clean_sym}_{suffix}",
                "pdf_path": os.path.abspath(pdf_path),
                "file_size_kb": size_kb,
                "download_path": f"/api/stocks/{clean_sym}/pdf?format={canonical_fmt}&download=true",
            }
        except Exception as e:
            _audit_log("generate_stock_dossier_pdf", {"symbol": clean_sym, "format": canonical_fmt}, False, str(e))
            return {"error": f"Failed to generate {canonical_fmt} PDF for {clean_sym}: {e}"}


@mcp.tool()
def get_mcp_audit_log(limit: int = 20) -> Dict[str, Any]:
    """
    Returns recent MCP action audit log entries from SQLite (mcp_audit_log).
    """
    with contextlib.redirect_stdout(sys.stderr):
        from backend.agent import get_db
        capped = max(1, min(int(limit or 20), 100))
        try:
            with get_db() as conn:
                cur = conn.cursor()
                cur.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name='mcp_audit_log'"
                )
                if not cur.fetchone():
                    return {"count": 0, "entries": []}
                cur.execute(
                    "SELECT id, tool_name, args_json, ok, detail, created_at FROM mcp_audit_log ORDER BY id DESC LIMIT ?",
                    (capped,),
                )
                rows = [dict(r) for r in cur.fetchall()]
                return {"count": len(rows), "entries": rows}
        except Exception as e:
            return {"error": f"Failed to read MCP audit log: {e}"}


def _unwrap_response(res: Any) -> Any:
    """Unwraps FastAPI JSONResponse to a Python dict/list if needed."""
    if hasattr(res, "body") and isinstance(res.body, (bytes, bytearray)):
        try:
            return json.loads(res.body.decode("utf-8"))
        except Exception:
            pass
    return res


# ---------------------------------------------------------------------------
# Phase 4: Rule Scan, Battleground, IPO, Smart Money, Tech Scans, Movers, Sector Radar
# ---------------------------------------------------------------------------

@mcp.tool()
def run_rule_scan(
    symbol: str = "",
    min_score: float = -100.0,
    rating_class: str = "ALL",
    limit: int = 20,
) -> Dict[str, Any]:
    """
    Runs ApexQuant's Fuzzy Logic Rule Scan engine.
    - If `symbol` is provided, evaluates that stock against all fuzzy rules.
    - Otherwise, scans the cached universe (filterable by `min_score` and `rating_class`:
      'ALL' | 'Strong Buy' | 'Buy' | 'Hold' | 'Avoid').
    """
    with contextlib.redirect_stdout(sys.stderr):
        import asyncio
        from backend.main import get_fuzzy_evaluation, scan_fuzzy_conviction

        try:
            if symbol and symbol.strip():
                resolved = _resolve_symbol(symbol)
                res = _unwrap_response(asyncio.run(get_fuzzy_evaluation(resolved)))
                return {"mode": "single_stock", "symbol": resolved, "evaluation": res}

            capped = max(1, min(int(limit or 20), 50))
            res = _unwrap_response(
                asyncio.run(scan_fuzzy_conviction(min_score=float(min_score), rating_class=rating_class, limit=capped))
            )
            if isinstance(res, dict) and isinstance(res.get("results"), list):
                res["results"] = res["results"][:capped]
            elif isinstance(res, list):
                res = {"count": len(res[:capped]), "results": res[:capped]}
            return {"mode": "universe_scan", "data": res}
        except Exception as e:
            return {"error": f"Rule scan failed: {e}"}


@mcp.tool()
def compare_stocks_battleground(symbols: str) -> Dict[str, Any]:
    """
    Compares 2 to 5 Indian stocks head-to-head (Battleground) across fundamentals,
    valuation, DCF, technicals, and ApexQuant composite scores.
    Example: symbols='POLYCAB,KEI,FINCABLES'
    """
    with contextlib.redirect_stdout(sys.stderr):
        import asyncio
        from backend.main import compare_rivals

        raw_list = [s.strip().upper() for s in (symbols or "").split(",") if s.strip()]
        if len(raw_list) < 2:
            return {"error": "Provide at least 2 comma-separated stock symbols (e.g., 'POLYCAB,KEI')."}
        tickers_str = ",".join(raw_list[:5])
        try:
            res = _unwrap_response(asyncio.run(compare_rivals(tickers=tickers_str, generate_thesis=False)))
            return {"tickers": raw_list[:5], "comparison": res}
        except Exception as e:
            return {"error": f"Battleground comparison failed: {e}"}


@mcp.tool()
def get_ipo_tracker(
    symbol: str = "",
    include_upcoming: bool = True,
    signal: str = "",
    limit: int = 20,
) -> Dict[str, Any]:
    """
    Returns ApexQuant's 12-Month IPO Tracker dataset (with quantitative buy/watchlist/
    overextended scores) and optionally the upcoming/bidding-open IPO pipeline.
    If `symbol` is provided, returns the matching IPO's detailed record.
    """
    with contextlib.redirect_stdout(sys.stderr):
        from backend.main import get_ipo_tracker_dataset, scrape_upcoming_pipeline

        try:
            sig = signal.strip().lower() if signal and signal.strip() else None
            data = get_ipo_tracker_dataset(force_refresh=False, signal_filter=sig) or {}
            if symbol and symbol.strip():
                clean = symbol.strip().upper().replace(".NS", "").replace(".BO", "")
                match = next(
                    (item for item in (data.get("ipos") or []) if str(item.get("symbol", "")).upper() == clean),
                    None,
                )
                if not match:
                    return {"error": f"IPO symbol '{clean}' not found in 12-month IPO tracker."}
                return {"mode": "single_ipo", "ipo": match}

            capped = max(1, min(int(limit or 20), 50))
            ipos = (data.get("ipos") or [])[:capped]
            out: Dict[str, Any] = {
                "summary": data.get("summary") or data.get("kpis"),
                "total_ipos": len(data.get("ipos") or []),
                "returned": len(ipos),
                "ipos": ipos,
            }
            if include_upcoming:
                try:
                    upcoming = scrape_upcoming_pipeline() or []
                    out["upcoming_pipeline"] = upcoming[:capped]
                except Exception as ue:
                    out["upcoming_error"] = str(ue)
            return out
        except Exception as e:
            return {"error": f"IPO tracker failed: {e}"}


@mcp.tool()
def get_smart_money_and_divergence(window: int = 10, limit: int = 20) -> Dict[str, Any]:
    """
    Returns Smart Money & Index Divergence Radar leaders (stocks showing structural
    higher lows and positive relative strength vs Nifty 50) alongside top VCP & CANSLIM
    institutional setups.
    window: 5 | 10 | 20 | 50 | 65 | 0 (0 = 5/5 timeframe confluence)
    """
    with contextlib.redirect_stdout(sys.stderr):
        import asyncio
        from backend.main import get_index_divergence_radar, get_vcp_canslim_screener

        capped = max(1, min(int(limit or 20), 50))
        out: Dict[str, Any] = {"window": window}
        try:
            div_res = _unwrap_response(asyncio.run(get_index_divergence_radar(window=int(window), force_refresh=False)))
            if isinstance(div_res, dict):
                cands = div_res.get("candidates") or div_res.get("stocks") or div_res.get("results") or []
                out["divergence_radar"] = {
                    "total": len(cands),
                    "top": cands[:capped],
                }
            else:
                out["divergence_radar"] = div_res
        except Exception as e:
            out["divergence_error"] = str(e)

        try:
            vcp_res = _unwrap_response(asyncio.run(get_vcp_canslim_screener(force_refresh=False)))
            if isinstance(vcp_res, dict):
                vcp_list = vcp_res.get("candidates") or vcp_res.get("stocks") or vcp_res.get("data") or []
                out["vcp_canslim"] = {
                    "total": len(vcp_list) if isinstance(vcp_list, list) else None,
                    "top": vcp_list[:capped] if isinstance(vcp_list, list) else vcp_list,
                }
            else:
                out["vcp_canslim"] = vcp_res
        except Exception as e:
            out["vcp_error"] = str(e)

        return out


@mcp.tool()
def run_technical_scans(limit_per_category: int = 15) -> Dict[str, Any]:
    """
    Runs ApexQuant's Technical Scans across the cached universe (breakouts,
    SMA/RSI/volume setups, and stage momentum categories).
    """
    with contextlib.redirect_stdout(sys.stderr):
        import asyncio
        from backend.main import get_technical_scans

        capped = max(1, min(int(limit_per_category or 15), 50))
        try:
            res = _unwrap_response(asyncio.run(get_technical_scans()))
            if isinstance(res, dict):
                compact: Dict[str, Any] = {}
                for k, v in res.items():
                    if isinstance(v, list):
                        compact[k] = {"count": len(v), "stocks": v[:capped]}
                    elif isinstance(v, dict):
                        sub: Dict[str, Any] = {}
                        for sk, sv in v.items():
                            sub[sk] = {"count": len(sv), "stocks": sv[:capped]} if isinstance(sv, list) else sv
                        compact[k] = sub
                    else:
                        compact[k] = v
                return compact
            return {"data": res}
        except Exception as e:
            return {"error": f"Technical scans failed: {e}"}


@mcp.tool()
def get_market_movers() -> Dict[str, Any]:
    """
    Returns today's Indian Market Movers: top gainers, top losers, key index levels,
    and market breadth stats.
    """
    with contextlib.redirect_stdout(sys.stderr):
        import asyncio
        from backend.main import get_market_movers as _api_market_movers

        try:
            res = _unwrap_response(asyncio.run(_api_market_movers()))
            return res if isinstance(res, dict) else {"data": res}
        except Exception as e:
            return {"error": f"Market movers failed: {e}"}


@mcp.tool()
def get_sector_radar(limit_per_sector: int = 5) -> Dict[str, Any]:
    """
    Returns ApexQuant's Sector Radar: sector relative-strength performance rankings,
    regime classification, and top constituent stocks per sector.
    """
    with contextlib.redirect_stdout(sys.stderr):
        from backend.agent import get_db
        from backend.main import fetch_enriched_sector_regime

        capped = max(1, min(int(limit_per_sector or 5), 25))
        try:
            with get_db() as conn:
                rows = fetch_enriched_sector_regime(conn) or []
                source = "sector_regime_stats"

                # Fast (<1s) SQLite fallback from cached_profiles so MCP never times out
                # running a 500-stock Yahoo Finance sweep synchronously.
                if not rows:
                    source = "cached_profiles_fallback"
                    cur = conn.cursor()
                    cur.execute(
                        """
                        SELECT s.symbol, s.company_name, s.sector, s.cap_type, p.profile_json
                        FROM screener_universe s
                        JOIN cached_profiles p ON s.symbol = p.symbol
                        WHERE s.symbol NOT LIKE '%DUMMY%'
                        """
                    )
                    by_sector: Dict[str, List[Dict[str, Any]]] = {}
                    for r in cur.fetchall():
                        try:
                            prof = json.loads(r["profile_json"] or "{}")
                        except Exception:
                            continue
                        tech = prof.get("technicals") or {}
                        sm = prof.get("score_metrics") or {}
                        sec_name = r["sector"] or prof.get("sector") or "General Equities"
                        by_sector.setdefault(sec_name, []).append({
                            "symbol": r["symbol"],
                            "company_name": r["company_name"] or prof.get("company_name") or r["symbol"],
                            "cap_type": r["cap_type"] or "N/A",
                            "return_1d": round(float(tech.get("price_change_pct") or 0.0), 2),
                            "return_1m": round(float(tech.get("chg_1m") or 0.0), 2),
                            "return_3m": round(float(tech.get("chg_3m") or 0.0), 2),
                            "return_6m": round(float(tech.get("chg_6m") or 0.0), 2),
                            "return_1y": round(float(tech.get("chg_1y") or 0.0), 2),
                            "apex_score": sm.get("final_score"),
                        })

                    for sec_name, st_list in by_sector.items():
                        n = len(st_list)
                        if n == 0:
                            continue
                        st_sorted = sorted(st_list, key=lambda x: x["return_1m"], reverse=True)
                        rows.append({
                            "sector": sec_name,
                            "stock_count": n,
                            "return_1d": round(sum(x["return_1d"] for x in st_list) / n, 2),
                            "return_1m": round(sum(x["return_1m"] for x in st_list) / n, 2),
                            "return_3m": round(sum(x["return_3m"] for x in st_list) / n, 2),
                            "return_6m": round(sum(x["return_6m"] for x in st_list) / n, 2),
                            "return_1y": round(sum(x["return_1y"] for x in st_list) / n, 2),
                            "stocks": st_sorted,
                        })
                    rows.sort(key=lambda x: x.get("return_1m", 0.0), reverse=True)

            sectors_out = []
            for sec in rows:
                if isinstance(sec, dict):
                    s_copy = dict(sec)
                    for key in ("stocks", "constituents", "top_stocks", "leaders", "laggards"):
                        if isinstance(s_copy.get(key), list):
                            s_copy[key] = s_copy[key][:capped]
                    sectors_out.append(s_copy)
            return {"source": source, "count": len(sectors_out), "sectors": sectors_out}
        except Exception as e:
            return {"error": f"Sector radar failed: {e}"}


@mcp.tool()
def get_smart_money_fii_dii(
    mode: str = "fii",
    min_delta: float = 0.5,
    opportunity_filter: str = "ALL",
    limit: int = 25,
) -> Dict[str, Any]:
    """
    Returns ApexQuant's Institutional Flow Radar (Smart Money & Early Opportunity):
    NSE 500 stocks where FIIs, DIIs, or Combined Institutions increased stake by >= min_delta QoQ,
    ranked by a 0-100 Opportunity Score (EARLY, BREAKOUT, EXTENDED).
    mode: 'fii' | 'dii' | 'combined' | 'both'
    opportunity_filter: 'ALL' | 'EARLY' | 'BREAKOUT' | 'EXTENDED'
    """
    with contextlib.redirect_stdout(sys.stderr):
        import asyncio
        from backend.main import get_fii_buying_opportunities

        m = (mode or "fii").strip().lower()
        if m not in ("fii", "dii", "combined", "both"):
            return {"error": f"Invalid mode '{mode}'. Use 'fii', 'dii', 'combined', or 'both'."}

        capped = max(1, min(int(limit or 25), 100))
        try:
            payload = _unwrap_response(
                asyncio.run(get_fii_buying_opportunities(min_delta=float(min_delta), refresh=False, mode=m))
            )
            if not isinstance(payload, dict):
                return {"data": payload}

            stocks = (
                payload.get("items")
                or payload.get("stocks")
                or payload.get("opportunities")
                or payload.get("results")
                or []
            )
            opp_f = (opportunity_filter or "ALL").strip().upper()
            if opp_f != "ALL" and isinstance(stocks, list):
                stocks = [
                    s for s in stocks
                    if opp_f in str(
                        s.get("stage")
                        or s.get("stage_label")
                        or s.get("opportunity")
                        or s.get("opportunity_label")
                        or s.get("tag")
                        or ""
                    ).upper()
                ]

            return {
                "mode": m,
                "min_delta": float(min_delta),
                "opportunity_filter": opp_f,
                "synced_at": payload.get("synced_at"),
                "summary": payload.get("summary") or payload.get("counts") or {
                    "total": payload.get("total"),
                    "early_count": payload.get("early_count"),
                    "breakout_count": payload.get("breakout_count"),
                    "extended_count": payload.get("extended_count"),
                },
                "total_matching": len(stocks) if isinstance(stocks, list) else 0,
                "returned": len(stocks[:capped]) if isinstance(stocks, list) else 0,
                "stocks": stocks[:capped] if isinstance(stocks, list) else stocks,
            }
        except Exception as e:
            return {"error": f"Smart Money FII/DII scan failed: {e}"}


@mcp.tool()
def run_11_quant_screener(
    screener: str = "multi_confluence",
    limit: int = 25,
) -> Dict[str, Any]:
    """
    Runs any of ApexQuant's 11 Quant Screeners across the Nifty universe or returns
    the Multi-Confluence Leaderboard (stocks qualifying in multiple screeners).
    screener options:
      'multi_confluence' | 'vcp' | 'weinstein_stage2' | 'high_tight_flag' |
      '3weeks_tight' | 'flat_base' | 'episodic_pivot' | 'pocket_pivot' |
      'oliver_kell' | 'cup_with_handle' | 'rs_line_new_high' | 'undercut_and_rally'
    """
    with contextlib.redirect_stdout(sys.stderr):
        import asyncio
        from backend.main import (
            get_3weeks_tight_screener,
            get_cup_with_handle_screener,
            get_episodic_pivot_screener,
            get_flat_base_screener,
            get_high_tight_flag_screener,
            get_multi_confluence_leaderboard,
            get_oliver_kell_screener,
            get_pocket_pivot_screener,
            get_rs_line_new_high_screener,
            get_undercut_and_rally_screener,
            get_vcp_canslim_screener,
            get_weinstein_stage2_screener,
        )

        key = (screener or "multi_confluence").strip().lower()
        alias_map = {
            "multi": "multi_confluence",
            "multi_confluence": "multi_confluence",
            "canslim": "vcp",
            "vcp": "vcp",
            "stage2": "weinstein_stage2",
            "weinstein_stage2": "weinstein_stage2",
            "htf": "high_tight_flag",
            "high_tight_flag": "high_tight_flag",
            "3wt": "3weeks_tight",
            "3weeks_tight": "3weeks_tight",
            "flat_base": "flat_base",
            "ep": "episodic_pivot",
            "episodic_pivot": "episodic_pivot",
            "pp": "pocket_pivot",
            "pocket_pivot": "pocket_pivot",
            "oliver_kell": "oliver_kell",
            "cup_with_handle": "cup_with_handle",
            "rs": "rs_line_new_high",
            "rs_line_new_high": "rs_line_new_high",
            "uar": "undercut_and_rally",
            "undercut_and_rally": "undercut_and_rally",
        }
        canonical = alias_map.get(key)
        if not canonical:
            return {"error": f"Unknown screener '{screener}'. Valid options: {sorted(set(alias_map.values()))}"}

        fn_map = {
            "multi_confluence": get_multi_confluence_leaderboard,
            "vcp": get_vcp_canslim_screener,
            "weinstein_stage2": get_weinstein_stage2_screener,
            "high_tight_flag": get_high_tight_flag_screener,
            "3weeks_tight": get_3weeks_tight_screener,
            "flat_base": get_flat_base_screener,
            "episodic_pivot": get_episodic_pivot_screener,
            "pocket_pivot": get_pocket_pivot_screener,
            "oliver_kell": get_oliver_kell_screener,
            "cup_with_handle": get_cup_with_handle_screener,
            "rs_line_new_high": get_rs_line_new_high_screener,
            "undercut_and_rally": get_undercut_and_rally_screener,
        }
        capped = max(1, min(int(limit or 25), 100))
        try:
            res = _unwrap_response(asyncio.run(fn_map[canonical](force_refresh=False)))
            if isinstance(res, dict):
                items = (
                    res.get("leaderboard")
                    or res.get("candidates")
                    or res.get("stocks")
                    or res.get("results")
                    or res.get("data")
                )
                if isinstance(items, list):
                    return {
                        "screener": canonical,
                        "total_qualified": len(items),
                        "returned": len(items[:capped]),
                        "stocks": items[:capped],
                        "meta": {k: v for k, v in res.items() if not isinstance(v, list)},
                    }
            return {"screener": canonical, "data": res}
        except Exception as e:
            return {"error": f"11-quant screener '{canonical}' failed: {e}"}


@mcp.tool()
def get_stock_financials_screener(
    symbol: str,
    section: str = "all",
    live_refresh: bool = False,
) -> Dict[str, Any]:
    """
    Returns detailed Screener.in financial statements for an Indian stock:
    Quarterly Results, Annual Profit & Loss, Balance Sheet, Cash Flow, Ratios,
    Shareholding, and Peers. Reads from cached_financial_statements (SQLite)
    and falls back to scrape_financial_statements if missing or live_refresh=True.
    section: 'all' | 'quarterly' | 'profit_loss' | 'balance_sheet' | 'cash_flow' | 'ratios' | 'shareholding'
    """
    with contextlib.redirect_stdout(sys.stderr):
        from backend.agent import get_db
        from backend.financial_statements_scraper import scrape_financial_statements

        resolved = _resolve_symbol(symbol)
        base_sym = resolved.replace(".NS", "").replace(".BO", "")
        sec = (section or "all").strip().lower()

        fs: Dict[str, Any] = {}
        p: Dict[str, Any] = {}

        with get_db() as conn:
            cur = conn.cursor()
            if not live_refresh:
                try:
                    cur.execute(
                        "SELECT data_json FROM cached_financial_statements WHERE symbol = ? AND view = 'consolidated' LIMIT 1",
                        (base_sym,),
                    )
                    fs_row = cur.fetchone()
                    if fs_row and fs_row["data_json"]:
                        fs = json.loads(fs_row["data_json"])
                except Exception:
                    pass

            try:
                cur.execute(
                    "SELECT profile_json FROM cached_profiles WHERE symbol = ? OR symbol = ? LIMIT 1",
                    (resolved, f"{base_sym}.NS"),
                )
                prof_row = cur.fetchone()
                if prof_row and prof_row["profile_json"]:
                    p = json.loads(prof_row["profile_json"])
            except Exception:
                pass

        if not fs and isinstance(p.get("financial_statements"), dict):
            fs = p["financial_statements"]

        if live_refresh or not (fs.get("profit_loss") or fs.get("balance_sheet")):
            try:
                scraped = scrape_financial_statements(base_sym, view="consolidated") or {}
                if isinstance(scraped, dict) and scraped.get("status") != "error" and (
                    scraped.get("profit_loss") or scraped.get("balance_sheet") or scraped.get("quarterly_results")
                ):
                    fs = scraped
            except Exception as e:
                if not fs:
                    return {"error": f"Failed to fetch Screener.in financials for {symbol} ({resolved}): {e}"}

        q_res = fs.get("quarters") or fs.get("quarterly_results") or p.get("quarterly_results")
        sh = fs.get("shareholding") or p.get("shareholding")
        peers = fs.get("peers") or p.get("peers")

        section_map = {
            "quarterly": {"quarterly_results": q_res},
            "profit_loss": {"profit_loss": fs.get("profit_loss")},
            "balance_sheet": {"balance_sheet": fs.get("balance_sheet")},
            "cash_flow": {"cash_flow": fs.get("cash_flow")},
            "ratios": {"ratios": fs.get("ratios")},
            "shareholding": {"shareholding": sh},
        }
        if sec != "all" and sec in section_map:
            return {
                "symbol": resolved,
                "company_name": p.get("company_name"),
                "section": sec,
                **section_map[sec],
            }

        return {
            "symbol": resolved,
            "company_name": p.get("company_name"),
            "sector": p.get("sector"),
            "industry": p.get("industry"),
            "quarterly_results": q_res,
            "profit_loss": fs.get("profit_loss"),
            "balance_sheet": fs.get("balance_sheet"),
            "cash_flow": fs.get("cash_flow"),
            "ratios": fs.get("ratios"),
            "shareholding": sh,
            "peers": peers,
        }


# ---------------------------------------------------------------------------
# Phase 6: Events, Catalysts, Tax/Swaps, Returns/Drawdown, Confluence, External Screens, TradePsych, Cleanup
# ---------------------------------------------------------------------------

@mcp.tool()
def get_events_and_earnings(
    symbol: str = "",
    days: int = 30,
    event_type: str = "",
) -> Dict[str, Any]:
    """
    Returns upcoming corporate events, earnings dates, dividends, splits, and bonuses.
    - If `symbol` is provided, returns events for that specific stock.
    - Otherwise, returns the upcoming events calendar for the next `days` days.
    """
    with contextlib.redirect_stdout(sys.stderr):
        import asyncio
        from backend.main import get_events_calendar, get_stock_events

        try:
            if symbol and symbol.strip():
                resolved = _resolve_symbol(symbol)
                res = _unwrap_response(asyncio.run(get_stock_events(resolved)))
                return {"mode": "stock", "symbol": resolved, "data": res}

            d = max(1, min(int(days or 30), 365))
            et = event_type.strip() if event_type and event_type.strip() else None
            res = _unwrap_response(asyncio.run(get_events_calendar(days=d, type=et)))
            return {"mode": "calendar", "days": d, "data": res}
        except Exception as e:
            return {"error": f"Events/earnings lookup failed: {e}"}


@mcp.tool()
def get_stock_catalysts_and_news(
    symbol: str,
    timeframe: str = "7d",
    force_refresh: bool = False,
) -> Dict[str, Any]:
    """
    Returns 30-day material catalysts, corporate developments, and AI news overview
    for an Indian stock.
    """
    with contextlib.redirect_stdout(sys.stderr):
        import asyncio
        from backend.main import get_google_ai_overview, get_stock_catalysts

        resolved = _resolve_symbol(symbol)
        out: Dict[str, Any] = {"symbol": resolved}
        try:
            overview = _unwrap_response(asyncio.run(get_google_ai_overview(symbol=resolved, force_refresh=force_refresh)))
            out["ai_overview"] = overview
        except Exception as e:
            out["ai_overview_error"] = str(e)

        try:
            cats = _unwrap_response(
                get_stock_catalysts(
                    symbol=resolved,
                    sector=None,
                    is_sector=False,
                    use_tavily_search=False,
                    use_serpapi=False,
                    use_brave=True,
                    ai_engine="gemini",
                    timeframe=timeframe,
                    direction=None,
                )
            )
            out["catalysts"] = cats
        except Exception as e:
            out["catalysts_error"] = str(e)

        return out


@mcp.tool()
def get_portfolio_tax_and_swaps(include_transactions: bool = False) -> Dict[str, Any]:
    """
    Returns ApexQuant Portfolio Capital Gains Tax Report (STCG/LTCG), AI-suggested
    Fuzzy Swaps (rotation ideas), and optionally the portfolio transaction ledger.
    """
    with contextlib.redirect_stdout(sys.stderr):
        import asyncio
        from backend.main import (
            get_portfolio_fuzzy_swaps,
            get_portfolio_tax_report,
            get_portfolio_transactions,
        )

        out: Dict[str, Any] = {}
        try:
            out["tax_report"] = _unwrap_response(asyncio.run(get_portfolio_tax_report(generate_prescription=False)))
        except Exception as e:
            out["tax_report_error"] = str(e)

        try:
            out["fuzzy_swaps"] = _unwrap_response(
                asyncio.run(asyncio.wait_for(get_portfolio_fuzzy_swaps(), timeout=15.0))
            )
        except asyncio.TimeoutError:
            out["fuzzy_swaps_error"] = "Fuzzy swaps scan exceeded 15s timeout (universe fuzzy cache warming)."
        except Exception as e:
            out["fuzzy_swaps_error"] = str(e)

        if include_transactions:
            try:
                out["transactions"] = _unwrap_response(asyncio.run(get_portfolio_transactions()))
            except Exception as e:
                out["transactions_error"] = str(e)

        return out


@mcp.tool()
def get_returns_and_drawdown(
    symbol: str,
    period: str = "5y",
    amount: float = 100000.0,
    start_date: str = "2021-01-01",
) -> Dict[str, Any]:
    """
    Returns Relative Strength vs Nifty 50, Max Drawdown analysis, and Historical
    Lump-Sum / CAGR / SIP Returns for an Indian stock.
    """
    with contextlib.redirect_stdout(sys.stderr):
        import asyncio
        from backend.main import get_drawdown, get_relative_strength, get_returns

        resolved = _resolve_symbol(symbol)
        out: Dict[str, Any] = {"symbol": resolved}
        try:
            out["relative_strength"] = _unwrap_response(asyncio.run(get_relative_strength(symbol=resolved, period="1y")))
        except Exception as e:
            out["relative_strength_error"] = str(e)

        try:
            out["drawdown"] = _unwrap_response(asyncio.run(get_drawdown(symbol=resolved, period=period)))
        except Exception as e:
            out["drawdown_error"] = str(e)

        try:
            out["returns"] = _unwrap_response(
                asyncio.run(get_returns(symbol=resolved, amount=float(amount), date_y=start_date, type="cagr"))
            )
        except Exception as e:
            out["returns_error"] = str(e)

        return out


@mcp.tool()
def get_confluence_story_and_setups(symbol: str = "", limit: int = 5) -> Dict[str, Any]:
    """
    Returns ApexQuant's Confluence Storyteller output:
    - If `symbol` is provided, generates the Multi-Vector Confluence Investment Committee Memo.
    - Otherwise, returns the top N multi-screener confluence setups.
    """
    with contextlib.redirect_stdout(sys.stderr):
        from backend.confluence_storyteller import (
            generate_confluence_story_for_stock,
            get_top_confluence_setups,
        )

        try:
            if symbol and symbol.strip():
                resolved = _resolve_symbol(symbol)
                return {"mode": "stock_story", "symbol": resolved, "story": generate_confluence_story_for_stock(resolved, False)}

            capped = max(1, min(int(limit or 5), 25))
            setups = get_top_confluence_setups(capped)
            return {"mode": "top_setups", "count": len(setups or []), "setups": setups}
        except Exception as e:
            return {"error": f"Confluence storyteller failed: {e}"}


@mcp.tool()
def get_external_screener_screens(screen_id: str = "", page: int = 1) -> Dict[str, Any]:
    """
    Lists your saved custom Screener.in screens, or previews the stocks inside a
    specific `screen_id` (requires Screener.in cookie configured in ApexQuant).
    """
    with contextlib.redirect_stdout(sys.stderr):
        import asyncio
        from backend.main import get_screener_screen_preview, get_screener_screens

        try:
            if screen_id and screen_id.strip():
                res = _unwrap_response(asyncio.run(get_screener_screen_preview(screen_id=screen_id.strip(), page=int(page or 1))))
                return {"mode": "preview", "screen_id": screen_id.strip(), "page": page, "data": res}
            res = _unwrap_response(asyncio.run(get_screener_screens()))
            return {"mode": "list", "data": res}
        except Exception as e:
            return {"error": f"External Screener.in lookup failed: {e}"}


@mcp.tool()
def check_trade_psychology(
    symbol: str,
    action: str = "BUY",
    horizon: str = "swing",
    price: float = 0.0,
) -> Dict[str, Any]:
    """
    Runs ApexQuant's TradePsych pre-trade behavioral sanity check (FOMO, panic selling,
    value traps, valuation extremes) without logging any trade.
    action: 'BUY' | 'SELL'
    horizon: 'swing' | 'long_term'
    """
    with contextlib.redirect_stdout(sys.stderr):
        from backend.trade_psychologist import evaluate_trade_intent

        resolved = _resolve_symbol(symbol)
        try:
            p_val = float(price) if price and float(price) > 0 else None
            res = evaluate_trade_intent(resolved, action.strip().upper(), horizon.strip().lower(), p_val, False)
            return {"symbol": resolved, "action": action.upper(), "horizon": horizon, "evaluation": res}
        except Exception as e:
            return {"error": f"TradePsych check failed for {resolved}: {e}"}


@mcp.tool()
def delete_price_alert(alert_id: str) -> Dict[str, Any]:
    """
    Deletes an ApexQuant alert by its `alert_id` from SQLite (alerts table).
    """
    with contextlib.redirect_stdout(sys.stderr):
        from backend.agent import get_db

        aid = (alert_id or "").strip()
        if not aid:
            return {"error": "alert_id is required."}
        try:
            with get_db() as conn:
                cur = conn.cursor()
                cur.execute("DELETE FROM alerts WHERE id = ?", (aid,))
                deleted = cur.rowcount
                conn.commit()
            if deleted == 0:
                _audit_log("delete_price_alert", {"alert_id": aid}, False, "not_found")
                return {"status": "not_found", "alert_id": aid}
            _audit_log("delete_price_alert", {"alert_id": aid}, True, "deleted")
            return {"status": "deleted", "alert_id": aid}
        except Exception as e:
            _audit_log("delete_price_alert", {"alert_id": aid}, False, str(e))
            return {"error": f"Failed to delete alert {aid}: {e}"}


@mcp.tool()
def remove_from_watchlist(symbol: str, watchlist_id: int = 1) -> Dict[str, Any]:
    """
    Removes an Indian stock from the ApexQuant Watchlist (SQLite watchlist_items).
    """
    with contextlib.redirect_stdout(sys.stderr):
        from backend.agent import get_db

        resolved = _resolve_symbol(symbol)
        base_sym = resolved.replace(".NS", "").replace(".BO", "")
        try:
            with get_db() as conn:
                cur = conn.cursor()
                cur.execute(
                    "DELETE FROM watchlist_items WHERE watchlist_id = ? AND (symbol = ? OR symbol = ?)",
                    (watchlist_id, resolved, base_sym),
                )
                deleted = cur.rowcount
                conn.commit()
            if deleted == 0:
                _audit_log("remove_from_watchlist", {"symbol": resolved, "watchlist_id": watchlist_id}, False, "not_found")
                return {"status": "not_found", "symbol": resolved, "watchlist_id": watchlist_id}
            _audit_log("remove_from_watchlist", {"symbol": resolved, "watchlist_id": watchlist_id}, True, "removed")
            return {"status": "removed", "symbol": resolved, "watchlist_id": watchlist_id, "rows_deleted": deleted}
        except Exception as e:
            _audit_log("remove_from_watchlist", {"symbol": resolved, "watchlist_id": watchlist_id}, False, str(e))
            return {"error": f"Failed to remove {resolved} from watchlist: {e}"}


@mcp.tool()
def run_nl_rule_scanner(
    prompt: str = "",
    condition_type: str = "",
    operator: str = "<",
    value: str = "",
    universe: str = "all",
    limit: int = 25,
) -> Dict[str, Any]:
    """
    Runs ApexQuant's Parametric & Natural Language Rule Scanner across the Nifty universe.
    - Natural Language mode: pass `prompt` (e.g. 'Scan for mid-cap stocks with RSI below 35')
      and it parses into structured criteria and executes the sweep.
    - Parametric mode: pass `condition_type` (e.g. 'RSI', 'PE', 'COMBO_BULL_PULLBACK',
      'COMBO_VALUE_REVERSAL', 'VOL_BREAKOUT'), `operator`, `value`, and `universe` ('all'|'large'|'mid'|'small').
    """
    with contextlib.redirect_stdout(sys.stderr):
        import asyncio
        from backend.main import ParseNLScanRequest, parse_nl_scan, scan_trigger

        capped = max(1, min(int(limit or 25), 100))
        parsed_rule = None
        cond = (condition_type or "").strip()
        op = (operator or "<").strip()
        val = str(value or "").strip()
        univ = (universe or "all").strip().lower()

        try:
            if prompt and prompt.strip():
                parsed_rule = _unwrap_response(
                    asyncio.run(parse_nl_scan(ParseNLScanRequest(prompt=prompt.strip())))
                )
                if not isinstance(parsed_rule, dict) or not parsed_rule.get("condition_type"):
                    return {"error": f"Could not parse natural-language prompt: {parsed_rule}"}
                cond = str(parsed_rule.get("condition_type") or cond)
                op = str(parsed_rule.get("operator") or op)
                val = str(parsed_rule.get("value") if parsed_rule.get("value") is not None else val)
                univ = str(parsed_rule.get("universe") or univ).lower()

            if not cond:
                return {"error": "Provide either a natural-language `prompt` or a parametric `condition_type`."}

            res = _unwrap_response(
                asyncio.run(scan_trigger(condition_type=cond, operator=op, value=val, universe=univ))
            )
            if isinstance(res, dict):
                matches = res.get("matches") or res.get("stocks") or res.get("results") or []
                return {
                    "parsed_rule": parsed_rule or {"condition_type": cond, "operator": op, "value": val, "universe": univ},
                    "total_matches": len(matches) if isinstance(matches, list) else 0,
                    "returned": len(matches[:capped]) if isinstance(matches, list) else 0,
                    "matches": matches[:capped] if isinstance(matches, list) else matches,
                }
            return {"parsed_rule": parsed_rule, "data": res}
        except Exception as e:
            return {"error": f"Rule scanner failed: {e}"}


@mcp.tool()
def get_saved_custom_screens() -> Dict[str, Any]:
    """
    Returns all custom screens saved in ApexQuant's Custom Screens Builder (SQLite custom_screens).
    """
    with contextlib.redirect_stdout(sys.stderr):
        import asyncio
        from backend.main import get_saved_screens

        try:
            screens = _unwrap_response(asyncio.run(get_saved_screens()))
            return {"count": len(screens) if isinstance(screens, list) else 0, "screens": screens}
        except Exception as e:
            return {"error": f"Failed to load saved custom screens: {e}"}


if __name__ == "__main__":
    mcp.run()
