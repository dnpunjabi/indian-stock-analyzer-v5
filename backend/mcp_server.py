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
from typing import Any, Dict, List, Optional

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
    Runs ApexQuant's 5-Year Reverse DCF & Expectations Engine plus the full Tripartite 5-Year DCF Model for an Indian stock.
    Returns implied 5Y EPS growth, historical 5Y compounding, 5Y CFO/PAT cash realization,
    Bear/Base/Bull 5Y target prices & CAGRs, Standard DCF vs Reverse DCF cross-check,
    and tripartite_dcf (Cost of Capital breakdown, FY27E-FY31E cash flow schedule,
    EV-to-Equity bridge, 4x4 WACC x Exit sensitivity matrix, and Dual-Horizon Swing vs Long-Term verdicts).
    """
    with contextlib.redirect_stdout(sys.stderr):
        from backend.agent import get_db
        from backend.valuation_expectations import generate_valuation_expectations

        data = generate_valuation_expectations(symbol)
        cmp_val = float(data.get("cmp") or 0.0)
        pe_val = float(data.get("current_pe") or 0.0)
        scens = data.get("scenarios") or {}
        base_sc = scens.get("base") or {}
        base_cagr = float(base_sc.get("cagr_pct") or 0.0)
        base_growth = float(base_sc.get("growth_pct") or 0.0)

        # Look up Standard DCF intrinsic value from cached_profiles for cross-check
        dcf_base_target = 0.0
        dcf_wacc = None
        dcf_rating = None
        base_sym = symbol.strip().upper().replace(".NS", "").replace(".BO", "")
        try:
            resolved = _resolve_symbol(symbol)
            base_sym = resolved.replace(".NS", "").replace(".BO", "")
            with get_db() as conn:
                row = conn.execute(
                    "SELECT profile_json FROM cached_profiles WHERE symbol = ? OR symbol = ? LIMIT 1",
                    (resolved, f"{base_sym}.NS"),
                ).fetchone()
                if row and row["profile_json"]:
                    dcf_obj = (json.loads(row["profile_json"] or "{}")).get("dcf_model") or {}
                    dcf_base_target = float(dcf_obj.get("intrinsic_value") or 0.0)
                    dcf_wacc = dcf_obj.get("wacc")
                    dcf_rating = dcf_obj.get("valuation_rating")
        except Exception:
            pass

        cross_check = _build_dcf_reverse_dcf_relationship(
            cmp_val=cmp_val,
            pe_val=pe_val,
            dcf_base_target=dcf_base_target,
            dcf_wacc=dcf_wacc,
            dcf_rating=dcf_rating,
            base_cagr=base_cagr,
            base_growth=base_growth,
        )

        tripartite_dcf = None
        try:
            from backend.pdf_generator import extract_tripartite_dcf_summary
            tripartite_dcf = extract_tripartite_dcf_summary(base_sym)
        except Exception:
            tripartite_dcf = None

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
            "scenarios": scens,
            "standard_dcf_vs_reverse_dcf": cross_check,
            "tripartite_dcf": tripartite_dcf,
            "layman_summary": data.get("layman_summary"),
        }


def _build_dcf_reverse_dcf_relationship(
    cmp_val: float,
    pe_val: float,
    dcf_base_target: float,
    dcf_wacc: Optional[float],
    dcf_rating: Optional[str],
    base_cagr: float,
    base_growth: float,
) -> Dict[str, Any]:
    """Builds the deterministic Standard DCF vs. Reverse DCF alignment cross-check."""
    if dcf_base_target <= 0 or cmp_val <= 0:
        return {}
    dcf_mos_live = round(((dcf_base_target - cmp_val) / dcf_base_target) * 100.0, 2)
    if dcf_base_target < cmp_val and base_cagr < 10.0:
        rel_txt = (
            f"Both models give the same warning: Standard DCF (Free Cash Flow & EV/EBITDA) says Rs. {cmp_val:,.0f} is above fair value "
            f"(Rs. {dcf_base_target:,.0f}, {dcf_mos_live:+.1f}% MoS), and Reverse DCF (EPS x Exit P/E) shows why — at {pe_val:.1f}x P/E, "
            f"even {base_growth:.1f}%/yr growth only gives {base_cagr:+.1f}% p.a."
        )
        alignment = "aligned_bearish"
        rule_reason = (
            f"Classified as aligned_bearish because Standard DCF (Rs. {dcf_base_target:,.0f}) < CMP (Rs. {cmp_val:,.0f}) "
            f"AND Reverse DCF 5Y Base CAGR ({base_cagr:+.1f}% p.a.) < 10.0%."
        )
    elif dcf_base_target > cmp_val and base_cagr >= 12.0:
        rel_txt = (
            f"Both models align positively: Standard DCF (Free Cash Flow & EV/EBITDA) sees value at Rs. {dcf_base_target:,.0f} "
            f"({dcf_mos_live:+.1f}% MoS vs Rs. {cmp_val:,.0f}), and Reverse DCF (EPS x Exit P/E) projects {base_cagr:+.1f}% p.a. over 5 years."
        )
        alignment = "aligned_bullish"
        rule_reason = (
            f"Classified as aligned_bullish because Standard DCF (Rs. {dcf_base_target:,.0f}) > CMP (Rs. {cmp_val:,.0f}) "
            f"AND Reverse DCF 5Y Base CAGR ({base_cagr:+.1f}% p.a.) >= 12.0%."
        )
    else:
        rel_txt = (
            f"Standard DCF (Free Cash Flow & EV/EBITDA) estimates today's fair value at Rs. {dcf_base_target:,.0f} "
            f"({dcf_mos_live:+.1f}% MoS vs Rs. {cmp_val:,.0f}), while Reverse DCF (EPS x Exit P/E) projects {base_cagr:+.1f}% p.a. over 5 years."
        )
        alignment = "mixed"
        rule_reason = (
            f"Classified as mixed because the two models diverge or sit in the neutral band "
            f"(Standard DCF Rs. {dcf_base_target:,.0f} vs CMP Rs. {cmp_val:,.0f}; Reverse DCF 5Y Base CAGR {base_cagr:+.1f}% p.a.)."
        )
    return {
        "standard_dcf_intrinsic_value": round(dcf_base_target, 2),
        "standard_dcf_mos_pct": dcf_mos_live,
        "standard_dcf_wacc": dcf_wacc,
        "standard_dcf_rating": dcf_rating,
        "reverse_dcf_base_5y_cagr_pct": round(base_cagr, 2),
        "alignment": alignment,
        "relationship_summary": rel_txt,
        "methodology_and_justification": {
            "standard_dcf_lens": f"Standard DCF (Free Cash Flow & EV/EBITDA) answers 'What is the stock worth today?' -> Rs. {dcf_base_target:,.0f} ({dcf_mos_live:+.1f}% MoS vs Rs. {cmp_val:,.0f}).",
            "reverse_dcf_lens": f"Reverse DCF (EPS x Exit P/E) answers 'What 5-year annual return (CAGR) does today's price + profit growth deliver?' -> {base_cagr:+.1f}% p.a.",
            "classification_justification": rule_reason,
            "state_definitions": {
                "aligned_bullish": "Standard DCF > CMP and Reverse DCF 5Y CAGR >= 12%",
                "aligned_bearish": "Standard DCF < CMP and Reverse DCF 5Y CAGR < 10%",
                "mixed": "One model sees upside while the other is cautious or in the neutral 10%-12% band",
            },
        },
    }


@mcp.tool()
def get_dcf_valuation(
    symbol: str,
    wacc_override: Optional[float] = None,
    exit_mult_override: Optional[float] = None,
    growth_override_pct: Optional[float] = None,
) -> Dict[str, Any]:
    """
    Runs ApexQuant's Standard & Tripartite 5-Year Intrinsic DCF Valuation for an Indian stock.
    Returns intrinsic value, margin of safety, Cost of Capital breakdown (WACC, Ke, Beta, Rf, ERP),
    FY27E-FY31E Revenue/FCFF/PV cash flow schedule, EV-to-Equity bridge, 4x4 WACC x Exit Multiple
    sensitivity matrix, Dual-Horizon Swing vs Long-Term verdicts, and Standard DCF vs Reverse DCF cross-check.
    Optional stress-test overrides: wacc_override (%), exit_mult_override (x), growth_override_pct (%).
    """
    with contextlib.redirect_stdout(sys.stderr):
        from backend.agent import get_db
        from backend.pdf_generator import extract_tripartite_dcf_summary
        from backend.valuation_expectations import generate_valuation_expectations

        resolved = _resolve_symbol(symbol)
        base_sym = resolved.replace(".NS", "").replace(".BO", "")

        cmp_val = 0.0
        pe_val = 0.0
        comp_name = base_sym
        dcf_rating = None
        cached_iv = 0.0
        cached_wacc = None
        try:
            with get_db() as conn:
                row = conn.execute(
                    "SELECT profile_json FROM cached_profiles WHERE symbol = ? OR symbol = ? LIMIT 1",
                    (resolved, f"{base_sym}.NS"),
                ).fetchone()
                if row and row["profile_json"]:
                    prof = json.loads(row["profile_json"] or "{}")
                    comp_name = prof.get("name") or comp_name
                    cmp_val = float(prof.get("current_price") or 0.0)
                    pe_val = float((prof.get("fundamentals") or {}).get("pe_ratio") or 0.0)
                    dcf_obj = prof.get("dcf_model") or {}
                    cached_iv = float(dcf_obj.get("intrinsic_value") or 0.0)
                    cached_wacc = dcf_obj.get("wacc")
                    dcf_rating = dcf_obj.get("valuation_rating")
        except Exception:
            pass

        tripartite = extract_tripartite_dcf_summary(
            base_sym,
            wacc_override=wacc_override,
            exit_mult_override=exit_mult_override,
            growth_override_pct=growth_override_pct,
        )
        bridge = tripartite.get("ev_to_equity_bridge") or {}
        coc = tripartite.get("cost_of_capital") or {}
        iv = float(bridge.get("base_fair_value") or cached_iv or 0.0)
        wacc_pct = float(coc.get("wacc_pct") or cached_wacc or 0.0)

        # Pull Reverse DCF summary for the Standard DCF vs Reverse DCF relationship cross-check
        base_cagr = 0.0
        base_growth = 0.0
        try:
            rev_data = generate_valuation_expectations(symbol)
            cmp_val = cmp_val or float(rev_data.get("cmp") or 0.0)
            pe_val = pe_val or float(rev_data.get("current_pe") or 0.0)
            comp_name = rev_data.get("company_name") or comp_name
            base_sc = (rev_data.get("scenarios") or {}).get("base") or {}
            base_cagr = float(base_sc.get("cagr_pct") or 0.0)
            base_growth = float(base_sc.get("growth_pct") or 0.0)
        except Exception:
            pass

        mos_pct = round(((iv - cmp_val) / iv) * 100.0, 2) if (iv > 0 and cmp_val > 0) else 0.0
        upside_vs_cmp_pct = round(((iv - cmp_val) / cmp_val) * 100.0, 2) if (iv > 0 and cmp_val > 0) else 0.0
        tv_share_pct = round(float(bridge.get("tv_share_of_ev_pct") or 0.0), 1)
        cross_check = _build_dcf_reverse_dcf_relationship(
            cmp_val=cmp_val,
            pe_val=pe_val,
            dcf_base_target=iv,
            dcf_wacc=wacc_pct,
            dcf_rating=dcf_rating,
            base_cagr=base_cagr,
            base_growth=base_growth,
        )

        return {
            "symbol": resolved,
            "company_name": comp_name,
            "cmp": cmp_val,
            "current_pe": pe_val,
            "intrinsic_value": iv,
            "margin_of_safety_pct": mos_pct,
            "upside_downside_vs_cmp_pct": upside_vs_cmp_pct,
            "tv_share_of_ev_pct": tv_share_pct,
            "wacc_pct": wacc_pct,
            "valuation_rating": dcf_rating,
            "overrides_applied": {
                "wacc_override": wacc_override,
                "exit_mult_override": exit_mult_override,
                "growth_override_pct": growth_override_pct,
            },
            "tripartite_dcf": tripartite,
            "standard_dcf_vs_reverse_dcf": cross_check,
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
    Runs ApexQuant's multi-factor Quant Screener across cached Nifty 750+ profiles (Large, Mid, Small, Micro + Watchlist).
    strategy: 'hybrid' | 'bottom_up' | 'top_down'
    universe: 'all' | 'large' | 'mid' | 'small' | 'micro' | 'watchlist'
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


def _discover_auto_peers(base: str, limit: int = 3) -> List[str]:
    """4-tier peer discovery: Screener.in -> cached_profiles peers -> industry -> sector."""
    from backend.agent import get_db

    _bad_syms = {"", "NONE", "NULL", "N/A", "NA", "NAN", "UNDEFINED"}
    discovered: List[str] = []

    def _add_peer(raw_p: Any) -> None:
        if raw_p is None:
            return
        psym = str(raw_p).strip().upper().replace(".NS", "").replace(".BO", "")
        if psym and psym not in _bad_syms and psym != base and psym not in discovered:
            discovered.append(psym)

    def _add_screener_peers(peers_obj: Any) -> None:
        if not peers_obj:
            return
        if isinstance(peers_obj, list):
            for peer in peers_obj:
                raw_p = (peer.get("symbol") or peer.get("ticker")) if isinstance(peer, dict) else peer
                _add_peer(raw_p)
            return
        if isinstance(peers_obj, dict) and isinstance(peers_obj.get("rows"), list):
            try:
                from backend.financial_utils import resolve_company_ticker
            except Exception:
                resolve_company_ticker = None
            for row_item in peers_obj["rows"][:8]:
                if not isinstance(row_item, dict):
                    continue
                lbl = str(row_item.get("label") or row_item.get("symbol") or "").strip()
                if not lbl or any(x in lbl.lower() for x in ("median", "s.no", "average", "total")):
                    continue
                if row_item.get("symbol") or row_item.get("ticker"):
                    _add_peer(row_item.get("symbol") or row_item.get("ticker"))
                elif resolve_company_ticker:
                    try:
                        sym_guess, _ = resolve_company_ticker(lbl)
                        if sym_guess:
                            _add_peer(sym_guess)
                    except Exception:
                        pass

    try:
        with get_db() as conn:
            # Tier 1: cached Screener.in peers
            try:
                fs_row = conn.execute(
                    "SELECT data_json FROM cached_financial_statements WHERE symbol = ? AND view = 'consolidated' LIMIT 1",
                    (base,),
                ).fetchone()
                if fs_row and fs_row["data_json"]:
                    fs_j = json.loads(fs_row["data_json"])
                    _add_screener_peers(fs_j.get("peers"))
            except Exception:
                pass

            # Tier 2: cached_profiles explicit peers
            row = conn.execute(
                "SELECT profile_json FROM cached_profiles WHERE symbol IN (?, ?) LIMIT 1",
                (f"{base}.NS", base),
            ).fetchone()
            sector, industry = "", ""
            if row and row["profile_json"]:
                pj = json.loads(row["profile_json"])
                sector = str(pj.get("sector") or (pj.get("fundamentals") or {}).get("sector") or "").strip()
                industry = str(pj.get("industry") or (pj.get("fundamentals") or {}).get("industry") or "").strip()
                for peer in (pj.get("peers") or pj.get("peer_symbols") or []):
                    raw_p = (peer.get("symbol") or peer.get("ticker")) if isinstance(peer, dict) else peer
                    _add_peer(raw_p)

            # Tier 3: On-demand Screener.in scrape only if Tiers 1-2 found < 2 peers
            if len(discovered) < 2:
                try:
                    from backend.financial_statements_scraper import scrape_financial_statements

                    live_fs = scrape_financial_statements(base) or {}
                    _add_screener_peers(live_fs.get("peers"))
                except Exception:
                    pass

            if len(discovered) < 2 and (industry or sector):
                rows = conn.execute("SELECT symbol, profile_json FROM cached_profiles LIMIT 300").fetchall()
                sector_matches: List[str] = []
                for r in rows:
                    csym = str(r["symbol"] or "").strip().upper().replace(".NS", "").replace(".BO", "")
                    if not csym or csym in _bad_syms or csym == base or csym in discovered:
                        continue
                    try:
                        cpj = json.loads(r["profile_json"] or "{}")
                        cind = str(cpj.get("industry") or (cpj.get("fundamentals") or {}).get("industry") or "").strip()
                        csec = str(cpj.get("sector") or (cpj.get("fundamentals") or {}).get("sector") or "").strip()
                        if industry and cind and cind.lower() == industry.lower():
                            discovered.append(csym)
                            if len(discovered) >= limit:
                                break
                        elif sector and csec and csec.lower() == sector.lower() and csym not in sector_matches:
                            sector_matches.append(csym)
                    except Exception:
                        continue
                if len(discovered) < limit:
                    for sm in sector_matches:
                        discovered.append(sm)
                        if len(discovered) >= limit:
                            break
    except Exception:
        pass
    return discovered[:limit]


@mcp.tool()
def generate_stock_dossier_pdf(
    symbol: str,
    format: str = "full",
    peer_symbol: str = "",
    force_refresh: bool = False,
) -> Dict[str, Any]:
    """
    Generates or retrieves the 6-Page Institutional Research Dossier (format='full'),
    1-Page Executive Tear Sheet (format='tearsheet'), or 1-Page Head-to-Head Peer Battle
    Card (format='battle_card', optional peer_symbol) PDF on the server.
    Uses L1 disk cache (5 min market hours, 4 hours off-hours) unless force_refresh=True.
    """
    with contextlib.redirect_stdout(sys.stderr):
        import os
        import time
        from backend.pdf_generator import (
            _is_nse_market_hours,
            cleanup_stale_reports,
            generate_stock_battle_card_pdf,
            generate_stock_research_dossier_pdf,
            generate_stock_tearsheet_pdf,
        )

        resolved = _resolve_symbol(symbol)
        clean_sym = resolved.replace(".NS", "").replace(".BO", "")
        fmt = (format or "full").strip().lower()
        is_battle = fmt in ("battle_card", "battlecard", "battle", "compare")
        is_tearsheet = fmt in ("tearsheet", "ts", "1page", "summary")
        canonical_fmt = "battle_card" if is_battle else ("tearsheet" if is_tearsheet else "full")

        clean_peer = ""
        if is_battle:
            if peer_symbol and peer_symbol.strip():
                clean_peer = _resolve_symbol(peer_symbol).replace(".NS", "").replace(".BO", "")
            else:
                peers = _discover_auto_peers(clean_sym, limit=1)
                if not peers:
                    return {"error": f"Could not auto-discover a peer for {clean_sym}. Pass peer_symbol explicitly."}
                clean_peer = peers[0]

        reports_dir = os.path.join("data", "reports", "stocks")
        os.makedirs(reports_dir, exist_ok=True)
        try:
            cleanup_stale_reports(reports_dir, max_age_secs=86400)
        except Exception:
            pass

        if is_battle:
            filename = f"{clean_sym}_vs_{clean_peer}_Battle_Card.pdf"
            dl_path = f"/api/stocks/{clean_sym}/pdf?format=battle_card&peer={clean_peer}&download=true"
        else:
            suffix = "Executive_TearSheet.pdf" if is_tearsheet else "Institutional_Dossier.pdf"
            filename = f"{clean_sym}_{suffix}"
            dl_path = f"/api/stocks/{clean_sym}/pdf?format={canonical_fmt}&download=true"
        pdf_path = os.path.join(reports_dir, filename)
        cache_ttl = 300 if _is_nse_market_hours() else 14400

        needs_gen = bool(force_refresh) or not os.path.exists(pdf_path)
        if not needs_gen:
            if (time.time() - os.path.getmtime(pdf_path)) > cache_ttl:
                needs_gen = True

        status = "cached"
        try:
            if needs_gen:
                status = "generated"
                if is_battle:
                    generate_stock_battle_card_pdf(clean_sym, clean_peer, pdf_path)
                elif is_tearsheet:
                    generate_stock_tearsheet_pdf(clean_sym, pdf_path)
                else:
                    generate_stock_research_dossier_pdf(clean_sym, pdf_path)

            if not os.path.exists(pdf_path):
                _audit_log("generate_stock_dossier_pdf", {"symbol": clean_sym, "format": canonical_fmt}, False, "missing_output")
                return {"error": f"PDF file was not created for {clean_sym}."}

            size_kb = round(os.path.getsize(pdf_path) / 1024.0, 1)
            _audit_log("generate_stock_dossier_pdf", {"symbol": clean_sym, "format": canonical_fmt, "peer": clean_peer}, True, f"{status}:{size_kb}KB")
            out_dict: Dict[str, Any] = {
                "status": status,
                "symbol": clean_sym,
                "format": canonical_fmt,
                "filename": filename,
                "pdf_path": os.path.abspath(pdf_path),
                "file_size_kb": size_kb,
                "download_path": dl_path,
            }
            if clean_peer:
                out_dict["peer_symbol"] = clean_peer
            return out_dict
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
    Battleground v2: Compares 2 to 5 Indian stocks head-to-head (or auto-discovers
    sector peers if only 1 symbol is provided, e.g. symbols='POLYCAB').
    Combines compare_rivals with parallel Reverse DCF, P/E bands (1Y/3Y/5Y),
    Stage/VSA/Delivery, FII flow, 5Y CAGR & Max Drawdown, and deterministic pillar winners.
    """
    with contextlib.redirect_stdout(sys.stderr):
        import asyncio
        from concurrent.futures import ThreadPoolExecutor
        from backend.agent import get_db
        from backend.main import compare_rivals

        raw_list = [s.strip().upper().replace(".NS", "").replace(".BO", "") for s in (symbols or "").split(",") if s.strip()]
        if not raw_list:
            return {"error": "Provide at least 1 stock symbol (e.g., 'POLYCAB' or 'POLYCAB,KEI,FINCABLES')."}

        # Auto-peer discovery when only 1 symbol is given
        # Tier 1: Screener.in exact peers (cached_financial_statements)
        # Tier 2: cached_profiles peers/peer_symbols
        # Tier 3: Narrow industry match in cached_profiles
        # Tier 4: Broad sector match in cached_profiles
        auto_peers_used = False
        if len(raw_list) == 1:
            base = raw_list[0]
            discovered = _discover_auto_peers(base, limit=3)
            if discovered:
                raw_list = [base] + discovered
                auto_peers_used = True
            else:
                return {"error": f"Provide at least 2 comma-separated stock symbols (could not auto-discover peers for '{base}')."}

        tickers_list = raw_list[:5]
        tickers_str = ",".join(tickers_list)
        try:
            res = _unwrap_response(asyncio.run(compare_rivals(tickers=tickers_str, generate_thesis=False)))
        except Exception as e:
            return {"error": f"Battleground comparison failed: {e}"}

        def _enrich_contender(sym: str) -> Dict[str, Any]:
            m: Dict[str, Any] = {"symbol": sym}
            try:
                prof = get_stock_profile_summary(sym) or {}
                if isinstance(prof, dict) and not prof.get("error"):
                    pm = prof.get("pe_matrix") or {}
                    pf = prof.get("fundamentals") or {}
                    pt = prof.get("technicals") or {}
                    pdcf = prof.get("dcf_model") or {}
                    peq = prof.get("earnings_quality") or {}
                    m.update({
                        "cmp": pf.get("cmp") or pdcf.get("current_price") or prof.get("cmp"),
                        "market_cap_cr": pf.get("market_cap_cr") or pf.get("market_cap") or prof.get("market_cap_cr") or prof.get("market_cap"),
                        "pe_ratio": pm.get("current_pe") or pf.get("pe_ratio") or prof.get("pe_ratio"),
                        "peg_ratio": pf.get("peg_ratio") or prof.get("peg_ratio"),
                        "pe_1y_median": pm.get("pe_1y_median"),
                        "pe_3y_median": pm.get("pe_3y_median"),
                        "pe_5y_median": pm.get("pe_5y_median"),
                        "sector_pe": pm.get("sector_pe"),
                        "sales_growth_3y": pf.get("sales_growth_3y") or pf.get("sales_growth") or prof.get("sales_growth_3y"),
                        "pat_growth_3y": pf.get("profit_growth_3y") or pf.get("pat_growth") or prof.get("profit_growth_3y"),
                        "opm_pct": pf.get("opm_pct") or pf.get("opm") or prof.get("opm_pct"),
                        "roce_pct": pf.get("roce") if pf.get("roce") is not None else prof.get("roce"),
                        "roe_pct": pf.get("roe") if pf.get("roe") is not None else prof.get("roe"),
                        "debt_to_equity": pf.get("debt_to_equity") if pf.get("debt_to_equity") is not None else prof.get("debt_to_equity"),
                        "dcf_mos_pct": pdcf.get("margin_of_safety") if pdcf.get("margin_of_safety") is not None else prof.get("margin_of_safety_pct"),
                        "piotroski_score": peq.get("piotroski_score") if peq.get("piotroski_score") is not None else prof.get("piotroski_score"),
                        "altman_z": peq.get("altman_z_score") if peq.get("altman_z_score") is not None else prof.get("altman_z_score"),
                        "stage": pt.get("stage") or pt.get("weinstein_stage") or prof.get("stage"),
                        "fii_delta_qoq": (prof.get("shareholding") or {}).get("fii_delta_qoq") or prof.get("fii_delta_qoq"),
                    })
            except Exception:
                pass
            try:
                rdcf = get_reverse_dcf(sym) or {}
                if isinstance(rdcf, dict) and not rdcf.get("error"):
                    m["implied_5y_growth_pct"] = rdcf.get("implied_5y_growth_pct")
                    m["historical_5y_growth_pct"] = rdcf.get("historical_5y_growth_pct")
                    m["cfo_pat_ratio_pct"] = (rdcf.get("cash_realization") or {}).get("cfo_pat_ratio_pct") or rdcf.get("cfo_pat_ratio_pct")
            except Exception:
                pass
            try:
                vsa = get_vsa_and_delivery_audit(sym) or {}
                if isinstance(vsa, dict) and not vsa.get("error"):
                    m["vsa_signal"] = vsa.get("signal") or vsa.get("vsa_signal")
                    m["delivery_pct"] = vsa.get("delivery_pct") or vsa.get("latest_delivery_pct")
            except Exception:
                pass
            try:
                ret = get_returns_and_drawdown(sym, period="5y") or {}
                if isinstance(ret, dict) and not ret.get("error"):
                    dd = ret.get("drawdown") or {}
                    perf = ret.get("returns") or {}
                    m["max_drawdown_5y_pct"] = dd.get("max_drawdown_pct")
                    m["cagr_5y_pct"] = perf.get("annualized_return_pct") if perf.get("annualized_return_pct") is not None else (perf.get("cagr_pct") or perf.get("stock_cagr_pct"))
            except Exception:
                pass
            return m

        deep_metrics: List[Dict[str, Any]] = []
        with ThreadPoolExecutor(max_workers=min(5, len(tickers_list))) as ex:
            deep_metrics = list(ex.map(_enrich_contender, tickers_list))

        def _best_by(key: str, higher: bool = True, use_abs: bool = False) -> Optional[str]:
            cands = []
            for item in deep_metrics:
                val = item.get(key)
                if val is not None and isinstance(val, (int, float)):
                    score = abs(float(val)) if use_abs else float(val)
                    cands.append((score, item["symbol"]))
            if not cands:
                return None
            cands.sort(key=lambda x: x[0], reverse=higher)
            return cands[0][1]

        pillar_winners = {
            "valuation_mos_winner": _best_by("dcf_mos_pct", higher=True),
            "quality_roce_winner": _best_by("roce_pct", higher=True),
            "delivery_accumulation_winner": _best_by("delivery_pct", higher=True),
            "lowest_5y_drawdown_winner": _best_by("max_drawdown_5y_pct", higher=False, use_abs=True),
            "highest_5y_cagr_winner": _best_by("cagr_5y_pct", higher=True),
        }

        return {
            "tickers": tickers_list,
            "auto_peers_used": auto_peers_used,
            "pillar_winners": pillar_winners,
            "deep_metrics": deep_metrics,
            "comparison": res,
        }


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
    NSE 750+ stocks (Large, Mid, Small, Micro + Watchlist) where FIIs, DIIs, or Combined Institutions increased stake by >= min_delta QoQ,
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
      'COMBO_VALUE_REVERSAL', 'VOL_BREAKOUT'), `operator`, `value`, and `universe` ('all'|'large'|'mid'|'small'|'micro'|'watchlist').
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


