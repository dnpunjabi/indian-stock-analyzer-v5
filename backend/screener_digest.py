"""
Daily Smart Delta Quant Screener WhatsApp Digest.

Evaluates configured Strategy + Style buckets (Top 5 per bucket) against the
local SQLite cached_profiles universe, tracks daily New Entrants & Disqualified
Exits in `screener_whatsapp_history`, highlights Watchlist/Portfolio overlaps,
and dispatches chunked WhatsApp-ready messages.
"""

import json
from datetime import datetime, timedelta
from typing import Dict, List, Tuple

from backend.agent import get_db, run_ai_stock_screener
from backend.daily_wrapup import send_whatsapp_wrapup

SCREENER_DIGEST_BUCKETS: List[Tuple[str, str, str, str]] = [
    ("hybrid_growth", "⚡ Hybrid + Growth", "hybrid", "growth"),
    ("hybrid_value", "💎 Hybrid + Value", "hybrid", "value"),
    ("bottom_up_growth", "🏛️ Bottom-Up + Growth", "bottom_up", "growth"),
    ("bottom_up_value", "💰 Bottom-Up + Value", "bottom_up", "value"),
    ("bottom_up_contra", "🔄 Bottom-Up + Contra", "bottom_up", "contra"),
    ("top_down_all", "🌊 Top-Down Leaders", "top_down", "all"),
]

_STYLE_EMOJI = {
    "Value": "💎",
    "Growth": "🚀",
    "Contra": "🔄",
}


def _get_ist_now() -> datetime:
    return datetime.utcnow() + timedelta(hours=5, minutes=30)


def _format_symbol_tag(symbol: str, tracked_set: set) -> str:
    clean = symbol.replace(".NS", "").replace(".BO", "").upper()
    return f"⭐{clean}" if clean in tracked_set else clean


def _format_style_icons(matched_styles: List[str]) -> str:
    if not matched_styles:
        return "Core"
    return "".join(_STYLE_EMOJI.get(s, "") for s in matched_styles) or "Core"


def _fetch_tracked_symbols(conn) -> set:
    tracked = set()
    cur = conn.cursor()
    for table in ("watchlist_items", "portfolio_items"):
        try:
            cur.execute(f"SELECT symbol FROM {table}")
            for row in cur.fetchall():
                sym = (row[0] or "").replace(".NS", "").replace(".BO", "").upper().strip()
                if sym:
                    tracked.add(sym)
        except Exception:
            pass
    return tracked


def _chunk_sections(header: str, sections: List[str], max_chars: int = 1500) -> List[str]:
    """Splits bucket sections into WhatsApp-safe chunks without breaking any bucket."""
    if not sections:
        return []

    chunks: List[str] = []
    current = header
    for sec in sections:
        candidate = f"{current}\n\n{sec}" if current else sec
        if len(candidate) > max_chars and current != header:
            chunks.append(current)
            current = f"{header}\n\n{sec}"
        else:
            current = candidate
    if current:
        chunks.append(current)

    if len(chunks) > 1:
        total = len(chunks)
        chunks = [
            chunk.replace(header, f"{header} _(Part {idx + 1}/{total})_", 1)
            for idx, chunk in enumerate(chunks)
        ]
    return chunks


