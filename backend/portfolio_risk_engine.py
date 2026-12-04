"""
backend/portfolio_risk_engine.py — Institutional Capital Rotation & Portfolio Tail-Risk Engine
100% deterministic quantitative rules engine (zero LLM / zero SerpApi).
Matches the multi-section institutional caliber of trade_psychologist.py.
"""
import asyncio
import concurrent.futures
import json
import logging
import re
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
import yfinance as yf

logger = logging.getLogger("portfolio_risk_engine")


def _run_stage_diag_sync(yf_sym: str) -> Dict[str, Any]:
    """Safely invokes backend.main.get_stage_diagnostic synchronously."""
    try:
        from backend.main import get_stage_diagnostic
        try:
            res = asyncio.run(get_stage_diagnostic(yf_sym))
        except RuntimeError:
            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as ex:
                res = ex.submit(asyncio.run, get_stage_diagnostic(yf_sym)).result(timeout=20)
        if isinstance(res, dict) and res.get("status") != "error":
            return res
    except Exception as e:
        logger.debug(f"Stage diag skipped for {yf_sym}: {e}")
    return {}


def _fetch_profile_meta(b_sym: str, yf_sym: str) -> Dict[str, Any]:
    """Reads cached_profiles SQLite for sector, ROCE, P/E, DCF fair value, and company name."""
    out = {"name": b_sym, "sector": "Equities", "roce": 0.0, "pe": 0.0, "dcf": 0.0}
    try:
        from backend.whatsapp_bot import get_db
        with get_db() as conn:
            cur = conn.cursor()
            row = cur.execute(
                "SELECT profile_json FROM cached_profiles WHERE symbol = ? OR symbol = ? LIMIT 1",
                (yf_sym, b_sym),
            ).fetchone()
            if row and row[0]:
                pj = json.loads(row[0])
                funds = pj.get("fundamentals") or {}
                dcf_m = pj.get("dcf_model") or {}
                out["name"] = pj.get("company_name") or b_sym
                out["sector"] = pj.get("sector") or "Equities"
                out["roce"] = float(funds.get("roce_pct") or funds.get("roce") or 0.0)
                out["pe"] = float(funds.get("pe_ratio") or 0.0)
                out["dcf"] = float(dcf_m.get("intrinsic_value_base") or dcf_m.get("fair_value") or 0.0)
    except Exception:
        pass
    return out


def _get_holding_map() -> Dict[str, Dict[str, Any]]:
    """Loads active holdings keyed by base symbol from portfolio_items (aggregating multiple FIFO buy tranches)."""
    hmap: Dict[str, Dict[str, Any]] = {}
    try:
        from backend.whatsapp_bot import compute_active_holdings, get_db
        with get_db() as conn:
            rows = [dict(r) for r in conn.cursor().execute(
                "SELECT id, symbol, name, sector, quantity, purchase_price, purchase_date, transaction_type FROM portfolio_items"
            ).fetchall()]
        for h in compute_active_holdings(rows):
            sym = str(h.get("symbol") or "").strip().upper()
            base = sym.replace(".NS", "").replace(".BO", "")
            qty = float(h.get("quantity") or 0.0)
            px = float(h.get("purchase_price") or 0.0)
            if not base or base.startswith("TEST") or qty <= 0:
                continue
            if base not in hmap:
                merged = dict(h)
                merged["symbol"] = sym
                merged["quantity"] = qty
                merged["purchase_price"] = px
                hmap[base] = merged
            else:
                prev = hmap[base]
                old_qty = float(prev.get("quantity") or 0.0)
                old_px = float(prev.get("purchase_price") or 0.0)
                new_qty = old_qty + qty
                prev["quantity"] = new_qty
                if new_qty > 0:
                    prev["purchase_price"] = ((old_qty * old_px) + (qty * px)) / new_qty
                if (not prev.get("sector") or prev.get("sector") in ("General Equities", "Equities")) and h.get("sector"):
                    prev["sector"] = h.get("sector")
                if not prev["symbol"].endswith((".NS", ".BO")) and sym.endswith((".NS", ".BO")):
                    prev["symbol"] = sym
    except Exception:
        pass
    return hmap


def _snap_technicals(yf_sym: str, close_df: Optional[pd.DataFrame], nifty_s: Optional[pd.Series]) -> Dict[str, Any]:
    """Extracts live CMP, 14D ATR, 20/50/200 EMA, RSI, 1Y return, and Beta from 1Y closes."""
    t_yf = yf.Ticker(yf_sym)
    hist = t_yf.history(period="1y", interval="1d")
    if hist is None or hist.empty:
        return {}
    hist = hist.dropna(subset=["Close", "High", "Low"])
    hist = hist[hist["Close"] > 0]
    if len(hist) < 30:
        return {}
    close = hist["Close"].astype(float)
    high = hist["High"].astype(float)
    low = hist["Low"].astype(float)
    vol = hist["Volume"].fillna(0.0).astype(float)

    cmp_now = float(close.iloc[-1])
    prev_c = float(close.iloc[-2])
    day_chg = ((cmp_now / prev_c) - 1.0) * 100.0 if prev_c > 0 else 0.0
    try:
        from backend.websocket_server import tick_store
        ws = tick_store.get_tick(yf_sym.replace(".NS", "")) or tick_store.get_tick(yf_sym)
        if ws and float(ws.get("price") or 0.0) > 0:
            cmp_now = float(ws["price"])
            if ws.get("change_pct") is not None:
                day_chg = float(ws["change_pct"])
    except Exception:
        pass
    if day_chg == 0.0 or abs(cmp_now - float(close.iloc[-1])) < 1e-6:
        try:
            fi = t_yf.fast_info
            lp = float(getattr(fi, "last_price", 0.0) or 0.0)
            pc = float(getattr(fi, "previous_close", 0.0) or 0.0)
            if lp > 0:
                cmp_now = lp
                if pc > 0:
                    day_chg = ((lp - pc) / pc) * 100.0
        except Exception:
            pass

    ema20 = float(close.ewm(span=20, adjust=False).mean().iloc[-1])
    ema50 = float(close.ewm(span=50, adjust=False).mean().iloc[-1])
    ema200 = float(close.ewm(span=200, adjust=False).mean().iloc[-1])
    tr = pd.concat([
        high - low,
        (high - close.shift(1)).abs(),
        (low - close.shift(1)).abs(),
    ], axis=1).max(axis=1)
    atr14 = float(tr.rolling(14).mean().iloc[-1]) if len(tr) >= 14 else float(tr.mean())
    delta = close.diff()
    gain = delta.clip(lower=0).ewm(alpha=1.0 / 14.0, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1.0 / 14.0, adjust=False).mean()
    lg, ll = float(gain.iloc[-1]), float(loss.iloc[-1])
    rsi14 = 100.0 if ll == 0 else (100.0 - 100.0 / (1.0 + lg / ll))
    ret_1y = ((cmp_now / float(close.iloc[0])) - 1.0) * 100.0 if float(close.iloc[0]) > 0 else 0.0
    h52 = float(high.max())
    dist_52h = ((cmp_now / h52) - 1.0) * 100.0 if h52 > 0 else 0.0
    vol20 = float(vol.iloc[-21:-1].mean()) if len(vol) >= 21 else float(vol.mean())
    vol_ratio = (float(vol.iloc[-1]) / vol20) if vol20 > 0 else 1.0

    beta = 1.0
    if nifty_s is not None and len(nifty_s) >= 30:
        aligned = pd.concat([close.pct_change(), nifty_s.pct_change()], axis=1).dropna()
        if len(aligned) >= 30 and float(aligned.iloc[:, 1].var()) > 0:
            beta = float(aligned.iloc[:, 0].cov(aligned.iloc[:, 1]) / aligned.iloc[:, 1].var())
            beta = max(0.3, min(beta, 2.5))

    return {
        "cmp": cmp_now,
        "day_chg": day_chg,
        "ema20": ema20,
        "ema50": ema50,
        "ema200": ema200,
        "atr14": atr14,
        "rsi14": rsi14,
        "ret_1y": ret_1y,
        "dist_52h": dist_52h,
        "vol_ratio": vol_ratio,
        "beta": beta,
        "close_series": close,
    }


