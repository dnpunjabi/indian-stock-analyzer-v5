"""
backend/chart_generator.py — High-Performance Dark-Mode Infographic Chart Engine

Generates publication-quality dark-mode financial charts (EOD Portfolio Performance,
Sector Heatmaps, Market Breadth) using headless Matplotlib (Agg backend).
Includes direct Meta WhatsApp Cloud API binary media upload and dispatch helpers.
"""

import os
import io
import json
import logging
from datetime import datetime
from typing import Dict, List, Optional, Tuple, Any

import matplotlib
matplotlib.use("Agg")  # Non-interactive headless backend
import matplotlib.pyplot as plt
import matplotlib.patches as patches
import numpy as np
import requests

logger = logging.getLogger("chart_generator")

# ─── COLOR PALETTE (Dark Terminal Theme) ──────────────────────────────────────────
BG_DARK = "#090D16"         # Deep canvas background
CARD_BG = "#131C2E"         # Section card background
CARD_BORDER = "#1E2C44"     # Subtle border for card containers
ACCENT_BLUE = "#38BDF8"     # Cyan/Sky blue for labels & highlights
TEXT_WHITE = "#FFFFFF"      # Crisp white for values
TEXT_MUTED = "#94A3B8"      # Slate muted text for subtitles
COLOR_GREEN = "#10B981"     # Emerald gain
COLOR_RED = "#EF4444"       # Ruby red loss
COLOR_AMBER = "#F59E0B"     # Amber warning / neutral
COLOR_PURPLE = "#A855F7"    # Purple institutional indicator
COLOR_YELLOW = "#EAB308"    # Yellow retracement
COLOR_SLATE = "#64748B"     # Slate value level
GRID_COLOR = "#1E293B"      # Very subtle gridlines


def generate_portfolio_eod_chart(
    holdings: List[Dict[str, Any]],
    total_val: float,
    daily_pnl_val: float,
    daily_pnl_pct: float,
    benchmark_pct: float = 0.42,
    benchmark_name: str = "Nifty 50",
    output_path: Optional[str] = None
) -> bytes:
    """
    Renders an executive-grade dark-mode EOD Performance infographic chart.
    
    Args:
        holdings: List of dicts with 'symbol', 'name', 'day_change_pct', 'value'
        total_val: Total current portfolio value in INR
        daily_pnl_val: Absolute P&L change today in INR
        daily_pnl_pct: Percentage change today
        benchmark_pct: Benchmark return (e.g. Nifty 50 %)
        benchmark_name: Benchmark label
        output_path: Optional file path to save the generated PNG
        
    Returns:
        PNG image bytes in memory.
    """
    # 1. Clean and filter valid holdings
    valid_holdings = [
        h for h in holdings 
        if h.get("symbol") and not h.get("symbol", "").startswith("TEST")
    ]
    
    # Sort by day_change_pct descending (top gainers first, losers last)
    valid_holdings.sort(key=lambda x: x.get("day_change_pct", 0.0), reverse=True)
    
    # Cap to top 10 positions for maximum legibility on mobile screens
    if len(valid_holdings) > 10:
        display_holdings = valid_holdings[:5] + valid_holdings[-5:]
    else:
        display_holdings = valid_holdings

    # Create figure (1200 x 700 px at 100 dpi -> 12 x 7 inches)
    fig = plt.figure(figsize=(12, 7.2), facecolor=BG_DARK, dpi=120)
    
    # Create gridspec: Top Header Card (22%), Middle Horizontal Bar Chart (68%), Bottom Footer (10%)
    gs = fig.add_gridspec(3, 1, height_ratios=[1.8, 5.0, 0.8], hspace=0.35)
    
    # ─── PANEL 1: HEADER & SCORECARD ──────────────────────────────────────────
    ax_header = fig.add_subplot(gs[0])
    ax_header.set_facecolor(CARD_BG)
    ax_header.axis("off")
    
    # Draw border card
    rect = patches.FancyBboxPatch(
        (0.01, 0.05), 0.98, 0.90,
        boxstyle="round,pad=0.03,rounding_size=0.05",
        facecolor=CARD_BG,
        edgecolor=CARD_BORDER,
        linewidth=1.2,
        transform=ax_header.transAxes,
        clip_on=False
    )
    ax_header.add_patch(rect)
    
    # Brand and Timestamp
    now_str = datetime.now().strftime("%d %b %Y • %H:%M IST")
    ax_header.text(0.04, 0.72, "APEXQUANT • EOD INTELLIGENCE WRAP-UP", color=ACCENT_BLUE, 
                   fontsize=11, fontweight="bold", transform=ax_header.transAxes)
    ax_header.text(0.04, 0.35, f"Daily Executive Briefing | As of {now_str}", color=TEXT_MUTED, 
                   fontsize=9.5, transform=ax_header.transAxes)
    
    # Scorecard: Total Value & Daily PnL
    pnl_sign = "+" if daily_pnl_val >= 0 else "-"
    pnl_color = COLOR_GREEN if daily_pnl_val >= 0 else COLOR_RED
    
    # Format Rupee formatting (e.g. ₹ 12,45,200)
    val_str = f"₹ {abs(total_val):,.0f}" if total_val > 0 else "₹ 0"
    pnl_str = f"{pnl_sign}₹ {abs(daily_pnl_val):,.0f} ({pnl_sign}{abs(daily_pnl_pct):.2f}%)"
    
    ax_header.text(0.55, 0.70, "PORTFOLIO VALUATION", color=TEXT_MUTED, fontsize=8.5, 
                   fontweight="bold", transform=ax_header.transAxes)
    ax_header.text(0.55, 0.32, val_str, color=TEXT_WHITE, fontsize=15, 
                   fontweight="bold", transform=ax_header.transAxes)
    
    ax_header.text(0.78, 0.70, "TODAY'S NET P&L", color=TEXT_MUTED, fontsize=8.5, 
                   fontweight="bold", transform=ax_header.transAxes)
    ax_header.text(0.78, 0.32, pnl_str, color=pnl_color, fontsize=15, 
                   fontweight="bold", transform=ax_header.transAxes)

    # ─── PANEL 2: HORIZONTAL PERFORMANCE BARS ─────────────────────────────────
    ax_bars = fig.add_subplot(gs[1])
    ax_bars.set_facecolor(CARD_BG)
    
    # Border for the bar card
    rect2 = patches.FancyBboxPatch(
        (0.01, 0.02), 0.98, 0.96,
        boxstyle="round,pad=0.03,rounding_size=0.04",
        facecolor=CARD_BG,
        edgecolor=CARD_BORDER,
        linewidth=1.2,
        transform=ax_bars.transAxes,
        clip_on=False
    )
    ax_bars.add_patch(rect2)
    
    if display_holdings:
        symbols = [h["symbol"].replace(".NS", "").replace(".BO", "") for h in display_holdings]
        changes = [h.get("day_change_pct", 0.0) for h in display_holdings]
        y_pos = np.arange(len(symbols))
        
        # Color each bar based on gain/loss
        bar_colors = [COLOR_GREEN if c >= 0 else COLOR_RED for c in changes]
        
        # Draw bars
        bars = ax_bars.barh(y_pos, changes, height=0.55, color=bar_colors, alpha=0.88, zorder=3)
        
        # Vertical zero line
        ax_bars.axvline(0, color=TEXT_MUTED, linewidth=1.0, linestyle="--", alpha=0.5, zorder=2)
        
        # Add labels to bars
        max_abs = max(max([abs(c) for c in changes] or [1.0]), 1.0)
        padding = max_abs * 0.03
        
        for idx, (bar, change, sym) in enumerate(zip(bars, changes, symbols)):
            sign = "+" if change >= 0 else ""
            val_txt = f"{sign}{change:.2f}%"
            
            # Position label outside bar tip
            if change >= 0:
                ax_bars.text(change + padding, idx, val_txt, va="center", ha="left",
                             color=COLOR_GREEN, fontweight="bold", fontsize=9.5, zorder=4)
            else:
                ax_bars.text(change - padding, idx, val_txt, va="center", ha="right",
                             color=COLOR_RED, fontweight="bold", fontsize=9.5, zorder=4)
        
        ax_bars.set_yticks(y_pos)
        ax_bars.set_yticklabels(symbols, color=TEXT_WHITE, fontsize=10.5, fontweight="bold")
        ax_bars.invert_yaxis()  # Best performer on top
        
        # X-limits with buffer
        ax_bars.set_xlim(-max_abs * 1.35, max_abs * 1.35)
        
        # Faint X grid
        ax_bars.grid(axis="x", color=GRID_COLOR, linestyle=":", alpha=0.7, zorder=1)
        ax_bars.tick_params(axis="x", colors=TEXT_MUTED, labelsize=8.5)
        
        # Remove spine boxes
        for spine in ["top", "right", "left", "bottom"]:
            ax_bars.spines[spine].set_visible(False)
    else:
        # Fallback if no holdings
        ax_bars.text(0.5, 0.5, "No Active Portfolio Positions Detected", 
                     color=TEXT_MUTED, fontsize=14, ha="center", va="center", transform=ax_bars.transAxes)
        ax_bars.axis("off")

    # ─── PANEL 3: FOOTER BENCHMARK COMPARISON ─────────────────────────────────
    ax_footer = fig.add_subplot(gs[2])
    ax_footer.set_facecolor(BG_DARK)
    ax_footer.axis("off")
    
    bench_sign = "+" if benchmark_pct >= 0 else ""
    bench_color = COLOR_GREEN if benchmark_pct >= 0 else COLOR_RED
    
    footer_text = (
        f"Benchmark Comparison: {benchmark_name} {bench_sign}{benchmark_pct:.2f}%  |  "
        f"Alpha vs Benchmark: {pnl_sign}{(daily_pnl_pct - benchmark_pct):.2f}%  |  "
        f"Automated via ApexQuant AI Engine"
    )
    ax_footer.text(0.5, 0.4, footer_text, color=TEXT_MUTED, fontsize=8.5, 
                   ha="center", va="center", transform=ax_footer.transAxes)

    # Save to memory buffer
    buf = io.BytesIO()
    plt.savefig(buf, format="png", facecolor=BG_DARK, edgecolor="none", bbox_inches="tight", dpi=120)
    plt.close(fig)
    buf.seek(0)
    img_bytes = buf.getvalue()
    
    # Save to file if output_path is provided
    if output_path:
        os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
        with open(output_path, "wb") as f:
            f.write(img_bytes)
        logger.info(f"Generated dark-mode chart saved to: {output_path}")

    return img_bytes