def generate_screener_digest_messages(
    update_history: bool = True,
) -> Dict:
    """
    Runs all Strategy + Style screener buckets, computes New Entrants & Exits
    versus the last recorded snapshot in `screener_whatsapp_history`, and
    returns formatted WhatsApp message chunks + structured diagnostics.
    """
    now_ist = _get_ist_now()
    today_str = now_ist.strftime("%Y-%m-%d")
    date_label = now_ist.strftime("%d %b %Y")

    with get_db() as conn:
        cur = conn.cursor()
        cur.execute("""
            CREATE TABLE IF NOT EXISTS screener_whatsapp_history (
                bucket_key TEXT PRIMARY KEY,
                symbols_json TEXT NOT NULL,
                snapshot_date TEXT NOT NULL,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.commit()

        # Cold-DB protection: avoid wiping yesterday's snapshot if cached_profiles is empty/sparse
        cur.execute("SELECT COUNT(*) FROM cached_profiles")
        cached_count = int(cur.fetchone()[0] or 0)
        if cached_count < 20:
            return {
                "status": "skipped",
                "reason": f"Cold cache guard triggered (cached_profiles={cached_count} < 20).",
                "messages": [],
                "buckets": {},
            }

        tracked_set = _fetch_tracked_symbols(conn)

        cur.execute("SELECT bucket_key, symbols_json, snapshot_date FROM screener_whatsapp_history")
        prev_map = {
            row["bucket_key"]: {
                "symbols": json.loads(row["symbols_json"] or "[]"),
                "snapshot_date": row["snapshot_date"],
            }
            for row in cur.fetchall()
        }

        sections: List[str] = []
        bucket_stats: Dict[str, dict] = {}

        for bucket_key, label, strategy, style in SCREENER_DIGEST_BUCKETS:
            results = run_ai_stock_screener(strategy, "all", style=style)
            today_syms = [r["symbol"] for r in results if r.get("symbol")]
            today_set = set(today_syms)

            prev_entry = prev_map.get(bucket_key)
            has_prior_snapshot = prev_entry is not None
            prev_syms = prev_entry["symbols"] if prev_entry else []
            prev_set = set(prev_syms)

            if has_prior_snapshot:
                new_entrants = [s for s in today_syms if s not in prev_set]
                exits = [s for s in prev_syms if s not in today_set]
            else:
                new_entrants = []
                exits = []

            new_set = set(new_entrants)
            lines = [f"*{label}* ({len(results)} qualified)"]

            if has_prior_snapshot:
                if new_entrants:
                    shown_new = ", ".join(_format_symbol_tag(s, tracked_set) for s in new_entrants[:5])
                    extra = f" +{len(new_entrants) - 5}" if len(new_entrants) > 5 else ""
                    lines.append(f"🆕 New ({len(new_entrants)}): {shown_new}{extra}")
                else:
                    lines.append("🆕 New: None")

                if exits:
                    shown_exits = ", ".join(_format_symbol_tag(s, tracked_set) for s in exits[:5])
                    extra = f" +{len(exits) - 5}" if len(exits) > 5 else ""
                    lines.append(f"🔻 Exits ({len(exits)}): {shown_exits}{extra}")
                else:
                    lines.append("🔻 Exits: None")
            else:
                lines.append("🆕 Baseline snapshot saved (deltas start next run)")

            top5 = results[:5]
            if top5:
                lines.append("🏆 *Top 5:*")
                for idx, item in enumerate(top5, start=1):
                    sym = item["symbol"]
                    tag = _format_symbol_tag(sym, tracked_set)
                    new_badge = " 🆕" if sym in new_set else ""
                    cmp_val = float(item.get("current_price") or 0.0)
                    icons = _format_style_icons(item.get("matched_styles") or [])
                    lines.append(f"{idx}. *{tag}*{new_badge} · {item.get('score', 0)}/100 · ₹{cmp_val:,.0f} · {icons}")
            else:
                lines.append("🏆 *Top 5:* No qualifying stocks today.")

            sections.append("\n".join(lines))
            bucket_stats[bucket_key] = {
                "total": len(results),
                "new_entrants": new_entrants,
                "exits": exits,
                "top5": [r["symbol"] for r in top5],
            }

            if update_history:
                cur.execute(
                    """
                    INSERT OR REPLACE INTO screener_whatsapp_history (bucket_key, symbols_json, snapshot_date, updated_at)
                    VALUES (?, ?, ?, CURRENT_TIMESTAMP)
                    """,
                    (bucket_key, json.dumps(today_syms), today_str),
                )

        if update_history:
            conn.commit()

    header = (
        f"📊 *APEXQUANT SCREENER DELTA DIGEST*\n"
        f"📅 {date_label} | ⭐ = Watchlist/Portfolio"
    )
    messages = _chunk_sections(header, sections, max_chars=1500)
    return {
        "status": "success",
        "date": today_str,
        "messages": messages,
        "buckets": bucket_stats,
    }


async def send_screener_digest(update_history: bool = True) -> Dict:
    """Generates and dispatches the daily Screener Delta Digest to WhatsApp."""
    payload = generate_screener_digest_messages(update_history=update_history)
    if payload.get("status") != "success":
        return payload

    sent_ids = []
    for msg in payload["messages"]:
        res = await send_whatsapp_wrapup(msg)
        if res.get("status") != "success":
            return {
                "status": "error",
                "message": res.get("message", "WhatsApp dispatch failed."),
                "sent_ids": sent_ids,
                "buckets": payload.get("buckets", {}),
            }
        sent_ids.append(res.get("message_id"))

    return {
        "status": "success",
        "chunks_sent": len(sent_ids),
        "message_ids": sent_ids,
        "buckets": payload.get("buckets", {}),
    }