def evaluate_switch_audit(old_sym_in: str, new_sym_in: str) -> Dict[str, Any]:
    """
    Deterministic Capital Rotation & Opportunity-Cost Audit (SWITCH <OLD> TO <NEW>).
    """
    from backend.whatsapp_bot import resolve_company_ticker

    r_old = resolve_company_ticker(old_sym_in)
    r_new = resolve_company_ticker(new_sym_in)
    old_yf = r_old.get("yf_ticker") if r_old else f"{old_sym_in.upper()}.NS"
    new_yf = r_new.get("yf_ticker") if r_new else f"{new_sym_in.upper()}.NS"
    old_b = (r_old.get("base_symbol") if r_old else old_yf.replace(".NS", "")).upper()
    new_b = (r_new.get("base_symbol") if r_new else new_yf.replace(".NS", "")).upper()

    if old_b == new_b:
        return {"status": "error", "message": f"Cannot audit a switch between the same stock (`{old_b}`)."}

    hmap = _get_holding_map()
    held_old = hmap.get(old_b)
    held_new = hmap.get(new_b)

    # Fetch Nifty 1Y for beta + both stocks' OHLCV, stage diagnostics, and cached profiles in parallel
    nifty_s = None
    try:
        hn = yf.Ticker("^NSEI").history(period="1y", interval="1d")["Close"].dropna()
        if len(hn) >= 30:
            nifty_s = hn.astype(float)
    except Exception:
        pass

    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
        f_t1 = ex.submit(_snap_technicals, old_yf, None, nifty_s)
        f_t2 = ex.submit(_snap_technicals, new_yf, None, nifty_s)
        f_sd1 = ex.submit(_run_stage_diag_sync, old_yf)
        f_sd2 = ex.submit(_run_stage_diag_sync, new_yf)
        t1, t2 = f_t1.result(), f_t2.result()
        sd1, sd2 = f_sd1.result(), f_sd2.result()

    if not t1 or not t2:
        return {"status": "error", "message": f"Unable to fetch live technicals for `{old_b}` or `{new_b}`."}

    p1 = _fetch_profile_meta(old_b, old_yf)
    p2 = _fetch_profile_meta(new_b, new_yf)

    # 1Y correlation
    rho = 0.0
    try:
        al = pd.concat([t1["close_series"].pct_change(), t2["close_series"].pct_change()], axis=1).dropna()
        if len(al) >= 20:
            rho = float(al.iloc[:, 0].corr(al.iloc[:, 1]))
    except Exception:
        pass

    scr_short = {
        "weinstein_stage2": "Weinstein Stg2", "vcp": "VCP", "pocket_pivot": "Pocket Pivot",
        "oliver_kell": "Oliver Kell 10/20", "rs_line_new_high": "RS New High",
        "cup_with_handle": "Cup & Handle", "flat_base": "Flat Base", "three_wt": "3-Wks Tight",
        "htf": "High Tight Flag", "episodic_pivot": "Episodic Pivot", "undercut_and_rally": "Undercut & Rally",
    }

    def _sd_summary(sd: dict) -> Tuple[int, str, float, int, int, List[str]]:
        st_num = int(sd.get("stage_number") or 2)
        st_name = str(sd.get("stage_name") or f"Stage {st_num}")
        met = sd.get("metrics") or {}
        slope = float(met.get("ma_30wk_slope_pct") or 0.0)
        rs_rat = int(met.get("rs_rating") or 50)
        st_map = sd.get("screener_status") or {}
        quals = [lbl for k, lbl in scr_short.items() if (st_map.get(k) or {}).get("qualified")]
        return st_num, st_name, slope, rs_rat, len(quals), quals

    st1, stn1, slp1, rs1, sc1, q1 = _sd_summary(sd1)
    st2, stn2, slp2, rs2, sc2, q2 = _sd_summary(sd2)

    ext1_20 = ((t1["cmp"] - t1["ema20"]) / t1["ema20"] * 100.0) if t1["ema20"] > 0 else 0.0
    ext2_20 = ((t2["cmp"] - t2["ema20"]) / t2["ema20"] * 100.0) if t2["ema20"] > 0 else 0.0
    ext1_200 = ((t1["cmp"] - t1["ema200"]) / t1["ema200"] * 100.0) if t1["ema200"] > 0 else 0.0
    ext2_200 = ((t2["cmp"] - t2["ema200"]) / t2["ema200"] * 100.0) if t2["ema200"] > 0 else 0.0

    # Score upgrade edge: Stage rank + RS + 11-Screener + ROCE
    def _stage_rank(s: int) -> int:
        return {2: 4, 1: 2, 3: 1, 4: 0}.get(s, 1)

    edge_pts = (_stage_rank(st2) - _stage_rank(st1)) * 12 + (sc2 - sc1) * 6 + (rs2 - rs1) * 0.4 + (p2["roce"] - p1["roce"]) * 0.5

    # Behavioral stance classification
    if st2 == 4 or (st1 == 2 and st2 != 2):
        stance = "🔴 CAPITAL DOWNGRADE (DO NOT ROTATE)"
        cro_diag = (
            f"Behavioral trap detected: rotating out of `{old_b}` ({stn1}, RS {rs1}) into `{new_b}` ({stn2}, RS {rs2}) "
            f"weakens structural trend quality. Preserving capital in `{old_b}` or waiting in cash beats this swap."
        )
        action_rec = f"HOLD `{old_b}` (or trim only below ₹{t1['ema50']:,.0f}); skip `{new_b}` until it reclaims Stage 2 (above ₹{t2['ema200']:,.0f})."
        bp_1 = f"Hold Existing `{old_b}`: Protect downside with a strict stop below ₹{t1['ema50']:,.0f} (50 EMA)."
        bp_2 = f"Re-Entry Watch on `{new_b}`: Do not deploy until CMP reclaims 200 EMA (₹{t2['ema200']:,.0f})."
    elif ext2_20 > 12.0:
        stance = "🟡 RIGHT DIRECTION, EXTENDED ENTRY (WAIT FOR PULLBACK)"
        cro_diag = (
            f"`{new_b}` is structurally stronger ({stn2}, {sc2}/11 Quant) than `{old_b}` ({stn1}), "
            f"but `{new_b}` is already stretched {ext2_20:+.1f}% above its 20 EMA (₹{t2['ema20']:,.0f}). Rotating 100% now invites mean-reversion pain."
        )
        action_rec = f"Staged Rotation: trim 30–50% of `{old_b}` into strength, and deploy into `{new_b}` on a pullback toward ₹{t2['ema20']:,.0f}–₹{t2['cmp']:,.0f}."
        bp_1 = f"Tranche 1 (30%): Trim 30% of `{old_b}` near ₹{t1['cmp']:,.2f}; park capital for `{new_b}` pullback."
        bp_2 = f"Tranche 2 (70%): Rotate remaining 70% only when `{new_b}` tests its 20 EMA (₹{t2['ema20']:,.0f}) or consolidates."
    elif st1 in (3, 4) and ext1_200 > -3.0 and t1["rsi14"] < 35.0:
        stance = "🟡 OVERSOLD SUPPORT CAUTION (DON'T PANIC-SELL BOTTOM)"
        cro_diag = (
            f"`{old_b}` is oversold (RSI {t1['rsi14']:.0f}) right near long-term support (200 EMA: ₹{t1['ema200']:,.0f}). "
            f"Selling 100% at capitulation often misses a +5–8% relief bounce before rotating into `{new_b}`."
        )
        action_rec = f"Split Exit: rotate 50% into `{new_b}` today; sell the other 50% on a relief bounce toward 20 EMA (₹{t1['ema20']:,.0f})."
        bp_1 = f"Tranche 1 (50%): Exit half of `{old_b}` now and deploy into `{new_b}` near ₹{t2['cmp']:,.2f} (SL ₹{max(t2['cmp'] - 2.2*t2['atr14'], t2['ema50']*0.97):,.0f})."
        bp_2 = f"Tranche 2 (50%): Exit rest of `{old_b}` on bounce to ₹{t1['ema20']:,.0f} OR hard stop below ₹{t1['ema200']*0.98:,.0f}."
    elif edge_pts >= 8.0:
        stance = "🟢 HIGH-CONVICTION CAPITAL UPGRADE"
        cro_diag = (
            f"Clean institutional rotation: switching `{old_b}` ({stn1}, {sc1}/11 Quant, RS {rs1}) into `{new_b}` "
            f"({stn2}, {sc2}/11 Quant, RS {rs2}) upgrades trend velocity and institutional sponsorship without FOMO overextension ({ext2_20:+.1f}% vs 20 EMA)."
        )
        action_rec = f"Execute 2-step rotation: switch 50% immediately near ₹{t2['cmp']:,.2f}, and add remaining 50% above Day's High / 20 EMA retest (₹{t2['ema20']:,.0f})."
        bp_1 = f"Tranche 1 (50%): Exit half of `{old_b}` and deploy into `{new_b}` at ₹{t2['cmp']:,.2f} (Stop: ₹{max(t2['cmp'] - 2.2*t2['atr14'], t2['ema50']*0.97):,.0f})."
        bp_2 = f"Tranche 2 (50%): Complete switch on `{new_b}` follow-through above ₹{t2['cmp']*1.015:,.0f} or controlled retest of ₹{t2['ema20']:,.0f}."
    else:
        stance = "🟡 MARGINAL / LATERAL SWAP (VERIFY FRICTION & TAXES)"
        cro_diag = (
            f"Narrow edge ({edge_pts:+.1f} quant pts): `{old_b}` and `{new_b}` show similar medium-term profiles "
            f"(1Y Correlation: {rho:+.2f}). STCG/exit friction may outweigh a marginal switch."
        )
        action_rec = f"Only rotate if `{new_b}` triggers a fresh breakout (Vol >1.4x) or `{old_b}` loses its 50 EMA (₹{t1['ema50']:,.0f})."
        bp_1 = f"Stay Disciplined: Keep `{old_b}` while above ₹{t1['ema50']:,.0f}; avoid churning for <10% expected edge."
        bp_2 = f"Switch Trigger: Rotate 50%+ only if `{old_b}` closes below ₹{t1['ema50']:,.0f} while `{new_b}` holds > ₹{t2['ema20']:,.0f}."

    # Portfolio context line
    if held_old:
        q_o = float(held_old["quantity"])
        avg_o = float(held_old["purchase_price"])
        pnl_o = (t1["cmp"] - avg_o) * q_o
        pnl_pct_o = ((t1["cmp"] - avg_o) / avg_o * 100.0) if avg_o > 0 else 0.0
        port_line = f"Holding `{old_b}`: *{q_o:g} shares* @ Avg ₹{avg_o:,.2f} (P&L: *{'+' if pnl_o>=0 else ''}₹{pnl_o:,.0f} | {pnl_pct_o:+.1f}%*)"
    else:
        port_line = f"Hypothetical Switch (`{old_b}` not currently in active Portfolio DB)"
    if held_new:
        port_line += f" | Also hold *{held_new['quantity']:g} `{new_b}`*"

    # Devil's Advocate 3 counter-risks
    da_1 = f"1. *Correlation & Fake Diversification*: 1Y return correlation is *{rho:+.2f}*; {'both move closely together, so switching adds churn without new sector alpha.' if rho >= 0.55 else 'rotating shifts sector beta and may trigger whipsaw if the old sector mean-reverts.'}"
    da_2_tail = f"any Nifty pullback tests ₹{t2['ema20']:,.0f} first." if t2["cmp"] >= t2["ema20"] else f"20 EMA (₹{t2['ema20']:,.0f}) acts as overhead resistance first."
    da_2 = f"2. *Mean-Reversion Risk on `{new_b}`*: `{new_b}` is *{ext2_20:+.1f}%* from 20 EMA (RSI *{t2['rsi14']:.0f}*, 52W High dist *{t2['dist_52h']:+.1f}%*); {da_2_tail}"
    da_3_tail = f"exiting while it still holds above its 50 EMA (₹{t1['ema50']:,.0f}) risks cutting an intact trend too early." if t1["cmp"] >= t1["ema50"] else f"exiting before a 50 EMA (₹{t1['ema50']:,.0f}) reclaim risks selling near support."
    da_3 = f"3. *Opportunity Cost on `{old_b}`*: `{old_b}` trades *{ext1_200:+.1f}%* vs 200 EMA (ROCE *{p1['roce']:.1f}%*, 1Y *{t1['ret_1y']:+.1f}%*); {da_3_tail}"

    atr_stop_new = max(1.0, t2["cmp"] - 2.2 * t2["atr14"])
    ema50_floor_new = t2["ema50"] * 0.96
    stop_new = max(atr_stop_new, ema50_floor_new) if (t2["ema50"] > 0 and ema50_floor_new < t2["cmp"]) else atr_stop_new
    stop_lbl_new = "ATR/50EMA floor" if (t2["ema50"] > 0 and ema50_floor_new < t2["cmp"] and stop_new == ema50_floor_new) else "2.2x ATR floor"
    reclaim_old = max(t1["ema20"], t1["ema50"])
    old_inv = f"`{old_b}` holds above 20 EMA (₹{t1['ema20']:,.0f}) & breaks higher" if t1["cmp"] >= reclaim_old else f"`{old_b}` reclaims ₹{reclaim_old:,.0f} on >1.4x volume"
    inv_trigger = f"`{new_b}` closes below ₹{stop_new:,.0f} (-{abs((stop_new-t2['cmp'])/t2['cmp']*100):.1f}% {stop_lbl_new}) OR {old_inv}."

    rho_note = "Move together" if rho >= 0.65 else ("Moderate overlap" if rho >= 0.40 else "Low overlap — different drivers")
    msg = (
        f"🔄 *CAPITAL ROTATION & SWITCH AUDIT*\n"
        f"🏛️ *EXIT `{old_b}`* (₹{t1['cmp']:,.2f}) ➡️ *ENTER `{new_b}`* (₹{t2['cmp']:,.2f})\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"💼 *PORTFOLIO POSITION*: {port_line}\n\n"
        f"🚦 *ROTATION STANCE*: {stance}\n\n"
        f"📊 *HEAD-TO-HEAD QUANT DELTA (`{old_b}` ➡️ `{new_b}`):*\n"
        f"• *Life Cycle Stage*: {stn1} ➡️ *{stn2}*\n"
        f"• *11-Screener Quant*: `{sc1}/11` ➡️ *`{sc2}/11`* ({', '.join(q2[:3]) if q2 else 'No active triggers'})\n"
        f"• *RS Rating | 1Y Ret*: RS {rs1} ({t1['ret_1y']:+.1f}%) ➡️ *RS {rs2} ({t2['ret_1y']:+.1f}%)*\n"
        f"• *Quality & Valuation*: ROCE {p1['roce']:.1f}% / PE {p1['pe']:.1f}x ➡️ *ROCE {p2['roce']:.1f}% / PE {p2['pe']:.1f}x*\n"
        f"• *20-EMA Ext | RSI*: {ext1_20:+.1f}% / {t1['rsi14']:.0f} ➡️ *{ext2_20:+.1f}% / {t2['rsi14']:.0f}*\n"
        f"• *1Y Pair Correlation (ρ)*: *{rho:+.2f}* ({rho_note}) | Beta: {t1['beta']:.2f}x ➡️ {t2['beta']:.2f}x\n\n"
        f"🧠 *CHIEF RISK OFFICER DIAGNOSTIC:*\n"
        f"{cro_diag}\n\n"
        f"😈 *DEVIL'S ADVOCATE: HOW THIS SWITCH CAN BACKFIRE:*\n"
        f"{da_1}\n{da_2}\n{da_3}\n\n"
        f"🛑 *Invalidation Trigger*: {inv_trigger}\n\n"
        f"💡 *ACTIONABLE RECOMMENDATION:*\n"
        f"{action_rec}\n\n"
        f"📐 *STAGED ROTATION BLUEPRINT:*\n"
        f"• {bp_1}\n"
        f"• {bp_2}\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"_100% Deterministic Quant Audit • Shortcut: SWITCH <OLD> TO <NEW>_"
    )
    return {"status": "ok", "message": msg, "old_sym": old_b, "new_sym": new_b}


