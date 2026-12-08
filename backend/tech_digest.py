import json
import os
import sqlite3
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

import pandas as pd
import yfinance as yf


def _get_db_path() -> str:
    db_dir = os.environ.get(
        "DATABASE_DIR",
        os.path.join(os.path.dirname(__file__), "data"),
    )
    return os.path.join(db_dir, "watchlist_database.db")


def _clean_base_symbol(symbol: str) -> str:
    if not symbol:
        return ""
    s = symbol.strip().upper()
    if s.startswith("^") or "DUMMY" in s:
        return ""
    return s.split(".")[0].strip()


def _to_yf_symbol(raw_symbol: str, base_symbol: str) -> str:
    s = (raw_symbol or "").strip().upper()
    if s.endswith(".NS") or s.endswith(".BO"):
        return s
    return f"{base_symbol}.NS"


def _safe_float(val: Any) -> Optional[float]:
    if val is None or val == "" or val == "N/A":
        return None
    try:
        f = float(val)
        return None if pd.isna(f) else f
    except Exception:
        return None


def collect_unique_portfolio_watchlist_symbols(db_path: Optional[str] = None) -> List[Dict[str, Any]]:
    """
    Collects and deduplicates symbols across portfolio_items and all watchlists.
    Portfolio holdings are ordered first, followed by watchlist-only stocks.
    """
    path = db_path or _get_db_path()
    if not os.path.exists(path):
        return []

    merged: Dict[str, Dict[str, Any]] = {}
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    try:
        cur = conn.cursor()

        # 1. Portfolio items
        try:
            cur.execute("SELECT DISTINCT symbol FROM portfolio_items WHERE symbol IS NOT NULL AND symbol != ''")
            for row in cur.fetchall():
                raw = row["symbol"]
                base = _clean_base_symbol(raw)
                if not base:
                    continue
                entry = merged.setdefault(base, {
                    "symbol": base,
                    "yf_symbol": _to_yf_symbol(raw, base),
                    "in_portfolio": False,
                    "watchlists": [],
                    "pe_ratio": None,
                })
                entry["in_portfolio"] = True
        except Exception:
            pass

        # 2. Watchlist items (with watchlist name)
        try:
            cur.execute("""
                SELECT wi.symbol, w.name AS wl_name
                FROM watchlist_items wi
                LEFT JOIN watchlists w ON wi.watchlist_id = w.id
                WHERE wi.symbol IS NOT NULL AND wi.symbol != ''
            """)
            for row in cur.fetchall():
                raw = row["symbol"]
                base = _clean_base_symbol(raw)
                if not base:
                    continue
                entry = merged.setdefault(base, {
                    "symbol": base,
                    "yf_symbol": _to_yf_symbol(raw, base),
                    "in_portfolio": False,
                    "watchlists": [],
                    "pe_ratio": None,
                })
                wl_name = (row["wl_name"] or "Watchlist").strip()
                if wl_name and wl_name not in entry["watchlists"]:
                    entry["watchlists"].append(wl_name)
        except Exception:
            pass

        # 3. Enrich TTM PE from cached_profiles (0 extra network calls)
        if merged:
            try:
                cur.execute("SELECT symbol, profile_json FROM cached_profiles")
                pe_map: Dict[str, float] = {}
                for row in cur.fetchall():
                    base = _clean_base_symbol(row["symbol"])
                    if base not in merged or not row["profile_json"]:
                        continue
                    try:
                        p = json.loads(row["profile_json"])
                        fund = p.get("fundamentals") or {}
                        ratios = p.get("ratios") or {}
                        pe = _safe_float(fund.get("pe_ratio")) or _safe_float(ratios.get("Stock P/E"))
                        if pe is not None and pe > 0:
                            pe_map[base] = round(pe, 1)
                    except Exception:
                        continue
                for base, pe_val in pe_map.items():
                    merged[base]["pe_ratio"] = pe_val
            except Exception:
                pass
    finally:
        conn.close()

    items = list(merged.values())
    items.sort(key=lambda x: (0 if x["in_portfolio"] else 1, x["symbol"]))
    return items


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


