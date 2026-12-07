"""
backend/watchlist_sentinel.py — Unified Live Market Watchlist Sentinel

Consolidates Watchlist Dip Sentinel, Intraday Surge Monitor, Per-Stock Custom Rules (🔔),
20/50/100/200 DMA & EMA crossovers, Golden/Death Cross, 52W High/Low, Volume Shocker,
RSI Extremes, and Fuzzy Conviction shifts under the single `WhatsApp Alerts: ON/OFF`
per-watchlist toggle. Groups all simultaneous triggers for a stock into ONE WhatsApp message.
"""

import asyncio
import json
import logging
import os
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd
import yfinance as yf

logger = logging.getLogger("watchlist_sentinel")

_SENTINEL_SWEEP_LOCK: Optional[asyncio.Lock] = None
_PER_STOCK_COOLDOWN_MINUTES = 45
_HIGH_PRIORITY_TRIGGER_CODES = frozenset({
    "INTRADAY_DIP",
    "INTRADAY_SURGE",
    "52W_HIGH_BREAKOUT",
    "52W_LOW_BREAKDOWN",
    "CUSTOM_PRICE_LOW",
    "CUSTOM_PRICE_HIGH",
})


def _get_sweep_lock() -> asyncio.Lock:
    global _SENTINEL_SWEEP_LOCK
    if _SENTINEL_SWEEP_LOCK is None:
        _SENTINEL_SWEEP_LOCK = asyncio.Lock()
    return _SENTINEL_SWEEP_LOCK


def _safe_float(val: Any) -> Optional[float]:
    if val is None or val == "" or val == "N/A":
        return None
    try:
        f = float(val)
        return None if pd.isna(f) else f
    except Exception:
        return None


def _calc_rsi(close: pd.Series, period: int = 14) -> Optional[float]:
    if len(close) < period + 1:
        return None
    delta = close.diff()
    gain = delta.clip(lower=0.0)
    loss = -delta.clip(upper=0.0)
    avg_gain = gain.ewm(alpha=1.0 / period, min_periods=period, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1.0 / period, min_periods=period, adjust=False).mean()
    last_loss = _safe_float(avg_loss.iloc[-1])
    last_gain = _safe_float(avg_gain.iloc[-1])
    if last_loss is None or last_gain is None:
        return None
    if last_loss == 0:
        return 100.0
    rs = last_gain / last_loss
    return round(100.0 - (100.0 / (1.0 + rs)), 1)


def _to_yf_symbol(raw_symbol: str) -> str:
    s = (raw_symbol or "").strip().upper()
    if s.endswith(".NS") or s.endswith(".BO"):
        return s
    return f"{s}.NS"