def evaluate_portfolio_stress_audit() -> Dict[str, Any]:
    """
    Deterministic Portfolio Tail-Risk, Beta Crash (-10% Nifty) & Hidden Correlation Audit (STRESS).
    """
    hmap = _get_holding_map()
    if not hmap:
        return {"status": "error", "message": "No active holdings found in your Portfolio DB to stress-test."}

    holdings = list(hmap.values())
    yf_syms = [h["symbol"] if h["symbol"].endswith((".NS", ".BO")) else f"{h['symbol']}.NS" for h in holdings]

    # Single batched 1Y download for all holdings + ^NSEI
    all_tks = list(dict.fromkeys(yf_syms + ["^NSEI"]))
    px = yf.download(all_tks, period="1y", progress=False, threads=True)
    cdf = px["Close"] if (px is not None and not px.empty and "Close" in px) else pd.DataFrame()
    nifty_s = cdf["^NSEI"].dropna().astype(float) if ("^NSEI" in cdf.columns) else pd.Series(dtype=float)

    # Parallel get_stage_diagnostic for holdings (cap 15 workers)
    sd_map: Dict[str, Dict[str, Any]] = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(10, max(1, len(yf_syms)))) as ex:
        futs = {ex.submit(_run_stage_diag_sync, tk): tk for tk in yf_syms}
        for fut in concurrent.futures.as_completed(futs):
            tk = futs[fut]
            try:
                sd_map[tk] = fut.result()
            except Exception:
                sd_map[tk] = {}

    enriched = []
    total_val = 0.0
    total_cost = 0.0
    ret_series_map: Dict[str, pd.Series] = {}

    for h, yf_tk in zip(holdings, yf_syms):
        base = yf_tk.replace(".NS", "").replace(".BO", "")
        qty = float(h["quantity"])
        buy_p = float(h["purchase_price"])
        s = cdf[yf_tk].dropna().astype(float) if (not cdf.empty and yf_tk in cdf.columns) else pd.Series(dtype=float)
        cmp_v = float(s.iloc[-1]) if len(s) >= 1 else buy_p
        sd = sd_map.get(yf_tk) or {}
        met = sd.get("metrics") or {}
        if float(met.get("current_price") or 0.0) > 0:
            cmp_v = float(met["current_price"])

        beta = 1.0
        max_dd = 0.0
        if len(s) >= 30:
            ret_series_map[base] = s.pct_change().dropna()
            max_dd = float(((s / s.cummax()) - 1.0).min() * 100.0)
            if len(nifty_s) >= 30:
                al = pd.concat([ret_series_map[base], nifty_s.pct_change().dropna()], axis=1).dropna()
                if len(al) >= 25 and float(al.iloc[:, 1].var()) > 0:
                    beta = max(0.3, min(float(al.iloc[:, 0].cov(al.iloc[:, 1]) / al.iloc[:, 1].var()), 2.5))

        val = qty * cmp_v
        cost = qty * buy_p
        total_val += val
        total_cost += cost
        st_num = int(sd.get("stage_number") or 2)
        scr_cnt = sum(1 for v in (sd.get("screener_status") or {}).values() if isinstance(v, dict) and v.get("qualified"))
        meta = _fetch_profile_meta(base, yf_tk)
        raw_sec = str(h.get("sector") or "").strip()
        sec_clean = meta["sector"] if (not raw_sec or raw_sec in ("General Equities", "Equities")) else raw_sec
        enriched.append({
            "sym": base,
            "sector": sec_clean or "Equities",
            "qty": qty,
            "val": val,
            "beta": beta,
            "max_dd": max_dd,
            "stage": st_num,
            "scr": scr_cnt,
            "cmp": cmp_v,
        })

    if total_val <= 0:
        return {"status": "error", "message": "Unable to value active portfolio holdings."}

    for e in enriched:
        e["wt"] = (e["val"] / total_val) * 100.0

    port_beta = sum((e["val"] / total_val) * e["beta"] for e in enriched)
    crash_10_pct = -10.0 * port_beta
    crash_10_rs = total_val * (crash_10_pct / 100.0)

    # Stage 3/4 exposure
    stg34 = [e for e in enriched if e["stage"] in (3, 4)]
    stg34_pct = sum(e["wt"] for e in stg34)
    stg34_sorted = sorted(stg34, key=lambda x: x["wt"], reverse=True)

    # Sector concentration
    sec_wts: Dict[str, float] = {}
    for e in enriched:
        sec_wts[e["sector"]] = sec_wts.get(e["sector"], 0.0) + e["wt"]
    top_sec, top_sec_wt = max(sec_wts.items(), key=lambda kv: kv[1])

    # Pairwise correlation clusters
    corr_pairs = []
    syms_c = [e["sym"] for e in sorted(enriched, key=lambda x: x["wt"], reverse=True) if e["sym"] in ret_series_map]
    for i in range(len(syms_c)):
        for j in range(i + 1, len(syms_c)):
            a, b = syms_c[i], syms_c[j]
            al = pd.concat([ret_series_map[a], ret_series_map[b]], axis=1).dropna()
            if len(al) >= 25:
                r = float(al.iloc[:, 0].corr(al.iloc[:, 1]))
                if r >= 0.45:
                    corr_pairs.append((r, a, b))
    corr_pairs.sort(reverse=True)

    top_wt = max(enriched, key=lambda x: x["wt"])
    high_beta_pick = max(enriched, key=lambda x: x["beta"] * x["wt"])

    # Stance & Diagnostic
    if port_beta >= 1.25 or stg34_pct >= 35.0:
        stance = "🔴 ELEVATED TAIL-RISK (DEFENSIVE TRIM NEEDED)"
        beta_note = f"Portfolio Beta is elevated at *{port_beta:.2f}x*" if port_beta >= 1.25 else f"Stage 3/4 exposure is elevated at *{stg34_pct:.1f}%* (Portfolio Beta *{port_beta:.2f}x*)"
        cro_diag = (
            f"{beta_note}, with *{stg34_pct:.1f}%* of capital sitting in Stage 3/4 regimes. "
            f"A routine -10% Nifty correction projects a *{crash_10_pct:.1f}% (₹{abs(crash_10_rs):,.0f})* drawdown."
        )
    elif top_sec_wt >= 35.0 or (corr_pairs and corr_pairs[0][0] >= 0.70):
        stance = "🟡 CONCENTRATED FACTOR / CORRELATION RISK"
        cro_diag = (
            f"Top sector (*{top_sec}*) commands *{top_sec_wt:.1f}%* of equity, and correlated pairs reduce true diversification. "
            f"Portfolio Beta sits at *{port_beta:.2f}x* (-10% Nifty impact: *{crash_10_pct:.1f}%*)."
        )
    else:
        stance = "🟢 BALANCED RISK POSTURE"
        cro_diag = (
            f"Diversified book across {len(enriched)} positions with controlled Beta (*{port_beta:.2f}x*) and "
            f"*{100.0 - stg34_pct:.1f}%* capital outside Stage 3/4 weakness."
        )

    corr_lines = (
        " | ".join(f"`{a}`↔`{b}` (*{r:+.2f}*)" for r, a, b in corr_pairs[:3])
        if corr_pairs else "No pair above ρ +0.45 (well-diversified)"
    )
    stg34_str = ", ".join(f"`{e['sym']}` ({e['wt']:.1f}%, Stg {e['stage']})" for e in stg34_sorted) if stg34_sorted else "None (0%)"

    da_1 = f"1. *Hidden Factor Overlap*: {corr_pairs[0][1] + ' & ' + corr_pairs[0][2] + f' share ρ {corr_pairs[0][0]:+.2f} correlation — in a broad sell-off they drop in lockstep.' if corr_pairs else 'Even low-correlation equities spike toward ρ > 0.70 during sharp macro liquidity shocks.'}"
    da_2 = f"2. *Stage 3/4 Drag*: *{stg34_pct:.1f}%* of capital ({stg34_str}) lacks Stage 2 institutional bid and underperforms bounces."
    da_3 = f"3. *Single-Name Shock*: `{top_wt['sym']}` represents *{top_wt['wt']:.1f}%* of book (1Y MaxDD {top_wt['max_dd']:.1f}%); an earnings miss directly hits NAV."

    msg = (
        f"🛡️ *PORTFOLIO TAIL-RISK & STRESS AUDIT*\n"
        f"💼 *Active Book*: {len(enriched)} Stocks | Valuation: *₹{total_val:,.0f}*\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"🚦 *RISK OFFICER STANCE*: {stance}\n\n"
        f"📊 *COLD HARD RISK GEOMETRY:*\n"
        f"• *Portfolio Weighted Beta*: *{port_beta:.2f}x* vs Nifty 50\n"
        f"• *-10% Nifty Crash Sim*: *{crash_10_pct:.1f}%* (*-₹{abs(crash_10_rs):,.0f}* est. drop if Nifty falls 10%, based on {port_beta:.2f}x Beta)\n"
        f"• *Stage 3/4 Capital at Risk*: *{stg34_pct:.1f}%* ({stg34_str})\n"
        f"• *Top Sector Concentration*: *{top_sec}* (*{top_sec_wt:.1f}%* weight)\n"
        f"• *Largest Position*: `{top_wt['sym']}` (*{top_wt['wt']:.1f}%* | Beta {top_wt['beta']:.2f}x)\n"
        f"• *Correlated Clusters (ρ)*: {corr_lines}\n\n"
        f"🧠 *CHIEF RISK OFFICER DIAGNOSTIC:*\n"
        f"{cro_diag}\n\n"
        f"😈 *DEVIL'S ADVOCATE: 3 HIDDEN CRASH VULNERABILITIES:*\n"
        f"{da_1}\n{da_2}\n{da_3}\n\n"
        f"📐 *DE-RISKING & REBALANCE BLUEPRINT:*\n"
        f"• *Priority 1 (Weak Stages)*: Audit `{stg34_sorted[0]['sym']}` (Stg {stg34_sorted[0]['stage']}, {stg34_sorted[0]['wt']:.1f}% wt) — trim if below 50/200 EMA.\n" if stg34_sorted else "• *Priority 1 (Weak Stages)*: 0% in Stage 3/4 — maintain trailing 20 EMA stops.\n"
    )
    msg += (
        f"• *Priority 2 (Beta/Overlap)*: Trim 20–30% in high-beta `{high_beta_pick['sym']}` (Beta {high_beta_pick['beta']:.2f}x) if Nifty VIX > 18.\n"
        f"• *Priority 3 (Concentration)*: Cap any single sector (*{top_sec}* {top_sec_wt:.1f}%) below 30% on future additions.\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"_100% Deterministic Quant Audit • Shortcut: STRESS | RISK AUDIT_"
    )

    # Full per-script coverage matrix (100% of active holdings, sorted by weight)
    enriched_sorted = sorted(enriched, key=lambda x: x["wt"], reverse=True)
    stg_summary = []
    for st in (1, 2, 3, 4):
        st_items = [e for e in enriched_sorted if e["stage"] == st]
        if st_items:
            st_wt = sum(e["wt"] for e in st_items)
            stg_summary.append(f"Stg {st}: *{st_wt:.1f}%* ({len(st_items)})")

    matrix_lines = [
        f"📋 *FULL BOOK RISK MATRIX ({len(enriched_sorted)}/{len(enriched_sorted)} SCRIPTS)*",
        f"📊 *Stage Split*: {' | '.join(stg_summary)}",
        "━━━━━━━━━━━━━━━━━━━━",
    ]
    for idx, e in enumerate(enriched_sorted, 1):
        st_icon = "🚀" if e["stage"] == 2 else ("🟡" if e["stage"] == 1 else ("🟠" if e["stage"] == 3 else "🔴"))
        matrix_lines.append(
            f"{idx}. `{e['sym']}` (*{e['wt']:.1f}%* | ₹{e['val']:,.0f}) — {st_icon} Stg {e['stage']} | {e['scr']}/11 | β {e['beta']:.2f}x | DD {e['max_dd']:.1f}% | {e['sector']}"
        )
    matrix_lines.append("━━━━━━━━━━━━━━━━━━━━")
    matrix_lines.append(f"_Total Weight Checked: *{sum(e['wt'] for e in enriched_sorted):.1f}%* across {len(enriched_sorted)} scripts_")
    matrix_msg = "\n".join(matrix_lines)

    return {
        "status": "ok",
        "message": msg,
        "matrix_message": matrix_msg,
        "top_trim": stg34_sorted[0]["sym"] if stg34_sorted else high_beta_pick["sym"],
    }


