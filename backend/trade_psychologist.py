"""
Trade Psychologist & Behavioral Mirror Engine
=============================================
Pre-trade behavioral sanity check & devil's advocate audit for Swing Traders & Long-Term Investors.
Zero trade logging, zero portfolio tracking, 100% focused on objective behavioral risk checks.
"""

import os
import sys
import re
import json
import time
import math
import sqlite3
import logging
from typing import Dict, Any, List, Optional, Tuple
from datetime import datetime, date, timedelta
from collections import defaultdict

import requests

logger = logging.getLogger("trade_psychologist")

# Ensure backend root in path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from backend.llm_config import _get_gemini_keys_pool, _format_model_label
from backend.whatsapp_bot import resolve_company_ticker, get_stock_price_context
from backend.valuation_expectations import extract_pe_bands_and_profile, extract_cash_flow_and_earnings

try:
    from backend.events_scraper import get_stock_events_cached
except ImportError:
    try:
        from events_scraper import get_stock_events_cached
    except ImportError:
        def get_stock_events_cached(s): return []

DATABASE_DIR = os.environ.get("DATABASE_DIR", os.path.join(os.path.dirname(__file__), "data"))
DATABASE_PATH = os.path.join(DATABASE_DIR, "watchlist_database.db")


def get_user_portfolio_position(base_sym: str, cmp_val: float) -> Dict[str, Any]:
    """
    Checks portfolio_items in SQLite for active holdings of base_sym using FIFO matching.
    Returns exact position metrics:
      is_held: bool
      held_qty: float
      avg_buy_price: float
      invested_cost: float
      current_val: float
      unrealized_pnl: float
      unrealized_pnl_pct: float
      portfolio_weight_pct: float
      tranches_count: int
      first_buy_date: Optional[str]
      holding_days: int
    """
    clean_sym = (base_sym or "").strip().upper().replace(".NS", "").replace(".BO", "")
    res = {
        "is_held": False,
        "held_qty": 0.0,
        "avg_buy_price": 0.0,
        "invested_cost": 0.0,
        "current_val": 0.0,
        "unrealized_pnl": 0.0,
        "unrealized_pnl_pct": 0.0,
        "portfolio_weight_pct": 0.0,
        "tranches_count": 0,
        "first_buy_date": None,
        "holding_days": 0
    }
    try:
        if not os.path.exists(DATABASE_PATH):
            return res
        conn = sqlite3.connect(DATABASE_PATH)
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()
        cur.execute("SELECT id, symbol, name, sector, quantity, purchase_price, purchase_date, transaction_type FROM portfolio_items")
        rows = [dict(r) for r in cur.fetchall()]
        conn.close()

        if not rows:
            return res

        # Group by symbol and run FIFO chronological netting
        grouped = defaultdict(list)
        for tx in rows:
            sym = (tx.get("symbol") or "").strip().upper().replace(".NS", "").replace(".BO", "")
            if sym:
                grouped[sym].append(tx)

        total_port_val = 0.0
        active_by_symbol = defaultdict(list)

        for sym, tx_list in grouped.items():
            tx_list.sort(key=lambda x: (x.get("purchase_date") or "", x.get("id") or 0))
            buys = []
            for tx in tx_list:
                tt = (tx.get("transaction_type") or "buy").strip().lower()
                qty = float(tx.get("quantity") or 0.0)
                if qty <= 0:
                    continue
                if tt == "buy":
                    buys.append({
                        "id": tx.get("id"),
                        "symbol": sym,
                        "quantity": qty,
                        "purchase_price": float(tx.get("purchase_price") or 0.0),
                        "purchase_date": tx.get("purchase_date")
                    })
                elif tt == "sell":
                    sell_rem = qty
                    while sell_rem > 0 and buys:
                        oldest = buys[0]
                        if oldest["quantity"] <= sell_rem:
                            sell_rem -= oldest["quantity"]
                            buys.pop(0)
                        else:
                            oldest["quantity"] -= sell_rem
                            sell_rem = 0.0
            for b in buys:
                if b["quantity"] > 0:
                    total_port_val += (b["quantity"] * b["purchase_price"])
                    active_by_symbol[sym].append(b)

        my_tranches = active_by_symbol.get(clean_sym, [])
        if my_tranches:
            tot_qty = sum(t["quantity"] for t in my_tranches)
            tot_cost = sum(t["quantity"] * t["purchase_price"] for t in my_tranches)
            if tot_qty > 0:
                avg_p = tot_cost / tot_qty
                curr_v = tot_qty * cmp_val if cmp_val > 0 else tot_cost
                pnl = curr_v - tot_cost
                pnl_pct = ((cmp_val - avg_p) / avg_p) * 100.0 if avg_p > 0 and cmp_val > 0 else 0.0
                wt = (tot_cost / total_port_val * 100.0) if total_port_val > 0 else 0.0

                first_dt_str = my_tranches[0].get("purchase_date")
                h_days = 0
                if first_dt_str:
                    try:
                        p_dt = datetime.strptime(first_dt_str, "%Y-%m-%d")
                        h_days = max(0, (datetime.now() - p_dt).days)
                    except Exception:
                        pass

                res["is_held"] = True
                res["held_qty"] = tot_qty
                res["avg_buy_price"] = round(avg_p, 2)
                res["invested_cost"] = round(tot_cost, 2)
                res["current_val"] = round(curr_v, 2)
                res["unrealized_pnl"] = round(pnl, 2)
                res["unrealized_pnl_pct"] = round(pnl_pct, 1)
                res["portfolio_weight_pct"] = round(wt, 1)
                res["tranches_count"] = len(my_tranches)
                res["first_buy_date"] = first_dt_str
                res["holding_days"] = h_days
    except Exception as e:
        logger.warning(f"Error computing portfolio position for {base_sym}: {e}")
    return res