@mcp.tool()
def simulate_portfolio_whatif(
    trades: Optional[List[Dict[str, Any]]] = None,
    rule: Optional[str] = None,
    max_weight_pct: float = 10.0,
    mos_threshold_pct: float = -20.0,
    fresh_cash: float = 0.0,
    market_shock_pct: float = 0.0,
    tax_rate_pct: float = 12.5,
) -> Dict[str, Any]:
    """
    100% read-only dry-run Portfolio What-If & Rotation Simulator.
    Simulates trades (SELL/BUY rotations, fresh cash deployment), rule-based rebalances
    ('trim_overvalued', 'exit_stage4', 'cap_weight', 'equal_weight', 'trim_top_sector',
    'tax_loss_harvest'), or market crash stress-tests (market_shock_pct < 0).
    Defaults to 12.5% LTCG tax rate (pass 20.0 for STCG).
    Returns deterministic Before vs. After metrics, sector shifts, and estimated tax impact.
    """
    with contextlib.redirect_stdout(sys.stderr):
        from backend.agent import get_db
        from backend.daily_wrapup import fetch_portfolio_summary

        portfolio = fetch_portfolio_summary() or {}
        if not portfolio.get("active"):
            return {"active": False, "error": "No active portfolio holdings found to simulate."}

        def _enrich_symbol(sym: str, p_json: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
            p = p_json or {}
            f = p.get("fundamentals") or {}
            dcf = p.get("dcf_model") or {}
            t = p.get("technicals") or p.get("stage_analysis") or {}
            sa = p.get("stage_analysis") or {}
            sc = p.get("screener_data") or {}
            roce_val = f.get("roce") if f.get("roce") is not None else (f.get("roce_pct") if f.get("roce_pct") is not None else (p.get("roce") if p.get("roce") is not None else sc.get("roce")))
            stage_val = str(sa.get("stage") or t.get("stage") or t.get("weinstein_stage") or p.get("stage") or p.get("weinstein_stage") or "")
            out = {
                "sector": p.get("sector") or f.get("sector") or "Other",
                "pe_ratio": f.get("pe_ratio"),
                "roce": roce_val,
                "dcf_mos_pct": dcf.get("margin_of_safety"),
                "stage": stage_val,
                "beta": float(f.get("beta") or p.get("beta") or 1.0),
                "cmp": float(p.get("current_price") or f.get("cmp") or 0.0),
            }
            if not p or out["roce"] is None or not out["stage"] or out["beta"] == 1.0:
                try:
                    prof = get_stock_profile_summary(sym)
                    if isinstance(prof, dict) and not prof.get("error"):
                        pm = prof.get("pe_matrix") or {}
                        pf = prof.get("fundamentals") or {}
                        pt = prof.get("technicals") or {}
                        pdcf = prof.get("dcf_model") or {}
                        out["sector"] = out["sector"] if out["sector"] != "Other" else (prof.get("sector") or pf.get("sector") or "Other")
                        out["pe_ratio"] = out["pe_ratio"] if out["pe_ratio"] is not None else (pm.get("current_pe") or pf.get("pe_ratio") or prof.get("pe_ratio"))
                        out["roce"] = out["roce"] if out["roce"] is not None else (pf.get("roce") if pf.get("roce") is not None else (pf.get("roce_pct") if pf.get("roce_pct") is not None else prof.get("roce")))
                        out["dcf_mos_pct"] = out["dcf_mos_pct"] if out["dcf_mos_pct"] is not None else (pdcf.get("margin_of_safety") if pdcf.get("margin_of_safety") is not None else prof.get("margin_of_safety_pct"))
                        out["stage"] = out["stage"] or str(pt.get("stage") or pt.get("weinstein_stage") or prof.get("stage") or "")
                        b_val = pf.get("beta") or pt.get("beta") or prof.get("beta")
                        if b_val is not None and float(b_val) > 0:
                            out["beta"] = float(b_val)
                        out["cmp"] = out["cmp"] or float(pf.get("cmp") or pdcf.get("current_price") or prof.get("cmp") or 0.0)
                except Exception:
                    pass
            return out

        holdings: Dict[str, Dict[str, Any]] = {}
        for h in (portfolio.get("enriched_holdings") or []):
            sym = _resolve_symbol(h.get("symbol") or "")
            if not sym:
                continue
            if sym not in holdings:
                holdings[sym] = {
                    "symbol": sym,
                    "name": h.get("name") or sym,
                    "qty": 0.0,
                    "cost": 0.0,
                    "value": 0.0,
                }
            holdings[sym]["qty"] += float(h.get("qty") or 0.0)
            holdings[sym]["cost"] += float(h.get("cost") or 0.0)
            holdings[sym]["value"] += float(h.get("value") or 0.0)

        with get_db() as conn:
            cur = conn.cursor()
            for sym, pos in holdings.items():
                cur.execute("SELECT profile_json FROM cached_profiles WHERE symbol = ? LIMIT 1", (sym,))
                row = cur.fetchone()
                p_json = json.loads(row["profile_json"]) if row and row["profile_json"] else {}
                meta = _enrich_symbol(sym, p_json)
                pos.update(meta)
                if pos["qty"] > 0 and pos["value"] > 0:
                    pos["cmp"] = pos["value"] / pos["qty"]

        def _snapshot(pos_map: Dict[str, Dict[str, Any]], cash_val: float) -> Dict[str, Any]:
            active_pos = [p for p in pos_map.values() if p["value"] > 1.0]
            eq_val = sum(p["value"] for p in active_pos)
            tot_val = eq_val + max(0.0, cash_val)
            sorted_pos = sorted(active_pos, key=lambda x: x["value"], reverse=True)
            top1 = round((sorted_pos[0]["value"] / tot_val) * 100.0, 2) if sorted_pos and tot_val > 0 else 0.0
            top3 = round((sum(p["value"] for p in sorted_pos[:3]) / tot_val) * 100.0, 2) if sorted_pos and tot_val > 0 else 0.0

            def _wavg(field: str) -> Optional[float]:
                num, den = 0.0, 0.0
                for p in active_pos:
                    v = p.get(field)
                    if v is not None and isinstance(v, (int, float)):
                        num += float(v) * p["value"]
                        den += p["value"]
                return round(num / den, 2) if den > 0 else None

            stage2_val = sum(
                p["value"] for p in active_pos if "2" in str(p.get("stage") or "")
            )
            sectors: Dict[str, float] = {}
            for p in active_pos:
                sec = str(p.get("sector") or "Other")
                sectors[sec] = sectors.get(sec, 0.0) + p["value"]
            sector_pcts = {
                k: round((v / tot_val) * 100.0, 2)
                for k, v in sorted(sectors.items(), key=lambda kv: kv[1], reverse=True)[:6]
            } if tot_val > 0 else {}

            return {
                "equity_value": round(eq_val, 2),
                "cash_value": round(cash_val, 2),
                "total_value": round(tot_val, 2),
                "holdings_count": len(active_pos),
                "top1_weight_pct": top1,
                "top3_weight_pct": top3,
                "weighted_pe": _wavg("pe_ratio"),
                "weighted_roce_pct": _wavg("roce"),
                "weighted_mos_pct": _wavg("dcf_mos_pct"),
                "stage2_pct": round((stage2_val / eq_val) * 100.0, 2) if eq_val > 0 else 0.0,
                "sector_weights_pct": sector_pcts,
            }

        before_snap = _snapshot(holdings, 0.0)

        # Deep copy for dry-run simulation
        sim_pos: Dict[str, Dict[str, Any]] = {k: dict(v) for k, v in holdings.items()}
        sim_cash = max(0.0, float(fresh_cash or 0.0))
        realized_gain = 0.0
        sale_proceeds_pool = 0.0
        actions_applied: List[str] = []

        if fresh_cash and float(fresh_cash) > 0:
            actions_applied.append(f"Added ₹{float(fresh_cash):,.0f} fresh cash")

        # 1. Apply rule-based simulation presets
        norm_rule = (rule or "").strip().lower()
        if norm_rule == "trim_overvalued":
            for sym, p in list(sim_pos.items()):
                mos = p.get("dcf_mos_pct")
                if mos is not None and float(mos) < float(mos_threshold_pct):
                    sell_val = p["value"]
                    gain = sell_val - p["cost"]
                    realized_gain += gain
                    sale_proceeds_pool += sell_val
                    sim_cash += sell_val
                    p["value"] = 0.0
                    p["cost"] = 0.0
                    p["qty"] = 0.0
                    actions_applied.append(f"TRIM {sym} (MoS {mos:.1f}% < {mos_threshold_pct}%): ₹{sell_val:,.0f}")
        elif norm_rule == "exit_stage4":
            for sym, p in list(sim_pos.items()):
                if "4" in str(p.get("stage") or ""):
                    sell_val = p["value"]
                    realized_gain += sell_val - p["cost"]
                    sale_proceeds_pool += sell_val
                    sim_cash += sell_val
                    p["value"] = 0.0
                    p["cost"] = 0.0
                    p["qty"] = 0.0
                    actions_applied.append(f"EXIT {sym} (Stage 4): ₹{sell_val:,.0f}")
        elif norm_rule == "cap_weight":
            cap_val = before_snap["total_value"] * (float(max_weight_pct) / 100.0)
            for sym, p in list(sim_pos.items()):
                if p["value"] > cap_val > 0:
                    sell_val = p["value"] - cap_val
                    ratio = sell_val / p["value"]
                    realized_gain += sell_val - (p["cost"] * ratio)
                    sale_proceeds_pool += sell_val
                    sim_cash += sell_val
                    p["cost"] -= p["cost"] * ratio
                    p["qty"] -= p["qty"] * ratio
                    p["value"] = cap_val
                    actions_applied.append(f"CAP {sym} to {max_weight_pct}%: freed ₹{sell_val:,.0f}")
        elif norm_rule == "equal_weight":
            active_syms = [s for s, p in sim_pos.items() if p["value"] > 1.0]
            if active_syms:
                target_val = (before_snap["equity_value"] + sim_cash) / len(active_syms)
                for sym in active_syms:
                    p = sim_pos[sym]
                    diff = target_val - p["value"]
                    if diff < -1.0:
                        sell_val = -diff
                        ratio = sell_val / p["value"]
                        realized_gain += sell_val - (p["cost"] * ratio)
                        p["cost"] -= p["cost"] * ratio
                    elif diff > 1.0:
                        p["cost"] += diff
                    p["value"] = target_val
                sim_cash = 0.0
                actions_applied.append(f"EQUAL-WEIGHT across {len(active_syms)} holdings (₹{target_val:,.0f} each)")
        elif norm_rule == "trim_top_sector" and before_snap["sector_weights_pct"]:
            top_sec = next(iter(before_snap["sector_weights_pct"]))
            cap_sec_pct = max(15.0, min(40.0, float(max_weight_pct) if max_weight_pct > 15 else 25.0))
            sec_holdings = [p for p in sim_pos.values() if str(p.get("sector") or "Other") == top_sec]
            sec_val = sum(p["value"] for p in sec_holdings)
            target_sec_val = before_snap["total_value"] * (cap_sec_pct / 100.0)
            if sec_val > target_sec_val > 0:
                trim_ratio = (sec_val - target_sec_val) / sec_val
                for p in sec_holdings:
                    sell_val = p["value"] * trim_ratio
                    realized_gain += sell_val - (p["cost"] * trim_ratio)
                    sale_proceeds_pool += sell_val
                    sim_cash += sell_val
                    p["value"] -= sell_val
                    p["cost"] -= p["cost"] * trim_ratio
                    p["qty"] -= p["qty"] * trim_ratio
                actions_applied.append(f"TRIM sector '{top_sec}' to {cap_sec_pct:.0f}%: freed ₹{sale_proceeds_pool:,.0f}")
        elif norm_rule == "tax_loss_harvest":
            for sym, p in list(sim_pos.items()):
                if p["value"] < p["cost"]:
                    sell_val = p["value"]
                    loss = sell_val - p["cost"]
                    realized_gain += loss
                    sale_proceeds_pool += sell_val
                    sim_cash += sell_val
                    p["value"] = 0.0
                    p["cost"] = 0.0
                    p["qty"] = 0.0
                    actions_applied.append(f"HARVEST LOSS {sym} (Loss ₹{abs(loss):,.0f}): freed ₹{sell_val:,.0f}")

        # 2. Apply explicit SELL then BUY trades
        sell_legs = [t for t in (trades or []) if str(t.get("action") or "").upper() == "SELL"]
        buy_legs = [t for t in (trades or []) if str(t.get("action") or "").upper() == "BUY"]

        for leg in sell_legs:
            sym = _resolve_symbol(leg.get("symbol") or "")
            p = sim_pos.get(sym)
            if not p or p["value"] <= 0:
                actions_applied.append(f"SKIP SELL {sym}: not in current portfolio")
                continue
            if leg.get("amount"):
                sell_val = min(p["value"], float(leg["amount"]))
            else:
                pct = min(100.0, max(0.0, float(leg.get("pct") or 100.0)))
                sell_val = p["value"] * (pct / 100.0)
            ratio = sell_val / p["value"] if p["value"] > 0 else 0.0
            realized_gain += sell_val - (p["cost"] * ratio)
            sale_proceeds_pool += sell_val
            sim_cash += sell_val
            p["value"] -= sell_val
            p["cost"] -= p["cost"] * ratio
            p["qty"] -= p["qty"] * ratio
            actions_applied.append(f"SELL {sym}: ₹{sell_val:,.0f}")

        est_tax = round(max(0.0, realized_gain) * (float(tax_rate_pct) / 100.0), 2)
        if est_tax > 0 and sim_cash >= est_tax:
            sim_cash -= est_tax

        for idx_b, leg in enumerate(buy_legs):
            sym = _resolve_symbol(leg.get("symbol") or "")
            if not sym:
                continue
            if leg.get("amount"):
                buy_val = float(leg["amount"])
            elif leg.get("use_sale_proceeds"):
                pct = float(leg.get("pct") or (100.0 / max(1, len(buy_legs))))
                buy_val = max(0.0, (sale_proceeds_pool - est_tax) * (pct / 100.0))
            else:
                buy_val = sim_cash / max(1, len(buy_legs) - idx_b)
            if buy_val <= 0:
                continue
            sim_cash = max(0.0, sim_cash - buy_val)
            if sym not in sim_pos:
                meta = _enrich_symbol(sym)
                sim_pos[sym] = {
                    "symbol": sym,
                    "name": sym,
                    "qty": 0.0,
                    "cost": 0.0,
                    "value": 0.0,
                    **meta,
                }
            sim_pos[sym]["value"] += buy_val
            sim_pos[sym]["cost"] += buy_val
            cmp_val = float(sim_pos[sym].get("cmp") or 0.0)
            if cmp_val > 0:
                sim_pos[sym]["qty"] += buy_val / cmp_val
            actions_applied.append(f"BUY {sym}: ₹{buy_val:,.0f}")

        # 3. Apply Market Shock Stress Test if requested
        if market_shock_pct and float(market_shock_pct) != 0.0:
            shock = float(market_shock_pct) / 100.0
            for sym, p in sim_pos.items():
                if p["value"] > 0:
                    beta = max(0.4, min(2.0, float(p.get("beta") or 1.0)))
                    p["value"] = max(0.0, p["value"] * (1.0 + shock * beta))
            actions_applied.append(f"STRESS TEST: Market shock {float(market_shock_pct):+.1f}% (beta-adjusted)")

        after_snap = _snapshot(sim_pos, sim_cash)
        return {
            "active": True,
            "simulation_mode": norm_rule or ("stress_test" if market_shock_pct else "custom_trades"),
            "actions_applied": actions_applied,
            "before": before_snap,
            "after": after_snap,
            "tax_impact": {
                "estimated_realized_gain": round(realized_gain, 2),
                "tax_rate_pct": float(tax_rate_pct),
                "estimated_tax": est_tax,
            },
            "deltas": {
                "top1_weight_delta_pct": round(after_snap["top1_weight_pct"] - before_snap["top1_weight_pct"], 2),
                "mos_delta_pct": (
                    round(after_snap["weighted_mos_pct"] - before_snap["weighted_mos_pct"], 2)
                    if after_snap["weighted_mos_pct"] is not None and before_snap["weighted_mos_pct"] is not None
                    else None
                ),
                "pe_delta": (
                    round(after_snap["weighted_pe"] - before_snap["weighted_pe"], 2)
                    if after_snap["weighted_pe"] is not None and before_snap["weighted_pe"] is not None
                    else None
                ),
                "total_value_delta": round(after_snap["total_value"] - before_snap["total_value"], 2),
            },
        }


@mcp.tool()
def create_smart_watchdog(
    name: str,
    scope: str = "WATCHLIST",
    symbols: Optional[List[str]] = None,
    conditions: Optional[Dict[str, Any]] = None,
    cooldown_hours: int = 24,
    notify_whatsapp: bool = True,
) -> Dict[str, Any]:
    """
    Creates an Autonomous Multi-Condition AI Watchdog persisted in SQLite (smart_watchdogs).
    scope: 'PORTFOLIO' | 'WATCHLIST' | 'CUSTOM'
    conditions keys supported: stage (1-4), mos_pct_min/max, pe_min/max, pb_max, peg_max,
    ev_ebitda_max, implied_growth_max_pct, rsi_min/max, adx_min, roce_min, roe_min,
    debt_to_equity_max, sales_growth_min_pct, pat_growth_min_pct, opm_min_pct, cfo_pat_min_pct,
    altman_z_min/max, piotroski_min/max, delivery_pct_min, vsa_signal ('ACCUMULATION'|'DISTRIBUTION'),
    fii_delta_qoq_min, dii_delta_qoq_min, promoter_pledge_max_pct, price_vs_sma50_max_pct/min_pct,
    price_vs_sma200_max_pct/min_pct, dist_52w_high_max_pct, day_change_pct_min/max,
    weight_pct_min, pnl_pct_min/max.
    """
    with contextlib.redirect_stdout(sys.stderr):
        from backend.watchdog_engine import create_watchdog

        res = create_watchdog(
            name=name,
            scope=scope,
            symbols=symbols,
            conditions=conditions,
            cooldown_hours=cooldown_hours,
            notify_whatsapp=notify_whatsapp,
        )
        _audit_log("create_smart_watchdog", {"name": name, "scope": scope, "conditions": conditions}, "error" not in res, str(res.get("id") or res.get("error") or ""))
        return res


@mcp.tool()
def manage_smart_watchdogs(
    action: str = "list",
    watchdog_id: Optional[str] = None,
    dry_run: bool = True,
) -> Dict[str, Any]:
    """
    Manages Autonomous AI Watchdogs.
    action: 'list' | 'run_now' | 'pause' | 'resume' | 'delete'
    Use dry_run=True to test-evaluate watchdogs without sending WhatsApp messages.
    """
    with contextlib.redirect_stdout(sys.stderr):
        from backend.watchdog_engine import list_watchdogs, run_smart_watchdogs, update_watchdog_status

        act = (action or "list").strip().lower()
        if act == "list":
            return list_watchdogs()
        if act == "run_now":
            res = run_smart_watchdogs(dry_run=dry_run, watchdog_id=watchdog_id)
            _audit_log("manage_smart_watchdogs", {"action": act, "dry_run": dry_run, "watchdog_id": watchdog_id}, True, f"evaluated={res.get('watchdogs_evaluated')}")
            return res
        if act in ("pause", "resume", "delete"):
            if not watchdog_id:
                return {"error": "watchdog_id is required for pause, resume, or delete."}
            res = update_watchdog_status(watchdog_id=watchdog_id, action=act)
            _audit_log("manage_smart_watchdogs", {"action": act, "watchdog_id": watchdog_id}, "error" not in res, str(res))
            return res
        return {"error": f"Unknown action '{action}'. Use list, run_now, pause, resume, or delete."}


@mcp.tool()
def analyze_company_filing(
    symbol: str = "",
    pdf_url: str = "",
    attachment_id: str = "",
    doc_type: str = "concall",
    question: str = "",
) -> Dict[str, Any]:
    """
    Analyzes a Concall Transcript, Investor Presentation (PPT), Brokerage PDF, or
    Chart Screenshot natively via Gemini multimodal understanding (0 RAG needed).
    - Pass `attachment_id` for an uploaded file, OR
    - Pass `pdf_url` for a direct BSE/NSE/Screener PDF link, OR
    - Pass `symbol` + `doc_type` ('concall' | 'ppt' | 'annual_report' | 'results') to
      auto-fetch the latest filing from Screener.in / BSE India.
    """
    with contextlib.redirect_stdout(sys.stderr):
        from backend.filing_analyzer import analyze_filing_with_gemini

        res = analyze_filing_with_gemini(
            symbol=symbol,
            pdf_url=pdf_url,
            attachment_id=attachment_id,
            doc_type=doc_type,
            question=question,
        )
        _audit_log("analyze_company_filing", {"symbol": symbol, "doc_type": doc_type, "has_url": bool(pdf_url), "has_att": bool(attachment_id)}, "error" not in res, str(res.get("doc_title") or res.get("error") or ""))
        return res


@mcp.tool()
def get_smc_and_price_chart(
    symbol: str,
    period: str = "1y",
    interval: str = "1d",
) -> Dict[str, Any]:
    """
    Returns compact Smart Money Concepts (LuxAlgo SMC BOS/CHoCH, Order Blocks, FVGs),
    Mxwll Price Action, Trendlines with Breaks, Linear Regression Trend Channel,
    Andrews Pitchfork, Stage Analysis (150D/30W SMA), and a downsampled ~40-point
    price/EMA/S&R series for inline Copilot charts.
    period: '1mo' | '3mo' | '6mo' | '1y' | '2y' | '3y' | '5y'
    interval: '1d' | '1wk' | '1mo'
    """
    with contextlib.redirect_stdout(sys.stderr):
        import asyncio
        from backend.main import get_tv_chart_data

        resolved = _resolve_symbol(symbol)
        p_map = {"1m": "1mo", "3m": "3mo", "6m": "6mo", "1y": "1y", "2y": "2y", "3y": "3y", "5y": "5y"}
        i_map = {"d": "1d", "1d": "1d", "daily": "1d", "w": "1wk", "1w": "1wk", "1wk": "1wk", "weekly": "1wk", "m": "1mo", "1mo": "1mo", "monthly": "1mo"}
        p_norm = p_map.get((period or "1y").strip().lower(), (period or "1y").strip().lower())
        i_norm = i_map.get((interval or "1d").strip().lower(), (interval or "1d").strip().lower())

        try:
            raw = _unwrap_response(asyncio.run(get_tv_chart_data(ticker=resolved, period=p_norm, interval=i_norm)))
        except Exception as e:
            return {"error": f"Chart/SMC calculation failed for {resolved}: {e}"}

        candles = raw.get("candlesticks") or []
        if not candles:
            return {"error": f"No price history found for {resolved}."}

        # Downsample evenly to <= 41 points for Chart.js inline rendering (zero token bloat)
        step = max(1, (len(candles) + 39) // 40)
        sampled = candles[::step]
        if sampled[-1] is not candles[-1]:
            sampled.append(candles[-1])

        chart_series = [
            {
                "time": c.get("time"),
                "close": c.get("close"),
                "ema_50": c.get("ema_50"),
                "ema_200": c.get("ema_200"),
                "support": c.get("support"),
                "resistance": c.get("resistance"),
            }
            for c in sampled
        ]

        latest = candles[-1]
        bull_breaks = [{"time": c["time"], "close": c["close"]} for c in candles if c.get("bullish_break")][-3:]
        bear_breaks = [{"time": c["time"], "close": c["close"]} for c in candles if c.get("bearish_break")][-3:]
        lrtc_buys = [{"time": c["time"], "close": c["close"]} for c in candles if c.get("lrtc_ready_to_buy")][-2:]
        lrtc_sells = [{"time": c["time"], "close": c["close"]} for c in candles if c.get("lrtc_ready_to_sell")][-2:]

        def _trim_dict_lists(obj: Any, keep: int = 5) -> Any:
            if isinstance(obj, dict):
                return {k: _trim_dict_lists(v, keep) for k, v in obj.items()}
            if isinstance(obj, list):
                return obj[-keep:]
            return obj

        pf = raw.get("pitchfork") or {}
        return {
            "symbol": resolved.replace(".NS", "").replace(".BO", ""),
            "period": p_norm,
            "interval": i_norm,
            "cmp": latest.get("close"),
            "latest_emas": {
                "ema_20": latest.get("ema_20"),
                "ema_50": latest.get("ema_50"),
                "ema_150": latest.get("ema_150"),
                "ema_200": latest.get("ema_200"),
            },
            "trendlines_and_breaks": {
                "current_support": latest.get("support"),
                "current_resistance": latest.get("resistance"),
                "recent_bullish_breaks": bull_breaks,
                "recent_bearish_breaks": bear_breaks,
            },
            "linear_regression_channel": {
                "latest": raw.get("lrtc_latest"),
                "recent_buy_signals": lrtc_buys,
                "recent_sell_signals": lrtc_sells,
            },
            "lux_smc": _trim_dict_lists(raw.get("lux_smc") or {}, keep=5),
            "mxwll_price_action": _trim_dict_lists(raw.get("mxwll") or {}, keep=5),
            "pitchfork_summary": {
                "type": pf.get("type"),
                "p1": pf.get("p1"),
                "p2": pf.get("p2"),
                "p3": pf.get("p3"),
                "fibonacci": pf.get("fibonacci"),
            },
            "stage_ma30": raw.get("ma30_slope"),
            "chart_series": chart_series,
        }


if __name__ == "__main__":
    mcp.run()