def _compute_technical_snapshot(yf_symbols: List[str]) -> Dict[str, Dict[str, Any]]:
    """
    Fetches 1Y daily OHLCV in one batch for all watchlist symbols and computes
    20/50/100/200 DMA & EMA distances + crossovers (with 0.3% noise buffer),
    Golden/Death Cross, RSI-14, Volume Ratio, Gap %, and 52W High/Low position.
    """
    if not yf_symbols:
        return {}

    unique_yf = sorted(set(yf_symbols))
    try:
        raw_df = yf.download(unique_yf, period="1y", progress=False, group_by="ticker", threads=True)
    except Exception as e:
        logger.warning(f"Sentinel batch yfinance download failed: {e}")
        return {}

    if raw_df is None or raw_df.empty:
        return {}

    is_multi = isinstance(raw_df.columns, pd.MultiIndex)
    snapshots: Dict[str, Dict[str, Any]] = {}
    periods = (20, 50, 100, 200)
    buffer_pct = 0.003  # 0.3% penetration buffer to avoid 1-tick intraday whipsaws

    for yf_sym in unique_yf:
        try:
            if is_multi:
                if yf_sym not in raw_df.columns.get_level_values(0):
                    continue
                df = raw_df[yf_sym].copy()
            else:
                df = raw_df.copy()

            df = df.dropna(subset=["Close"])
            if len(df) < 2:
                continue

            close = df["Close"].astype(float)
            open_s = df["Open"].astype(float) if "Open" in df.columns else close
            high_s = df["High"].astype(float) if "High" in df.columns else close
            low_s = df["Low"].astype(float) if "Low" in df.columns else close
            vol_s = df["Volume"].astype(float) if "Volume" in df.columns else pd.Series([0.0] * len(df), index=df.index)

            cmp = float(close.iloc[-1])
            prev_close = float(close.iloc[-2])
            open_px = float(open_s.iloc[-1])
            if cmp <= 0 or prev_close <= 0:
                continue

            day_chg = round(((cmp - prev_close) / prev_close) * 100.0, 2)
            gap_pct = round(((open_px - prev_close) / prev_close) * 100.0, 2) if open_px > 0 else 0.0

            high_52w = float(high_s.max())
            low_52w = float(low_s.min())
            if high_52w > low_52w:
                pos_52w = round(((cmp - low_52w) / (high_52w - low_52w)) * 100.0, 1)
            else:
                pos_52w = 50.0

            chg_5d: Optional[float] = None
            if len(close) >= 6:
                c5 = float(close.iloc[-6])
                if c5 > 0:
                    chg_5d = round(((cmp - c5) / c5) * 100.0, 2)

            rsi_val = _calc_rsi(close, 14)
            vol_today = float(vol_s.iloc[-1]) if len(vol_s) else 0.0
            vol_avg20 = float(vol_s.iloc[:-1].tail(20).mean()) if len(vol_s) >= 6 else float(vol_s.tail(20).mean())
            vol_ratio = round(vol_today / vol_avg20, 2) if vol_avg20 > 0 else 1.0

            sma_info: Dict[int, Dict[str, Any]] = {}
            ema_info: Dict[int, Dict[str, Any]] = {}
            ma_triggers: List[Tuple[str, str]] = []
            extra_triggers: List[Tuple[str, str]] = []

            # True 52W High Breakout / Low Breakdown (vs prior bars)
            if len(df) >= 20:
                prev_52w_high = float(high_s.iloc[:-1].max())
                prev_52w_low = float(low_s.iloc[:-1].min())
                if prev_52w_high > 0 and prev_close < prev_52w_high and cmp > prev_52w_high:
                    extra_triggers.append(("52W_HIGH_BREAKOUT", f"🏆 New 52W High Breakout (₹{cmp:,.2f} > ₹{prev_52w_high:,.2f})"))
                elif prev_52w_low > 0 and prev_close > prev_52w_low and cmp < prev_52w_low:
                    extra_triggers.append(("52W_LOW_BREAKDOWN", f"🔻 New 52W Low Breakdown (₹{cmp:,.2f} < ₹{prev_52w_low:,.2f})"))

            # 20-Day Range Breakout / Breakdown
            if len(df) >= 21:
                prev_20d_high = float(high_s.iloc[-21:-1].max())
                prev_20d_low = float(low_s.iloc[-21:-1].min())
                if prev_20d_high > 0 and prev_close <= prev_20d_high and cmp > prev_20d_high * (1.0 + buffer_pct) and day_chg >= 1.5:
                    extra_triggers.append(("BREAKOUT_20D", f"📈 20D Range Breakout (+{day_chg:.1f}% above ₹{prev_20d_high:,.1f})"))
                elif prev_20d_low > 0 and prev_close >= prev_20d_low and cmp < prev_20d_low * (1.0 - buffer_pct) and day_chg <= -1.5:
                    extra_triggers.append(("BREAKDOWN_20D", f"📉 20D Range Breakdown ({day_chg:.1f}% below ₹{prev_20d_low:,.1f})"))

            # MACD (12, 26, 9) Signal Crossover
            if len(close) >= 35:
                ema12 = close.ewm(span=12, adjust=False).mean()
                ema26 = close.ewm(span=26, adjust=False).mean()
                macd_s = ema12 - ema26
                sig_s = macd_s.ewm(span=9, adjust=False).mean()
                m_c, m_p = _safe_float(macd_s.iloc[-1]), _safe_float(macd_s.iloc[-2])
                s_c, s_p = _safe_float(sig_s.iloc[-1]), _safe_float(sig_s.iloc[-2])
                if all(v is not None for v in (m_c, m_p, s_c, s_p)):
                    if m_p <= s_p and m_c > s_c:
                        extra_triggers.append(("MACD_BULL_CROSS", "⚡ MACD Bullish Crossover"))
                    elif m_p >= s_p and m_c < s_c:
                        extra_triggers.append(("MACD_BEAR_CROSS", "⚡ MACD Bearish Crossover"))

            # 5-Day Momentum Surge / Drawdown
            if chg_5d is not None:
                if chg_5d >= 10.0:
                    extra_triggers.append(("WEEKLY_SURGE", f"🔥 5-Day Momentum Surge: +{chg_5d:.1f}%"))
                elif chg_5d <= -10.0:
                    extra_triggers.append(("WEEKLY_DRAWDOWN", f"🩸 5-Day Drawdown: {chg_5d:.1f}%"))

            for n in periods:
                if len(close) >= n:
                    sma_s = close.rolling(n).mean()
                    s_curr = _safe_float(sma_s.iloc[-1])
                    s_prev = _safe_float(sma_s.iloc[-2]) if len(sma_s) >= 2 else None
                    if s_curr and s_curr > 0:
                        dist_s = round(((cmp - s_curr) / s_curr) * 100.0, 1)
                        above_s = cmp >= s_curr
                        sma_info[n] = {"val": s_curr, "dist": dist_s, "above": above_s}
                        if s_prev and s_prev > 0:
                            if prev_close <= s_prev and cmp > s_curr * (1.0 + buffer_pct):
                                ma_triggers.append((f"DMA_{n}_ABOVE", f"📐 Crossed Above {n} DMA (+{dist_s:.1f}%)"))
                            elif prev_close >= s_prev and cmp < s_curr * (1.0 - buffer_pct):
                                ma_triggers.append((f"DMA_{n}_BELOW", f"📐 Broke Below {n} DMA ({dist_s:.1f}%)"))

                    ema_s = close.ewm(span=n, adjust=False).mean()
                    e_curr = _safe_float(ema_s.iloc[-1])
                    e_prev = _safe_float(ema_s.iloc[-2]) if len(ema_s) >= 2 else None
                    if e_curr and e_curr > 0:
                        dist_e = round(((cmp - e_curr) / e_curr) * 100.0, 1)
                        above_e = cmp >= e_curr
                        ema_info[n] = {"val": e_curr, "dist": dist_e, "above": above_e}
                        if e_prev and e_prev > 0:
                            if prev_close <= e_prev and cmp > e_curr * (1.0 + buffer_pct):
                                ma_triggers.append((f"EMA_{n}_ABOVE", f"📐 Crossed Above {n} EMA (+{dist_e:.1f}%)"))
                            elif prev_close >= e_prev and cmp < e_curr * (1.0 - buffer_pct):
                                ma_triggers.append((f"EMA_{n}_BELOW", f"📐 Broke Below {n} EMA ({dist_e:.1f}%)"))

            if len(close) >= 201:
                s50_s = close.rolling(50).mean()
                s200_s = close.rolling(200).mean()
                s50_c, s50_p = _safe_float(s50_s.iloc[-1]), _safe_float(s50_s.iloc[-2])
                s200_c, s200_p = _safe_float(s200_s.iloc[-1]), _safe_float(s200_s.iloc[-2])
                if all(v is not None for v in (s50_c, s50_p, s200_c, s200_p)):
                    if s50_p <= s200_p and s50_c > s200_c:
                        ma_triggers.append(("GOLDEN_CROSS", "✨ Golden Cross (50 DMA > 200 DMA)"))
                    elif s50_p >= s200_p and s50_c < s200_c:
                        ma_triggers.append(("DEATH_CROSS", "💀 Death Cross (50 DMA < 200 DMA)"))

            snapshots[yf_sym] = {
                "cmp": round(cmp, 2),
                "day_chg": day_chg,
                "gap_pct": gap_pct,
                "pos_52w": pos_52w,
                "rsi": rsi_val,
                "vol_ratio": vol_ratio,
                "sma": sma_info,
                "ema": ema_info,
                "ma_triggers": ma_triggers,
                "extra_triggers": extra_triggers,
            }
        except Exception:
            continue

    return snapshots


