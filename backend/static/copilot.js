/* ==========================================================================
   ApexQuant AI Copilot (Enterprise Edition — Gemini + 35 Live Tools)
   Features: Copy, Listen/TTS, Regenerate, Clear Chat, Export .md,
             Collapsible Templates, localStorage Persistence, Clickable Tickers
   ========================================================================== */
(function () {
  const STORAGE_KEY = "aq_copilot_messages_v1";

  const CATEGORIES = [
    { id: "morning", label: "Morning (6)" },
    { id: "ideas", label: "Idea Hunter (10)" },
    { id: "deepdive", label: "Deep Dive (8)" },
    { id: "compare", label: "Compare & Sectors (6)" },
    { id: "tax", label: "Portfolio & Tax (6)" },
    { id: "actions", label: "Actions & PDF (4)" },
  ];

  const TEMPLATES = {
    morning: [
      { title: "Morning Command Briefing", desc: "Portfolio P&L, risk flags, triggered alerts, 14D events & market breadth", prompt: "Run audit_portfolio_health, get_alerts_summary, get_events_and_earnings(days=14), and get_market_movers to give me today's portfolio P&L, risk flags, triggered alerts, and market breadth." },
      { title: "WhatsApp Digest Preview", desc: "Preview daily screener & wrap-up digests and flag portfolio stocks", prompt: "Preview today's screener and wrapup WhatsApp digests (preview_only=True) and cross-check any portfolio/watchlist stocks against get_11_screener_status." },
      { title: "Portfolio Movers & News", desc: "Compare holdings vs Nifty/Sensex + catalysts on top gainer & loser", prompt: "Fetch my portfolio via get_portfolio_and_watchlist, compare against get_market_movers, and run get_stock_catalysts_and_news on my top gainer and top loser." },
      { title: "Watchlist Trigger Check", desc: "Check active alerts and see which watchlist stocks are in Stage 2", prompt: "Pull my watchlist (get_portfolio_and_watchlist) and active alerts (get_alerts_summary), then check which watchlist stocks are in Stage 2." },
      { title: "30-Day Earnings & Split Guard", desc: "Upcoming splits, dividends, buybacks & earnings for your stocks", prompt: "Check my portfolio & watchlist against get_events_and_earnings(days=30) and list every holding/watchlist stock with upcoming splits, dividends, buybacks, or earnings." },
      { title: "Market Regime & Breadth", desc: "Gauge market breadth, sector leaders & 10-day index divergence", prompt: "Check get_market_movers, get_sector_radar(limit_per_sector=3), and get_smart_money_and_divergence(window=10) to tell me whether the market favors breakouts or defense." },
    ],
    ideas: [
      { title: "Top-Down Sector-to-Stock", desc: "Top 3 leading sectors + Top-Down quant picks + Reverse DCF check", prompt: "Use get_sector_radar to find the top 3 strongest sectors, run run_quant_screener(strategy='top_down', style='all'), and check get_reverse_dcf on the top 3 picks." },
      { title: "FII Buying + VCP Breakouts", desc: "Early FII accumulation overlapping with VCP & Stage 2 setups", prompt: "Cross-reference get_smart_money_fii_dii(mode='fii', opportunity_filter='EARLY') with run_11_quant_screener(screener='vcp') and run_11_quant_screener(screener='weinstein_stage2')." },
      { title: "Both FII+DII Buying + VSA", desc: "Stocks where both FIIs & DIIs increased stake + VSA accumulation", prompt: "Run get_smart_money_fii_dii(mode='both', opportunity_filter='ALL', limit=20), pick the top 3 by opportunity score, and verify accumulation with get_vsa_and_delivery_audit." },
      { title: "Watchlist-to-Buy Funnel", desc: "Find which watchlist stocks qualify in Quant & 11-Screener today", prompt: "Pull my watchlist (get_portfolio_and_watchlist), run run_quant_screener(strategy='hybrid', style='all', limit=50) and run_11_quant_screener(screener='multi_confluence'), and show which watchlist stocks qualify." },
      { title: "Oversold Mid-Caps (RSI < 35)", desc: "AI NL scan for oversold mid-caps + Reverse DCF & VSA check", prompt: "Run run_nl_rule_scanner(prompt='Scan for mid-cap stocks with RSI below 35'), then run get_reverse_dcf and get_vsa_and_delivery_audit on the top 3." },
      { title: "GARP Growth Leaders", desc: "Bottom-Up Growth picks + Strong Buy fuzzy rules + low P/E", prompt: "Run run_quant_screener(strategy='bottom_up', style='growth', limit=20) and run_rule_scan(rating_class='Strong Buy', limit=20), then check get_reverse_dcf on overlapping low-P/E names." },
      { title: "Deep Value + Cash Flow", desc: "Hybrid Value stocks verified for 5Y CFO/PAT > 90% & Bear downside", prompt: "Run run_quant_screener(strategy='hybrid', style='value', limit=15) and verify 5Y CFO/PAT > 90% and Bear-Case downside using get_reverse_dcf for the top 5." },
      { title: "Multi-Confluence + P&L", desc: "Top 5 multi-screener setups cross-checked with P&L & Reverse DCF", prompt: "Fetch top 5 setups via get_confluence_story_and_setups(limit=5) and cross-check their P&L growth and Reverse DCF." },
      { title: "Pocket Pivot + Delivery", desc: "Stealth Pocket Pivot accumulation + high-delivery shockers", prompt: "Run run_11_quant_screener(screener='pocket_pivot') alongside run_technical_scans() delivery shockers, and audit the top 3 with get_vsa_and_delivery_audit." },
      { title: "Custom & Screener.in Screens", desc: "Inspect your saved custom screens & external Screener.in screens", prompt: "List my saved screens (get_saved_custom_screens) and external Screener.in screens (get_external_screener_screens), then check Stage 2 and Reverse DCF on top picks." },
    ],
    deepdive: [
      { title: "Full 360 Stock Deep Dive", desc: "Dossier, VSA/delivery, 30D catalysts & 5Y drawdown for {SYM}", prompt: "For {SYM}, combine get_full_dossier_context, get_vsa_and_delivery_audit, get_stock_catalysts_and_news, and get_returns_and_drawdown into a complete institutional memo." },
      { title: "Pre-Trade Sanity Check", desc: "TradePsych behavioral mirror, 11-screeners & VSA before buying {SYM}", prompt: "Before I buy {SYM} for a swing trade, run check_trade_psychology(symbol='{SYM}', action='BUY', horizon='swing'), get_11_screener_status, get_reverse_dcf, and get_vsa_and_delivery_audit." },
      { title: "Cash Flow & ROCE Audit", desc: "10Y Cash Flow, CFO/EBITDA, working capital days & ROCE for {SYM}", prompt: "For {SYM}, combine get_stock_financials_screener(section='cash_flow', live_refresh=True), ratios, and get_reverse_dcf to audit CFO/EBITDA, working capital days, and ROCE trend." },
      { title: "Quarterly P&L Inflection", desc: "Latest quarterly & annual P&L trend + Fuzzy rule score for {SYM}", prompt: "Pull get_stock_financials_screener(symbol='{SYM}', section='quarterly', live_refresh=True) and profit_loss alongside run_rule_scan(symbol='{SYM}')." },
      { title: "Balance Sheet & Debt Stress", desc: "Reserves, borrowings, Altman-Z, Piotroski & drawdown for {SYM}", prompt: "Combine get_stock_financials_screener(symbol='{SYM}', section='balance_sheet', live_refresh=True) with get_stock_profile_summary('{SYM}') and get_returns_and_drawdown('{SYM}')." },
      { title: "Std DCF vs Reverse DCF", desc: "Compare intrinsic fair value MoS vs implied 5Y EPS growth for {SYM}", prompt: "Compare get_stock_profile_summary('{SYM}') Standard DCF MoS against get_reverse_dcf('{SYM}') implied EPS growth and Bear/Base/Bull CAGR." },
      { title: "Drawdown & Recovery Profile", desc: "5Y max drawdown, fuzzy rules & VSA demand/supply for {SYM}", prompt: "Run get_returns_and_drawdown('{SYM}', period='5y'), run_rule_scan('{SYM}'), and get_vsa_and_delivery_audit('{SYM}') to diagnose the drawdown." },
      { title: "Confluence Memo + 6P PDF", desc: "Investment committee memo & generate 6-page PDF for {SYM}", prompt: "Run get_confluence_story_and_setups(symbol='{SYM}'), get_full_dossier_context('{SYM}'), and generate the 6-page PDF via generate_stock_dossier_pdf('{SYM}', format='full')." },
    ],
    compare: [
      { title: "Rival Battleground Showdown", desc: "Head-to-head Battleground, Reverse DCF & 5Y returns vs peers", prompt: "Run compare_stocks_battleground('{SYM},KEI,FINCABLES'), plus get_reverse_dcf and get_returns_and_drawdown on the top 2." },
      { title: "Peer Valuation Spread", desc: "Pull Screener.in peers for {SYM} & benchmark top 3 side-by-side", prompt: "Fetch get_stock_financials_screener('{SYM}', section='all', live_refresh=True) for its peers, then run compare_stocks_battleground on the top 3 peers." },
      { title: "Lagging Sector Exit Audit", desc: "Find weakest sectors, check held exposure & run TradePsych SELL", prompt: "Check get_sector_radar() for the weakest sectors, see which of my holdings sit in lagging sectors, and audit them with check_trade_psychology(action='SELL')." },
      { title: "52W High Breakouts vs DCF", desc: "Check 52W high breakout leaders for valuation safety", prompt: "Take the Near 52W High leaders from run_technical_scans() and run get_reverse_dcf on the top 5." },
      { title: "Golden Cross + Quality", desc: "Filter 50/200 Golden Crossovers by fundamentals & fuzzy score", prompt: "Pull Golden Crossovers from run_technical_scans() and cross-check the top 5 with get_stock_profile_summary and run_rule_scan." },
      { title: "IPO Pipeline & Post-Listing", desc: "Bidding-open IPOs by GMP + sector momentum check", prompt: "Run get_ipo_tracker(include_upcoming=True, limit=20) and cross-check the top GMP bidding-open IPOs' sectors using get_sector_radar()." },
    ],
    tax: [
      { title: "Tax Harvest + Fuzzy Swaps", desc: "STCG/LTCG tax liability, harvestable losses & rotation ideas", prompt: "Run audit_portfolio_health() and get_portfolio_tax_and_swaps(include_transactions=False) to match risk-flag holdings with tax-loss harvesting and Fuzzy Swaps." },
      { title: "Verify Suggested Swaps", desc: "Battleground & Reverse DCF on top 3 suggested Fuzzy Swaps", prompt: "Take the top 3 swap_recommendations from get_portfolio_tax_and_swaps() and run compare_stocks_battleground + get_reverse_dcf on each pair." },
      { title: "Top 5 Concentration Audit", desc: "Stage 1-4 & VSA distribution check on your 5 largest positions", prompt: "Run audit_portfolio_health(), identify my top 5 holdings by weight_pct, and check get_11_screener_status + get_vsa_and_delivery_audit on each." },
      { title: "Recent IPO Breakout Hunt", desc: "Filter buy-signal recent IPOs by Stage 2 & VSA accumulation", prompt: "Get top buy-signal IPOs from get_ipo_tracker(signal='buy', limit=15) and run get_11_screener_status + get_vsa_and_delivery_audit on the top 3." },
      { title: "Oldest Holdings Compounding", desc: "Multi-year CAGR, drawdown & P&L check on oldest holdings", prompt: "For my 3 oldest holdings in get_portfolio_tax_and_swaps(include_transactions=True), run get_returns_and_drawdown and profit_loss." },
      { title: "RS New High + Divergence", desc: "Stocks making RS highs during pullbacks (20D divergence)", prompt: "Combine get_smart_money_and_divergence(window=20) with run_11_quant_screener(screener='rs_line_new_high')." },
    ],
    actions: [
      { title: "Generate 6-Page Dossier PDF", desc: "Build the 6-page Institutional Research Dossier PDF for {SYM}", prompt: "Generate the 6-page Institutional Research Dossier PDF for {SYM} using generate_stock_dossier_pdf." },
      { title: "Set Pivot & SL Alerts", desc: "Fetch pivot & stop-loss for {SYM} and create matching alerts", prompt: "Check pivot_price and stop_loss for {SYM} via get_11_screener_status, then create matching alerts with create_price_alert." },
      { title: "Add Stock to Watchlist", desc: "Check Stage 1-4 status for {SYM} and add to watchlist", prompt: "Check Stage 1-4 status for {SYM} and add it to my watchlist using add_to_watchlist." },
      { title: "Audit MCP Log & Cleanup", desc: "Review recent MCP actions and list active/triggered alerts", prompt: "Show recent get_mcp_audit_log entries and list all active/triggered alerts via get_alerts_summary." },
    ],
  };

  const DEFAULT_WELCOME = [
    {
      role: "assistant",
      text: "Welcome to **ApexQuant AI Copilot**. Ask any market-wide, portfolio, or stock-specific question — or pick a pre-defined workflow template above. Every answer is grounded in live calls to your 35 ApexQuant tools.",
      tools_used: [],
    },
  ];

  function loadSavedMessages() {
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      if (raw) {
        const parsed = JSON.parse(raw);
        if (Array.isArray(parsed) && parsed.length > 0) return parsed;
      }
    } catch (_e) {}
    return DEFAULT_WELCOME.slice();
  }

  function saveMessages(msgs) {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(msgs.slice(-30)));
    } catch (_e) {}
  }

  const state = {
    activeCat: "morning",
    templatesCollapsed: false,
    drawerOpen: false,
    loading: false,
    speakingIdx: null,
    activeSymbol: "",
    messages: loadSavedMessages(),
  };

  function escHtml(str) {
    return String(str || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function stripMarkdownForSpeech(md) {
    return String(md || "")
      .replace(/[#*`|>_-]+/g, " ")
      .replace(/\s+/g, " ")
      .trim();
  }

  function renderMarkdown(md) {
    const lines = String(md || "").split(/\r?\n/);
    let html = "";
    let inList = false;
    let inTable = false;

    const fmtInline = (s) =>
      escHtml(s)
        .replace(/`([^`]+)`/g, (_, code) => {
          const cleanSym = code.trim().replace(/\.(NS|BO)$/i, "");
          if (/^[A-Z0-9&-]{2,14}(\.(NS|BO))?$/.test(code.trim())) {
            return `<button type="button" class="aq-cp-ticker-chip" onclick="window.aqCopilotSetSymbol('${escHtml(cleanSym)}')" title="Set ${escHtml(cleanSym)} as active context">${escHtml(code)}</button>`;
          }
          return `<code class="aq-cp-code">${escHtml(code)}</code>`;
        })
        .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
        .replace(/\*([^*]+)\*/g, "<em>$1</em>");

    for (let i = 0; i < lines.length; i++) {
      const raw = lines[i];
      const line = raw.trim();

      if (line.startsWith("|") && line.endsWith("|")) {
        const cells = line.slice(1, -1).split("|").map((c) => c.trim());
        if (cells.every((c) => /^[:\- ]+$/.test(c))) continue;
        if (!inTable) {
          if (inList) { html += "</ul>"; inList = false; }
          html += '<div class="aq-cp-table-wrap"><table class="aq-cp-table"><thead><tr>' +
            cells.map((c) => `<th>${fmtInline(c)}</th>`).join("") +
            "</tr></thead><tbody>";
          inTable = true;
        } else {
          html += "<tr>" + cells.map((c) => `<td>${fmtInline(c)}</td>`).join("") + "</tr>";
        }
        continue;
      } else if (inTable) {
        html += "</tbody></table></div>";
        inTable = false;
      }

      if (!line) {
        if (inList) { html += "</ul>"; inList = false; }
        continue;
      }

      if (/^#{1,6}\s+/.test(line)) {
        if (inList) { html += "</ul>"; inList = false; }
        const lvl = Math.min(4, line.match(/^#+/)[0].length);
        const txt = line.replace(/^#+\s+/, "");
        html += `<h${lvl} class="aq-cp-h aq-cp-h${lvl}">${fmtInline(txt)}</h${lvl}>`;
      } else if (/^[-*•]\s+/.test(line) || /^\d+\.\s+/.test(line)) {
        if (!inList) { html += '<ul class="aq-cp-ul">'; inList = true; }
        const txt = line.replace(/^([-*•]|\d+\.)\s+/, "");
        html += `<li>${fmtInline(txt)}</li>`;
      } else if (line === "---") {
        if (inList) { html += "</ul>"; inList = false; }
        html += '<hr class="aq-cp-hr">';
      } else {
        if (inList) { html += "</ul>"; inList = false; }
        html += `<p class="aq-cp-p">${fmtInline(line)}</p>`;
      }
    }
    if (inTable) html += "</tbody></table></div>";
    if (inList) html += "</ul>";
    return html || `<p class="aq-cp-p">${fmtInline(md)}</p>`;
  }

  function syncActiveSymbolFromApp() {
    const appSym = (window.currentActiveSymbol || "").trim().toUpperCase().replace(/\.(NS|BO)$/i, "");
    if (appSym && !state.activeSymbol) {
      state.activeSymbol = appSym;
    }
  }

  function buildTemplatesHtml(prefix) {
    const sym = state.activeSymbol || "POLYCAB";
    const catsHtml = CATEGORIES.map(
      (c) => `<button type="button" class="aq-cp-cat-btn ${c.id === state.activeCat ? "active" : ""}" onclick="window.aqCopilotSelectCat('${c.id}')">${escHtml(c.label)}</button>`
    ).join("");

    const list = TEMPLATES[state.activeCat] || [];
    const chipsHtml = list
      .map((t) => {
        const pText = t.prompt.replace(/\{SYM\}/g, sym);
        const dText = (t.desc || pText).replace(/\{SYM\}/g, sym);
        return `<button type="button" class="aq-cp-tpl-card" onclick="window.aqCopilotUseTemplate('${prefix}', this.dataset.prompt)" data-prompt="${escHtml(pText)}">
          <div class="aq-cp-tpl-title">${escHtml(t.title)}</div>
          <div class="aq-cp-tpl-sub">${escHtml(dText)}</div>
        </button>`;
      })
      .join("");

    return { catsHtml, chipsHtml };
  }

  function buildMessagesHtml(prefix) {
    return state.messages
      .map((m, idx) => {
        if (m.role === "user") {
          return `<div class="aq-cp-msg-row user"><div class="aq-cp-bubble user">${escHtml(m.text)}</div></div>`;
        }
        const tools = Array.isArray(m.tools_used) ? m.tools_used : [];
        let toolsHtml = "";
        if (tools.length > 0) {
          const pills = tools
            .map((t) => {
              const args = t.args || {};
              const tag = args.symbol || args.symbols || args.screener || args.mode || "";
              const label = tag ? `${t.tool} (${String(tag).slice(0, 18)})` : t.tool;
              return `<span class="aq-cp-tool-pill ${t.ok ? "ok" : "err"}">⚙️ ${escHtml(label)}</span>`;
            })
            .join("");
          const rawId = `${prefix}-raw-${idx}`;
          const rawJson = escHtml(JSON.stringify(tools, null, 2));
          toolsHtml = `
            <div class="aq-cp-provenance">
              <div class="aq-cp-provenance-pills"><span class="aq-cp-prov-lbl">Tools Used:</span>${pills}</div>
              <pre id="${rawId}" class="aq-cp-raw-pre">${rawJson}</pre>
            </div>`;
        }

        const isSpeaking = state.speakingIdx === idx;
        const canRegen = idx > 0 && state.messages[idx - 1]?.role === "user";
        const rawToggleBtn = tools.length > 0
          ? `<button type="button" class="aq-cp-act-btn" onclick="document.getElementById('${prefix}-raw-${idx}').classList.toggle('open')">{} Raw JSON</button>`
          : "";
        const regenBtn = canRegen
          ? `<button type="button" class="aq-cp-act-btn" onclick="window.aqCopilotRegenerate(${idx})">🔄 Regenerate</button>`
          : "";

        const actionBar = `
          <div class="aq-cp-action-bar">
            <button type="button" class="aq-cp-act-btn" id="${prefix}-copy-${idx}" onclick="window.aqCopilotCopyMsg(${idx}, '${prefix}-copy-${idx}')">📋 Copy</button>
            <button type="button" class="aq-cp-act-btn ${isSpeaking ? "active" : ""}" onclick="window.aqCopilotSpeakMsg(${idx})">${isSpeaking ? "⏹ Stop" : "🔊 Listen"}</button>
            ${regenBtn}
            ${rawToggleBtn}
          </div>`;

        return `<div class="aq-cp-msg-row assistant">
          <div class="aq-cp-bubble assistant">
            <div class="aq-cp-md">${renderMarkdown(m.text)}</div>
            ${toolsHtml}
            ${actionBar}
          </div>
        </div>`;
      })
      .join("");
  }

  function renderContainer(prefix) {
    const root = document.getElementById(`${prefix}-root`);
    if (!root) return;

    const { catsHtml, chipsHtml } = buildTemplatesHtml(prefix);
    const msgsHtml = buildMessagesHtml(prefix);
    const ctxPill = state.activeSymbol
      ? `<span class="aq-cp-ctx-pill">Context: <strong>${escHtml(state.activeSymbol)}</strong> <button type="button" onclick="window.aqCopilotSetSymbol('')" title="Clear stock context for generic queries">✕</button></span>`
      : `<span class="aq-cp-ctx-pill generic">Mode: <strong>Global / Any Market Query</strong></span>`;

    const inputEl = document.getElementById(`${prefix}-input`);
    const draftVal = inputEl ? inputEl.value : "";

    root.innerHTML = `
      <div class="aq-cp-shell">
        <div class="aq-cp-topbar">
          <div class="aq-cp-ctx-row">
            ${ctxPill}
            <div class="aq-cp-sym-picker" style="position: relative;">
              <input type="text" id="${prefix}-sym-input" placeholder="Search stock (e.g. Polycab)" autocomplete="off" value="${escHtml(state.activeSymbol)}" oninput="window.aqCopilotSuggest('${prefix}', this.value)" onkeydown="if(event.key==='Enter'){window.aqCopilotSetSymbol(this.value)}" />
              <button type="button" onclick="window.aqCopilotSetSymbol(document.getElementById('${prefix}-sym-input').value)">Set</button>
              <div id="${prefix}-sym-ac" class="aq-cp-sym-ac" style="display:none;"></div>
            </div>
          </div>
          <div class="aq-cp-header-actions">
            <button type="button" class="aq-cp-clear-btn" onclick="window.aqCopilotToggleTemplates()" title="Show/Hide workflow templates">${state.templatesCollapsed ? "📚 Templates ▾" : "📚 Hide Templates ▴"}</button>
            <button type="button" class="aq-cp-clear-btn" onclick="window.aqCopilotExportMd()" title="Download chat as Markdown">⬇️ Export</button>
            <button type="button" class="aq-cp-clear-btn" onclick="window.aqCopilotClearChat()" title="Clear chat messages">🗑️ Clear</button>
            <button type="button" class="aq-cp-clear-btn" onclick="window.aqCopilotResetChat()" title="Start a new chat">New Chat</button>
          </div>
        </div>

        ${state.templatesCollapsed ? "" : `<div class="aq-cp-cat-strip">${catsHtml}</div><div class="aq-cp-tpl-grid">${chipsHtml}</div>`}

        <div id="${prefix}-thread" class="aq-cp-thread">
          ${msgsHtml}
          ${state.loading ? '<div class="aq-cp-msg-row assistant"><div class="aq-cp-bubble assistant loading">⏳ Running ApexQuant tools &amp; synthesizing grounded response...</div></div>' : ""}
        </div>

        <div class="aq-cp-composer">
          <textarea id="${prefix}-input" rows="2" placeholder="Ask anything about Indian stocks, your portfolio, sectors, IPOs, or tap a template above..." onkeydown="if(event.key==='Enter' && !event.shiftKey){event.preventDefault(); window.aqCopilotSend('${prefix}');}">${escHtml(draftVal)}</textarea>
          <button type="button" class="aq-cp-send-btn" ${state.loading ? "disabled" : ""} onclick="window.aqCopilotSend('${prefix}')">${state.loading ? "Running..." : "Ask AI"}</button>
        </div>
      </div>
    `;

    const thread = document.getElementById(`${prefix}-thread`);
    if (thread) thread.scrollTop = thread.scrollHeight;
  }

  function renderAll() {
    renderContainer("aq-cp-page");
    if (state.drawerOpen) renderContainer("aq-cp-drawer");
  }

  window.aqCopilotSelectCat = function (catId) {
    state.activeCat = catId;
    state.templatesCollapsed = false;
    renderAll();
  };

  window.aqCopilotToggleTemplates = function () {
    state.templatesCollapsed = !state.templatesCollapsed;
    renderAll();
  };

  window.aqCopilotSetSymbol = function (sym) {
    state.activeSymbol = String(sym || "").trim().toUpperCase().replace(/\.(NS|BO)$/i, "");
    renderAll();
  };

  let _acTimer = null;
  window.aqCopilotSuggest = function (prefix, query) {
    const box = document.getElementById(`${prefix}-sym-ac`);
    if (!box) return;
    const q = String(query || "").trim();
    if (q.length < 2) {
      box.style.display = "none";
      box.innerHTML = "";
      return;
    }
    clearTimeout(_acTimer);
    _acTimer = setTimeout(async function () {
      try {
        const res = await fetch(`/api/search/suggestions?q=${encodeURIComponent(q)}`);
        const items = await res.json();
        if (!Array.isArray(items) || items.length === 0) {
          box.style.display = "none";
          return;
        }
        box.innerHTML = items
          .slice(0, 8)
          .map((it) => {
            const sym = String(it.base_symbol || it.symbol || "").replace(/\.(NS|BO)$/i, "");
            const name = it.name || sym;
            const sec = it.sector || "";
            return `<button type="button" class="aq-cp-sym-ac-item" onclick="window.aqCopilotSetSymbol('${escHtml(sym)}')">
              <span class="aq-cp-ac-sym">${escHtml(sym)}</span>
              <span class="aq-cp-ac-name">${escHtml(name)}</span>
              ${sec ? `<span class="aq-cp-ac-sec">${escHtml(sec)}</span>` : ""}
            </button>`;
          })
          .join("");
        box.style.display = "block";
      } catch (_e) {
        box.style.display = "none";
      }
    }, 200);
  };

  window.aqCopilotUseTemplate = function (prefix, promptText) {
    const el = document.getElementById(`${prefix}-input`);
    if (el) {
      el.value = promptText;
      el.focus();
    }
  };

  window.aqCopilotCopyMsg = async function (idx, btnId) {
    const m = state.messages[idx];
    if (!m) return;
    try {
      await navigator.clipboard.writeText(m.text || "");
      const btn = document.getElementById(btnId);
      if (btn) {
        const orig = btn.textContent;
        btn.textContent = "✓ Copied";
        setTimeout(() => { btn.textContent = orig; }, 1500);
      }
    } catch (_e) {}
  };

  window.aqCopilotSpeakMsg = function (idx) {
    if (!("speechSynthesis" in window)) return;
    if (state.speakingIdx === idx) {
      window.speechSynthesis.cancel();
      state.speakingIdx = null;
      renderAll();
      return;
    }
    const m = state.messages[idx];
    if (!m) return;
    window.speechSynthesis.cancel();
    const utter = new SpeechSynthesisUtterance(stripMarkdownForSpeech(m.text));
    utter.rate = 1.02;
    utter.onend = function () {
      state.speakingIdx = null;
      renderAll();
    };
    utter.onerror = function () {
      state.speakingIdx = null;
      renderAll();
    };
    state.speakingIdx = idx;
    renderAll();
    window.speechSynthesis.speak(utter);
  };

  window.aqCopilotRegenerate = function (assistantIdx) {
    if (state.loading) return;
    const prevUser = state.messages[assistantIdx - 1];
    if (!prevUser || prevUser.role !== "user") return;
    const promptText = prevUser.text;
    state.messages = state.messages.slice(0, assistantIdx - 1);
    saveMessages(state.messages);
    _dispatchMessage(promptText);
  };

  window.aqCopilotExportMd = function () {
    const lines = ["# ApexQuant AI Copilot Session", `Exported: ${new Date().toLocaleString()}`, ""];
    state.messages.forEach((m) => {
      lines.push(m.role === "user" ? `## You\n${m.text}\n` : `## ApexQuant AI\n${m.text}\n`);
      if (Array.isArray(m.tools_used) && m.tools_used.length > 0) {
        lines.push(`*Tools Used:* ${m.tools_used.map((t) => t.tool).join(", ")}\n`);
      }
      lines.push("---\n");
    });
    const blob = new Blob([lines.join("\n")], { type: "text/markdown;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `ApexQuant_Copilot_${new Date().toISOString().slice(0, 10)}.md`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  };

  window.aqCopilotClearChat = function () {
    if ("speechSynthesis" in window) window.speechSynthesis.cancel();
    state.speakingIdx = null;
    state.messages = DEFAULT_WELCOME.slice();
    saveMessages(state.messages);
    renderAll();
  };

  window.aqCopilotResetChat = function () {
    if ("speechSynthesis" in window) window.speechSynthesis.cancel();
    state.speakingIdx = null;
    state.templatesCollapsed = false;
    state.messages = [
      {
        role: "assistant",
        text: "Started a fresh chat. Ask any market-wide, portfolio, or stock-specific question — or tap a workflow template above.",
        tools_used: [],
      },
    ];
    saveMessages(state.messages);
    renderAll();
  };

  async function _dispatchMessage(msg) {
    const history = state.messages
      .filter((m) => m.role === "user" || m.role === "assistant")
      .slice(-8)
      .map((m) => ({ role: m.role, content: m.text }));

    state.messages.push({ role: "user", text: msg });
    saveMessages(state.messages);
    state.loading = true;
    renderAll();

    try {
      const resp = await fetch("/api/copilot/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          message: msg,
          history,
          active_symbol: state.activeSymbol || null,
        }),
      });
      const data = await resp.json();
      if (!resp.ok) {
        throw new Error(data.detail || `HTTP ${resp.status}`);
      }
      state.messages.push({
        role: "assistant",
        text: data.reply || "Completed.",
        tools_used: data.tools_used || [],
      });
    } catch (err) {
      state.messages.push({
        role: "assistant",
        text: `Error reaching ApexQuant AI Copilot: ${err.message}`,
        tools_used: [],
      });
    } finally {
      state.loading = false;
      saveMessages(state.messages);
      renderAll();
    }
  }

  window.aqCopilotSend = function (prefix) {
    if (state.loading) return;
    const el = document.getElementById(`${prefix}-input`);
    const msg = el ? el.value.trim() : "";
    if (!msg) return;
    if (el) el.value = "";
    _dispatchMessage(msg);
  };

  window.openApexCopilotDrawer = function () {
    syncActiveSymbolFromApp();
    state.drawerOpen = true;
    const drawer = document.getElementById("aq-copilot-drawer");
    if (drawer) {
      drawer.style.display = "flex";
      renderContainer("aq-cp-drawer");
    }
  };

  window.closeApexCopilotDrawer = function () {
    state.drawerOpen = false;
    const drawer = document.getElementById("aq-copilot-drawer");
    if (drawer) drawer.style.display = "none";
  };

  window.initApexCopilotPage = function () {
    syncActiveSymbolFromApp();
    renderContainer("aq-cp-page");
  };

  document.addEventListener("DOMContentLoaded", function () {
    const sidebarBtn = document.getElementById("tab-copilot-btn");
    if (sidebarBtn) {
      sidebarBtn.addEventListener("click", function () {
        if (window.switchTab) window.switchTab("copilot");
        window.initApexCopilotPage();
      });
    }
    renderContainer("aq-cp-page");
  });
})();