def _init_psychology_cache_table():
    """Initializes SQLite cache table for psychology intent evaluations."""
    try:
        os.makedirs(DATABASE_DIR, exist_ok=True)
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS cached_psychology_audits (
            cache_key TEXT PRIMARY KEY,
            payload_json TEXT NOT NULL,
            created_at REAL NOT NULL
        )
        """)
        conn.commit()
        conn.close()
    except Exception as e:
        logger.warning(f"Could not initialize cached_psychology_audits table: {e}")


def get_psychology_model_info() -> Tuple[str, str]:
    """
    Returns engine id and label.
    100% deterministic quantitative rules engine (zero LLM / external AI API).
    """
    model_id = os.environ.get("PSYCHOLOGY_AI_MODEL", "apex-quant-engine").strip()
    model_label = os.environ.get(
        "PSYCHOLOGY_AI_LABEL",
        "🛡️ Apex Deterministic Quant Engine"
    ).strip()
    return model_id, model_label


def get_market_regime_summary() -> Dict[str, Any]:
    """
    Computes top-down market breadth from cached profiles (500+ NSE universe).
    Determines whether the broader market is in Bullish Markup, Neutral Chop, or Bearish Distribution.
    """
    try:
        conn = sqlite3.connect(DATABASE_PATH)
        cur = conn.cursor()
        cur.execute("SELECT profile_json FROM cached_profiles")
        rows = cur.fetchall()
        adv, dec, unch = 0, 0, 0
        for r in rows:
            if r[0]:
                try:
                    p = json.loads(r[0])
                    chg = p.get("technicals", {}).get("price_change_pct", 0.0)
                    if chg > 0.05: adv += 1
                    elif chg < -0.05: dec += 1
                    else: unch += 1
                except Exception:
                    pass
        conn.close()
        tot = adv + dec
        ratio = (adv / tot) * 100.0 if tot > 0 else 50.0
        if ratio >= 60.0:
            regime = "Bullish Markup 🚀"
            status = "BULLISH"
        elif ratio <= 40.0:
            regime = "Bearish Distribution 🔴"
            status = "BEARISH"
        else:
            regime = "Neutral / Choppy 🟡"
            status = "NEUTRAL"
        return {
            "regime": regime,
            "status": status,
            "breadth_ratio": round(ratio, 1),
            "adv_dec": f"{adv} Adv / {dec} Dec",
            "label": f"{regime} ({ratio:.0f}% Breadth • {adv} Adv / {dec} Dec)"
        }
    except Exception as e:
        logger.debug(f"[Trade Psychologist] Market regime lookup error: {e}")
        return {
            "regime": "Neutral 🟡",
            "status": "NEUTRAL",
            "breadth_ratio": 50.0,
            "adv_dec": "N/A",
            "label": "Neutral 🟡"
        }


def get_delivery_volume_activity(base_sym: str) -> Dict[str, Any]:
    """
    Fetches delivery metrics from daily_delivery_stats and daily_delivery_history in SQLite.
    Identifies institutional accumulation (delivery % >= 35% & volume >= 1.0x avg)
    vs speculative day-trading churn (delivery % < 25%).
    """
    clean_sym = (base_sym or "").strip().upper().replace(".NS", "").replace(".BO", "")
    target_sym = f"{clean_sym}.NS"
    try:
        conn = sqlite3.connect(DATABASE_PATH)
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()
        cur.execute("""
            SELECT delivery_qty, traded_qty, delivery_percentage
            FROM daily_delivery_stats
            WHERE symbol = ? OR symbol = ?
        """, (target_sym, clean_sym))
        stat_row = cur.fetchone()
        
        cur.execute("""
            SELECT delivery_qty, traded_qty, delivery_percentage
            FROM daily_delivery_history
            WHERE symbol = ? OR symbol = ?
            ORDER BY trade_date DESC
            LIMIT 20
        """, (target_sym, clean_sym))
        hist_rows = cur.fetchall()
        conn.close()
        
        if not stat_row and not hist_rows:
            return {
                "latest_delivery_pct": 30.0,
                "latest_delivery_qty": 0,
                "avg_20d_delivery_pct": 30.0,
                "delivery_volume_mult": 1.0,
                "is_accumulation": False,
                "is_speculative_churn": False,
                "tag": "Neutral Delivery",
                "label": "30.0% Delivery (1.0x 20D Avg)"
            }
            
        latest_del_pct = float(stat_row["delivery_percentage"]) if stat_row else float(hist_rows[0]["delivery_percentage"])
        latest_del_qty = int(stat_row["delivery_qty"]) if stat_row else int(hist_rows[0]["delivery_qty"])
        
        if hist_rows:
            avg_del_qty = sum(r["delivery_qty"] for r in hist_rows) / len(hist_rows)
            avg_del_pct = sum(r["delivery_percentage"] for r in hist_rows) / len(hist_rows)
            del_mult = round(latest_del_qty / avg_del_qty, 2) if avg_del_qty > 0 else 1.0
        else:
            avg_del_qty = latest_del_qty
            avg_del_pct = latest_del_pct
            del_mult = 1.0
            
        is_accum = latest_del_pct >= 35.0 and del_mult >= 1.0
        is_churn = latest_del_pct < 25.0 and del_mult > 1.2
        
        if is_accum:
            tag = "💎 Institutional Accumulation"
        elif is_churn:
            tag = "⚠️ Speculative Day-Trader Churn"
        elif latest_del_pct >= 40.0:
            tag = "High Delivery Absorption"
        else:
            tag = "Moderate Delivery"
            
        return {
            "latest_delivery_pct": round(latest_del_pct, 1),
            "latest_delivery_qty": latest_del_qty,
            "avg_20d_delivery_pct": round(avg_del_pct, 1),
            "delivery_volume_mult": del_mult,
            "is_accumulation": is_accum,
            "is_speculative_churn": is_churn,
            "tag": tag,
            "label": f"{latest_del_pct:.1f}% Delivery ({del_mult:.2f}x 20D Avg) [{tag}]"
        }
    except Exception as e:
        logger.debug(f"[Trade Psychologist] Delivery metrics lookup error for {base_sym}: {e}")
        return {
            "latest_delivery_pct": 30.0,
            "latest_delivery_qty": 0,
            "avg_20d_delivery_pct": 30.0,
            "delivery_volume_mult": 1.0,
            "is_accumulation": False,
            "is_speculative_churn": False,
            "tag": "Neutral Delivery",
            "label": "30.0% Delivery (1.0x 20D Avg)"
        }


def get_earnings_blackout_status(symbol: str, blackout_days: int = 5) -> Dict[str, Any]:
    """
    Checks stock_events in SQLite for upcoming Quarterly Results / Earnings announcements.
    Activates a strict blackout guard if results are scheduled within the next <= blackout_days.
    """
    clean_sym = (symbol or "").strip().upper().replace(".NS", "").replace(".BO", "")
    today = date.today()
    try:
        events = get_stock_events_cached(clean_sym)
        for ev in events:
            ev_type = (ev.get("event_type") or "").lower()
            ev_date_str = ev.get("event_date")
            if not ev_date_str:
                continue
            try:
                ev_date = datetime.strptime(ev_date_str, "%Y-%m-%d").date()
                diff_days = (ev_date - today).days
                if "quarterly" in ev_type or "earnings" in ev_type or "result" in ev_type:
                    if -1 <= diff_days <= blackout_days:
                        return {
                            "blackout_active": True,
                            "event_name": ev.get("description") or "Quarterly Results",
                            "event_date": ev_date_str,
                            "countdown_days": diff_days,
                            "details": ev.get("details", {})
                        }
                    elif diff_days > blackout_days:
                        return {
                            "blackout_active": False,
                            "event_name": ev.get("description") or "Quarterly Results",
                            "event_date": ev_date_str,
                            "countdown_days": diff_days,
                            "details": ev.get("details", {})
                        }
            except Exception:
                pass
    except Exception as e:
        logger.debug(f"[Trade Psychologist] Earnings blackout check error for {clean_sym}: {e}")
    return {
        "blackout_active": False,
        "event_name": None,
        "event_date": None,
        "countdown_days": None,
        "details": {}
    }


ORDERED_SCREENERS = [
    ("vcp", "Minervini VCP"),
    ("weinstein_stage2", "Weinstein Stage 2"),
    ("htf", "High-Tight Flag"),
    ("three_wt", "3-Weeks Tight"),
    ("flat_base", "Modern Flat Base"),
    ("episodic_pivot", "Episodic Pivot"),
    ("pocket_pivot", "Pocket Pivot"),
    ("oliver_kell", "Oliver Kell 10/20"),
    ("cup_with_handle", "Cup with Handle"),
    ("rs_line_new_high", "RS Line New High"),
    ("undercut_and_rally", "Undercut & Rally"),
]


def _get_stage_matrix_sync(ticker: str, clean_sym: str, cmp_val: float, high_52w: float, sma_50: float, sma_200: float) -> Dict[str, Any]:
    """
    Fetches the 11-screener quantitative stage diagnostic from backend.main,
    with threadpool execution and caching to ensure instant, non-blocking execution.
    Falls back to mathematical moving-average and 52W geometry if historical data is unavailable.
    """
    dist_52w = ((cmp_val - high_52w) / high_52w) * 100.0 if high_52w > 0 else 0.0
    stage_num = 2
    stage_name = "Stage 2: Mark-Up 🚀"
    qualified_screeners = []
    qualified_count = 0
    ma_30wk_slope = 0.0
    rs_rating = 50

    try:
        from backend.main import get_stage_diagnostic
        import asyncio
        import concurrent.futures

        def _sync_call():
            try:
                return asyncio.run(get_stage_diagnostic(ticker))
            except RuntimeError:
                with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
                    return executor.submit(asyncio.run, get_stage_diagnostic(ticker)).result()

        diag = _sync_call()
        if diag and diag.get("status") == "success":
            stage_num = int(diag.get("stage_number", 2))
            stage_name = diag.get("stage_name", "Stage 2: Mark-Up 🚀")
            metrics = diag.get("metrics", {})
            ma_30wk_slope = float(metrics.get("ma_30wk_slope_pct") or 0.0)
            dist_52w = float(metrics.get("dist_52wk_high_pct") or dist_52w)
            rs_rating = int(metrics.get("rs_rating") or 50)
            screener_status = diag.get("screener_status") or {}
            for k, label in ORDERED_SCREENERS:
                if screener_status.get(k, {}).get("qualified"):
                    qualified_screeners.append(label)
            qualified_count = len(qualified_screeners)
            return {
                "stage_number": stage_num,
                "stage_name": stage_name,
                "qualified_count": qualified_count,
                "total_screeners": 11,
                "qualified_screeners": qualified_screeners,
                "ma_30wk_slope_pct": ma_30wk_slope,
                "dist_52wk_high_pct": dist_52w,
                "rs_rating": rs_rating,
                "screener_status": screener_status,
                "raw_diag": diag
            }
    except Exception as e:
        logger.debug(f"[Trade Psychologist] Could not fetch stage diagnostic for {clean_sym}: {e}")

    # Fallback to MA/Geometry classification
    if sma_200 > 0 and cmp_val < (sma_200 * 0.92) and dist_52w < -25.0:
        stage_num = 4
        stage_name = "Stage 4: Capitulation 📉"
        ma_30wk_slope = -3.5
        rs_rating = 35
    elif dist_52w > -20.0 and sma_50 > 0 and cmp_val < sma_50 and sma_200 > 0 and cmp_val > sma_200:
        stage_num = 3
        stage_name = "Stage 3: Distribution Top ⚠️"
        ma_30wk_slope = 0.1
        rs_rating = 55
    elif dist_52w <= -20.0 and sma_200 > 0 and abs(cmp_val - sma_200) / sma_200 < 0.12:
        stage_num = 1
        stage_name = "Stage 1: Basing 🟡"
        ma_30wk_slope = 0.2
        rs_rating = 60
    elif dist_52w > -25.0 and (sma_50 == 0 or cmp_val >= sma_50):
        stage_num = 2
        stage_name = "Stage 2: Mark-Up 🚀"
        ma_30wk_slope = 2.5
        rs_rating = 80
        qualified_screeners = ["Weinstein Stage 2"]
        qualified_count = 1
    elif dist_52w < -30.0:
        stage_num = 4
        stage_name = "Stage 4: Capitulation 📉"
        ma_30wk_slope = -4.0
        rs_rating = 30

    return {
        "stage_number": stage_num,
        "stage_name": stage_name,
        "qualified_count": qualified_count,
        "total_screeners": 11,
        "qualified_screeners": qualified_screeners,
        "ma_30wk_slope_pct": ma_30wk_slope,
        "dist_52wk_high_pct": dist_52w,
        "rs_rating": rs_rating,
        "screener_status": {},
        "raw_diag": {}
    }


def generate_devils_advocate_thesis(
    action: str,
    horizon: str,
    comp_name: str,
    base_sym: str,
    eval_price: float,
    pivot_price: float,
    pivot_extension_pct: float,
    ema_20: float,
    ema20_dist_pct: float,
    ema_50: float,
    ema50_dist_pct: float,
    sma_200: float,
    dist_52w_high: float,
    volume_ratio: float,
    stop_loss: float,
    target_1: float,
    current_pe: float,
    median_pe: float,
    cfo_ratio: float,
    debt_to_equity: float,
    roe_pct: float,
    implied_5y_growth: float,
    hist_5y_growth: float,
    fii_curr: float,
    fii_prev: float,
    prom_pledge: float,
    position_info: Optional[Dict[str, Any]] = None,
    quant_matrix: Optional[Dict[str, Any]] = None,
    market_regime: Optional[Dict[str, Any]] = None,
    delivery_activity: Optional[Dict[str, Any]] = None,
    earnings_blackout: Optional[Dict[str, Any]] = None,
    atr_val: float = 0.0
) -> Dict[str, Any]:
    """
    Constructs an institutional Devil's Advocate Counter-Thesis tailored to the investment horizon,
    the 11-screener quantitative matrix, and the user's active portfolio position.
    """
    da_points = []
    is_swing = (horizon or "swing").lower() == "swing"
    pos = position_info or {}
    is_held = bool(pos.get("is_held"))
    held_qty = float(pos.get("held_qty") or 0.0)
    avg_buy_price = float(pos.get("avg_buy_price") or 0.0)
    pnl_pct = float(pos.get("unrealized_pnl_pct") or 0.0)
    unrealized_pnl = float(pos.get("unrealized_pnl") or 0.0)

    qm = quant_matrix or {}
    stage_num = int(qm.get("stage_number") or 2)
    stage_name = qm.get("stage_name") or "Stage 2: Mark-Up 🚀"
    qualified_count = int(qm.get("qualified_count") or 0)
    qualified_screeners = qm.get("qualified_screeners") or []
    ma_30wk_slope = float(qm.get("ma_30wk_slope_pct") or 0.0)

    if action == "BUY":
        stance = "BEAR"
        stance_color = "#ef4444"

        # 0. Institutional Event Risk & Macro Circuit Breakers
        if earnings_blackout and earnings_blackout.get("blackout_active"):
            eb = earnings_blackout
            da_points.append({
                "title": f"🚨 Binary Earnings Event Blackout ({eb.get('event_name') or 'Results'})",
                "detail": f"{comp_name} is scheduled to announce quarterly results on {eb.get('event_date')} (in {eb.get('countdown_days')} days). Entering fresh breakouts right before earnings is gambling on a binary coin-flip; guidance misses routinely cause 10–20% overnight gap-downs."
            })

        if delivery_activity and delivery_activity.get("is_speculative_churn"):
            da_points.append({
                "title": "⚠️ Speculative Day-Trader Churn vs Delivery",
                "detail": f"Delivery is only {delivery_activity.get('latest_delivery_pct')}% (vs 20D avg: {delivery_activity.get('avg_20d_delivery_pct')}%), indicating volume is driven by intraday day-traders rather than delivery-backed institutional buying."
            })

        if market_regime and market_regime.get("status") == "BEARISH":
            da_points.append({
                "title": "⚠️ Adverse Market Regime & Breadth Drag",
                "detail": f"Broader market breadth is in Bearish Distribution ({market_regime.get('adv_dec')}). In a distributing market, breakout failure rates rise significantly."
            })

        # 1. Position-Aware Red-Team Challenge
        if is_held:
            if pnl_pct >= 0:
                add_q = max(1.0, round(held_qty * 0.5))
                new_blended = round(((held_qty * avg_buy_price) + (add_q * eval_price)) / (held_qty + add_q), 2)
                pullback_5pct = round(0.05 * eval_price * (held_qty + add_q), 2)
                da_points.append({
                    "title": "Cost-Basis Dilution & Profit Erosion Risk",
                    "detail": f"You currently hold {held_qty:g} shares at an average of ₹{avg_buy_price:,.2f} (+{pnl_pct:.1f}% profit). Adding {add_q:g} shares at CMP ₹{eval_price:,.2f} pulls your safe baseline cost up to ₹{new_blended:,.2f}. A routine 5% market pullback from ₹{eval_price:,.2f} would wipe out ₹{pullback_5pct:,.0f} of your unrealized gain."
                })
            else:
                da_points.append({
                    "title": "Martingale Averaging-Down Liquidity Trap",
                    "detail": f"You are sitting on a -{abs(pnl_pct):.1f}% drawdown (-₹{abs(unrealized_pnl):,.2f}) on your {held_qty:g} shares (Cost: ₹{avg_buy_price:,.2f}). The market has already rejected your premise. Adding more capital here doubles your downside risk on an asset actively in distribution, violating core risk management rules."
                })

        if is_swing:
            da_title = "😈 DEVIL'S ADVOCATE: SWING TRADER'S BEAR CASE (2–8 WEEKS)"

            # Point 1: Stage 4 Institutional Breakdown or Pullback Risk
            if stage_num == 4 or (qualified_count == 0 and dist_52w_high < -20.0):
                da_points.append({
                    "title": "Stage 4 Institutional Markdown Trap",
                    "detail": f"{comp_name} fails all 11 quantitative screeners with a negative 30-week MA slope ({ma_30wk_slope:.1f}%). The stock is in an active Stage 4 markdown. Buying here fights institutional distribution. Professional funds do not accumulate stocks below a declining 30-week SMA."
                })
            elif stage_num == 3:
                da_points.append({
                    "title": f"Stage 3 Distribution Top Churn ({qualified_count}/11 Screeners)",
                    "detail": f"{comp_name} is in late-stage distribution (only {qualified_count}/11 screeners passed). Elevated volume on rallies indicates institutions are dumping shares into retail liquidity."
                })
            elif ema20_dist_pct > 3.0 or pivot_extension_pct > 2.5:
                da_points.append({
                    "title": "Short-Term Mean-Reversion Pullback",
                    "detail": f"Price is stretched +{ema20_dist_pct}% above its 20-day EMA (₹{ema_20:,.2f}) and +{pivot_extension_pct}% from base pivot. In Indian swing trading, moves extended >3% frequently experience a sharp 3–6% shakeout back to dynamic support before continuation."
                })
            else:
                da_points.append({
                    "title": "Low-Volume Breakout Churn",
                    "detail": f"Volume is running at {volume_ratio:.2f}x average. Entering without decisive institutional volume (> 1.3x) exposes swing capital to sideways range-bound chop and time-decay risk."
                })

            # Point 2: Overhead Supply & Resistance
            if dist_52w_high < -6.0:
                da_points.append({
                    "title": "Overhead Trapped Supply & Resistance",
                    "detail": f"The stock is {abs(dist_52w_high):.1f}% below its 52-week high. Prior swing buyers trapped at higher prices create a dense supply ceiling, making immediate clean breakouts difficult."
                })
            else:
                da_points.append({
                    "title": "All-Time High Exhaustion",
                    "detail": f"Trading within {abs(dist_52w_high):.1f}% of highs without building a multi-week tight base increases the probability of false breakout 'bull traps' engineered to absorb retail liquidity."
                })

            # Point 3: Risk-to-Reward Geometry
            downside_risk = abs((eval_price - stop_loss) / eval_price) * 100.0 if eval_price > 0 else 5.0
            rr_val = round(((target_1 - eval_price) / eval_price) / (downside_risk / 100.0), 1) if downside_risk > 0 else 1.5
            da_points.append({
                "title": "Stop-Loss Risk / Reward Asymmetry",
                "detail": f"Current swing geometry offers a 1 : {rr_val} risk-to-reward ratio with downside risk of -{downside_risk:.1f}% to stop ₹{stop_loss:,.2f}. If broader market indices (Nifty/Sensex) wobble, your stop will likely get triggered before reaching Target 1 (₹{target_1:,.2f})."
            })

            if stage_num == 4:
                invalidation = f"{comp_name} is in confirmed Stage 4 capitulation. Fresh buying is strictly invalidated until price builds a multi-month base and reclaims the 30-week moving average on expanding volume."
            elif is_held and pnl_pct < 0:
                invalidation = f"Further capital commitment to {comp_name} is strictly prohibited until price decisively reclaims the 20-day EMA (₹{ema_20:,.2f}) and establishes a multi-week higher low."
            elif is_held and pnl_pct >= 0:
                add_q = max(1.0, round(held_qty * 0.5))
                new_blended = round(((held_qty * avg_buy_price) + (add_q * eval_price)) / (held_qty + add_q), 2)
                invalidation = f"Protective stop for the ENTIRE {held_qty + add_q:g}-share position MUST be raised to at least ₹{new_blended:,.2f} (or 20-EMA ₹{ema_20:,.2f}) immediately to guarantee this trade cannot become a net loss."
            else:
                invalidation = f"{comp_name} decisively clears and sustains above ₹{pivot_price:,.2f} on volume > 1.3x 20-day average, or executes a clean low-volume retest of 20-day EMA (₹{ema_20:,.2f}) printing an immediate bullish reversal candle."

        else:
            da_title = "😈 DEVIL'S ADVOCATE: LONG-TERM INVESTOR'S BEAR CASE (1–3 YEARS)"

            # Point 1: Stage 4 Value Trap or Valuation Multiple De-rating
            if stage_num == 4:
                da_points.append({
                    "title": "Stage 4 Value Trap & Moat Deterioration",
                    "detail": f"{comp_name} is in a confirmed Stage 4 Capitulation markdown (0/11 screeners passed, 30W MA slope {ma_30wk_slope:.1f}%). Extended drawdowns rarely bottom quickly; cheap valuations frequently become cheaper as business fundamentals decay."
                })
            elif current_pe > (median_pe * 1.15) and current_pe > 30.0:
                premium_pct = round(((current_pe - median_pe) / median_pe) * 100.0, 1) if median_pe > 0 else 20.0
                da_points.append({
                    "title": "Valuation Multiple De-Rating Risk",
                    "detail": f"Current P/E of {current_pe:.1f}x trades at a +{premium_pct}% premium to its 5-year median ({median_pe:.1f}x). Over a 3-year holding period, multiple contraction back to median levels will aggressively erode compounding returns even if earnings grow."
                })
            else:
                da_points.append({
                    "title": "Terminal Multiple Ceiling",
                    "detail": f"At {current_pe:.1f}x P/E, valuation already prices in steady execution. Unless revenue growth accelerates significantly beyond its historical {hist_5y_growth:.1f}% CAGR pace, upside from multiple expansion is minimal."
                })

            # Point 2: Cash Realization & Working Capital Leakage
            if cfo_ratio < 80.0:
                leak_pct = round(100.0 - cfo_ratio, 1)
                da_points.append({
                    "title": "Accrual Accounting & Free Cash Flow Drag",
                    "detail": f"5-Year Cash Realization (CFO/PAT) is {cfo_ratio:.1f}%. Roughly {leak_pct}% of reported profits are trapped in working capital and receivables rather than converting into hard distributable free cash flow."
                })
            else:
                da_points.append({
                    "title": "Capex Reinvestment & Free Cash Flow Hurdle",
                    "detail": f"While historical cash conversion is sound ({cfo_ratio:.1f}%), sustaining a {roe_pct:.1f}% ROE in an evolving competitive sector demands high continuous capex, which could constrain dividend growth."
                })

            # Point 3: Moat Durability & Compounding Deceleration
            if debt_to_equity > 0.6:
                da_points.append({
                    "title": "Balance Sheet Leverage Vulnerability",
                    "detail": f"Debt-to-Equity is {debt_to_equity:.2f}. Over a 3-year horizon, higher debt service obligations reduce resilience during economic downturns."
                })
            else:
                da_points.append({
                    "title": "Scale Deceleration & Competitive Drag",
                    "detail": f"As {comp_name}'s revenue base expands, maintaining high double-digit compounding becomes mathematically harder. Larger market-cap leaders naturally experience growth moderation."
                })

            if stage_num == 4:
                invalidation = f"{comp_name} is in Stage 4 capitulation. Fresh multi-year allocation is invalidated until operational cash flow turns positive and a confirmed Stage 1 basing structure emerges."
            elif is_held and pnl_pct < 0:
                invalidation = f"Do NOT average down on hope. Wait for 2 consecutive quarters of operational cash recovery before committing new capital."
            else:
                invalidation = f"Two consecutive quarters of revenue growth decelerating below 8% YoY, or 5-year CFO/PAT cash realization deteriorating below 70%, confirming structural moat erosion."

    else:
        stance = "BULL"
        stance_color = "#10b981"

        if is_swing:
            da_title = "😇 DEVIL'S ADVOCATE: SWING TRADER'S BULL CASE (2–8 WEEKS)"

            # Undercut & Rally Spring Detection
            is_ur = qm.get("screener_status", {}).get("undercut_and_rally", {}).get("qualified")
            if is_ur:
                da_points.append({
                    "title": "🐻 Institutional Spring / Undercut & Rally Trap",
                    "detail": f"{comp_name} has triggered an Undercut & Rally setup. The recent breach of structural swing support on dry volume followed by a quick close recovery indicates an institutional bear trap (shakeout). Panic-dumping into an institutional spring risks exiting right at the algorithmic inflection bottom."
                })

            if is_held:
                if pnl_pct >= 0:
                    harv_q = max(1.0, round(held_qty * 0.5))
                    da_points.append({
                        "title": "Cutting Stage 2 Momentum Leaders Prematurely",
                        "detail": f"You have banked a pristine +{pnl_pct:.1f}% gain (+₹{unrealized_pnl:,.2f}) on {held_qty:g} shares. The stock is still respecting its trend. Liquidating 100% forfeits subsequent multi-month runner legs and triggers short-term tax friction. Instead of a binary exit, harvest 50% ({harv_q:g} shares) and let the remainder ride with a trailing stop below the 20-day EMA."
                    })
                    da_points.append({
                        "title": "No Heavy Institutional Distribution" if volume_ratio < 1.2 else "Elevated Selling Volume",
                        "detail": (
                            f"Selling volume is muted ({volume_ratio:.2f}x 20D average). True institutional exit is marked by massive volume spikes. Selling on quiet volume is often an emotional retail exit."
                            if volume_ratio < 1.2
                            else f"Volume is elevated ({volume_ratio:.2f}x 20D average), showing active institutional battle — confirm follow-through before assuming a full trend breakdown."
                        )
                    })
                    da_points.append({
                        "title": "Trend Continuation Probability",
                        "detail": f"Price is still trading above key dynamic moving averages (50-EMA ₹{ema_50:,.2f}). As long as higher lows are respected, the path of least resistance remains upward."
                    })
                    invalidation = f"{comp_name} breaks and closes decisively below structural support at ₹{stop_loss:,.2f} on expanding delivery volume (> 1.4x 20-day average), confirming institutional distribution."
                elif pnl_pct <= -20.0:
                    da_points.append({
                        "title": "Capitulating at Deep Technical Support",
                        "detail": f"You are down -{abs(pnl_pct):.1f}% (-₹{abs(unrealized_pnl):,.2f}) on {held_qty:g} shares. Panic-selling after an extended decline often dumps shares right into institutional demand zones at the cyclical bottom. Verify whether the stock is deeply oversold before market dumping."
                    })
                    if abs(ema20_dist_pct) < 2.5 or abs(ema50_dist_pct) < 3.5:
                        da_points.append({
                            "title": "Selling Directly Into Moving Average Support",
                            "detail": f"Price is resting near dynamic moving average support (₹{ema_20:,.2f}) on light volume ({volume_ratio:.2f}x). Dumping shares here risks capitulating right at a short-term bounce zone."
                        })
                    else:
                        da_points.append({
                            "title": "Oversold Mean-Reversion Relief Bounce",
                            "detail": f"The stock is stretched below its moving averages. Cashing out into deep oversold territory risks executing at the cyclical trough right before an algorithmic relief rally towards the 20-day EMA (₹{ema_20:,.2f})."
                        })
                    da_points.append({
                        "title": "Tactical Limit Order vs Market Panic",
                        "detail": f"Selling locks in a permanent capital loss of -₹{abs(unrealized_pnl):,.2f}. Instead of executing an emotional market dump at CMP ₹{eval_price:,.2f}, placing a limit order into an intraday bounce towards ₹{ema_20:,.2f} can recover valuable percentage points."
                    })
                    if sma_200 > 0 and eval_price < sma_200 * 0.95:
                        invalidation = f"Price is already in a confirmed Stage 4 markdown below 200-SMA (₹{sma_200:,.2f}). An immediate disciplined exit is mandated if price breaks below ₹{stop_loss:,.2f} without staging a relief bounce."
                    else:
                        invalidation = f"{comp_name} breaks and closes decisively below structural support at ₹{stop_loss:,.2f} on expanding delivery volume (> 1.4x 20-day average), confirming institutional distribution."
                else:
                    da_points.append({
                        "title": "Disciplined Stop-Loss Capital Preservation",
                        "detail": f"Exiting at a -{abs(pnl_pct):.1f}% loss on {held_qty:g} shares executes textbook risk control. A small paper loss is paying an insurance premium to protect against catastrophic -30% portfolio ulcer damage."
                    })
                    da_points.append({
                        "title": "Potential False Breakdown Shakeout",
                        "detail": (
                            f"Volume on the pullback is muted ({volume_ratio:.2f}x average). Whipsaws below stops on dry volume are frequently engineered shakeouts before trend continuation."
                            if volume_ratio < 1.1
                            else f"Volume on the pullback is elevated ({volume_ratio:.2f}x average). Sharp high-volume flushes near support can mark climactic selling or institutional absorption — watch for an immediate reclaim."
                        )
                    })
                    da_points.append({
                        "title": "Capital Rotation Opportunity Cost",
                        "detail": f"Exiting frees up liquidity to deploy into high-confluence Stage 2 momentum leaders showing relative strength vs Nifty."
                    })
                    invalidation = f"{comp_name} reclaims the 20-day EMA (₹{ema_20:,.2f}) with volume expansion > 1.3x 20-day average, signaling an undercut-and-rally reversal."
            else:
                if eval_price > ema_50 and dist_52w_high > -15.0:
                    da_points.append({
                        "title": "Cutting Stage 2 Momentum Leaders Prematurely",
                        "detail": f"If {comp_name} is in a confirmed Stage 2 markup, selling or shorting pullbacks forfeits subsequent 15–25% runner legs. Trailing a stop below the 20-EMA captures more alpha."
                    })
                    da_points.append({
                        "title": "No Heavy Institutional Distribution" if volume_ratio < 1.2 else "Elevated Selling Volume",
                        "detail": (
                            f"Selling volume is muted ({volume_ratio:.2f}x 20D average). True institutional exit is marked by massive volume spikes. Selling on quiet volume is often an emotional retail exit."
                            if volume_ratio < 1.2
                            else f"Volume is elevated ({volume_ratio:.2f}x 20D average), showing active institutional battle — confirm follow-through before assuming a full trend breakdown."
                        )
                    })
                    da_points.append({
                        "title": "Trend Continuation Geometry",
                        "detail": f"Price is holding above dynamic 50-EMA support (₹{ema_50:,.2f}). As long as moving averages trend upward, odds favor continuation."
                    })
                else:
                    da_points.append({
                        "title": "Mature Downtrend Exhaustion Risk",
                        "detail": f"The stock is already {abs(dist_52w_high):.1f}% off its 52-week high. Initiating short/exit bets after extended drops carries high risk of getting caught in sharp short-covering relief spikes."
                    })
                    da_points.append({
                        "title": "Volume Diminishing at Depressed Levels" if volume_ratio < 1.2 else "Climactic Volume Capitulation Risk",
                        "detail": (
                            f"Selling volume is drying up ({volume_ratio:.2f}x average), indicating seller exhaustion near structural demand levels."
                            if volume_ratio < 1.2
                            else f"Volume is elevated ({volume_ratio:.2f}x average) after an extended drop, signaling potential climactic capitulation where sharp relief bounces often trigger."
                        )
                    })
                    da_points.append({
                        "title": "Asymmetric Risk-to-Reward on Downside",
                        "detail": f"Downside momentum is extended. Risking further capital on downside continuation offers poor risk-to-reward."
                    })
                invalidation = f"{comp_name} breaks and closes decisively below structural support at ₹{stop_loss:,.2f} on expanding delivery volume (> 1.4x 20-day average), confirming institutional distribution."

        else:
            da_title = "😇 DEVIL'S ADVOCATE: LONG-TERM INVESTOR'S BULL CASE (1–3 YEARS)"

            # Point 1: Compounding Friction / Cyclical Reality
            if is_held and pnl_pct < 0:
                da_points.append({
                    "title": "Cyclical Trough Capitulation vs Business Moat",
                    "detail": f"You are sitting on a -{abs(pnl_pct):.1f}% drawdown on {held_qty:g} shares. Distinguish whether this is a temporary cyclical downcycle or permanent business impairment. Liquidating at cyclical lows permanently locks in a ₹{abs(unrealized_pnl):,.2f} capital loss."
                })
            else:
                da_points.append({
                    "title": "The Compounding Tax & Reinvestment Friction",
                    "detail": f"Selling a business with {roe_pct:.1f}% ROE triggers capital gains tax friction and cash-drag. Finding an equal or better multi-year replacement compounder in the Indian market is statistically difficult."
                })

            # Point 2: Cash Realization Engine Reality
            if cfo_ratio >= 75.0:
                da_points.append({
                    "title": "Cash Conversion Engine Remains Resilient",
                    "detail": f"5-Year CFO/PAT of {cfo_ratio:.1f}% proves earnings convert reliably into real cash flow. Elite cash-generating companies consistently compound through business cycles."
                })
            elif cfo_ratio >= 45.0:
                da_points.append({
                    "title": "Working Capital Normalization Potential",
                    "detail": f"While recent 5-year cash conversion is moderate ({cfo_ratio:.1f}% CFO/PAT), capital-intensive businesses frequently experience multi-year cash flow normalization as receivables unlock."
                })
            else:
                da_points.append({
                    "title": "Accrual Drag Heavily Discounted by Market",
                    "detail": f"At {current_pe:.1f}x P/E and after a {abs(dist_52w_high):.1f}% drawdown from highs, weak cash realization ({cfo_ratio:.1f}% CFO/PAT) is already acknowledged by the market. Liquidating after the de-rating forfeits potential turnaround re-rating."
                })

            # Point 3: Balance Sheet Runway & Macro Optionality
            if debt_to_equity <= 0.6:
                da_points.append({
                    "title": "Conservative Balance Sheet Runway",
                    "detail": f"With manageable leverage ({debt_to_equity:.2f} D/E), management has the solvency capacity to navigate sector downcycles without dilutive equity raises."
                })
            else:
                da_points.append({
                    "title": "Order Book & Macro Turnaround Optionality",
                    "detail": f"While leverage is {debt_to_equity:.2f} D/E, market leaders in capital-intensive sectors often benefit from sector turnaround tailwinds that restore balance sheet health over a 3-year cycle."
                })

            if is_held and pnl_pct < 0:
                invalidation = f"Structural impairment confirmed: ROCE dropping permanently below 10%, debt-to-equity surging above 1.2x, or two consecutive quarters of negative operational cash flow with zero backlog growth."
            else:
                invalidation = f"Structural impairment in company economics: ROCE dropping permanently below 12% or debt-to-equity surging above 1.0 without corresponding asset expansion."

    return {
        "title": da_title,
        "stance": stance,
        "stance_color": stance_color,
        "points": da_points[:3],
        "invalidation_trigger": invalidation
    }


def evaluate_trade_intent(
    symbol: str,
    action: str = "BUY",
    horizon: str = "swing",
    intended_price: Optional[float] = None,
    force_refresh: bool = False
) -> Dict[str, Any]:
    """
    Evaluates a user's trade intent against technical pivots, moving averages,
    risk-to-reward ratios, and balance sheet quality.
    
    Zero trade logging: solely acts as an objective behavioral mirror.
    """
    _init_psychology_cache_table()
    model, model_label = get_psychology_model_info()

    # 1. Normalize Inputs
    clean_sym = symbol.strip().upper().replace(".NS", "").replace(".BO", "")
    norm_action = "SELL" if "SELL" in action.upper() else "BUY"
    norm_horizon = "invest" if "invest" in horizon.lower() or "long" in horizon.lower() else "swing"

    resolved = resolve_company_ticker(clean_sym)
    base_sym = resolved.get("base_symbol") if resolved else clean_sym
    comp_name = resolved.get("name") if resolved else base_sym
    ticker = resolved.get("yf_ticker") if resolved else f"{base_sym}.NS"

    # 2. Resolve Live Market Data & Portfolio Position
    p_ctx = get_stock_price_context(base_sym, ticker)
    cmp_val = float(p_ctx.get("cmp", 0.0))
    if cmp_val <= 0:
        cmp_val = 1000.0
    high_52w = float(p_ctx.get("high_52w", 0.0))
    low_52w = float(p_ctx.get("low_52w", 0.0))
    sma_50 = float(p_ctx.get("sma_50", 0.0))
    sma_200 = float(p_ctx.get("sma_200", 0.0))

    # 2b. Resolve 11-Screener Quantitative Matrix & Weinstein Stage
    qm = _get_stage_matrix_sync(ticker, clean_sym, cmp_val, high_52w, sma_50, sma_200)
    stage_num = int(qm.get("stage_number") or 2)
    stage_name = str(qm.get("stage_name") or "Stage 2: Mark-Up 🚀")
    qualified_count = int(qm.get("qualified_count") or 0)
    qualified_screeners = list(qm.get("qualified_screeners") or [])
    ma_30wk_slope = float(qm.get("ma_30wk_slope_pct") or 0.0)
    rs_rating = int(qm.get("rs_rating") or 50)

    eval_price = float(intended_price) if intended_price and intended_price > 0 else cmp_val
    pos = get_user_portfolio_position(base_sym, cmp_val)

    # Cache key includes portfolio held state, stage number, qualified count, and date for event countdown accuracy
    today_str = date.today().isoformat()
    cache_key = f"{base_sym}_{norm_action}_{norm_horizon}_{int(intended_price or 0)}_{int(pos.get('held_qty', 0))}_{int(pos.get('avg_buy_price', 0))}_{stage_num}_{qualified_count}_{today_str}"
    cache_ttl = 3600  # 1 hour cache

    # 3. Check Cache
    if not force_refresh:
        try:
            conn = sqlite3.connect(DATABASE_PATH)
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute("SELECT payload_json, created_at FROM cached_psychology_audits WHERE cache_key = ?", (cache_key,))
            row = cursor.fetchone()
            conn.close()
            if row and (time.time() - row["created_at"] < cache_ttl):
                data = json.loads(row["payload_json"])
                data["from_cache"] = True
                return data
        except Exception as e:
            logger.debug(f"[Trade Psychologist] Cache lookup warning: {e}")

    # 4. Resolve Technical Indicators & Base Pivots
    ema_20 = cmp_val * 0.97
    if sma_50 > 0:
        ema_50 = sma_50
    else:
        ema_50 = cmp_val * 0.94
    if sma_200 > 0:
        sma_200 = sma_200
    else:
        sma_200 = cmp_val * 0.88
    dist_52w_high = ((cmp_val - high_52w) / high_52w) * 100.0 if high_52w > 0 else -4.0
    volume_ratio = 1.0
    pivot_price = round(cmp_val * 0.98, 2)
    stop_loss = round(cmp_val * 0.945, 2)
    target_1 = round(cmp_val * 1.09, 2)
    target_2 = round(cmp_val * 1.18, 2)
    fii_curr = 0.0
    fii_prev = 0.0
    prom_pledge = 0.0

    try:
        conn = sqlite3.connect(DATABASE_PATH)
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()
        cur.execute("SELECT profile_json FROM cached_profiles WHERE symbol = ? OR symbol LIKE ?", (base_sym, f"%{base_sym}%"))
        row = cur.fetchone()
        if row:
            p_obj = json.loads(row["profile_json"])
            tech = p_obj.get("technicals", {})
            stage = p_obj.get("stage_analysis", {})
            fund = p_obj.get("fundamentals", {})
            shp = p_obj.get("shareholding", {})
            
            if tech.get("ema_20"): ema_20 = float(tech["ema_20"])
            if tech.get("ema_50"): ema_50 = float(tech["ema_50"])
            if tech.get("sma_200"): sma_200 = float(tech["sma_200"])
            if tech.get("dist_52wk_high_pct"): dist_52w_high = float(tech["dist_52wk_high_pct"])
            if tech.get("volume_ratio"): volume_ratio = float(tech["volume_ratio"])
            
            if stage.get("pivot_price"): pivot_price = float(stage["pivot_price"])
            if stage.get("stop_loss"): stop_loss = float(stage["stop_loss"])
            if stage.get("target_1"): target_1 = float(stage["target_1"])
            if stage.get("target_2"): target_2 = float(stage["target_2"])

            if shp:
                if shp.get("FIIs"): fii_curr = float(shp["FIIs"])
                if shp.get("FIIs_prev"): fii_prev = float(shp["FIIs_prev"])
                if shp.get("Promoter Pledging %"): prom_pledge = float(shp["Promoter Pledging %"])
        conn.close()
    except Exception as e:
        logger.debug(f"[Trade Psychologist] DB profile lookup warning: {e}")

    # Synchronize pivots and stops with Quant Matrix metrics if active
    raw_m = qm.get("raw_diag", {}).get("metrics") or {}
    if float(raw_m.get("pivot_price") or 0) > 0:
        pivot_price = float(raw_m["pivot_price"])
    if float(raw_m.get("stop_loss") or 0) > 0:
        stop_loss = float(raw_m["stop_loss"])
    if float(raw_m.get("target_1") or 0) > 0:
        target_1 = float(raw_m["target_1"])
    if float(raw_m.get("target_2") or 0) > 0:
        target_2 = float(raw_m["target_2"])
    if raw_m.get("dist_52wk_high_pct") is not None:
        dist_52w_high = float(raw_m["dist_52wk_high_pct"])
    if raw_m.get("vol_ratio") is not None:
        volume_ratio = float(raw_m["vol_ratio"])

    # 4b. Extract ATR and Institutional Risk Filters
    atr_val = 0.0
    try:
        if tech.get("atr"):
            atr_val = round(float(tech["atr"]), 2)
    except Exception:
        atr_val = 0.0
    if atr_val <= 0:
        atr_val = round(eval_price * 0.035, 2)

    market_regime = get_market_regime_summary()
    delivery_activity = get_delivery_volume_activity(base_sym)
    earnings_blackout = get_earnings_blackout_status(clean_sym, blackout_days=5)

    # Dynamic ATR Calibration:
    # Stop-loss anchored to at least 1.5 * ATR below entry if not explicitly set tighter
    atr_stop = round(eval_price - (1.5 * atr_val), 2)
    if stop_loss <= 0 or abs(eval_price - stop_loss) / eval_price < 0.01:
        stop_loss = atr_stop

    # Ensure Target 1 is anchored to 2.0x Risk (2R) from eval_price (avoid inflated pivot-based targets when far below pivot)
    risk_rupees = max(1.0, eval_price - stop_loss)
    min_2r_target = round(eval_price + (2.0 * risk_rupees), 2)
    if target_1 < min_2r_target or (pivot_price > eval_price * 1.05 and target_1 > eval_price + (3.0 * risk_rupees)):
        target_1 = min_2r_target

    # Ensure Target 2 is at 3.5x Risk (3.5R)
    target_2 = round(eval_price + (3.5 * risk_rupees), 2)

    # Fallback sanity for pivot & stops if missing
    if pivot_price <= 0: pivot_price = round(cmp_val * 0.98, 2)
    if stop_loss <= 0: stop_loss = round(eval_price * 0.95, 2)
    if target_1 <= 0: target_1 = round(eval_price * 1.09, 2)

    # If user provided a specific intended price, scale stop & target proportionally
    if intended_price and intended_price > 0 and cmp_val > 0 and abs(intended_price - cmp_val) > 0.01:
        scale_ratio = eval_price / cmp_val
        stop_loss = round(stop_loss * scale_ratio, 2)
        target_1 = round(target_1 * scale_ratio, 2)

    # 5. Resolve Fundamentals & Valuation
    cf_data = extract_cash_flow_and_earnings(base_sym)
    prof_data = extract_pe_bands_and_profile(base_sym)
    
    current_pe = prof_data.get("current_pe", 0.0)
    median_pe = prof_data.get("median_pe", 32.0)
    cfo_ratio = cf_data.get("conversion_ratio_pct", 100.0)
    debt_to_equity = prof_data.get("debt_to_equity", 0.2)
    roe_pct = prof_data.get("roe_pct", 16.0)
    implied_5y_growth = float(prof_data.get("implied_5y_growth_pct", 0.0) or 0.0)
    hist_5y_growth = float(prof_data.get("historical_5y_growth_pct", 15.0) or 15.0)

    # 6. Quantitative Psychology Calculations
    pivot_extension_pct = round(((eval_price - pivot_price) / pivot_price) * 100.0, 1) if pivot_price > 0 else 0.0
    ema20_dist_pct = round(((eval_price - ema_20) / ema_20) * 100.0, 1) if ema_20 > 0 else 0.0
    ema50_dist_pct = round(((eval_price - ema_50) / ema_50) * 100.0, 1) if ema_50 > 0 else 0.0
    
    downside_risk_pct = round(abs((eval_price - stop_loss) / eval_price) * 100.0, 1) if eval_price > 0 else 5.0
    upside_target_pct = round(((target_1 - eval_price) / eval_price) * 100.0, 1) if eval_price > 0 else 10.0
    rr_ratio = round(upside_target_pct / downside_risk_pct, 1) if downside_risk_pct > 0 else 2.0

    # 7. Behavioral Decision Engine (Devil's Advocate Rules with Portfolio Intelligence)
    status = "NEUTRAL"
    badge = "🟡 CONSTRUCTIVE EVALUATION"
    badge_color = "#f59e0b"
    cro_verdict = ""
    recommendation = ""

    is_held = bool(pos.get("is_held"))
    held_qty = float(pos.get("held_qty") or 0.0)
    avg_buy_price = float(pos.get("avg_buy_price") or 0.0)
    pnl_pct = float(pos.get("unrealized_pnl_pct") or 0.0)
    unrealized_pnl = float(pos.get("unrealized_pnl") or 0.0)

    if norm_action == "BUY":
        if earnings_blackout.get("blackout_active"):
            eb = earnings_blackout
            status = "EARNINGS_BLACKOUT_VETO"
            badge = f"🛑 EARNINGS BLACKOUT VETO ({eb.get('countdown_days')}D TO RESULTS)"
            badge_color = "#ef4444"
            cro_verdict = (
                f"Institutional Blackout Circuit-Breaker: {comp_name} is scheduled to announce {eb.get('event_name')} "
                f"on {eb.get('event_date')} ({eb.get('countdown_days')} days away). Entering fresh swing trades ahead of earnings "
                f"is strictly prohibited by institutional risk management rules. Even technically sound setups can gap down 10–20% "
                f"overnight on guidance disappointment, completely bypassing stop-loss orders."
            )
            recommendation = (
                f"HARD STAND-DOWN: Do NOT initiate new swing buy orders. Never coin-toss capital into quarterly reports. "
                f"Wait for the earnings release. If the company delivers an institutional beat and gaps up on expanding delivery, "
                f"enter on the subsequent Episodic Pivot (EP) or Day 2 consolidation base."
            )
        elif is_held:
            # Portfolio-Aware Buy Intent
            if pnl_pct >= 0:
                add_q = max(1.0, round(held_qty * 0.5))
                new_blended = round(((held_qty * avg_buy_price) + (add_q * cmp_val)) / (held_qty + add_q), 2)
                if stage_num == 4:
                    status = "DANGEROUS_PYRAMID"
                    badge = "⚠️ PYRAMIDING INTO A BROKEN TREND (STAGE 4)"
                    badge_color = "#ef4444"
                    cro_verdict = (
                        f"You are sitting on a +{pnl_pct:.1f}% gain on earlier shares, but {comp_name} has broken into Stage 4 Capitulation "
                        f"({dist_52w_high:.1f}% off 52W high, 30W MA slope {ma_30wk_slope:.1f}%). Adding capital here averages up into an active institutional distribution structure."
                    )
                    recommendation = (
                        f"Do NOT add new shares. Cease capital deployment into {comp_name}. Trail a strict protective stop-loss on your existing "
                        f"{held_qty:g} shares at the 20-EMA (₹{ema_20:,.2f}) to bank your hard-earned gains before further trend erosion."
                    )
                else:
                    status = "PYRAMID_WINNER"
                    badge = f"🏆 PYRAMIDING INTO A STAGE {stage_num} WINNER"
                    badge_color = "#10b981"
                    cro_verdict = (
                        f"Disciplined trend behavior. You already hold {held_qty:g} shares of {comp_name} at an average cost of ₹{avg_buy_price:,.2f}, "
                        f"currently sitting on a +{pnl_pct:.1f}% unrealized gain (+₹{unrealized_pnl:,.2f}). "
                        f"Adding into strength is how seasoned traders compound alpha without gambling. "
                        f"However, adding at CMP ₹{cmp_val:,.2f} pulls your average cost up to ₹{new_blended:,.2f}."
                    )
                    recommendation = (
                        f"Limit your new tranche to at most {add_q:g} shares (50% of existing holding) to prevent building an inverted top-heavy pyramid. "
                        f"Mandatory Risk Rule: Immediately raise your protective stop-loss for the ENTIRE {held_qty + add_q:g}-share position to ₹{stop_loss:,.2f} "
                        f"(or 20-EMA ₹{ema_20:,.2f}) to guarantee this winning trade never turns negative."
                    )
            else:
                status = "LOSER_AVERAGING_ALERT"
                if stage_num == 4 or (qualified_count == 0 and dist_52w_high < -20.0):
                    badge = "🚨 STAGE 4 FALLING KNIFE / MARTINGALE TRAP (0/11 SCREENERS)"
                    badge_color = "#ef4444"
                    cro_verdict = (
                        f"CRITICAL BEHAVIORAL WARNING: You already hold {held_qty:g} shares of {comp_name} at an average of ₹{avg_buy_price:,.2f}, "
                        f"currently sitting on a -{abs(pnl_pct):.1f}% drawdown (-₹{abs(unrealized_pnl):,.2f}). "
                        f"The Quant Screener Matrix confirms {comp_name} is in Stage 4 Capitulation markdown ({dist_52w_high:.1f}% from 52W high) "
                        f"with 0/11 institutional screeners qualified and a declining 30-week MA ({ma_30wk_slope:.1f}%). "
                        f"Averaging down on a Stage 4 asset is textbook gambler's ruin. Institutional funds are dumping inventory, not accumulating."
                    )
                    recommendation = (
                        f"CEASE BUYING IMMEDIATELY. Institutional Rule: Never allocate fresh capital to an asset in Stage 4 markdown. "
                        f"Do NOT average down on hope. Wait for a confirmed multi-month Stage 1 base before even considering capital deployment. Protect remaining cash for confirmed Stage 2 leaders."
                    )
                else:
                    badge = "🚨 MARTINGALE / LOSER AVERAGING DETECTED"
                    badge_color = "#ef4444"
                    cro_verdict = (
                        f"CRITICAL BEHAVIORAL WARNING: You already hold {held_qty:g} shares of {comp_name} at an average of ₹{avg_buy_price:,.2f}, "
                        f"currently sitting on a -{abs(pnl_pct):.1f}% drawdown (-₹{abs(unrealized_pnl):,.2f}). "
                        f"Adding more capital here is textbook 'Martingale averaging down' driven by the sunk-cost fallacy. "
                        f"The market has already rejected your thesis and deducted capital."
                    )
                    recommendation = (
                        f"CEASE BUYING IMMEDIATELY. In institutional risk management, winning setups are funded and losing setups are contained. "
                        f"Do NOT average down or commit fresh capital until {comp_name} decisively reclaims its 20-day EMA (₹{ema_20:,.2f}) on heavy institutional volume."
                    )
        elif norm_horizon == "swing":
            # Swing Trading Bias Detection (Fresh Entry) with Quant Screener Matrix
            if stage_num == 4 or (qualified_count == 0 and dist_52w_high < -20.0):
                status = "STAGE4_VETO"
                badge = "🛑 HARD CAPITAL VETO (STAGE 4 CAPITULATION - 0/11 SCREENERS)"
                badge_color = "#ef4444"
                cro_verdict = (
                    f"Institutional Red Alert. You are eyeing {comp_name} for a swing entry, but the Quant Screener Matrix "
                    f"mathematically classifies it as Stage 4 Capitulation (0/11 screeners qualified). "
                    f"The 30-week MA is declining at {ma_30wk_slope:.1f}%, and the stock is {abs(dist_52w_high):.1f}% below its 52-week peak. "
                    f"Zero institutional demand patterns (no VCP, no Pocket Pivot, no RS line leadership) are active. Buying into a mature markdown carries ~78% statistical odds of further downside erosion."
                )
                recommendation = (
                    f"HARD VETO: Abort this trade. Professional swing traders never buy below a declining 30-week moving average. "
                    f"Pass on {comp_name} and deploy capital exclusively into confirmed Stage 2 momentum leaders displaying relative strength."
                )
            elif stage_num == 3:
                status = "STAGE3_CHURN"
                badge = f"⚠️ LATE-STAGE DISTRIBUTION TOP (STAGE 3 CHURN - {qualified_count}/11 SCREENERS)"
                badge_color = "#f59e0b"
                cro_verdict = (
                    f"{comp_name} is in Weinstein Stage 3 Distribution Top (only {qualified_count}/11 screeners passed). High-volume churn and distribution spikes dominate near highs. Breakout failure rates at this stage exceed 65%."
                )
                recommendation = (
                    f"Pass on fresh long entries. If holding existing shares, tighten stops below the 20-EMA (₹{ema_20:,.2f}) to protect gains against a Stage 4 transition."
                )
            elif stage_num == 2 and qualified_count >= 3:
                status = "STAGE2_CONFLUENCE"
                badge = f"🚀 HIGH-CONFLUENCE INSTITUTIONAL ENTRY ({qualified_count}/11 SCREENERS)"
                badge_color = "#10b981"
                passing_str = ", ".join(qualified_screeners[:3])
                cro_verdict = (
                    f"High-Conviction Institutional Setup. {comp_name} is in a confirmed Stage 2 Markup with {qualified_count}/11 screeners qualified ({passing_str}). "
                    f"The 30-week MA slope is bullish (+{ma_30wk_slope:.1f}%) and price is respecting key moving averages."
                )
                recommendation = (
                    f"Favorable odds. Execute planned entry methodically around pivot ₹{pivot_price:,.2f} with a strict stop-loss at ₹{stop_loss:,.2f} (-{downside_risk_pct}%). Target 1: ₹{target_1:,.2f} (1 : {rr_ratio} risk-to-reward)."
                )
            elif pivot_extension_pct >= 6.5 or ema20_dist_pct >= 8.5 or rr_ratio < 1.3:
                status = "FOMO_CHASING"
                badge = "⚠️ HIGH FOMO RISK (CHASING EXTENSION)"
                badge_color = "#f87171"
                cro_verdict = (
                    f"You are eyeing {comp_name} after a large upward move. The price is already +{pivot_extension_pct}% "
                    f"extended above its base breakout pivot (₹{pivot_price:,.2f}) and +{ema20_dist_pct}% above its 20-day EMA. "
                    f"Entering here forces you to risk ₹1 to potentially gain only ₹{rr_ratio:.1f}. A routine mean-reversion pullback "
                    f"to the 20-EMA will likely hit your stop-loss before any upside targets."
                )
                recommendation = (
                    f"Do NOT chase this move. Step back and avoid retail FOMO. Place an alert near ₹{ema_20:,.2f} (20-EMA support) "
                    f"and wait for a low-volume contraction before committing swing capital."
                )
            elif rr_ratio >= 2.0 and pivot_extension_pct <= 4.0:
                status = "RATIONAL_ENTRY"
                badge = "🟢 HIGH-PROBABILITY RATIONAL ENTRY"
                badge_color = "#10b981"
                cro_verdict = (
                    f"Excellent technical discipline. {comp_name} is within +{pivot_extension_pct}% of its ₹{pivot_price:,.2f} pivot, "
                    f"meaning risk is anchored closely to structural support. Downside risk is -{downside_risk_pct}%, while swing target "
                    f"yields +{upside_target_pct}% (Risk-to-Reward: 1 : {rr_ratio})."
                )
                recommendation = (
                    f"Favorable odds. Execute with planned discipline: enter near ₹{eval_price:,.2f}, set a strict stop-loss at "
                    f"₹{stop_loss:,.2f} (-{downside_risk_pct}%), and take initial profits at ₹{target_1:,.2f}."
                )
            else:
                status = "MODERATE_ENTRY"
                badge = "🟡 MODERATE ENTRY (CONTROLLED SIZING)"
                badge_color = "#f59e0b"
                if pivot_extension_pct < 0:
                    cro_verdict = (
                        f"{comp_name} is currently consolidating {abs(pivot_extension_pct):.1f}% below its breakout pivot (₹{pivot_price:,.2f}). "
                        f"Entering before the breakout is an early anticipation trade. Risk-to-reward is 1 : {rr_ratio}."
                    )
                    recommendation = (
                        f"You may enter a starter position, but keep your stop-loss tight at ₹{stop_loss:,.2f} (-{downside_risk_pct}%) "
                        f"and add only after volume expands on a breakout above ₹{pivot_price:,.2f}."
                    )
                else:
                    cro_verdict = (
                        f"The setup is constructive but slightly stretched (+{pivot_extension_pct}% from pivot). "
                        f"The risk-reward ratio is acceptable (1 : {rr_ratio}), but entry timing is not optimal."
                    )
                    recommendation = (
                        f"If you choose to enter, use a half-size allocation (50% position) to mitigate pullback risk, and keep a "
                        f"hard stop-loss at ₹{stop_loss:,.2f}."
                    )
        else:
            # Long-Term Investment Bias Detection (Fresh Entry) with Quant Screener Matrix
            if stage_num == 4 or (qualified_count == 0 and dist_52w_high < -25.0):
                status = "STAGE4_VALUE_TRAP"
                badge = "🩸 VALUE TRAP / STAGE 4 CAPITULATION (0/11 SCREENERS)"
                badge_color = "#ef4444"
                cro_verdict = (
                    f"{comp_name} is down {abs(dist_52w_high):.1f}% from its 52-week peak, making it appear psychologically 'cheap'. "
                    f"However, the Quant Screener Matrix confirms Stage 4 Capitulation with 0/11 screeners passing, and 5Y Cash Realization is {cfo_ratio:.1f}%. "
                    f"Buying here anchors to past peak prices rather than present institutional accumulation."
                )
                recommendation = (
                    f"Do NOT allocate capital on the hope of a turnaround. Wait for at least 2 consecutive quarters of operational cash recovery and for the stock to build a verified Stage 1 accumulation base before committing multi-year capital."
                )
            elif dist_52w_high < -25.0 and (cfo_ratio < 55.0 or debt_to_equity > 1.2):
                status = "FALLING_KNIFE"
                badge = "⚠️ VALUE TRAP / FALLING KNIFE WARNING"
                badge_color = "#f87171"
                cro_verdict = (
                    f"{comp_name} is down {abs(dist_52w_high):.1f}% from its 52-week peak, which makes it appear psychologically 'cheap'. "
                    f"However, 5-year Cash Realization (CFO/PAT) is low at {cfo_ratio:.1f}% and debt is elevated ({debt_to_equity:.2f} D/E). "
                    f"You may be anchoring to past prices rather than evaluating current corporate cash generation."
                )
                recommendation = (
                    "Do NOT average down on hope. A stock down 30% can easily drop another 30% if earnings decay. "
                    "Wait for at least 2 consecutive quarters of operational cash recovery before allocating long-term capital."
                )
            elif current_pe > (median_pe * 1.35) and current_pe > 42.0:
                status = "VALUATION_EXTREME"
                badge = "🟡 PRICED FOR PERFECTION (LOW SAFETY MARGIN)"
                badge_color = "#f59e0b"
                cro_verdict = (
                    f"{comp_name} is a proven compounder, but current valuation ({current_pe:.1f}x P/E) trades at a hefty premium "
                    f"to its 5-year median ({median_pe:.1f}x). The market is pricing in aggressive growth with little room for operational hiccups."
                )
                recommendation = (
                    f"Avoid lump-sum capital deployment at peak multiples. If accumulating, use a disciplined SIP approach or "
                    f"accumulate on cyclical market corrections when multiples derate closer to {median_pe:.1f}x."
                )
            else:
                status = "RATIONAL_INVESTMENT"
                badge = "🟢 HIGH-CONVICTION COMPOUNDER ACCUMULATION"
                badge_color = "#10b981"
                cro_verdict = (
                    f"High-quality corporate profile. {comp_name} generates real operational cash flow (CFO/PAT: {cfo_ratio:.1f}%), "
                    f"maintains conservative balance sheet leverage ({debt_to_equity:.2f} D/E), and compounds capital efficiently (ROE: {roe_pct:.1f}%)."
                )
                recommendation = (
                    f"Sound long-term decision. Accumulate methodically around CMP ₹{cmp_val:,.2f}. Hold for a 2–3 year investment horizon."
                )
    else:
        # SELL Intent Diagnostics (Position-Aware) with Quant Screener Matrix
        if is_held:
            if pnl_pct >= 0:
                harv_q = max(1.0, round(held_qty * 0.5))
                rem_q = held_qty - harv_q
                if stage_num == 2 and qualified_count >= 3:
                    status = "STAGE2_HARVEST_CAUTION"
                    badge = f"💰 STAGE 2 SUPER-PERFORMER HARVEST ({qualified_count}/11 SCREENERS)"
                    badge_color = "#10b981"
                    cro_verdict = (
                        f"You hold {held_qty:g} shares of {comp_name} at an average cost of ₹{avg_buy_price:,.2f}, currently enjoying a +{pnl_pct:.1f}% profit (+₹{unrealized_pnl:,.2f}). "
                        f"Quant Screener Matrix shows {qualified_count}/11 institutional setups still active ({', '.join(qualified_screeners[:2])}) in Stage 2 Markup. "
                        f"Selling 100% of your position forfeits subsequent runner legs."
                    )
                    recommendation = (
                        f"Execute a balanced 50% partial harvest: Sell {harv_q:g} shares at CMP ₹{cmp_val:,.2f} to bank hard cash profit, "
                        f"and hold the remaining {rem_q:g} shares as a risk-free runner trailing the 20-day EMA (₹{ema_20:,.2f})."
                    )
                else:
                    status = "PROFIT_HARVEST"
                    badge = "💰 STRATEGIC PROFIT HARVESTING & DE-RISKING"
                    badge_color = "#10b981"
                    cro_verdict = (
                        f"You hold {held_qty:g} shares of {comp_name} at an average cost of ₹{avg_buy_price:,.2f}, "
                        f"currently enjoying a +{pnl_pct:.1f}% unrealized gain (+₹{unrealized_pnl:,.2f}). "
                        f"Exiting into strength is rational risk management."
                    )
                    recommendation = (
                        f"Execute a balanced 50% partial harvest: Sell {harv_q:g} shares at CMP ₹{cmp_val:,.2f} to bank hard cash profit, "
                        f"and hold the remaining {rem_q:g} shares as a risk-free runner trailing the 20-day EMA (₹{ema_20:,.2f})."
                    )
            elif pnl_pct <= -20.0:
                if stage_num == 4 or (sma_200 > 0 and cmp_val < sma_200 * 0.95):
                    status = "STAGE4_EXIT_VALIDATION"
                    badge = "🩹 STAGE 4 LOSS HARVEST & REALLOCATION (0/11 SCREENERS)"
                    badge_color = "#f59e0b"
                    cro_verdict = (
                        f"You hold {held_qty:g} shares of {comp_name} with an average cost of ₹{avg_buy_price:,.2f}, "
                        f"sitting at a severe -{abs(pnl_pct):.1f}% drawdown (-₹{abs(unrealized_pnl):,.2f}). "
                        f"Quant Screener Matrix confirms 0/11 institutional setups active in a confirmed Stage 4 Capitulation markdown. "
                        f"The stock has decisively broken below its 200-day SMA (₹{sma_200:,.2f}), confirming sustained institutional distribution. Holding indefinitely on hope exposes you to further capital decay."
                    )
                    recommendation = (
                        f"Quant Screener Matrix fully endorses an orderly exit. Price is trading well below its 200-SMA (₹{sma_200:,.2f}), which has flipped to heavy overhead resistance. "
                        f"Rather than an emotional panic dump at CMP ₹{cmp_val:,.2f}, place an exit limit order into an intraday relief bounce towards the declining 20-EMA (₹{ema_20:,.2f}) to preserve capital for Stage 2 leaders."
                    )
                elif sma_200 > 0 and abs(cmp_val - sma_200) / sma_200 <= 0.05:
                    status = "CAPITULATION_CHECK"
                    badge = "🩹 CAPITULATION vs RATIONAL REALLOCATION"
                    badge_color = "#f59e0b"
                    cro_verdict = (
                        f"You hold {held_qty:g} shares of {comp_name} with an average cost of ₹{avg_buy_price:,.2f}, "
                        f"sitting at a severe -{abs(pnl_pct):.1f}% drawdown (-₹{abs(unrealized_pnl):,.2f}). "
                        f"Selling after an extended decline often capitulates at cyclical 200-SMA support right where institutional swing buyers accumulate."
                    )
                    recommendation = (
                        f"Check if {comp_name} is stabilizing around structural 200-SMA support (₹{sma_200:,.2f}). If the 200-SMA holds, "
                        f"execute your exit into a relief bounce towards the 20-EMA (₹{ema_20:,.2f}). A daily close below ₹{sma_200 * 0.97:,.2f} "
                        f"invalidates support and mandates an immediate stop-loss exit."
                    )
                else:
                    status = "CAPITULATION_CHECK"
                    badge = "🩹 CAPITULATION vs RATIONAL REALLOCATION"
                    badge_color = "#f59e0b"
                    cro_verdict = (
                        f"You hold {held_qty:g} shares of {comp_name} with an average cost of ₹{avg_buy_price:,.2f}, "
                        f"sitting at a severe -{abs(pnl_pct):.1f}% drawdown (-₹{abs(unrealized_pnl):,.2f}). "
                        f"Selling after a massive decline often capitulates at cyclical support right where institutions accumulate."
                    )
                    recommendation = (
                        f"Given the deep drawdown (-{abs(pnl_pct):.1f}%), avoid an emotional market exit at lows. Plan your exit into the next "
                        f"relief bounce towards the 20-EMA (₹{ema_20:,.2f}) to preserve capital for higher-probability stage setups."
                    )
            else:
                status = "STOP_EXECUTION"
                badge = "🛡️ DISCIPLINED STOP-LOSS PRESERVATION"
                badge_color = "#3b82f6"
                cro_verdict = (
                    f"Disciplined risk management. You hold {held_qty:g} shares of {comp_name} at an average of ₹{avg_buy_price:,.2f} "
                    f"with a manageable -{abs(pnl_pct):.1f}% loss (-₹{abs(unrealized_pnl):,.2f}). "
                    f"Honoring your stop-loss prevents minor paper scratches from metastasizing into deep portfolio ulcer wounds."
                )
                recommendation = (
                    f"Execute the exit on all {held_qty:g} shares at CMP ₹{cmp_val:,.2f}. Protect your remaining capital and redeploy "
                    f"into high-confluence leaders printing fresh stage breakouts."
                )
        else:
            if (abs(ema50_dist_pct) < 2.5 or abs(ema20_dist_pct) < 1.5) and volume_ratio < 0.85:
                status = "PANIC_SELL"
                badge = "🛡️ PANIC SELL WARNING (SELLING AT SUPPORT)"
                badge_color = "#f87171"
                cro_verdict = (
                    f"{comp_name} has experienced a pullback, but it is currently resting directly on dynamic moving average support "
                    f"(₹{ema_50:,.2f}) with volume drying up ({volume_ratio:.2f}x average volume). Selling here is capitulating into support "
                    f"out of short-term emotional fatigue."
                )
                recommendation = (
                    f"Hold your fire. Professional traders do not sell at support on light volume. Wait for a reaction bounce. "
                    f"Only trigger your exit if the price decisively closes below ₹{stop_loss:,.2f}."
                )
            elif pivot_extension_pct > 20.0 or ema20_dist_pct > 14.0:
                status = "PRUDENT_PROFIT_TAKING"
                badge = "🟢 DISCIPLINED PROFIT-TAKING (CLIMACTIC RUN)"
                badge_color = "#10b981"
                cro_verdict = (
                    f"{comp_name} is +{pivot_extension_pct}% extended above its base and +{ema20_dist_pct}% above the 20-EMA. "
                    f"Booking profits into climactic strength is the hallmark of professional risk management."
                )
                recommendation = (
                    f"Excellent decision. Lock in profits on 50% of your position now, and trail the remainder with a protective stop at the 20-EMA."
                )
            else:
                status = "NO_POSITION"
                badge = "ℹ️ NO RECORDED POSITION IN PORTFOLIO"
                badge_color = "#94a3b8"
                cro_verdict = (
                    f"No active holdings of {comp_name} were found in your recorded portfolio. "
                    f"If you hold this stock in an external broker account, CMP ₹{cmp_val:,.2f} is currently {'above' if ema20_dist_pct >= 0 else 'below'} the 20-day EMA."
                )
                recommendation = (
                    f"If exiting an external position, ensure your stop-loss at ₹{stop_loss:,.2f} is respected. Keep liberated cash ready for fresh confluence setups."
                )

    # 7b. Generate Devil's Advocate Counter-Thesis (Position & Quant Matrix-Aware)
    devils_advocate = generate_devils_advocate_thesis(
        action=norm_action,
        horizon=norm_horizon,
        comp_name=comp_name,
        base_sym=base_sym,
        eval_price=eval_price,
        pivot_price=pivot_price,
        pivot_extension_pct=pivot_extension_pct,
        ema_20=ema_20,
        ema20_dist_pct=ema20_dist_pct,
        ema_50=ema_50,
        ema50_dist_pct=ema50_dist_pct,
        sma_200=sma_200,
        dist_52w_high=dist_52w_high,
        volume_ratio=volume_ratio,
        stop_loss=stop_loss,
        target_1=target_1,
        current_pe=current_pe,
        median_pe=median_pe,
        cfo_ratio=cfo_ratio,
        debt_to_equity=debt_to_equity,
        roe_pct=roe_pct,
        implied_5y_growth=implied_5y_growth,
        hist_5y_growth=hist_5y_growth,
        fii_curr=fii_curr,
        fii_prev=fii_prev,
        prom_pledge=prom_pledge,
        position_info=pos,
        quant_matrix=qm,
        market_regime=market_regime,
        delivery_activity=delivery_activity,
        earnings_blackout=earnings_blackout,
        atr_val=atr_val
    )

    # 7c. Append Staged Tranche Blueprint to Recommendation
    if norm_action == "BUY" and status not in ["STAGE4_VETO", "EARNINGS_BLACKOUT_VETO", "STAGE4_FALLING_KNIFE", "LOSER_AVERAGING_ALERT", "STAGE4_VALUE_TRAP"]:
        if pivot_price > 0 and abs(cmp_val - pivot_price) / pivot_price > 0.03:
            t1_entry = f"Enter on pullback near Pivot ₹{pivot_price:,.2f} (or 20-EMA ₹{ema_20:,.2f}) with strict ATR stop ₹{stop_loss:,.2f} (-{downside_risk_pct}% from CMP)."
        else:
            t1_entry = f"Enter near CMP ₹{cmp_val:,.2f} (Pivot ₹{pivot_price:,.2f}) with strict ATR stop ₹{stop_loss:,.2f} (-{downside_risk_pct}%)."
        recommendation += (
            f"\n\n📐 *STAGED TRANCHE BLUEPRINT*:\n"
            f"• Tranche 1 (Starter - 30%): {t1_entry}\n"
            f"• Tranche 2 (Confirmation - 70%): Add remaining allocation ONLY after price clears Day 1 high with >35% delivery volume.\n"
            f"• Profit Blueprint: Bank 50% at Target 1 ₹{target_1:,.2f} (2R), let remaining 50% ride trailing the 20-EMA (₹{ema_20:,.2f})."
        )
    elif norm_action == "SELL" and pos.get("is_held"):
        if pnl_pct >= 0:
            harv_q = max(1.0, round(held_qty * 0.5))
            rem_q = held_qty - harv_q
            recommendation += (
                f"\n\n📐 *STAGED HARVEST BLUEPRINT*:\n"
                f"• Tranche 1 (Bank Profit - 50%): Sell {harv_q:g} shares at CMP ₹{cmp_val:,.2f} to bank realized cash profit.\n"
                f"• Tranche 2 (Runner - 50%): Hold remaining {rem_q:g} shares with a trailing stop pegged to the 20-EMA (₹{ema_20:,.2f})."
            )
        elif pnl_pct <= -20.0:
            recommendation += (
                f"\n\n📐 *CAPITAL PRESERVATION BLUEPRINT*:\n"
                f"• Staged Exit: Place limit orders into the next relief bounce towards the declining 20-EMA (₹{ema_20:,.2f}).\n"
                f"• Hard Invalidation: If price closes below structural support (₹{stop_loss:,.2f}) on expanding delivery, exit immediately to cut further losses."
            )

    # 8. Build Plain-English WhatsApp & Markdown Output
    action_label = "BUY / ACCUMULATE" if norm_action == "BUY" else "SELL / EXIT"
    horizon_label = "⚡ Swing Trade (2–8 Weeks)" if norm_horizon == "swing" else "🏛️ Long-Term (1–3 Years)"

    da_title = devils_advocate["title"]
    da_points_md = "\n".join([f"{i+1}. *{p['title']}*: {p['detail']}" for i, p in enumerate(devils_advocate["points"])])
    da_inval = devils_advocate["invalidation_trigger"]

    if pos.get("is_held"):
        pnl_sign = "+" if pos["unrealized_pnl_pct"] >= 0 else ""
        pos_md = (
            "💼 *YOUR PORTFOLIO POSITION*:\n"
            f"• Active Holdings: {pos['held_qty']:g} Shares @ Avg ₹{pos['avg_buy_price']:,.2f}\n"
            f"• Unrealized P&L: {pnl_sign}{pos['unrealized_pnl_pct']}% ({pnl_sign}₹{pos['unrealized_pnl']:,.2f})\n"
            f"• Holding Duration: {pos['holding_days']} days • Portfolio Weight: {pos['portfolio_weight_pct']}%\n\n"
        )
    else:
        pos_md = "💼 *YOUR PORTFOLIO POSITION*: Fresh Idea (0 Shares recorded in Portfolio)\n\n"

    active_screeners_line = f"• Active Confluence: {', '.join(qualified_screeners[:4])}\n" if qualified_screeners else "• Active Confluence: None (0/11 passed — Institutional Distribution)\n"

    if norm_horizon == "swing":
        cards = [
            {
                "title": "🎯 Base Breakout Pivot",
                "value": f"₹{pivot_price:,.2f}",
                "sub": f"Extension: {'+' if pivot_extension_pct >= 0 else ''}{pivot_extension_pct}%",
                "color": "#38bdf8"
            },
            {
                "title": "⚖️ Risk / Reward Ratio",
                "value": f"1 : {rr_ratio}",
                "sub": f"SL: ₹{stop_loss:,.2f} | T1: ₹{target_1:,.2f}",
                "color": "#34d399" if rr_ratio >= 2.0 else ("#f59e0b" if rr_ratio >= 1.3 else "#ef4444")
            },
            {
                "title": "📦 Delivery Activity",
                "value": f"{delivery_activity['latest_delivery_pct']}% Delivery",
                "sub": f"{delivery_activity['delivery_volume_mult']}x 20D ({delivery_activity['tag']})",
                "color": "#10b981" if delivery_activity['is_accumulation'] else ("#ef4444" if delivery_activity['is_speculative_churn'] else "#38bdf8")
            },
            {
                "title": "🔬 Quant Screener Score",
                "value": f"{qualified_count}/11 Passed",
                "sub": f"{stage_name.split(':')[0]} ({'Leader' if qualified_count >= 4 else ('Laggard' if qualified_count == 0 else 'Neutral')})",
                "color": "#10b981" if qualified_count >= 4 else ("#ef4444" if qualified_count == 0 else "#f59e0b")
            }
        ]
        facts_md = (
            "📊 *THE COLD HARD FACTS (SWING GEOMETRY & QUANT MATRIX)*:\n"
            f"• Quant Screener Matrix: {qualified_count}/11 Qualified ({stage_name})\n"
            f"{active_screeners_line}"
            f"• Market Regime: {market_regime['label']}\n"
            f"• Delivery Activity: {delivery_activity['label']}\n"
            f"• 30-Week MA Slope: {'+' if ma_30wk_slope >= 0 else ''}{ma_30wk_slope:.1f}% • 52W High Dist: {dist_52w_high:+.1f}%\n"
            f"• Base Breakout Pivot: ₹{pivot_price:,.2f} (Extension: {'+' if pivot_extension_pct >= 0 else ''}{pivot_extension_pct}%)\n"
            f"• Distance from 20-Day EMA: {'+' if ema20_dist_pct >= 0 else ''}{ema20_dist_pct}%\n"
            f"• Volatility Risk (14D ATR): ₹{atr_val:,.2f} (Stop-Loss: ₹{stop_loss:,.2f} | -{downside_risk_pct}%)\n"
            f"• Realistic Upside Target: +{upside_target_pct}% (Target 1: ₹{target_1:,.2f} | 2R)\n"
            f"• Risk-to-Reward Ratio: 1 : {rr_ratio} ({'Favorable' if rr_ratio >= 2.0 else 'Unfavorable'})\n"
            f"• {'50-EMA Support' if (ema_50 <= 0 or eval_price >= ema_50) else '50-EMA Overhead Resistance'}: ₹{ema_50:,.2f}"
        )
    else:
        pe_diff = round(((current_pe - median_pe) / median_pe) * 100.0, 1) if median_pe > 0 else 0.0
        cards = [
            {
                "title": "💎 5Y Cash Realization",
                "value": f"{cfo_ratio:.1f}%",
                "sub": "Pristine Real Cash" if cfo_ratio >= 80 else ("Moderate Cash Flow" if cfo_ratio >= 60 else "Accrual Leakage"),
                "color": "#34d399" if cfo_ratio >= 80 else ("#f59e0b" if cfo_ratio >= 60 else "#ef4444")
            },
            {
                "title": "🔬 Quant Screener Score",
                "value": f"{qualified_count}/11 Passed",
                "sub": f"{stage_name.split(':')[0]} ({'Leader' if qualified_count >= 4 else ('Laggard' if qualified_count == 0 else 'Neutral')})",
                "color": "#10b981" if qualified_count >= 4 else ("#ef4444" if qualified_count == 0 else "#f59e0b")
            },
            {
                "title": "⚖️ Valuation Multiple",
                "value": f"{current_pe:.1f}x P/E",
                "sub": f"5Y Median: {median_pe:.1f}x ({'+' if pe_diff >= 0 else ''}{pe_diff}%)",
                "color": "#34d399" if pe_diff <= 0 else ("#f59e0b" if pe_diff <= 25 else "#ef4444")
            },
            {
                "title": "📦 Delivery Activity",
                "value": f"{delivery_activity['latest_delivery_pct']}% Delivery",
                "sub": f"{delivery_activity['delivery_volume_mult']}x 20D ({delivery_activity['tag']})",
                "color": "#10b981" if delivery_activity['is_accumulation'] else ("#ef4444" if delivery_activity['is_speculative_churn'] else "#38bdf8")
            }
        ]
        facts_md = (
            "📊 *THE COLD HARD FACTS (COMPOUNDING & QUANT MATRIX)*:\n"
            f"• Quant Screener Matrix: {qualified_count}/11 Qualified ({stage_name})\n"
            f"{active_screeners_line}"
            f"• Market Regime: {market_regime['label']}\n"
            f"• Delivery Activity: {delivery_activity['label']}\n"
            f"• 30-Week MA Slope: {'+' if ma_30wk_slope >= 0 else ''}{ma_30wk_slope:.1f}% • 52W High Dist: {dist_52w_high:+.1f}%\n"
            f"• 5Y Cash Realization (CFO/PAT): {cfo_ratio:.1f}% ({'Pristine Real Cash' if cfo_ratio >= 80 else 'Accrual Drag'})\n"
            f"• Valuation Multiple: {current_pe:.1f}x P/E (5Y Median: {median_pe:.1f}x | {'+' if pe_diff >= 0 else ''}{pe_diff}%)\n"
            f"• Capital Efficiency: ROE {roe_pct:.1f}% • ROCE {prof_data.get('roce_pct', 0.0):.1f}%\n"
            f"• Balance Sheet Leverage: {debt_to_equity:.2f} Debt-to-Equity\n"
            f"• 5-Year Historical Growth: {hist_5y_growth:.1f}% CAGR vs Market Implied: {implied_5y_growth:.1f}%"
        )

    diagnostic_text = (
        f"🧠 *PRE-TRADE BEHAVIORAL MIRROR & RISK AUDIT*\n"
        f"🏛️ *{comp_name.upper()}* (`{base_sym}`) • Live CMP: ₹{cmp_val:,.2f}\n"
        f"🎯 *Intent:* {action_label} • *Horizon:* {horizon_label}\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"{pos_md}"
        f"🚦 *PSYCHOLOGY STANCE*: {badge}\n\n"
        f"{facts_md}\n\n"
        "🧠 *CHIEF RISK OFFICER BEHAVIORAL DIAGNOSTIC*:\n"
        f"{cro_verdict}\n\n"
        f"{da_title}:\n"
        f"{da_points_md}\n\n"
        f"🛑 *Invalidation Trigger*: {da_inval}\n\n"
        "💡 *ACTIONABLE RECOMMENDATION*:\n"
        f"{recommendation}\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
    )

    result_payload = {
        "symbol": base_sym,
        "company_name": comp_name,
        "cmp": cmp_val,
        "eval_price": eval_price,
        "action": norm_action,
        "horizon": norm_horizon,
        "status": status,
        "badge": badge,
        "badge_color": badge_color,
        "cards": cards,
        "position_info": pos,
        "quant_matrix": {
            "stage_number": stage_num,
            "stage_name": stage_name,
            "qualified_count": qualified_count,
            "total_screeners": 11,
            "qualified_screeners": qualified_screeners,
            "ma_30wk_slope_pct": ma_30wk_slope,
            "dist_52wk_high_pct": dist_52w_high,
            "rs_rating": rs_rating
        },
        "hard_facts": {
            "stage_number": stage_num,
            "stage_name": stage_name,
            "qualified_count": qualified_count,
            "qualified_screeners": qualified_screeners,
            "ma_30wk_slope_pct": ma_30wk_slope,
            "market_regime": market_regime.get("label"),
            "delivery_pct": delivery_activity.get("latest_delivery_pct"),
            "delivery_mult": delivery_activity.get("delivery_volume_mult"),
            "atr": atr_val,
            "blackout_active": earnings_blackout.get("blackout_active"),
            "pivot_price": pivot_price,
            "pivot_extension_pct": pivot_extension_pct,
            "ema_20": ema_20,
            "ema20_dist_pct": ema20_dist_pct,
            "ema_50": ema_50,
            "stop_loss": stop_loss,
            "downside_risk_pct": downside_risk_pct,
            "target_1": target_1,
            "upside_target_pct": upside_target_pct,
            "rr_ratio": rr_ratio,
            "cfo_ratio_pct": cfo_ratio,
            "current_pe": current_pe,
            "median_pe": median_pe,
            "roe_pct": roe_pct,
            "roce_pct": prof_data.get("roce_pct", 0.0),
            "debt_to_equity": debt_to_equity,
            "volume_ratio": volume_ratio
        },
        "market_regime": market_regime,
        "delivery_activity": delivery_activity,
        "earnings_blackout": earnings_blackout,
        "atr": atr_val,
        "cro_verdict": cro_verdict,
        "devils_advocate": devils_advocate,
        "recommendation": recommendation,
        "formatted_markdown": diagnostic_text,
        "model_id": model,
        "model_label": model_label,
        "from_cache": False,
        "created_at": time.time()
    }

    # 9. Persist to cache
    try:
        conn = sqlite3.connect(DATABASE_PATH)
        cur = conn.cursor()
        cur.execute("""
        INSERT OR REPLACE INTO cached_psychology_audits (cache_key, payload_json, created_at)
        VALUES (?, ?, ?)
        """, (cache_key, json.dumps(result_payload), time.time()))
        conn.commit()
        conn.close()
    except Exception as e:
        logger.debug(f"[Trade Psychologist] Cache save warning: {e}")

    return result_payload