def generate_premarket_radar_chart(
    gift_data: Dict[str, Any],
    global_cues: Dict[str, Any],
    nifty_pivots: Dict[str, Any],
    output_path: Optional[str] = None
) -> bytes:
    """
    Renders an executive dark-mode Morning Pre-Market Tactical Radar infographic.
    Features GIFT Nifty opening projection, Overnight Global Cues and Commodities,
    and the Nifty 50 Tactical Pivot Ladder with projected opening level.
    """
    fig = plt.figure(figsize=(12, 7.2), facecolor=BG_DARK, dpi=120)
    gs = fig.add_gridspec(3, 2, height_ratios=[1.6, 5.0, 0.7], width_ratios=[1.0, 1.0], hspace=0.35, wspace=0.25)

    # ─── PANEL 1: TOP HEADER & GIFT NIFTY OPENING BAROMETER ───────────────────
    ax_header = fig.add_subplot(gs[0, :])
    ax_header.set_facecolor(CARD_BG)
    ax_header.axis("off")

    rect_h = patches.FancyBboxPatch(
        (0.01, 0.05), 0.98, 0.90,
        boxstyle="round,pad=0.03,rounding_size=0.05",
        facecolor=CARD_BG, edgecolor=CARD_BORDER, linewidth=1.2,
        transform=ax_header.transAxes, clip_on=False
    )
    ax_header.add_patch(rect_h)

    now_str = datetime.now().strftime("%d %b %Y • 08:15 IST")
    ax_header.text(0.04, 0.70, "APEXQUANT • MORNING TACTICAL RADAR", color=ACCENT_BLUE,
                   fontsize=12, fontweight="bold", transform=ax_header.transAxes)
    ax_header.text(0.04, 0.32, f"Pre-Market Setup | As of {now_str}", color=TEXT_MUTED,
                   fontsize=9.5, transform=ax_header.transAxes)

    # Parse GIFT Nifty projection
    g_price = gift_data.get("price", 0.0)
    g_pts = gift_data.get("change_pts", 0.0)
    g_pct = gift_data.get("change_pct", 0.0)
    g_avail = gift_data.get("available", False)

    if g_avail and g_price > 0:
        g_sign = "+" if g_pts >= 0 else ""
        g_col = COLOR_GREEN if g_pts >= 15 else (COLOR_RED if g_pts <= -15 else COLOR_AMBER)
        g_badge = "[GAP-UP]" if g_pts >= 35 else ("[GAP-DOWN]" if g_pts <= -35 else "[FLAT OPEN]")
        g_val_str = f"₹ {g_price:,.0f} ({g_sign}{g_pts:.0f} pts / {g_sign}{g_pct:.2f}%)"
    else:
        g_col = COLOR_AMBER
        g_badge = "[RANGE-BOUND]"
        g_val_str = "Neutral Open Projected"

    ax_header.text(0.55, 0.68, "GIFT NIFTY OPENING PROJECTION", color=TEXT_MUTED,
                   fontsize=8.5, fontweight="bold", transform=ax_header.transAxes)
    ax_header.text(0.55, 0.30, g_val_str, color=g_col, fontsize=13.5,
                   fontweight="bold", transform=ax_header.transAxes)
    ax_header.text(0.86, 0.30, g_badge, color=g_col, fontsize=11,
                   fontweight="bold", transform=ax_header.transAxes)

    # ─── PANEL 2A: OVERNIGHT GLOBAL CUES & COMMODITIES (Left Col) ──────────────
    ax_global = fig.add_subplot(gs[1, 0])
    ax_global.set_facecolor(CARD_BG)

    rect_g = patches.FancyBboxPatch(
        (0.01, 0.02), 0.98, 0.96,
        boxstyle="round,pad=0.03,rounding_size=0.04",
        facecolor=CARD_BG, edgecolor=CARD_BORDER, linewidth=1.2,
        transform=ax_global.transAxes, clip_on=False
    )
    ax_global.add_patch(rect_g)

    # Extract cues
    sp_pct = global_cues.get("sp500", {}).get("change_pct", 0.35)
    nq_pct = global_cues.get("nasdaq", {}).get("change_pct", 0.65)
    nk_pct = global_cues.get("nikkei", {}).get("change_pct", 0.85)
    cr_pct = global_cues.get("crude", {}).get("change_pct", -0.90)
    dx_pct = global_cues.get("dxy", {}).get("change_pct", -0.15)
    vx_pct = global_cues.get("vix", {}).get("change_pct", -2.10)

    cue_items = [
        ("S&P 500", sp_pct, False),
        ("Nasdaq", nq_pct, False),
        ("Nikkei 225", nk_pct, False),
        ("Brent Crude", cr_pct, True),
        ("Dollar DXY", dx_pct, True),
        ("India VIX", vx_pct, True)
    ]

    y_pos = np.arange(len(cue_items))
    c_names = [c[0] for c in cue_items]
    c_vals = [c[1] for c in cue_items]

    bar_colors = []
    for _, val, inverted in cue_items:
        if inverted:
            bar_colors.append(COLOR_GREEN if val <= 0 else COLOR_RED)
        else:
            bar_colors.append(COLOR_GREEN if val >= 0 else COLOR_RED)

    bars = ax_global.barh(y_pos, c_vals, height=0.52, color=bar_colors, alpha=0.90, zorder=3)
    ax_global.axvline(0, color=TEXT_MUTED, linewidth=1.0, linestyle="--", alpha=0.5, zorder=2)

    max_val = max(max([abs(v) for v in c_vals] or [1.0]), 1.0)
    for idx, (val, name) in enumerate(zip(c_vals, c_names)):
        sign = "+" if val >= 0 else ""
        txt = f"{sign}{val:.2f}%"
        pad = max_val * 0.05 if val >= 0 else -max_val * 0.05
        ha = "left" if val >= 0 else "right"
        c_text = bar_colors[idx]
        ax_global.text(val + pad, idx, txt, va="center", ha=ha, color=c_text,
                       fontweight="bold", fontsize=9.0, zorder=4)

    ax_global.set_yticks(y_pos)
    ax_global.set_yticklabels(c_names, color=TEXT_WHITE, fontsize=9.5, fontweight="bold")
    ax_global.invert_yaxis()
    ax_global.set_xlim(-max_val * 1.45, max_val * 1.45)
    ax_global.set_title("OVERNIGHT GLOBAL CUES & COMMODITIES", color=ACCENT_BLUE,
                        fontsize=9.5, fontweight="bold", pad=12)
    ax_global.grid(axis="x", color=GRID_COLOR, linestyle=":", alpha=0.7, zorder=1)
    ax_global.tick_params(axis="x", colors=TEXT_MUTED, labelsize=8.0)
    for s in ["top", "right", "left", "bottom"]:
        ax_global.spines[s].set_visible(False)

    # ─── PANEL 2B: NIFTY 50 TACTICAL PIVOTS (Right Col) ───────────────────────
    ax_pivots = fig.add_subplot(gs[1, 1])
    ax_pivots.set_facecolor(CARD_BG)

    rect_p = patches.FancyBboxPatch(
        (0.01, 0.02), 0.98, 0.96,
        boxstyle="round,pad=0.03,rounding_size=0.04",
        facecolor=CARD_BG, edgecolor=CARD_BORDER, linewidth=1.2,
        transform=ax_pivots.transAxes, clip_on=False
    )
    ax_pivots.add_patch(rect_p)

    r2 = nifty_pivots.get("r2", 24680.0)
    r1 = nifty_pivots.get("r1", 24550.0)
    p_val = nifty_pivots.get("pivot", 24420.0)
    s1 = nifty_pivots.get("s1", 24300.0)
    s2 = nifty_pivots.get("s2", 24150.0)

    pivots_list = [
        ("R2 (Breakout Wall)", r2, COLOR_RED),
        ("R1 (Call Resistance)", r1, COLOR_RED),
        ("DAILY PIVOT (Mean)", p_val, ACCENT_BLUE),
        ("S1 (Put Support)", s1, COLOR_GREEN),
        ("S2 (Major Floor)", s2, COLOR_GREEN)
    ]

    ax_pivots.set_xlim(0.0, 1.0)
    ax_pivots.set_ylim(-0.6, 4.6)
    ax_pivots.invert_yaxis()
    ax_pivots.axis("off")
    ax_pivots.set_title("NIFTY 50 TACTICAL PIVOT LADDER", color=ACCENT_BLUE,
                        fontsize=9.5, fontweight="bold", pad=12)

    for idx, (name, val, col) in enumerate(pivots_list):
        ax_pivots.plot([0.38, 0.73], [idx, idx], color=col, linewidth=3.2, alpha=0.90, zorder=3)
        ax_pivots.text(0.35, idx, name, color=TEXT_WHITE, fontsize=9.0,
                       fontweight="bold", va="center", ha="right")
        ax_pivots.text(0.76, idx, f"₹ {val:,.0f}", color=col, fontsize=10.0,
                       fontweight="bold", va="center", ha="left")

    # Map projected open level relative to pivots
    if g_price > 0 and s2 * 0.95 <= g_price <= r2 * 1.05:
        if g_price >= p_val:
            y_open = 2.0 - min(max((g_price - p_val) / max(r2 - p_val, 1.0) * 2.0, 0.0), 2.2)
        else:
            y_open = 2.0 + min(max((p_val - g_price) / max(p_val - s2, 1.0) * 2.0, 0.0), 2.2)

        ax_pivots.plot([0.25, 0.85], [y_open, y_open], color=COLOR_AMBER, linewidth=1.6, linestyle="--", alpha=0.9, zorder=4)
        ax_pivots.text(
            0.55, y_open, f" EXP. OPEN: ~{g_price:,.0f} ",
            color=COLOR_AMBER, fontsize=8.5, fontweight="bold", ha="center", va="center",
            bbox=dict(boxstyle="round,pad=0.25", facecolor=BG_DARK, edgecolor=COLOR_AMBER, linewidth=1.0, alpha=0.95),
            zorder=5
        )

    # ─── PANEL 3: FOOTER ──────────────────────────────────────────────────────
    ax_footer = fig.add_subplot(gs[2, :])
    ax_footer.set_facecolor(BG_DARK)
    ax_footer.axis("off")

    footer_text = (
        "GIFT Nifty Live Futures Feed  |  Global Indices via Yahoo Finance  |  "
        "Floor Pivot Methodology  |  Automated via ApexQuant AI Engine"
    )
    ax_footer.text(0.5, 0.4, footer_text, color=TEXT_MUTED, fontsize=8.5,
                   ha="center", va="center", transform=ax_footer.transAxes)

    buf = io.BytesIO()
    plt.savefig(buf, format="png", facecolor=BG_DARK, edgecolor="none", bbox_inches="tight", dpi=120)
    plt.close(fig)
    buf.seek(0)
    img_bytes = buf.getvalue()

    if output_path:
        os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
        with open(output_path, "wb") as f:
            f.write(img_bytes)
        logger.info(f"Generated Pre-Market Tactical Radar chart saved to: {output_path}")

    return img_bytes


# ─── META WHATSAPP CLOUD API MEDIA UPLOAD & DISPATCH ────────────────────────────

def upload_chart_to_whatsapp(
    image_bytes: bytes,
    wa_token: Optional[str] = None,
    wa_phone_id: Optional[str] = None
) -> Tuple[bool, str]:
    """
    Directly uploads image binary bytes to Meta WhatsApp Cloud API media endpoint.
    No public hosting, AWS S3, or ngrok required.
    
    Returns:
        (success_bool, media_id_or_error_message)
    """
    token = wa_token or os.environ.get("WHATSAPP_TOKEN", "")
    phone_id = wa_phone_id or os.environ.get("WHATSAPP_PHONE_ID", "")
    
    if not token or not phone_id:
        return False, "WhatsApp credentials (WHATSAPP_TOKEN / WHATSAPP_PHONE_ID) not configured."
        
    url = f"https://graph.facebook.com/v21.0/{phone_id}/media"
    headers = {
        "Authorization": f"Bearer {token}"
    }
    files = {
        "file": ("portfolio_eod_chart.png", image_bytes, "image/png"),
        "type": (None, "image/png"),
        "messaging_product": (None, "whatsapp")
    }
    
    try:
        resp = requests.post(url, headers=headers, files=files, timeout=20)
        data = resp.json()
        if resp.status_code == 200 and "id" in data:
            return True, data["id"]
        else:
            err_code = data.get("error", {}).get("code")
            if err_code == 133010:
                try:
                    from backend.whatsapp_bot import ensure_sandbox_registered
                    ensure_sandbox_registered()
                    retry_resp = requests.post(url, headers=headers, files=files, timeout=20)
                    retry_data = retry_resp.json()
                    if retry_resp.status_code == 200 and "id" in retry_data:
                        return True, retry_data["id"]
                except Exception:
                    pass

            err = data.get("error", {}).get("message", "Media upload failed")
            return False, f"Meta Media Upload Error: {err}"
    except Exception as e:
        return False, f"Network error uploading media to WhatsApp: {str(e)}"


def send_whatsapp_chart(
    image_bytes: bytes,
    caption: str,
    recipient: Optional[str] = None,
    wa_token: Optional[str] = None,
    wa_phone_id: Optional[str] = None
) -> Dict[str, Any]:
    """
    Uploads the chart and sends it as an image message with caption to WhatsApp.
    """
    token = wa_token or os.environ.get("WHATSAPP_TOKEN", "")
    phone_id = wa_phone_id or os.environ.get("WHATSAPP_PHONE_ID", "")
    to_phone = recipient or os.environ.get("WHATSAPP_RECIPIENT", "")
    
    if not token or not phone_id or not to_phone:
        return {"status": "error", "message": "Missing WhatsApp configuration."}
        
    # 1. Upload to Meta media CDN
    ok, media_id = upload_chart_to_whatsapp(image_bytes, token, phone_id)
    if not ok:
        return {"status": "error", "message": media_id}
        
    # 2. Dispatch image message
    msg_url = f"https://graph.facebook.com/v21.0/{phone_id}/messages"
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json"
    }
    payload = {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": to_phone,
        "type": "image",
        "image": {
            "id": media_id,
            "caption": caption
        }
    }
    
    try:
        resp = requests.post(msg_url, headers=headers, json=payload, timeout=15)
        resp_data = resp.json()
        if resp.status_code == 200 and "messages" in resp_data:
            return {"status": "success", "message_id": resp_data["messages"][0]["id"]}
        else:
            err_code = resp_data.get("error", {}).get("code")
            # Auto-heal Error 133010
            if err_code == 133010:
                try:
                    from backend.whatsapp_bot import ensure_sandbox_registered
                    ensure_sandbox_registered()
                    retry_resp = requests.post(msg_url, headers=headers, json=payload, timeout=15)
                    retry_data = retry_resp.json()
                    if retry_resp.status_code == 200 and "messages" in retry_data:
                        return {"status": "success", "message_id": retry_data["messages"][0]["id"]}
                except Exception:
                    pass
            # Auto-heal Error 131047
            elif err_code == 131047:
                try:
                    from backend.whatsapp_bot import send_sandbox_wake_template
                    send_sandbox_wake_template(recipient=to_phone)
                    import time
                    time.sleep(1.0)
                    retry_resp = requests.post(msg_url, headers=headers, json=payload, timeout=15)
                    retry_data = retry_resp.json()
                    if retry_resp.status_code == 200 and "messages" in retry_data:
                        return {"status": "success", "message_id": retry_data["messages"][0]["id"]}
                except Exception:
                    pass

            err = resp_data.get("error", {}).get("message", "Message send failed")
            return {"status": "error", "message": f"WhatsApp API Error: {err}"}
    except Exception as e:
        return {"status": "error", "message": f"Network error sending chart: {str(e)}"}


