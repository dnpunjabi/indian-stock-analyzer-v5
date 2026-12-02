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
    """Loads active holdings keyed by base symbol from portfolio_items."""
    hmap: Dict[str, Dict[str, Any]] = {}
    try:
        from backend.whatsapp_bot import compute_active_holdings, get_db
        with get_db() as conn:
            rows = [dict(r) for r in conn.cursor().execute(
                "SELECT id, symbol, name, sector, quantity, purchase_price, purchase_date, transaction_type FROM portfolio_items"
            ).fetchall()]
        for h in compute_active_holdings(rows):
            sym = str(h.get("symbol") or "").upper()
            base = sym.replace(".NS", "").replace(".BO", "")
            if base and not base.startswith("TEST"):
                hmap[base] = h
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
    da_2 = f"2. *Mean-Reversion Risk on `{new_b}`*: `{new_b}` is *{ext2_20:+.1f}%* from 20 EMA (RSI *{t2['rsi14']:.0f}*, 52W High dist *{t2['dist_52h']:+.1f}%*); any Nifty pullback tests ₹{t2['ema20']:,.0f} first."
    da_3 = f"3. *Opportunity Cost on `{old_b}`*: `{old_b}` trades *{ext1_200:+.1f}%* vs 200 EMA (ROCE *{p1['roce']:.1f}%*, 1Y *{t1['ret_1y']:+.1f}%*); exiting before a 50 EMA (₹{t1['ema50']:,.0f}) reclaim risks selling near support."

    stop_new = max(t2["cmp"] - 2.2 * t2["atr14"], t2["ema50"] * 0.96)
    inv_trigger = f"`{new_b}` closes below ₹{stop_new:,.0f} (-{abs((stop_new-t2['cmp'])/t2['cmp']*100):.1f}% ATR/50EMA floor) OR `{old_b}` reclaims ₹{max(t1['ema20'], t1['ema50']):,.0f} on >1.4x volume."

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
        f"• *1Y Pair Correlation (ρ)*: *{rho:+.2f}* | Beta: {t1['beta']:.2f}x ➡️ {t2['beta']:.2f}x\n\n"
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
        enriched.append({
            "sym": base,
            "sector": str(h.get("sector") or meta["sector"] or "Equities"),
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
    stg34_str = ", ".join(f"`{e['sym']}` ({e['wt']:.1f}%, Stg {e['stage']})" for e in stg34_sorted[:4]) if stg34_sorted else "None (0%)"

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
        f"• *-10% Nifty Crash Sim*: *{crash_10_pct:.1f}%* (*-₹{abs(crash_10_rs):,.0f}* est. drawdown)\n"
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
    return {"status": "ok", "message": msg, "top_trim": stg34_sorted[0]["sym"] if stg34_sorted else high_beta_pick["sym"]}