def compute_tech_digest_snapshot(symbols_meta: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Fetches 1Y daily OHLCV in a single yfinance batch and computes 20/50/100/200 DMA & EMA,
    % distance from each average, fresh crossovers, RSI-14, Volume ratio, 1D/1M %, and 52W High/Low distance.
    """
    if not symbols_meta:
        return []

    yf_syms = [s["yf_symbol"] for s in symbols_meta]
    raw_df = yf.download(yf_syms, period="1y", progress=False, group_by="ticker", threads=True)
    if raw_df is None or raw_df.empty:
        return []

    is_multi = isinstance(raw_df.columns, pd.MultiIndex)
    results: List[Dict[str, Any]] = []
    periods = (20, 50, 100, 200)

    for meta in symbols_meta:
        yf_sym = meta["yf_symbol"]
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
            high_s = df["High"].astype(float) if "High" in df.columns else close
            low_s = df["Low"].astype(float) if "Low" in df.columns else close
            vol_s = df["Volume"].astype(float) if "Volume" in df.columns else pd.Series([0.0] * len(df), index=df.index)

            cmp = float(close.iloc[-1])
            prev_close = float(close.iloc[-2])
            if cmp <= 0 or prev_close <= 0:
                continue

            chg_1d = round(((cmp - prev_close) / prev_close) * 100.0, 2)
            idx_1m = max(0, len(close) - 22)
            base_1m = float(close.iloc[idx_1m])
            move_1m = round(((cmp - base_1m) / base_1m) * 100.0, 2) if base_1m > 0 else 0.0

            high_52w = float(high_s.max())
            low_52w = float(low_s.min())
            dist_52w_h = round(((cmp - high_52w) / high_52w) * 100.0, 1) if high_52w > 0 else 0.0
            dist_52w_l = round(((cmp - low_52w) / low_52w) * 100.0, 1) if low_52w > 0 else 0.0

            rsi_val = _calc_rsi(close, 14)

            vol_today = float(vol_s.iloc[-1]) if len(vol_s) else 0.0
            vol_avg20 = float(vol_s.tail(20).mean()) if len(vol_s) >= 5 else 0.0
            vol_ratio = round(vol_today / vol_avg20, 2) if vol_avg20 > 0 else 1.0

            sma_info: Dict[int, Dict[str, Any]] = {}
            ema_info: Dict[int, Dict[str, Any]] = {}
            triggers: List[str] = []

            for n in periods:
                if len(close) >= n:
                    sma_series = close.rolling(n).mean()
                    s_curr = _safe_float(sma_series.iloc[-1])
                    s_prev = _safe_float(sma_series.iloc[-2]) if len(sma_series) >= 2 else None
                    if s_curr and s_curr > 0:
                        dist_s = round(((cmp - s_curr) / s_curr) * 100.0, 1)
                        above_s = cmp >= s_curr
                        cross_s = None
                        if s_prev and s_prev > 0:
                            if prev_close <= s_prev and cmp > s_curr:
                                cross_s = "ABOVE"
                                triggers.append(f"Crossed Above {n} DMA")
                            elif prev_close >= s_prev and cmp < s_curr:
                                cross_s = "BELOW"
                                triggers.append(f"Broke Below {n} DMA")
                        sma_info[n] = {"val": s_curr, "dist": dist_s, "above": above_s, "cross": cross_s}

                # EMA can be computed if we have at least n bars for reliable smoothing
                if len(close) >= n:
                    ema_series = close.ewm(span=n, adjust=False).mean()
                    e_curr = _safe_float(ema_series.iloc[-1])
                    e_prev = _safe_float(ema_series.iloc[-2]) if len(ema_series) >= 2 else None
                    if e_curr and e_curr > 0:
                        dist_e = round(((cmp - e_curr) / e_curr) * 100.0, 1)
                        above_e = cmp >= e_curr
                        cross_e = None
                        if e_prev and e_prev > 0:
                            if prev_close <= e_prev and cmp > e_curr:
                                cross_e = "ABOVE"
                                triggers.append(f"Crossed Above {n} EMA")
                            elif prev_close >= e_prev and cmp < e_curr:
                                cross_e = "BELOW"
                                triggers.append(f"Broke Below {n} EMA")
                        ema_info[n] = {"val": e_curr, "dist": dist_e, "above": above_e, "cross": cross_e}

            # Golden / Death Cross (50 SMA vs 200 SMA)
            if len(close) >= 201:
                s50_s = close.rolling(50).mean()
                s200_s = close.rolling(200).mean()
                s50_c, s50_p = _safe_float(s50_s.iloc[-1]), _safe_float(s50_s.iloc[-2])
                s200_c, s200_p = _safe_float(s200_s.iloc[-1]), _safe_float(s200_s.iloc[-2])
                if all(v is not None for v in (s50_c, s50_p, s200_c, s200_p)):
                    if s50_p <= s200_p and s50_c > s200_c:
                        triggers.append("✨ Golden Cross (50>200 DMA)")
                    elif s50_p >= s200_p and s50_c < s200_c:
                        triggers.append("💀 Death Cross (50<200 DMA)")

            if rsi_val is not None:
                if rsi_val >= 70.0:
                    triggers.append(f"RSI Overbought ({rsi_val:.1f})")
                elif rsi_val <= 30.0:
                    triggers.append(f"RSI Oversold ({rsi_val:.1f})")

            if vol_ratio >= 1.8:
                triggers.append(f"Vol Surge ({vol_ratio:.1f}x)")

            if -3.0 <= dist_52w_h <= 0.0:
                triggers.append(f"🔥 Near 52W High ({dist_52w_h:.1f}%)")
            elif 0.0 <= dist_52w_l <= 5.0:
                triggers.append(f"⚠️ Near 52W Low (+{dist_52w_l:.1f}%)")

            results.append({
                "symbol": meta["symbol"],
                "in_portfolio": meta["in_portfolio"],
                "watchlists": meta["watchlists"],
                "pe_ratio": meta.get("pe_ratio"),
                "cmp": round(cmp, 1),
                "chg_1d": chg_1d,
                "move_1m": move_1m,
                "rsi": rsi_val,
                "vol_ratio": vol_ratio,
                "dist_52w_h": dist_52w_h,
                "dist_52w_l": dist_52w_l,
                "sma": sma_info,
                "ema": ema_info,
                "triggers": triggers,
            })
        except Exception:
            continue

    return results


def _format_compact_ma_line(label: str, ma_dict: Dict[int, Dict[str, Any]]) -> str:
    parts = []
    for n in (20, 50, 100, 200):
        info = ma_dict.get(n)
        if not info:
            parts.append("⚪N/A")
        else:
            dot = "🟢" if info["above"] else "🔴"
            d = info["dist"]
            parts.append(f"{dot}{'+' if d >= 0 else ''}{d:.1f}%")
    return f"  {label}: " + " ".join(parts)


def _format_compact_stock_block(
    e: Dict[str, Any],
    include_source: bool = True,
    include_triggers: bool = False,
) -> str:
    src_txt = f" ({_source_tag(e)})" if include_source else ""
    chg_s = f"{'+' if e['chg_1d'] >= 0 else ''}{e['chg_1d']:.1f}%"
    rsi_s = f"{e['rsi']:.1f}" if e["rsi"] is not None else "N/A"
    lines = [
        f"• *{e['symbol']}*{src_txt} ₹{e['cmp']:,.1f} ({chg_s}) | R{rsi_s} {e['vol_ratio']:.1f}x H{e['dist_52w_h']:.1f}%"
    ]
    if include_triggers and e.get("triggers"):
        lines.append(f"  ⚡ {' | '.join(e['triggers'][:3])}")
    lines.append(_format_compact_ma_line("DMA", e["sma"]))
    return "\n".join(lines)


def _source_tag(entry: Dict[str, Any]) -> str:
    tags = []
    if entry.get("in_portfolio"):
        tags.append("💼 PF")
    wls = entry.get("watchlists") or []
    if wls:
        wl_txt = ", ".join(wls[:2]) + (f" +{len(wls) - 2}" if len(wls) > 2 else "")
        tags.append(f"📋 {wl_txt}")
    return " + ".join(tags) if tags else "📋 Watchlist"


def _chunk_digest_blocks(header: str, sections: List[Dict[str, Any]], max_chars: int) -> List[str]:
    """Packs section headers and stock blocks into <=max_chars WhatsApp messages without splitting any stock block."""
    chunks: List[str] = []
    current = header

    for sec in sections:
        sec_header = sec["header"]
        blocks = sec["blocks"]
        if not blocks:
            if len(current) + len(sec_header) + len(sec.get("empty_text", "")) > max_chars and current.strip():
                chunks.append(current.rstrip())
                current = f"📊 *TECHNICAL DIGEST (Cont. {len(chunks) + 1})*\n━━━━━━━━━━━━━━━━━━━━\n"
            current += sec_header + sec.get("empty_text", "")
            continue

        for idx, blk in enumerate(blocks):
            prefix = sec_header if idx == 0 else ""
            sep = "\n" if current and not current.endswith("\n") else ""
            candidate = current + sep + prefix + blk + "\n"
            if len(candidate) > max_chars and current.strip() != header.strip():
                chunks.append(current.rstrip())
                cont_hdr = f"📊 *TECHNICAL DIGEST (Cont. {len(chunks) + 1})*\n━━━━━━━━━━━━━━━━━━━━\n"
                cont_sec = sec_header if idx == 0 else f"{sec['cont_label']}\n"
                current = cont_hdr + cont_sec + blk + "\n"
            else:
                current = candidate

    if current.strip():
        chunks.append(current.rstrip())
    return chunks


def format_tech_digest_messages(
    entries: List[Dict[str, Any]],
    format_mode: str = "pf_only",
    max_chars: int = 3500,
) -> List[str]:
    """Formats the deduplicated technical digest into compact <=3500-char WhatsApp message chunks."""
    now_ist = datetime.utcnow() + timedelta(hours=5, minutes=30)
    date_label = now_ist.strftime("%d %b %Y, %I:%M %p IST")

    if format_mode == "pf_only":
        entries = [e for e in entries if e.get("in_portfolio")]

    if not entries:
        empty_label = "No stocks found in your Portfolio." if format_mode == "pf_only" else "No stocks found in your Portfolio or Watchlists."
        return [
            f"📊 *DAILY TECHNICAL DIGEST* ({date_label})\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            f"{empty_label}"
        ]

    total = len(entries)
    above_200 = sum(1 for e in entries if e["sma"].get(200, {}).get("above"))
    ob_count = sum(1 for e in entries if e["rsi"] is not None and e["rsi"] >= 70.0)
    os_count = sum(1 for e in entries if e["rsi"] is not None and e["rsi"] <= 30.0)
    triggered = [e for e in entries if e["triggers"]]
    pf_entries = [e for e in entries if e.get("in_portfolio")]
    scope_label = "Portfolio Only" if format_mode == "pf_only" else "PF + Watchlists"

    header = (
        f"📊 *DAILY TECHNICAL DIGEST* ({date_label})\n"
        f"📌 *{total}* Unique Stocks ({scope_label})\n"
        f"📈 Above 200 DMA: *{above_200}/{total}* • 🔴 OB: *{ob_count}* • 🟢 OS: *{os_count}*\n"
        "_20·50·100·200 DMA % | R=RSI | H=52W High_\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
    )

    trigger_blocks = [
        _format_compact_stock_block(
            e,
            include_source=(format_mode != "pf_only"),
            include_triggers=True,
        )
        for e in triggered
    ]
    sections: List[Dict[str, Any]] = [
        {
            "header": "🚨 *ACTIONABLE TRIGGERS TODAY*\n",
            "cont_label": "🚨 *ACTIONABLE TRIGGERS (Cont.)*",
            "blocks": trigger_blocks,
            "empty_text": "• No fresh DMA/EMA crosses or RSI extremes today.\n",
        }
    ]

    if format_mode != "triggers_only":
        matrix_entries = [e for e in pf_entries if not e["triggers"]] if format_mode == "pf_only" else pf_entries
        if format_mode != "pf_only" or matrix_entries:
            pf_blocks = [
                _format_compact_stock_block(e, include_source=False, include_triggers=False)
                for e in matrix_entries
            ]
            sec_header = (
                "\n━━━━━━━━━━━━━━━━━━━━\n💼 *OTHER PORTFOLIO HOLDINGS (No Triggers)*\n"
                if format_mode == "pf_only"
                else "\n━━━━━━━━━━━━━━━━━━━━\n💼 *PORTFOLIO (20·50·100·200 DMA %)*\n"
            )
            sections.append(
                {
                    "header": sec_header,
                    "cont_label": "💼 *PORTFOLIO (Cont.)*",
                    "blocks": pf_blocks,
                    "empty_text": "• No Portfolio holdings found.\n",
                }
            )

    return _chunk_digest_blocks(header, sections, max_chars=max_chars)


def build_portfolio_movers_catalyst_message(
    entries: List[Dict[str, Any]],
    threshold_pct: float = 2.0,
    max_movers: int = 8,
) -> Optional[str]:
    """
    For active Portfolio holdings moving >= threshold_pct today, batches 3 stocks per
    SerpApi Google AI Overview call (no RSS) and uses 1 TASK_FAST LLM call to summarize
    why each mover was up or down today. Returns None if no portfolio stock hit the threshold.
    """
    movers = [
        e for e in entries
        if e.get("in_portfolio") and abs(float(e.get("chg_1d") or 0.0)) >= threshold_pct
    ]
    if not movers:
        return None

    movers.sort(key=lambda x: abs(float(x.get("chg_1d") or 0.0)), reverse=True)
    movers = movers[:max_movers]

    from backend.catalyst_scraper import fetch_latest_news_for_query, fetch_serpapi_google_ai_overview
    from backend.llm_config import TASK_FAST, call_llm

    # Batch 3 movers per SerpApi Google AI Overview call (sweet spot for per-stock detail)
    sge_sections: List[str] = []
    batch_size = 3
    for i in range(0, len(movers), batch_size):
        batch = movers[i:i + batch_size]
        names_str = ", ".join(m["symbol"] for m in batch)
        query = f"why {names_str} share price is rising or falling today India"
        sge_res = fetch_serpapi_google_ai_overview(query)
        if sge_res and sge_res.get("formatted_text"):
            sge_sections.append(sge_res["formatted_text"])
        else:
            # Pure SerpApi organic fallback (no Google News RSS)
            or_q = " OR ".join(f'"{m["symbol"]}' + '"' for m in batch)
            snips, _ = fetch_latest_news_for_query(
                f"({or_q}) share price news today India",
                timeframe="1d",
                use_serpapi=True,
                use_tavily=False,
            )
            if snips:
                sge_sections.append("\n".join(f"- {s}" for s in snips[:6]))

    if not sge_sections:
        return None

    movers_lines = "\n".join(
        f"- {m['symbol']}: ₹{m['cmp']:,.1f} ({float(m['chg_1d']):+.2f}%), Vol {float(m.get('vol_ratio') or 1.0):.1f}x, RSI {m.get('rsi') if m.get('rsi') is not None else 'N/A'}"
        for m in movers
    )
    context_blob = "\n\n---\n\n".join(sge_sections)[:6000]

    sys_prompt = (
        "You are an Indian equity analyst writing a crisp WhatsApp End-of-Day Portfolio Movers brief. "
        "For EACH listed portfolio mover, write 1-2 concise bullet lines explaining WHY it moved today "
        "using ONLY the provided search context and price stats. "
        "Format each stock as: '🟢 *SYMBOL* (+X.X% | ₹Price): <concise reason>' (use 🔴 for negative). "
        "If no company-specific news is in the context, state 'No fresh company announcement; likely sector/technical move.' "
        "Keep total output under 2500 characters. No intro or outro filler."
    )
    user_prompt = (
        f"PORTFOLIO MOVERS TODAY:\n{movers_lines}\n\n"
        f"SERPAPI SEARCH CONTEXT:\n{context_blob}"
    )

    try:
        llm_summary = call_llm(TASK_FAST, sys_prompt, user_prompt, max_tokens=900)
        llm_summary = (llm_summary or "").strip()
    except Exception:
        llm_summary = ""

    if not llm_summary:
        return None

    now_ist = datetime.utcnow() + timedelta(hours=5, minutes=30)
    date_label = now_ist.strftime("%d %b %Y, %I:%M %p IST")
    return (
        f"🧠 *PORTFOLIO MOVERS — WHY THEY MOVED TODAY* ({date_label})\n"
        f"📌 *{len(movers)}* Portfolio Mover(s) ≥ ±{threshold_pct:.1f}%\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"{llm_summary}\n\n"
        "_Powered by SerpApi AI Overview + Gemini_"
    )


def build_tech_digest_messages(format_mode: str = "pf_only", db_path: Optional[str] = None) -> Dict[str, Any]:
    meta = collect_unique_portfolio_watchlist_symbols(db_path=db_path)
    if format_mode == "pf_only":
        meta = [m for m in meta if m.get("in_portfolio")]
    entries = compute_tech_digest_snapshot(meta)
    messages = format_tech_digest_messages(entries, format_mode=format_mode)
    return {
        "total_unique": len(meta),
        "computed_count": len(entries),
        "entries": entries,
        "messages": messages,
    }


async def send_tech_digest(format_mode: str = "pf_only") -> Dict[str, Any]:
    import asyncio
    from backend.daily_wrapup import send_whatsapp_wrapup

    digest = await asyncio.to_thread(build_tech_digest_messages, format_mode)
    messages = digest["messages"]
    last_res: Dict[str, Any] = {"status": "error", "message": "No messages generated"}
    for msg in messages:
        last_res = await send_whatsapp_wrapup(msg)
        if last_res.get("status") != "success":
            return {**last_res, "total_unique": digest["total_unique"], "messages": messages}
        await asyncio.sleep(0.6)

    # Follow up with Portfolio Movers Catalyst Summary (SerpApi SGE + 1 LLM call)
    movers_sent = False
    try:
        movers_msg = await asyncio.to_thread(build_portfolio_movers_catalyst_message, digest.get("entries", []))
        if movers_msg:
            m_res = await send_whatsapp_wrapup(movers_msg)
            if isinstance(m_res, dict) and m_res.get("status") == "success":
                movers_sent = True
                last_res = m_res
    except Exception:
        pass

    return {
        "status": "success",
        "message_id": last_res.get("message_id"),
        "chunks_sent": len(messages) + (1 if movers_sent else 0),
        "movers_summary_sent": movers_sent,
        "total_unique": digest["total_unique"],
        "messages": messages,
    }
