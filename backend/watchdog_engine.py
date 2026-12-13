"""
backend/watchdog_engine.py — Autonomous Multi-Condition AI Watchdogs (Phase 3)

Evaluates user-defined multi-condition quant rules across PORTFOLIO, WATCHLIST,
or CUSTOM symbols using ApexQuant's deterministic engines (0 LLM tokens while
watching). When a condition matches outside cooldown, generates a concise 4-line
institutional memo and dispatches it via WhatsApp.
"""

import asyncio
import json
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple


def _ist_now() -> datetime:
    return datetime.now(timezone(timedelta(hours=5, minutes=30)))


def _ist_now_str() -> str:
    return _ist_now().strftime("%Y-%m-%d %H:%M:%S IST")


def _ensure_watchdog_tables(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS smart_watchdogs (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            scope TEXT NOT NULL,
            symbols_json TEXT NOT NULL DEFAULT '[]',
            conditions_json TEXT NOT NULL DEFAULT '{}',
            cooldown_hours INTEGER NOT NULL DEFAULT 24,
            notify_whatsapp INTEGER NOT NULL DEFAULT 1,
            is_active INTEGER NOT NULL DEFAULT 1,
            last_run_at TEXT,
            last_triggered_at TEXT,
            last_triggered_symbols_json TEXT NOT NULL DEFAULT '[]',
            created_at TEXT NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS smart_watchdog_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            watchdog_id TEXT NOT NULL,
            triggered_at TEXT NOT NULL,
            matched_symbols_json TEXT NOT NULL DEFAULT '[]',
            summary TEXT NOT NULL DEFAULT '',
            whatsapp_sent INTEGER NOT NULL DEFAULT 0
        )
        """
    )
    conn.commit()


def create_watchdog(
    name: str,
    scope: str = "WATCHLIST",
    symbols: Optional[List[str]] = None,
    conditions: Optional[Dict[str, Any]] = None,
    cooldown_hours: int = 24,
    notify_whatsapp: bool = True,
) -> Dict[str, Any]:
    from backend.agent import get_db

    norm_scope = (scope or "WATCHLIST").strip().upper()
    if norm_scope not in ("PORTFOLIO", "WATCHLIST", "CUSTOM"):
        norm_scope = "CUSTOM" if symbols else "WATCHLIST"

    clean_syms = []
    for s in (symbols or []):
        sym = str(s or "").strip().upper()
        if sym:
            if not sym.endswith((".NS", ".BO")) and not sym.startswith("^"):
                sym = f"{sym}.NS"
            if sym not in clean_syms:
                clean_syms.append(sym)

    conds = dict(conditions or {})
    if not conds:
        return {"error": "At least one condition is required (e.g. stage, mos_pct_max, rsi_max, delivery_pct_min)."}

    wd_id = str(uuid.uuid4())[:8]
    now_str = _ist_now_str()
    with get_db() as conn:
        _ensure_watchdog_tables(conn)
        conn.execute(
            """
            INSERT INTO smart_watchdogs
            (id, name, scope, symbols_json, conditions_json, cooldown_hours, notify_whatsapp, is_active, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?)
            """,
            (
                wd_id,
                (name or "Custom Watchdog").strip()[:120],
                norm_scope,
                json.dumps(clean_syms),
                json.dumps(conds),
                max(1, int(cooldown_hours or 24)),
                1 if notify_whatsapp else 0,
                now_str,
            ),
        )
        conn.commit()

    return {
        "status": "created",
        "id": wd_id,
        "name": (name or "Custom Watchdog").strip()[:120],
        "scope": norm_scope,
        "symbols": clean_syms,
        "conditions": conds,
        "cooldown_hours": max(1, int(cooldown_hours or 24)),
        "notify_whatsapp": bool(notify_whatsapp),
    }


def list_watchdogs(limit: int = 30) -> Dict[str, Any]:
    from backend.agent import get_db

    with get_db() as conn:
        _ensure_watchdog_tables(conn)
        rows = conn.execute(
            "SELECT * FROM smart_watchdogs ORDER BY created_at DESC LIMIT ?",
            (max(1, min(100, int(limit or 30))),),
        ).fetchall()
        logs = conn.execute(
            "SELECT * FROM smart_watchdog_logs ORDER BY id DESC LIMIT 15"
        ).fetchall()

    watchdogs = []
    for r in rows:
        watchdogs.append({
            "id": r["id"],
            "name": r["name"],
            "scope": r["scope"],
            "symbols": json.loads(r["symbols_json"] or "[]"),
            "conditions": json.loads(r["conditions_json"] or "{}"),
            "cooldown_hours": r["cooldown_hours"],
            "notify_whatsapp": bool(r["notify_whatsapp"]),
            "is_active": bool(r["is_active"]),
            "last_run_at": r["last_run_at"],
            "last_triggered_at": r["last_triggered_at"],
            "last_triggered_symbols": json.loads(r["last_triggered_symbols_json"] or "[]"),
        })

    recent_logs = [
        {
            "watchdog_id": l["watchdog_id"],
            "triggered_at": l["triggered_at"],
            "matched_symbols": json.loads(l["matched_symbols_json"] or "[]"),
            "whatsapp_sent": bool(l["whatsapp_sent"]),
            "summary": l["summary"],
        }
        for l in logs
    ]
    return {"count": len(watchdogs), "watchdogs": watchdogs, "recent_triggers": recent_logs}


def update_watchdog_status(watchdog_id: str, action: str) -> Dict[str, Any]:
    from backend.agent import get_db

    act = (action or "").strip().lower()
    with get_db() as conn:
        _ensure_watchdog_tables(conn)
        row = conn.execute("SELECT id, name FROM smart_watchdogs WHERE id = ?", (watchdog_id,)).fetchone()
        if not row:
            return {"error": f"Watchdog '{watchdog_id}' not found."}
        if act == "delete":
            conn.execute("DELETE FROM smart_watchdogs WHERE id = ?", (watchdog_id,))
            conn.commit()
            return {"status": "deleted", "id": watchdog_id, "name": row["name"]}
        if act in ("pause", "resume"):
            new_state = 0 if act == "pause" else 1
            conn.execute("UPDATE smart_watchdogs SET is_active = ? WHERE id = ?", (new_state, watchdog_id))
            conn.commit()
            return {"status": f"{act}d", "id": watchdog_id, "name": row["name"], "is_active": bool(new_state)}
    return {"error": f"Unsupported action '{action}'."}


def _resolve_scope_symbols(
    conn: sqlite3.Connection, scope: str, custom_symbols: List[str]
) -> Tuple[List[str], Dict[str, Dict[str, float]]]:
    """Returns (symbols_list, portfolio_meta_by_symbol) for weight_pct / pnl_pct checks."""
    if scope == "CUSTOM":
        return custom_symbols, {}
    if scope == "PORTFOLIO":
        try:
            from backend.daily_wrapup import fetch_portfolio_summary

            port = fetch_portfolio_summary() or {}
            total_val = float(port.get("total_value") or 0.0)
            agg: Dict[str, Dict[str, float]] = {}
            syms: List[str] = []
            for h in (port.get("enriched_holdings") or []):
                s = str(h.get("symbol") or "").strip().upper()
                if not s:
                    continue
                if s not in agg:
                    agg[s] = {"cost": 0.0, "value": 0.0, "day_change_pct": float(h.get("day_change_pct") or 0.0)}
                    syms.append(s)
                agg[s]["cost"] += float(h.get("cost") or 0.0)
                agg[s]["value"] += float(h.get("value") or 0.0)
            meta: Dict[str, Dict[str, float]] = {}
            for s, d in agg.items():
                w = round((d["value"] / total_val) * 100.0, 2) if total_val > 0 else 0.0
                pnl = round(((d["value"] - d["cost"]) / d["cost"]) * 100.0, 2) if d["cost"] > 0 else 0.0
                meta[s] = {"weight_pct": w, "pnl_pct": pnl, "day_change_pct": d["day_change_pct"]}
            return syms, meta
        except Exception:
            return [], {}
    # WATCHLIST
    try:
        rows = conn.execute("SELECT DISTINCT symbol FROM watchlist_items").fetchall()
        out = []
        for r in rows:
            s = str(r["symbol"] or "").strip().upper()
            if s and s not in out:
                out.append(s)
        return out, {}
    except Exception:
        return [], {}


def _extract_stage_num(stage_raw: Any) -> Optional[int]:
    if stage_raw is None:
        return None
    s = str(stage_raw)
    for d in ("1", "2", "3", "4"):
        if d in s:
            return int(d)
    return None


def _evaluate_symbol(
    sym: str,
    conds: Dict[str, Any],
    conn: sqlite3.Connection,
    port_meta: Optional[Dict[str, float]] = None,
) -> Tuple[bool, Dict[str, Any]]:
    row = conn.execute("SELECT profile_json FROM cached_profiles WHERE symbol = ? LIMIT 1", (sym,)).fetchone()
    p = json.loads(row["profile_json"]) if row and row["profile_json"] else {}
    f = p.get("fundamentals") or {}
    eq = p.get("earnings_quality") or {}
    dcf = p.get("dcf_model") or {}
    t = p.get("technicals") or p.get("stage_analysis") or {}
    sh = p.get("shareholding") or {}

    cmp_val = p.get("current_price") or f.get("cmp") or t.get("cmp")
    pe = f.get("pe_ratio")
    pb = f.get("pb_ratio") or f.get("price_to_book")
    peg = f.get("peg_ratio")
    ev_ebitda = f.get("ev_ebitda")
    roce = f.get("roce")
    roe = f.get("roe")
    de = f.get("debt_to_equity")
    sales_g = f.get("sales_growth_3y") or f.get("sales_growth")
    pat_g = f.get("profit_growth_3y") or f.get("pat_growth")
    opm = f.get("opm_pct") or f.get("opm")
    altman_z = eq.get("altman_z_score")
    piotroski = eq.get("piotroski_score")
    cfo_pat = eq.get("cfo_pat_ratio_pct")
    mos_pct = dcf.get("margin_of_safety")
    rsi = t.get("rsi_14") or t.get("rsi")
    adx = t.get("adx_14") or t.get("adx")
    sma50 = t.get("sma_50")
    sma200 = t.get("sma_200")
    high_52w = t.get("high_52w") or p.get("high_52w")
    day_chg = (port_meta or {}).get("day_change_pct") or t.get("day_change_pct") or p.get("day_change_pct")
    fii_delta = sh.get("fii_delta_qoq") or sh.get("fii_change")
    dii_delta = sh.get("dii_delta_qoq") or sh.get("dii_change")
    pledge = sh.get("promoter_pledge_pct") or sh.get("pledged_pct")
    stage_num = _extract_stage_num(t.get("stage") or p.get("stage"))
    weight_pct = (port_meta or {}).get("weight_pct")
    pnl_pct = (port_meta or {}).get("pnl_pct")

    # Lazy-enrich VSA / delivery only if condition requires it
    vsa_sig = None
    delivery_pct = None
    if "vsa_signal" in conds or "delivery_pct_min" in conds:
        try:
            from backend.mcp_server import get_vsa_and_delivery_audit

            vsa = get_vsa_and_delivery_audit(sym) or {}
            vsa_sig = str(vsa.get("signal") or vsa.get("vsa_signal") or "").upper()
            delivery_pct = vsa.get("delivery_pct") or vsa.get("latest_delivery_pct")
        except Exception:
            pass

    implied_g = None
    if (
        ("mos_pct_min" in conds or "mos_pct_max" in conds) and mos_pct is None
    ) or "implied_growth_max_pct" in conds or "cfo_pat_min_pct" in conds:
        try:
            from backend.valuation_expectations import generate_valuation_expectations

            rev = generate_valuation_expectations(sym) or {}
            if mos_pct is None:
                mos_pct = (rev.get("margin_of_safety") or {}).get("pct")
            implied_g = rev.get("implied_5y_growth_pct")
            if cfo_pat is None:
                cfo_pat = (rev.get("cash_realization") or {}).get("cfo_pat_ratio_pct")
        except Exception:
            pass

    def _fail_min(val, key):
        return key in conds and (val is None or float(val) < float(conds[key]))

    def _fail_max(val, key, require_pos: bool = False):
        if key not in conds:
            return False
        if val is None or (require_pos and float(val) <= 0):
            return True
        return float(val) > float(conds[key])

    if "stage" in conds and stage_num != int(conds["stage"]):
        return False, {}
    if _fail_min(mos_pct, "mos_pct_min") or _fail_max(mos_pct, "mos_pct_max"):
        return False, {}
    if _fail_min(pe, "pe_min", ) or _fail_max(pe, "pe_max", require_pos=True):
        return False, {}
    if _fail_max(pb, "pb_max", require_pos=True) or _fail_max(peg, "peg_max", require_pos=True):
        return False, {}
    if _fail_max(ev_ebitda, "ev_ebitda_max", require_pos=True):
        return False, {}
    if _fail_max(implied_g, "implied_growth_max_pct"):
        return False, {}
    if _fail_min(rsi, "rsi_min") or _fail_max(rsi, "rsi_max"):
        return False, {}
    if _fail_min(adx, "adx_min"):
        return False, {}
    if _fail_min(roce, "roce_min") or _fail_min(roe, "roe_min"):
        return False, {}
    if _fail_max(de, "debt_to_equity_max"):
        return False, {}
    if _fail_min(sales_g, "sales_growth_min_pct") or _fail_min(pat_g, "pat_growth_min_pct"):
        return False, {}
    if _fail_min(opm, "opm_min_pct") or _fail_min(cfo_pat, "cfo_pat_min_pct"):
        return False, {}
    if _fail_min(altman_z, "altman_z_min") or ("altman_z_max" in conds and (altman_z is None or float(altman_z) >= float(conds["altman_z_max"]))):
        return False, {}
    if _fail_min(piotroski, "piotroski_min") or ("piotroski_max" in conds and (piotroski is None or float(piotroski) >= float(conds["piotroski_max"]))):
        return False, {}
    if _fail_min(delivery_pct, "delivery_pct_min"):
        return False, {}
    if _fail_min(fii_delta, "fii_delta_qoq_min") or _fail_min(dii_delta, "dii_delta_qoq_min"):
        return False, {}
    if _fail_max(pledge, "promoter_pledge_max_pct"):
        return False, {}
    if _fail_min(weight_pct, "weight_pct_min"):
        return False, {}
    if _fail_min(pnl_pct, "pnl_pct_min") or _fail_max(pnl_pct, "pnl_pct_max"):
        return False, {}
    if _fail_min(day_chg, "day_change_pct_min") or _fail_max(day_chg, "day_change_pct_max"):
        return False, {}
    if "vsa_signal" in conds:
        want = str(conds["vsa_signal"]).strip().upper()
        if not vsa_sig or want not in vsa_sig:
            return False, {}
    if "price_vs_sma50_max_pct" in conds or "price_vs_sma50_min_pct" in conds:
        if not cmp_val or not sma50 or float(sma50) <= 0:
            return False, {}
        dist50 = ((float(cmp_val) - float(sma50)) / float(sma50)) * 100.0
        if "price_vs_sma50_max_pct" in conds and (dist50 > float(conds["price_vs_sma50_max_pct"]) or dist50 < -5.0):
            return False, {}
        if "price_vs_sma50_min_pct" in conds and dist50 < float(conds["price_vs_sma50_min_pct"]):
            return False, {}
    if "price_vs_sma200_max_pct" in conds or "price_vs_sma200_min_pct" in conds:
        if not cmp_val or not sma200 or float(sma200) <= 0:
            return False, {}
        dist200 = ((float(cmp_val) - float(sma200)) / float(sma200)) * 100.0
        if "price_vs_sma200_max_pct" in conds and dist200 > float(conds["price_vs_sma200_max_pct"]):
            return False, {}
        if "price_vs_sma200_min_pct" in conds and dist200 < float(conds["price_vs_sma200_min_pct"]):
            return False, {}
    if "dist_52w_high_max_pct" in conds:
        if not cmp_val or not high_52w or float(high_52w) <= 0:
            return False, {}
        dist_h = ((float(high_52w) - float(cmp_val)) / float(high_52w)) * 100.0
        if dist_h > float(conds["dist_52w_high_max_pct"]):
            return False, {}

    return True, {
        "symbol": sym.replace(".NS", ""),
        "cmp": cmp_val,
        "stage": stage_num,
        "mos_pct": mos_pct,
        "rsi": rsi,
        "pe_ratio": pe,
        "roce": roce,
        "delivery_pct": delivery_pct,
        "vsa_signal": vsa_sig,
    }


def run_smart_watchdogs(dry_run: bool = False, watchdog_id: Optional[str] = None) -> Dict[str, Any]:
    """
    Evaluates active watchdogs deterministically. Only invokes Gemini + WhatsApp
    when a watchdog matches at least one symbol outside cooldown (and dry_run=False).
    """
    from backend.agent import get_db

    now = _ist_now()
    now_str = _ist_now_str()
    results: List[Dict[str, Any]] = []

    with get_db() as conn:
        _ensure_watchdog_tables(conn)
        if watchdog_id:
            rows = conn.execute("SELECT * FROM smart_watchdogs WHERE id = ?", (watchdog_id,)).fetchall()
        else:
            rows = conn.execute("SELECT * FROM smart_watchdogs WHERE is_active = 1").fetchall()

        for r in rows:
            wd_id = r["id"]
            # Check cooldown unless dry_run
            if not dry_run and r["last_triggered_at"]:
                try:
                    last_dt = datetime.strptime(r["last_triggered_at"].replace(" IST", ""), "%Y-%m-%d %H:%M:%S")
                    last_dt = last_dt.replace(tzinfo=timezone(timedelta(hours=5, minutes=30)))
                    if (now - last_dt) < timedelta(hours=int(r["cooldown_hours"] or 24)):
                        results.append({"id": wd_id, "name": r["name"], "status": "cooldown_skipped", "matches": []})
                        continue
                except Exception:
                    pass

            conds = json.loads(r["conditions_json"] or "{}")
            custom_syms = json.loads(r["symbols_json"] or "[]")
            target_syms, port_meta_map = _resolve_scope_symbols(conn, r["scope"], custom_syms)

            matched_items: List[Dict[str, Any]] = []
            for sym in target_syms:
                ok, metrics = _evaluate_symbol(sym, conds, conn, port_meta_map.get(sym))
                if ok:
                    matched_items.append(metrics)

            conn.execute("UPDATE smart_watchdogs SET last_run_at = ? WHERE id = ?", (now_str, wd_id))

            if not matched_items:
                results.append({"id": wd_id, "name": r["name"], "status": "no_match", "checked": len(target_syms), "matches": []})
                continue

            matched_syms = [m["symbol"] for m in matched_items]
            memo_text = (
                f"🛡️ *ApexQuant Watchdog Triggered: {r['name']}*\n"
                f"Matched ({len(matched_syms)}): {', '.join(matched_syms[:8])}\n"
                f"Details: " + "; ".join(
                    f"{m['symbol']} (CMP ₹{m['cmp']}, Stage {m['stage']}, MoS {m['mos_pct']}%, RSI {m['rsi']})"
                    for m in matched_items[:4]
                )
            )
            wa_sent = False
            if not dry_run:
                try:
                    from backend.llm_config import TASK_FAST, call_llm

                    ai_prompt = (
                        f"Write a crisp 4-line WhatsApp alert memo for ApexQuant Watchdog '{r['name']}'. "
                        f"Only cite these verified metrics: {json.dumps(matched_items[:5])}. "
                        f"Cover: what triggered, valuation/Stage takeaway, and risk note."
                    )
                    ai_out = call_llm([{"role": "user", "parts": [{"text": ai_prompt}]}], task_type=TASK_FAST)
                    if ai_out and not str(ai_out).startswith("ERROR_"):
                        memo_text = f"🛡️ *Watchdog: {r['name']}*\n{str(ai_out).strip()}"
                except Exception:
                    pass

                if r["notify_whatsapp"]:
                    try:
                        from backend.daily_wrapup import send_whatsapp_wrapup

                        asyncio.run(send_whatsapp_wrapup(memo_text))
                        wa_sent = True
                    except Exception:
                        wa_sent = False

                conn.execute(
                    "UPDATE smart_watchdogs SET last_triggered_at = ?, last_triggered_symbols_json = ? WHERE id = ?",
                    (now_str, json.dumps(matched_syms), wd_id),
                )
                conn.execute(
                    "INSERT INTO smart_watchdog_logs (watchdog_id, triggered_at, matched_symbols_json, summary, whatsapp_sent) VALUES (?, ?, ?, ?, ?)",
                    (wd_id, now_str, json.dumps(matched_syms), memo_text[:1000], 1 if wa_sent else 0),
                )

            results.append({
                "id": wd_id,
                "name": r["name"],
                "status": "dry_run_matched" if dry_run else "triggered",
                "checked": len(target_syms),
                "matches": matched_items,
                "whatsapp_sent": wa_sent,
                "memo": memo_text,
            })

        conn.commit()

    return {"run_at": now_str, "dry_run": dry_run, "watchdogs_evaluated": len(results), "results": results}