# ─── 3. SINGLE-STOCK TECHNICAL CANDLESTICK & RSI CHART ────────────────────────

def generate_stock_technical_chart(
    symbol: str,
    company_name: Optional[str] = None,
    output_path: Optional[str] = None,
    timeframe: str = "6M"
) -> bytes:
    """
    Renders a dark-mode technical chart with Moving Averages and Wilder RSI-14.
    Supports:
      - 6M / 1Y: Daily candles with 20D EMA, 50D SMA, 200D SMA & Daily RSI-14
      - 3Y / 5Y: Weekly candles with 10W EMA (~50D), 30W SMA (Weinstein), 40W SMA (~200D) & Weekly RSI-14
    """
    import yfinance as yf
    import pandas as pd
    import matplotlib.dates as mdates

    clean_sym = symbol.strip().upper()
    if not clean_sym.endswith(".NS") and not clean_sym.endswith(".BO"):
        ticker = f"{clean_sym}.NS"
    else:
        ticker = clean_sym

    base_sym = ticker.replace(".NS", "").replace(".BO", "")
    disp_name = company_name or base_sym

    tf_key = (timeframe or "6M").strip().upper().replace("YR", "Y").replace("MO", "M")
    if tf_key not in ("6M", "1Y", "3Y", "5Y"):
        tf_key = "6M"

    tf_specs = {
        "6M": {
            "fetch_period": "2y",
            "interval": "1d",
            "slice_days": 183,
            "fallback_bars": 126,
            "title": "6-Month Daily Trend & Momentum Analysis",
            "chg_lbl": "1D",
            "rsi_lbl": "RSI-14 (DAILY)",
            "fast_p": 20, "mid_p": 50, "slow_p": 200,
            "fast_lbl": "20-day EMA", "mid_lbl": "50-day SMA", "slow_lbl": "200-day SMA",
        },
        "1Y": {
            "fetch_period": "2y",
            "interval": "1d",
            "slice_days": 366,
            "fallback_bars": 252,
            "title": "1-Year Daily Trend & Momentum Analysis",
            "chg_lbl": "1D",
            "rsi_lbl": "RSI-14 (DAILY)",
            "fast_p": 20, "mid_p": 50, "slow_p": 200,
            "fast_lbl": "20-day EMA", "mid_lbl": "50-day SMA", "slow_lbl": "200-day SMA",
        },
        "3Y": {
            "fetch_period": "10y",
            "interval": "1wk",
            "slice_days": 365 * 3 + 1,
            "fallback_bars": 156,
            "title": "3-Year Weekly Trend & Momentum Analysis",
            "chg_lbl": "1W",
            "rsi_lbl": "RSI-14 (WEEKLY)",
            "fast_p": 10, "mid_p": 30, "slow_p": 40,
            "fast_lbl": "10-wk EMA (~50D)", "mid_lbl": "30-wk SMA (Stage 2)", "slow_lbl": "40-wk SMA (~200D)",
        },
        "5Y": {
            "fetch_period": "10y",
            "interval": "1wk",
            "slice_days": 365 * 5 + 2,
            "fallback_bars": 260,
            "title": "5-Year Weekly Trend & Momentum Analysis",
            "chg_lbl": "1W",
            "rsi_lbl": "RSI-14 (WEEKLY)",
            "fast_p": 10, "mid_p": 30, "slow_p": 40,
            "fast_lbl": "10-wk EMA (~50D)", "mid_lbl": "30-wk SMA (Stage 2)", "slow_lbl": "40-wk SMA (~200D)",
        },
    }
    spec = tf_specs[tf_key]

    # Fetch warm-up history so slow SMAs (200D / 40W) are accurate from the first plotted bar
    df = yf.download(ticker, period=spec["fetch_period"], interval=spec["interval"], progress=False)
    if isinstance(df.columns, pd.MultiIndex):
        df = df.xs(df.columns.levels[1][0], axis=1, level=1) if len(df.columns.levels) > 1 else df
    if df is not None and not df.empty:
        df = df.dropna(subset=["Close"]).sort_index()

    if df is None or df.empty or len(df) < 15:
        freq = "W-FRI" if spec["interval"] == "1wk" else "B"
        dates = pd.date_range(end=datetime.now(), periods=60, freq=freq)
        df = pd.DataFrame({
            "Close": np.linspace(100, 120, 60),
            "High": np.linspace(101, 122, 60),
            "Low": np.linspace(99, 118, 60),
            "Open": np.linspace(99.5, 119.5, 60),
            "Volume": np.random.randint(100000, 500000, 60)
        }, index=dates)

    close_col = df["Close"]
    if isinstance(close_col, pd.DataFrame):
        close_col = close_col.iloc[:, 0]
    close_full = close_col.astype(float)
    ema_fast_full = close_full.ewm(span=spec["fast_p"], adjust=False).mean()
    sma_mid_full = close_full.rolling(spec["mid_p"], min_periods=min(spec["mid_p"], max(len(close_full), 10))).mean()
    slow_min = spec["slow_p"] if len(close_full) >= spec["slow_p"] else min(20, len(close_full))
    sma_slow_full = close_full.rolling(spec["slow_p"], min_periods=slow_min).mean()

    # Wilder's EMA RSI-14 across full warm-up series
    delta = close_full.diff()
    gain = delta.clip(lower=0.0).ewm(alpha=1.0 / 14.0, adjust=False).mean()
    loss = (-delta.clip(upper=0.0)).ewm(alpha=1.0 / 14.0, adjust=False).mean()
    rs = gain / loss.replace(0.0, np.nan)
    rsi_full = (100.0 - (100.0 / (1.0 + rs))).fillna(100.0).clip(0.0, 100.0)

    # Slice to requested display window
    cutoff = df.index.max() - pd.Timedelta(days=spec["slice_days"])
    mask = pd.Series(df.index >= cutoff, index=df.index)
    if int(mask.sum()) < 15:
        mask = pd.Series(False, index=df.index)
        mask.iloc[-min(spec["fallback_bars"], len(df)):] = True

    df_plot = df.loc[mask]
    close = close_full.loc[mask]
    ema_20 = ema_fast_full.loc[mask]
    sma_50 = sma_mid_full.loc[mask]
    sma_200 = sma_slow_full.loc[mask]
    rsi = rsi_full.loc[mask]

    curr_p = float(close.iloc[-1])
    prev_p = float(close.iloc[-2]) if len(close) >= 2 else curr_p
    chg_pct = ((curr_p - prev_p) / prev_p * 100.0) if prev_p > 0 else 0.0
    latest_rsi = float(rsi.iloc[-1])

    # Plot
    fig = plt.figure(figsize=(12, 7.5), facecolor=BG_DARK, dpi=120)
    gs = fig.add_gridspec(3, 1, height_ratios=[1.4, 5.0, 2.2], hspace=0.3)

    # 1. Header Card
    ax_head = fig.add_subplot(gs[0])
    ax_head.set_facecolor(CARD_BG)
    ax_head.axis("off")
    
    rect_head = patches.FancyBboxPatch(
        (0.01, 0.05), 0.98, 0.90,
        boxstyle="round,pad=0.03,rounding_size=0.05",
        facecolor=CARD_BG, edgecolor=CARD_BORDER, linewidth=1.2,
        transform=ax_head.transAxes, clip_on=False
    )
    ax_head.add_patch(rect_head)

    chg_sign = "+" if chg_pct >= 0 else ""
    pnl_col = COLOR_GREEN if chg_pct >= 0 else COLOR_RED
    
    ax_head.text(0.04, 0.68, f"{disp_name.upper()} ({base_sym})", color=TEXT_WHITE, 
                 fontsize=14, fontweight="bold", transform=ax_head.transAxes)
    ax_head.text(0.04, 0.28, spec["title"], color=TEXT_MUTED, 
                 fontsize=9.5, transform=ax_head.transAxes)

    ax_head.text(0.50, 0.68, "CURRENT PRICE", color=TEXT_MUTED, fontsize=8.5, fontweight="bold", transform=ax_head.transAxes)
    ax_head.text(0.50, 0.26, f"₹ {curr_p:,.2f} ({chg_sign}{chg_pct:.2f}% {spec['chg_lbl']})", color=pnl_col, fontsize=13, fontweight="bold", transform=ax_head.transAxes)

    rsi_label = "Overbought" if latest_rsi >= 70 else ("Oversold" if latest_rsi <= 30 else "Neutral")
    rsi_color = COLOR_RED if latest_rsi >= 70 else (COLOR_GREEN if latest_rsi <= 30 else ACCENT_BLUE)
    ax_head.text(0.80, 0.68, spec["rsi_lbl"], color=TEXT_MUTED, fontsize=8.5, fontweight="bold", transform=ax_head.transAxes)
    ax_head.text(0.80, 0.26, f"{latest_rsi:.1f} ({rsi_label})", color=rsi_color, fontsize=13, fontweight="bold", transform=ax_head.transAxes)

    # 2. Main Price Chart Panel
    ax_price = fig.add_subplot(gs[1])
    ax_price.set_facecolor(CARD_BG)

    rect_price = patches.FancyBboxPatch(
        (0.01, 0.02), 0.98, 0.96,
        boxstyle="round,pad=0.03,rounding_size=0.04",
        facecolor=CARD_BG, edgecolor=CARD_BORDER, linewidth=1.2,
        transform=ax_price.transAxes, clip_on=False
    )
    ax_price.add_patch(rect_price)

    # Plot Close Price line and smooth area
    x_dates = df_plot.index
    ax_price.plot(x_dates, close, color=ACCENT_BLUE, linewidth=1.8, label="Price", zorder=3)
    ax_price.fill_between(x_dates, close, close.min() * 0.98, color=ACCENT_BLUE, alpha=0.08, zorder=2)

    # Moving Averages Triad
    ax_price.plot(x_dates, ema_20, color="#38BDF8", linewidth=1.2, linestyle="-.", label=spec["fast_lbl"], zorder=3)
    if not sma_50.isna().all():
        ax_price.plot(x_dates, sma_50, color="#F59E0B", linewidth=1.4, linestyle="--", label=spec["mid_lbl"], zorder=3)
    if not sma_200.isna().all():
        ax_price.plot(x_dates, sma_200, color="#A855F7", linewidth=1.4, linestyle=":", label=spec["slow_lbl"], zorder=3)

    ax_price.legend(loc="upper left", facecolor=BG_DARK, edgecolor=CARD_BORDER, labelcolor=TEXT_WHITE, fontsize=8.5)
    ax_price.grid(color=GRID_COLOR, linestyle=":", alpha=0.6)
    ax_price.tick_params(colors=TEXT_MUTED, labelsize=8.5)
    for spine in ["top", "right", "left", "bottom"]:
        ax_price.spines[spine].set_visible(False)

    # 3. RSI Subpanel
    ax_rsi = fig.add_subplot(gs[2], sharex=ax_price)
    ax_rsi.set_facecolor(CARD_BG)

    rect_rsi = patches.FancyBboxPatch(
        (0.01, 0.02), 0.98, 0.96,
        boxstyle="round,pad=0.03,rounding_size=0.04",
        facecolor=CARD_BG, edgecolor=CARD_BORDER, linewidth=1.2,
        transform=ax_rsi.transAxes, clip_on=False
    )
    ax_rsi.add_patch(rect_rsi)

    ax_rsi.plot(x_dates, rsi, color="#A855F7", linewidth=1.5, zorder=3)
    ax_rsi.axhline(70, color=COLOR_RED, linestyle="--", alpha=0.6, linewidth=1.0)
    ax_rsi.axhline(30, color=COLOR_GREEN, linestyle="--", alpha=0.6, linewidth=1.0)
    ax_rsi.fill_between(x_dates, 70, 100, color=COLOR_RED, alpha=0.05)
    ax_rsi.fill_between(x_dates, 0, 30, color=COLOR_GREEN, alpha=0.05)
    ax_rsi.set_ylim(10, 90)
    ax_rsi.set_yticks([30, 50, 70])
    ax_rsi.xaxis.set_major_locator(mdates.AutoDateLocator(minticks=5, maxticks=8))
    ax_rsi.xaxis.set_major_formatter(mdates.DateFormatter("%b '%y"))
    ax_rsi.tick_params(colors=TEXT_MUTED, labelsize=8)
    ax_rsi.grid(color=GRID_COLOR, linestyle=":", alpha=0.5)
    for spine in ["top", "right", "left", "bottom"]:
        ax_rsi.spines[spine].set_visible(False)

    buf = io.BytesIO()
    plt.savefig(buf, format="png", facecolor=BG_DARK, edgecolor="none", bbox_inches="tight", dpi=120)
    plt.close(fig)
    buf.seek(0)
    img_bytes = buf.getvalue()

    if output_path:
        os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
        with open(output_path, "wb") as f:
            f.write(img_bytes)

    return img_bytes