def _format_ma_strip(sma: Dict[int, Dict[str, Any]]) -> str:
    parts = []
    for n in (20, 50, 100, 200):
        info = sma.get(n)
        if not info:
            parts.append("⚪N/A")
        else:
            dot = "🟢" if info["above"] else "🔴"
            d = info["dist"]
            parts.append(f"{dot}{'+' if d >= 0 else ''}{d:.1f}%")
    return " ".join(parts)


def format_unified_sentinel_message(
    symbol: str,
    wl_name: str,
    cp: float,
    day_chg: float,
    vol_ratio: float,
    triggers: List[Tuple[str, str]],
    sma: Dict[int, Dict[str, Any]],
    rsi_val: Optional[float],
    mos_val: float,
    pos_52w: float,
    pf_pos: Optional[Dict[str, float]],
    time_str: str,
) -> str:
    """Formats all simultaneous triggers for a stock into ONE unified WhatsApp Sentinel alert."""
    src_tag = f"💼 PF | 📋 {wl_name}" if pf_pos else f"📋 {wl_name}"
    chg_s = f"{day_chg:+.2f}%"
    trig_lines = "\n".join(f"  └ {desc}" for _, desc in triggers[:6])
    if len(triggers) > 6:
        trig_lines += f"\n  └ _+{len(triggers) - 6} more trigger(s)_"

    ma_strip = _format_ma_strip(sma)
    rsi_s = f"{rsi_val:.1f}" if rsi_val is not None else "N/A"

    lines = [
        "🚨 *WATCHLIST SENTINEL ALERT*",
        f"• *Stock:* *{symbol}* ({src_tag})",
        f"• *Price:* ₹{cp:,.2f} ({chg_s}) | Vol: {vol_ratio:.1f}x",
        "• *Triggers:*",
        trig_lines,
        f"• *DMA (20·50·100·200):* {ma_strip}",
        f"• *Context:* RSI {rsi_s} | MoS {mos_val:+.1f}% | 52W Pos {pos_52w:.0f}%",
    ]
    if pf_pos and pf_pos.get("qty", 0) > 0:
        qty = pf_pos["qty"]
        avg_px = pf_pos["avg_price"]
        inv = qty * avg_px
        curr = qty * cp
        pnl = curr - inv
        pnl_pct = (pnl / inv * 100.0) if inv > 0 else 0.0
        lines.append(f"• *Position:* {qty:g} Qty @ ₹{avg_px:,.1f} | P&L: ₹{pnl:+,.0f} ({pnl_pct:+.1f}%)")

    lines.append(f"• *Time:* {time_str} IST")
    lines.append("")
    lines.append("_APEX Unified Watchlist Sentinel_")
    return "\n".join(lines)