def evaluate_rescue_audit(
    symbol_in: str,
    avg_price_override: Optional[float] = None,
    qty_override: Optional[float] = None,
) -> Dict[str, Any]:
    """
    RESCUE <SYMBOL> [AVG_PRICE] [QTY]:
    100% deterministic Underwater Position Rescue & Averaging Simulator.
    """
    from backend.whatsapp_bot import resolve_company_ticker

    res = resolve_company_ticker(symbol_in)
    yf_sym = res.get("yf_ticker") if res else f"{symbol_in.upper()}.NS"
    b_sym = (res.get("base_symbol") if res else yf_sym.replace(".NS", "")).upper()

    hmap = _get_holding_map()
    held = hmap.get(b_sym)

    nifty_s = None
    try:
        hn = yf.Ticker("^NSEI").history(period="1y", interval="1d")["Close"].dropna()
        if len(hn) >= 30:
            nifty_s = hn.astype(float)
    except Exception:
        pass

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
        f_t = ex.submit(_snap_technicals, yf_sym, None, nifty_s)
        f_sd = ex.submit(_run_stage_diag_sync, yf_sym)
        t = f_t.result()
        sd = f_sd.result()

    if not t:
        return {"status": "error", "message": f"Unable to fetch live market data for `{b_sym}`."}

    p_meta = _fetch_profile_meta(b_sym, yf_sym)
    cmp_v = t["cmp"]
    avg_p = float(avg_price_override) if (avg_price_override and avg_price_override > 0) else (float(held["purchase_price"]) if held else 0.0)
    qty = float(qty_override) if (qty_override and qty_override > 0) else (float(held["quantity"]) if held else 100.0)
    if avg_p <= 0:
        return {"status": "error", "message": f"`{b_sym}` is not in your Portfolio DB. Pass your buy price: `RESCUE {b_sym} <AVG_PRICE>`."}

    st_num = int(sd.get("stage_number") or 2)
    st_name = str(sd.get("stage_name") or f"Stage {st_num}")
    met = sd.get("metrics") or {}
    rs_rat = int(met.get("rs_rating") or 50)
    st_map = sd.get("screener_status") or {}
    scr_cnt = sum(1 for v in st_map.values() if isinstance(v, dict) and v.get("qualified"))

    pnl_rs = (cmp_v - avg_p) * qty
    pnl_pct = ((cmp_v - avg_p) / avg_p) * 100.0
    bounce_needed = ((avg_p / cmp_v) - 1.0) * 100.0 if cmp_v < avg_p else 0.0

    # 3-Scenario Breakeven Math (0.5x add, 1.0x add, Reclaim trigger)
    new_avg_half = (avg_p * qty + cmp_v * (qty * 0.5)) / (qty * 1.5)
    bnc_half = max(0.0, ((new_avg_half / cmp_v) - 1.0) * 100.0)
    cap_half = cmp_v * (qty * 0.5)

    new_avg_full = (avg_p + cmp_v) / 2.0
    bnc_full = max(0.0, ((new_avg_full / cmp_v) - 1.0) * 100.0)
    cap_full = cmp_v * qty

    if cmp_v < t["ema20"]:
        if t["ema50"] >= t["ema20"]:
            reclaim_px = t["ema50"]
            reclaim_lbl = "50 EMA"
        else:
            reclaim_px = t["ema20"]
            reclaim_lbl = "20 EMA"
    else:
        reclaim_px = cmp_v * 1.01
        reclaim_lbl = "+1% confirmation"
    reclaim_cap_half = reclaim_px * (qty * 0.5)
    dcf_val = p_meta["dcf"]
    dcf_gap = ((dcf_val - cmp_v) / cmp_v * 100.0) if dcf_val > 0 else 0.0
    ext_200 = ((cmp_v - t["ema200"]) / t["ema200"] * 100.0) if t["ema200"] > 0 else 0.0
    atr_floor = max(1.0, cmp_v - 2.2 * t["atr14"])
    ema200_floor = t["ema200"] * 0.95
    stop_floor = max(atr_floor, ema200_floor) if (t["ema200"] > 0 and ema200_floor < cmp_v) else atr_floor
    stop_floor_lbl = "2.2x ATR / 200 EMA floor" if (t["ema200"] > 0 and ema200_floor < cmp_v and stop_floor == ema200_floor) else "2.2x ATR floor"

    if cmp_v >= avg_p:
        stance = "🟢 POSITION IN PROFIT (NO RESCUE NEEDED)"
        cro_diag = (
            f"You are up *{pnl_pct:+.1f}%* (*+₹{pnl_rs:,.0f}*) on `{b_sym}` ({st_name}, {scr_cnt}/11 Quant). "
            f"Focus on trailing profits near the 20 EMA (₹{t['ema20']:,.0f}) or 50 EMA (₹{t['ema50']:,.0f}) rather than rescue sizing."
        )
        action_rec = f"HOLD & TRAIL: Set trailing stop near ₹{t['ema20']:,.0f} (20 EMA) or ₹{t['ema50']:,.0f} (50 EMA)."
        bp_1 = f"Protect Gains: Trail stop-loss just below 20 EMA (₹{t['ema20']:,.0f})."
        bp_2 = f"Pyramiding Only: Add only on fresh 11-Screener breakout above 52W pivot."
    elif st_num == 4 or (cmp_v < t["ema200"] and t["rsi14"] < 40.0):
        stance = "🔴 STAGE 4 / FALLING KNIFE (DO NOT AVERAGE DOWN)" if st_num == 4 else "🔴 WEAK TREND / BELOW 200 EMA (DO NOT AVERAGE DOWN)"
        trap_reason = "Averaging down into Stage 4 decline compounds losses instead of fixing them." if st_num == 4 else "Averaging down while price is weak below the 200 EMA compounds losses instead of confirming a bottom."
        cro_diag = (
            f"Behavioral trap alert: `{b_sym}` is in *{st_name}* (*{ext_200:+.1f}%* below 200 EMA ₹{t['ema200']:,.0f}, RSI *{t['rsi14']:.0f}*, {scr_cnt}/11 Quant). "
            f"{trap_reason}"
        )
        action_rec = f"FREEZE NEW CAPITAL: Do NOT average at ₹{cmp_v:,.2f}. Wait for a 20 EMA reclaim (> ₹{t['ema20']:,.0f}) OR run `SWITCH {b_sym} TO <LEADER>`."
        bp_1 = f"Rule 1 (Stop Bleeding): Add ₹0 while CMP stays below 20 EMA (₹{t['ema20']:,.0f}) & 50 EMA (₹{t['ema50']:,.0f})."
        bp_2 = f"Rule 2 (Reclaim or Exit): Only add 0.5x (+{qty*0.5:g} sh ≈ ₹{reclaim_cap_half:,.0f}) AFTER daily close > ₹{reclaim_px:,.0f}; cut if it loses ₹{stop_floor:,.0f}."
    elif st_num == 2 and p_meta["roce"] >= 12.0:
        stance = "🟢 QUALITY STAGE 2 PULLBACK (STAGGERED RESCUE ALLOWED)"
        cro_diag = (
            f"`{b_sym}` remains in *{st_name}* (RS {rs_rat}, {scr_cnt}/11 Quant, ROCE *{p_meta['roce']:.1f}%*) despite your *{pnl_pct:+.1f}%* drawdown. "
            f"Adding 0.5x near support drops breakeven from ₹{avg_p:,.0f} to ₹{new_avg_half:,.0f} (bounce needed: *{bnc_half:.1f}%* vs {bounce_needed:.1f}%)."
        )
        action_rec = f"Staggered 0.5x Rescue: Deploy ₹{cap_half:,.0f} ({qty*0.5:g} sh) only on reversal close above ₹{t['ema20']:,.0f} or near 50 EMA (₹{t['ema50']:,.0f})."
        bp_1 = f"Tranche 1 (0.5x = ₹{cap_half:,.0f}): Add {qty*0.5:g} shares near 50 EMA (₹{t['ema50']:,.0f}) -> new avg ₹{new_avg_half:,.0f}."
        bp_2 = f"Hard Risk Cap: Keep strict stop below ₹{stop_floor:,.0f} (200 EMA / ATR floor) so portfolio exposure stays capped."
    else:
        stance = "🟡 BASING / TRANSITION REGIME (AWAIT RECLAIM TRIGGER)"
        cro_diag = (
            f"`{b_sym}` is in *{st_name}* (RSI *{t['rsi14']:.0f}*, {ext_200:+.1f}% vs 200 EMA, {scr_cnt}/11 Quant). "
            f"Price has not confirmed an upward turn yet — averaging prematurely ties up capital in dead money."
        )
        action_rec = f"WAIT FOR CONFIRMATION: Hold existing {qty:g} shares; add 0.5x only once `{b_sym}` closes above ₹{reclaim_px:,.0f}."
        bp_1 = f"Hold Existing: Keep {qty:g} shares (Breakeven needs +{bounce_needed:.1f}%)."
        bp_2 = f"Trigger Entry: Deploy ₹{cap_half:,.0f} ({qty*0.5:g} sh) only on close > ₹{reclaim_px:,.0f} with >1.3x volume."

    port_src = f"Portfolio DB ({qty:g} sh @ ₹{avg_p:,.2f})" if held else f"Manual Input ({qty:g} sh @ ₹{avg_p:,.2f})"
    if cmp_v >= avg_p:
        da_1 = f"1. *Gave Back Gains Trap*: Without a trailing stop near 20 EMA (₹{t['ema20']:,.0f}), a +{pnl_pct:.1f}% winner can turn flat in a market pullback."
        da_2 = f"2. *Stage Lag Risk*: `{b_sym}` is in {st_name} ({scr_cnt}/11 Quant); watch if capital could compound faster in a Stage 2 breakout leader."
        da_3 = f"3. *ATR Downside Risk*: 14D ATR is ₹{t['atr14']:.1f}; a 2.2x ATR swing tests ₹{max(0.0, cmp_v - 2.2*t['atr14']):,.0f}."
    else:
        da_1 = f"1. *Sunk-Cost Fallacy*: Lowering your average from ₹{avg_p:,.0f} to ₹{new_avg_full:,.0f} still doubles your rupee risk (*+₹{cap_full:,.0f}* deployed) in a stock that already broke trend."
        da_2 = f"2. *Dead-Money Opportunity Cost*: Recovery requires *+{bounce_needed:.1f}%* (or *+{bnc_half:.1f}%* after 0.5x add); Stage 2 leaders can compound faster over the same window."
        da_3 = f"3. *ATR Downside Risk*: 14D ATR is ₹{t['atr14']:.1f}; a 2.2x ATR swing tests ₹{max(0.0, cmp_v - 2.2*t['atr14']):,.0f} if Nifty weakens."

    inv_trig = f"`{b_sym}` closes below ₹{stop_floor:,.0f} ({stop_floor_lbl}) OR fails to reclaim ₹{reclaim_px:,.0f} within 15 sessions."

    pnl_emoji = "📈" if pnl_rs >= 0 else "📉"
    msg = (
        f"🚑 *POSITION RESCUE & AVERAGING AUDIT*\n"
        f"🏛️ *{p_meta['name'].upper()}* (`{b_sym}`) • Live CMP: *₹{cmp_v:,.2f}* ({t['day_chg']:+.1f}%)\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"💼 *POSITION*: {port_src}\n"
        f"{pnl_emoji} *UNREALIZED P&L*: *{'+' if pnl_rs>=0 else ''}₹{pnl_rs:,.0f}* (*{pnl_pct:+.1f}%*) | Bounce to BE: *+{bounce_needed:.1f}%*\n\n"
        f"🚦 *RESCUE STANCE*: {stance}\n\n"
        f"📊 *COLD HARD QUANT GEOMETRY:*\n"
        f"• *Stage & Quant*: {st_name} | *11-Screener*: `{scr_cnt}/11` | *RS*: {rs_rat}\n"
        f"• *MAs & RSI*: 20 EMA ₹{t['ema20']:,.0f} | 50 EMA ₹{t['ema50']:,.0f} | 200 EMA ₹{t['ema200']:,.0f} ({ext_200:+.1f}%) | RSI *{t['rsi14']:.0f}*\n"
        f"• *Fundamentals*: ROCE *{p_meta['roce']:.1f}%* | P/E *{p_meta['pe']:.1f}x*" + (f" | Base DCF ₹{dcf_val:,.0f} ({dcf_gap:+.1f}%)" if dcf_val > 0 else "") + "\n\n"
        f"🧮 *AVERAGING BREAKEVEN SCENARIOS (HOW AVERAGING HELPS):*\n"
        f"• *Buy Half Again (+{qty*0.5:g} sh = ₹{cap_half:,.0f})*: Lowers avg ₹{avg_p:,.0f} ➡️ *₹{new_avg_half:,.0f}* (needs *+{bnc_half:.1f}%* instead of +{bounce_needed:.1f}% to break even)\n"
        f"• *Double Qty (+{qty:g} sh = ₹{cap_full:,.0f})*: Lowers avg ₹{avg_p:,.0f} ➡️ *₹{new_avg_full:,.0f}* (needs *+{bnc_full:.1f}%* to break even)\n"
        f"• *Safer Wait Rule*: Don't add yet — wait until price closes above *₹{reclaim_px:,.0f}* ({reclaim_lbl}) to confirm trend reversal\n\n"
        f"🧠 *CHIEF RISK OFFICER DIAGNOSTIC:*\n"
        f"{cro_diag}\n\n"
        f"😈 *DEVIL'S ADVOCATE: 3 AVERAGING TRAPS TO AVOID:*\n"
        f"{da_1}\n{da_2}\n{da_3}\n\n"
        f"🛑 *Invalidation Trigger*: {inv_trig}\n\n"
        f"💡 *ACTIONABLE RECOMMENDATION:*\n"
        f"{action_rec}\n\n"
        f"📐 *STAGED RESCUE BLUEPRINT:*\n"
        f"• {bp_1}\n"
        f"• {bp_2}\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"_100% Deterministic Quant Audit • Shortcut: RESCUE <SYM> [AVG_PRICE]_"
    )
    return {"status": "ok", "message": msg, "symbol": b_sym, "reclaim_px": round(reclaim_px, 2)}