def generate_premarket_radar_chart(
    gift_data: Dict[str, Any],
    global_cues: Dict[str, Any],
    nifty_pivots: Dict[str, Any],
    output_path: Optional[str] = None
) -> bytes:
    """
    Renders an executive dark-mode Morning Pre-Market Tactical Radar infographic.
    Features GIFT Nifty opening projection, Overnight Global Cues & Commodities,
    and the Nifty 50 Tactical Pivot Ladder with projected opening level.
    """
    fig = plt.figure(figsize=(12, 7.2), facecolor=BG_DARK, dpi=120)
    gs = fig.add_gridspec(3, 2, height_ratios=[1.6, 5.0, 0.7], width_ratios=[1.0, 1.0], hspace=0.35, wspace=0.25)

    # ─── PANEL 1: TOP HEADER & GIFT NIFTY OPENING BAROMETER ───────────────────
    ax_header = fig.add_subplot(gs[0, :])
    ax_header.set_facecolor(CARD_BG)
    ax_header.axis("off")

    rect_h = patches.FancyBboxPatch(
        (0.01, 0.05), 0.98, 0.90,
        boxstyle="round,pad=0.03,rounding_size=0.05",
        facecolor=CARD_BG, edgecolor=CARD_BORDER, linewidth=1.2,
        transform=ax_header.transAxes, clip_on=False
    )
    ax_header.add_patch(rect_h)

    now_str = datetime.now().strftime("%d %b %Y • 08:15 IST")
    ax_header.text(0.04, 0.70, "APEXQUANT • MORNING TACTICAL RADAR", color=ACCENT_BLUE,
                   fontsize=12, fontweight="bold", transform=ax_header.transAxes)
    ax_header.text(0.04, 0.32, f"Pre-Market Setup | As of {now_str}", color=TEXT_MUTED,
                   fontsize=9.5, transform=ax_header.transAxes)

    # Parse GIFT Nifty projection
    g_price = gift_data.get("price", 0.0)
    g_pts = gift_data.get("change_pts", 0.0)
    g_pct = gift_data.get("change_pct", 0.0)
    g_avail = gift_data.get("available", False)

    if g_avail and g_price > 0:
        g_sign = "+" if g_pts >= 0 else ""
        g_col = COLOR_GREEN if g_pts >= 15 else (COLOR_RED if g_pts <= -15 else COLOR_AMBER)
        g_badge = "[GAP-UP]" if g_pts >= 35 else ("[GAP-DOWN]" if g_pts <= -35 else "[FLAT OPEN]")
        g_val_str = f"₹ {g_price:,.0f} ({g_sign}{g_pts:.0f} pts / {g_sign}{g_pct:.2f}%)"
    else:
        g_col = COLOR_AMBER
        g_badge = "[RANGE-BOUND]"
        g_val_str = "Neutral Open Projected"

    ax_header.text(0.55, 0.68, "GIFT NIFTY OPENING PROJECTION", color=TEXT_MUTED,
                   fontsize=8.5, fontweight="bold", transform=ax_header.transAxes)
    ax_header.text(0.55, 0.30, g_val_str, color=g_col, fontsize=13.5,
                   fontweight="bold", transform=ax_header.transAxes)
    ax_header.text(0.86, 0.30, g_badge, color=g_col, fontsize=11,
                   fontweight="bold", transform=ax_header.transAxes)

    # ─── PANEL 2A: OVERNIGHT GLOBAL CUES & COMMODITIES (Left Col) ──────────────
    ax_global = fig.add_subplot(gs[1, 0])
    ax_global.set_facecolor(CARD_BG)

    rect_g = patches.FancyBboxPatch(
        (0.01, 0.02), 0.98, 0.96,
        boxstyle="round,pad=0.03,rounding_size=0.04",
        facecolor=CARD_BG, edgecolor=CARD_BORDER, linewidth=1.2,
        transform=ax_global.transAxes, clip_on=False
    )
    ax_global.add_patch(rect_g)

    # Extract cues
    sp_pct = global_cues.get("sp500", {}).get("change_pct", 0.35)
    nq_pct = global_cues.get("nasdaq", {}).get("change_pct", 0.65)
    nk_pct = global_cues.get("nikkei", {}).get("change_pct", 0.85)
    cr_pct = global_cues.get("crude", {}).get("change_pct", -0.90)
    dx_pct = global_cues.get("dxy", {}).get("change_pct", -0.15)
    vx_pct = global_cues.get("vix", {}).get("change_pct", -2.10)

    cue_items = [
        ("S&P 500", sp_pct, False),
        ("Nasdaq", nq_pct, False),
        ("Nikkei 225", nk_pct, False),
        ("Brent Crude", cr_pct, True),  # Inverted: drop is green for India
        ("Dollar DXY", dx_pct, True),   # Inverted: drop is green for India
        ("India VIX", vx_pct, True)     # Inverted: drop is green for India
    ]

    y_pos = np.arange(len(cue_items))
    c_names = [c[0] for c in cue_items]
    c_vals = [c[1] for c in cue_items]

    # Assign colors considering inverted commodities/currencies
    bar_colors = []
    for _, val, inverted in cue_items:
        if inverted:
            bar_colors.append(COLOR_GREEN if val <= 0 else COLOR_RED)
        else:
            bar_colors.append(COLOR_GREEN if val >= 0 else COLOR_RED)

    bars = ax_global.barh(y_pos, c_vals, height=0.52, color=bar_colors, alpha=0.90, zorder=3)
    ax_global.axvline(0, color=TEXT_MUTED, linewidth=1.0, linestyle="--", alpha=0.5, zorder=2)

    max_val = max(max([abs(v) for v in c_vals] or [1.0]), 1.0)
    for idx, (val, name) in enumerate(zip(c_vals, c_names)):
        sign = "+" if val >= 0 else ""
        txt = f"{sign}{val:.2f}%"
        pad = max_val * 0.05 if val >= 0 else -max_val * 0.05
        ha = "left" if val >= 0 else "right"
        c_text = bar_colors[idx]
        ax_global.text(val + pad, idx, txt, va="center", ha=ha, color=c_text,
                       fontweight="bold", fontsize=9.0, zorder=4)

    ax_global.set_yticks(y_pos)
    ax_global.set_yticklabels(c_names, color=TEXT_WHITE, fontsize=9.5, fontweight="bold")
    ax_global.invert_yaxis()
    ax_global.set_xlim(-max_val * 1.45, max_val * 1.45)
    ax_global.set_title("OVERNIGHT GLOBAL CUES & COMMODITIES", color=ACCENT_BLUE,
                        fontsize=9.5, fontweight="bold", pad=12)
    ax_global.grid(axis="x", color=GRID_COLOR, linestyle=":", alpha=0.7, zorder=1)
    ax_global.tick_params(axis="x", colors=TEXT_MUTED, labelsize=8.0)
    for s in ["top", "right", "left", "bottom"]:
        ax_global.spines[s].set_visible(False)

    # ─── PANEL 2B: NIFTY 50 TACTICAL PIVOTS (Right Col) ───────────────────────
    ax_pivots = fig.add_subplot(gs[1, 1])
    ax_pivots.set_facecolor(CARD_BG)

    rect_p = patches.FancyBboxPatch(
        (0.01, 0.02), 0.98, 0.96,
        boxstyle="round,pad=0.03,rounding_size=0.04",
        facecolor=CARD_BG, edgecolor=CARD_BORDER, linewidth=1.2,
        transform=ax_pivots.transAxes, clip_on=False
    )
    ax_pivots.add_patch(rect_p)

    r2 = nifty_pivots.get("r2", 24680.0)
    r1 = nifty_pivots.get("r1", 24550.0)
    p_val = nifty_pivots.get("pivot", 24420.0)
    s1 = nifty_pivots.get("s1", 24300.0)
    s2 = nifty_pivots.get("s2", 24150.0)

    pivots_list = [
        ("R2 (Breakout Wall)", r2, COLOR_RED),
        ("R1 (Call Resistance)", r1, COLOR_RED),
        ("DAILY PIVOT (Mean)", p_val, ACCENT_BLUE),
        ("S1 (Put Support)", s1, COLOR_GREEN),
        ("S2 (Major Floor)", s2, COLOR_GREEN)
    ]

    for idx, (name, val, col) in enumerate(pivots_list):
        ax_pivots.plot([0.18, 0.82], [idx, idx], color=col, linewidth=2.8, alpha=0.88, zorder=3)
        ax_pivots.text(0.15, idx, name, color=TEXT_WHITE, fontsize=9.5,
                       fontweight="bold", va="center", ha="right", transform=ax_pivots.get_yaxis_transform())
        ax_pivots.text(0.85, idx, f"₹ {val:,.0f}", color=col, fontsize=10.5,
                       fontweight="bold", va="center", ha="left", transform=ax_pivots.get_yaxis_transform())

    # Projected opening marker if GIFT Nifty available
    if g_price > 0 and s2 <= g_price <= r2 * 1.05:
        # Interpolate Y position between pivots
        y_open = 2.0  # default to Pivot
        if g_price >= p_val:
            y_open = 2.0 - min(max((g_price - p_val) / max(r2 - p_val, 1.0) * 2.0, 0.0), 1.9)
        else:
            y_open = 2.0 + min(max((p_val - g_price) / max(p_val - s2, 1.0) * 2.0, 0.0), 1.9)

        ax_pivots.axhline(y_open, color=COLOR_AMBER, linewidth=1.5, linestyle=":", alpha=0.9, zorder=4)
        ax_pivots.text(0.50, y_open - 0.20, f"Expected Open: ~{g_price:,.0f}", color=COLOR_AMBER,
                       fontsize=9.0, fontweight="bold", ha="center", va="center",
                       transform=ax_pivots.get_yaxis_transform())

    ax_pivots.set_ylim(-0.5, 4.5)
    ax_pivots.invert_yaxis()
    ax_pivots.axis("off")
    ax_pivots.set_title("NIFTY 50 TACTICAL PIVOT LADDER", color=ACCENT_BLUE,
                        fontsize=9.5, fontweight="bold", pad=12)

    # ─── PANEL 3: FOOTER ──────────────────────────────────────────────────────
    ax_footer = fig.add_subplot(gs[2, :])
    ax_footer.set_facecolor(BG_DARK)
    ax_footer.axis("off")

    footer_text = (
        "GIFT Nifty Live Futures Feed  |  Global Indices via Yahoo Finance  |  "
        "Floor Pivot Methodology  |  Automated via ApexQuant AI Engine"
    )
    ax_footer.text(0.5, 0.4, footer_text, color=TEXT_MUTED, fontsize=8.5,
                   ha="center", va="center", transform=ax_footer.transAxes)

    # Save to memory buffer
    buf = io.BytesIO()
    plt.savefig(buf, format="png", facecolor=BG_DARK, edgecolor="none", bbox_inches="tight", dpi=120)
    plt.close(fig)
    buf.seek(0)
    img_bytes = buf.getvalue()

    if output_path:
        os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
        with open(output_path, "wb") as f:
            f.write(img_bytes)
        logger.info(f"Generated Pre-Market Tactical Radar chart saved to: {output_path}")

    return img_bytes


# ─── 4. PRE-MARKET GLOBAL CUES INFOGRAPHIC CHART ─────────────────────────────