async def sweep_unified_watchlist_sentinel(
    watchlist_id: Optional[int] = None,
    force_dispatch: bool = False,
) -> Dict[str, Any]:
    """
    Unified live-market sentinel for all watchlists with `WhatsApp Alerts: ON` (`dip_alerts_enabled = 1`).
    Serialized via an asyncio.Lock, consolidated globally across watchlists per stock,
    with 1/day per-rule deduplication and a 45-min per-stock cooldown for non-urgent triggers.
    """
    async with _get_sweep_lock():
        return await _sweep_unified_watchlist_sentinel_impl(
            watchlist_id=watchlist_id,
            force_dispatch=force_dispatch,
        )


async def _sweep_unified_watchlist_sentinel_impl(
    watchlist_id: Optional[int] = None,
    force_dispatch: bool = False,
) -> Dict[str, Any]:
    from backend.daily_wrapup import compute_active_holdings, normalize_symbol, send_whatsapp_wrapup
    from backend.main import (
        _fetch_live_watchlist_quotes,
        compute_stock_trendlyne_metrics,
        get_db,
        get_fuzzy_summary_for_symbol,
    )
    from backend.whatsapp_bot import get_stock_ground_truth

    now_ist = datetime.utcnow() + timedelta(hours=5, minutes=30)
    is_weekday = now_ist.weekday() < 5
    market_mins = now_ist.hour * 60 + now_ist.minute
    is_market_hours = is_weekday and (9 * 60 + 15 <= market_mins <= 15 * 60 + 35)
    is_opening_window = is_weekday and (9 * 60 + 15 <= market_mins <= 10 * 60 + 0)

    if not is_market_hours and not force_dispatch:
        return {"status": "skipped", "reason": "Outside live market hours (09:15 - 15:35 IST, Mon-Fri)"}

    wa_token = os.environ.get("WHATSAPP_TOKEN", "")
    wa_phone_id = os.environ.get("WHATSAPP_PHONE_ID", "")
    wa_recipient = os.environ.get("WHATSAPP_RECIPIENT", "")
    whatsapp_configured = bool(wa_token and wa_phone_id and wa_recipient)

    if not whatsapp_configured and not force_dispatch:
        return {"status": "skipped", "reason": "WhatsApp credentials not configured"}

    today_str = now_ist.strftime("%Y-%m-%d")

    with get_db() as conn:
        cursor = conn.cursor()
        if watchlist_id is not None:
            cursor.execute(
                "SELECT id, name, COALESCE(dip_alerts_enabled, 1) as dip_alerts_enabled, "
                "COALESCE(dip_threshold_pct, 3.0) as dip_threshold_pct "
                "FROM watchlists WHERE id = ?",
                (watchlist_id,),
            )
        else:
            cursor.execute(
                "SELECT id, name, COALESCE(dip_alerts_enabled, 1) as dip_alerts_enabled, "
                "COALESCE(dip_threshold_pct, 3.0) as dip_threshold_pct "
                "FROM watchlists"
            )
        all_watchlists = [dict(r) for r in cursor.fetchall()]

        # Portfolio positions map for [💼 PF] enrichment (FIFO-netted, aggregated across tranches)
        pf_map: Dict[str, Dict[str, float]] = {}
        try:
            cursor.execute("SELECT id, symbol, name, quantity, purchase_price, purchase_date, transaction_type FROM portfolio_items")
            txs = [dict(r) for r in cursor.fetchall()]
            pf_agg: Dict[str, Dict[str, float]] = {}
            for h in compute_active_holdings(txs):
                sym_b = normalize_symbol(h["symbol"]).replace(".NS", "").replace(".BO", "")
                qty_h = float(h.get("quantity") or 0.0)
                px_h = float(h.get("purchase_price") or 0.0)
                if sym_b and qty_h > 0:
                    entry = pf_agg.setdefault(sym_b, {"qty": 0.0, "cost": 0.0})
                    entry["qty"] += qty_h
                    entry["cost"] += qty_h * px_h
            for sym_b, entry in pf_agg.items():
                if entry["qty"] > 0:
                    pf_map[sym_b] = {"qty": entry["qty"], "avg_price": entry["cost"] / entry["qty"]}
        except Exception:
            pass

        wl_items_map: Dict[int, List[Dict[str, Any]]] = {}
        all_symbols: List[str] = []
        for wl in all_watchlists:
            cursor.execute(
                "SELECT symbol, name, added_price, added_date, alert_config "
                "FROM watchlist_items WHERE watchlist_id = ?",
                (wl["id"],),
            )
            rows = [dict(r) for r in cursor.fetchall()]
            wl_items_map[wl["id"]] = rows
            for r in rows:
                if r.get("symbol"):
                    all_symbols.append(r["symbol"].strip().upper())

    if not all_watchlists or not all_symbols:
        return {"status": "skipped", "reason": "No watchlist items found"}

    live_quotes = await _fetch_live_watchlist_quotes(all_symbols, now_ist)

    # Test WhatsApp Verification Mode
    if force_dispatch:
        for wl in all_watchlists:
            items = wl_items_map.get(wl["id"], [])
            if not items:
                continue
            item = items[0]
            symbol = item["symbol"].strip().upper()
            base_sym = symbol.replace(".NS", "").replace(".BO", "")
            gt = get_stock_ground_truth(symbol)
            live = live_quotes.get(symbol) or live_quotes.get(base_sym)
            cp = float(live["price"]) if (live and live.get("price", 0) > 0) else float(gt.get("ltp") or 0.0)
            chg = float(live["change_pct"]) if (live and live.get("is_today")) else float(gt.get("change_pct") or 0.0)
            dip_thresh = float(wl["dip_threshold_pct"] or 3.0)
            state_lbl = "ON" if wl["dip_alerts_enabled"] else "OFF"

            test_msg = (
                "🧪 *APEX UNIFIED WATCHLIST SENTINEL — LIVE VERIFICATION*\n\n"
                f"• *Watchlist:* {wl['name']} (`WhatsApp Alerts: {state_lbl}`)\n"
                f"• *Sample Stock:* *{symbol}* ({item.get('name') or base_sym})\n"
                f"• *Current Price:* ₹{cp:,.2f} ({chg:+.2f}% today)\n"
                f"• *Active Rules:* Flash Dip (≤ -{dip_thresh:.1f}%), Surge (≥ +4.0% + 1.5x Vol), "
                "Gap (±3%), 52W H/L (2.5%), 20/50/100/200 DMA & EMA Crosses, Golden/Death Cross, "
                "Vol Shocker (2.5x), RSI (≤30/≥75), Fuzzy Conviction & 🔔 Custom Rules\n"
                f"• *Verified At:* {now_ist.strftime('%d %b %Y, %I:%M %p')} IST\n\n"
                "_Unified Sentinel merges all triggers per stock into 1 WhatsApp alert (max 1/day per rule)._"
            )
            wa_res = await send_whatsapp_wrapup(test_msg)
            return {
                "status": "success",
                "dispatched": True,
                "sample_stock": symbol,
                "watchlist": wl["name"],
                "whatsapp_response": wa_res,
                "message": f"Unified Sentinel test alert sent for {symbol}!",
            }
        return {"status": "skipped", "reason": "No items in selected watchlist"}

    # Group items globally by base_sym across all watchlists to avoid multi-watchlist duplicates
    consolidated: Dict[str, Dict[str, Any]] = {}
    eval_yf_syms: List[str] = []

    for wl in all_watchlists:
        wl_id = wl["id"]
        wl_name = wl["name"]
        wl_enabled = bool(wl["dip_alerts_enabled"])
        dip_thresh = float(wl["dip_threshold_pct"] or 3.0)

        for item in wl_items_map.get(wl_id, []):
            symbol = item["symbol"].strip().upper()
            base_sym = symbol.replace(".NS", "").replace(".BO", "")
            yf_sym = _to_yf_symbol(symbol)

            cfg: Dict[str, Any] = {}
            if item.get("alert_config") and item["alert_config"] not in ("", "{}"):
                try:
                    cfg = json.loads(item["alert_config"])
                except Exception:
                    cfg = {}
            custom_enabled = bool(cfg and cfg.get("enabled", True))

            if not wl_enabled and not custom_enabled:
                continue

            entry = consolidated.get(base_sym)
            if entry is None:
                entry = {
                    "symbol": symbol,
                    "base_sym": base_sym,
                    "yf_sym": yf_sym,
                    "primary_wl_id": wl_id,
                    "wl_names": [],
                    "wl_enabled": False,
                    "dip_thresh": dip_thresh,
                    "added_price": item.get("added_price"),
                    "added_date": item.get("added_date") or "",
                    "custom_entries": [],
                }
                consolidated[base_sym] = entry
                eval_yf_syms.append(yf_sym)
            elif symbol.endswith(".NS") and not entry["symbol"].endswith(".NS"):
                entry["symbol"] = symbol

            if wl_enabled:
                entry["wl_enabled"] = True
                if wl_name not in entry["wl_names"]:
                    entry["wl_names"].append(wl_name)
                entry["dip_thresh"] = min(entry["dip_thresh"], dip_thresh)
            if custom_enabled:
                entry["custom_entries"].append((wl_id, item, cfg))

    if not consolidated:
        return {"status": "success", "dispatched_count": 0, "alerts": []}

    tech_snaps = await asyncio.to_thread(_compute_technical_snapshot, eval_yf_syms)

    # Pre-load today's alert history & per-stock last alert timestamps in 1 DB pass
    sent_today_keys = set()
    last_alert_ts_by_sym: Dict[str, datetime] = {}
    profiles_cache: Dict[str, Dict[str, Any]] = {}
    fuzzy_cache: Dict[str, Dict[str, Any]] = {}

    with get_db() as conn:
        cur = conn.cursor()
        for r in cur.execute(
            "SELECT symbol, alert_type, triggered_at FROM watchlist_dip_alerts_history WHERE alert_date = ?",
            (today_str,),
        ).fetchall():
            b_sym = (r["symbol"] or "").strip().upper().replace(".NS", "").replace(".BO", "")
            if not b_sym:
                continue
            sent_today_keys.add((b_sym, r["alert_type"]))
            t_raw = r["triggered_at"]
            if t_raw:
                try:
                    t_dt = datetime.fromisoformat(str(t_raw))
                    prev_dt = last_alert_ts_by_sym.get(b_sym)
                    if prev_dt is None or t_dt > prev_dt:
                        last_alert_ts_by_sym[b_sym] = t_dt
                except Exception:
                    pass

        for base_sym, entry in consolidated.items():
            sym = entry["symbol"]
            fuzzy_cache[base_sym] = get_fuzzy_summary_for_symbol(conn, sym)
            p_row = cur.execute(
                "SELECT profile_json FROM cached_profiles WHERE symbol = ? OR symbol = ?",
                (sym, base_sym),
            ).fetchone()
            if p_row and p_row["profile_json"]:
                try:
                    profiles_cache[base_sym] = json.loads(p_row["profile_json"])
                except Exception:
                    profiles_cache[base_sym] = {}

    dispatched_alerts: List[Dict[str, Any]] = []

    for base_sym, entry in consolidated.items():
        symbol = entry["symbol"]
        yf_sym = entry["yf_sym"]
        wl_id = entry["primary_wl_id"]
        wl_names = entry["wl_names"]
        wl_label = ", ".join(wl_names[:2]) + (f" +{len(wl_names) - 2}" if len(wl_names) > 2 else "")
        wl_enabled = entry["wl_enabled"]
        dip_thresh = entry["dip_thresh"]

        try:
            live = live_quotes.get(symbol) or live_quotes.get(base_sym)
            if not live or not live.get("is_today") or float(live.get("price") or 0.0) <= 0.0:
                continue

            cp = float(live["price"])
            day_chg = float(live["change_pct"])

            fz = fuzzy_cache.get(base_sym, {})
            p_json = profiles_cache.get(base_sym, {})
            tech_cache = p_json.get("technicals", {})
            added_price = float(entry.get("added_price") or cp)
            added_date = entry.get("added_date") or ""
            trend_metrics = compute_stock_trendlyne_metrics(p_json, cp, added_price, added_date)

            fair_val = float(trend_metrics.get("fair_value") or 0.0)
            mos_val = round(((fair_val - cp) / fair_val) * 100.0, 1) if fair_val > 0 else float(trend_metrics.get("mos_pct") or 0.0)

            snap = tech_snaps.get(yf_sym, {})
            sma = snap.get("sma") or {}
            rsi_val = snap.get("rsi") if snap.get("rsi") is not None else _safe_float(tech_cache.get("rsi") or tech_cache.get("rsi_14"))
            vol_ratio = float(snap.get("vol_ratio") or 1.0)
            gap_pct = float(snap.get("gap_pct") or 0.0)

            if snap.get("pos_52w") is not None:
                pos_52w = float(snap["pos_52w"])
            else:
                range52 = trend_metrics.get("range_52w", {})
                h52 = float(range52.get("high52") or 0.0)
                l52 = float(range52.get("low52") or 0.0)
                pos_52w = round(((cp - min(l52, cp)) / (max(h52, cp) - min(l52, cp))) * 100.0, 1) if h52 > l52 > 0 else 50.0

            triggers: List[Tuple[str, str]] = []
            seen_codes = set()

            def _add_trig(code: str, text: str) -> None:
                if code not in seen_codes:
                    seen_codes.add(code)
                    triggers.append((code, text))

            # --- A. Automatic Sentinel Rules (when Watchlist WhatsApp Alerts is ON) ---
            if wl_enabled:
                custom_dip_override = next(
                    (float(c["flash_dip_pct"]) for _, _, c in entry["custom_entries"] if c.get("flash_dip_pct")),
                    None,
                )
                eff_dip = custom_dip_override if custom_dip_override is not None else dip_thresh
                if day_chg <= -eff_dip:
                    _add_trig("INTRADAY_DIP", f"📉 Flash Dip: {day_chg:.2f}% today (≤ -{eff_dip:.1f}%)")

                if day_chg >= 4.0:
                    _add_trig("INTRADAY_SURGE", f"🚀 Intraday Surge: +{day_chg:.2f}% ({vol_ratio:.1f}x Vol)")

                if is_opening_window:
                    if gap_pct >= 3.0:
                        _add_trig("GAP_UP", f"⚡ Gap-Up Open: +{gap_pct:.2f}% vs prev close")
                    elif gap_pct <= -3.0:
                        _add_trig("GAP_DOWN", f"⚡ Gap-Down Open: {gap_pct:.2f}% vs prev close")

                for ex_code, ex_desc in snap.get("extra_triggers", []):
                    _add_trig(ex_code, ex_desc)

                if pos_52w >= 97.5 and "52W_HIGH_BREAKOUT" not in seen_codes:
                    _add_trig("52W_HIGH_TEST", f"🔥 Near 52W High ({pos_52w:.0f}% of 52W range)")
                elif 0.0 <= pos_52w <= 2.5 and "52W_LOW_BREAKDOWN" not in seen_codes:
                    _add_trig("52W_LOW_TEST", f"⚠️ Near 52W Low ({pos_52w:.1f}% of 52W range)")

                for ma_code, ma_desc in snap.get("ma_triggers", []):
                    _add_trig(ma_code, ma_desc)

                if vol_ratio >= 2.5 and abs(day_chg) >= 2.0:
                    _add_trig("VOL_SHOCKER", f"📊 Volume Shocker: {vol_ratio:.1f}x 20D avg ({day_chg:+.1f}%)")

                if rsi_val is not None:
                    if rsi_val <= 30.0:
                        _add_trig("RSI_OVERSOLD", f"🧠 RSI Oversold: {rsi_val:.1f} (≤ 30)")
                    elif rsi_val >= 75.0:
                        _add_trig("RSI_OVERBOUGHT", f"🧠 RSI Overbought: {rsi_val:.1f} (≥ 75)")

                fuzzy_score = float(fz.get("fuzzy_score", 0.0))
                fuzzy_rating = fz.get("fuzzy_rating", "")
                if fuzzy_score >= 70.0:
                    _add_trig("FUZZY_STRONG_BUY", f"💎 Fuzzy Strong Buy: {fuzzy_score:+.1f}% ({fuzzy_rating})")
                elif fuzzy_score <= -40.0:
                    _add_trig("FUZZY_AVOID", f"🛑 Fuzzy Avoid Warning: {fuzzy_score:+.1f}% ({fuzzy_rating})")

            # --- B. Per-Stock Custom Rules (🔔) ---
            for c_wl_id, c_item, cfg in entry["custom_entries"]:
                custom_hub_triggers: List[Tuple[str, str]] = []
                if cfg.get("price_low") is not None and float(cfg["price_low"]) > 0 and cp <= float(cfg["price_low"]):
                    t = ("CUSTOM_PRICE_LOW", f"💰 Buy Floor Hit: ₹{cp:.2f} ≤ ₹{float(cfg['price_low']):.2f}")
                    custom_hub_triggers.append(t)
                    _add_trig(*t)
                if cfg.get("price_high") is not None and float(cfg["price_high"]) > 0 and cp >= float(cfg["price_high"]):
                    t = ("CUSTOM_PRICE_HIGH", f"🎯 Profit Ceiling Hit: ₹{cp:.2f} ≥ ₹{float(cfg['price_high']):.2f}")
                    custom_hub_triggers.append(t)
                    _add_trig(*t)
                if cfg.get("entry_dip_pct") is not None and float(cfg["entry_dip_pct"]) > 0:
                    ref_px = float(cfg.get("base_price") or c_item.get("added_price") or cp)
                    since_chg = round(((cp - ref_px) / ref_px) * 100.0, 2) if ref_px > 0 else 0.0
                    eff_chg = since_chg if since_chg < 0 else day_chg
                    if eff_chg <= -float(cfg["entry_dip_pct"]):
                        t = ("CUSTOM_ENTRY_DIP", f"📉 Entry Dip: {eff_chg:.2f}% (≤ -{float(cfg['entry_dip_pct']):.1f}%)")
                        custom_hub_triggers.append(t)
                        _add_trig(*t)
                if cfg.get("mos_undervalued") and mos_val >= 15.0:
                    t = ("CUSTOM_MOS", f"💎 Deep MOS: +{mos_val:.1f}% undervalued")
                    custom_hub_triggers.append(t)
                    _add_trig(*t)
                if cfg.get("pe_compression") is not None and float(cfg["pe_compression"]) > 0:
                    pe_val = float(trend_metrics.get("pe_ratio") or 0.0)
                    if 0 < pe_val <= float(cfg["pe_compression"]):
                        t = ("CUSTOM_PE", f"💎 P/E Compression: {pe_val:.1f}x ≤ {float(cfg['pe_compression']):.1f}x")
                        custom_hub_triggers.append(t)
                        _add_trig(*t)
                if cfg.get("ma_proximity_enabled"):
                    ma_period = cfg.get("ma_period", "EMA_50")
                    ma_thresh = float(cfg.get("ma_threshold_pct") or 3.0)
                    ma_key = ma_period.lower().replace("-", "_")
                    ma_val = float(tech_cache.get(ma_key) or 0.0)
                    if ma_val > 0 and abs((cp - ma_val) / ma_val * 100.0) <= ma_thresh:
                        t = ("CUSTOM_MA_PROX", f"📐 Near {ma_period} (₹{ma_val:.2f})")
                        custom_hub_triggers.append(t)
                        _add_trig(*t)

                # Always record custom 🔔 triggers in in-app Alerts Hub even if WhatsApp toggle is OFF
                if custom_hub_triggers:
                    with get_db() as conn:
                        cur = conn.cursor()
                        for c_code, c_msg in custom_hub_triggers:
                            rule_alert_id = f"wl_{c_wl_id}_{base_sym}_{c_code.lower()}"
                            existing = cur.execute("SELECT triggered FROM alerts WHERE id = ?", (rule_alert_id,)).fetchone()
                            if not (existing and existing["triggered"] == 1):
                                t_dt = now_ist.strftime("%Y-%m-%d %H:%M")
                                cur.execute(
                                    "INSERT OR REPLACE INTO alerts (id, ticker, condition_type, operator, value, status, triggered, trigger_date, ai_context) VALUES (?, ?, ?, 'ALERT', ?, 'Triggered', 1, ?, ?)",
                                    (rule_alert_id, base_sym, c_code, str(cp), t_dt, c_msg),
                                )
                        conn.commit()

            # Respect master WhatsApp Alerts toggle for ALL WhatsApp pushes
            if not wl_enabled or not triggers:
                continue

            # Global 1/day per-(base_sym, alert_type) dedup across all watchlists
            new_triggers = [
                (code, desc) for code, desc in triggers
                if (base_sym, code) not in sent_today_keys
            ]
            if not new_triggers:
                continue

            # 45-min per-stock cooldown for non-urgent triggers (prevents 5-min back-to-back MA messages)
            last_ts = last_alert_ts_by_sym.get(base_sym)
            if last_ts is not None:
                elapsed_mins = (now_ist - last_ts).total_seconds() / 60.0
                has_urgent = any(code in _HIGH_PRIORITY_TRIGGER_CODES for code, _ in new_triggers)
                if elapsed_mins < _PER_STOCK_COOLDOWN_MINUTES and not has_urgent:
                    continue

            wa_msg = format_unified_sentinel_message(
                symbol=symbol,
                wl_name=wl_label,
                cp=cp,
                day_chg=day_chg,
                vol_ratio=vol_ratio,
                triggers=new_triggers,
                sma=sma,
                rsi_val=rsi_val,
                mos_val=mos_val,
                pos_52w=pos_52w,
                pf_pos=pf_map.get(base_sym),
                time_str=now_ist.strftime("%d %b %Y, %I:%M %p"),
            )

            wa_res = await send_whatsapp_wrapup(wa_msg)
            if not isinstance(wa_res, dict) or wa_res.get("status") != "success":
                logger.warning(f"Unified sentinel WhatsApp dispatch failed for {symbol}: {wa_res}")
                continue

            with get_db() as conn:
                cur = conn.cursor()
                for code, _ in new_triggers:
                    cur.execute(
                        "INSERT OR IGNORE INTO watchlist_dip_alerts_history "
                        "(watchlist_id, symbol, alert_type, trigger_price, change_pct, alert_date, triggered_at) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?)",
                        (wl_id, symbol, code, cp, day_chg, today_str, now_ist.isoformat()),
                    )
                    sent_today_keys.add((base_sym, code))
                conn.commit()
            last_alert_ts_by_sym[base_sym] = now_ist

            dispatched_alerts.append({
                "watchlist": wl_label,
                "symbol": symbol,
                "triggers": [c for c, _ in new_triggers],
                "price": cp,
                "change_pct": day_chg,
            })
        except Exception as item_err:
            logger.error(f"Error in unified sentinel for {symbol}: {item_err}")
            continue

    return {"status": "success", "dispatched_count": len(dispatched_alerts), "alerts": dispatched_alerts}
