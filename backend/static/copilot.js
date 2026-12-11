/* ==========================================================================
   ApexQuant AI Copilot (Gemini Function Calling + 35 Live Tools)
   Unified Desktop Workspace (#tab-copilot) + Global Slide-Over Drawer (#aq-copilot-drawer)
   ========================================================================== */
(function () {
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
      { title: "Morning Command Briefing", prompt: "Run audit_portfolio_health, get_alerts_summary, get_events_and_earnings(days=14), and get_market_movers to give me today's portfolio P&L, risk flags, triggered alerts, and market breadth." },
      { title: "WhatsApp Digest Preview", prompt: "Preview today's screener and wrapup WhatsApp digests (preview_only=True) and cross-check any portfolio/watchlist stocks against get_11_screener_status." },
      { title: "Portfolio Movers & News", prompt: "Fetch my portfolio via get_portfolio_and_watchlist, compare against get_market_movers, and run get_stock_catalysts_and_news on my top gainer and top loser." },
      { title: "Watchlist Trigger Check", prompt: "Pull my watchlist (get_portfolio_and_watchlist) and active alerts (get_alerts_summary), then check which watchlist stocks are in Stage 2." },
      { title: "30-Day Earnings & Split Guard", prompt: "Check my portfolio & watchlist against get_events_and_earnings(days=30) and list every holding/watchlist stock with upcoming splits, dividends, buybacks, or earnings." },
      { title: "Market Regime & Breadth", prompt: "Check get_market_movers, get_sector_radar(limit_per_sector=3), and get_smart_money_and_divergence(window=10) to tell me whether the market favors breakouts or defense." },
    ],
    ideas: [
      { title: "Top-Down Sector-to-Stock", prompt: "Use get_sector_radar to find the top 3 strongest sectors, run run_quant_screener(strategy='top_down', style='all'), and check get_reverse_dcf on the top 3 picks." },
      { title: "FII Buying + VCP Breakouts", prompt: "Cross-reference get_smart_money_fii_dii(mode='fii', opportunity_filter='EARLY') with run_11_quant_screener(screener='vcp') and run_11_quant_screener(screener='weinstein_stage2')." },
      { title: "Both FII+DII Buying + VSA", prompt: "Run get_smart_money_fii_dii(mode='both', opportunity_filter='ALL', limit=20), pick the top 3 by opportunity score, and verify accumulation with get_vsa_and_delivery_audit." },
      { title: "Watchlist-to-Buy Funnel", prompt: "Pull my watchlist (get_portfolio_and_watchlist), run run_quant_screener(strategy='hybrid', style='all', limit=50) and run_11_quant_screener(screener='multi_confluence'), and show which watchlist stocks qualify." },
      { title: "Oversold Mid-Caps (RSI < 35)", prompt: "Run run_nl_rule_scanner(prompt='Scan for mid-cap stocks with RSI below 35'), then run get_reverse_dcf and get_vsa_and_delivery_audit on the top 3." },
      { title: "GARP Growth Leaders", prompt: "Run run_quant_screener(strategy='bottom_up', style='growth', limit=20) and run_rule_scan(rating_class='Strong Buy', limit=20), then check get_reverse_dcf on overlapping low-P/E names." },
      { title: "Deep Value + Cash Flow", prompt: "Run run_quant_screener(strategy='hybrid', style='value', limit=15) and verify 5Y CFO/PAT > 90% and Bear-Case downside using get_reverse_dcf for the top 5." },
      { title: "Multi-Confluence + P&L", prompt: "Fetch top 5 setups via get_confluence_story_and_setups(limit=5) and cross-check their P&L growth and Reverse DCF." },
      { title: "Pocket Pivot + Delivery", prompt: "Run run_11_quant_screener(screener='pocket_pivot') alongside run_technical_scans() delivery shockers, and audit the top 3 with get_vsa_and_delivery_audit." },
      { title: "Custom & Screener.in Screens", prompt: "List my saved screens (get_saved_custom_screens) and external Screener.in screens (get_external_screener_screens), then check Stage 2 and Reverse DCF on top picks." },
    ],
    deepdive: [
      { title: "Full 360 Stock Deep Dive", prompt: "For {SYM}, combine get_full_dossier_context, get_vsa_and_delivery_audit, get_stock_catalysts_and_news, and get_returns_and_drawdown into a complete institutional memo." },
      { title: "Pre-Trade Sanity Check", prompt: "Before I buy {SYM} for a swing trade, run check_trade_psychology(symbol='{SYM}', action='BUY', horizon='swing'), get_11_screener_status, get_reverse_dcf, and get_vsa_and_delivery_audit." },
      { title: "Cash Flow & ROCE Audit", prompt: "For {SYM}, combine get_stock_financials_screener(section='cash_flow', live_refresh=True), ratios, and get_reverse_dcf to audit CFO/EBITDA, working capital days, and ROCE trend." },
      { title: "Quarterly P&L Inflection", prompt: "Pull get_stock_financials_screener(symbol='{SYM}', section='quarterly', live_refresh=True) and profit_loss alongside run_rule_scan(symbol='{SYM}')." },
      { title: "Balance Sheet & Debt Stress", prompt: "Combine get_stock_financials_screener(symbol='{SYM}', section='balance_sheet', live_refresh=True) with get_stock_profile_summary('{SYM}') and get_returns_and_drawdown('{SYM}')." },
      { title: "Std DCF vs Reverse DCF", prompt: "Compare get_stock_profile_summary('{SYM}') Standard DCF MoS against get_reverse_dcf('{SYM}') implied EPS growth and Bear/Base/Bull CAGR." },
      { title: "Drawdown & Recovery Profile", prompt: "Run get_returns_and_drawdown('{SYM}', period='5y'), run_rule_scan('{SYM}'), and get_vsa_and_delivery_audit('{SYM}') to diagnose the drawdown." },
      { title: "Confluence Memo + 6P PDF", prompt: "Run get_confluence_story_and_setups(symbol='{SYM}'), get_full_dossier_context('{SYM}'), and generate the 6-page PDF via generate_stock_dossier_pdf('{SYM}', format='full')." },
    ],
    compare: [
      { title: "Rival Battleground Showdown", prompt: "Run compare_stocks_battleground('{SYM},KEI,FINCABLES'), plus get_reverse_dcf and get_returns_and_drawdown on the top 2." },
      { title: "Peer Valuation Spread", prompt: "Fetch get_stock_financials_screener('{SYM}', section='all', live_refresh=True) for its peers, then run compare_stocks_battleground on the top 3 peers." },
      { title: "Lagging Sector Exit Audit", prompt: "Check get_sector_radar() for the weakest sectors, see which of my holdings sit in lagging sectors, and audit them with check_trade_psychology(action='SELL')." },
      { title: "52W High Breakouts vs DCF", prompt: "Take the Near 52W High leaders from run_technical_scans() and run get_reverse_dcf on the top 5." },
      { title: "Golden Cross + Quality", prompt: "Pull Golden Crossovers from run_technical_scans() and cross-check the top 5 with get_stock_profile_summary and run_rule_scan." },
      { title: "IPO Pipeline & Post-Listing", prompt: "Run get_ipo_tracker(include_upcoming=True, limit=20) and cross-check the top GMP bidding-open IPOs' sectors using get_sector_radar()." },
    ],
    tax: [
      { title: "Tax Harvest + Fuzzy Swaps", prompt: "Run audit_portfolio_health() and get_portfolio_tax_and_swaps(include_transactions=False) to match risk-flag holdings with tax-loss harvesting and Fuzzy Swaps." },
      { title: "Verify Suggested Swaps", prompt: "Take the top 3 swap_recommendations from get_portfolio_tax_and_swaps() and run compare_stocks_battleground + get_reverse_dcf on each pair." },
      { title: "Top 5 Concentration Audit", prompt: "Run audit_portfolio_health(), identify my top 5 holdings by weight_pct, and check get_11_screener_status + get_vsa_and_delivery_audit on each." },
      { title: "Recent IPO Breakout Hunt", prompt: "Get top buy-signal IPOs from get_ipo_tracker(signal='buy', limit=15) and run get_11_screener_status + get_vsa_and_delivery_audit on the top 3." },
      { title: "Oldest Holdings Compounding", prompt: "For my 3 oldest holdings in get_portfolio_tax_and_swaps(include_transactions=True), run get_returns_and_drawdown and profit_loss." },
      { title: "RS New High + Divergence", prompt: "Combine get_smart_money_and_divergence(window=20) with run_11_quant_screener(screener='rs_line_new_high')." },
    ],
    actions: [
      { title: "Generate Dossier PDF", prompt: "Generate the 6-page Institutional Research Dossier PDF for {SYM} using generate_stock_dossier_pdf." },
      { title: "Set Pivot & SL Alerts", prompt: "Check pivot_price and stop_loss for {SYM} via get_11_screener_status, then create matching alerts with create_price_alert." },
      { title: "Add Stock to Watchlist", prompt: "Check Stage 1-4 status for {SYM} and add it to my watchlist using add_to_watchlist." },
      { title: "Audit MCP Log & Cleanup", prompt: "Show recent get_mcp_audit_log entries and list all active/triggered alerts via get_alerts_summary." },
    ],
  };

  const state = {
    activeCat: "morning",
    drawerOpen: false,
    loading: false,
    activeSymbol: "",
    messages: [
      {
        role: "assistant",
        text: "Welcome to **ApexQuant AI Copilot**. Ask any market-wide, portfolio, or stock-specific question — or pick a pre-defined workflow template above. Every answer is grounded in live calls to your 35 ApexQuant tools.",
        tools_used: [],
      },
    ],
  };

  function escHtml(str) {
    return String(str || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  // Lightweight safe Markdown renderer (headings, bold, inline code, lists, tables)
  function renderMarkdown(md) {
    const lines = String(md || "").split(/\r?\n/);
    let html = "";
    let inList = false;
    let inTable = false;

    const fmtInline = (s) =>
      escHtml(s)
        .replace(/`([^`]+)`/g, '<code class="aq-cp-code">$1</code>')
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
        return `<button type="button" class="aq-cp-tpl-card" onclick="window.aqCopilotUseTemplate('${prefix}', this.dataset.prompt)" data-prompt="${escHtml(pText)}">
          <div class="aq-cp-tpl-title">${escHtml(t.title)}</div>
          <div class="aq-cp-tpl-sub">${escHtml(pText)}</div>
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
              <button type="button" class="aq-cp-raw-btn" onclick="document.getElementById('${rawId}').classList.toggle('open')">View Raw JSON</button>
              <pre id="${rawId}" class="aq-cp-raw-pre">${rawJson}</pre>
            </div>`;
        }
        return `<div class="aq-cp-msg-row assistant">
          <div class="aq-cp-bubble assistant">
            <div class="aq-cp-md">${renderMarkdown(m.text)}</div>
            ${toolsHtml}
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
          <button type="button" class="aq-cp-clear-btn" onclick="window.aqCopilotResetChat()">New Chat</button>
        </div>

        <div class="aq-cp-cat-strip">${catsHtml}</div>
        <div class="aq-cp-tpl-grid">${chipsHtml}</div>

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

  window.aqCopilotResetChat = function () {
    state.messages = [
      {
        role: "assistant",
        text: "Started a fresh chat. Ask any market-wide, portfolio, or stock-specific question — or tap a workflow template above.",
        tools_used: [],
      },
    ];
    renderAll();
  };

  window.aqCopilotSend = async function (prefix) {
    if (state.loading) return;
    const el = document.getElementById(`${prefix}-input`);
    const msg = el ? el.value.trim() : "";
    if (!msg) return;

    const history = state.messages
      .filter((m) => m.role === "user" || m.role === "assistant")
      .slice(-8)
      .map((m) => ({ role: m.role, content: m.text }));

    state.messages.push({ role: "user", text: msg });
    if (el) el.value = "";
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
      renderAll();
    }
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
