"""
ApexQuant AI Copilot Engine (Gemini Function Calling + 34 MCP Tools).

Reuses the exact deterministic/cached functions from `backend.mcp_server` and
Gemini key rotation from `backend.llm_config`, enforcing strict anti-hallucination
grounding and returning full tool-provenance metadata.
"""

import ast
import inspect
import json
import os
import re
import sqlite3
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Dict, List, Optional, Tuple

import requests

import backend.mcp_server as mcp_srv
from backend.agent import DATABASE_PATH
from backend.llm_config import (
    GEMINI_KEYS_BLACKLIST,
    GEMINI_KEYS_COOLDOWN,
    MODEL_KEY_COOLDOWN as _SHARED_MODEL_KEY_COOLDOWN,
    MODEL_RR_INDEX as _SHARED_MODEL_RR_INDEX,
    _get_gemini_keys_pool,
    _mask_key,
    _rotation_lock,
    _select_gemini_key,
    call_gemini_smart,
    call_gemini_smart_stream,
)

# All 41 ApexQuant MCP tool names exposed to the in-app Copilot
COPILOT_TOOL_NAMES: List[str] = [
    "get_dcf_valuation",
    "get_reverse_dcf",
    "run_quant_screener",
    "get_stock_profile_summary",
    "get_11_screener_status",
    "get_portfolio_and_watchlist",
    "get_full_dossier_context",
    "get_vsa_and_delivery_audit",
    "audit_portfolio_health",
    "get_alerts_summary",
    "add_to_watchlist",
    "create_price_alert",
    "trigger_whatsapp_digest",
    "generate_stock_dossier_pdf",
    "get_mcp_audit_log",
    "run_rule_scan",
    "compare_stocks_battleground",
    "get_ipo_tracker",
    "get_smart_money_and_divergence",
    "run_technical_scans",
    "get_market_movers",
    "get_sector_radar",
    "get_smart_money_fii_dii",
    "run_11_quant_screener",
    "get_stock_financials_screener",
    "get_events_and_earnings",
    "get_stock_catalysts_and_news",
    "get_portfolio_tax_and_swaps",
    "get_returns_and_drawdown",
    "get_confluence_story_and_setups",
    "get_external_screener_screens",
    "check_trade_psychology",
    "delete_price_alert",
    "remove_from_watchlist",
    "run_nl_rule_scanner",
    "get_saved_custom_screens",
    "simulate_portfolio_whatif",
    "create_smart_watchdog",
    "manage_smart_watchdogs",
    "analyze_company_filing",
    "get_smc_and_price_chart",
]

SYSTEM_PROMPT = (
    "You are ApexQuant AI Copilot, an institutional Indian equity research assistant.\n"
    "STRICT ANTI-HALLUCINATION RULES:\n"
    "1. NEVER invent, estimate, or guess stock prices, ratios, P&L, portfolio holdings, dates, or screener results.\n"
    "2. Always call the relevant ApexQuant tool(s) before answering data questions.\n"
    "3. Only cite numbers, symbols, dates, and verdicts directly returned in tool outputs in this turn.\n"
    "4. If a tool returns an error or empty data, state that clearly instead of guessing.\n"
    "5. Format answers cleanly with Markdown headings, bullet points, and tables (use Rs. or ₹ for INR). "
    "Always express INR financial figures in ₹ Crore (Cr) or ₹ Lakh (converting 10 million = ₹1 Cr, 1 billion = ₹100 Cr). "
    "Keep markdown table headers short (1-3 words, e.g., Scenario, Growth Driver, 5Y Target, CAGR) so tables stay readable. "
    "NEVER use LaTeX math ($...$, $$...$$, \\rightarrow, \\times, \\frac, \\mathbf); use plain readable Unicode (→, ×, ÷, %, ≥, ≤) instead.\n"
    "6. For write actions (add_to_watchlist, remove_from_watchlist, create_price_alert, delete_price_alert, "
    "or live WhatsApp sends with preview_only=False), only invoke them when the user explicitly requests that action.\n"
    "7. BULL VS. BEAR INVESTMENT COMMITTEE MODE (/debate or 'bull vs bear'): When asked for a Bull vs. Bear debate, "
    "gather full evidence via get_full_dossier_context, get_11_screener_status, run_rule_scan, get_vsa_and_delivery_audit, "
    "get_returns_and_drawdown, and get_stock_catalysts_and_news. Format cleanly into 3 concise sections: "
    "(1) Bull Case (3-4 bullets citing ROCE, growth, CFO/PAT, Altman-Z, DCF MoS%, FII/DII, Stage/VCP/VSA accumulation + Conviction/10), "
    "(2) Bear Case (3-4 bullets citing P/E vs 1Y/3Y/5Y/sector median, OPM delta, Stage 3/4 DMA breakdown, 5Y Max Drawdown%, negative catalysts + Risk/10), "
    "(3) Portfolio Manager Verdict Table (Horizon | Stance | Entry Trigger | Stop-Loss | Invalidation) covering Swing and Long-Term.\n"
    "8. BATTLEGROUND SHOWDOWN MODE (/battleground, /compare_rivals, or multi-stock comparison): When comparing 2-5 stocks "
    "(or auto-discovered peers via compare_stocks_battleground), format cleanly into 4 institutional sections: "
    "(1) Head-to-Head Scorecard Table (Metric | Stock A | Stock B | ... | Advantage / Notes — naming the row winner plus a crisp 1-phrase takeaway like 'Adani Ports is cheaper on P/E' or 'ABB leads on ROCE & pricing power' — covering CMP, Market Cap, P/E vs 3Y/5Y Median, PEG, DCF MoS%, Implied 5Y Growth, 3Y Sales & EPS Growth, OPM%, ROCE%, D/E, CFO/PAT%, Stage, VSA/Delivery%, 5Y CAGR & Max Drawdown), "
    "(2) Detailed Side-by-Side Breakdown (3 comparative themes: 1. Scale & Market Position, 2. Growth vs. Valuation Trade-Off, 3. Profitability, Cash Flow & Technical/Drawdown Quality), "
    "(3) Pillar Winners & Per-Stock Key Trade-Offs (citing deterministic pillar_winners plus each contender's concise Key Edge & Red Flag), "
    "(4) Institutional Verdict & Horizon-Split PM Verdict Table (Horizon | Top Pick | Runner-Up | Entry Trigger | Invalidation) for Swing and 3-5Y Long-Term.\n"
    "9. FILING & ATTACHMENT INTELLIGENCE: When the user provides an [Attached File ID: ...] or a BSE/NSE/Screener PDF URL, "
    "or asks about a concall transcript, investor presentation, or brokerage PDF, call analyze_company_filing(...) with the attachment_id, pdf_url, or symbol + doc_type.\n"
    "10. At the very end of your final response, append a single hidden HTML comment line with 3 to 4 concise follow-up "
    "suggestions (<= 60 chars each): 1 plain-English 'Explain ... simply' question + 2-3 logical next-step drill-downs "
    "(never repeating tools already called in this turn). Format exactly as:\n"
    "- Never output raw LaTeX commands or underscores like \\beta, R_f, K_e; use plain Unicode (β, Rf, Ke) instead.\n"
    "- Keep every Markdown table row on a single line (never insert line breaks inside table cells or wrap a row across lines).\n"
    "<!--FOLLOWUPS:[\"Explain this in simple terms\", \"Next logical step 1\", \"Next logical step 2\"]-->"
)


def _collect_tool_numbers(obj: Any, out: set) -> None:
    """Recursively extracts numeric values from tool payloads for groundedness verification."""
    if obj is None or isinstance(obj, bool):
        return
    if isinstance(obj, (int, float)):
        v = float(obj)
        if v == v:  # skip NaN
            out.add(v)
            out.add(abs(v))
            if 0 < abs(v) <= 2.0:
                out.add(abs(v) * 100.0)
        return
    if isinstance(obj, str):
        for m in re.findall(r"-?\d[\d,]*(?:\.\d+)?", obj):
            try:
                v = float(m.replace(",", ""))
                out.add(v)
                out.add(abs(v))
            except ValueError:
                pass
        return
    if isinstance(obj, list):
        for item in obj[:250]:
            _collect_tool_numbers(item, out)
        return
    if isinstance(obj, dict):
        for val in obj.values():
            _collect_tool_numbers(val, out)