def evaluate_earnings_watch(symbol_in: Optional[str] = None, horizon: str = "swing") -> Dict[str, Any]:
    """
    EARNINGS WATCH [SYMBOL] [INVEST|SWING]:
    - No symbol: Fast Pre-Earnings Risk Audit across Active Portfolio Holdings ONLY.
    - With symbol: Deep Single-Stock Pre-Earnings Risk & 4Q Trajectory Audit (Swing 2-8W or Investor 1-3Y).
    """
    from backend.whatsapp_bot import get_db, resolve_company_ticker
    h_mode = "invest" if str(horizon or "").lower().strip() in ("invest", "investor", "lt", "long", "1-3y") else "swing"

    def _parse_4q_fs(fs: dict) -> Dict[str, Any]:
        out = {"sales_yoy": 0.0, "pat_yoy": 0.0, "opm_now": 0.0, "opm_bps": 0.0, "latest_q": "N/A"}
        if not isinstance(fs, dict):
            return out
        q = fs.get("quarters") or {}
        hdrs = [ " ".join(str(h).split()) for h in (q.get("headers") or []) if str(h).strip() ]
        if hdrs:
            out["latest_q"] = hdrs[-2] if (len(hdrs) >= 2 and hdrs[-1].lower() == "ttm") else hdrs[-1]
        for row in (q.get("rows") or []):
            lbl = str(row.get("label") or "").lower()
            vals = row.get("values") or []
            nums = []
            for v in vals:
                try:
                    nums.append(float(str(v).replace(",", "").replace("%", "").strip()))
                except Exception:
                    nums.append(0.0)
            if len(nums) >= 5:
                if (lbl.startswith("sales") or lbl.startswith("revenue")) and out["sales_yoy"] == 0.0 and nums[-5] > 0:
                    out["sales_yoy"] = (nums[-1] / nums[-5] - 1.0) * 100.0
                elif lbl.startswith("net profit") and out["pat_yoy"] == 0.0 and nums[-5] != 0:
                    out["pat_yoy"] = ((nums[-1] - nums[-5]) / abs(nums[-5])) * 100.0
                elif lbl.startswith("opm") and out["opm_now"] == 0.0:
                    out["opm_now"] = nums[-1]
                    out["opm_bps"] = (nums[-1] - nums[-5]) * 100.0
        return out

    def _get_4q_traj(b_sym: str, allow_live_fetch: bool = False) -> Dict[str, Any]:
        cached_fs = None
        is_fresh = False
        try:
            with get_db() as conn:
                r = conn.cursor().execute(
                    "SELECT data_json, (julianday('now') - julianday(last_updated)) AS age_days "
                    "FROM cached_financial_statements WHERE symbol IN (?, ?) "
                    "ORDER BY CASE WHEN view = 'consolidated' THEN 1 ELSE 2 END, last_updated DESC LIMIT 1",
                    (b_sym, f"{b_sym}.NS"),
                ).fetchone()
                if r and r[0]:
                    cached_fs = json.loads(r[0])
                    age_days = float(r[1]) if r[1] is not None else 999.0
                    has_rows = bool((cached_fs.get("quarters") or {}).get("rows"))
                    is_fresh = has_rows and age_days <= 3.0
        except Exception:
            pass

        if is_fresh and cached_fs:
            return _parse_4q_fs(cached_fs)

        if allow_live_fetch:
            try:
                from backend.financial_statements_scraper import scrape_financial_statements
                live_fs = scrape_financial_statements(b_sym, view="consolidated")
                if live_fs and not live_fs.get("error") and (live_fs.get("quarters") or {}).get("rows"):
                    actual_view = "consolidated" if live_fs.get("is_consolidated") else "standalone"
                    try:
                        with get_db() as conn:
                            conn.cursor().execute(
                                "INSERT OR REPLACE INTO cached_financial_statements (symbol, view, data_json, last_updated) VALUES (?, ?, ?, datetime('now'))",
                                (b_sym, actual_view, json.dumps(live_fs)),
                            )
                            conn.commit()
                    except Exception:
                        pass
                    return _parse_4q_fs(live_fs)
            except Exception as e:
                logger.debug(f"Live Screener 4Q fetch skipped for {b_sym}: {e}")
        elif cached_fs and (cached_fs.get("quarters") or {}).get("rows"):
            # Signal stale cache so portfolio sweep refreshes it in bounded parallel batch
            return {"sales_yoy": 0.0, "pat_yoy": 0.0, "opm_now": 0.0, "opm_bps": 0.0, "latest_q": "N/A", "_stale_fallback": _parse_4q_fs(cached_fs)}

        if cached_fs and (cached_fs.get("quarters") or {}).get("rows"):
            return _parse_4q_fs(cached_fs)
        return {"sales_yoy": 0.0, "pat_yoy": 0.0, "opm_now": 0.0, "opm_bps": 0.0, "latest_q": "N/A"}

    # Single-stock deep pre-earnings audit
    if symbol_in and symbol_in.strip():
        res = resolve_company_ticker(symbol_in.strip())
        yf_sym = res.get("yf_ticker") if res else f"{symbol_in.upper()}.NS"
        b_sym = (res.get("base_symbol") if res else yf_sym.replace(".NS", "")).upper()
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
            t = ex.submit(_snap_technicals, yf_sym, None, None).result()
            sd = ex.submit(_run_stage_diag_sync, yf_sym).result()
        if not t:
            return {"status": "error", "message": f"Unable to fetch live data for `{b_sym}`."}
        meta = _fetch_profile_meta(b_sym, yf_sym)
        q4 = _get_4q_traj(b_sym, allow_live_fetch=True)
        st_num = int(sd.get("stage_number") or 2)
        st_name = str(sd.get("stage_name") or f"Stage {st_num}")
        scr_cnt = sum(1 for v in (sd.get("screener_status") or {}).values() if isinstance(v, dict) and v.get("qualified"))
        ext20 = ((t["cmp"] - t["ema20"]) / t["ema20"] * 100.0) if t["ema20"] > 0 else 0.0
        atr_pct = (t["atr14"] / t["cmp"] * 100.0) if t["cmp"] > 0 else 2.0

        atr_stop = max(1.0, t["cmp"] - 2.2 * t["atr14"])
        stop_lvl = max(atr_stop, t["ema50"]) if (t["ema50"] > 0 and t["ema50"] < t["cmp"]) else atr_stop

        held = _get_holding_map().get(b_sym)
        pos_line = ""
        if held:
            hq = float(held["quantity"])
            havg = float(held["purchase_price"])
            hpnl = ((t["cmp"] - havg) / havg * 100.0) if havg > 0 else 0.0
            pos_line = f"💼 *YOUR POSITION*: {hq:g} sh @ Avg ₹{havg:,.2f} (P&L: *{hpnl:+.1f}%*)\n"

        next_dt_line = ""
        try:
            with get_db() as conn:
                erow = conn.cursor().execute(
                    "SELECT event_date, title FROM corporate_actions WHERE symbol IN (?, ?) AND LOWER(COALESCE(event_type, '') || ' ' || COALESCE(title, '')) LIKE '%earning%' AND event_date >= date('now') ORDER BY event_date ASC LIMIT 1",
                    (b_sym, yf_sym),
                ).fetchone()
                if erow and erow[0]:
                    next_dt_line = f"📆 *Next Scheduled Date*: {erow[0]} ({erow[1]})\n"
        except Exception:
            pass

        dcf_v = float(meta.get("dcf") or 0.0)
        dcf_mos = ((dcf_v - t["cmp"]) / dcf_v * 100.0) if dcf_v > 0 else 0.0
        dcf_line = f" | DCF ₹{dcf_v:,.0f} ({dcf_mos:+.1f}% MoS)" if dcf_v > 0 else ""
        pe_val = float(meta.get("pe") or 0.0)
        roce_val = float(meta.get("roce") or 0.0)
        pe_lbl = f"*{pe_val:.1f}x*" if pe_val > 0 else "*N/A*"
        roce_lbl = f"*{roce_val:.1f}%*" if roce_val > 0 else "*N/A*"
        pe_trap_lbl = f"At *{pe_val:.1f}x* P/E" if pe_val > 0 else "Around results"

        if h_mode == "invest":
            if st_num == 4 or (q4["pat_yoy"] < -15.0 and q4["opm_bps"] < -150):
                inv_stance = "🔴 THESIS UNDER REVIEW (WAIT FOR 1–2Q STABILIZATION)"
                inv_cro = f"`{b_sym}` is in *{st_name}* with PAT *{q4['pat_yoy']:+.1f}%* YoY and OPM *{q4['opm_bps']:+.0f} bps*. Long-term capital should pause fresh additions until margin & profit growth stabilize."
                inv_rec = f"HOLD off on fresh lumpsum adds; demand 1–2 quarters of OPM stabilization (> {q4['opm_now']:.1f}%) before averaging."
            elif st_num == 2 and q4["pat_yoy"] >= 0 and q4["opm_bps"] >= -100:
                inv_stance = "🟢 CORE COMPOUNDER HOLD (IGNORE SHORT-TERM GAP NOISE)"
                inv_cro = f"`{b_sym}` sustains *{st_name}* with *{q4['sales_yoy']:+.1f}%* Sales YoY, *{q4['pat_yoy']:+.1f}%* PAT YoY, ROCE {roce_lbl}, and OPM *{q4['opm_now']:.1f}%* ({q4['opm_bps']:+.0f} bps). Short-term post-result swings do not alter the 1–3Y compounding thesis."
                inv_rec = f"HOLD core through results; use any post-result dip near 50 EMA (₹{t['ema50']:,.0f}) as a staggered accumulation zone if OPM stays intact."
            else:
                inv_stance = "🟡 MONITOR MARGINS & VALUATION (STAGGERED ONLY)"
                inv_cro = f"`{b_sym}` shows mixed multi-quarter momentum (Sales *{q4['sales_yoy']:+.1f}%*, PAT *{q4['pat_yoy']:+.1f}%*, OPM *{q4['opm_bps']:+.0f} bps*, ROCE {roce_lbl}). Let post-result numbers confirm margin durability."
                inv_rec = f"HOLD existing core; add only if OPM holds ≥ {q4['opm_now']:.1f}% and PAT YoY accelerates next quarter."

            msg = (
                f"🏛️ *PRE-EARNINGS FUNDAMENTAL & THESIS AUDIT (1–3Y)*\n"
                f"🏢 *{meta['name'].upper()}* (`{b_sym}`) • CMP: *₹{t['cmp']:,.2f}*\n"
                f"━━━━━━━━━━━━━━━━━━━━\n"
                f"{pos_line}{next_dt_line}"
                f"🚦 *INVESTOR STANCE*: {inv_stance}\n\n"
                f"📊 *FUNDAMENTAL & VALUATION READINESS (Last Qtr: {q4['latest_q']}):*\n"
                f"• *4Q Compounding*: Sales *{q4['sales_yoy']:+.1f}% YoY* | PAT *{q4['pat_yoy']:+.1f}% YoY*\n"
                f"• *Margin Durability*: OPM *{q4['opm_now']:.1f}%* (*{q4['opm_bps']:+.0f} bps* YoY)\n"
                f"• *Quality & Valuation*: ROCE {roce_lbl} | P/E {pe_lbl}{dcf_line}\n"
                f"• *Structural Regime*: {st_name} | `{scr_cnt}/11` Quant | 50 EMA ₹{t['ema50']:,.0f}\n\n"
                f"🧠 *CHIEF INVESTMENT OFFICER DIAGNOSTIC:*\n{inv_cro}\n\n"
                f"😈 *DEVIL'S ADVOCATE: 3 LONG-TERM THESIS RISKS:*\n"
                f"1. *Valuation De-Rating*: {pe_trap_lbl}, any deceleration in PAT growth can compress multiples over 2–3 quarters.\n"
                f"2. *Structural Margin Erosion*: OPM shift (*{q4['opm_bps']:+.0f} bps*) matters more than headline revenue for long-term ROCE.\n"
                f"3. *2-Quarter Thesis Drift*: Two consecutive quarters of negative PAT YoY + Stage 3/4 breakdown invalidates the compounder thesis.\n\n"
                f"💡 *ACTIONABLE RECOMMENDATION (1–3Y):*\n{inv_rec}\n"
                f"━━━━━━━━━━━━━━━━━━━━\n"
                f"_100% Deterministic Quant Audit • Shortcut: EARNINGS WATCH {b_sym} INVEST_"
            )
            return {"status": "ok", "message": msg, "symbol": b_sym, "horizon": "invest"}

        if st_num in (3, 4) or q4["pat_yoy"] < -10.0 or ext20 > 15.0:
            stance = "🔴 HIGH-RISK BINARY EVENT (TRIM 25–30% INTO RESULTS)"
            cro = f"`{b_sym}` enters earnings in *{st_name}* with *{ext20:+.1f}%* 20-EMA extension and *{q4['pat_yoy']:+.1f}%* PAT YoY ({q4['opm_bps']:+.0f} bps OPM). A slight miss triggers overnight gap-down slippage."
            rec = f"De-risk 25–30% before results; hold remaining 70% with post-result stop below ₹{stop_lvl:,.0f}."
        elif st_num == 2 and q4["opm_bps"] >= 0 and q4["pat_yoy"] >= 0:
            tailwind_lbl = "EXPANSION TAILWIND" if q4["opm_bps"] > 0 else "STEADY MARGIN TAILWIND"
            stance = f"🟢 SAFE COMPOUNDER HOLD ({tailwind_lbl})"
            cro = f"`{b_sym}` holds *{st_name}* ({scr_cnt}/11 Quant) with positive PAT momentum (*{q4['pat_yoy']:+.1f}%* YoY) and *{q4['opm_bps']:+.0f} bps* margin trend — constructive setup."
            rec = f"HOLD full core into earnings; add only on post-result gap-up holding > ₹{t['cmp']:,.0f} (PEAD trigger)."
        else:
            stance = "🟡 NEUTRAL / MARGIN WATCH (HOLD WITH STRICT STOP)"
            cro = f"`{b_sym}` shows mixed pre-earnings signals ({st_name}, Sales *{q4['sales_yoy']:+.1f}%*, PAT *{q4['pat_yoy']:+.1f}%*, OPM *{q4['opm_bps']:+.0f} bps*). Avoid fresh leverage pre-results."
            rec = f"Hold existing size with tight post-result invalidation below ₹{stop_lvl:,.0f}."

        if st_num == 2 and q4["pat_yoy"] >= 0 and q4["opm_bps"] >= -100:
            inv_takeaway = "Core thesis intact — long-term investors (1–3Y) can ignore short-term gap noise unless OPM drops >150 bps or Stage breaks."
        elif st_num in (3, 4) and q4["pat_yoy"] >= 10.0 and q4["opm_bps"] >= -50:
            inv_takeaway = f"Fundamentals intact (PAT {q4['pat_yoy']:+.1f}% YoY, {q4['opm_bps']:+.0f} bps OPM), but stock is in {st_name} — wait for base/Stage 1–2 stabilization before adding."
        elif st_num in (3, 4) or q4["pat_yoy"] < -10.0:
            inv_takeaway = "Structural caution — long-term investors should wait for 1–2 quarters of PAT & margin stabilization before adding."
        else:
            inv_takeaway = "Hold core only while ROCE & OPM hold steady; tap Investor (1–3Y) below for full thesis audit."

        pe_trap_line = (
            f"2. *Value Trap Risk*: Even at *{pe_val:.1f}x* P/E, any guidance cut or margin slip can extend Stage {st_num} weakness.\n"
            if (0 < pe_val < 18.0)
            else f"2. *Multiple Compression*: {pe_trap_lbl}, even inline numbers can trigger a 5–8% 'sell-the-news' drop.\n"
        )

        msg = (
            f"📅 *PRE-EARNINGS VOLATILITY & RISK AUDIT (SWING)*\n"
            f"🏛️ *{meta['name'].upper()}* (`{b_sym}`) • CMP: *₹{t['cmp']:,.2f}*\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"{pos_line}{next_dt_line}"
            f"🚦 *EVENT STANCE*: {stance}\n\n"
            f"📊 *EARNINGS & TECHNICAL READINESS (Last Qtr: {q4['latest_q']}):*\n"
            f"• *Trailing Momentum*: Sales *{q4['sales_yoy']:+.1f}% YoY* | PAT *{q4['pat_yoy']:+.1f}% YoY*\n"
            f"• *Margin Trend*: OPM *{q4['opm_now']:.1f}%* (*{q4['opm_bps']:+.0f} bps* YoY)\n"
            f"• *Trend & Quant*: {st_name} | `{scr_cnt}/11` Quant | 20-EMA Ext *{ext20:+.1f}%*\n"
            f"• *Event Gap Volatility*: 14D ATR *{atr_pct:.1f}%/day* (typical 2x ATR overnight swing: *±{atr_pct*2:.1f}%*)\n\n"
            f"🧠 *CHIEF RISK OFFICER DIAGNOSTIC:*\n{cro}\n\n"
            f"😈 *DEVIL'S ADVOCATE: 3 EARNINGS-DAY TRAPS:*\n"
            f"1. *Overnight Gap Slippage*: Post-result opening gaps (*±{atr_pct*2:.1f}%+*) can open well below standing stop-loss levels.\n"
            f"{pe_trap_line}"
            f"3. *Margin Squeeze Risk*: OPM shift (*{q4['opm_bps']:+.0f} bps*) is watched closer by institutions than headline sales.\n\n"
            f"💡 *ACTIONABLE RECOMMENDATION (SWING):*\n{rec}\n\n"
            f"🏛️ *LONG-TERM INVESTOR (1–3Y) TAKEAWAY:*\n{inv_takeaway}\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"_100% Deterministic Quant Audit • Shortcut: EARNINGS WATCH [SYM] [INVEST]_"
        )
        return {"status": "ok", "message": msg, "symbol": b_sym, "horizon": "swing"}

    # Portfolio-only fast pre-earnings sweep
    hmap = _get_holding_map()
    if not hmap:
        return {"status": "error", "message": "No active portfolio holdings found to audit."}
    holdings = list(hmap.values())
    yf_syms = [h["symbol"] if h["symbol"].endswith((".NS", ".BO")) else f"{h['symbol']}.NS" for h in holdings]

    px = yf.download(yf_syms, period="6mo", progress=False, threads=True)
    cdf = px["Close"] if (px is not None and not px.empty and "Close" in px) else pd.DataFrame()

    sd_map: Dict[str, Dict[str, Any]] = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(10, max(1, len(yf_syms)))) as ex:
        futs = {ex.submit(_run_stage_diag_sync, tk): tk for tk in yf_syms}
        for fut in concurrent.futures.as_completed(futs):
            tk = futs[fut]
            try:
                sd_map[tk] = fut.result()
            except Exception:
                sd_map[tk] = {}

    # Fast SQLite 4Q read (<=3d fresh) + bounded parallel Screener backfill for missing/stale holdings (15s cap)
    q4_map: Dict[str, Dict[str, Any]] = {}
    stale_q4_map: Dict[str, Dict[str, Any]] = {}
    missing_4q: List[str] = []
    for yf_tk in yf_syms:
        base = yf_tk.replace(".NS", "").replace(".BO", "")
        q4_cached = _get_4q_traj(base, allow_live_fetch=False)
        if q4_cached["latest_q"] != "N/A":
            q4_map[base] = q4_cached
        else:
            if "_stale_fallback" in q4_cached:
                stale_q4_map[base] = q4_cached["_stale_fallback"]
            missing_4q.append(base)
    if missing_4q:
        ex_q4 = concurrent.futures.ThreadPoolExecutor(max_workers=min(6, len(missing_4q)))
        try:
            futs_q4 = {ex_q4.submit(_get_4q_traj, sym, True): sym for sym in missing_4q}
            try:
                for fut in concurrent.futures.as_completed(futs_q4, timeout=15.0):
                    sym = futs_q4[fut]
                    try:
                        res_q4 = fut.result()
                        if res_q4.get("latest_q", "N/A") != "N/A":
                            q4_map[sym] = res_q4
                    except Exception:
                        pass
            except concurrent.futures.TimeoutError:
                logger.debug("Bounded 15s Screener backfill timeout hit; remaining symbols use stale/N/A.")
        finally:
            ex_q4.shutdown(wait=False, cancel_futures=True)
    for sym, fb in stale_q4_map.items():
        if sym not in q4_map:
            q4_map[sym] = fb

    high_risk, watch_list, safe_list = [], [], []
    for h, yf_tk in zip(holdings, yf_syms):
        base = yf_tk.replace(".NS", "").replace(".BO", "")
        s = cdf[yf_tk].dropna().astype(float) if (not cdf.empty and yf_tk in cdf.columns) else pd.Series(dtype=float)
        cmp_v = float(s.iloc[-1]) if len(s) >= 1 else float(h["purchase_price"])
        ema20 = float(s.ewm(span=20, adjust=False).mean().iloc[-1]) if len(s) >= 5 else cmp_v
        ext20 = ((cmp_v - ema20) / ema20 * 100.0) if ema20 > 0 else 0.0
        sd = sd_map.get(yf_tk) or {}
        st_num = int(sd.get("stage_number") or 2)
        q4 = q4_map.get(base) or {"sales_yoy": 0.0, "pat_yoy": 0.0, "opm_now": 0.0, "opm_bps": 0.0, "latest_q": "N/A"}
        has_q = q4["latest_q"] != "N/A"
        entry = {"sym": base, "stg": st_num, "ext20": ext20, "pat": q4["pat_yoy"], "opm_bps": q4["opm_bps"], "cmp": cmp_v, "has_q": has_q}
        if st_num in (3, 4) or ext20 > 15.0 or (has_q and q4["pat_yoy"] < -15.0):
            high_risk.append(entry)
        elif has_q and (q4["opm_bps"] < -100 or q4["pat_yoy"] < 0):
            watch_list.append(entry)
        else:
            safe_list.append(entry)

    hr_txt = "\n".join(
        "• 🔴 `" + e["sym"] + "` (Stg " + str(e["stg"]) + f" | 20EMA {e['ext20']:+.1f}% | PAT " + (f"{e['pat']:+.0f}%" if e["has_q"] else "N/A") + ")"
        for e in high_risk
    ) or "• None"
    wl_txt = "\n".join(
        "• 🟡 `" + e["sym"] + "` (Stg " + str(e["stg"]) + f" | OPM {e['opm_bps']:+.0f}bps | PAT " + (f"{e['pat']:+.0f}%" if e["has_q"] else "N/A") + ")"
        for e in watch_list
    ) or "• None"
    sf_txt = ", ".join(f"`{e['sym']}`" for e in safe_list) or "None"

    stance = "🔴 ELEVATED EVENT RISK" if len(high_risk) >= max(2, len(holdings) // 3) else ("🟡 SELECTIVE EVENT WATCH" if high_risk else "🟢 CONSTRUCTIVE PORTFOLIO")
    top_risk_sym = high_risk[0]["sym"] if high_risk else (watch_list[0]["sym"] if watch_list else holdings[0]["symbol"].replace(".NS", ""))

    msg = (
        f"📅 *PORTFOLIO PRE-EARNINGS RISK SWEEP*\n"
        f"💼 *Active Book*: {len(holdings)} Holdings (Fast Portfolio-Only Scan)\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"🚦 *EVENT STANCE*: {stance}\n\n"
        f"🔴 *HIGH-RISK BINARY HOLDINGS ({len(high_risk)}):*\n{hr_txt}\n\n"
        f"🟡 *MARGIN / GROWTH WATCH ({len(watch_list)}):*\n{wl_txt}\n\n"
        f"🟢 *COMPOUNDER HOLDS ({len(safe_list)}):* {sf_txt}\n\n"
        f"🧠 *CHIEF RISK OFFICER DIAGNOSTIC:*\n"
        f"*{len(high_risk)}/{len(holdings)}* holdings show elevated pre-earnings vulnerability (Stage 3/4, >15% 20-EMA stretch, or <-15% PAT contraction). "
        f"Run `EARNINGS WATCH <SYM>` or `PR <SYM>` after results for post-earnings drift confirmation.\n\n"
        f"😈 *DEVIL'S ADVOCATE: 3 PRE-RESULT RISKS:*\n"
        f"1. *Overnight Gap Risk*: Stage 3/4 holdings suffer outsized overnight post-result gaps on minor margin misses.\n"
        f"2. *Extended Profit-Taking*: Stocks >15% above 20 EMA often 'sell the news' even on a beat.\n"
        f"3. *Standing Stop-Loss Orders*: Overnight post-result gaps can open well below standing stop levels.\n\n"
        f"📐 *PRE-EARNINGS ACTION BLUEPRINT:*\n"
        f"• *Trim 25–30%* in 🔴 holdings before announcement dates to lock gains/cap gap risk.\n"
        f"• *Deep-Dive Any Stock*: Text `EARNINGS WATCH {top_risk_sym}` for full 4Q + ATR gap bounds.\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"_100% Deterministic Quant Audit • Shortcut: EARNINGS WATCH [SYM]_"
    )
    return {"status": "ok", "message": msg, "top_sym": top_risk_sym}