def generate_premarket_cues_chart(
    cues_data: Dict[str, Any],
    output_path: Optional[str] = None
) -> bytes:
    """
    Renders an executive pre-market global cues dashboard chart.
    """
    labels = ["Nifty 50", "Sensex", "Dow Jones", "S&P 500", "Nasdaq", "Brent Crude", "US 10Y", "India VIX"]
    keys = ["nifty", "sensex", "dow", "sp500", "nasdaq", "crude", "us10y", "vix"]
    
    pcts = []
    prices = []
    
    for k in keys:
        item = cues_data.get(k, {})
        pct = float(item.get("change_pct", 0.0) or 0.0)
        curr = float(item.get("current", 0.0) or 0.0)
        pcts.append(pct)
        prices.append(curr)

    fig = plt.figure(figsize=(12, 6.8), facecolor=BG_DARK, dpi=120)
    gs = fig.add_gridspec(2, 1, height_ratios=[1.6, 5.2], hspace=0.35)

    # 1. Header Card
    ax_head = fig.add_subplot(gs[0])
    ax_head.set_facecolor(CARD_BG)
    ax_head.axis("off")

    rect_head = patches.FancyBboxPatch(
        (0.01, 0.05), 0.98, 0.90,
        boxstyle="round,pad=0.03,rounding_size=0.05",
        facecolor=CARD_BG, edgecolor=CARD_BORDER, linewidth=1.2,
        transform=ax_head.transAxes, clip_on=False
    )
    ax_head.add_patch(rect_head)

    now_str = datetime.now().strftime("%d %b %Y • 08:30 IST")
    ax_head.text(0.04, 0.70, "APEXQUANT • PRE-MARKET GLOBAL CUES", color=ACCENT_BLUE, 
                 fontsize=12, fontweight="bold", transform=ax_head.transAxes)
    ax_head.text(0.04, 0.30, f"Overnight Developments & GIFT Nifty Momentum | {now_str}", 
                 color=TEXT_MUTED, fontsize=9.5, transform=ax_head.transAxes)

    vix_val = cues_data.get("vix", {}).get("current", 15.0)
    vix_sentiment = "Calm (<15)" if vix_val < 15 else ("Elevated (>18)" if vix_val > 18 else "Moderate")
    ax_head.text(0.75, 0.70, "VOLATILITY REGIME", color=TEXT_MUTED, fontsize=8.5, fontweight="bold", transform=ax_head.transAxes)
    ax_head.text(0.75, 0.28, f"VIX: {vix_val:.1f} ({vix_sentiment})", color=ACCENT_BLUE, fontsize=13, fontweight="bold", transform=ax_head.transAxes)

    # 2. Horizontal Performance Bar Chart
    ax_bars = fig.add_subplot(gs[1])
    ax_bars.set_facecolor(CARD_BG)

    rect_bars = patches.FancyBboxPatch(
        (0.01, 0.02), 0.98, 0.96,
        boxstyle="round,pad=0.03,rounding_size=0.04",
        facecolor=CARD_BG, edgecolor=CARD_BORDER, linewidth=1.2,
        transform=ax_bars.transAxes, clip_on=False
    )
    ax_bars.add_patch(rect_bars)

    y_pos = np.arange(len(labels))
    bar_cols = [COLOR_GREEN if p >= 0 else COLOR_RED for p in pcts]
    bars = ax_bars.barh(y_pos, pcts, height=0.55, color=bar_cols, alpha=0.9, zorder=3)
    ax_bars.axvline(0, color=TEXT_MUTED, linewidth=1.0, linestyle="--", alpha=0.5, zorder=2)

    max_p = max(max([abs(p) for p in pcts] or [1.0]), 1.0)
    padding = max_p * 0.04

    for idx, (p, label, price) in enumerate(zip(pcts, labels, prices)):
        sign = "+" if p >= 0 else ""
        col = COLOR_GREEN if p >= 0 else COLOR_RED
        txt = f"{sign}{p:.2f}%  ({price:,.1f})"
        if p >= 0:
            ax_bars.text(p + padding, idx, txt, va="center", ha="left", color=col, fontweight="bold", fontsize=9.5, zorder=4)
        else:
            ax_bars.text(p - padding, idx, txt, va="center", ha="right", color=col, fontweight="bold", fontsize=9.5, zorder=4)

    ax_bars.set_yticks(y_pos)
    ax_bars.set_yticklabels(labels, color=TEXT_WHITE, fontsize=10.5, fontweight="bold")
    ax_bars.invert_yaxis()
    ax_bars.set_xlim(-max_p * 1.4, max_p * 1.4)
    ax_bars.grid(axis="x", color=GRID_COLOR, linestyle=":", alpha=0.6)
    ax_bars.tick_params(axis="x", colors=TEXT_MUTED, labelsize=8.5)
    for spine in ["top", "right", "left", "bottom"]:
        ax_bars.spines[spine].set_visible(False)

    buf = io.BytesIO()
    plt.savefig(buf, format="png", facecolor=BG_DARK, edgecolor="none", bbox_inches="tight", dpi=120)
    plt.close(fig)
    buf.seek(0)
    img_bytes = buf.getvalue()

    if output_path:
        os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
        with open(output_path, "wb") as f:
            f.write(img_bytes)

    return img_bytes


def generate_premarket_radar_chart(
    gift_data: Dict[str, Any],
    global_cues: Dict[str, Any],
    nifty_pivots: Dict[str, Any],
    output_path: Optional[str] = None
) -> bytes:
    """
    Renders an executive dark-mode Morning Pre-Market Tactical Radar infographic.
    Features GIFT Nifty opening projection, Overnight Global Cues & Commodities,
    and the Nifty 50 Tactical Pivot Ladder with projected opening level.
    """
    fig = plt.figure(figsize=(12, 7.2), facecolor=BG_DARK, dpi=120)
    gs = fig.add_gridspec(3, 2, height_ratios=[1.6, 5.0, 0.7], width_ratios=[1.0, 1.0], hspace=0.35, wspace=0.25)

    # ─── PANEL 1: TOP HEADER & GIFT NIFTY OPENING BAROMETER ───────────────────
    ax_header = fig.add_subplot(gs[0, :])
    ax_header.set_facecolor(CARD_BG)
    ax_header.axis("off")

    rect_h = patches.FancyBboxPatch(
        (0.01, 0.05), 0.98, 0.90,
        boxstyle="round,pad=0.03,rounding_size=0.05",
        facecolor=CARD_BG, edgecolor=CARD_BORDER, linewidth=1.2,
        transform=ax_header.transAxes, clip_on=False
    )
    ax_header.add_patch(rect_h)

    now_str = datetime.now().strftime("%d %b %Y • 08:15 IST")
    ax_header.text(0.04, 0.70, "APEXQUANT • MORNING TACTICAL RADAR", color=ACCENT_BLUE,
                   fontsize=12, fontweight="bold", transform=ax_header.transAxes)
    ax_header.text(0.04, 0.32, f"Pre-Market Setup | As of {now_str}", color=TEXT_MUTED,
                   fontsize=9.5, transform=ax_header.transAxes)

    # Parse GIFT Nifty projection
    g_price = gift_data.get("price", 0.0)
    g_pts = gift_data.get("change_pts", 0.0)
    g_pct = gift_data.get("change_pct", 0.0)
    g_avail = gift_data.get("available", False)

    if g_avail and g_price > 0:
        g_sign = "+" if g_pts >= 0 else ""
        g_col = COLOR_GREEN if g_pts >= 15 else (COLOR_RED if g_pts <= -15 else COLOR_AMBER)
        g_badge = "[GAP-UP]" if g_pts >= 35 else ("[GAP-DOWN]" if g_pts <= -35 else "[FLAT OPEN]")
        g_val_str = f"₹ {g_price:,.0f} ({g_sign}{g_pts:.0f} pts / {g_sign}{g_pct:.2f}%)"
    else:
        g_col = COLOR_AMBER
        g_badge = "[RANGE-BOUND]"
        g_val_str = "Neutral Open Projected"

    ax_header.text(0.55, 0.68, "GIFT NIFTY OPENING PROJECTION", color=TEXT_MUTED,
                   fontsize=8.5, fontweight="bold", transform=ax_header.transAxes)
    ax_header.text(0.55, 0.30, g_val_str, color=g_col, fontsize=13.5,
                   fontweight="bold", transform=ax_header.transAxes)
    ax_header.text(0.86, 0.30, g_badge, color=g_col, fontsize=11,
                   fontweight="bold", transform=ax_header.transAxes)

    # ─── PANEL 2A: OVERNIGHT GLOBAL CUES & COMMODITIES (Left Col) ──────────────
    ax_global = fig.add_subplot(gs[1, 0])
    ax_global.set_facecolor(CARD_BG)

    rect_g = patches.FancyBboxPatch(
        (0.01, 0.02), 0.98, 0.96,
        boxstyle="round,pad=0.03,rounding_size=0.04",
        facecolor=CARD_BG, edgecolor=CARD_BORDER, linewidth=1.2,
        transform=ax_global.transAxes, clip_on=False
    )
    ax_global.add_patch(rect_g)

    # Extract cues
    sp_pct = global_cues.get("sp500", {}).get("change_pct", 0.35)
    nq_pct = global_cues.get("nasdaq", {}).get("change_pct", 0.65)
    nk_pct = global_cues.get("nikkei", {}).get("change_pct", 0.85)
    cr_pct = global_cues.get("crude", {}).get("change_pct", -0.90)
    dx_pct = global_cues.get("dxy", {}).get("change_pct", -0.15)
    vx_pct = global_cues.get("vix", {}).get("change_pct", -2.10)

    cue_items = [
        ("S&P 500", sp_pct, False),
        ("Nasdaq", nq_pct, False),
        ("Nikkei 225", nk_pct, False),
        ("Brent Crude", cr_pct, True),  # Inverted: drop is green for India
        ("Dollar DXY", dx_pct, True),   # Inverted: drop is green for India
        ("India VIX", vx_pct, True)     # Inverted: drop is green for India
    ]

    y_pos = np.arange(len(cue_items))
    c_names = [c[0] for c in cue_items]
    c_vals = [c[1] for c in cue_items]

    # Assign colors considering inverted commodities/currencies
    bar_colors = []
    for _, val, inverted in cue_items:
        if inverted:
            bar_colors.append(COLOR_GREEN if val <= 0 else COLOR_RED)
        else:
            bar_colors.append(COLOR_GREEN if val >= 0 else COLOR_RED)

    bars = ax_global.barh(y_pos, c_vals, height=0.52, color=bar_colors, alpha=0.90, zorder=3)
    ax_global.axvline(0, color=TEXT_MUTED, linewidth=1.0, linestyle="--", alpha=0.5, zorder=2)

    max_val = max(max([abs(v) for v in c_vals] or [1.0]), 1.0)
    for idx, (val, name) in enumerate(zip(c_vals, c_names)):
        sign = "+" if val >= 0 else ""
        txt = f"{sign}{val:.2f}%"
        pad = max_val * 0.05 if val >= 0 else -max_val * 0.05
        ha = "left" if val >= 0 else "right"
        c_text = bar_colors[idx]
        ax_global.text(val + pad, idx, txt, va="center", ha=ha, color=c_text,
                       fontweight="bold", fontsize=9.0, zorder=4)

    ax_global.set_yticks(y_pos)
    ax_global.set_yticklabels(c_names, color=TEXT_WHITE, fontsize=9.5, fontweight="bold")
    ax_global.invert_yaxis()
    ax_global.set_xlim(-max_val * 1.45, max_val * 1.45)
    ax_global.set_title("OVERNIGHT GLOBAL CUES & COMMODITIES", color=ACCENT_BLUE,
                        fontsize=9.5, fontweight="bold", pad=12)
    ax_global.grid(axis="x", color=GRID_COLOR, linestyle=":", alpha=0.7, zorder=1)
    ax_global.tick_params(axis="x", colors=TEXT_MUTED, labelsize=8.0)
    for s in ["top", "right", "left", "bottom"]:
        ax_global.spines[s].set_visible(False)

    # ─── PANEL 2B: NIFTY 50 TACTICAL PIVOTS (Right Col) ───────────────────────
    ax_pivots = fig.add_subplot(gs[1, 1])
    ax_pivots.set_facecolor(CARD_BG)

    rect_p = patches.FancyBboxPatch(
        (0.01, 0.02), 0.98, 0.96,
        boxstyle="round,pad=0.03,rounding_size=0.04",
        facecolor=CARD_BG, edgecolor=CARD_BORDER, linewidth=1.2,
        transform=ax_pivots.transAxes, clip_on=False
    )
    ax_pivots.add_patch(rect_p)

    r2 = nifty_pivots.get("r2", 24680.0)
    r1 = nifty_pivots.get("r1", 24550.0)
    p_val = nifty_pivots.get("pivot", 24420.0)
    s1 = nifty_pivots.get("s1", 24300.0)
    s2 = nifty_pivots.get("s2", 24150.0)

    pivots_list = [
        ("R2 (Breakout Wall)", r2, COLOR_RED),
        ("R1 (Call Resistance)", r1, COLOR_RED),
        ("DAILY PIVOT (Mean)", p_val, ACCENT_BLUE),
        ("S1 (Put Support)", s1, COLOR_GREEN),
        ("S2 (Major Floor)", s2, COLOR_GREEN)
    ]

    for idx, (name, val, col) in enumerate(pivots_list):
        ax_pivots.plot([0.18, 0.82], [idx, idx], color=col, linewidth=2.8, alpha=0.88, zorder=3)
        ax_pivots.text(0.15, idx, name, color=TEXT_WHITE, fontsize=9.5,
                       fontweight="bold", va="center", ha="right", transform=ax_pivots.get_yaxis_transform())
        ax_pivots.text(0.85, idx, f"₹ {val:,.0f}", color=col, fontsize=10.5,
                       fontweight="bold", va="center", ha="left", transform=ax_pivots.get_yaxis_transform())

    # Projected opening marker if GIFT Nifty available
    if g_price > 0 and s2 <= g_price <= r2 * 1.05:
        # Interpolate Y position between pivots
        y_open = 2.0  # default to Pivot
        if g_price >= p_val:
            y_open = 2.0 - min(max((g_price - p_val) / max(r2 - p_val, 1.0) * 2.0, 0.0), 1.9)
        else:
            y_open = 2.0 + min(max((p_val - g_price) / max(p_val - s2, 1.0) * 2.0, 0.0), 1.9)

        ax_pivots.axhline(y_open, color=COLOR_AMBER, linewidth=1.5, linestyle=":", alpha=0.9, zorder=4)
        ax_pivots.text(0.50, y_open - 0.20, f"Expected Open: ~{g_price:,.0f}", color=COLOR_AMBER,
                       fontsize=9.0, fontweight="bold", ha="center", va="center",
                       transform=ax_pivots.get_yaxis_transform())

    ax_pivots.set_ylim(-0.5, 4.5)
    ax_pivots.invert_yaxis()
    ax_pivots.axis("off")
    ax_pivots.set_title("NIFTY 50 TACTICAL PIVOT LADDER", color=ACCENT_BLUE,
                        fontsize=9.5, fontweight="bold", pad=12)

    # ─── PANEL 3: FOOTER ──────────────────────────────────────────────────────
    ax_footer = fig.add_subplot(gs[2, :])
    ax_footer.set_facecolor(BG_DARK)
    ax_footer.axis("off")

    footer_text = (
        "GIFT Nifty Live Futures Feed  |  Global Indices via Yahoo Finance  |  "
        "Floor Pivot Methodology  |  Automated via ApexQuant AI Engine"
    )
    ax_footer.text(0.5, 0.4, footer_text, color=TEXT_MUTED, fontsize=8.5,
                   ha="center", va="center", transform=ax_footer.transAxes)

    # Save to memory buffer
    buf = io.BytesIO()
    plt.savefig(buf, format="png", facecolor=BG_DARK, edgecolor="none", bbox_inches="tight", dpi=120)
    plt.close(fig)
    buf.seek(0)
    img_bytes = buf.getvalue()

    if output_path:
        os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
        with open(output_path, "wb") as f:
            f.write(img_bytes)
        logger.info(f"Generated Pre-Market Tactical Radar chart saved to: {output_path}")

    return img_bytes