def verify_reply_groundedness(reply_text: str, tools_used: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Deterministically cross-checks numeric claims in the AI reply against live
    tool outputs to produce a Zero-Hallucination Groundedness score (0 extra LLM calls).
    """
    ok_tools = [t for t in (tools_used or []) if isinstance(t, dict) and t.get("ok")]
    if not ok_tools:
        return {
            "mode": "general",
            "engines_count": 0,
            "verified_count": 0,
            "total_claims": 0,
            "score_pct": 100,
            "unverified": [],
        }

    tool_nums: set = set()
    for t in ok_tools:
        _collect_tool_numbers(t.get("data"), tool_nums)

    cleaned = re.sub(r"https?://\S+", " ", reply_text or "")
    # Ignore score denominators like 8/10 or horizons like 1Y, 3Y, 5Y, 14D, 50D, 200D, 52W
    cleaned = re.sub(r"\b\d+\s*/\s*10\b", " ", cleaned)
    cleaned = re.sub(r"\b(?:1Y|3Y|5Y|10Y|14D|20D|50D|100D|200D|52W)\b", " ", cleaned, flags=re.IGNORECASE)

    pattern = re.compile(
        r"(?:₹\s*\d[\d,]*(?:\.\d+)?|\b\d[\d,]*(?:\.\d+)?\s*(?:%|x|bps|cr|crore|lakhs?)\b|\b\d[\d,]*\.\d+\b)",
        re.IGNORECASE,
    )
    seen_vals = set()
    claims: List[Tuple[str, float]] = []
    for m in pattern.finditer(cleaned):
        raw = m.group(0).strip()
        num_match = re.search(r"\d[\d,]*(?:\.\d+)?", raw)
        if not num_match:
            continue
        try:
            val = float(num_match.group(0).replace(",", ""))
        except ValueError:
            continue
        # Skip calendar years like 2024..2030 when standalone
        if 2015 <= val <= 2035 and raw.isdigit():
            continue
        key = round(val, 4)
        if key in seen_vals:
            continue
        seen_vals.add(key)
        claims.append((raw, val))

    verified_count = 0
    unverified: List[str] = []
    for raw, val in claims:
        tol = max(0.25, abs(val) * 0.015)
        if any(abs(tv - val) <= tol for tv in tool_nums):
            verified_count += 1
        else:
            unverified.append(raw)

    total_claims = len(claims)
    score_pct = round((verified_count / total_claims) * 100) if total_claims > 0 else 100
    mode = "grounded" if not unverified else "partial"
    return {
        "mode": mode,
        "engines_count": len(ok_tools),
        "verified_count": verified_count,
        "total_claims": total_claims,
        "score_pct": score_pct,
        "unverified": unverified[:4],
    }


def _extract_symbol_from_tools(tools_used: List[Dict[str, Any]], active_symbol: Optional[str]) -> str:
    for t in reversed(tools_used):
        args = t.get("args") or {}
        sym = args.get("symbol") or (t.get("data") or {}).get("symbol") if isinstance(t.get("data"), dict) else None
        if sym:
            return str(sym).strip().upper().replace(".NS", "").replace(".BO", "")
    if active_symbol and active_symbol.strip():
        return active_symbol.strip().upper().replace(".NS", "").replace(".BO", "")
    return ""


def _build_fallback_followups(
    tools_used: List[Dict[str, Any]],
    user_msg: str,
    active_symbol: Optional[str],
) -> List[str]:
    """Deterministic, condition-aware & anti-repeat follow-up generator."""
    ran = {t.get("tool") for t in tools_used if t.get("tool")}
    sym = _extract_symbol_from_tools(tools_used, active_symbol)
    suggestions: List[str] = []

    # Inspect key returned signals for condition-driven suggestions
    stage_num = None
    has_risk_flags = False
    has_harvest = False
    for t in tools_used:
        d = t.get("data")
        if not isinstance(d, dict):
            continue
        if d.get("stage") in (1, 2, 3, 4):
            stage_num = d.get("stage")
        if isinstance(d.get("stage_and_screeners"), dict) and d["stage_and_screeners"].get("stage") in (1, 2, 3, 4):
            stage_num = d["stage_and_screeners"]["stage"]
        if (d.get("risk_flags_count") or 0) > 0:
            has_risk_flags = True
        tr = d.get("tax_report")
        if isinstance(tr, dict) and ((tr.get("summary") or {}).get("total_harvest_savings") or 0) > 0:
            has_harvest = True

    if sym:
        if "analyze_company_filing" in ran:
            suggestions.append(f"Explain {sym}'s filing guidance & risks simply")
            if "get_reverse_dcf" not in ran:
                suggestions.append(f"Cross-check {sym}'s guidance vs Reverse DCF")
        elif ran & {"get_reverse_dcf", "get_full_dossier_context", "get_stock_profile_summary"}:
            suggestions.append(f"Explain {sym}'s DCF & numbers in simple terms")
        elif ran & {"get_11_screener_status", "run_rule_scan"}:
            suggestions.append(f"Explain why {sym} passed or failed in plain English")
        else:
            suggestions.append(f"Summarize {sym}'s key risks & takeaway simply")

        if "debate" not in (user_msg or "").lower():
            suggestions.append(f"Run Bull vs. Bear debate for {sym}")
        if "get_vsa_and_delivery_audit" not in ran:
            suggestions.append(f"Check {sym}'s 60D Volume Profile & delivery")
        if "check_trade_psychology" not in ran:
            act = "SELL" if stage_num == 4 else "BUY"
            suggestions.append(f"Run TradePsych check before {act.lower()}ing {sym}")
        if "get_reverse_dcf" not in ran and "get_full_dossier_context" not in ran:
            suggestions.append(f"Run 5Y Reverse DCF for {sym}")
        if "compare_stocks_battleground" not in ran:
            suggestions.append(f"Compare {sym} against sector peers")
        if "get_stock_financials_screener" not in ran:
            suggestions.append(f"Show {sym}'s 10Y Sales, PAT & Cash Flow")
        if stage_num in (1, 2) and "create_price_alert" not in ran:
            suggestions.append(f"Set a pullback or breakout alert for {sym}")
        if "generate_stock_dossier_pdf" not in ran:
            suggestions.append(f"Generate 6-page PDF dossier for {sym}")
    else:
        if ran & {"audit_portfolio_health", "get_portfolio_and_watchlist", "get_portfolio_tax_and_swaps"}:
            suggestions.append("Explain my biggest portfolio risks & tax savings simply")
            if "get_portfolio_tax_and_swaps" not in ran or has_risk_flags:
                suggestions.append("Show tax-loss harvesting & Fuzzy Swaps")
            if has_harvest or "get_portfolio_tax_and_swaps" in ran:
                suggestions.append("Compare top 3 suggested Fuzzy Swaps")
            if "get_events_and_earnings" not in ran:
                suggestions.append("Check 30D earnings & splits for my holdings")
            if "get_sector_radar" not in ran:
                suggestions.append("Which holdings sit in lagging sectors?")
        elif ran & {"get_sector_radar", "get_market_movers"}:
            suggestions.append("Summarize today's market regime in simple terms")
            if "run_quant_screener" not in ran:
                suggestions.append("Find top Quant Screener picks in leading sectors")
            if "get_smart_money_fii_dii" not in ran:
                suggestions.append("Show early FII buying opportunities")
        elif ran & {"get_smart_money_fii_dii", "run_quant_screener", "run_11_quant_screener", "run_nl_rule_scanner", "run_technical_scans", "get_confluence_story_and_setups"}:
            suggestions.append("Explain why these top picks qualified simply")
            suggestions.append("Run Reverse DCF on the top 3 picks")
            suggestions.append("Check VSA & Stage 2 status on the top pick")
        else:
            suggestions.extend([
                "Give me my morning portfolio & market briefing",
                "Show early FII buying opportunities",
                "Scan mid-caps with RSI below 35",
            ])

    u_low = (user_msg or "").lower()
    cleaned: List[str] = []
    seen = set()
    for s in suggestions:
        s_clean = s.strip()[:65]
        key = s_clean.lower()
        if s_clean and key not in seen and key not in u_low:
            seen.add(key)
            cleaned.append(s_clean)
        if len(cleaned) >= 4:
            break
    return cleaned


def _extract_dcf_widget(tools_used: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Extracts exact DCF slider inputs from get_dcf_valuation / get_full_dossier_context tool outputs."""
    for item in (tools_used or []):
        if not item.get("ok"):
            continue
        data = item.get("data")
        if not isinstance(data, dict):
            continue
        tri = data.get("tripartite_dcf") if isinstance(data.get("tripartite_dcf"), dict) else data
        si = tri.get("slider_inputs") if isinstance(tri, dict) else None
        if isinstance(si, dict) and float(si.get("shares_cr") or 0) > 0 and float(si.get("base_fair_value") or 0) > 0:
            out = dict(si)
            if not float(out.get("cmp") or 0):
                out["cmp"] = round(float(data.get("cmp") or data.get("current_price") or (data.get("price") or {}).get("cmp") or 0), 2)
            return out
    return None


def _extract_rev_dcf_widget(tools_used: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Extracts Reverse DCF Sandbox slider inputs from get_reverse_dcf / get_full_dossier_context outputs."""
    for item in (tools_used or []):
        if not item.get("ok"):
            continue
        data = item.get("data")
        if not isinstance(data, dict):
            continue
        src = data.get("reverse_dcf") if isinstance(data.get("reverse_dcf"), dict) else data
        scens = src.get("scenarios") if isinstance(src, dict) else None
        if not isinstance(scens, dict) or not scens.get("base"):
            continue
        cmp_val = float(src.get("cmp") or data.get("cmp") or data.get("current_price") or 0)
        eps_val = float(src.get("trailing_eps") or data.get("trailing_eps") or 0)
        if eps_val <= 0 and cmp_val > 0 and float(src.get("current_pe") or data.get("current_pe") or 0) > 0:
            eps_val = cmp_val / float(src.get("current_pe") or data.get("current_pe"))
        if cmp_val <= 0 or eps_val <= 0:
            continue
        clean_scens = {}
        for k in ("bear", "base", "bull"):
            sc = scens.get(k) or {}
            clean_scens[k] = {
                "growth_pct": round(float(sc.get("growth_pct") or 12.0), 1),
                "exit_pe": round(float(sc.get("exit_pe") or 25.0), 1),
                "cagr_pct": round(float(sc.get("cagr_pct") or 0.0), 2),
                "future_price": round(float(sc.get("future_price") or 0.0), 2),
            }
        sym = str(src.get("symbol") or data.get("symbol") or (item.get("args") or {}).get("symbol") or "").strip().upper().replace(".NS", "").replace(".BO", "")
        return {
            "symbol": sym,
            "cmp": round(cmp_val, 2),
            "trailing_eps": round(eps_val, 2),
            "current_pe": round(float(src.get("current_pe") or data.get("current_pe") or (cmp_val / eps_val)), 1),
            "historical_5y_growth_pct": round(float(src.get("historical_5y_growth_pct") or 0.0), 1),
            "implied_5y_growth_pct": round(float(src.get("implied_5y_growth_pct") or 0.0), 1),
            "cfo_pat_ratio_pct": round(float((src.get("cash_realization") or data.get("cash_realization") or {}).get("conversion_ratio_pct") or 0.0), 1),
            "scenarios": clean_scens,
        }
    return None


def _build_watchdog_chips(tools_used: List[Dict[str, Any]], active_symbol: Optional[str]) -> List[Dict[str, Any]]:
    """Deterministically builds up to 3 high-signal 1-click alert/watchdog chips from tool outputs."""
    chips: List[Dict[str, Any]] = []
    seen_keys = set()

    def _add_chip(key: str, label: str, kind: str, payload: Dict[str, Any]) -> None:
        if len(chips) >= 3 or key in seen_keys:
            return
        seen_keys.add(key)
        chips.append({"key": key, "label": label, "kind": kind, "payload": payload})

    def _clean_sym(val: Any) -> str:
        s = str(val or "").strip().upper().replace(".NS", "").replace(".BO", "")
        return s if s and len(s) <= 20 else ""

    for item in (tools_used or []):
        if not item.get("ok"):
            continue
        tname = str(item.get("tool") or "").strip()
        data = item.get("data")
        if not isinstance(data, dict):
            continue
        args = item.get("args") or {}
        sym = _clean_sym(data.get("symbol") or data.get("ticker") or args.get("symbol") or active_symbol)
        if not sym:
            continue

        # 1. DCF / Valuation Entry Pullback Alert
        cmp_val = float(data.get("cmp") or data.get("current_price") or (data.get("price") or {}).get("cmp") or 0)
        if not cmp_val and isinstance(data.get("chart_series"), list) and data["chart_series"]:
            cmp_val = float((data["chart_series"][-1] or {}).get("close") or 0)
        iv_val = float(
            data.get("intrinsic_value")
            or (data.get("tripartite_dcf") or {}).get("base_fair_value")
            or (data.get("dcf") or {}).get("intrinsic_value")
            or 0
        )
        if iv_val > 0 and cmp_val > iv_val * 1.02:
            target_iv = round(iv_val, 2)
            _add_chip(
                f"price:{sym}:iv:{int(round(target_iv))}",
                f"🔔 Alert if {sym} ≤ ₹{target_iv:,.0f} (DCF Value)",
                "price_alert",
                {"symbol": sym, "condition_type": "PRICE", "operator": "<=", "value": target_iv},
            )

        # 2. Key Technical Support / Reclaim Alert (EMA20 / EMA50 / Support / EMA200)
        ma_block = data.get("latest_emas") or data.get("moving_averages") or data.get("technicals") or data
        sup_block = data.get("trendlines_and_breaks") or {}
        ema20 = float((ma_block.get("ema_20") or ma_block.get("sma_20") or ma_block.get("sma20") or 0) if isinstance(ma_block, dict) else 0)
        ema50 = float((ma_block.get("ema_50") or ma_block.get("sma_50") or ma_block.get("sma50") or 0) if isinstance(ma_block, dict) else 0)
        ema200 = float((ma_block.get("ema_200") or ma_block.get("sma_200") or ma_block.get("sma200") or 0) if isinstance(ma_block, dict) else 0)
        sup_lvl = float(sup_block.get("current_support") or 0) if isinstance(sup_block, dict) else 0

        if ema50 > 0 and cmp_val > ema50 * 1.015:
            lvl = round(ema50, 2)
            _add_chip(
                f"price:{sym}:ema50:{int(round(lvl))}",
                f"🔔 Alert at 50-EMA (₹{lvl:,.0f})",
                "price_alert",
                {"symbol": sym, "condition_type": "PRICE", "operator": "<=", "value": lvl},
            )
        elif sup_lvl > 0 and cmp_val > sup_lvl * 1.015:
            lvl = round(sup_lvl, 2)
            _add_chip(
                f"price:{sym}:sup:{int(round(lvl))}",
                f"🔔 Alert at Support (₹{lvl:,.0f})",
                "price_alert",
                {"symbol": sym, "condition_type": "PRICE", "operator": "<=", "value": lvl},
            )
        elif ema200 > 0 and cmp_val > ema200 * 1.015:
            lvl = round(ema200, 2)
            _add_chip(
                f"price:{sym}:ema200:{int(round(lvl))}",
                f"🔔 Alert at 200-EMA (₹{lvl:,.0f})",
                "price_alert",
                {"symbol": sym, "condition_type": "PRICE", "operator": "<=", "value": lvl},
            )

        if cmp_val > 0 and ema20 > 0 and cmp_val < ema20 * 0.99:
            lvl = round(ema20, 2)
            _add_chip(
                f"price:{sym}:reclaim20:{int(round(lvl))}",
                f"🔔 Alert if {sym} ≥ ₹{lvl:,.0f} (Reclaims 20-EMA)",
                "price_alert",
                {"symbol": sym, "condition_type": "PRICE", "operator": ">=", "value": lvl},
            )
        elif cmp_val > 0 and ema50 > 0 and cmp_val < ema50 * 0.99:
            lvl = round(ema50, 2)
            _add_chip(
                f"price:{sym}:reclaim50:{int(round(lvl))}",
                f"🔔 Alert if {sym} ≥ ₹{lvl:,.0f} (Reclaims 50-EMA)",
                "price_alert",
                {"symbol": sym, "condition_type": "PRICE", "operator": ">=", "value": lvl},
            )

        # 3. Smart-Money / VSA Accumulation Watchdog
        if tname in ("get_smart_money_fii_dii", "get_smart_money_and_divergence", "get_vsa_and_delivery_audit", "get_full_dossier_context"):
            _add_chip(
                f"wd:{sym}:accum",
                f"🔔 Watch {sym}: FII + VSA Accumulation",
                "smart_watchdog",
                {
                    "name": f"{sym} FII + VSA Accumulation",
                    "scope": "CUSTOM",
                    "symbols": [sym],
                    "conditions": {"vsa_signal": "ACCUMULATION", "fii_delta_qoq_min": 0.1},
                    "cooldown_hours": 24,
                    "notify_whatsapp": True,
                },
            )

        # 4. Stage 2 + Margin of Safety Watchdog
        if tname in ("get_11_screener_status", "get_confluence_story_and_setups", "get_stock_profile_summary", "get_dcf_valuation"):
            _add_chip(
                f"wd:{sym}:stage2_mos",
                f"🔔 Watch {sym}: Stage 2 + 15% MoS",
                "smart_watchdog",
                {
                    "name": f"{sym} Stage 2 + 15% MoS",
                    "scope": "CUSTOM",
                    "symbols": [sym],
                    "conditions": {"stage": 2, "mos_pct_min": 15},
                    "cooldown_hours": 24,
                    "notify_whatsapp": True,
                },
            )

    return chips[:3]


def _extract_and_clean_followups(
    reply_text: str,
    tools_used: List[Dict[str, Any]],
    user_msg: str,
    active_symbol: Optional[str],
) -> Tuple[str, List[str]]:
    """Strips <!--FOLLOWUPS:[...]--> from reply and falls back to deterministic suggestions."""
    text = str(reply_text or "")
    parsed_list: List[str] = []
    match = re.search(r"<!(?:--|—|–)\s*FOLLOW(?:UPS)?\s*:\s*(\[.*?\])\s*(?:--|—|–)>", text, flags=re.DOTALL | re.IGNORECASE)
    if match:
        try:
            raw_items = json.loads(match.group(1))
            if isinstance(raw_items, list):
                u_low = (user_msg or "").lower()
                for item in raw_items:
                    s = str(item or "").strip()
                    if s and s.lower() not in u_low and len(s) <= 80:
                        parsed_list.append(s)
        except Exception:
            pass
    # Always strip any FOLLOW / FOLLOWUPS comment (even malformed or em-dash variants)
    clean_text = re.sub(r"<!(?:--|—|–)\s*FOLLOW(?:UPS)?\s*:.*?(?:(?:--|—|–)>|$)", "", text, flags=re.DOTALL | re.IGNORECASE).strip()

    if len(parsed_list) >= 2:
        return clean_text, parsed_list[:4]
    return clean_text, _build_fallback_followups(tools_used, user_msg, active_symbol)


def _python_type_to_gemini(ann: Any) -> str:
    if ann is int:
        return "INTEGER"
    if ann is float:
        return "NUMBER"
    if ann is bool:
        return "BOOLEAN"
    return "STRING"


_DECLS_CACHE: Optional[List[Dict[str, Any]]] = None
_TOOL_RESULT_CACHE: Dict[Tuple[str, int, str], Tuple[float, Any]] = {}
_TOOL_CACHE_LOCK = threading.Lock()
_TOOL_CACHE_TTL_SEC = 90.0

_READONLY_CACHEABLE_TOOLS = {
    "get_dcf_valuation",
    "get_reverse_dcf",
    "run_quant_screener",
    "get_stock_profile_summary",
    "get_11_screener_status",
    "get_portfolio_and_watchlist",
    "get_full_dossier_context",
    "get_vsa_and_delivery_audit",
    "audit_portfolio_health",
    "get_alerts_summary",
    "run_rule_scan",
    "compare_stocks_battleground",
    "get_ipo_tracker",
    "get_smart_money_and_divergence",
    "run_technical_scans",
    "get_market_movers",
    "get_sector_radar",
    "get_smart_money_fii_dii",
    "run_11_quant_screener",
    "get_stock_financials_screener",
    "get_events_and_earnings",
    "get_stock_catalysts_and_news",
    "get_portfolio_tax_and_swaps",
    "get_returns_and_drawdown",
    "get_confluence_story_and_setups",
    "get_external_screener_screens",
    "check_trade_psychology",
    "run_nl_rule_scanner",
    "get_saved_custom_screens",
    "simulate_portfolio_whatif",
    "get_smc_and_price_chart",
}

_CORE_TOOLS = {
    "get_stock_profile_summary",
    "get_dcf_valuation",
    "get_reverse_dcf",
    "get_full_dossier_context",
    "get_portfolio_and_watchlist",
    "run_quant_screener",
}

_PRUNE_KEYWORD_GROUPS: List[Tuple[Tuple[str, ...], Tuple[str, ...]]] = [
    (("dcf", "intrinsic", "wacc", "fair value", "sensitivity", "reverse dcf", "valuation", "cagr", "cfo/pat"),
     ("get_dcf_valuation", "get_reverse_dcf", "get_stock_profile_summary", "get_full_dossier_context")),
    (("smc", "chart", "order block", "fvg", "bos", "choch", "breakout", "pitchfork", "ema", "sma", "support", "resistance"),
     ("get_smc_and_price_chart", "get_11_screener_status", "get_vsa_and_delivery_audit", "run_technical_scans")),
    (("battleground", "compare", "peer", "rival", "vs"),
     ("compare_stocks_battleground", "get_dcf_valuation", "get_reverse_dcf", "get_returns_and_drawdown")),
    (("concall", "ppt", "presentation", "filing", "transcript", "pdf", "results", "guidance", "capex"),
     ("analyze_company_filing", "generate_stock_dossier_pdf", "get_stock_financials_screener")),
    (("screener", "vcp", "stage", "pocket pivot", "canslim", "confluence", "scan", "rsi", "oversold", "52w"),
     ("get_11_screener_status", "run_11_quant_screener", "run_quant_screener", "run_rule_scan", "run_nl_rule_scanner", "run_technical_scans", "get_confluence_story_and_setups", "get_saved_custom_screens", "get_external_screener_screens")),
    (("fii", "dii", "smart money", "vsa", "delivery", "bulk", "divergence", "accumulation"),
     ("get_smart_money_fii_dii", "get_smart_money_and_divergence", "get_vsa_and_delivery_audit")),
    (("portfolio", "holding", "watchlist", "tax", "stcg", "ltcg", "swap", "what-if", "whatif", "rebalance", "rotate", "health"),
     ("get_portfolio_and_watchlist", "audit_portfolio_health", "get_portfolio_tax_and_swaps", "simulate_portfolio_whatif", "add_to_watchlist", "remove_from_watchlist")),
    (("alert", "watchdog", "whatsapp", "digest"),
     ("get_alerts_summary", "create_price_alert", "delete_price_alert", "create_smart_watchdog", "manage_smart_watchdogs", "trigger_whatsapp_digest")),
    (("news", "catalyst", "event", "earning", "dividend", "split", "buyback", "ipo", "sector", "mover", "market", "psychology", "tradepsych", "drawdown"),
     ("get_stock_catalysts_and_news", "get_events_and_earnings", "get_ipo_tracker", "get_sector_radar", "get_market_movers", "check_trade_psychology", "get_returns_and_drawdown")),
    (("financial", "balance sheet", "cash flow", "quarterly", "p&l", "ratios", "roce", "debt"),
     ("get_stock_financials_screener", "get_stock_profile_summary", "get_full_dossier_context")),
]


def build_tool_registry() -> Tuple[Dict[str, Callable[..., Any]], List[Dict[str, Any]]]:
    """Builds the callable map and cached Gemini functionDeclarations for all ApexQuant tools."""
    global _DECLS_CACHE
    callables: Dict[str, Callable[..., Any]] = {}
    for name in COPILOT_TOOL_NAMES:
        fn = getattr(mcp_srv, name, None)
        if callable(fn):
            callables[name] = fn

    if _DECLS_CACHE is not None and len(_DECLS_CACHE) == len(callables):
        return callables, _DECLS_CACHE

    declarations: List[Dict[str, Any]] = []
    for name, fn in callables.items():
        sig = inspect.signature(fn)
        props: Dict[str, Any] = {}
        required: List[str] = []

        for param_name, param in sig.parameters.items():
            schema: Dict[str, Any] = {
                "type": _python_type_to_gemini(param.annotation),
                "description": f"Parameter {param_name}",
            }
            if param.default is inspect.Parameter.empty:
                required.append(param_name)
            else:
                schema["description"] = f"Parameter {param_name} (default: {param.default!r})"
            props[param_name] = schema

        doc = inspect.getdoc(fn) or f"Executes ApexQuant tool {name}."
        doc_clean = re.sub(r"\s+", " ", doc).strip()[:500]

        decl: Dict[str, Any] = {
            "name": name,
            "description": doc_clean,
            "parameters": {
                "type": "OBJECT",
                "properties": props,
            },
        }
        if required:
            decl["parameters"]["required"] = required
        declarations.append(decl)

    _DECLS_CACHE = declarations
    return callables, declarations


def _prune_declarations(user_msg: str, declarations: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Filters tool declarations to relevant candidates for faster Gemini tool selection."""
    words = [w for w in re.split(r"\s+", (user_msg or "").strip()) if w]
    if len(words) < 4:
        return declarations

    low = user_msg.lower()
    allowed = set(_CORE_TOOLS)
    matched_any = False
    for decl in declarations:
        if decl["name"] in low:
            allowed.add(decl["name"])
            matched_any = True

    for kws, tools in _PRUNE_KEYWORD_GROUPS:
        if any(kw in low for kw in kws):
            allowed.update(tools)
            matched_any = True

    if not matched_any:
        return declarations

    pruned = [d for d in declarations if d["name"] in allowed]
    return pruned if len(pruned) >= 6 else declarations


def _parse_call_args(fn: Callable[..., Any], args_src: str) -> Optional[Dict[str, Any]]:
    """Safely parses literal positional/keyword arguments for a direct fast-path tool call."""
    try:
        node = ast.parse(f"_f({args_src})", mode="eval").body
        if not isinstance(node, ast.Call):
            return None
        pos_vals = [ast.literal_eval(a) for a in node.args]
        kw_vals = {kw.arg: ast.literal_eval(kw.value) for kw in node.keywords if kw.arg}
        if any(kw.arg is None for kw in node.keywords):
            return None
        sig = inspect.signature(fn)
        bound = sig.bind(*pos_vals, **kw_vals)
        return dict(bound.arguments)
    except Exception:
        return None


_CHAINED_HINT_RE = re.compile(
    r"\b(?:top\s+\d+|top\s+peer|peers|each|overlapping|contenders|winners|suggested|swap_recommendations|ask\s+me\s+which|largest\s+overvalued|my\s+top\s+\d+)\b",
    re.I,
)


def _extract_debate_symbol(user_msg: str, active_symbol: Optional[str]) -> Optional[str]:
    m = re.search(r"\b(?:for|on|of)\s+([A-Z][A-Z0-9&-]{1,18})\b", user_msg)
    if m:
        return m.group(1).strip()
    stop = {"RUN", "BULL", "BEAR", "VS", "IC", "FOR", "AND", "THE", "FULL", "DEBATE", "VSA", "DCF", "CFO", "PAT", "ROE", "PE", "MA"}
    for tok in re.findall(r"\b[A-Z][A-Z0-9&-]{1,18}\b", user_msg):
        if tok not in stop:
            return tok
    if active_symbol and active_symbol.strip():
        return active_symbol.strip().upper().replace(".NS", "").replace(".BO", "")
    return None


_STRESSTEST_RE = re.compile(
    r"(?:/stresstest\b|pre[- ]?trade\s+stress[- ]?test|\b(?:putting|invest(?:ing)?|allocat(?:e|ing)|deploy(?:ing)?|buy(?:ing)?)\s+(?:₹|rs\.?|inr)?\s*[\d,.]+\s*(?:k|l|lakh|lakhs|lac|cr|crore)?\s+(?:in|into|of)\b)",
    re.I,
)
_AMOUNT_RE = re.compile(
    r"(?:₹|rs\.?|inr)?\s*([\d,]+(?:\.\d+)?)\s*(k|lakh|lakhs|lac|l|cr|crore)?\b",
    re.I,
)


def _extract_stresstest_spec(user_msg: str, active_symbol: Optional[str]) -> Optional[Tuple[str, float]]:
    """Extracts (symbol, amount_inr) for /stresstest or natural-language pre-trade allocation prompts."""
    if not user_msg or not _STRESSTEST_RE.search(user_msg):
        return None
    sym = _extract_debate_symbol(user_msg, active_symbol)
    if not sym:
        return None
    amt_inr = 100000.0
    for m in _AMOUNT_RE.finditer(user_msg):
        raw_num = m.group(1).replace(",", "")
        unit = (m.group(2) or "").lower()
        try:
            val = float(raw_num)
        except Exception:
            continue
        if val <= 0:
            continue
        if unit in ("l", "lakh", "lakhs", "lac"):
            amt_inr = val * 100000.0
            break
        elif unit in ("cr", "crore"):
            amt_inr = val * 10000000.0
            break
        elif unit == "k":
            amt_inr = val * 1000.0
            break
        elif val >= 1000:
            amt_inr = val
            break
    return sym, round(amt_inr, 2)


def _extract_fastpath_calls(
    user_msg: str,
    callables: Dict[str, Callable[..., Any]],
    active_symbol: Optional[str] = None,
) -> Optional[List[Dict[str, Any]]]:
    """Extracts deterministic tool calls from explicit template/slash prompts, /debate, or /stresstest to skip Step-1 LLM."""
    if not user_msg:
        return None

    low = user_msg.lower()
    st_spec = _extract_stresstest_spec(user_msg, active_symbol)
    if st_spec:
        sym, amt_inr = st_spec
        st_specs = [
            ("check_trade_psychology", {"symbol": sym, "action": "BUY", "horizon": "swing"}),
            ("audit_portfolio_health", {}),
            ("simulate_portfolio_whatif", {"trades": [{"action": "BUY", "symbol": sym, "amount": amt_inr}], "fresh_cash": amt_inr}),
            ("get_smc_and_price_chart", {"symbol": sym, "period": "1y", "interval": "1d"}),
        ]
        calls = [{"name": n, "args": a} for n, a in st_specs if n in callables]
        if calls:
            return calls

    if "/debate" in low or re.search(r"\bbull\s+vs\.?\s+bear\b", low):
        sym = _extract_debate_symbol(user_msg, active_symbol)
        if sym:
            debate_specs = [
                ("get_full_dossier_context", {"symbol": sym}),
                ("get_vsa_and_delivery_audit", {"symbol": sym}),
                ("get_returns_and_drawdown", {"symbol": sym, "period": "5y"}),
                ("get_stock_catalysts_and_news", {"symbol": sym}),
                ("run_rule_scan", {"symbol": sym}),
            ]
            calls = [{"name": n, "args": a} for n, a in debate_specs if n in callables]
            if calls:
                return calls

    fastpath_allowed = _READONLY_CACHEABLE_TOOLS | {"analyze_company_filing"}
    tool_names = sorted(callables.keys(), key=len, reverse=True)
    name_pat = "|".join(re.escape(n) for n in tool_names)

    # Match either explicit tool_name(...) or bare tool_name in template prompts
    matches = list(re.finditer(rf"\b({name_pat})(?:\s*\(([^()]*)\))?", user_msg))
    if not matches:
        return None

    has_bare_tool = any(m.group(2) is None for m in matches)
    if has_bare_tool and _CHAINED_HINT_RE.search(user_msg):
        return None

    inferred_sym = _extract_debate_symbol(user_msg, active_symbol)
    parsed_calls: List[Dict[str, Any]] = []
    seen_calls = set()

    for m in matches:
        t_name = m.group(1)
        args_src = m.group(2)
        if t_name not in fastpath_allowed:
            return None
        fn = callables.get(t_name)
        if not fn:
            return None

        if args_src is not None:
            args_dict = _parse_call_args(fn, args_src.strip())
            if args_dict is None:
                return None
        else:
            # Bare tool name without parens: safe if 0 required params, or only required param is 'symbol' and we have inferred_sym
            sig = inspect.signature(fn)
            req_params = [p.name for p in sig.parameters.values() if p.default is inspect.Parameter.empty]
            if not req_params:
                args_dict = {}
            elif req_params == ["symbol"] and inferred_sym:
                args_dict = {"symbol": inferred_sym}
            else:
                return None

        sig_key = (t_name, json.dumps(args_dict, sort_keys=True, default=str))
        if sig_key not in seen_calls:
            seen_calls.add(sig_key)
            parsed_calls.append({"name": t_name, "args": args_dict})

    return parsed_calls or None


def _call_tool_with_cache(fn: Callable[..., Any], t_name: str, t_args: Dict[str, Any]) -> Tuple[Any, bool]:
    """Executes a tool with a short 90s TTL cache for read-only deterministic tools."""
    use_cache = (t_name in _READONLY_CACHEABLE_TOOLS) and not bool(t_args.get("live_refresh"))
    cache_key: Optional[Tuple[str, int, str]] = None
    if use_cache:
        try:
            cache_key = (t_name, id(fn), json.dumps(t_args, sort_keys=True, default=str))
            now = time.time()
            with _TOOL_CACHE_LOCK:
                hit = _TOOL_RESULT_CACHE.get(cache_key)
                if hit and (now - hit[0]) < _TOOL_CACHE_TTL_SEC:
                    return hit[1], not (isinstance(hit[1], dict) and "error" in hit[1])
        except Exception:
            cache_key = None

    try:
        tool_out = fn(**t_args)
        ok = not (isinstance(tool_out, dict) and "error" in tool_out)
        if use_cache and cache_key is not None and ok:
            with _TOOL_CACHE_LOCK:
                if len(_TOOL_RESULT_CACHE) >= 128:
                    oldest_k = min(_TOOL_RESULT_CACHE, key=lambda k: _TOOL_RESULT_CACHE[k][0])
                    _TOOL_RESULT_CACHE.pop(oldest_k, None)
                _TOOL_RESULT_CACHE[cache_key] = (time.time(), tool_out)
        return tool_out, ok
    except Exception as e:
        return {"error": f"Tool '{t_name}' failed: {e}"}, False


def _execute_tool_calls(
    fn_calls: List[Dict[str, Any]],
    callables: Dict[str, Callable[..., Any]],
    step: int,
    emit_fn: Callable[[Dict[str, Any]], None],
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Executes one or more tool calls (in parallel when >1) and returns (tools_used_items, fn_response_parts)."""
    def _run_one(fc: Dict[str, Any]) -> Tuple[str, Dict[str, Any], Any, bool]:
        t_name = fc.get("name", "")
        t_args = fc.get("args") or {}
        emit_fn({"type": "tool_start", "tool": t_name, "args": t_args, "step": step})
        fn = callables.get(t_name)
        if not fn:
            tool_out, ok = {"error": f"Unknown tool '{t_name}'"}, False
        else:
            tool_out, ok = _call_tool_with_cache(fn, t_name, t_args)
        emit_fn({"type": "tool_done", "tool": t_name, "args": t_args, "ok": ok, "step": step})
        return t_name, t_args, tool_out, ok

    if len(fn_calls) <= 1:
        results = [_run_one(fc) for fc in fn_calls]
    else:
        with ThreadPoolExecutor(max_workers=min(4, len(fn_calls))) as pool:
            results = list(pool.map(_run_one, fn_calls))

    used_items: List[Dict[str, Any]] = []
    resp_parts: List[Dict[str, Any]] = []
    for t_name, t_args, tool_out, ok in results:
        compact = _compact_tool_payload(tool_out)
        used_items.append({"tool": t_name, "args": t_args, "ok": ok, "data": compact})
        resp_parts.append({"functionResponse": {"name": t_name, "response": {"result": compact}}})
    return used_items, resp_parts


def _compact_tool_payload(res: Any, max_chars: int = 24000) -> Any:
    """Keeps tool payloads within safe Gemini context size while preserving JSON structure."""
    try:
        raw = json.dumps(res, default=str)
        if len(raw) <= max_chars:
            return res
        return {
            "_truncated": True,
            "_original_chars": len(raw),
            "preview_json": raw[:max_chars],
        }
    except Exception:
        return {"result": str(res)[:max_chars]}


_THINKING_JUDGMENT_RE = re.compile(
    r"\b(?:debate|bull\s+vs\.?\s+bear|battleground|compare|versus|vs\.?|should\s+i|buy\s+or\s+(?:sell|wait|hold)|"
    r"why\b|risks?\b|trade[- ]?off|value\s+trap|justify|rotate|rebalance|what[- ]?if|strategy|allocation|"
    r"thesis|concall|transcript|filing|contradict|stress[- ]?test|verdict)\b",
    re.I,
)


def _resolve_thinking_settings(
    thinking_mode: str,
    user_msg: str,
    tools_used: List[Dict[str, Any]],
    is_synthesis: bool,
) -> Tuple[int, Optional[str], int, str]:
    """
    Maps UI thinking_mode ('fast'|'auto'|'expert'|'heavy') to (thinking_budget, model, timeout, label).
    Step-1 tool selection always uses thinking_budget=0 for instant routing.
    """
    mode = (thinking_mode or "fast").strip().lower()
    if mode not in ("fast", "auto", "medium", "expert", "heavy"):
        mode = "fast"

    if not is_synthesis:
        return 0, "gemini-3.5-flash-lite", 35, "⚡ Fast"

    if mode == "fast":
        return 0, "gemini-3.5-flash-lite", 35, "⚡ Fast"
    if mode == "medium":
        return 3072, "gemini-4-hydrogen", 45, "⚖️ Medium (3072t)"
    if mode == "expert":
        return 4096, "gemini-3.8-flash", 65, "🎯 Expert (4096t)"
    if mode == "heavy":
        env_heavy = os.environ.get("GEMINI_HEAVY_MODEL")
        env_fast = os.environ.get("GEMINI_FAST_MODEL")
        heavy_model = env_heavy if (env_heavy and env_heavy != env_fast) else "gemini-4-hydrogen"
        return 8192, heavy_model, 90, "🔥 Heavy (8192t)"

    # Smart Auto Router
    used_names = {str(u.get("tool") or "") for u in tools_used}
    if "analyze_company_filing" in used_names or _THINKING_JUDGMENT_RE.search(user_msg or ""):
        return 2048, "gemini-3.6-flash", 50, "✨ Auto (2048t)"
    if len(tools_used) >= 2:
        return 1024, "gemini-3.6-flash", 45, "✨ Auto (1024t)"
    return 0, "gemini-3.5-flash-lite", 35, "✨ Auto (Fast)"


_MODEL_KEY_COOLDOWN: Dict[Tuple[str, str], float] = _SHARED_MODEL_KEY_COOLDOWN
_MODEL_RR_INDEX: Dict[str, int] = _SHARED_MODEL_RR_INDEX


def _call_gemini_with_tools(
    contents: List[Dict[str, Any]],
    declarations: List[Dict[str, Any]],
    model: Optional[str] = None,
    timeout: int = 35,
    thinking_budget: int = 0,
    on_delta: Optional[Callable[[str], None]] = None,
) -> Dict[str, Any]:
    """Calls Gemini generateContent with tool declarations via shared call_gemini_smart router."""
    primary_model = model or os.environ.get("GEMINI_FAST_MODEL") or os.environ.get("GEMINI_HEAVY_MODEL") or "gemini-2.5-flash"
    env_fallbacks = [
        m.strip() for m in os.environ.get("GEMINI_FALLBACK_MODELS", "").split(",") if m and m.strip()
    ]
    raw_candidates = [
        primary_model,
        *env_fallbacks,
        "gemini-3.5-flash-lite",
        "gemini-3.1-flash-lite",
        "gemini-3.6-flash",
        "gemini-3.8-flash",
        "gemini-4-hydrogen",
        "gemini-2.5-flash-lite",
        "gemini-flash-latest",
        "gemini-2.5-flash",
    ]
    fallback_models = []
    for m in raw_candidates:
        if m and m not in fallback_models:
            fallback_models.append(m)

    payload: Dict[str, Any] = {
        "systemInstruction": {"parts": [{"text": SYSTEM_PROMPT}]},
        "contents": contents,
        "generationConfig": {
            "temperature": 0.15,
            "thinkingConfig": {"thinkingBudget": int(thinking_budget)},
        },
    }
    if declarations:
        payload["tools"] = [{"functionDeclarations": declarations}]
        payload["toolConfig"] = {"functionCallingConfig": {"mode": "AUTO"}}

    keys = _get_gemini_keys_pool()
    if not keys:
        raise RuntimeError("No Gemini API keys configured on server.")

    if on_delta is not None:
        res_json, _used, last_err = call_gemini_smart_stream(
            payload=payload,
            on_delta=on_delta,
            tier="auto",
            primary_model=primary_model,
            fallback_models=fallback_models,
            thinking_budget=int(thinking_budget),
            timeout=float(timeout),
            cooldown_store=_MODEL_KEY_COOLDOWN,
            rr_store=_MODEL_RR_INDEX,
            key_selector=_select_gemini_key,
            keys_pool=keys,
        )
    else:
        res_json, _used, last_err = call_gemini_smart(
            payload=payload,
            tier="auto",
            primary_model=primary_model,
            fallback_models=fallback_models,
            thinking_budget=int(thinking_budget),
            timeout=float(timeout),
            cooldown_store=_MODEL_KEY_COOLDOWN,
            rr_store=_MODEL_RR_INDEX,
            key_selector=_select_gemini_key,
            keys_pool=keys,
        )
    if res_json is not None:
        return res_json
    raise RuntimeError(f"Gemini Copilot request failed: {last_err}")


def run_copilot_chat(
    message: str,
    history: Optional[List[Dict[str, str]]] = None,
    active_symbol: Optional[str] = None,
    max_steps: int = 6,
    on_event: Optional[Callable[[Dict[str, Any]], None]] = None,
    thinking_mode: str = "fast",
) -> Dict[str, Any]:
    """
    Runs a grounded multi-step Gemini Function Calling loop against ApexQuant's 35 tools.
    Returns:
      {
        "status": "success" | "error",
        "reply": str,
        "tools_used": [{"tool": str, "args": dict, "ok": bool, "data": any}],
        "followups": [str],
        "steps": int
      }
    """
    def _emit(ev: Dict[str, Any]) -> None:
        if on_event:
            try:
                on_event(ev)
            except Exception:
                pass

    user_msg = (message or "").strip()
    if not user_msg:
        return {"status": "error", "reply": "Please enter a question or select a workflow template.", "tools_used": [], "steps": 0}

    callables, declarations = build_tool_registry()
    contents: List[Dict[str, Any]] = []

    for h in (history or [])[-8:]:
        role = "model" if h.get("role") in ("assistant", "model") else "user"
        txt = str(h.get("content") or h.get("text") or "").strip()
        if txt:
            contents.append({"role": role, "parts": [{"text": txt}]})

    if active_symbol and active_symbol.strip():
        user_msg_with_ctx = (
            f"[Active UI Stock Context: {active_symbol.strip().upper()} — use this symbol only if the user's request refers to 'this stock' or omits a symbol when one is required]\n"
            f"{user_msg}"
        )
    else:
        user_msg_with_ctx = user_msg

    contents.append({"role": "user", "parts": [{"text": user_msg_with_ctx}]})
    tools_used: List[Dict[str, Any]] = []
    scoped_decls = _prune_declarations(user_msg, declarations)

    # Fast-Path: if explicit template/slash tool calls have full literal args, run them immediately and skip Step-1 LLM.
    # Pass results directly as grounded JSON context (avoids synthetic functionCall turns that require thought_signature).
    fast_calls = _extract_fastpath_calls(user_msg, callables, active_symbol=active_symbol)
    if fast_calls:
        _emit({"type": "status", "message": "Running explicit ApexQuant tools...", "step": 1})
        used_items, _ = _execute_tool_calls(fast_calls, callables, 1, _emit)
        tools_used.extend(used_items)
        prefetched_blocks = [
            f"Tool `{u['tool']}` (args={json.dumps(u['args'], default=str)}):\n{json.dumps(u['data'], default=str)}"
            for u in used_items
        ]
        st_hint = ""
        st_spec_ctx = _extract_stresstest_spec(user_msg, active_symbol)
        if st_spec_ctx:
            st_sym, st_amt = st_spec_ctx
            st_cmp = 0.0
            for u in used_items:
                d = u.get("data")
                if not isinstance(d, dict):
                    continue
                st_cmp = float(d.get("cmp") or d.get("current_price") or (d.get("price") or {}).get("cmp") or 0)
                if not st_cmp and isinstance(d.get("chart_series"), list) and d["chart_series"]:
                    st_cmp = float((d["chart_series"][-1] or {}).get("close") or 0)
                if st_cmp > 0:
                    break
            shares_note = (
                f" (≈ {int(round(st_amt / st_cmp)):,} new shares at CMP ₹{st_cmp:,.2f})"
                if st_cmp > 0
                else ""
            )
            st_hint = (
                f"\n\nFormat as a Pre-Trade Stress Test Memo for {st_sym} (Proposed Fresh Allocation: ₹{st_amt:,.0f}{shares_note}) with:\n"
                "1. 🛡️ Verdict (BUY NOW / STAGGER ENTRY / WAIT) & Proposed Allocation\n"
                "2. 📊 Portfolio & Sector Impact (if portfolio is inactive/empty, note it clearly and skip concentration claims)\n"
                "3. 📈 Technical Extension & Key Support Levels (20-EMA, 50-EMA, 200-EMA, Support)\n"
                "4. 🧠 Psychology & Risk Guardrails\n"
                "5. 🎯 Suggested Staggered Entry Plan (Starter tranche now vs. confirmation/pullback tranche + stop-loss)\n"
                "STRICT MATH RULES:\n"
                "- Use ONLY the exact proposed share count computed above (never invent share counts).\n"
                "- For any new BUY entry, stop_loss MUST be strictly BELOW entry_price and CMP (never recommend a stop-loss above entry price)."
            )
        contents[-1]["parts"].append({
            "text": (
                "[Pre-fetched ApexQuant Tool Results — already executed deterministically. "
                "Synthesize the grounded response directly from these results without calling tools again:]"
                + st_hint
                + "\n\n"
                + "\n\n".join(prefetched_blocks)
            )
        })
        scoped_decls = []

    norm_mode = (thinking_mode or "fast").strip().lower()
    if norm_mode not in ("fast", "auto", "medium", "expert", "heavy"):
        norm_mode = "fast"

    for step in range(1, max_steps + 1):
        is_synth = bool(fast_calls) or (step > 1 and len(tools_used) > 0)
        t_budget, t_model, t_timeout, t_label = _resolve_thinking_settings(norm_mode, user_msg, tools_used, is_synth)
        _emit({
            "type": "status",
            "message": "Selecting ApexQuant tools..." if (step == 1 and not fast_calls) else (
                f"Synthesizing ({t_label})..." if t_budget > 0 else "Synthesizing grounded response..."
            ),
            "step": step,
        })
        gem_kwargs: Dict[str, Any] = {"model": t_model, "timeout": t_timeout}
        if t_budget > 0:
            gem_kwargs["thinking_budget"] = t_budget
        # Run atomic non-streaming synthesis so tables, ₹ currency symbols, and charts render completely without mid-stream truncation.
        resp_json = _call_gemini_with_tools(contents, scoped_decls, **gem_kwargs)
        actual_model = str(resp_json.get("_model_used") or "").strip() if isinstance(resp_json, dict) else ""
        full_label = f"{t_label} · {actual_model}" if actual_model else t_label
        candidates = resp_json.get("candidates") or []
        if not candidates:
            return {
                "status": "error",
                "reply": "Gemini returned an empty response. Please try again.",
                "tools_used": tools_used,
                "steps": step,
                "thinking_mode": norm_mode,
                "thinking_label": full_label,
                "model_used": actual_model,
            }

        model_content = candidates[0].get("content") or {}
        parts = model_content.get("parts") or []
        contents.append({"role": "model", "parts": parts})

        fn_calls = [p["functionCall"] for p in parts if isinstance(p, dict) and "functionCall" in p]
        if not fn_calls:
            text_parts = [p.get("text", "") for p in parts if isinstance(p, dict) and "text" in p]
            raw_text = "\n".join(t for t in text_parts if t).strip()
            clean_reply, followups = _extract_and_clean_followups(raw_text, tools_used, user_msg, active_symbol)
            watchdog_chips = _build_watchdog_chips(tools_used, active_symbol)
            dcf_widget = _extract_dcf_widget(tools_used)
            rev_dcf_widget = _extract_rev_dcf_widget(tools_used)
            groundedness = verify_reply_groundedness(clean_reply, tools_used)
            return {
                "status": "success",
                "reply": clean_reply or "Completed.",
                "tools_used": tools_used,
                "followups": followups,
                "watchdog_chips": watchdog_chips,
                "dcf_widget": dcf_widget,
                "rev_dcf_widget": rev_dcf_widget,
                "groundedness": groundedness,
                "steps": step,
                "thinking_mode": norm_mode,
                "thinking_label": full_label,
                "model_used": actual_model,
            }

        used_items, fn_response_parts = _execute_tool_calls(fn_calls, callables, step, _emit)
        tools_used.extend(used_items)
        contents.append({"role": "user", "parts": fn_response_parts})

    if any(u.get("ok") for u in tools_used):
        try:
            t_budget, t_model, t_timeout, t_label = _resolve_thinking_settings(norm_mode, user_msg, tools_used, True)
            _emit({"type": "status", "message": f"Synthesizing ({t_label})...", "step": max_steps})
            synth_contents = list(contents) + [{
                "role": "user",
                "parts": [{"text": "Stop calling tools and synthesize a complete, grounded response directly from the successful tool results collected above."}],
            }]
            gem_kwargs: Dict[str, Any] = {"model": t_model, "timeout": t_timeout}
            if t_budget > 0:
                gem_kwargs["thinking_budget"] = t_budget
            resp_json = _call_gemini_with_tools(synth_contents, [], **gem_kwargs)
            actual_model = str(resp_json.get("_model_used") or "").strip() if isinstance(resp_json, dict) else ""
            full_label = f"{t_label} · {actual_model}" if actual_model else t_label
            cands = (resp_json.get("candidates") or []) if isinstance(resp_json, dict) else []
            if cands:
                s_parts = (cands[0].get("content") or {}).get("parts") or []
                raw_text = "\n".join(p.get("text", "") for p in s_parts if isinstance(p, dict) and p.get("text")).strip()
                if raw_text:
                    clean_reply, followups = _extract_and_clean_followups(raw_text, tools_used, user_msg, active_symbol)
                    return {
                        "status": "success",
                        "reply": clean_reply,
                        "tools_used": tools_used,
                        "followups": followups,
                        "watchdog_chips": _build_watchdog_chips(tools_used, active_symbol),
                        "dcf_widget": _extract_dcf_widget(tools_used),
                        "rev_dcf_widget": _extract_rev_dcf_widget(tools_used),
                        "groundedness": verify_reply_groundedness(clean_reply, tools_used),
                        "steps": max_steps,
                        "thinking_mode": norm_mode,
                        "thinking_label": full_label,
                        "model_used": actual_model,
                    }
        except Exception:
            pass

    return {
        "status": "success",
        "reply": "Reached tool execution step limit. Here are the tool results collected so far.",
        "tools_used": tools_used,
        "steps": max_steps,
    }


# ---------------------------------------------------------------------------
# SQLite Persistence for Saved Copilot Research Threads
# ---------------------------------------------------------------------------
def _ist_now_str() -> str:
    ist = timezone(timedelta(hours=5, minutes=30))
    return datetime.now(ist).strftime("%Y-%m-%d %H:%M:%S")


def _ensure_threads_table(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS copilot_threads (
            id TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            active_symbol TEXT,
            messages_json TEXT NOT NULL,
            message_count INTEGER NOT NULL DEFAULT 0,
            updated_at TEXT NOT NULL,
            is_pinned INTEGER NOT NULL DEFAULT 0,
            title_locked INTEGER NOT NULL DEFAULT 0
        )
        """
    )
    cols = {row[1] for row in conn.execute("PRAGMA table_info(copilot_threads)").fetchall()}
    if "is_pinned" not in cols:
        conn.execute("ALTER TABLE copilot_threads ADD COLUMN is_pinned INTEGER NOT NULL DEFAULT 0")
    if "title_locked" not in cols:
        conn.execute("ALTER TABLE copilot_threads ADD COLUMN title_locked INTEGER NOT NULL DEFAULT 0")


def save_copilot_thread(
    thread_id: Optional[str],
    title: str,
    active_symbol: Optional[str],
    messages: List[Dict[str, Any]],
) -> Dict[str, Any]:
    tid = (thread_id or "").strip() or f"thr_{uuid.uuid4().hex[:12]}"
    clean_title = (title or "Untitled Research").strip()[:80]
    trimmed_msgs = (messages or [])[-30:]
    payload_json = json.dumps(trimmed_msgs, default=str)
    now_str = _ist_now_str()
    clean_sym = (active_symbol or "").strip().upper() or None

    os.makedirs(os.path.dirname(DATABASE_PATH), exist_ok=True)
    with sqlite3.connect(DATABASE_PATH, timeout=15.0) as conn:
        conn.row_factory = sqlite3.Row
        _ensure_threads_table(conn)
        conn.execute(
            """
            INSERT INTO copilot_threads (id, title, active_symbol, messages_json, message_count, updated_at, is_pinned, title_locked)
            VALUES (?, ?, ?, ?, ?, ?, 0, 0)
            ON CONFLICT(id) DO UPDATE SET
                title = CASE WHEN copilot_threads.title_locked = 1 THEN copilot_threads.title ELSE excluded.title END,
                active_symbol = excluded.active_symbol,
                messages_json = excluded.messages_json,
                message_count = excluded.message_count,
                updated_at = excluded.updated_at
            """,
            (tid, clean_title, clean_sym, payload_json, len(trimmed_msgs), now_str),
        )
        row = conn.execute(
            "SELECT id, title, active_symbol, message_count, updated_at, COALESCE(is_pinned, 0) AS is_pinned, COALESCE(title_locked, 0) AS title_locked FROM copilot_threads WHERE id = ?",
            (tid,),
        ).fetchone()
        conn.commit()
    return dict(row) if row else {
        "id": tid,
        "title": clean_title,
        "active_symbol": clean_sym,
        "message_count": len(trimmed_msgs),
        "updated_at": now_str,
        "is_pinned": 0,
        "title_locked": 0,
    }


def list_copilot_threads(limit: int = 20) -> List[Dict[str, Any]]:
    if not os.path.exists(DATABASE_PATH):
        return []
    with sqlite3.connect(DATABASE_PATH, timeout=15.0) as conn:
        conn.row_factory = sqlite3.Row
        _ensure_threads_table(conn)
        rows = conn.execute(
            """
            SELECT id, title, active_symbol, message_count, updated_at,
                   COALESCE(is_pinned, 0) AS is_pinned,
                   COALESCE(title_locked, 0) AS title_locked
            FROM copilot_threads
            ORDER BY COALESCE(is_pinned, 0) DESC, updated_at DESC
            LIMIT ?
            """,
            (max(1, min(limit, 50)),),
        ).fetchall()
        return [dict(r) for r in rows]


def get_copilot_thread(thread_id: str) -> Optional[Dict[str, Any]]:
    if not os.path.exists(DATABASE_PATH):
        return None
    with sqlite3.connect(DATABASE_PATH, timeout=15.0) as conn:
        conn.row_factory = sqlite3.Row
        _ensure_threads_table(conn)
        row = conn.execute(
            "SELECT id, title, active_symbol, messages_json, message_count, updated_at, COALESCE(is_pinned, 0) AS is_pinned, COALESCE(title_locked, 0) AS title_locked FROM copilot_threads WHERE id = ?",
            (thread_id,),
        ).fetchone()
        if not row:
            return None
        d = dict(row)
        try:
            d["messages"] = json.loads(d.pop("messages_json", "[]"))
        except Exception:
            d["messages"] = []
        return d


def update_copilot_thread(
    thread_id: str,
    title: Optional[str] = None,
    is_pinned: Optional[bool] = None,
) -> Optional[Dict[str, Any]]:
    if not os.path.exists(DATABASE_PATH):
        return None
    sets: List[str] = []
    params: List[Any] = []
    if title is not None:
        clean_title = title.strip()[:80]
        if not clean_title:
            raise ValueError("Thread title cannot be empty")
        sets.append("title = ?")
        params.append(clean_title)
        sets.append("title_locked = 1")
    if is_pinned is not None:
        sets.append("is_pinned = ?")
        params.append(1 if is_pinned else 0)
    if not sets:
        return None
    with sqlite3.connect(DATABASE_PATH, timeout=15.0) as conn:
        conn.row_factory = sqlite3.Row
        _ensure_threads_table(conn)
        params.append(thread_id)
        cur = conn.execute(f"UPDATE copilot_threads SET {', '.join(sets)} WHERE id = ?", params)
        if cur.rowcount == 0:
            return None
        row = conn.execute(
            "SELECT id, title, active_symbol, message_count, updated_at, COALESCE(is_pinned, 0) AS is_pinned, COALESCE(title_locked, 0) AS title_locked FROM copilot_threads WHERE id = ?",
            (thread_id,),
        ).fetchone()
        conn.commit()
        return dict(row) if row else None


def delete_copilot_thread(thread_id: str) -> bool:
    if not os.path.exists(DATABASE_PATH):
        return False
    with sqlite3.connect(DATABASE_PATH, timeout=15.0) as conn:
        _ensure_threads_table(conn)
        cur = conn.execute("DELETE FROM copilot_threads WHERE id = ?", (thread_id,))
        conn.commit()
        return cur.rowcount > 0


def _ensure_favorites_table(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS copilot_favorites (
            id TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            prompt TEXT NOT NULL,
            category TEXT DEFAULT 'custom',
            created_at TEXT NOT NULL
        )
        """
    )


def list_copilot_favorites(limit: int = 50) -> List[Dict[str, Any]]:
    if not os.path.exists(DATABASE_PATH):
        return []
    with sqlite3.connect(DATABASE_PATH, timeout=15.0) as conn:
        conn.row_factory = sqlite3.Row
        _ensure_favorites_table(conn)
        rows = conn.execute(
            "SELECT id, title, prompt, category, created_at FROM copilot_favorites ORDER BY created_at DESC LIMIT ?",
            (max(1, min(limit, 100)),),
        ).fetchall()
        return [dict(r) for r in rows]


def save_copilot_favorite(title: str, prompt: str, category: str = "custom") -> Dict[str, Any]:
    clean_prompt = (prompt or "").strip()[:2000]
    if not clean_prompt:
        raise ValueError("Favorite prompt cannot be empty")
    clean_title = (title or clean_prompt[:60]).strip()[:80]
    clean_cat = (category or "custom").strip()[:40]
    now_str = _ist_now_str()

    os.makedirs(os.path.dirname(DATABASE_PATH), exist_ok=True)
    with sqlite3.connect(DATABASE_PATH, timeout=15.0) as conn:
        conn.row_factory = sqlite3.Row
        _ensure_favorites_table(conn)
        existing = conn.execute(
            "SELECT id, title, prompt, category, created_at FROM copilot_favorites WHERE prompt = ? LIMIT 1",
            (clean_prompt,),
        ).fetchone()
        if existing:
            return dict(existing)
        fid = f"fav_{uuid.uuid4().hex[:10]}"
        conn.execute(
            "INSERT INTO copilot_favorites (id, title, prompt, category, created_at) VALUES (?, ?, ?, ?, ?)",
            (fid, clean_title, clean_prompt, clean_cat, now_str),
        )
        conn.commit()
        return {"id": fid, "title": clean_title, "prompt": clean_prompt, "category": clean_cat, "created_at": now_str}


def delete_copilot_favorite(fav_id: str) -> bool:
    if not os.path.exists(DATABASE_PATH):
        return False
    with sqlite3.connect(DATABASE_PATH, timeout=15.0) as conn:
        _ensure_favorites_table(conn)
        cur = conn.execute("DELETE FROM copilot_favorites WHERE id = ?", (fav_id,))
        conn.commit()
        return cur.rowcount > 0


# ---------------------------------------------------------------------------
# Server-Side TTS (gTTS) & Branded PDF Memo Generator (ReportLab)
# ---------------------------------------------------------------------------
def synthesize_copilot_tts(text: str, max_chars: int = 1800) -> bytes:
    """Converts Copilot markdown response into clean spoken MP3 bytes via gTTS."""
    import io
    from gtts import gTTS

    raw = str(text or "")
    # Drop fenced code blocks & markdown tables for natural speech
    raw = re.sub(r"```[\s\S]*?```", " ", raw)
    lines = [ln for ln in raw.splitlines() if not (ln.strip().startswith("|") and ln.strip().endswith("|"))]
    clean = " ".join(lines)
    clean = re.sub(r"[#*`>_~|]+", " ", clean)
    clean = clean.replace("₹", " Rupees ")
    clean = re.sub(r"\s+", " ", clean).strip()[:max_chars]
    if not clean:
        clean = "No readable text available."

    buf = io.BytesIO()
    tts = gTTS(text=clean, lang="en", slow=False)
    tts.write_to_fp(buf)
    return buf.getvalue()


def _pdf_safe_text(s: str) -> str:
    from xml.sax.saxutils import escape

    txt = (
        str(s or "")
        .replace("₹", "Rs. ")
        .replace("Rs. )", "Rs.)")
        .replace("→", "->")
        .replace("←", "<-")
        .replace("≤", "<=")
        .replace("≥", ">=")
        .replace("—", "-")
        .replace("–", "-")
        .replace("≈", "~")
        .replace("•", "*")
    )
    # Strip non-Latin1/emoji characters that Helvetica cannot render
    txt = txt.encode("latin-1", errors="ignore").decode("latin-1")
    txt = escape(txt)
    txt = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", txt)
    txt = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r"<i>\1</i>", txt)
    txt = re.sub(r"`([^`]+)`", r"<font name='Courier'>\1</font>", txt)
    return txt


def generate_copilot_memo_pdf(
    markdown_text: str,
    active_symbol: Optional[str] = None,
    tools: Optional[List[str]] = None,
    chart_images: Optional[List[Dict[str, str]]] = None,
) -> bytes:
    """Builds a branded A4 PDF Research Memo with tables and embedded Chart.js PNGs."""
    import base64
    import io
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import inch
    from reportlab.platypus import Image as RLImage, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=0.55 * inch,
        rightMargin=0.55 * inch,
        topMargin=0.55 * inch,
        bottomMargin=0.55 * inch,
        title="ApexQuant Institutional Research Memo",
    )

    styles = getSampleStyleSheet()
    s_title = ParagraphStyle("AQTitle", parent=styles["Heading1"], fontSize=16, leading=20, textColor=colors.HexColor("#0f172a"), spaceAfter=4)
    s_sub = ParagraphStyle("AQSub", parent=styles["Normal"], fontSize=9, leading=12, textColor=colors.HexColor("#475569"), spaceAfter=10)
    s_h = ParagraphStyle("AQH", parent=styles["Heading2"], fontSize=12, leading=15, textColor=colors.HexColor("#0369a1"), spaceBefore=8, spaceAfter=4)
    s_body = ParagraphStyle("AQBody", parent=styles["Normal"], fontSize=9.5, leading=13.5, textColor=colors.HexColor("#1e293b"), spaceAfter=4)
    s_bullet = ParagraphStyle("AQBullet", parent=s_body, leftIndent=14, bulletIndent=4)
    s_cell = ParagraphStyle("AQCell", parent=styles["Normal"], fontSize=8.2, leading=10.5, textColor=colors.HexColor("#0f172a"))
    s_cell_hdr = ParagraphStyle("AQCellHdr", parent=s_cell, fontName="Helvetica-Bold")

    story: List[Any] = []
    ctx_part = f" | Context: {active_symbol.strip().upper()}" if active_symbol and active_symbol.strip() else ""
    story.append(Paragraph("ApexQuant Institutional Research Memo", s_title))
    story.append(Paragraph(f"Generated: {_ist_now_str()} IST{ctx_part}", s_sub))

    lines = str(markdown_text or "").splitlines()
    table_rows: List[List[str]] = []
    in_code = False

    def _flush_table() -> None:
        nonlocal table_rows
        if not table_rows:
            return
        col_count = max(len(r) for r in table_rows)
        usable_w = A4[0] - 1.1 * inch
        col_w = usable_w / max(1, col_count)
        rl_rows = []
        for r_idx, row in enumerate(table_rows):
            padded = row + [""] * (col_count - len(row))
            st = s_cell_hdr if r_idx == 0 else s_cell
            rl_rows.append([Paragraph(_pdf_safe_text(c), st) for c in padded])
        tbl = Table(rl_rows, colWidths=[col_w] * col_count, repeatRows=1)
        tbl.setStyle(
            TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e0f2fe")),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ])
        )
        story.append(Spacer(1, 4))
        story.append(tbl)
        story.append(Spacer(1, 6))
        table_rows = []

    for raw in lines:
        ln = raw.strip()
        if ln.startswith("```"):
            _flush_table()
            in_code = not in_code
            continue
        if in_code:
            if ln:
                story.append(Paragraph(f"<font name='Courier'>{_pdf_safe_text(ln)}</font>", s_body))
            continue
        if ln.startswith("|") and ln.endswith("|"):
            cells = [c.replace("\x00", "|").strip() for c in ln[1:-1].replace("\\|", "\x00").split("|")]
            if all(re.match(r"^[:\- ]+$", c) for c in cells):
                continue
            table_rows.append(cells)
            continue
        _flush_table()
        if not ln or ln == "---":
            continue
        if re.match(r"^#{1,6}\s+", ln):
            txt = re.sub(r"^#+\s+", "", ln)
            story.append(Paragraph(_pdf_safe_text(txt), s_h))
        elif re.match(r"^([-*•]|\d+\.)\s+", ln):
            txt = re.sub(r"^([-*•]|\d+\.)\s+", "", ln)
            story.append(Paragraph(f"• {_pdf_safe_text(txt)}", s_bullet))
        else:
            story.append(Paragraph(_pdf_safe_text(ln), s_body))

    _flush_table()

    for ch in (chart_images or [])[:6]:
        data_url = str(ch.get("data_url") or "")
        if "base64," not in data_url:
            continue
        try:
            img_bytes = base64.b64decode(data_url.split("base64,", 1)[1])
            img_buf = io.BytesIO(img_bytes)
            title = str(ch.get("title") or "")
            chart_block = []
            if title:
                chart_block.append(Paragraph(_pdf_safe_text(title), s_h))
            chart_block.append(RLImage(img_buf, width=5.8 * inch, height=2.6 * inch, kind="proportional"))
            chart_block.append(Spacer(1, 6))
            story.append(KeepTogether(chart_block))
        except Exception:
            continue

    if tools:
        clean_tools = ", ".join(_pdf_safe_text(t) for t in tools if t)
        story.append(Spacer(1, 8))
        story.append(Paragraph(f"<b>Verified ApexQuant Tools:</b> {clean_tools}", s_sub))

    doc.build(story)
    return buf.getvalue()