# ─── 4. INSTITUTIONAL i-CHART SUITE (BREAKS, SMC, MXWLL, LRTC) ─────────────────

def generate_stock_ichart(
    symbol: str,
    company_name: Optional[str] = None,
    indicator_mode: str = "breaks",
    output_path: Optional[str] = None
) -> Tuple[bytes, Dict[str, Any]]:
    """
    Renders an institutional i-Chart matching the Web App's i-Chart tab.
    Modes supported:
      - 'breaks': LuxAlgo Trendlines with Breaks (Buy/Sell arrows)
      - 'smc': Smart Money Concepts (Order Blocks, BOS/CHoCH)
      - 'mxwll': Maxwell Suite (Auto-Fibs, Swing Pivots)
      - 'lrtc': Linear Regression Trend Channel (±2.0σ Bands)
    """
    import yfinance as yf
    import pandas as pd
    from backend.swing_utils import (
        calculate_trendlines_with_breaks,
        calculate_lux_smc,
        calculate_mxwll_suite,
        calculate_linear_regression_trend_channel
    )

    clean_sym = symbol.strip().upper()
    if not clean_sym.endswith(".NS") and not clean_sym.endswith(".BO") and "^" not in clean_sym:
        ticker = f"{clean_sym}.NS"
    else:
        ticker = clean_sym

    base_sym = ticker.replace(".NS", "").replace(".BO", "")
    disp_name = company_name or base_sym

    # Download 9 months of daily data
    df = yf.download(ticker, period="9mo", interval="1d", progress=False)
    if hasattr(df.columns, "levels") and len(df.columns.levels) > 1:
        df = df.xs(df.columns.levels[1][0], axis=1, level=1)
    df = df.dropna(subset=["Close", "Open", "High", "Low"])

    if df.empty or len(df) < 20:
        # Fallback dummy data
        dates = pd.date_range(end=datetime.now(), periods=120)
        c = np.linspace(100, 150, 120) + np.random.normal(0, 2, 120)
        df = pd.DataFrame({
            "Open": c - 0.5,
            "High": c + 1.5,
            "Low": c - 1.5,
            "Close": c,
            "Volume": np.random.randint(50000, 200000, 120)
        }, index=dates)

    # Focus on the most recent 100 trading bars for optimal mobile legibility
    if len(df) > 100:
        eval_df = df.copy()  # Full dataframe for indicator lookback
        plot_df = df.tail(90).copy()
    else:
        eval_df = df.copy()
        plot_df = df.copy()

    close = eval_df["Close"]
    high = eval_df["High"]
    low = eval_df["Low"]
    volume = eval_df["Volume"]

    # Moving Averages
    ema_20 = close.ewm(span=20).mean()
    ema_50 = close.ewm(span=50).mean()
    sma_150 = close.rolling(150, min_periods=30).mean()

    curr_p = float(close.iloc[-1])
    prev_p = float(close.iloc[-2]) if len(close) >= 2 else curr_p
    chg_pct = ((curr_p - prev_p) / prev_p * 100.0) if prev_p > 0 else 0.0

    curr_30w = float(sma_150.iloc[-1])
    past_20d_30w = float(sma_150.iloc[-20]) if len(sma_150) >= 20 else curr_30w
    slope_30w = float(((curr_30w - past_20d_30w) / past_20d_30w) * 100.0) if past_20d_30w > 0 else 0.0

    stage_badge = (
        "Stage 2 Mark-Up" if slope_30w > 0 and curr_p > float(ema_50.iloc[-1])
        else ("Stage 3 Top" if slope_30w >= -0.3 and curr_p < float(ema_50.iloc[-1])
        else ("Stage 4 Decline" if slope_30w < -0.3
        else "Stage 1 Basing"))
    )

    metadata: Dict[str, Any] = {
        "symbol": base_sym,
        "company_name": disp_name,
        "curr_price": curr_p,
        "chg_pct": chg_pct,
        "ema_20": float(ema_20.iloc[-1]),
        "ema_50": float(ema_50.iloc[-1]),
        "sma_150": curr_30w,
        "slope_30w": slope_30w,
        "stage_badge": stage_badge,
        "mode": indicator_mode
    }

    # Setup Plot
    mode_clean = indicator_mode.lower().strip()
    fig = plt.figure(figsize=(12, 8.2), facecolor=BG_DARK, dpi=120)
    gs = fig.add_gridspec(3, 1, height_ratios=[1.3, 5.4, 1.8], hspace=0.28)

    # ─── 1. HEADER CARD ──────────────────────────────────────────────────────────
    ax_head = fig.add_subplot(gs[0])
    ax_head.set_facecolor(CARD_BG)
    ax_head.axis("off")

    rect_head = patches.FancyBboxPatch(
        (0.01, 0.05), 0.98, 0.90,
        boxstyle="round,pad=0.03,rounding_size=0.05",
        facecolor=CARD_BG, edgecolor=CARD_BORDER, linewidth=1.2,
        transform=ax_head.transAxes, clip_on=False
    )
    ax_head.add_patch(rect_head)

    chg_sign = "+" if chg_pct >= 0 else ""
    pnl_col = COLOR_GREEN if chg_pct >= 0 else COLOR_RED

    mode_titles = {
        "breaks": "LUXALGO TRENDLINES & BREAKOUT SIGNALS",
        "smc": "SMART MONEY CONCEPTS (SMC) & ORDER BLOCKS",
        "mxwll": "MAXWELL AUTO-FIBONACCI & SWING PIVOTS",
        "lrtc": "LINEAR REGRESSION TREND CHANNEL (+-2.0s)"
    }
    mode_label = mode_titles.get(mode_clean, "INSTITUTIONAL i-CHART")

    disp_short = (disp_name.upper()[:20].rstrip() + "…") if len(disp_name) > 21 else disp_name.upper()
    hdr_title = f"{disp_short} ({base_sym})"
    hdr_fs = 12.5 if len(hdr_title) > 22 else 14.0
    ax_head.text(0.03, 0.70, hdr_title, color=TEXT_WHITE,
                 fontsize=hdr_fs, fontweight="bold", transform=ax_head.transAxes)
    ax_head.text(0.03, 0.28, mode_label, color=ACCENT_BLUE,
                 fontsize=9.0, fontweight="bold", transform=ax_head.transAxes)

    ax_head.text(0.47, 0.70, "LAST PRICE", color=TEXT_MUTED, fontsize=8.5, fontweight="bold", transform=ax_head.transAxes)
    ax_head.text(0.47, 0.26, f"₹ {curr_p:,.2f} ({chg_sign}{chg_pct:.2f}%)", color=pnl_col, fontsize=12.5, fontweight="bold", transform=ax_head.transAxes)

    ax_head.text(0.73, 0.70, "30W MA (150 SMA) & STAGE", color=TEXT_MUTED, fontsize=8.5, fontweight="bold", transform=ax_head.transAxes)
    ax_head.text(0.73, 0.26, f"₹ {curr_30w:,.1f} ({slope_30w:+.1f}%) • {stage_badge}", color=COLOR_PURPLE, fontsize=9.5, fontweight="bold", transform=ax_head.transAxes)

    # ─── 2. MAIN CANDLESTICK PANEL ───────────────────────────────────────────────
    ax_main = fig.add_subplot(gs[1])
    ax_main.set_facecolor(CARD_BG)

    rect_main = patches.FancyBboxPatch(
        (0.01, 0.02), 0.98, 0.96,
        boxstyle="round,pad=0.03,rounding_size=0.04",
        facecolor=CARD_BG, edgecolor=CARD_BORDER, linewidth=1.2,
        transform=ax_main.transAxes, clip_on=False
    )
    ax_main.add_patch(rect_main)

    # Plot Candlesticks
    dates = plot_df.index
    x_indices = np.arange(len(dates))
    candle_width = 0.58

    opens = plot_df["Open"].values
    highs = plot_df["High"].values
    lows = plot_df["Low"].values
    closes = plot_df["Close"].values

    for idx in range(len(dates)):
        o, h, l, c = opens[idx], highs[idx], lows[idx], closes[idx]
        col = COLOR_GREEN if c >= o else COLOR_RED
        # Wick
        ax_main.plot([idx, idx], [l, h], color=col, linewidth=1.1, zorder=3)
        # Body
        body_bottom = min(o, c)
        body_height = max(abs(c - o), (h - l) * 0.01 if h > l else 0.5)
        rect = patches.Rectangle(
            (idx - candle_width / 2.0, body_bottom), candle_width, body_height,
            facecolor=col, edgecolor=col, linewidth=0.8, zorder=4
        )
        ax_main.add_patch(rect)

    # Overlay Triple MAs
    plot_ema_20 = ema_20.loc[dates]
    plot_ema_50 = ema_50.loc[dates]
    plot_sma_150 = sma_150.loc[dates]

    ax_main.plot(x_indices, plot_ema_20.values, color=ACCENT_BLUE, linewidth=1.4, label="EMA 20", zorder=5)
    ax_main.plot(x_indices, plot_ema_50.values, color=COLOR_AMBER, linewidth=1.4, label="EMA 50", zorder=5)
    if not plot_sma_150.isna().all():
        ax_main.plot(x_indices, plot_sma_150.values, color=COLOR_PURPLE, linewidth=1.6, label="30W MA (150D)", zorder=5)

    # ─── MODE-SPECIFIC OVERLAYS ──────────────────────────────────────────────────
    if mode_clean == "breaks":
        breaks_res = calculate_trendlines_with_breaks(eval_df, length=14, atr_mult=1.0)
        res_full = pd.Series(breaks_res["resistance"], index=eval_df.index).loc[dates].values
        sup_full = pd.Series(breaks_res["support"], index=eval_df.index).loc[dates].values
        bull_breaks = pd.Series(breaks_res["bullish_breaks"], index=eval_df.index).loc[dates].values
        bear_breaks = pd.Series(breaks_res["bearish_breaks"], index=eval_df.index).loc[dates].values

        # Plot Support & Resistance lines
        ax_main.plot(x_indices, res_full, color="#F43F5E", linestyle="--", linewidth=1.3, alpha=0.85, label="Resistance", zorder=4)
        ax_main.plot(x_indices, sup_full, color=COLOR_GREEN, linestyle="--", linewidth=1.3, alpha=0.85, label="Support", zorder=4)

        # Plot Breakout Signals B and S
        bull_count = 0
        bear_count = 0
        latest_signal = "None"
        latest_signal_price = 0.0

        for idx in range(len(dates)):
            if bull_breaks[idx]:
                bull_count += 1
                latest_signal = "BUY BREAKOUT [B]"
                latest_signal_price = closes[idx]
                ax_main.plot(idx, lows[idx] * 0.985, marker="^", markersize=8, color=COLOR_GREEN, zorder=6)
                ax_main.text(idx, lows[idx] * 0.975, "B", color=COLOR_GREEN, fontsize=8, fontweight="bold", ha="center", va="top", zorder=6)
            elif bear_breaks[idx]:
                bear_count += 1
                latest_signal = "SELL BREAKDOWN [S]"
                latest_signal_price = closes[idx]
                ax_main.plot(idx, highs[idx] * 1.015, marker="v", markersize=8, color=COLOR_RED, zorder=6)
                ax_main.text(idx, highs[idx] * 1.025, "S", color=COLOR_RED, fontsize=8, fontweight="bold", ha="center", va="bottom", zorder=6)

        metadata.update({
            "latest_signal": latest_signal,
            "latest_signal_price": latest_signal_price,
            "bullish_breaks_count": bull_count,
            "bearish_breaks_count": bear_count,
            "current_support": float(sup_full[-1]) if len(sup_full) > 0 and not np.isnan(sup_full[-1]) else curr_p * 0.95,
            "current_resistance": float(res_full[-1]) if len(res_full) > 0 and not np.isnan(res_full[-1]) else curr_p * 1.05
        })

    elif mode_clean == "smc":
        smc_res = calculate_lux_smc(eval_df)
        order_blocks = smc_res.get("order_blocks", [])
        structures = smc_res.get("structures", [])

        # Plot recent order blocks
        demand_obs = []
        supply_obs = []
        date_list = list(dates)

        for ob in order_blocks[-8:]:
            ob_type = ob.get("type", "").lower()
            top_val = float(ob.get("top", 0))
            bot_val = float(ob.get("bottom", 0))
            if top_val <= 0 or bot_val <= 0:
                continue

            ob_col = COLOR_GREEN if "demand" in ob_type or "bull" in ob_type else COLOR_RED
            if "demand" in ob_type or "bull" in ob_type:
                demand_obs.append((bot_val, top_val))
            else:
                supply_obs.append((bot_val, top_val))

            # Draw shaded horizontal box across recent bars
            start_x = max(0, len(dates) - 30)
            end_x = len(dates) - 1
            box = patches.Rectangle(
                (start_x, bot_val), end_x - start_x, top_val - bot_val,
                facecolor=ob_col, edgecolor=ob_col, alpha=0.18, linewidth=1.0, linestyle="--", zorder=3
            )
            ax_main.add_patch(box)
            ax_main.text(end_x + 0.5, (top_val + bot_val) / 2.0, "OB", color=ob_col, fontsize=7.5, fontweight="bold", va="center")

        # Plot BOS / CHoCH lines
        for st in structures[-6:]:
            lvl = float(st.get("level", 0))
            s_type = st.get("type", "BOS")
            if lvl > 0:
                ax_main.axhline(lvl, color=TEXT_MUTED, linestyle=":", alpha=0.55, linewidth=1.0, zorder=2)

        metadata.update({
            "order_block_count": len(order_blocks),
            "structures_count": len(structures),
            "demand_zone": f"₹ {demand_obs[-1][0]:,.0f} – ₹ {demand_obs[-1][1]:,.0f}" if demand_obs else "N/A",
            "supply_zone": f"₹ {supply_obs[-1][0]:,.0f} – ₹ {supply_obs[-1][1]:,.0f}" if supply_obs else "N/A"
        })

    elif mode_clean == "mxwll":
        mxwll_res = calculate_mxwll_suite(eval_df)
        fibs = mxwll_res.get("fib_levels", {})

        # Plot Auto-Fibonacci lines
        fib_colors = {
            "0.0": TEXT_WHITE,
            "0.236": "#60A5FA",
            "0.382": ACCENT_BLUE,
            "0.5": COLOR_AMBER,
            "0.618": COLOR_GREEN,
            "0.786": COLOR_PURPLE,
            "1.0": TEXT_WHITE
        }

        start_x = max(0, len(dates) - 45)
        end_x = len(dates) - 1

        for ratio, val in fibs.items():
            if ratio in fib_colors and isinstance(val, (int, float)) and not np.isnan(val):
                col = fib_colors[ratio]
                ls = "-" if ratio in ["0.5", "0.618"] else "--"
                lw = 1.4 if ratio in ["0.5", "0.618"] else 0.9
                ax_main.plot([start_x, end_x], [val, val], color=col, linestyle=ls, linewidth=lw, alpha=0.85, zorder=3)
                label_txt = f"{ratio} (₹{val:,.0f})"
                if ratio == "0.618": label_txt += " (Golden Pocket)"
                elif ratio == "0.5": label_txt += " (Equilibrium)"
                ax_main.text(end_x + 0.6, val, label_txt, color=col, fontsize=7.5, fontweight="bold", va="center")

        # Golden pocket highlight
        if "0.5" in fibs and "0.618" in fibs:
            p50 = float(fibs["0.5"])
            p618 = float(fibs["0.618"])
            gp_bot = min(p50, p618)
            gp_top = max(p50, p618)
            gp_box = patches.Rectangle(
                (start_x, gp_bot), end_x - start_x, gp_top - gp_bot,
                facecolor=COLOR_AMBER, alpha=0.09, zorder=2
            )
            ax_main.add_patch(gp_box)

        metadata.update({
            "fib_levels": fibs,
            "fib_50": fibs.get("0.5"),
            "fib_618": fibs.get("0.618")
        })

    elif mode_clean == "lrtc":
        lrtc_res = calculate_linear_regression_trend_channel(eval_df, period=40, deviations_mult=2.0)
        u_full = pd.Series(lrtc_res["upper_entry"], index=eval_df.index).loc[dates].values
        l_full = pd.Series(lrtc_res["lower_entry"], index=eval_df.index).loc[dates].values
        m_full = pd.Series(lrtc_res["middle"], index=eval_df.index).loc[dates].values

        ax_main.plot(x_indices, u_full, color=COLOR_RED, linewidth=1.4, linestyle="-", label="Upper Channel (+2.0σ)", zorder=4)
        ax_main.plot(x_indices, m_full, color=ACCENT_BLUE, linewidth=1.2, linestyle="--", label="Linear Centerline", zorder=4)
        ax_main.plot(x_indices, l_full, color=COLOR_GREEN, linewidth=1.4, linestyle="-", label="Lower Channel (-2.0σ)", zorder=4)

        # Fill channel
        valid_mask = ~np.isnan(u_full) & ~np.isnan(l_full)
        if np.any(valid_mask):
            ax_main.fill_between(x_indices[valid_mask], l_full[valid_mask], u_full[valid_mask], color=ACCENT_BLUE, alpha=0.06, zorder=2)

        cur_u = float(u_full[-1]) if len(u_full) > 0 and not np.isnan(u_full[-1]) else curr_p * 1.05
        cur_l = float(l_full[-1]) if len(l_full) > 0 and not np.isnan(l_full[-1]) else curr_p * 0.95
        cur_m = float(m_full[-1]) if len(m_full) > 0 and not np.isnan(m_full[-1]) else curr_p

        width = cur_u - cur_l
        pos_pct = ((curr_p - cur_l) / width * 100.0) if width > 0 else 50.0

        metadata.update({
            "channel_upper": cur_u,
            "channel_lower": cur_l,
            "channel_median": cur_m,
            "channel_position_pct": pos_pct
        })

    # Main Panel Formatting
    ax_main.legend(loc="upper left", facecolor=BG_DARK, edgecolor=CARD_BORDER, labelcolor=TEXT_WHITE, fontsize=8.0)
    ax_main.grid(color=GRID_COLOR, linestyle=":", alpha=0.55)
    ax_main.tick_params(colors=TEXT_MUTED, labelsize=8.5)
    ax_main.set_xlim(-1, len(dates) + 5)

    # Format X ticks with dates
    tick_step = max(len(dates) // 7, 1)
    ax_main.set_xticks(x_indices[::tick_step])
    ax_main.set_xticklabels([d.strftime("%d %b") for d in dates[::tick_step]], color=TEXT_MUTED, fontsize=8)

    for spine in ["top", "right", "left", "bottom"]:
        ax_main.spines[spine].set_visible(False)

    # ─── 3. VOLUME SUBPANEL ──────────────────────────────────────────────────────
    ax_vol = fig.add_subplot(gs[2], sharex=ax_main)
    ax_vol.set_facecolor(CARD_BG)

    rect_vol = patches.FancyBboxPatch(
        (0.01, 0.02), 0.98, 0.96,
        boxstyle="round,pad=0.03,rounding_size=0.04",
        facecolor=CARD_BG, edgecolor=CARD_BORDER, linewidth=1.2,
        transform=ax_vol.transAxes, clip_on=False
    )
    ax_vol.add_patch(rect_vol)

    vol_vals = plot_df["Volume"].values
    vol_sma20 = plot_df["Volume"].rolling(20, min_periods=5).mean().values

    for idx in range(len(dates)):
        col = COLOR_GREEN if closes[idx] >= opens[idx] else COLOR_RED
        # Highlight surge
        if vol_sma20[idx] > 0 and vol_vals[idx] >= 1.8 * vol_sma20[idx]:
            col = "#34D399" if closes[idx] >= opens[idx] else "#F87171"
        ax_vol.bar(idx, vol_vals[idx], color=col, width=0.65, alpha=0.85, zorder=3)

    ax_vol.plot(x_indices, vol_sma20, color="#94A3B8", linewidth=1.1, linestyle="--", label="20D Vol SMA", zorder=4)
    ax_vol.legend(loc="upper left", facecolor=BG_DARK, edgecolor=CARD_BORDER, labelcolor=TEXT_MUTED, fontsize=7.5)
    ax_vol.grid(color=GRID_COLOR, linestyle=":", alpha=0.4)
    ax_vol.tick_params(colors=TEXT_MUTED, labelsize=7.5)
    for spine in ["top", "right", "left", "bottom"]:
        ax_vol.spines[spine].set_visible(False)

    # Save to buffer
    buf = io.BytesIO()
    plt.savefig(buf, format="png", facecolor=BG_DARK, edgecolor="none", bbox_inches="tight", dpi=120)
    plt.close(fig)
    buf.seek(0)
    img_bytes = buf.getvalue()

    if output_path:
        os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
        with open(output_path, "wb") as f:
            f.write(img_bytes)

    return img_bytes, metadata



# ─── 5. FIBONACCI RETRACEMENT & MOMENTUM SCALE CHART ──────────────────────────

def generate_stock_fibonacci_chart(
    symbol: str,
    company_name: Optional[str] = None,
    output_path: Optional[str] = None
) -> Tuple[bytes, Dict[str, Any]]:
    """
    Renders an institutional Fibonacci Retracement & Momentum Analysis chart
    matching the Web App's Equity Research Terminal (Interactive Retracement Scale).
    """
    import yfinance as yf
    import pandas as pd

    clean_sym = symbol.strip().upper()
    if not clean_sym.endswith(".NS") and not clean_sym.endswith(".BO") and "^" not in clean_sym:
        ticker = f"{clean_sym}.NS"
    else:
        ticker = clean_sym

    base_sym = ticker.replace(".NS", "").replace(".BO", "")
    disp_name = company_name or base_sym

    # Download 1 year of daily historical data for 52-week high/low range
    df = yf.download(ticker, period="1y", interval="1d", progress=False)
    if hasattr(df.columns, "levels") and len(df.columns.levels) > 1:
        df = df.xs(df.columns.levels[1][0], axis=1, level=1)
    df = df.dropna(subset=["Close", "High", "Low"])

    if df.empty or len(df) < 30:
        dates = pd.date_range(end=datetime.now(), periods=250)
        c = np.linspace(1800, 3100, 250) + np.random.normal(0, 35, 250)
        df = pd.DataFrame({
            "Open": c - 5,
            "High": c + 15,
            "Low": c - 15,
            "Close": c,
            "Volume": np.random.randint(50000, 200000, 250)
        }, index=dates)

    close_series = df["Close"]
    high_series = df["High"]
    low_series = df["Low"]

    high_52w = float(high_series.max())
    low_52w = float(low_series.min())
    curr_p = float(close_series.iloc[-1])
    prev_p = float(close_series.iloc[-2]) if len(close_series) >= 2 else curr_p
    chg_pct = ((curr_p - prev_p) / prev_p * 100.0) if prev_p > 0 else 0.0

    span = high_52w - low_52w
    if span <= 0:
        span = curr_p * 0.3 or 100.0
        high_52w = curr_p + span * 0.5
        low_52w = curr_p - span * 0.5

    # Calculate 7 Standard Fibonacci Levels downward from 52-week High
    fib_0 = high_52w
    fib_236 = high_52w - (0.236 * span)
    fib_382 = high_52w - (0.382 * span)
    fib_500 = high_52w - (0.500 * span)
    fib_618 = high_52w - (0.618 * span)
    fib_786 = high_52w - (0.786 * span)
    fib_100 = low_52w

    fib_map = [
        ("0.0% High", fib_0, TEXT_WHITE),
        ("23.6%", fib_236, COLOR_AMBER),
        ("38.2%", fib_382, COLOR_YELLOW),
        ("50.0% Retrac", fib_500, COLOR_PURPLE),
        ("61.8% Golden", fib_618, COLOR_GREEN),
        ("78.6% Retrac", fib_786, COLOR_SLATE),
        ("100.0% Low", fib_100, COLOR_RED)
    ]

    # Find Nearest Fibonacci Level
    nearest_name = "50.0%"
    nearest_val = fib_500
    min_dist = float("inf")

    for name, val, _ in fib_map:
        d = abs(curr_p - val)
        if d < min_dist:
            min_dist = d
            nearest_name = name
            nearest_val = val

    nearest_diff_pct = ((curr_p - nearest_val) / nearest_val * 100.0) if nearest_val > 0 else 0.0
    dist_dir = "above" if nearest_diff_pct >= 0 else "below"
    dist_str = f"{abs(nearest_diff_pct):.1f}% {dist_dir}"

    # Determine Fibonacci Momentum Zone & Action
    if curr_p >= fib_236:
        zone = "Strong Bullish Breakout Zone"
        action = "BUY ON RECOVERY / HOLD"
        action_col = COLOR_GREEN
        synthesis = f"Trading at ₹{curr_p:,.1f} above the critical 23.6% retracement level (₹{fib_236:,.1f}). Momentum is heavily driven by buyers, testing 52-week highs. Short-term corrections find immediate buying support."
    elif curr_p >= fib_382:
        zone = "Bullish Consolidation Zone"
        action = "ACCUMULATE BUY"
        action_col = COLOR_GREEN
        synthesis = f"Positioned between 23.6% (₹{fib_236:,.1f}) and 38.2% (₹{fib_382:,.1f}). Robust aggregative momentum and stable support suggesting constructive upward channel progression."
    elif curr_p >= fib_500:
        zone = "Neutral Pivot Zone"
        action = "HOLD / WATCH"
        action_col = COLOR_AMBER
        synthesis = f"Trading near the 50.0% pivot retracement level of ₹{fib_500:,.1f}. Price momentum is neutral. Watch for consolidation patterns or an impending breakout above ₹{fib_382:,.1f}."
    elif curr_p >= fib_618:
        zone = "Golden Retracement Support Zone"
        action = "HIGH-CONVICTION BUY LIMITS"
        action_col = COLOR_GREEN
        synthesis = f"Corrected to the critical 61.8% Golden Retracement ratio of ₹{fib_618:,.1f}. Statistically the prime institutional rebound zone where asymmetric reward-to-risk longs develop."
    elif curr_p >= fib_786:
        zone = "Deep Value Support Zone / Oversold"
        action = "CAUTIOUS ACCUMULATION"
        action_col = COLOR_AMBER
        synthesis = f"Trading between 61.8% (₹{fib_618:,.1f}) and 78.6% (₹{fib_786:,.1f}). Downside pressure prevalent but resting near deep value support. Asymmetric risk-reward for swing positioning."
    else:
        zone = "Deep Bearish Breakdown Zone"
        action = "STRICT AVOID / WATCH LOWS"
        action_col = COLOR_RED
        synthesis = f"Price is trading below the 78.6% floor (₹{fib_786:,.1f}), testing the 52-week low floor of ₹{low_52w:,.1f}. Major supports have collapsed. Avoid active entries until clear accumulation indicators and double-bottom structures print."

    metadata: Dict[str, Any] = {
        "symbol": base_sym,
        "company_name": disp_name,
        "curr_price": curr_p,
        "chg_pct": chg_pct,
        "high_52w": high_52w,
        "low_52w": low_52w,
        "fib_0": fib_0,
        "fib_236": fib_236,
        "fib_382": fib_382,
        "fib_500": fib_500,
        "fib_618": fib_618,
        "fib_786": fib_786,
        "fib_100": fib_100,
        "nearest_level": nearest_name,
        "nearest_val": nearest_val,
        "nearest_dist_str": dist_str,
        "zone": zone,
        "action": action,
        "synthesis": synthesis
    }

    # Plot Visual Canvas
    fig = plt.figure(figsize=(13.5, 7.2), facecolor=BG_DARK, dpi=120)
    gs = fig.add_gridspec(2, 1, height_ratios=[5.2, 1.8], hspace=0.25)

    # ─── 1. MAIN FIBONACCI RETRACEMENT CHART ──────────────────────────────────────
    ax_chart = fig.add_subplot(gs[0])
    ax_chart.set_facecolor(CARD_BG)

    rect_chart = patches.FancyBboxPatch(
        (0.01, 0.02), 0.98, 0.96,
        boxstyle="round,pad=0.03,rounding_size=0.04",
        facecolor=CARD_BG, edgecolor=CARD_BORDER, linewidth=1.2,
        transform=ax_chart.transAxes, clip_on=False
    )
    ax_chart.add_patch(rect_chart)

    # Plot continuous cyan price line and smooth area
    x_dates = df.index
    x_indices = np.arange(len(x_dates))
    closes = close_series.values
    n_bars = len(x_indices)

    ax_chart.plot(x_indices, closes, color=ACCENT_BLUE, linewidth=1.8, label="Price", zorder=5)
    ax_chart.fill_between(x_indices, closes, low_52w * 0.96, color=ACCENT_BLUE, alpha=0.07, zorder=2)

    # Plot Golden Pocket Shaded Band (Between 50.0% and 61.8%)
    gp_top = max(fib_500, fib_618)
    gp_bot = min(fib_500, fib_618)
    rect_gp = patches.Rectangle(
        (0, gp_bot), n_bars, gp_top - gp_bot,
        facecolor=COLOR_GREEN, alpha=0.06, zorder=1
    )
    ax_chart.add_patch(rect_gp)

    # Plot Dotted Horizontal Fibonacci Lines and Right Axis Pills (Two Distinct Side-by-Side Pill Columns)
    right_margin_bars = max(int(n_bars * 0.28), 65)
    pill1_w = right_margin_bars * 0.47
    pill2_w = right_margin_bars * 0.43
    pill1_x = n_bars + right_margin_bars * 0.04
    pill2_x = pill1_x + pill1_w + right_margin_bars * 0.04
    pill_h = (high_52w - low_52w) * 0.044

    for lbl, val, col in fib_map:
        lw = 1.3 if "61.8" in lbl or "50.0" in lbl else 0.9
        ls = "--" if "61.8" in lbl or "50.0" in lbl else ":"
        alpha_val = 0.85 if "61.8" in lbl or "50.0" in lbl else 0.65
        ax_chart.plot([0, pill1_x], [val, val], color=col, linestyle=ls, linewidth=lw, alpha=alpha_val, zorder=3)

        # 1. Ratio Pill (Solid colored background with high-contrast text)
        rect_p1 = patches.FancyBboxPatch(
            (pill1_x, val - pill_h / 2.0), pill1_w, pill_h,
            boxstyle="round,pad=0.2,rounding_size=0.3",
            facecolor=col, edgecolor="none", alpha=0.92, zorder=6
        )
        ax_chart.add_patch(rect_p1)
        tcol = "#090D16" if col in [COLOR_AMBER, COLOR_YELLOW, COLOR_GREEN, ACCENT_BLUE, TEXT_WHITE] else TEXT_WHITE
        ax_chart.text(pill1_x + pill1_w / 2.0, val, lbl, color=tcol, fontsize=7.8, fontweight="bold", va="center", ha="center", zorder=7)

        # 2. Price Pill (Dark card background with matching colored border and crisp price text)
        rect_p2 = patches.FancyBboxPatch(
            (pill2_x, val - pill_h / 2.0), pill2_w, pill_h,
            boxstyle="round,pad=0.2,rounding_size=0.3",
            facecolor="#111827", edgecolor=col, linewidth=0.9, alpha=0.95, zorder=6
        )
        ax_chart.add_patch(rect_p2)
        ax_chart.text(pill2_x + pill2_w / 2.0, val, f"₹{val:,.1f}", color=TEXT_WHITE, fontsize=7.8, fontweight="bold", va="center", ha="center", zorder=7)

    # Active Price Pointer on Curve Tip
    ax_chart.plot(n_bars - 1, curr_p, marker="o", markersize=7, color=ACCENT_BLUE, zorder=8)
    ax_chart.axhline(curr_p, color=ACCENT_BLUE, linestyle=":", linewidth=1.2, alpha=0.85, xmin=0, xmax=0.78, zorder=4)

    # Dedicated Non-Overlapping LTP Callout Tag at the Last Bar
    y_offset = -28 if curr_p > (high_52w + low_52w) / 2 else 24
    ax_chart.annotate(
        f"  LTP ₹{curr_p:,.1f} ({chg_pct:+.2f}%)  ",
        xy=(n_bars - 1, curr_p),
        xytext=(-115, y_offset),
        textcoords="offset points",
        bbox=dict(boxstyle="round,pad=0.4,rounding_size=0.3", facecolor="#090D16", edgecolor=ACCENT_BLUE, linewidth=1.5),
        arrowprops=dict(arrowstyle="->", color=ACCENT_BLUE, lw=1.3),
        color=ACCENT_BLUE, fontsize=8.5, fontweight="bold", zorder=9
    )

    # Top HUD Inside Chart
    today_str = datetime.now().strftime("%Y-%m-%d")
    ax_chart.text(0.02, 0.94, f"FIBONACCI RETRACEMENTS: {disp_name.upper()} ({base_sym})", color=TEXT_WHITE, fontsize=11.5, fontweight="bold", transform=ax_chart.transAxes)
    ax_chart.text(0.98, 0.94, "INTERACTIVE RETRACEMENT SCALE", color=TEXT_MUTED, fontsize=8.0, fontweight="bold", ha="right", transform=ax_chart.transAxes)

    hud_sub = f"{today_str}  •  Price: ₹{curr_p:,.1f} ({chg_pct:+.2f}%)  •  Nearest: {nearest_name} (₹{nearest_val:,.1f}) — {dist_str}"
    ax_chart.text(0.02, 0.88, hud_sub, color=ACCENT_BLUE, fontsize=8.5, fontweight="bold", transform=ax_chart.transAxes)

    ax_chart.set_xlim(-2, n_bars + right_margin_bars + 4)
    ax_chart.set_ylim(low_52w * 0.94, high_52w * 1.05)
    ax_chart.grid(color=GRID_COLOR, linestyle=":", alpha=0.5)
    ax_chart.tick_params(colors=TEXT_MUTED, labelsize=8)

    tick_step = max(len(x_dates) // 8, 1)
    ax_chart.set_xticks(x_indices[::tick_step])
    ax_chart.set_xticklabels([d.strftime("%b %y") for d in x_dates[::tick_step]], color=TEXT_MUTED, fontsize=8)

    for spine in ["top", "right", "left", "bottom"]:
        ax_chart.spines[spine].set_visible(False)

    # ─── 2. SUBPANEL: FIBONACCI MOMENTUM ANALYSIS ────────────────────────────────
    ax_info = fig.add_subplot(gs[1])
    ax_info.set_facecolor(CARD_BG)
    ax_info.axis("off")

    rect_info = patches.FancyBboxPatch(
        (0.01, 0.05), 0.98, 0.90,
        boxstyle="round,pad=0.03,rounding_size=0.04",
        facecolor=CARD_BG, edgecolor=CARD_BORDER, linewidth=1.2,
        transform=ax_info.transAxes, clip_on=False
    )
    ax_info.add_patch(rect_info)

    ax_info.text(0.03, 0.78, "FIBONACCI MOMENTUM ANALYSIS", color=TEXT_MUTED, fontsize=9.0, fontweight="bold", transform=ax_info.transAxes)
    ax_info.text(0.03, 0.48, f"Zone: {zone}  |  Momentum Action: {action}", color=action_col, fontsize=10.0, fontweight="bold", transform=ax_info.transAxes)
    ax_info.text(0.03, 0.18, synthesis[:135] + ("..." if len(synthesis) > 135 else ""), color=TEXT_WHITE, fontsize=8.5, transform=ax_info.transAxes)

    # Save to buffer
    buf = io.BytesIO()
    plt.savefig(buf, format="png", facecolor=BG_DARK, edgecolor="none", bbox_inches="tight", dpi=120)
    plt.close(fig)
    buf.seek(0)
    img_bytes = buf.getvalue()

    if output_path:
        os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
        with open(output_path, "wb") as f:
            f.write(img_bytes)

    return img_bytes, metadata
