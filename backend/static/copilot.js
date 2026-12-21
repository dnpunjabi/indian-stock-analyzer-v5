/* ==========================================================================
   ApexQuant AI Copilot (Enterprise Edition — Gemini + 35 Live Tools)
   Features: Copy, Listen/TTS, Regenerate, Clear Chat, Export .md,
             Collapsible Templates, localStorage Persistence, Clickable Tickers
   ========================================================================== */
(function () {
  const STORAGE_KEY = "aq_copilot_messages_v1";

  const CATEGORIES = [
    { id: "favorites", label: "⭐ Favorites" },
    { id: "slash", label: "⚡ Slash (18)" },
    { id: "morning", label: "Morning (6)" },
    { id: "ideas", label: "Idea Hunter (13)" },
    { id: "deepdive", label: "Deep Dive (19)" },
    { id: "dcf", label: "💎 DCF & Valuation (26)" },
    { id: "smc", label: "📐 SMC & Charts (36)" },
    { id: "compare", label: "Compare & Sectors (12)" },
    { id: "tax", label: "Portfolio & Tax (10)" },
    { id: "whatif", label: "🧪 What-If Sim (16)" },
    { id: "watchdogs", label: "🛡️ Watchdogs (108)" },
    { id: "actions", label: "Actions & PDF (8)" },
    { id: "single", label: "🔧 Single-Tool (62)" },
  ];

  const TEMPLATES = {
    slash: [
      { slash: "/debate", title: "/debate", desc: "Bull vs. Bear Investment Committee debate (Fundamentals + Technicals) for {SYM}", prompt: "Run a full Bull vs. Bear Investment Committee debate for {SYM} (covering fundamentals, cash flow, valuation, technicals, Stage 1-4, VSA, 5Y drawdown & catalysts) for swing & long-term horizons." },
      { slash: "/stresstest", title: "/stresstest", desc: "Pre-Trade Stress Test (Portfolio Impact + Psychology + Support + Staggered Entry) for {SYM}", prompt: "/stresstest {SYM} ₹2L" },
      { slash: "/morning_market_briefing", title: "/morning_market_briefing", desc: "Portfolio P&L, alerts, 7D events, market movers & Hybrid ideas", prompt: "Run audit_portfolio_health, get_alerts_summary, get_events_and_earnings(days=7), get_market_movers, and run_quant_screener(strategy='hybrid', style='all', limit=10) for today's morning briefing." },
      { slash: "/stock_deep_dive", title: "/stock_deep_dive", desc: "Institutional deep-dive memo for {SYM} (Dossier + VSA + DCF + News)", prompt: "Run get_full_dossier_context(symbol='{SYM}'), get_vsa_and_delivery_audit(symbol='{SYM}'), get_dcf_valuation(symbol='{SYM}'), and get_stock_catalysts_and_news(symbol='{SYM}') and produce a structured buy/hold/wait research memo." },
      { slash: "/portfolio_rebalance_check", title: "/portfolio_rebalance_check", desc: "Audit overvaluation, tax/swaps & Bottom-Up rotation ideas", prompt: "Run audit_portfolio_health(), get_portfolio_tax_and_swaps(include_transactions=False), and run_quant_screener(strategy='bottom_up', style='all', limit=10) to flag overvalued/weak holdings, tax impact, and rotation candidates." },
      { slash: "/idea_hunter", title: "/idea_hunter", desc: "Sector leaders + Multi-Confluence + Early FII Smart Money", prompt: "Run get_sector_radar(limit_per_sector=3), run_quant_screener(strategy='hybrid', style='all', limit=15), run_11_quant_screener(screener='multi_confluence', limit=10), and get_smart_money_fii_dii(mode='fii', opportunity_filter='EARLY', limit=15)." },
      { slash: "/pre_trade_sanity_check", title: "/pre_trade_sanity_check", desc: "TradePsych + 11-Screeners + Reverse DCF + VSA + SMC + Portfolio for {SYM}", prompt: "Run check_trade_psychology(symbol='{SYM}', action='BUY', horizon='swing'), get_11_screener_status(symbol='{SYM}'), get_reverse_dcf(symbol='{SYM}'), get_vsa_and_delivery_audit(symbol='{SYM}'), get_smc_and_price_chart(symbol='{SYM}', period='1y', interval='1d'), and audit_portfolio_health()." },
      { slash: "/compare_rivals", title: "/compare_rivals", desc: "Head-to-head Battleground v2 for {SYM} vs auto-discovered peers", prompt: "Run compare_stocks_battleground(symbols='{SYM}') to auto-discover sector peers and deliver the full Battleground Showdown Scorecard, Pillar Winners, and Swing vs 3-5Y Verdict." },
      { slash: "/tax_and_events_review", title: "/tax_and_events_review", desc: "STCG/LTCG tax harvesting, Fuzzy Swaps, 30D events & alerts", prompt: "Run get_portfolio_tax_and_swaps(include_transactions=False), get_events_and_earnings(days=30), and get_alerts_summary()." },
      { slash: "/smart_money_breakouts", title: "/smart_money_breakouts", desc: "FII/DII accumulation overlapping with VCP & Confluence setups", prompt: "Run get_smart_money_fii_dii(mode='both', opportunity_filter='ALL', limit=25), run_11_quant_screener(screener='vcp', limit=15), and get_confluence_story_and_setups(limit=5)." },
      { slash: "/oversold_quality_hunt", title: "/oversold_quality_hunt", desc: "Oversold RSI < 35 scan + Contra screener + Reverse DCF check", prompt: "Run run_nl_rule_scanner(condition_type='RSI', operator='<', value='35', universe='all', limit=15) and run_quant_screener(strategy='bottom_up', style='contra', limit=15), then check get_reverse_dcf on top 3." },
      { slash: "/ipo_and_movers_pulse", title: "/ipo_and_movers_pulse", desc: "Upcoming/recent IPOs, today's market movers & leading sectors", prompt: "Run get_ipo_tracker(include_upcoming=True, limit=15), get_market_movers(), and get_sector_radar(limit_per_sector=3)." },
      { slash: "/whatif", title: "/whatif", desc: "Dry-run Portfolio What-If rotation, trim, cash deploy or crash stress-test", prompt: "Run audit_portfolio_health() to find my largest overvalued holding, then run simulate_portfolio_whatif(trades=[{'action':'SELL','symbol':'<HOLDING>','pct':50},{'action':'BUY','symbol':'{SYM}','use_sale_proceeds':True}]) and show Before vs After concentration, MoS%, P/E, ROCE, and tax impact." },
      { slash: "/watch", title: "/watch", desc: "Create an Autonomous Multi-Condition AI Watchdog (Copilot → WhatsApp)", prompt: "Create an autonomous watchdog using create_smart_watchdog for my WATCHLIST where Stage == 2 and DCF Margin of Safety >= 15% and RSI <= 55, with WhatsApp notification enabled." },
      { slash: "/concall", title: "/concall", desc: "Auto-fetch latest Concall Transcript for {SYM} (₹ Cr) & check Reverse DCF", prompt: "Run analyze_company_filing(symbol='{SYM}', doc_type='concall') to summarize management guidance, capex, margins & risks in ₹ Cr, and cross-check with get_reverse_dcf('{SYM}')." },
      { slash: "/smc", title: "/smc", desc: "1Y Daily Price Chart + SMC Order Blocks, BOS/CHoCH, FVG & Breakouts for {SYM}", prompt: "Run get_smc_and_price_chart(symbol='{SYM}', period='1y', interval='1d') and summarize market structure (BOS/CHoCH), Order Blocks, FVGs, Trendline Breakouts, Support/Resistance & tactical entry/SL." },
      { slash: "/dcf", title: "/dcf", desc: "Full Tripartite 5Y DCF Intrinsic Value, 4×4 Sensitivity Matrix & 1Y/3Y/5Y Targets for {SYM}", prompt: "Run get_dcf_valuation(symbol='{SYM}') and present the Cost of Capital breakdown, FY27E-FY31E Cash Flow Schedule, EV-to-Equity Bridge (flag explicitly if tv_share_of_ev_pct > 75% and quote both upside_downside_vs_cmp_pct and margin_of_safety_pct), 4x4 Sensitivity Matrix (copy exact fair_value and upside_pct from sensitivity_matrix_4x4.grid in each cell — do NOT recompute), Standard vs Reverse DCF Relationship, and Dual-Horizon Swing vs Long-Term Verdicts." },
      { slash: "/reverse_dcf", title: "/reverse_dcf", desc: "5Y Reverse DCF Implied Growth, CFO/PAT Cash Realization & Bear/Base/Bull CAGRs for {SYM}", prompt: "Run get_reverse_dcf(symbol='{SYM}') and summarize Plain-English Verdict, Cash Quality, Dual Growth Hurdles, Bear/Base/Bull 5Y CAGRs, and Standard DCF vs Reverse DCF alignment." },
    ],
    morning: [
      { title: "Morning Command Briefing", desc: "Portfolio P&L, risk flags, triggered alerts, 14D events & market breadth", prompt: "Run audit_portfolio_health, get_alerts_summary, get_events_and_earnings(days=14), and get_market_movers to give me today's portfolio P&L, risk flags, triggered alerts, and market breadth." },
      { title: "WhatsApp Digest Preview", desc: "Preview daily screener & wrap-up digests and flag portfolio stocks", prompt: "Run trigger_whatsapp_digest(digest_type='both', preview_only=True) and get_portfolio_and_watchlist() to preview today's digests and cross-check any portfolio/watchlist stocks against get_11_screener_status." },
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
      { title: "Value Trap Filter (Contra + Quality)", desc: "Top-Down Contra ideas filtered by Altman-Z > 3 & CFO/PAT > 80%", prompt: "Run run_quant_screener(strategy='top_down', style='contra', limit=15) and filter the top 5 through get_stock_profile_summary for Altman-Z > 3 and strong cash conversion." },
      { title: "Episodic Pivot Swing Playbook", desc: "Earnings/news EP gaps verified by VSA & TradePsych", prompt: "Run run_11_quant_screener(screener='episodic_pivot', limit=10), verify top 3 with get_vsa_and_delivery_audit, and run check_trade_psychology(action='BUY', horizon='swing')." },
      { title: "Defensive Dividend + Low Drawdown", desc: "High dividend yield low-P/E basket with 5Y max drawdown check", prompt: "Run run_nl_rule_scanner(prompt='Find stocks with dividend yield above 2% and PE below 20', limit=15) and check 5Y max drawdown via get_returns_and_drawdown on the top 5." },
    ],
    deepdive: [
      { title: "⚖️ Bull vs. Bear IC Debate", desc: "3-role Bull, Bear & PM verdict (Fundamentals + Technicals) for {SYM}", prompt: "Run a full Bull vs. Bear Investment Committee debate for {SYM} (covering fundamentals, cash flow, valuation, technicals, Stage 1-4, VSA, 5Y drawdown & catalysts) for swing & long-term horizons." },
      { title: "Full 360 Stock Deep Dive", desc: "Dossier, VSA/delivery, 30D catalysts & 5Y drawdown for {SYM}", prompt: "For {SYM}, combine get_full_dossier_context, get_vsa_and_delivery_audit, get_stock_catalysts_and_news, and get_returns_and_drawdown into a complete institutional memo." },
      { title: "Pre-Trade Sanity Check", desc: "TradePsych, 11-screeners, VSA, SMC & Portfolio fit before buying {SYM}", prompt: "Before I buy {SYM} for a swing trade, run check_trade_psychology(symbol='{SYM}', action='BUY', horizon='swing'), get_11_screener_status, get_reverse_dcf, get_vsa_and_delivery_audit, get_smc_and_price_chart(symbol='{SYM}', period='1y', interval='1d'), and audit_portfolio_health()." },
      { title: "Cash Flow & ROCE Audit", desc: "10Y Cash Flow, CFO/EBITDA, working capital days & ROCE for {SYM}", prompt: "For {SYM}, combine get_stock_financials_screener(symbol='{SYM}', section='all', live_refresh=True) and get_reverse_dcf(symbol='{SYM}') to audit CFO/EBITDA, working capital days, and ROCE trend." },
      { title: "Quarterly P&L Inflection", desc: "Latest quarterly & annual P&L trend + Fuzzy rule score for {SYM}", prompt: "Pull get_stock_financials_screener(symbol='{SYM}', section='quarterly', live_refresh=True) and profit_loss alongside run_rule_scan(symbol='{SYM}')." },
      { title: "Balance Sheet & Debt Stress", desc: "Reserves, borrowings, Altman-Z, Piotroski & drawdown for {SYM}", prompt: "Combine get_stock_financials_screener(symbol='{SYM}', section='balance_sheet', live_refresh=True) with get_stock_profile_summary('{SYM}') and get_returns_and_drawdown('{SYM}')." },
      { title: "Std DCF vs Reverse DCF", desc: "Compare Tripartite DCF fair value MoS vs implied 5Y EPS growth for {SYM}", prompt: "Compare get_dcf_valuation(symbol='{SYM}') Standard & Tripartite DCF MoS against get_reverse_dcf(symbol='{SYM}') implied EPS growth and Bear/Base/Bull CAGR." },
      { title: "Drawdown & Recovery Profile", desc: "5Y max drawdown, fuzzy rules & VSA demand/supply for {SYM}", prompt: "Run get_returns_and_drawdown('{SYM}', period='5y'), run_rule_scan('{SYM}'), and get_vsa_and_delivery_audit('{SYM}') to diagnose the drawdown." },
      { title: "Confluence Memo + 6P PDF", desc: "Investment committee memo & generate 6-page PDF for {SYM}", prompt: "Run get_confluence_story_and_setups(symbol='{SYM}'), get_full_dossier_context('{SYM}'), and generate the 6-page PDF via generate_stock_dossier_pdf('{SYM}', format='full')." },
      { title: "10Y Sales, PAT & CFO Audit", desc: "Long-term compounding, ROE/ROCE & cash conversion for {SYM}", prompt: "Fetch get_stock_financials_screener('{SYM}', section='all', live_refresh=True) and get_reverse_dcf('{SYM}') to audit 10Y compounding & cash flow quality." },
      { title: "Quarterly Earnings Momentum", desc: "Recent quarterly OPM, EPS trajectory & upcoming catalysts for {SYM}", prompt: "Combine get_stock_financials_screener('{SYM}', section='quarterly_results') with get_stock_catalysts_and_news('{SYM}') and get_events_and_earnings(days=30)." },
      { title: "Institutional Conviction Check", desc: "FII/DII QoQ delta + 60D VSA delivery Z-score for {SYM}", prompt: "Check get_stock_profile_summary('{SYM}') shareholding shift, get_vsa_and_delivery_audit('{SYM}'), and get_11_screener_status('{SYM}')." },
      { title: "Pre-Buy TradePsych + Pivot", desc: "Behavioral sanity check + VCP pivot, SMC levels, SL & targets for {SYM}", prompt: "Run check_trade_psychology(symbol='{SYM}', action='BUY', horizon='swing'), get_11_screener_status('{SYM}'), get_smc_and_price_chart('{SYM}', period='1y', interval='1d'), and get_returns_and_drawdown('{SYM}', period='1y')." },
      { title: "Bear Case & Risk Stress Test", desc: "Altman-Z, debt, margin compression & Stage 4 breakdown risks for {SYM}", prompt: "Run run_rule_scan('{SYM}'), get_stock_profile_summary('{SYM}'), and get_stock_catalysts_and_news('{SYM}') focusing strictly on downside risks." },
      { title: "Capex-to-Earnings Turnaround", desc: "Balance sheet CWIP expansion + cash flow + Reverse DCF for {SYM}", prompt: "For {SYM}, check get_stock_financials_screener('{SYM}', section='balance_sheet', live_refresh=True) for rising CWIP/fixed assets, cash_flow, and get_reverse_dcf('{SYM}')." },
      { title: "Working Capital & Efficiency Audit", desc: "Debtor days, inventory days, cash conversion & ROCE trend for {SYM}", prompt: "Fetch get_stock_financials_screener('{SYM}', section='ratios', live_refresh=True) and summarize working capital days, debtor days, and ROCE trajectory." },
      { title: "Concall / Investor PPT PDF Deep Dive", desc: "Auto-fetch latest Concall/PPT PDF for {SYM} & cross-check Reverse DCF", prompt: "Run analyze_company_filing(symbol='{SYM}', doc_type='concall') to extract guidance, capex, margins & risks in ₹ Cr, then cross-check against get_reverse_dcf('{SYM}')." },
      { title: "Investor Presentation (PPT) vs. Valuation", desc: "Extract slide deck order book & capex for {SYM} vs profile valuation", prompt: "Run analyze_company_filing(symbol='{SYM}', doc_type='ppt') to extract order book, capex & margin drivers in ₹ Cr, and compare against get_stock_profile_summary('{SYM}')." },
      { title: "Quarterly Results Release Audit", desc: "Extract segment revenue, margin commentary & cross-check multi-year financials", prompt: "Run analyze_company_filing(symbol='{SYM}', doc_type='results') and get_stock_financials_screener(symbol='{SYM}', section='all') to summarize segment performance, margins & outlook in ₹ Cr." },
    ],
    dcf: [
      // --- INDIVIDUAL DCF & REVERSE DCF TEMPLATES (12) ---
      { sub: "individual", title: "Tripartite 5Y DCF Intrinsic Value", desc: "Full Cost of Capital, FY27E–FY31E FCFF/PV schedule, EV-to-Equity bridge & Gordon check for {SYM}", prompt: "Run get_dcf_valuation(symbol='{SYM}') and display the complete Cost of Capital breakdown, FY27E-FY31E Revenue/FCFF/PV schedule, EV-to-Equity bridge, Gordon 4.5% cross-check, and Base/Bear/Bull fair values." },
      { sub: "individual", title: "4×4 WACC × Exit Multiple Matrix", desc: "Render the 4×4 DCF sensitivity heatmap and highlight base vs bull/bear cells for {SYM}", prompt: "Run get_dcf_valuation(symbol='{SYM}') focusing on the 4x4 WACC x Exit Multiple sensitivity_matrix_4x4 table, showing both ₹ fair value and (% upside/downside vs CMP) inside every cell." },
      { sub: "individual", title: "DCF Margin of Safety & Value Band", desc: "Bear Floor, Base Fair Value & Bull Longevity (30x–32x) corridor vs CMP for {SYM}", prompt: "Run get_dcf_valuation(symbol='{SYM}') and map where {SYM}'s CMP sits between Bear Floor, Base Fair Value, and Bull Longevity targets with exact Margin of Safety %." },
      { sub: "individual", title: "Dual-Horizon DCF Targets (1Y/3Y/5Y)", desc: "Swing (2–8W) entry/SL/T1/T2 + Long-Term (1–3Y) P/E glide-path targets & invalidation for {SYM}", prompt: "Run get_dcf_valuation(symbol='{SYM}') and present the Dual-Horizon Verdicts: Swing (2-8W) entry/SL/T1/T2/R:R alongside Long-Term 1Y, 3Y, 5Y forward targets and thesis invalidation rules." },
      { sub: "individual", title: "Custom WACC +2% & Exit Haircut Stress Test", desc: "Stress-test {SYM}'s intrinsic value with higher WACC (13.5%) and lower exit multiple (18x)", prompt: "Run get_dcf_valuation(symbol='{SYM}', wacc_override=13.5, exit_mult_override=18.0) and compare the stressed fair value against the base DCF intrinsic value." },
      { sub: "individual", title: "Reverse DCF: What Growth Is Priced In?", desc: "Implied 5Y EPS growth (Flat P/E vs De-rated P/E) vs historical 5Y growth for {SYM}", prompt: "Run get_reverse_dcf(symbol='{SYM}') and explain what annual EPS growth {SYM}'s current price implies under both Flat P/E and De-rated P/E vs historical 5Y compounding." },
      { sub: "individual", title: "5Y Earnings Integrity (CFO/PAT)", desc: "Audit how much of ₹100 reported profit became real bank cash over 5 years for {SYM}", prompt: "Run get_reverse_dcf(symbol='{SYM}') and audit 5Y Cash Realization (CFO vs PAT), working capital discipline, and whether profits are backed by real cash." },
      { sub: "individual", title: "Bear / Base / Bull 5Y CAGR Roadmap", desc: "5-year projected prices & annual CAGRs under multiple compression for {SYM}", prompt: "Run get_reverse_dcf(symbol='{SYM}') and present the Bear, Base, and Bull 5Y scenario table (EPS growth %, Exit P/E, 5Y projected price, Expected 5Y CAGR)." },
      { sub: "individual", title: "Multiple Compression Defense Hurdle", desc: "Exact 5Y EPS CAGR {SYM} needs just to defend CMP if P/E compresses to median", prompt: "Run get_reverse_dcf(symbol='{SYM}') and highlight the terminal median P/E defense hurdle and how much profit growth is needed to offset multiple de-rating." },
      { sub: "individual", title: "Standard DCF vs. Reverse DCF Alignment", desc: "Side-by-side reconciliation of FCFF Intrinsic Value vs. EPS×P/E 5Y Return Roadmap for {SYM}", prompt: "Run get_dcf_valuation(symbol='{SYM}') and get_reverse_dcf(symbol='{SYM}') and explain the Standard DCF vs Reverse DCF relationship, alignment verdict, and any divergence." },
      { sub: "individual", title: "Plain-English Valuation Memo", desc: "Zero-jargon verdict: Cash Quality, Growth Hurdle, 5Y Outlook & Bottom Line for {SYM}", prompt: "Run get_reverse_dcf(symbol='{SYM}') and present the beginner-friendly Plain-English Verdict covering Cash Quality, Growth Hurdle, 5Y Return Outlook, and Bottom Line." },
      { sub: "individual", title: "Lender / NBFC Equity-Valued DCF", desc: "P/E & ROE-anchored FCFE valuation and ROE invalidation check for {SYM}", prompt: "Run get_dcf_valuation(symbol='{SYM}') assuming equity-valued lender basis (FCFE & Exit P/E) and verify ROE/P/B thesis invalidation thresholds." },

      // --- WORKFLOW DCF & REVERSE DCF TEMPLATES (14) ---
      { sub: "workflows", title: "Concall Guidance vs. DCF & Reverse DCF", desc: "Verify if management's capex & margin guidance in concall justifies {SYM}'s DCF hurdle", prompt: "Run analyze_company_filing(symbol='{SYM}', doc_type='concall'), get_dcf_valuation(symbol='{SYM}'), and get_reverse_dcf(symbol='{SYM}') to test whether management guidance justifies the implied growth hurdle." },
      { sub: "workflows", title: "SMC Chart + DCF Value Zone Overlay", desc: "Align 1Y Bullish Order Blocks & 200 SMA with {SYM}'s DCF Bear/Base accumulation band", prompt: "Run get_smc_and_price_chart(symbol='{SYM}', period='1y', interval='1d') and get_dcf_valuation(symbol='{SYM}') to check whether technical Order Blocks / 200 SMA align with the DCF value buy zone." },
      { sub: "workflows", title: "Battleground Peer Valuation Showdown", desc: "Benchmark {SYM} vs sector peers across Battleground, Standard DCF & Reverse DCF", prompt: "Run compare_stocks_battleground(symbols='{SYM}'), then run get_dcf_valuation and get_reverse_dcf on {SYM} and its top peer to pick the best risk-adjusted value." },
      { sub: "workflows", title: "11-Screener Quality + DCF MoS Filter", desc: "Combine Weinstein Stage 1–4 & 11-Screeners with DCF Margin of Safety for {SYM}", prompt: "Run get_11_screener_status(symbol='{SYM}') and get_dcf_valuation(symbol='{SYM}') to confirm {SYM} is a Stage 2 compounder at fair value rather than a Stage 4 value trap." },
      { sub: "workflows", title: "VSA Accumulation at DCF Support", desc: "Check if institutions are accumulating via VSA/Delivery near {SYM}'s DCF floor", prompt: "Run get_vsa_and_delivery_audit(symbol='{SYM}') and get_dcf_valuation(symbol='{SYM}') to see if institutional delivery buying aligns with the DCF Bear/Base floor." },
      { sub: "workflows", title: "Pre-Trade Valuation & Psychology Gate", desc: "Run TradePsych + Standard DCF + Reverse DCF before buying {SYM}", prompt: "Run check_trade_psychology(symbol='{SYM}', action='BUY', horizon='long_term'), get_dcf_valuation(symbol='{SYM}'), and get_reverse_dcf(symbol='{SYM}') for a Go/No-Go verdict." },
      { sub: "workflows", title: "Portfolio Valuation Audit (MoS Ranking)", desc: "Audit portfolio health & rank top holdings by DCF Margin of Safety gap", prompt: "Run audit_portfolio_health() and run get_dcf_valuation on my top 3 holdings by weight to rank overvalued vs undervalued positions." },
      { sub: "workflows", title: "What-If Rotation into Highest DCF MoS", desc: "Simulate rotating out of low-MoS holdings into {SYM} with tax impact", prompt: "Run get_portfolio_tax_and_swaps(include_transactions=False), get_dcf_valuation(symbol='{SYM}'), and simulate_portfolio_whatif to test rotating 50% of an overvalued holding into {SYM}." },
      { sub: "workflows", title: "Deep Value Quant Picks + Cash Quality", desc: "Screen Value picks and verify 5Y CFO/PAT > 90% & Bear downside via Reverse DCF", prompt: "Run run_quant_screener(strategy='hybrid', style='value', limit=10) and run get_dcf_valuation + get_reverse_dcf on the top 3 picks to verify CFO/PAT > 90% and positive MoS." },
      { sub: "workflows", title: "FII/DII Smart Money + DCF Fair Value", desc: "Check DCF Margin of Safety on top 3 Early FII/DII institutional accumulation ideas", prompt: "Run get_smart_money_fii_dii(mode='both', opportunity_filter='EARLY', limit=10) and run get_dcf_valuation on the top 3 ideas to rank fundamental upside." },
      { sub: "workflows", title: "Multi-Confluence Setups + Intrinsic Upside", desc: "Rank top Multi-Confluence technical setups by DCF Margin of Safety", prompt: "Run get_confluence_story_and_setups(limit=5) and run get_dcf_valuation on the top 3 setups to pair technical confluence with intrinsic value." },
      { sub: "workflows", title: "Catalysts & 5Y Drawdown vs. DCF Floor", desc: "Compare 5Y max historical drawdown & 30D catalysts against {SYM}'s DCF Bear floor", prompt: "Run get_stock_catalysts_and_news(symbol='{SYM}'), get_returns_and_drawdown(symbol='{SYM}', period='5y'), and get_dcf_valuation(symbol='{SYM}') to check downside cushion." },
      { sub: "workflows", title: "Auto-Watchdog on DCF Value Buy Zone", desc: "Create a WhatsApp Watchdog for {SYM} when DCF MoS >= 15% and RSI <= 45", prompt: "Run get_dcf_valuation(symbol='{SYM}') to verify the DCF buy zone, then use create_smart_watchdog for {SYM} when mos_pct_min >= 15 and rsi_max <= 45 with WhatsApp alerts enabled." },
      { sub: "workflows", title: "Full Valuation Dossier + 6P PDF Export", desc: "Run Standard DCF + Reverse DCF summary in chat and generate the 6-Page PDF for {SYM}", prompt: "Run get_dcf_valuation(symbol='{SYM}'), get_reverse_dcf(symbol='{SYM}'), and generate_stock_dossier_pdf(symbol='{SYM}', format='full') for a complete valuation memo and downloadable PDF." },
    ],
    smc: [
      // --- TIMEFRAMES & FREQUENCIES (10) ---
      { sub: "timeframes", title: "1M Daily Swing Micro-Structure", desc: "1M daily chart, short-term BOS/CHoCH & immediate breakout levels for {SYM}", prompt: "Run get_smc_and_price_chart(symbol='{SYM}', period='1mo', interval='1d') and summarize micro-structure, support/resistance & tactical swing setup." },
      { sub: "timeframes", title: "3M Daily Swing Setup + Trendlines", desc: "3M daily chart, trendline breaks & regression channel for {SYM}", prompt: "Run get_smc_and_price_chart(symbol='{SYM}', period='3mo', interval='1d') and identify active swing trend, breakout triggers & invalidation." },
      { sub: "timeframes", title: "6M Daily Chart + SMC & Breakouts", desc: "6M daily price trend, Order Blocks, FVG & Trendline Breaks for {SYM}", prompt: "Run get_smc_and_price_chart(symbol='{SYM}', period='6mo', interval='1d') and detail Bullish/Bearish Order Blocks, FVGs, BOS/CHoCH & breakout zones." },
      { sub: "timeframes", title: "1Y Daily Chart + Full SMC Suite", desc: "1Y daily chart with 50/200-EMA, SMC, Regression Channel & Stage for {SYM}", prompt: "Run get_smc_and_price_chart(symbol='{SYM}', period='1y', interval='1d') and provide a complete technical & SMC structure breakdown." },
      { sub: "timeframes", title: "2Y Daily Channel & Pitchfork", desc: "2Y daily trend channel, Andrews Pitchfork & key support/resistance for {SYM}", prompt: "Run get_smc_and_price_chart(symbol='{SYM}', period='2y', interval='1d') focusing on the 2Y trend channel, Pitchfork median & major swing zones." },
      { sub: "timeframes", title: "3Y Daily Major Cycle Structure", desc: "3Y daily multi-year structure, 200-EMA & macro Order Blocks for {SYM}", prompt: "Run get_smc_and_price_chart(symbol='{SYM}', period='3y', interval='1d') to map multi-year demand/supply zones and trend structure." },
      { sub: "timeframes", title: "1Y Weekly Positional Chart", desc: "1Y weekly candles, 30W-SMA Stage & weekly breakouts for {SYM}", prompt: "Run get_smc_and_price_chart(symbol='{SYM}', period='1y', interval='1wk') and evaluate weekly positional trend & key breakout levels." },
      { sub: "timeframes", title: "3Y Weekly Stage & SMC Chart", desc: "3Y weekly chart, Stage 1–4 slope & institutional Order Blocks for {SYM}", prompt: "Run get_smc_and_price_chart(symbol='{SYM}', period='3y', interval='1wk') to assess Stage 1–4 status, 30W-SMA slope & weekly SMC zones." },
      { sub: "timeframes", title: "5Y Weekly Secular Trend & Levels", desc: "5Y weekly chart, long-term trendlines, Pitchfork & cycle support for {SYM}", prompt: "Run get_smc_and_price_chart(symbol='{SYM}', period='5y', interval='1wk') and map 5-year secular support, resistance & accumulation zones." },
      { sub: "timeframes", title: "5Y Monthly Macro Structure", desc: "5Y monthly chart for ultra-long-term trend & structural demand for {SYM}", prompt: "Run get_smc_and_price_chart(symbol='{SYM}', period='5y', interval='1mo') to identify major monthly demand zones and secular trend." },

      // --- SMC, BREAKOUTS & PATTERNS (14) ---
      { sub: "patterns", title: "SMC Bullish Order Blocks (Demand)", desc: "Find institutional Bullish Order Blocks & pullback buy zones for {SYM}", prompt: "Run get_smc_and_price_chart(symbol='{SYM}', period='1y', interval='1d') and highlight all active Bullish Order Blocks (demand zones) with entry & SL." },
      { sub: "patterns", title: "SMC Bearish Order Blocks (Supply)", desc: "Find overhead Bearish Order Blocks & profit-booking zones for {SYM}", prompt: "Run get_smc_and_price_chart(symbol='{SYM}', period='1y', interval='1d') and highlight overhead Bearish Order Blocks (supply/resistance zones)." },
      { sub: "patterns", title: "Fair Value Gaps (FVG) & Magnets", desc: "Locate unfilled Bullish/Bearish FVGs acting as price magnets for {SYM}", prompt: "Run get_smc_and_price_chart(symbol='{SYM}', period='6mo', interval='1d') and list active Fair Value Gaps (FVGs) for pullback or target zones." },
      { sub: "patterns", title: "BOS / CHoCH Structure Shift Audit", desc: "Check recent Break of Structure & Change of Character for {SYM}", prompt: "Run get_smc_and_price_chart(symbol='{SYM}', period='1y', interval='1d') and explain whether {SYM} shows Bullish BOS continuation or Bearish CHoCH reversal." },
      { sub: "patterns", title: "Internal vs. External SMC Structure", desc: "Compare short-term internal swings vs. major external SMC structure for {SYM}", prompt: "Run get_smc_and_price_chart(symbol='{SYM}', period='1y', interval='1d') and contrast LuxAlgo internal vs. external BOS/CHoCH signals." },
      { sub: "patterns", title: "Equal Highs / Lows Liquidity Sweeps", desc: "Identify liquidity pools (EQH/EQL) vulnerable to stop-hunts on {SYM}", prompt: "Run get_smc_and_price_chart(symbol='{SYM}', period='6mo', interval='1d') and map Equal Highs/Lows and likely liquidity sweep levels." },
      { sub: "patterns", title: "Trendlines with Breaks (Bullish Breakout)", desc: "Check recent upside Trendline Breakouts & volume confirmation for {SYM}", prompt: "Run get_smc_and_price_chart(symbol='{SYM}', period='1y', interval='1d') focusing on trendlines_and_breaks, recent_bullish_breaks & breakout follow-through." },
      { sub: "patterns", title: "Trendlines with Breaks (Breakdown Risk)", desc: "Check recent downside support breaks & breakdown risk for {SYM}", prompt: "Run get_smc_and_price_chart(symbol='{SYM}', period='1y', interval='1d') focusing on current_support, recent_bearish_breaks & downside risk levels." },
      { sub: "patterns", title: "Linear Regression Channel (Mean-Reversion)", desc: "Check if {SYM} is stretched above upper or near lower regression band", prompt: "Run get_smc_and_price_chart(symbol='{SYM}', period='1y', interval='1d') and analyze linear_regression_channel upper/middle/lower bands." },
      { sub: "patterns", title: "Linear Regression Buy/Sell Band Signals", desc: "Inspect recent LRTC ready-to-buy and ready-to-sell triggers for {SYM}", prompt: "Run get_smc_and_price_chart(symbol='{SYM}', period='2y', interval='1d') and list recent LRTC buy/sell signals and current band position." },
      { sub: "patterns", title: "Andrews Pitchfork & Fib Levels", desc: "Analyze Pitchfork median/parallel lines & Fibonacci levels for {SYM}", prompt: "Run get_smc_and_price_chart(symbol='{SYM}', period='2y', interval='1d') and summarize Pitchfork p1/p2/p3 structure and key Fibonacci targets." },
      { sub: "patterns", title: "Support & Resistance Map (6M vs 3Y)", desc: "Compare tactical 6M S/R against major 3Y structural S/R for {SYM}", prompt: "Run get_smc_and_price_chart(symbol='{SYM}', period='6mo', interval='1d') and get_smc_and_price_chart(symbol='{SYM}', period='3y', interval='1wk') to map S/R levels." },
      { sub: "patterns", title: "Stage 1–4 & 150D / 30W SMA Alignment", desc: "Check Weinstein Stage 1–4, 150D SMA & 30W SMA slope for {SYM}", prompt: "Run get_smc_and_price_chart(symbol='{SYM}', period='3y', interval='1wk') and explain stage_ma30 status, 30W-SMA slope & Stage alignment." },
      { sub: "patterns", title: "Mxwll Price Action Suite Full Audit", desc: "Analyze Mxwll swing structure & price action zones for {SYM}", prompt: "Run get_smc_and_price_chart(symbol='{SYM}', period='1y', interval='1d') and detail mxwll_price_action zones alongside LuxAlgo SMC." },

      // --- MULTI-TOOL WORKFLOWS (12) ---
      { sub: "workflows", title: "Multi-Timeframe: 6M Daily + 3Y Weekly", desc: "Align 6M daily SMC entry with 3Y weekly Stage 2 trend for {SYM}", prompt: "Run get_smc_and_price_chart(symbol='{SYM}', period='6mo', interval='1d') AND get_smc_and_price_chart(symbol='{SYM}', period='3y', interval='1wk') to check multi-timeframe confluence." },
      { sub: "workflows", title: "Triple-Timeframe (3M + 1Y + 5Y)", desc: "Top-down 5Y Weekly, 1Y Daily, and 3M Daily SMC alignment for {SYM}", prompt: "Run get_smc_and_price_chart for {SYM} on (5y, 1wk), (1y, 1d), and (3mo, 1d) to build a top-down institutional chart plan." },
      { sub: "workflows", title: "SMC + VSA Delivery Conviction", desc: "Verify SMC Order Blocks & breakouts with 60D VSA delivery Z-score for {SYM}", prompt: "Combine get_smc_and_price_chart(symbol='{SYM}', period='1y', interval='1d') with get_vsa_and_delivery_audit(symbol='{SYM}') to verify institutional volume behind breakouts." },
      { sub: "workflows", title: "SMC Pullback + Reverse DCF Value Entry", desc: "Match Bullish Order Block pullback zone with Reverse DCF MoS for {SYM}", prompt: "Run get_smc_and_price_chart(symbol='{SYM}', period='1y', interval='1d') and get_reverse_dcf('{SYM}') to see if the Bullish OB aligns with fundamental Margin of Safety." },
      { sub: "workflows", title: "SMC + 11-Screener + TradePsych Pre-Buy", desc: "Full pre-trade checklist: SMC + 11-Screener + Behavioral Sanity for {SYM}", prompt: "Run get_smc_and_price_chart('{SYM}', '1y', '1d'), get_11_screener_status('{SYM}'), and check_trade_psychology('{SYM}', action='BUY', horizon='swing')." },
      { sub: "workflows", title: "SMC Breakout + FII/DII Smart Money", desc: "Check if SMC Bullish BOS/breakout is backed by FII/DII stake buying", prompt: "Combine get_smc_and_price_chart('{SYM}', '1y', '1d') with get_stock_profile_summary('{SYM}') shareholding shift and get_smart_money_fii_dii." },
      { sub: "workflows", title: "SMC Support + 5Y Drawdown Risk Check", desc: "Pair SMC stop-loss below Bullish OB with 5Y max drawdown profile for {SYM}", prompt: "Run get_smc_and_price_chart('{SYM}', '3y', '1wk') and get_returns_and_drawdown('{SYM}', period='5y') to size risk properly." },
      { sub: "workflows", title: "SMC + Full Dossier 360° Memo", desc: "Complete Fundamental + Valuation + 1Y SMC Chart & Breakout memo for {SYM}", prompt: "Run get_full_dossier_context('{SYM}') and get_smc_and_price_chart('{SYM}', '1y', '1d') into a complete institutional research memo." },
      { sub: "workflows", title: "SMC + Concall Guidance Cross-Check", desc: "Compare management's latest concall outlook with 1Y SMC chart trend for {SYM}", prompt: "Run analyze_company_filing(symbol='{SYM}', doc_type='concall') and get_smc_and_price_chart('{SYM}', '1y', '1d') to check if price action confirms management guidance." },
      { sub: "workflows", title: "SMC + Watchdog at Bullish OB / Stage 2", desc: "Inspect {SYM} SMC levels and create a Watchdog at 50-SMA / Stage 2", prompt: "Check get_smc_and_price_chart('{SYM}', '1y', '1d') support levels, then create a Watchdog via create_smart_watchdog for Stage 2 + 50-SMA pullback." },
      { sub: "workflows", title: "SMC + Price Alert at Support / Resistance", desc: "Fetch exact SMC support/resistance for {SYM} and set a matching price alert", prompt: "Run get_smc_and_price_chart('{SYM}', '6mo', '1d') to find current_support and create a price alert at that exact support level using create_price_alert." },
      { sub: "workflows", title: "SMC + Peer Battleground Comparison", desc: "Compare {SYM}'s SMC chart setup against its top Battleground sector peers", prompt: "Run get_smc_and_price_chart('{SYM}', '1y', '1d') and compare_stocks_battleground('{SYM}') to rank {SYM} vs peers technically and fundamentally." },
    ],
    compare: [
      { title: "Rival Battleground Showdown + Catalysts", desc: "Battleground v2 vs sector peers + 30D news catalysts on top 2 for {SYM}", prompt: "Run compare_stocks_battleground('{SYM}') to benchmark vs sector peers, then run get_stock_catalysts_and_news on the top 2 contenders and deliver the full Scorecard, Pillar Winners, Catalysts, and Swing vs Long-Term Verdict." },
      { title: "Concall + Battleground Peer Check", desc: "Combine {SYM} concall guidance with head-to-head peer Battleground", prompt: "Run analyze_company_filing(symbol='{SYM}', doc_type='concall') and compare_stocks_battleground('{SYM}') to contrast management's outlook against sector peers." },
      { title: "Peer Valuation Spread", desc: "Pull Screener.in peers for {SYM} & benchmark top 3 side-by-side", prompt: "Fetch get_stock_financials_screener('{SYM}', section='all', live_refresh=True) for its peers, then run compare_stocks_battleground on the top 3 peers." },
      { title: "Lagging Sector Exit Audit", desc: "Find weakest sectors, check held exposure & run TradePsych SELL", prompt: "Check get_sector_radar() for the weakest sectors, see which of my holdings sit in lagging sectors, and audit them with check_trade_psychology(action='SELL')." },
      { title: "52W High Breakouts vs DCF", desc: "Check 52W high breakout leaders for valuation safety", prompt: "Take the Near 52W High leaders from run_technical_scans() and run get_reverse_dcf on the top 5." },
      { title: "Golden Cross + Quality", desc: "Filter 50/200 Golden Crossovers by fundamentals & fuzzy score", prompt: "Pull Golden Crossovers from run_technical_scans() and cross-check the top 5 with get_stock_profile_summary and run_rule_scan." },
      { title: "IPO Pipeline & Post-Listing", desc: "Bidding-open IPOs by GMP + sector momentum check", prompt: "Run get_ipo_tracker(include_upcoming=True, limit=20) and cross-check the top GMP bidding-open IPOs' sectors using get_sector_radar()." },
      { title: "Leading Sectors + FII Flow", desc: "Top 3 strongest sectors matched against early FII buying", prompt: "Run get_sector_radar(limit_per_sector=5) and cross-reference leading sector stocks with get_smart_money_fii_dii(mode='fii', opportunity_filter='EARLY', limit=20)." },
      { title: "Volume Shockers + VSA", desc: "Verify today's top volume shockers for genuine delivery accumulation", prompt: "Take the top 5 volume shockers from run_technical_scans() and run get_vsa_and_delivery_audit on each to separate real accumulation from churn." },
      { title: "Battleground: Top 3 Confluence", desc: "Compare the top 3 Multi-Confluence setups side-by-side", prompt: "Run get_confluence_story_and_setups(limit=3) and run compare_stocks_battleground on those 3 symbols." },
      { title: "Sector Rotation: IT vs Pharma vs Auto", desc: "Compare relative strength & FII/DII flow across defensive vs cyclical sectors", prompt: "Run get_sector_radar(limit_per_sector=3) and get_smart_money_fii_dii(mode='both', opportunity_filter='ALL', limit=20) and summarize 1W, 1M, 3M, 1Y rotation trends and institutional money flow." },
      { title: "All-Weather Winner (Fund + Tech + Val)", desc: "Battleground v2 + 11-Screener + Reverse DCF winner among {SYM} peers", prompt: "Run compare_stocks_battleground('{SYM}') and get_11_screener_status on the top 2 contenders to pick the best all-weather stock." },
    ],
    tax: [
      { title: "Tax Harvest + Fuzzy Swaps", desc: "STCG/LTCG tax liability, harvestable losses & rotation ideas", prompt: "Run audit_portfolio_health() and get_portfolio_tax_and_swaps(include_transactions=False) to match risk-flag holdings with tax-loss harvesting and Fuzzy Swaps." },
      { title: "Verify Suggested Swaps", desc: "Battleground & Reverse DCF on top 3 suggested Fuzzy Swaps", prompt: "Take the top 3 swap_recommendations from get_portfolio_tax_and_swaps() and run compare_stocks_battleground + get_reverse_dcf on each pair." },
      { title: "Top 5 Concentration Audit", desc: "Stage 1-4 & VSA distribution check on your 5 largest positions", prompt: "Run audit_portfolio_health(), identify my top 5 holdings by weight_pct, and check get_11_screener_status + get_vsa_and_delivery_audit on each." },
      { title: "Recent IPO Breakout Hunt", desc: "Filter buy-signal recent IPOs by Stage 2 & VSA accumulation", prompt: "Get top buy-signal IPOs from get_ipo_tracker(signal='buy', limit=15) and run get_11_screener_status + get_vsa_and_delivery_audit on the top 3." },
      { title: "Oldest Holdings Compounding", desc: "Multi-year CAGR, drawdown & P&L check on oldest holdings", prompt: "For my 3 oldest holdings in get_portfolio_tax_and_swaps(include_transactions=True), run get_returns_and_drawdown and profit_loss." },
      { title: "RS New High + Divergence", desc: "Stocks making RS highs during pullbacks (20D divergence)", prompt: "Combine get_smart_money_and_divergence(window=20) with run_11_quant_screener(screener='rs_line_new_high')." },
      { title: "Portfolio Earnings Guard", desc: "Check which holdings have earnings or corporate actions in 30D", prompt: "Cross-check my holdings from get_portfolio_and_watchlist() against get_events_and_earnings(days=30) and get_stock_catalysts_and_news." },
      { title: "Watchlist vs Quant Screeners", desc: "See which watchlist stocks pass 11-Screener or Fuzzy Strong Buy", prompt: "Pull my watchlist via get_portfolio_and_watchlist() and check get_11_screener_status + run_rule_scan on each watchlist stock." },
      { title: "Portfolio Overvaluation Trim Check", desc: "Flag holdings with negative DCF Margin of Safety & Stage 3/4", prompt: "Run audit_portfolio_health() and run_rule_scan on any holding showing negative DCF Margin of Safety." },
      { title: "Pre-Earnings Distribution Guard", desc: "Holdings with 14D earnings checked for VSA distribution", prompt: "Match my holdings from get_portfolio_and_watchlist() against get_events_and_earnings(days=14) and run get_vsa_and_delivery_audit to spot pre-earnings distribution." },
    ],
    whatif: [
      { title: "Rotate 50% Largest → {SYM}", desc: "Sell 50% of your biggest holding and rotate net proceeds into {SYM}", prompt: "Run audit_portfolio_health() to find my largest holding by value, then run simulate_portfolio_whatif(trades=[{'action':'SELL','symbol':'<LARGEST>','pct':50},{'action':'BUY','symbol':'{SYM}','use_sale_proceeds':True}]) and show Before vs After." },
      { title: "Full Exit Most Overvalued → {SYM}", desc: "Sell 100% of most negative-MoS holding and rotate into {SYM}", prompt: "Use audit_portfolio_health() to identify my most overvalued holding, then run simulate_portfolio_whatif to sell 100% of it and buy {SYM} with sale proceeds." },
      { title: "Deploy ₹1,00,000 Fresh Cash → {SYM}", desc: "Simulate adding ₹1L new capital into {SYM} and check weight/sector shift", prompt: "Run simulate_portfolio_whatif(fresh_cash=100000, trades=[{'action':'BUY','symbol':'{SYM}','amount':100000}]) and summarize Before vs After metrics." },
      { title: "Deploy ₹2.5L Split 50/50 (Top Idea + {SYM})", desc: "Split ₹2.5L fresh cash between {SYM} and top Hybrid screener pick", prompt: "Find the top Hybrid idea via run_quant_screener(strategy='hybrid', limit=5), then run simulate_portfolio_whatif(fresh_cash=250000, trades=[{'action':'BUY','symbol':'{SYM}','amount':125000},{'action':'BUY','symbol':'<TOP_PICK>','amount':125000}])." },
      { title: "Trim Overvalued (MoS < -20%)", desc: "Dry-run exiting all holdings with DCF Margin of Safety below -20%", prompt: "Run simulate_portfolio_whatif(rule='trim_overvalued', mos_threshold_pct=-20) and summarize cash freed, tax impact, and Before vs After MoS%." },
      { title: "Strict Valuation Trim (MoS < -10%)", desc: "Dry-run exiting all holdings with DCF Margin of Safety below -10%", prompt: "Run simulate_portfolio_whatif(rule='trim_overvalued', mos_threshold_pct=-10) and summarize Before vs After valuation and concentration." },
      { title: "Exit All Stage 4 Breakdowns", desc: "Simulate selling every holding currently in Stage 4 downtrend", prompt: "Run simulate_portfolio_whatif(rule='exit_stage4') and show which holdings get exited, cash raised, and Before vs After Stage 2%." },
      { title: "Cap Single-Stock Weight at 10%", desc: "Trim oversized positions above 10% weight down to 10% max", prompt: "Run simulate_portfolio_whatif(rule='cap_weight', max_weight_pct=10) and summarize concentration reduction and tax impact." },
      { title: "Cap Single-Stock Weight at 15%", desc: "Trim oversized positions above 15% weight down to 15% max", prompt: "Run simulate_portfolio_whatif(rule='cap_weight', max_weight_pct=15) and summarize Before vs After top-1 and top-3 weights." },
      { title: "Equal-Weight Portfolio Rebalance", desc: "Simulate rebalancing all current holdings to equal portfolio weights", prompt: "Run simulate_portfolio_whatif(rule='equal_weight') and compare Before vs After concentration, P/E, ROCE, and MoS%." },
      { title: "Trim Top Sector to 25% Cap", desc: "Reduce your largest sector exposure down to 25% max weight", prompt: "Run simulate_portfolio_whatif(rule='trim_top_sector', max_weight_pct=25) and show Before vs After sector weights." },
      { title: "Tax-Loss Harvesting Dry-Run", desc: "Simulate selling unrealized loss positions to offset capital gains", prompt: "Run simulate_portfolio_whatif(rule='tax_loss_harvest') and summarize harvested losses and cash freed for rotation." },
      { title: "Overvalued Trim → Top Fuzzy Swaps", desc: "Trim MoS < -20% holdings and rotate into top Fuzzy Swap candidates", prompt: "Run get_portfolio_tax_and_swaps() and simulate_portfolio_whatif(rule='trim_overvalued', mos_threshold_pct=-20) plus rotating freed proceeds into the top suggested swap." },
      { title: "Stress Test: -10% Market Correction", desc: "Simulate a -10% Nifty pullback across holdings (beta-adjusted)", prompt: "Run simulate_portfolio_whatif(market_shock_pct=-10) and show estimated ₹ drawdown and post-shock portfolio value." },
      { title: "Stress Test: -15% Market Crash", desc: "Simulate a -15% market correction across your portfolio", prompt: "Run simulate_portfolio_whatif(market_shock_pct=-15) and show Before vs After value and worst-hit exposure." },
      { title: "Stress Test: -25% Mid/Smallcap Bear Shock", desc: "Simulate a severe -25% bear drawdown stress-test on holdings", prompt: "Run simulate_portfolio_whatif(market_shock_pct=-25) and evaluate portfolio resilience and cash buffer needs." },
    ],
    watchdogs: [
      // --- PORTFOLIO GUARDS (26) ---
      { sub: "portfolio", title: "Portfolio: Stage 4 Breakdown Guard", desc: "Alert if any holding enters Stage 4 downtrend", prompt: "Use create_smart_watchdog(name='Portfolio Stage 4 Guard', scope='PORTFOLIO', conditions={'stage': 4}, cooldown_hours=24, notify_whatsapp=True) and confirm." },
      { sub: "portfolio", title: "Portfolio: Stage 3 Topping Warning", desc: "Alert if any holding transitions into Stage 3 distribution", prompt: "Use create_smart_watchdog(name='Portfolio Stage 3 Topping', scope='PORTFOLIO', conditions={'stage': 3}, cooldown_hours=48, notify_whatsapp=True) and confirm." },
      { sub: "portfolio", title: "Portfolio: Core Position Stage 4 (Wt ≥ 8%)", desc: "Alert if any core holding ≥ 8% weight enters Stage 4", prompt: "Use create_smart_watchdog(name='Core Holding Stage 4', scope='PORTFOLIO', conditions={'weight_pct_min': 8, 'stage': 4}, cooldown_hours=24, notify_whatsapp=True) and confirm." },
      { sub: "portfolio", title: "Portfolio: Overvaluation Guard (MoS < -25%)", desc: "Alert when any holding's DCF MoS drops below -25%", prompt: "Use create_smart_watchdog(name='Portfolio Overvalued MoS<-25%', scope='PORTFOLIO', conditions={'mos_pct_max': -25}, cooldown_hours=48, notify_whatsapp=True) and confirm." },
      { sub: "portfolio", title: "Portfolio: Extreme Bubble Guard (MoS < -40%)", desc: "Alert when any holding trades > 40% above DCF fair value", prompt: "Use create_smart_watchdog(name='Portfolio Extreme Bubble MoS<-40%', scope='PORTFOLIO', conditions={'mos_pct_max': -40}, cooldown_hours=48, notify_whatsapp=True) and confirm." },
      { sub: "portfolio", title: "Portfolio: Rich P/E Warning (P/E > 70x)", desc: "Alert if any holding's P/E stretches above 70x", prompt: "Use create_smart_watchdog(name='Portfolio Rich PE > 70x', scope='PORTFOLIO', conditions={'pe_min': 70}, cooldown_hours=72, notify_whatsapp=True) and confirm." },
      { sub: "portfolio", title: "Portfolio: Rich PEG Guard (PEG > 2.5)", desc: "Alert if any holding's PEG ratio exceeds 2.5", prompt: "Use create_smart_watchdog(name='Portfolio High PEG > 2.5', scope='PORTFOLIO', conditions={'peg_max': 2.5, 'mos_pct_max': -10}, cooldown_hours=72, notify_whatsapp=True) and confirm." },
      { sub: "portfolio", title: "Portfolio: Altman-Z Distress (< 1.81)", desc: "Alert if any holding's Altman-Z falls into distress zone", prompt: "Use create_smart_watchdog(name='Portfolio Altman-Z Distress', scope='PORTFOLIO', conditions={'altman_z_max': 1.81}, cooldown_hours=72, notify_whatsapp=True) and confirm." },
      { sub: "portfolio", title: "Portfolio: Weak Piotroski (< 4/9)", desc: "Alert if any holding's Piotroski F-Score falls below 4", prompt: "Use create_smart_watchdog(name='Portfolio Piotroski < 4', scope='PORTFOLIO', conditions={'piotroski_max': 4}, cooldown_hours=72, notify_whatsapp=True) and confirm." },
      { sub: "portfolio", title: "Portfolio: High Debt Guard (D/E > 1.0)", desc: "Alert if any holding's Debt-to-Equity exceeds 1.0", prompt: "Use create_smart_watchdog(name='Portfolio High Debt D/E>1', scope='PORTFOLIO', conditions={'debt_to_equity_max': 1.0, 'altman_z_max': 2.2}, cooldown_hours=72, notify_whatsapp=True) and confirm." },
      { sub: "portfolio", title: "Portfolio: Overbought Profit-Take (RSI > 75)", desc: "Alert when any holding's RSI(14) exceeds 75", prompt: "Use create_smart_watchdog(name='Portfolio Overbought RSI>75', scope='PORTFOLIO', conditions={'rsi_min': 75}, cooldown_hours=24, notify_whatsapp=True) and confirm." },
      { sub: "portfolio", title: "Portfolio: Extreme Overbought (RSI > 82)", desc: "Alert when any holding hits RSI(14) > 82 for trim review", prompt: "Use create_smart_watchdog(name='Portfolio Extreme RSI>82', scope='PORTFOLIO', conditions={'rsi_min': 82}, cooldown_hours=24, notify_whatsapp=True) and confirm." },
      { sub: "portfolio", title: "Portfolio: 200-SMA Breakdown Guard", desc: "Alert if any holding closes below its 200-day SMA", prompt: "Use create_smart_watchdog(name='Portfolio Below 200-SMA', scope='PORTFOLIO', conditions={'price_vs_sma200_max_pct': -0.5}, cooldown_hours=24, notify_whatsapp=True) and confirm." },
      { sub: "portfolio", title: "Portfolio: Core Below 50-SMA (Wt ≥ 5%)", desc: "Alert if a ≥ 5% weight holding slips > 3% below 50-SMA", prompt: "Use create_smart_watchdog(name='Core Below 50-SMA', scope='PORTFOLIO', conditions={'weight_pct_min': 5, 'price_vs_sma50_max_pct': -3.0}, cooldown_hours=24, notify_whatsapp=True) and confirm." },
      { sub: "portfolio", title: "Portfolio: VSA Smart-Money Distribution", desc: "Alert if any holding triggers VSA Distribution warning", prompt: "Use create_smart_watchdog(name='Portfolio VSA Distribution', scope='PORTFOLIO', conditions={'vsa_signal': 'DISTRIBUTION'}, cooldown_hours=24, notify_whatsapp=True) and confirm." },
      { sub: "portfolio", title: "Portfolio: Stop-Review (-15% Unrealized Loss)", desc: "Alert if any holding's P&L drops below -15%", prompt: "Use create_smart_watchdog(name='Portfolio Loss -15% Review', scope='PORTFOLIO', conditions={'pnl_pct_max': -15}, cooldown_hours=48, notify_whatsapp=True) and confirm." },
      { sub: "portfolio", title: "Portfolio: Deep Drawdown (-25% Loss + Stage 4)", desc: "Alert if any holding is down ≥ 25% and in Stage 4", prompt: "Use create_smart_watchdog(name='Portfolio -25% + Stage 4', scope='PORTFOLIO', conditions={'pnl_pct_max': -25, 'stage': 4}, cooldown_hours=48, notify_whatsapp=True) and confirm." },
      { sub: "portfolio", title: "Portfolio: Take-Profit Milestone (+50% Gain)", desc: "Alert when any holding crosses +50% unrealized gain", prompt: "Use create_smart_watchdog(name='Portfolio +50% Gain Milestone', scope='PORTFOLIO', conditions={'pnl_pct_min': 50}, cooldown_hours=72, notify_whatsapp=True) and confirm." },
      { sub: "portfolio", title: "Portfolio: Multibagger Review (+100% Gain)", desc: "Alert when any holding crosses +100% gain for sizing review", prompt: "Use create_smart_watchdog(name='Portfolio +100% Gain Review', scope='PORTFOLIO', conditions={'pnl_pct_min': 100}, cooldown_hours=168, notify_whatsapp=True) and confirm." },
      { sub: "portfolio", title: "Portfolio: Sharp Single-Day Drop (≤ -4%)", desc: "Alert if any holding falls ≥ 4% in a single session", prompt: "Use create_smart_watchdog(name='Portfolio Day Drop -4%', scope='PORTFOLIO', conditions={'day_change_pct_max': -4.0}, cooldown_hours=24, notify_whatsapp=True) and confirm." },
      { sub: "portfolio", title: "Portfolio: Sharp Single-Day Surge (≥ +5%)", desc: "Alert if any holding jumps ≥ 5% today for catalyst check", prompt: "Use create_smart_watchdog(name='Portfolio Day Surge +5%', scope='PORTFOLIO', conditions={'day_change_pct_min': 5.0}, cooldown_hours=24, notify_whatsapp=True) and confirm." },
      { sub: "portfolio", title: "Portfolio: High Delivery + Oversold Add-On", desc: "Alert on held winners pulling back (RSI < 40, Del ≥ 55%)", prompt: "Use create_smart_watchdog(name='Portfolio Add-On Dip', scope='PORTFOLIO', conditions={'stage': 2, 'rsi_max': 40, 'delivery_pct_min': 55}, cooldown_hours=24, notify_whatsapp=True) and confirm." },
      { sub: "portfolio", title: "Portfolio: Add-On Value Zone (MoS ≥ 20%)", desc: "Alert when an existing holding returns to ≥ 20% MoS", prompt: "Use create_smart_watchdog(name='Portfolio Value Add-On', scope='PORTFOLIO', conditions={'mos_pct_min': 20, 'roce_min': 15}, cooldown_hours=72, notify_whatsapp=True) and confirm." },
      { sub: "portfolio", title: "Portfolio: Weak Cash Conversion (Stage 3 + RSI>65)", desc: "Alert on stretched Stage 3 holdings with RSI > 65", prompt: "Use create_smart_watchdog(name='Portfolio Stage 3 Stretched', scope='PORTFOLIO', conditions={'stage': 3, 'rsi_min': 65}, cooldown_hours=48, notify_whatsapp=True) and confirm." },
      { sub: "portfolio", title: "Portfolio: Core Overvalued Trim (Wt ≥ 10%, MoS < -15%)", desc: "Alert if a ≥ 10% position becomes > 15% overvalued", prompt: "Use create_smart_watchdog(name='Core Overvalued Trim', scope='PORTFOLIO', conditions={'weight_pct_min': 10, 'mos_pct_max': -15}, cooldown_hours=48, notify_whatsapp=True) and confirm." },
      { sub: "portfolio", title: "Portfolio: Healthy Compounder Check (Stage 2 + ROCE ≥ 20%)", desc: "Spot core compounders firing on both trend & ROCE", prompt: "Use create_smart_watchdog(name='Portfolio Strong Compounders', scope='PORTFOLIO', conditions={'stage': 2, 'roce_min': 20, 'mos_pct_min': 0}, cooldown_hours=72, notify_whatsapp=True) and confirm." },

      // --- WATCHLIST SETUPS (30) ---
      { sub: "watchlist", title: "Watchlist: Stage 2 + VSA Accumulation", desc: "Alert on Stage 2 watchlist stocks with VSA Accumulation", prompt: "Use create_smart_watchdog(name='Watchlist Stage 2 + VSA', scope='WATCHLIST', conditions={'stage': 2, 'vsa_signal': 'ACCUMULATION'}, cooldown_hours=24, notify_whatsapp=True) and confirm." },
      { sub: "watchlist", title: "Watchlist: Oversold Quality (RSI < 35 + MoS > 15%)", desc: "Alert on oversold watchlist dips with positive DCF MoS", prompt: "Use create_smart_watchdog(name='Watchlist Oversold Quality', scope='WATCHLIST', conditions={'rsi_max': 35, 'mos_pct_min': 15}, cooldown_hours=24, notify_whatsapp=True) and confirm." },
      { sub: "watchlist", title: "Watchlist: Deep Oversold (RSI < 30 + ROCE ≥ 15%)", desc: "Alert on extreme oversold quality dips (RSI ≤ 30)", prompt: "Use create_smart_watchdog(name='Watchlist Deep Oversold RSI<=30', scope='WATCHLIST', conditions={'rsi_max': 30, 'roce_min': 15}, cooldown_hours=24, notify_whatsapp=True) and confirm." },
      { sub: "watchlist", title: "Watchlist: 50-SMA Pullback in Stage 2", desc: "Alert when Stage 2 stock pulls back within 2% of 50-SMA", prompt: "Use create_smart_watchdog(name='Watchlist Stage 2 50-SMA Pullback', scope='WATCHLIST', conditions={'stage': 2, 'price_vs_sma50_max_pct': 2.0}, cooldown_hours=24, notify_whatsapp=True) and confirm." },
      { sub: "watchlist", title: "Watchlist: Tight 50-SMA Support (≤ 1% + Del ≥ 55%)", desc: "Alert on tight 50-SMA bounce with ≥ 55% delivery", prompt: "Use create_smart_watchdog(name='Watchlist Tight 50-SMA + Del', scope='WATCHLIST', conditions={'stage': 2, 'price_vs_sma50_max_pct': 1.0, 'delivery_pct_min': 55}, cooldown_hours=24, notify_whatsapp=True) and confirm." },
      { sub: "watchlist", title: "Watchlist: 200-SMA Reclaim Turnaround", desc: "Alert when watchlist stock reclaims 200-SMA in Stage 2", prompt: "Use create_smart_watchdog(name='Watchlist 200-SMA Reclaim', scope='WATCHLIST', conditions={'stage': 2, 'price_vs_sma200_min_pct': 0, 'rsi_min': 50}, cooldown_hours=48, notify_whatsapp=True) and confirm." },
      { sub: "watchlist", title: "Watchlist: High-Delivery Breakout (Del ≥ 60%)", desc: "Alert when Stage 2 watchlist stock posts ≥ 60% delivery", prompt: "Use create_smart_watchdog(name='Watchlist High Delivery Stage 2', scope='WATCHLIST', conditions={'stage': 2, 'delivery_pct_min': 60}, cooldown_hours=24, notify_whatsapp=True) and confirm." },
      { sub: "watchlist", title: "Watchlist: Institutional Delivery Spike (Del ≥ 70%)", desc: "Alert on extreme ≥ 70% delivery accumulation", prompt: "Use create_smart_watchdog(name='Watchlist 70% Delivery Spike', scope='WATCHLIST', conditions={'delivery_pct_min': 70, 'vsa_signal': 'ACCUMULATION'}, cooldown_hours=24, notify_whatsapp=True) and confirm." },
      { sub: "watchlist", title: "Watchlist: Near 52W High Breakout (≤ 3%)", desc: "Alert on Stage 2 stocks within 3% of 52W high", prompt: "Use create_smart_watchdog(name='Watchlist Near 52W High', scope='WATCHLIST', conditions={'stage': 2, 'dist_52w_high_max_pct': 3.0, 'adx_min': 20}, cooldown_hours=24, notify_whatsapp=True) and confirm." },
      { sub: "watchlist", title: "Watchlist: 52W High + Quality (ROCE ≥ 18%)", desc: "Alert on 52W-high leaders with ROCE ≥ 18% & MoS ≥ 0%", prompt: "Use create_smart_watchdog(name='Watchlist 52W High Quality', scope='WATCHLIST', conditions={'stage': 2, 'dist_52w_high_max_pct': 5.0, 'roce_min': 18, 'mos_pct_min': 0}, cooldown_hours=48, notify_whatsapp=True) and confirm." },
      { sub: "watchlist", title: "Watchlist: Strong Trend Momentum (ADX ≥ 25 + Stage 2)", desc: "Alert on trending Stage 2 setups with ADX ≥ 25", prompt: "Use create_smart_watchdog(name='Watchlist ADX>=25 Stage 2', scope='WATCHLIST', conditions={'stage': 2, 'adx_min': 25, 'rsi_max': 68}, cooldown_hours=24, notify_whatsapp=True) and confirm." },
      { sub: "watchlist", title: "Watchlist: Calm Pullback Entry (Stage 2 + RSI 40–52)", desc: "Alert on healthy mid-trend reset (RSI ≤ 52, ADX ≥ 20)", prompt: "Use create_smart_watchdog(name='Watchlist Calm Pullback', scope='WATCHLIST', conditions={'stage': 2, 'rsi_min': 40, 'rsi_max': 52, 'adx_min': 20}, cooldown_hours=24, notify_whatsapp=True) and confirm." },
      { sub: "watchlist", title: "Watchlist: Stage 1 Base Coiling (RSI 45–58)", desc: "Alert on Stage 1 basing stocks showing early accumulation", prompt: "Use create_smart_watchdog(name='Watchlist Stage 1 Base', scope='WATCHLIST', conditions={'stage': 1, 'vsa_signal': 'ACCUMULATION', 'delivery_pct_min': 55}, cooldown_hours=48, notify_whatsapp=True) and confirm." },
      { sub: "watchlist", title: "Watchlist: Earnings Growth + Stage 2 (PAT ≥ 25%)", desc: "Alert on Stage 2 stocks with 3Y PAT growth ≥ 25%", prompt: "Use create_smart_watchdog(name='Watchlist PAT>=25% Stage 2', scope='WATCHLIST', conditions={'stage': 2, 'pat_growth_min_pct': 25}, cooldown_hours=48, notify_whatsapp=True) and confirm." },
      { sub: "watchlist", title: "Watchlist: High Sales Growth (Sales ≥ 20% + Stage 2)", desc: "Alert on top-line compounders (Sales ≥ 20%) in Stage 2", prompt: "Use create_smart_watchdog(name='Watchlist Sales>=20% Stage 2', scope='WATCHLIST', conditions={'stage': 2, 'sales_growth_min_pct': 20, 'roce_min': 15}, cooldown_hours=48, notify_whatsapp=True) and confirm." },
      { sub: "watchlist", title: "Watchlist: High Margin Moat (OPM ≥ 20% + Stage 2)", desc: "Alert on high-margin franchises (OPM ≥ 20%) in Stage 2", prompt: "Use create_smart_watchdog(name='Watchlist OPM>=20% Stage 2', scope='WATCHLIST', conditions={'stage': 2, 'opm_min_pct': 20, 'mos_pct_min': 0}, cooldown_hours=48, notify_whatsapp=True) and confirm." },
      { sub: "watchlist", title: "Watchlist: Breakout Day Surge (≥ +4% + Del ≥ 55%)", desc: "Alert on strong daily breakout backed by delivery", prompt: "Use create_smart_watchdog(name='Watchlist Breakout Surge', scope='WATCHLIST', conditions={'day_change_pct_min': 4.0, 'delivery_pct_min': 55, 'stage': 2}, cooldown_hours=24, notify_whatsapp=True) and confirm." },
      { sub: "watchlist", title: "Watchlist: Panic Dip Opportunity (≤ -4% + MoS ≥ 15%)", desc: "Alert on sharp single-day drop in undervalued watchlist names", prompt: "Use create_smart_watchdog(name='Watchlist Panic Dip Value', scope='WATCHLIST', conditions={'day_change_pct_max': -4.0, 'mos_pct_min': 15, 'roce_min': 15}, cooldown_hours=24, notify_whatsapp=True) and confirm." },
      { sub: "watchlist", title: "Watchlist: Piotroski ≥ 7 + Stage 2", desc: "Alert on fundamentally improving (F-Score ≥ 7) Stage 2 stocks", prompt: "Use create_smart_watchdog(name='Watchlist Piotroski>=7 Stage 2', scope='WATCHLIST', conditions={'piotroski_min': 7, 'stage': 2}, cooldown_hours=48, notify_whatsapp=True) and confirm." },
      { sub: "watchlist", title: "Watchlist: Fortress Balance Sheet (Altman-Z ≥ 3 + Stage 2)", desc: "Alert on low-risk Stage 2 stocks (Altman-Z ≥ 3.0)", prompt: "Use create_smart_watchdog(name='Watchlist Fortress Stage 2', scope='WATCHLIST', conditions={'altman_z_min': 3.0, 'stage': 2, 'debt_to_equity_max': 0.3}, cooldown_hours=48, notify_whatsapp=True) and confirm." },
      { sub: "watchlist", title: "Watchlist: Zero-Pledge Stage 2 Leaders", desc: "Alert on Stage 2 stocks with 0% promoter pledge & ROCE ≥ 18%", prompt: "Use create_smart_watchdog(name='Watchlist Zero-Pledge Leaders', scope='WATCHLIST', conditions={'promoter_pledge_max_pct': 0, 'roce_min': 18, 'stage': 2}, cooldown_hours=48, notify_whatsapp=True) and confirm." },
      { sub: "watchlist", title: "Watchlist: Cash-Flow Backed Breakout (CFO/PAT ≥ 85%)", desc: "Alert on Stage 2 breakouts with strong cash realization", prompt: "Use create_smart_watchdog(name='Watchlist Cash Breakout', scope='WATCHLIST', conditions={'cfo_pat_min_pct': 85, 'stage': 2, 'delivery_pct_min': 55}, cooldown_hours=48, notify_whatsapp=True) and confirm." },
      { sub: "watchlist", title: "Watchlist: Mid-RSI Value Momentum (RSI ≤ 55 + MoS ≥ 10%)", desc: "Alert on Stage 2 stocks still below overbought with MoS ≥ 10%", prompt: "Use create_smart_watchdog(name='Watchlist Value Momentum', scope='WATCHLIST', conditions={'stage': 2, 'rsi_max': 55, 'mos_pct_min': 10}, cooldown_hours=24, notify_whatsapp=True) and confirm." },
      { sub: "watchlist", title: "Watchlist: 50-SMA + 200-SMA Golden Alignment", desc: "Alert on stocks above both 50-SMA & 200-SMA with ADX ≥ 20", prompt: "Use create_smart_watchdog(name='Watchlist Golden Alignment', scope='WATCHLIST', conditions={'price_vs_sma50_min_pct': 0, 'price_vs_sma200_min_pct': 0, 'adx_min': 20}, cooldown_hours=48, notify_whatsapp=True) and confirm." },
      { sub: "watchlist", title: "Watchlist: Oversold Near 200-SMA Support", desc: "Alert when stock nears 200-SMA support with RSI ≤ 38", prompt: "Use create_smart_watchdog(name='Watchlist 200-SMA Support', scope='WATCHLIST', conditions={'price_vs_sma200_min_pct': -2.0, 'price_vs_sma200_max_pct': 3.0, 'rsi_max': 38}, cooldown_hours=24, notify_whatsapp=True) and confirm." },
      { sub: "watchlist", title: "Watchlist: High ROE + Low Debt + Stage 2", desc: "Alert on ROE ≥ 20%, D/E ≤ 0.25, and Stage 2 uptrend", prompt: "Use create_smart_watchdog(name='Watchlist ROE>=20 Low Debt', scope='WATCHLIST', conditions={'roe_min': 20, 'debt_to_equity_max': 0.25, 'stage': 2}, cooldown_hours=48, notify_whatsapp=True) and confirm." },
      { sub: "watchlist", title: "Watchlist: Implied Growth < 12% Value", desc: "Alert when Reverse DCF implied growth drops below 12%", prompt: "Use create_smart_watchdog(name='Watchlist Low Implied Growth', scope='WATCHLIST', conditions={'implied_growth_max_pct': 12, 'roce_min': 18, 'stage': 2}, cooldown_hours=48, notify_whatsapp=True) and confirm." },
      { sub: "watchlist", title: "Watchlist: Anti-Hype Quality (P/E ≤ 35 + ADX ≥ 20)", desc: "Alert on reasonably priced Stage 2 momentum (P/E ≤ 35x)", prompt: "Use create_smart_watchdog(name='Watchlist Anti-Hype Momentum', scope='WATCHLIST', conditions={'pe_max': 35, 'adx_min': 20, 'stage': 2}, cooldown_hours=24, notify_whatsapp=True) and confirm." },
      { sub: "watchlist", title: "Watchlist: EV/EBITDA ≤ 15 + Stage 2", desc: "Alert on reasonable EV/EBITDA ≤ 15x in Stage 2 uptrend", prompt: "Use create_smart_watchdog(name='Watchlist EV/EBITDA<=15', scope='WATCHLIST', conditions={'ev_ebitda_max': 15, 'stage': 2, 'roce_min': 15}, cooldown_hours=48, notify_whatsapp=True) and confirm." },
      { sub: "watchlist", title: "Watchlist: Low P/B Value Compounder (P/B ≤ 3 + ROE ≥ 18%)", desc: "Alert on P/B ≤ 3x with ROE ≥ 18% and Stage 2", prompt: "Use create_smart_watchdog(name='Watchlist Low PB Compounder', scope='WATCHLIST', conditions={'pb_max': 3.0, 'roe_min': 18, 'stage': 2}, cooldown_hours=48, notify_whatsapp=True) and confirm." },

      // --- VALUE, GARP & COMPOUNDER RULES (20) ---
      { sub: "value", title: "GARP: Classic Lynch (PEG ≤ 1.0 + PAT ≥ 18%)", desc: "Alert on PEG ≤ 1.0, PAT growth ≥ 18%, and ROCE ≥ 18%", prompt: "Use create_smart_watchdog(name='GARP Classic Lynch', scope='WATCHLIST', conditions={'peg_max': 1.0, 'pat_growth_min_pct': 18, 'roce_min': 18}, cooldown_hours=72, notify_whatsapp=True) and confirm." },
      { sub: "value", title: "GARP: Stage 2 + PEG ≤ 1.2 + MoS ≥ 10%", desc: "Alert on reasonably priced growth in Stage 2", prompt: "Use create_smart_watchdog(name='GARP Stage 2', scope='WATCHLIST', conditions={'peg_max': 1.2, 'mos_pct_min': 10, 'stage': 2}, cooldown_hours=48, notify_whatsapp=True) and confirm." },
      { sub: "value", title: "Deep Value: P/E ≤ 15x + MoS ≥ 25%", desc: "Alert on deep value (P/E ≤ 15x, DCF MoS ≥ 25%)", prompt: "Use create_smart_watchdog(name='Deep Value PE<=15', scope='WATCHLIST', conditions={'pe_max': 15, 'mos_pct_min': 25, 'roce_min': 12}, cooldown_hours=72, notify_whatsapp=True) and confirm." },
      { sub: "value", title: "Deep Value: P/B ≤ 1.5x + Piotroski ≥ 6", desc: "Alert on asset-backed value with improving fundamentals", prompt: "Use create_smart_watchdog(name='Deep Value PB<=1.5', scope='WATCHLIST', conditions={'pb_max': 1.5, 'piotroski_min': 6}, cooldown_hours=72, notify_whatsapp=True) and confirm." },
      { sub: "value", title: "Deep Value: EV/EBITDA ≤ 10x + Low Debt", desc: "Alert on cheap EV/EBITDA ≤ 10x with D/E ≤ 0.3", prompt: "Use create_smart_watchdog(name='Deep Value EV/EBITDA<=10', scope='WATCHLIST', conditions={'ev_ebitda_max': 10, 'debt_to_equity_max': 0.3}, cooldown_hours=72, notify_whatsapp=True) and confirm." },
      { sub: "value", title: "Compounder: ROCE ≥ 25% + Debt-Free (D/E ≤ 0.1)", desc: "Alert on elite capital-efficient debt-free compounders", prompt: "Use create_smart_watchdog(name='Elite Compounder ROCE>=25%', scope='WATCHLIST', conditions={'roce_min': 25, 'debt_to_equity_max': 0.1, 'mos_pct_min': 5}, cooldown_hours=72, notify_whatsapp=True) and confirm." },
      { sub: "value", title: "Compounder: Cash Machine (CFO/PAT ≥ 95% + ROE ≥ 20%)", desc: "Alert on pure cash-converting quality franchises", prompt: "Use create_smart_watchdog(name='Cash Machine Compounder', scope='WATCHLIST', conditions={'cfo_pat_min_pct': 95, 'roe_min': 20, 'mos_pct_min': 0}, cooldown_hours=72, notify_whatsapp=True) and confirm." },
      { sub: "value", title: "Compounder: High Margin + High Growth (OPM ≥ 22%, Sales ≥ 18%)", desc: "Alert on pricing-power growth compounders", prompt: "Use create_smart_watchdog(name='Pricing Power Growth', scope='WATCHLIST', conditions={'opm_min_pct': 22, 'sales_growth_min_pct': 18, 'roce_min': 20}, cooldown_hours=72, notify_whatsapp=True) and confirm." },
      { sub: "value", title: "Reverse DCF Mispricing: Implied Growth ≤ 8% + PAT ≥ 18%", desc: "Alert when market prices < 8% growth vs ≥ 18% actual PAT growth", prompt: "Use create_smart_watchdog(name='Reverse DCF Mispricing', scope='WATCHLIST', conditions={'implied_growth_max_pct': 8, 'pat_growth_min_pct': 18, 'roce_min': 15}, cooldown_hours=72, notify_whatsapp=True) and confirm." },
      { sub: "value", title: "Turnaround Value: Piotroski ≥ 7 + RSI ≤ 42 + MoS ≥ 15%", desc: "Alert on beaten-down fundamentally improving turnarounds", prompt: "Use create_smart_watchdog(name='Turnaround Value', scope='WATCHLIST', conditions={'piotroski_min': 7, 'rsi_max': 42, 'mos_pct_min': 15}, cooldown_hours=48, notify_whatsapp=True) and confirm." },
      { sub: "value", title: "Portfolio Value Re-Entry: Held Stock MoS ≥ 25%", desc: "Alert when an existing holding becomes ≥ 25% undervalued", prompt: "Use create_smart_watchdog(name='Portfolio Deep Value Add', scope='PORTFOLIO', conditions={'mos_pct_min': 25, 'roce_min': 15}, cooldown_hours=72, notify_whatsapp=True) and confirm." },
      { sub: "value", title: "Portfolio GARP Check: Held Stock PEG ≤ 1.0", desc: "Spot held compounders trading at attractive PEG ≤ 1.0", prompt: "Use create_smart_watchdog(name='Portfolio GARP Add-On', scope='PORTFOLIO', conditions={'peg_max': 1.0, 'stage': 2}, cooldown_hours=72, notify_whatsapp=True) and confirm." },
      { sub: "value", title: "Quality Dip: ROCE ≥ 22% + RSI ≤ 35 + D/E ≤ 0.2", desc: "Alert when elite low-debt compounders hit oversold RSI", prompt: "Use create_smart_watchdog(name='Elite Quality Dip', scope='WATCHLIST', conditions={'roce_min': 22, 'rsi_max': 35, 'debt_to_equity_max': 0.2}, cooldown_hours=24, notify_whatsapp=True) and confirm." },
      { sub: "value", title: "Safe Dividend/Cash Value: P/E ≤ 18 + CFO/PAT ≥ 90%", desc: "Alert on cash-generative low-P/E stocks with Altman-Z ≥ 2.5", prompt: "Use create_smart_watchdog(name='Safe Cash Value', scope='WATCHLIST', conditions={'pe_max': 18, 'cfo_pat_min_pct': 90, 'altman_z_min': 2.5}, cooldown_hours=72, notify_whatsapp=True) and confirm." },
      { sub: "value", title: "Undervalued Mid-Growth: MoS ≥ 20% + Sales ≥ 15%", desc: "Alert on steady 15%+ growers trading at ≥ 20% DCF discount", prompt: "Use create_smart_watchdog(name='Undervalued Growth', scope='WATCHLIST', conditions={'mos_pct_min': 20, 'sales_growth_min_pct': 15, 'debt_to_equity_max': 0.4}, cooldown_hours=72, notify_whatsapp=True) and confirm." },
      { sub: "value", title: "Consistent Compounder: ROE ≥ 18% + ROCE ≥ 20% + MoS ≥ 10%", desc: "Alert on dual ROE/ROCE compounders with ≥ 10% MoS", prompt: "Use create_smart_watchdog(name='Dual ROE/ROCE Compounder', scope='WATCHLIST', conditions={'roe_min': 18, 'roce_min': 20, 'mos_pct_min': 10}, cooldown_hours=72, notify_whatsapp=True) and confirm." },
      { sub: "value", title: "P/E Compression Value: P/E ≤ 22 + PAT ≥ 20% + Stage 1/2", desc: "Alert on fast-growing stocks at modest P/E ≤ 22x", prompt: "Use create_smart_watchdog(name='PE Compression Value', scope='WATCHLIST', conditions={'pe_max': 22, 'pat_growth_min_pct': 20, 'stage': 2}, cooldown_hours=48, notify_whatsapp=True) and confirm." },
      { sub: "value", title: "Fortress GARP: Altman-Z ≥ 4 + Piotroski ≥ 7 + MoS ≥ 10%", desc: "Alert on ultra-safe balance sheets at discount to DCF", prompt: "Use create_smart_watchdog(name='Fortress GARP', scope='WATCHLIST', conditions={'altman_z_min': 4.0, 'piotroski_min': 7, 'mos_pct_min': 10}, cooldown_hours=72, notify_whatsapp=True) and confirm." },
      { sub: "value", title: "Low Implied Growth + Stage 2 Turnaround", desc: "Alert when Reverse DCF implied growth ≤ 10% meets Stage 2", prompt: "Use create_smart_watchdog(name='Low Implied Growth Stage 2', scope='WATCHLIST', conditions={'implied_growth_max_pct': 10, 'stage': 2, 'roce_min': 15}, cooldown_hours=48, notify_whatsapp=True) and confirm." },
      { sub: "value", title: "Margin Expansion + Reasonable Valuation (OPM ≥ 18%, P/E ≤ 28)", desc: "Alert on high-OPM stocks trading below 28x P/E", prompt: "Use create_smart_watchdog(name='High OPM Value', scope='WATCHLIST', conditions={'opm_min_pct': 18, 'pe_max': 28, 'mos_pct_min': 5}, cooldown_hours=72, notify_whatsapp=True) and confirm." },

      // --- SMART MONEY & DELIVERY (16) ---
      { sub: "smartmoney", title: "Smart Money: FII Buying (≥ +0.5%) + Stage 2", desc: "Alert on Stage 2 watchlist stocks with FII QoQ stake increase", prompt: "Use create_smart_watchdog(name='FII Buying + Stage 2', scope='WATCHLIST', conditions={'fii_delta_qoq_min': 0.5, 'stage': 2}, cooldown_hours=48, notify_whatsapp=True) and confirm." },
      { sub: "smartmoney", title: "Smart Money: Heavy FII Accumulation (≥ +1.0%)", desc: "Alert on ≥ +1.0% QoQ FII stake jump + VSA Accumulation", prompt: "Use create_smart_watchdog(name='Heavy FII + VSA', scope='WATCHLIST', conditions={'fii_delta_qoq_min': 1.0, 'vsa_signal': 'ACCUMULATION'}, cooldown_hours=48, notify_whatsapp=True) and confirm." },
      { sub: "smartmoney", title: "Smart Money: DII Buying (≥ +0.5%) + Oversold", desc: "Alert when DIIs accumulate an oversold stock (RSI ≤ 42)", prompt: "Use create_smart_watchdog(name='DII Buying Oversold', scope='WATCHLIST', conditions={'dii_delta_qoq_min': 0.5, 'rsi_max': 42, 'roce_min': 15}, cooldown_hours=48, notify_whatsapp=True) and confirm." },
      { sub: "smartmoney", title: "Smart Money: Dual FII + DII Buying", desc: "Alert when both FII and DII increased stakes QoQ", prompt: "Use create_smart_watchdog(name='Dual FII+DII Accumulation', scope='WATCHLIST', conditions={'fii_delta_qoq_min': 0.25, 'dii_delta_qoq_min': 0.25}, cooldown_hours=72, notify_whatsapp=True) and confirm." },
      { sub: "smartmoney", title: "Smart Money: Dual FII+DII + Stage 2 + Del ≥ 55%", desc: "Triple institutional confirmation (FII + DII + Delivery)", prompt: "Use create_smart_watchdog(name='Triple Institutional Setup', scope='WATCHLIST', conditions={'fii_delta_qoq_min': 0.2, 'dii_delta_qoq_min': 0.2, 'stage': 2, 'delivery_pct_min': 55}, cooldown_hours=48, notify_whatsapp=True) and confirm." },
      { sub: "smartmoney", title: "Smart Money: FII Buying + Undervalued (MoS ≥ 10%)", desc: "Alert when FIIs buy into DCF-undervalued watchlist names", prompt: "Use create_smart_watchdog(name='FII Buying Undervalued', scope='WATCHLIST', conditions={'fii_delta_qoq_min': 0.4, 'mos_pct_min': 10}, cooldown_hours=48, notify_whatsapp=True) and confirm." },
      { sub: "smartmoney", title: "Smart Money: DII Buying + 50-SMA Pullback", desc: "Alert when DII-backed Stage 2 stocks pull back to 50-SMA", prompt: "Use create_smart_watchdog(name='DII 50-SMA Pullback', scope='WATCHLIST', conditions={'dii_delta_qoq_min': 0.4, 'stage': 2, 'price_vs_sma50_max_pct': 2.0}, cooldown_hours=24, notify_whatsapp=True) and confirm." },
      { sub: "smartmoney", title: "Delivery: High Delivery Accumulation (≥ 65% + VSA)", desc: "Alert on ≥ 65% delivery paired with VSA Accumulation", prompt: "Use create_smart_watchdog(name='65% Delivery + VSA', scope='WATCHLIST', conditions={'delivery_pct_min': 65, 'vsa_signal': 'ACCUMULATION'}, cooldown_hours=24, notify_whatsapp=True) and confirm." },
      { sub: "smartmoney", title: "Delivery: Silent Base Accumulation (Stage 1 + Del ≥ 60%)", desc: "Spot quiet institutional accumulation before Stage 2 breakout", prompt: "Use create_smart_watchdog(name='Stage 1 Silent Accumulation', scope='WATCHLIST', conditions={'stage': 1, 'delivery_pct_min': 60, 'vsa_signal': 'ACCUMULATION'}, cooldown_hours=48, notify_whatsapp=True) and confirm." },
      { sub: "smartmoney", title: "Delivery: Pullback Absorption (RSI ≤ 42 + Del ≥ 60%)", desc: "Alert when dip buyers absorb supply with ≥ 60% delivery", prompt: "Use create_smart_watchdog(name='Dip Absorption 60% Del', scope='WATCHLIST', conditions={'rsi_max': 42, 'delivery_pct_min': 60}, cooldown_hours=24, notify_whatsapp=True) and confirm." },
      { sub: "smartmoney", title: "Portfolio: FII Conviction Boost on Holdings", desc: "Spot held stocks seeing ≥ +0.5% QoQ FII stake increase", prompt: "Use create_smart_watchdog(name='Portfolio FII Boost', scope='PORTFOLIO', conditions={'fii_delta_qoq_min': 0.5, 'stage': 2}, cooldown_hours=72, notify_whatsapp=True) and confirm." },
      { sub: "smartmoney", title: "Portfolio: High Delivery Distribution Risk", desc: "Alert if a holding shows ≥ 55% delivery on VSA Distribution", prompt: "Use create_smart_watchdog(name='Portfolio Heavy Distribution', scope='PORTFOLIO', conditions={'delivery_pct_min': 55, 'vsa_signal': 'DISTRIBUTION'}, cooldown_hours=24, notify_whatsapp=True) and confirm." },
      { sub: "smartmoney", title: "Portfolio: Held Stock Accumulation Add-On", desc: "Alert when a holding shows VSA Accumulation + ≥ 60% delivery", prompt: "Use create_smart_watchdog(name='Portfolio VSA Add-On', scope='PORTFOLIO', conditions={'vsa_signal': 'ACCUMULATION', 'delivery_pct_min': 60}, cooldown_hours=48, notify_whatsapp=True) and confirm." },
      { sub: "smartmoney", title: "Smart Money: Zero-Pledge FII Favourite", desc: "Alert on FII buying in zero-pledge, ROCE ≥ 18% companies", prompt: "Use create_smart_watchdog(name='Zero-Pledge FII Quality', scope='WATCHLIST', conditions={'fii_delta_qoq_min': 0.4, 'promoter_pledge_max_pct': 0, 'roce_min': 18}, cooldown_hours=72, notify_whatsapp=True) and confirm." },
      { sub: "smartmoney", title: "Smart Money: Near 52W High + FII Buying", desc: "Alert on institutional breakouts within 4% of 52W high", prompt: "Use create_smart_watchdog(name='52W High FII Breakout', scope='WATCHLIST', conditions={'fii_delta_qoq_min': 0.3, 'dist_52w_high_max_pct': 4.0, 'stage': 2}, cooldown_hours=24, notify_whatsapp=True) and confirm." },
      { sub: "smartmoney", title: "Smart Money: Cash-Rich DII Conviction", desc: "Alert on DII buying + CFO/PAT ≥ 85% + Stage 2", prompt: "Use create_smart_watchdog(name='DII Cash-Rich Stage 2', scope='WATCHLIST', conditions={'dii_delta_qoq_min': 0.4, 'cfo_pat_min_pct': 85, 'stage': 2}, cooldown_hours=48, notify_whatsapp=True) and confirm." },

      // --- SINGLE-STOCK {SYM} TRIGGERS (14) ---
      { sub: "stock", title: "{SYM}: Value Entry (MoS ≥ 20% + RSI ≤ 40)", desc: "Watch {SYM} for deep DCF value + oversold RSI entry", prompt: "Use create_smart_watchdog(name='{SYM} Value Entry', scope='CUSTOM', symbols=['{SYM}'], conditions={'mos_pct_min': 20, 'rsi_max': 40}, cooldown_hours=24, notify_whatsapp=True) and confirm." },
      { sub: "stock", title: "{SYM}: Smart-Money Accumulation (Del ≥ 60%)", desc: "Watch {SYM} for ≥ 60% delivery + VSA Accumulation", prompt: "Use create_smart_watchdog(name='{SYM} Smart Money Accum', scope='CUSTOM', symbols=['{SYM}'], conditions={'delivery_pct_min': 60, 'vsa_signal': 'ACCUMULATION'}, cooldown_hours=24, notify_whatsapp=True) and confirm." },
      { sub: "stock", title: "{SYM}: 200-SMA Reclaim Turnaround", desc: "Watch {SYM} for Stage 2 + price above 200-SMA confirmation", prompt: "Use create_smart_watchdog(name='{SYM} 200-SMA Reclaim', scope='CUSTOM', symbols=['{SYM}'], conditions={'stage': 2, 'price_vs_sma200_min_pct': 0}, cooldown_hours=24, notify_whatsapp=True) and confirm." },
      { sub: "stock", title: "{SYM}: 50-SMA Pullback Bounce", desc: "Watch {SYM} for Stage 2 pullback within 1.5% of 50-SMA", prompt: "Use create_smart_watchdog(name='{SYM} 50-SMA Pullback', scope='CUSTOM', symbols=['{SYM}'], conditions={'stage': 2, 'price_vs_sma50_max_pct': 1.5}, cooldown_hours=24, notify_whatsapp=True) and confirm." },
      { sub: "stock", title: "{SYM}: Extreme Oversold Dip (RSI ≤ 30)", desc: "Watch {SYM} for extreme RSI ≤ 30 bounce setup", prompt: "Use create_smart_watchdog(name='{SYM} Extreme Oversold', scope='CUSTOM', symbols=['{SYM}'], conditions={'rsi_max': 30}, cooldown_hours=24, notify_whatsapp=True) and confirm." },
      { sub: "stock", title: "{SYM}: Overbought Exit Warning (RSI ≥ 78)", desc: "Watch {SYM} for RSI ≥ 78 overbought profit-taking", prompt: "Use create_smart_watchdog(name='{SYM} Overbought Exit', scope='CUSTOM', symbols=['{SYM}'], conditions={'rsi_min': 78}, cooldown_hours=24, notify_whatsapp=True) and confirm." },
      { sub: "stock", title: "{SYM}: Stage 4 Breakdown Stop Guard", desc: "Watch {SYM} and alert immediately if it enters Stage 4", prompt: "Use create_smart_watchdog(name='{SYM} Stage 4 Guard', scope='CUSTOM', symbols=['{SYM}'], conditions={'stage': 4}, cooldown_hours=24, notify_whatsapp=True) and confirm." },
      { sub: "stock", title: "{SYM}: 200-SMA Breakdown Guard", desc: "Watch {SYM} for close below 200-day SMA", prompt: "Use create_smart_watchdog(name='{SYM} Below 200-SMA', scope='CUSTOM', symbols=['{SYM}'], conditions={'price_vs_sma200_max_pct': -0.5}, cooldown_hours=24, notify_whatsapp=True) and confirm." },
      { sub: "stock", title: "{SYM}: 52W High Breakout Alert (≤ 2%)", desc: "Watch {SYM} for Stage 2 breakout within 2% of 52W high", prompt: "Use create_smart_watchdog(name='{SYM} 52W High Breakout', scope='CUSTOM', symbols=['{SYM}'], conditions={'stage': 2, 'dist_52w_high_max_pct': 2.0, 'delivery_pct_min': 55}, cooldown_hours=24, notify_whatsapp=True) and confirm." },
      { sub: "stock", title: "{SYM}: Sharp Drop Alert (≤ -4% Day Move)", desc: "Watch {SYM} for any ≥ 4% single-day selloff", prompt: "Use create_smart_watchdog(name='{SYM} -4% Drop Alert', scope='CUSTOM', symbols=['{SYM}'], conditions={'day_change_pct_max': -4.0}, cooldown_hours=24, notify_whatsapp=True) and confirm." },
      { sub: "stock", title: "{SYM}: Sharp Rally Alert (≥ +4.5% Day Move)", desc: "Watch {SYM} for any ≥ 4.5% single-day breakout surge", prompt: "Use create_smart_watchdog(name='{SYM} +4.5% Surge Alert', scope='CUSTOM', symbols=['{SYM}'], conditions={'day_change_pct_min': 4.5}, cooldown_hours=24, notify_whatsapp=True) and confirm." },
      { sub: "stock", title: "{SYM}: Fair-Value Reset (MoS ≥ 10% + Stage 2)", desc: "Watch {SYM} for ≥ 10% DCF Margin of Safety in Stage 2", prompt: "Use create_smart_watchdog(name='{SYM} Fair Value Stage 2', scope='CUSTOM', symbols=['{SYM}'], conditions={'mos_pct_min': 10, 'stage': 2}, cooldown_hours=48, notify_whatsapp=True) and confirm." },
      { sub: "stock", title: "{SYM}: Distribution Warning (VSA Distribution)", desc: "Watch {SYM} for smart-money VSA Distribution signals", prompt: "Use create_smart_watchdog(name='{SYM} VSA Distribution', scope='CUSTOM', symbols=['{SYM}'], conditions={'vsa_signal': 'DISTRIBUTION'}, cooldown_hours=24, notify_whatsapp=True) and confirm." },
      { sub: "stock", title: "{SYM}: Institutional Flow + ADX ≥ 25", desc: "Watch {SYM} for FII buying + strong ADX ≥ 25 trend", prompt: "Use create_smart_watchdog(name='{SYM} FII + Strong Trend', scope='CUSTOM', symbols=['{SYM}'], conditions={'fii_delta_qoq_min': 0.25, 'adx_min': 25, 'stage': 2}, cooldown_hours=48, notify_whatsapp=True) and confirm." },

      // --- MANAGEMENT (2) ---
      { sub: "manage", title: "List Active Watchdogs & Trigger History", desc: "Show all saved watchdogs, conditions, and recent WhatsApp triggers", prompt: "Run manage_smart_watchdogs(action='list') and summarize active watchdogs and recent triggers." },
      { sub: "manage", title: "Test-Run All Watchdogs Now (Dry-Run)", desc: "Evaluate all active watchdogs right now without sending WhatsApp", prompt: "Run manage_smart_watchdogs(action='run_now', dry_run=True) and show which symbols currently match." },
    ],
    actions: [
      { title: "Generate 6-Page Dossier PDF", desc: "Build the 6-page Institutional Research Dossier PDF for {SYM}", prompt: "Generate the 6-page Institutional Research Dossier PDF for {SYM} using generate_stock_dossier_pdf." },
      { title: "Generate 1-Page Tear Sheet PDF", desc: "Build a compact 1-page executive tear sheet PDF for {SYM}", prompt: "Generate a 1-page tear sheet PDF for {SYM} using generate_stock_dossier_pdf(symbol='{SYM}', format='tear_sheet')." },
      { title: "Generate 1-Page Battle Card PDF", desc: "Build a head-to-head 1-page Peer Battle Card PDF ({SYM} vs top peer)", prompt: "Generate a 1-page Head-to-Head Peer Battle Card PDF for {SYM} vs its top sector peer using generate_stock_dossier_pdf(symbol='{SYM}', format='battle_card') and provide the download link." },
      { title: "Set Pivot & SL Alerts", desc: "Fetch pivot & stop-loss for {SYM} and create matching alerts", prompt: "Check pivot_price and stop_loss for {SYM} via get_11_screener_status, then create matching alerts with create_price_alert." },
      { title: "Set 5% Pullback Alert", desc: "Check {SYM} CMP and create an alert 5% below current price", prompt: "Check current CMP of {SYM} via get_stock_profile_summary and create a price alert 5% below CMP via create_price_alert." },
      { title: "Add Stock to Watchlist", desc: "Check Stage 1-4 status for {SYM} and add to watchlist", prompt: "Check Stage 1-4 status for {SYM} and add it to my watchlist using add_to_watchlist." },
      { title: "Audit MCP Log & Cleanup", desc: "Review recent MCP actions and list active/triggered alerts", prompt: "Show recent get_mcp_audit_log entries and list all active/triggered alerts via get_alerts_summary." },
      { title: "Preview Daily Wrap-up WhatsApp", desc: "Safely preview today's portfolio & market wrap-up digest", prompt: "Preview today's daily wrap-up digest using trigger_whatsapp_digest(digest_type='wrapup', preview_only=True)." },
    ],
    single: [
      { slash: "/dcf", title: "DCF Intrinsic Value (get_dcf_valuation)", desc: "Tripartite 5Y DCF, WACC/Ke, FY27E–FY31E schedule, 4×4 matrix & 1Y/3Y/5Y targets for {SYM}", prompt: "Run get_dcf_valuation(symbol='{SYM}') and present intrinsic value, Cost of Capital, 5Y Cash Flow Schedule, EV Bridge, 4x4 Sensitivity Matrix, and Dual-Horizon Verdicts." },
      { slash: "/reverse_dcf", title: "Reverse DCF (get_reverse_dcf)", desc: "Implied 5Y EPS growth, CFO/PAT & Bear/Base/Bull CAGR for {SYM}", prompt: "Run get_reverse_dcf for {SYM} and summarize implied growth, cash realization, and Bear/Base/Bull 5Y CAGR." },
      { slash: "/profile", title: "Stock Profile (get_stock_profile_summary)", desc: "Fundamentals, Standard DCF, Altman-Z, Piotroski & shareholding for {SYM}", prompt: "Fetch get_stock_profile_summary for {SYM} including valuation, ROCE/ROE, debt, technicals, and shareholding." },
      { slash: "/dossier", title: "Full Dossier Context (get_full_dossier_context)", desc: "Combined Profile + DCF + Reverse DCF + Stage 1-4 for {SYM}", prompt: "Fetch get_full_dossier_context for {SYM} and summarize all sections concisely." },
      { slash: "/financials", title: "Screener.in Financials (get_stock_financials_screener)", desc: "Quarterly, Annual P&L, Balance Sheet, Cash Flow & Ratios for {SYM}", prompt: "Fetch get_stock_financials_screener(symbol='{SYM}', section='all', live_refresh=True) and summarize P&L, Balance Sheet, and Cash Flow trends." },
      { title: "Screener.in: Balance Sheet & Debt", desc: "Reserves, borrowings, CWIP & fixed assets for {SYM}", prompt: "Fetch get_stock_financials_screener(symbol='{SYM}', section='balance_sheet', live_refresh=True) and analyze debt & CWIP." },
      { title: "Screener.in: Cash Flow & Capex", desc: "Operating cash flow vs investing capex & FCF for {SYM}", prompt: "Fetch get_stock_financials_screener(symbol='{SYM}', section='cash_flow', live_refresh=True) and summarize CFO & capex." },
      { title: "Screener.in: Working Capital Ratios", desc: "Debtor days, inventory days, cash conversion & ROCE for {SYM}", prompt: "Fetch get_stock_financials_screener(symbol='{SYM}', section='ratios', live_refresh=True) and summarize efficiency ratios." },
      { slash: "/pdf", title: "Generate Dossier PDF (generate_stock_dossier_pdf)", desc: "Generate 6-page Institutional Dossier or 1-page Tear Sheet for {SYM}", prompt: "Run generate_stock_dossier_pdf(symbol='{SYM}', format='full') and return the file details." },
      { slash: "/quant_screener", title: "Quant Screener (run_quant_screener)", desc: "Hybrid / Bottom-Up / Top-Down + Value / Growth / Contra scan", prompt: "Run run_quant_screener(strategy='hybrid', style='all', limit=15) and group results by matched investment style." },
      { title: "Quant Screener: Bottom-Up Growth", desc: "High-growth quality stocks via bottom-up strategy", prompt: "Run run_quant_screener(strategy='bottom_up', style='growth', limit=15)." },
      { title: "Quant Screener: Hybrid Value", desc: "Undervalued quality compounders via hybrid value strategy", prompt: "Run run_quant_screener(strategy='hybrid', style='value', limit=15)." },
      { title: "Quant Screener: Top-Down Contra", desc: "Contrarian rebound setups via top-down strategy", prompt: "Run run_quant_screener(strategy='top_down', style='contra', limit=15)." },
      { slash: "/11_screener", title: "11-Screener Status (get_11_screener_status)", desc: "Stage 1-4, 30W MA slope, VCP, Pocket Pivot & CANSLIM for {SYM}", prompt: "Check get_11_screener_status for {SYM} and list all active/failed screeners and pivot/SL levels." },
      { slash: "/11_universe", title: "11-Screener Universe (run_11_quant_screener)", desc: "Multi-Confluence Leaderboard, VCP, Stage 2, HTF, 3WT, EP, PP", prompt: "Run run_11_quant_screener(screener='multi_confluence', limit=20) and show the top qualifying stocks." },
      { title: "11-Screener: Tight VCP Setups", desc: "Volatility Contraction Pattern setups ready for breakout", prompt: "Run run_11_quant_screener(screener='vcp', limit=20) and highlight tightest contractions." },
      { title: "11-Screener: Stage 2 Uptrends", desc: "Weinstein Stage 2 advancing leaders across NSE 500", prompt: "Run run_11_quant_screener(screener='stage2', limit=20)." },
      { title: "11-Screener: Pocket Pivots", desc: "Institutional volume pocket pivot breakouts", prompt: "Run run_11_quant_screener(screener='pocket_pivot', limit=20)." },
      { title: "11-Screener: High Tight Flag", desc: "Explosive momentum High Tight Flag candidates", prompt: "Run run_11_quant_screener(screener='high_tight_flag', limit=15)." },
      { title: "11-Screener: Three Weeks Tight (3WT)", desc: "Tight institutional consolidation 3-weeks-tight bases", prompt: "Run run_11_quant_screener(screener='three_weeks_tight', limit=15)." },
      { title: "11-Screener: Episodic Pivot (EP)", desc: "High-volume earnings/catalyst gap-up pivots", prompt: "Run run_11_quant_screener(screener='episodic_pivot', limit=15)." },
      { title: "11-Screener: RS Line New High", desc: "Stocks whose relative strength line vs Nifty hit a new high", prompt: "Run run_11_quant_screener(screener='rs_line_new_high', limit=20)." },
      { slash: "/rule_scan", title: "Fuzzy Rule Scan (run_rule_scan)", desc: "Fuzzy Logic rating & triggered rules for {SYM} or Strong Buy list", prompt: "Run run_rule_scan(symbol='{SYM}') and also show top 10 Strong Buy stocks from run_rule_scan(rating_class='Strong Buy', limit=10)." },
      { slash: "/nl_scan", title: "NL Rule Scanner (run_nl_rule_scanner)", desc: "Plain-English AI scan across Nifty 750+ (RSI, PE, Volume, 52W)", prompt: "Run run_nl_rule_scanner(prompt='Scan for mid-cap stocks with RSI below 35', limit=15)." },
      { title: "NL Scan: Large-Cap Near 52W Low", desc: "Find large-cap value stocks trading near 52-week lows", prompt: "Run run_nl_rule_scanner(prompt='Find large cap stocks near their 52-week low', limit=15)." },
      { title: "NL Scan: Debt-Free High ROE", desc: "Screen for quality debt-free stocks with strong ROE", prompt: "Run run_nl_rule_scanner(condition_type='COMBO_VALUE_REVERSAL', operator='<', value='35', universe='all', limit=15)." },
      { title: "NL Scan: High Dividend + Low P/E", desc: "Defensive income value stocks with dividend yield > 2%", prompt: "Run run_nl_rule_scanner(prompt='Scan for stocks with dividend yield above 2% and PE below 20', limit=15)." },
      { title: "NL Scan: High Volume + RSI Reversal", desc: "Stocks bouncing from oversold RSI on surging volume", prompt: "Run run_nl_rule_scanner(prompt='Find stocks with RSI below 40 and volume above 2x average', limit=15)." },
      { slash: "/custom_screens", title: "Custom Screens (get_saved_custom_screens)", desc: "List your saved Custom Screens Builder rules", prompt: "Show all saved screens from get_saved_custom_screens()." },
      { slash: "/external_screens", title: "Screener.in Screens (get_external_screener_screens)", desc: "List or preview your saved Screener.in screens", prompt: "Fetch my saved Screener.in screens using get_external_screener_screens()." },
      { slash: "/tech_scans", title: "Technical Scans (run_technical_scans)", desc: "52W High breakouts, Volume/Delivery shockers, Golden Cross", prompt: "Run run_technical_scans(limit_per_category=10) and summarize the strongest setups." },
      { slash: "/confluence", title: "Confluence Storyteller (get_confluence_story_and_setups)", desc: "Top multi-screener setups or memo for {SYM}", prompt: "Run get_confluence_story_and_setups(limit=5) and summarize the top 5 setups with pivot/SL/target." },
      { slash: "/fii_dii", title: "Smart Money FII/DII (get_smart_money_fii_dii)", desc: "NSE 500 QoQ FII, DII, Combined or Both buying radar", prompt: "Run get_smart_money_fii_dii(mode='fii', opportunity_filter='EARLY', limit=15) and list top early opportunities." },
      { title: "Smart Money: Both FII + DII Buying", desc: "Stocks where BOTH FIIs and DIIs increased stakes QoQ", prompt: "Run get_smart_money_fii_dii(mode='both', opportunity_filter='ALL', limit=20)." },
      { title: "Smart Money: DII Early Accumulation", desc: "Domestic institutional early accumulation leaders", prompt: "Run get_smart_money_fii_dii(mode='dii', opportunity_filter='EARLY', limit=15)." },
      { title: "Smart Money: Breakout Stage (FII/DII)", desc: "Institutional buying stocks already in breakout (+8% to +25%)", prompt: "Run get_smart_money_fii_dii(mode='combined', opportunity_filter='BREAKOUT', limit=15)." },
      { title: "Smart Money: Extended Warning", desc: "Overextended FII/DII stocks (>+25% or RSI > 72) to avoid chasing", prompt: "Run get_smart_money_fii_dii(mode='combined', opportunity_filter='EXTENDED', limit=15)." },
      { slash: "/divergence", title: "Index Divergence Radar (get_smart_money_and_divergence)", desc: "Relative divergence vs Nifty 50 + VCP/CANSLIM leaders", prompt: "Run get_smart_money_and_divergence(window=10, limit=15)." },
      { slash: "/vsa", title: "VSA & Delivery Audit (get_vsa_and_delivery_audit)", desc: "Volume Spread Analysis, Delivery Z-score, POC & bulk deals for {SYM}", prompt: "Run get_vsa_and_delivery_audit for {SYM} and summarize VSA pattern, POC, and delivery Z-score." },
      { slash: "/movers", title: "Market Movers (get_market_movers)", desc: "Today's top gainers, losers, indices & breadth", prompt: "Fetch today's market movers, indices, and breadth via get_market_movers()." },
      { slash: "/sector_radar", title: "Sector Radar (get_sector_radar)", desc: "Sector 1D/1M/3M/1Y rankings & leading constituent stocks", prompt: "Run get_sector_radar(limit_per_sector=5) and rank the strongest and weakest sectors." },
      { slash: "/ipo", title: "IPO Tracker (get_ipo_tracker)", desc: "Upcoming/bidding-open IPOs & 12-month post-listing tracker", prompt: "Run get_ipo_tracker(include_upcoming=True, limit=15) and highlight top GMP & buy-signal IPOs." },
      { slash: "/battleground", title: "Battleground v2 (compare_stocks_battleground)", desc: "Deep peer comparison (DCF, P/E bands, VSA, 5Y CAGR/DD) for {SYM}", prompt: "Run compare_stocks_battleground(symbols='{SYM}')." },
      { slash: "/events", title: "Events & Earnings (get_events_and_earnings)", desc: "30-day splits, dividends, buybacks & earnings calendar", prompt: "Run get_events_and_earnings(days=30) and summarize upcoming corporate actions & earnings." },
      { slash: "/catalysts", title: "Catalysts & News (get_stock_catalysts_and_news)", desc: "30-day material catalysts & sentiment score for {SYM}", prompt: "Run get_stock_catalysts_and_news for {SYM}." },
      { slash: "/returns", title: "Returns & Drawdown (get_returns_and_drawdown)", desc: "1Y RS vs Nifty 50, 5Y max drawdown & CAGR for {SYM}", prompt: "Run get_returns_and_drawdown(symbol='{SYM}', period='5y')." },
      { slash: "/trade_psych", title: "TradePsych (check_trade_psychology)", desc: "Pre-trade behavioral & FOMO sanity check for {SYM}", prompt: "Run check_trade_psychology(symbol='{SYM}', action='BUY', horizon='swing')." },
      { slash: "/portfolio", title: "Portfolio & Watchlist (get_portfolio_and_watchlist)", desc: "Holdings P&L summary and tracked watchlist items", prompt: "Run get_portfolio_and_watchlist() and summarize my portfolio P&L and watchlist." },
      { slash: "/health", title: "Portfolio Health Audit (audit_portfolio_health)", desc: "Weights, DCF MoS, Piotroski/Altman-Z & risk flags across holdings", prompt: "Run audit_portfolio_health() and highlight all risk flags and overvalued positions." },
      { slash: "/tax_swaps", title: "Tax & Fuzzy Swaps (get_portfolio_tax_and_swaps)", desc: "STCG/LTCG liability, tax-loss harvesting & rotation swaps", prompt: "Run get_portfolio_tax_and_swaps(include_transactions=False)." },
      { slash: "/alerts", title: "Alerts Summary (get_alerts_summary)", desc: "List all active and triggered price/technical alerts", prompt: "Run get_alerts_summary() and list active and triggered alerts." },
      { slash: "/add_watch", title: "Add to Watchlist (add_to_watchlist)", desc: "Add {SYM} to your ApexQuant Watchlist", prompt: "Add {SYM} to my ApexQuant watchlist using add_to_watchlist(symbol='{SYM}')." },
      { slash: "/rem_watch", title: "Remove from Watchlist (remove_from_watchlist)", desc: "Remove {SYM} from your ApexQuant Watchlist", prompt: "Remove {SYM} from my ApexQuant watchlist using remove_from_watchlist(symbol='{SYM}')." },
      { slash: "/add_alert", title: "Create Price Alert (create_price_alert)", desc: "Create a price/RSI/SMA alert for {SYM}", prompt: "Check current price of {SYM} via get_stock_profile_summary and create a price alert 5% below CMP using create_price_alert." },
      { slash: "/del_alert", title: "Delete Alert (delete_price_alert)", desc: "Delete an alert by its ID from SQLite", prompt: "List my alerts via get_alerts_summary() and ask me which alert_id to delete with delete_price_alert." },
      { slash: "/whatsapp", title: "WhatsApp Digest (trigger_whatsapp_digest)", desc: "Preview Screener Delta or Daily Wrap-up digest safely", prompt: "Preview today's screener WhatsApp digest using trigger_whatsapp_digest(digest_type='screener', preview_only=True)." },
      { slash: "/audit_log", title: "MCP Audit Log (get_mcp_audit_log)", desc: "Inspect recent MCP tool calls and write actions", prompt: "Show the last 20 entries from get_mcp_audit_log(limit=20)." },
      { slash: "/whatif_sim", title: "Portfolio What-If (simulate_portfolio_whatif)", desc: "Dry-run portfolio trades, rule trims, or market crash stress-tests", prompt: "Run simulate_portfolio_whatif(rule='cap_weight', max_weight_pct=10) and compare Before vs After." },
      { slash: "/create_watchdog", title: "Create Watchdog (create_smart_watchdog)", desc: "Create a multi-condition autonomous watchdog with WhatsApp alerts", prompt: "Create a watchdog via create_smart_watchdog(name='Watchlist Stage 2 Value', scope='WATCHLIST', conditions={'stage': 2, 'mos_pct_min': 15}, notify_whatsapp=True)." },
      { slash: "/manage_watchdogs", title: "Manage Watchdogs (manage_smart_watchdogs)", desc: "List, dry-run test, pause, resume, or delete saved watchdogs", prompt: "Run manage_smart_watchdogs(action='list') to inspect my active watchdogs." },
      { slash: "/filing", title: "Analyze Concall / PPT PDF (analyze_company_filing)", desc: "Read uploaded PDF, BSE/NSE PDF URL, or auto-fetch {SYM} concall", prompt: "Run analyze_company_filing(symbol='{SYM}', doc_type='concall') and summarize key numbers in ₹ Cr, capex, guidance & risks." },
      { slash: "/smc_chart", title: "SMC & Price Chart (get_smc_and_price_chart)", desc: "6M/1Y/3Y/5Y (1D/1W) Price Chart + LuxAlgo SMC, Breakouts, LRTC & Pitchfork", prompt: "Run get_smc_and_price_chart(symbol='{SYM}', period='1y', interval='1d') and summarize SMC, Breakouts & key levels." },
    ],
  };

  const DEFAULT_WELCOME = [
    {
      role: "assistant",
      text: "Welcome to **ApexQuant AI Copilot**. Ask any market-wide, portfolio, or stock-specific question — or pick a pre-defined workflow template above. Every answer is grounded in live calls to your 40 ApexQuant tools.",
      tools_used: [],
    },
  ];

  function loadSavedMessages() {
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      if (raw) {
        const parsed = JSON.parse(raw);
        if (Array.isArray(parsed) && parsed.length > 0) return parsed.slice(-12);
      }
    } catch (_e) {}
    return DEFAULT_WELCOME.slice();
  }

  function saveMessages(msgs) {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify((msgs || []).slice(-12)));
    } catch (_e) {}
  }

  const state = {
    activeCat: "morning",
    activeWatchdogSub: "all",
    activeSmcSub: "all",
    activeDcfSub: "all",
    thinkingMode: (function () {
      try {
        const v = localStorage.getItem("aq_cp_thinking_mode");
        return (v === "fast" || v === "auto" || v === "medium" || v === "expert" || v === "heavy") ? v : "fast";
      } catch (_e) { return "fast"; }
    })(),
    thinkingMenuOpen: null,
    liveStreamText: "",
    cardsCollapsed: false,
    pendingAttachment: null,
    uploadingAttachment: false,
    tplQuery: "",
    templatesCollapsed: false,
    drawerOpen: false,
    drawerPinned: false,
    drawerExpanded: false,
    spotlightOpen: false,
    spotlightHasTurn: false,
    loading: false,
    liveStatus: "Running ApexQuant tools...",
    liveSteps: [],
    threadId: `thr_${Date.now().toString(36)}`,
    threadsList: [],
    favoritesList: [],
    autoSwitchedFav: false,
    historyOpen: false,
    historyMenuId: null,
    renamingThreadId: null,
    renameDraft: "",
    mobileSheetOpen: false,
    mobileCtxOpen: false,
    mobileMoreOpen: false,
    showBriefingBanner: false,
    speakingIdx: null,
    activeSymbol: "",
    messages: loadSavedMessages(),
  };

  const THINKING_MODES = [
    { id: "fast", icon: "⚡", label: "Fast", sub: "Instant replies (~3–6s, budget 0)" },
    { id: "auto", icon: "✨", label: "Auto", sub: "Smart budget (0–2048t) by complexity" },
    { id: "medium", icon: "⚖️", label: "Medium", sub: "Flagship 4-Hydrogen medium (~10–20s)" },
    { id: "expert", icon: "🎯", label: "Expert", sub: "Deep reasoning (4096t) for debates" },
    { id: "heavy", icon: "🔥", label: "Heavy", sub: "Max depth (8192t + 4-Hydrogen high)" },
  ];

  function ensureThinkStyles() {
    if (typeof document === "undefined" || document.getElementById("aq-cp-think-css")) return;
    const st = document.createElement("style");
    st.id = "aq-cp-think-css";
    st.textContent = `
      .aq-cp-think-wrap{position:relative;display:inline-flex;align-items:center;flex-shrink:0;}
      .aq-cp-think-btn{display:inline-flex;align-items:center;gap:4px;padding:6px 10px;border-radius:999px;border:1px solid rgba(148,163,184,0.28);background:rgba(15,23,42,0.06);color:var(--text-primary,#e2e8f0);font-size:12px;font-weight:700;cursor:pointer;white-space:nowrap;transition:all .15s;}
      .aq-cp-think-btn:hover{border-color:#38bdf8;background:rgba(56,189,248,0.12);}
      .aq-cp-think-btn.mode-auto{border-color:rgba(56,189,248,0.45);color:#38bdf8;}
      .aq-cp-think-btn.mode-medium{border-color:rgba(16,185,129,0.5);color:#34d399;}
      .aq-cp-think-btn.mode-expert{border-color:rgba(168,85,247,0.5);color:#c084fc;}
      .aq-cp-think-btn.mode-heavy{border-color:rgba(249,115,22,0.55);color:#fb923c;}
      .aq-cp-think-menu{position:absolute;bottom:calc(100% + 8px);right:0;min-width:235px;background:#0f172a;border:1px solid rgba(148,163,184,0.25);border-radius:12px;padding:6px;box-shadow:0 12px 32px rgba(0,0,0,0.42);z-index:9999;display:flex;flex-direction:column;gap:3px;}
      .aq-cp-think-opt{display:flex;align-items:flex-start;justify-content:space-between;gap:8px;width:100%;text-align:left;padding:8px 10px;border-radius:8px;border:none;background:transparent;color:#f8fafc;cursor:pointer;}
      .aq-cp-think-opt:hover,.aq-cp-think-opt.active{background:rgba(56,189,248,0.14);}
      .aq-cp-think-opt-t{font-size:12.5px;font-weight:700;display:block;}
      .aq-cp-think-opt-s{font-size:11px;color:#94a3b8;display:block;margin-top:1px;}
      .aq-cp-think-badge{font-size:11px;padding:2px 8px;border-radius:999px;background:rgba(56,189,248,0.1);color:#38bdf8;border:1px solid rgba(56,189,248,0.25);margin-left:6px;}
      .aq-cp-mob-2row{position:relative;display:flex;flex-direction:column;gap:7px;margin:6px 10px 10px;padding:9px 10px 8px;border-radius:18px;border:1px solid rgba(148,163,184,0.24);background:rgba(15,23,42,0.72);}
      .aq-cp-mob-2row .aq-cp-mob-input{width:100%;min-height:24px;max-height:96px;border:none!important;background:transparent!important;padding:2px 4px!important;font-size:14px;outline:none;resize:none;}
      .aq-cp-mob-2row-bar{display:flex;align-items:center;justify-content:space-between;gap:6px;}
      .aq-cp-mob-2row-grp{display:flex;align-items:center;gap:6px;}
      .aq-cp-history-item{position:relative;}
      .aq-cp-history-item.pinned{border-left:2px solid #38bdf8;padding-left:6px;}
      .aq-cp-history-more-btn{background:transparent;border:none;color:#94a3b8;cursor:pointer;font-size:15px;line-height:1;min-width:30px;min-height:30px;display:inline-flex;align-items:center;justify-content:center;border-radius:6px;flex-shrink:0;}
      .aq-cp-history-more-btn:hover{background:rgba(148,163,184,0.16);color:#f8fafc;}
      .aq-cp-thread-actions-menu{position:absolute;right:8px;top:calc(100% - 2px);min-width:142px;background:#0f172a;border:1px solid rgba(56,189,248,0.35);border-radius:10px;padding:4px;box-shadow:0 12px 28px rgba(0,0,0,0.5);z-index:10005;display:flex;flex-direction:column;gap:2px;}
      .aq-cp-thread-action-btn{display:flex;align-items:center;gap:8px;width:100%;text-align:left;padding:7px 10px;border:none;border-radius:7px;background:transparent;color:#e2e8f0;font-size:12px;font-weight:600;cursor:pointer;}
      .aq-cp-thread-action-btn:hover{background:rgba(56,189,248,0.14);}
      .aq-cp-thread-action-btn.danger:hover{background:rgba(239,68,68,0.16);color:#f87171;}
      .aq-cp-history-rename-row{display:flex;align-items:center;gap:4px;width:100%;}
      .aq-cp-history-rename-input{flex:1;min-width:0;padding:4px 7px;border-radius:6px;border:1px solid #38bdf8;background:#020617;color:#f8fafc;font-size:12px;outline:none;}
      .aq-cp-history-rename-act{background:rgba(56,189,248,0.16);border:1px solid rgba(56,189,248,0.35);color:#38bdf8;border-radius:6px;padding:4px 7px;font-size:11px;font-weight:700;cursor:pointer;}
      .aq-cp-history-rename-act.cancel{background:transparent;border-color:rgba(148,163,184,0.28);color:#94a3b8;}
      [data-theme="light"] .aq-cp-thread-actions-menu,[data-mode="light"] .aq-cp-thread-actions-menu{background:#ffffff;border-color:#cbd5e1;box-shadow:0 10px 24px rgba(15,23,42,0.15);}
      [data-theme="light"] .aq-cp-thread-action-btn,[data-mode="light"] .aq-cp-thread-action-btn{color:#0f172a;}
      [data-theme="light"] .aq-cp-history-rename-input,[data-mode="light"] .aq-cp-history-rename-input{background:#f8fafc;color:#0f172a;}
      .aq-cp-live-hdr{display:flex;align-items:center;gap:8px;font-size:12.5px;font-weight:700;color:#e2e8f0;}
      .aq-cp-live-dot{width:8px;height:8px;border-radius:999px;background:#38bdf8;box-shadow:0 0 0 0 rgba(56,189,248,0.65);animation:aqCpPulse 1.5s infinite;}
      @keyframes aqCpPulse{0%{box-shadow:0 0 0 0 rgba(56,189,248,0.65);}70%{box-shadow:0 0 0 7px rgba(56,189,248,0);}100%{box-shadow:0 0 0 0 rgba(56,189,248,0);}}
      .aq-cp-skel-wrap{margin-top:10px;display:flex;flex-direction:column;gap:7px;}
      .aq-cp-skel-line{height:10px;border-radius:6px;background:linear-gradient(90deg,rgba(148,163,184,0.14) 25%,rgba(56,189,248,0.22) 50%,rgba(148,163,184,0.14) 75%);background-size:200% 100%;animation:aqCpShimmer 1.4s infinite linear;}
      @keyframes aqCpShimmer{0%{background-position:200% 0;}100%{background-position:-200% 0;}}
      [data-theme="light"] .aq-cp-live-hdr,[data-mode="light"] .aq-cp-live-hdr{color:#0f172a;}
      .aq-cp-wd-strip{margin-top:10px;padding-top:8px;border-top:1px dashed rgba(148,163,184,0.2);}
      .aq-cp-wd-lbl{font-size:11px;font-weight:700;text-transform:uppercase;letter-spacing:0.04em;color:#94a3b8;margin-bottom:6px;}
      .aq-cp-wd-list{display:flex;flex-wrap:wrap;gap:6px;}
      .aq-cp-wd-pill{display:inline-flex;align-items:center;gap:5px;padding:6px 10px;border-radius:999px;border:1px solid rgba(56,189,248,0.35);background:rgba(56,189,248,0.08);color:#bae6fd;font-size:12px;font-weight:600;cursor:pointer;transition:all .15s;}
      .aq-cp-wd-pill:hover{background:rgba(56,189,248,0.18);border-color:#38bdf8;}
      .aq-cp-wd-pill.armed{border-color:rgba(16,185,129,0.55);background:rgba(16,185,129,0.14);color:#6ee7b7;}
      .aq-cp-wd-pill.armed:hover{background:rgba(239,68,68,0.14);border-color:rgba(239,68,68,0.45);color:#fca5a5;}
      [data-theme="light"] .aq-cp-wd-pill,[data-mode="light"] .aq-cp-wd-pill{color:#0369a1;background:rgba(14,165,233,0.08);}
      [data-theme="light"] .aq-cp-wd-pill.armed,[data-mode="light"] .aq-cp-wd-pill.armed{color:#047857;background:rgba(16,185,129,0.12);}
      .aq-cp-dcf-card{margin-top:12px;padding:12px;border-radius:12px;border:1px solid rgba(56,189,248,0.28);background:rgba(15,23,42,0.55);}
      .aq-cp-dcf-hdr{display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:8px;}
      .aq-cp-dcf-title{font-size:12px;font-weight:700;color:#38bdf8;}
      .aq-cp-dcf-reset{background:transparent;border:1px solid rgba(148,163,184,0.3);color:#94a3b8;border-radius:6px;padding:2px 8px;font-size:11px;cursor:pointer;}
      .aq-cp-dcf-reset:hover{border-color:#38bdf8;color:#e2e8f0;}
      .aq-cp-dcf-stats{display:flex;flex-wrap:wrap;gap:12px;align-items:baseline;margin-bottom:10px;}
      .aq-cp-dcf-fv{font-size:18px;font-weight:800;color:#f8fafc;}
      .aq-cp-dcf-mos{font-size:12px;font-weight:700;padding:2px 8px;border-radius:999px;}
      .aq-cp-dcf-mos.pos{background:rgba(16,185,129,0.16);color:#34d399;}
      .aq-cp-dcf-mos.neg{background:rgba(239,68,68,0.16);color:#f87171;}
      .aq-cp-dcf-cmp{font-size:11.5px;color:#94a3b8;}
      .aq-cp-dcf-sliders{display:flex;flex-direction:column;gap:8px;}
      .aq-cp-dcf-row{display:flex;flex-direction:column;gap:3px;}
      .aq-cp-dcf-lbl{display:flex;justify-content:space-between;font-size:11.5px;color:#cbd5e1;font-weight:600;}
      .aq-cp-dcf-range{width:100%;accent-color:#38bdf8;cursor:pointer;height:22px;touch-action:pan-y;}
      [data-theme="light"] .aq-cp-dcf-card,[data-mode="light"] .aq-cp-dcf-card{background:#f8fafc;border-color:#cbd5e1;}
      [data-theme="light"] .aq-cp-dcf-fv,[data-mode="light"] .aq-cp-dcf-fv{color:#0f172a;}
      [data-theme="light"] .aq-cp-dcf-lbl,[data-mode="light"] .aq-cp-dcf-lbl{color:#334155;}
      .aq-cp-ftbl-wrap{margin-top:12px;padding-top:10px;border-top:1px solid rgba(148,163,184,0.18);}
      .aq-cp-ftbl-hdr{display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:8px;flex-wrap:wrap;}
      .aq-cp-ftbl-title{font-size:11px;font-weight:800;text-transform:uppercase;letter-spacing:0.04em;color:#e2e8f0;}
      .aq-cp-ftbl-sub{display:block;font-size:10px;font-weight:500;color:#94a3b8;text-transform:none;letter-spacing:0;margin-top:1px;}
      .aq-cp-ftbl-seg{display:inline-flex;background:rgba(15,23,42,0.65);border:1px solid rgba(148,163,184,0.28);border-radius:8px;padding:2px;gap:2px;}
      .aq-cp-ftbl-hbtn{border:none;border-radius:6px;padding:4px 10px;font-size:10.5px;font-weight:800;cursor:pointer;background:transparent;color:#94a3b8;transition:background .15s,color .15s;min-width:44px;line-height:1.2;}
      .aq-cp-ftbl-hbtn.active{background:#38bdf8;color:#0f172a;}
      .aq-cp-ftbl-scroll{overflow-x:auto;-webkit-overflow-scrolling:touch;border:1px solid rgba(148,163,184,0.18);border-radius:10px;background:rgba(15,23,42,0.42);}
      .aq-cp-ftbl{width:100%;border-collapse:collapse;font-size:11px;min-width:360px;}
      .aq-cp-ftbl th,.aq-cp-ftbl td{padding:7px 8px;border-bottom:1px solid rgba(148,163,184,0.12);white-space:nowrap;font-variant-numeric:tabular-nums;}
      .aq-cp-ftbl thead th{background:rgba(15,23,42,0.88);font-size:10.5px;font-weight:800;text-align:right;letter-spacing:0.02em;}
      .aq-cp-ftbl .aq-mcol{position:sticky;left:0;z-index:2;text-align:left;font-weight:600;color:#cbd5e1;background:#0f172a;min-width:128px;max-width:152px;white-space:normal;line-height:1.25;border-right:1px solid rgba(148,163,184,0.14);}
      .aq-cp-ftbl thead th.aq-mcol{z-index:3;color:#94a3b8;font-size:10px;text-transform:uppercase;letter-spacing:0.04em;}
      .aq-cp-ftbl td{text-align:right;color:#e2e8f0;}
      .aq-cp-ftbl td.aq-base-col,.aq-cp-ftbl th.aq-base-col{background:rgba(56,189,248,0.08);}
      .aq-cp-ftbl thead th.aq-base-col{background:rgba(14,116,144,0.22);}
      .aq-cp-ftbl tr.aq-grp-sep td,.aq-cp-ftbl tr.aq-grp-sep th{border-top:1px solid rgba(148,163,184,0.28);}
      .aq-cp-ftbl tr.aq-iv-row td{font-size:11.5px;font-weight:800;}
      .aq-cp-ftbl tr.aq-hurdle-row td{background:rgba(245,158,11,0.08);border-bottom:none;}
      .aq-cp-ftbl tr.aq-hurdle-row td.aq-mcol{background:#1c1917;color:#fbbf24;font-weight:700;}
      .aq-cp-ftbl-pill{display:inline-block;padding:2px 6px;border-radius:999px;font-size:10.5px;font-weight:800;}
      .aq-cp-ftbl-pill.pos{background:rgba(16,185,129,0.16);color:#34d399;}
      .aq-cp-ftbl-pill.neg{background:rgba(239,68,68,0.16);color:#f87171;}
      [data-theme="light"] .aq-cp-ftbl-title,[data-mode="light"] .aq-cp-ftbl-title{color:#0f172a;}
      [data-theme="light"] .aq-cp-ftbl-sub,[data-mode="light"] .aq-cp-ftbl-sub{color:#64748b;}
      [data-theme="light"] .aq-cp-ftbl-seg,[data-mode="light"] .aq-cp-ftbl-seg{background:#e2e8f0;border-color:#cbd5e1;}
      [data-theme="light"] .aq-cp-ftbl-hbtn,[data-mode="light"] .aq-cp-ftbl-hbtn{color:#475569;}
      [data-theme="light"] .aq-cp-ftbl-hbtn.active,[data-mode="light"] .aq-cp-ftbl-hbtn.active{background:#0284c7;color:#fff;}
      [data-theme="light"] .aq-cp-ftbl-scroll,[data-mode="light"] .aq-cp-ftbl-scroll{background:#ffffff;border-color:#cbd5e1;}
      [data-theme="light"] .aq-cp-ftbl thead th,[data-mode="light"] .aq-cp-ftbl thead th{background:#f1f5f9;}
      [data-theme="light"] .aq-cp-ftbl .aq-mcol,[data-mode="light"] .aq-cp-ftbl .aq-mcol{background:#ffffff;color:#334155;border-right-color:#e2e8f0;}
      [data-theme="light"] .aq-cp-ftbl thead th.aq-mcol,[data-mode="light"] .aq-cp-ftbl thead th.aq-mcol{background:#f1f5f9;color:#64748b;}
      [data-theme="light"] .aq-cp-ftbl td,[data-mode="light"] .aq-cp-ftbl td{color:#0f172a;border-bottom-color:#e2e8f0;}
      [data-theme="light"] .aq-cp-ftbl td.aq-base-col,[data-mode="light"] .aq-cp-ftbl td.aq-base-col{background:rgba(14,165,233,0.08);}
      [data-theme="light"] .aq-cp-ftbl thead th.aq-base-col,[data-mode="light"] .aq-cp-ftbl thead th.aq-base-col{background:rgba(14,165,233,0.14);}
      [data-theme="light"] .aq-cp-ftbl tr.aq-hurdle-row td,[data-mode="light"] .aq-cp-ftbl tr.aq-hurdle-row td{background:rgba(245,158,11,0.1);}
      [data-theme="light"] .aq-cp-ftbl tr.aq-hurdle-row td.aq-mcol,[data-mode="light"] .aq-cp-ftbl tr.aq-hurdle-row td.aq-mcol{background:#fef3c7;color:#b45309;}
      .aq-cp-tpl-card{position:relative;}
      .aq-cp-tpl-acts{position:absolute;top:6px;right:6px;display:inline-flex;gap:3px;}
      .aq-cp-tpl-act{background:rgba(15,23,42,0.55);border:1px solid rgba(148,163,184,0.28);color:#94a3b8;border-radius:6px;padding:1px 6px;font-size:11px;cursor:pointer;line-height:1.4;}
      .aq-cp-tpl-act:hover{border-color:#38bdf8;color:#f8fafc;}
      .aq-cp-tpl-act.fav{color:#fbbf24;border-color:rgba(251,191,36,0.55);background:rgba(251,191,36,0.14);}
      .aq-cp-user-fav-btn{background:transparent;border:none;color:#64748b;cursor:pointer;font-size:13px;padding:2px 5px;border-radius:6px;align-self:center;opacity:0.75;transition:all .15s;}
      .aq-cp-user-fav-btn:hover,.aq-cp-user-fav-btn.fav{color:#fbbf24;opacity:1;}
      @media (max-width:768px){
        .aq-cp-table-wrap{position:relative;overflow-x:auto;-webkit-overflow-scrolling:touch;}
        .aq-cp-table-wrap th:first-child,.aq-cp-table-wrap td:first-child{position:sticky;left:0;z-index:2;background:#0f172a;box-shadow:2px 0 6px rgba(0,0,0,0.28);}
        .aq-cp-table-wrap th:first-child{z-index:3;}
      }
    `;
    document.head.appendChild(st);
  }

  function buildThinkingSelectorHtml(prefix, compact) {
    ensureThinkStyles();
    const cur = THINKING_MODES.find((m) => m.id === state.thinkingMode) || THINKING_MODES[0];
    const isOpen = state.thinkingMenuOpen === prefix;
    const menuHtml = isOpen
      ? `<div class="aq-cp-think-menu" onclick="event.stopPropagation()">${THINKING_MODES.map((m) => `
          <button type="button" class="aq-cp-think-opt ${m.id === cur.id ? "active" : ""}" onclick="window.aqCopilotSelectThinkMode('${m.id}')">
            <span>
              <span class="aq-cp-think-opt-t">${m.icon} ${escHtml(m.label)}</span>
              <span class="aq-cp-think-opt-s">${escHtml(m.sub)}</span>
            </span>
            <span>${m.id === cur.id ? "✓" : ""}</span>
          </button>`).join("")}</div>`
      : "";
    const btnLabel = compact ? `${cur.icon}` : `${cur.icon} ${escHtml(cur.label)} ▾`;
    return `<div class="aq-cp-think-wrap" onclick="event.stopPropagation()">${menuHtml}<button type="button" class="aq-cp-think-btn mode-${escHtml(cur.id)}" onclick="window.aqCopilotToggleThinkMenu('${prefix}')" title="Thinking Mode: ${escHtml(cur.label)} — ${escHtml(cur.sub)}">${btnLabel}</button></div>`;
  }

  window.aqCopilotToggleThinkMenu = function (prefix) {
    state.thinkingMenuOpen = state.thinkingMenuOpen === prefix ? null : prefix;
    if (prefix === "spot") renderSpotlight();
    else renderAll();
  };

  window.aqCopilotSelectThinkMode = function (modeId) {
    if (modeId === "fast" || modeId === "auto" || modeId === "medium" || modeId === "expert" || modeId === "heavy") {
      state.thinkingMode = modeId;
      try { localStorage.setItem("aq_cp_thinking_mode", modeId); } catch (_e) {}
    }
    state.thinkingMenuOpen = null;
    if (state.spotlightOpen) renderSpotlight();
    renderAll();
  };

  function isMobileView() {
    return typeof window !== "undefined" && window.innerWidth <= 768;
  }

  function todayIstStr() {
    try {
      const now = new Date();
      const istMs = now.getTime() + 5.5 * 3600 * 1000;
      return new Date(istMs).toISOString().slice(0, 10);
    } catch (_e) {
      return new Date().toISOString().slice(0, 10);
    }
  }

  function refreshBriefingBadge() {
    const today = todayIstStr();
    let seen = "";
    try { seen = localStorage.getItem("aq_cp_briefing_seen_date") || ""; } catch (_e) {}
    const unread = seen !== today;
    state.showBriefingBanner = unread;
    const badge = document.getElementById("aq-cp-fab-badge");
    if (badge) badge.style.display = unread ? "inline-flex" : "none";
  }

  function markBriefingSeen() {
    try { localStorage.setItem("aq_cp_briefing_seen_date", todayIstStr()); } catch (_e) {}
    state.showBriefingBanner = false;
    const badge = document.getElementById("aq-cp-fab-badge");
    if (badge) badge.style.display = "none";
  }

  // Auto-hide mobile Ask AI FAB while scrolling down so card buttons underneath stay clickable
  (function initMobileFabScrollHide() {
    let lastY = window.scrollY || 0;
    window.addEventListener("scroll", () => {
      if (window.innerWidth > 768) return;
      const fab = document.getElementById("aq-copilot-fab");
      if (!fab) return;
      const curY = window.scrollY || 0;
      if (curY > lastY + 12 && curY > 80) {
        fab.classList.add("aq-cp-fab--hidden");
      } else if (curY < lastY - 8 || curY <= 40) {
        fab.classList.remove("aq-cp-fab--hidden");
      }
      lastY = curY;
    }, { passive: true });
  })();

  function stripPartialFollowups(txt) {
    return String(txt || "").replace(/<!--(?:FOLLOWUPS[\s\S]*)?$/i, "").trim();
  }

  function buildLiveTickerHtml() {
    const stepsHtml = (state.liveSteps || [])
      .map((s) => {
        const argTag = (s.args && (s.args.symbol || s.args.symbols || s.args.screener || s.args.mode)) || "";
        const lbl = argTag ? `${s.tool} (${String(argTag).slice(0, 16)})` : s.tool;
        if (s.status === "running") {
          return `<span class="aq-cp-live-step">⚙️ ${escHtml(lbl)}...</span>`;
        }
        return `<span class="aq-cp-live-step ${s.ok ? "ok" : "err"}">${s.ok ? "✓" : "✕"} ${escHtml(lbl)}</span>`;
      })
      .join("");
    const statusText = state.liveStatus || "Running ApexQuant tools...";
    const isSynth = /synthesiz/i.test(statusText);
    const streamClean = stripPartialFollowups(state.liveStreamText);
    const streamHtml = streamClean
      ? `<div class="aq-cp-md aq-cp-live-stream-md" style="margin-top:8px;">${renderMarkdown(streamClean)}</div>`
      : (isSynth || !stepsHtml
          ? `<div class="aq-cp-skel-wrap" aria-hidden="true">
               <div class="aq-cp-skel-line" style="width:92%;"></div>
               <div class="aq-cp-skel-line" style="width:78%;"></div>
               <div class="aq-cp-skel-line" style="width:56%;"></div>
             </div>`
          : "");
    return `<div class="aq-cp-msg-row assistant">
      <div class="aq-cp-bubble assistant loading">
        <div class="aq-cp-live-hdr"><span class="aq-cp-live-dot"></span><span>${escHtml(statusText)}</span></div>
        ${stepsHtml ? `<div class="aq-cp-live-steps">${stepsHtml}</div>` : ""}
        ${streamHtml}
      </div>
    </div>`;
  }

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

  const NON_TICKER_ACRONYMS = new Set([
    "EPS", "ROE", "ROCE", "ROIC", "ROA", "PAT", "CFO", "OCF", "FCF", "OPM", "EBITDA", "EBIT",
    "CAGR", "RSI", "ADX", "MACD", "SMA", "EMA", "DMA", "VCP", "VSA", "POC", "HVN", "LVN",
    "FII", "DII", "GMP", "IPO", "NSE", "BSE", "SEBI", "INR", "USD", "PE", "PB", "PEG", "EV",
    "SL", "TP", "T1", "T2", "T3", "TTM", "YOY", "QOQ", "BPS", "DCF", "MOS", "STCG", "LTCG",
    "NAV", "AUM", "WACC", "NPA", "NIM", "CASA", "HTF", "EP", "PP", "RS", "FY", "HY", "CMP",
    "BUY", "SELL", "HOLD", "WAIT", "OK", "NA", "PDF", "AI", "MCP", "API", "JSON", "SQL",
  ]);

  function cleanLatex(str) {
    let s = String(str || "")
      .replace(/\bR_f\b/g, "Rf")
      .replace(/\bK_e\b/g, "Ke")
      .replace(/\bK_d\b/g, "Kd");
    if (!/[\$\\]/.test(s)) return s;
    s = s
      .replace(/\\left([(\[|.])|\\right([)\]|.])/g, (_, o, c) => o || c || "")
      .replace(/\\beta\b/g, "β")
      .replace(/\\alpha\b/g, "α")
      .replace(/\\sigma\b/g, "σ")
      .replace(/\\Delta\b/g, "Δ")
      .replace(/\\rightarrow\b|\\to\b/g, "→")
      .replace(/\\leftarrow\b/g, "←")
      .replace(/\\times\b/g, "×")
      .replace(/\\div\b/g, "÷")
      .replace(/\\approx\b/g, "≈")
      .replace(/\\geq?\b/g, "≥")
      .replace(/\\leq?\b/g, "≤")
      .replace(/\\q?quad\b/g, "  ")
      .replace(/\\frac\{([^{}]+)\}\{([^{}]+)\}/g, "$1/$2")
      .replace(/\\%/g, "%");
    // Unwrap nested \text{...}, \mathbf{...}, etc. from innermost outward
    for (let i = 0; i < 3; i++) {
      s = s.replace(/\\(?:text|mathbf|mathrm|textbf|mathit|textit)\{([^{}]*)\}/g, "$1");
    }
    s = s
      .replace(/\\\[([\s\S]*?)\\\]/g, "$1")
      .replace(/\\\(([\s\S]*?)\\\)/g, "$1")
      .replace(/\$\$([\s\S]*?)\$\$/g, "$1")
      .replace(/\$([^$\n]{1,160}?)\$/g, "$1");
    return s;
  }

  function stitchWrappedTableLines(rawLines) {
    const out = [];
    let tableCols = 0;
    const countCells = (s) => s.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").length;
    const isSep = (s) => /^\|?[\s:|-]+\|[\s:|-]*$/.test(s.trim());
    for (let i = 0; i < rawLines.length; i++) {
      const curTrim = rawLines[i].trim();
      if (!curTrim) {
        tableCols = 0;
        out.push(rawLines[i]);
        continue;
      }
      if (i + 1 < rawLines.length && curTrim.startsWith("|") && isSep(rawLines[i + 1])) {
        tableCols = countCells(curTrim);
        out.push(rawLines[i]);
        continue;
      }
      if (tableCols > 1 && curTrim.startsWith("|") && !isSep(curTrim)) {
        let merged = curTrim;
        while (
          countCells(merged) < tableCols &&
          i + 1 < rawLines.length &&
          rawLines[i + 1].trim() &&
          rawLines[i + 1].trim().includes("|") &&
          !/^(?:#{1,6}\s|[-*•]\s|\d+\.\s|```)/.test(rawLines[i + 1].trim())
        ) {
          i += 1;
          const nxt = rawLines[i].trim();
          const joiner = merged.endsWith("|") || nxt.startsWith("|") ? " " : " | ";
          merged = `${merged}${joiner}${nxt}`;
        }
        out.push(merged);
        continue;
      }
      if (!curTrim.startsWith("|")) tableCols = 0;
      out.push(rawLines[i]);
    }
    return out;
  }

  function renderMarkdown(md) {
    const lines = stitchWrappedTableLines(cleanLatex(md).split(/\r?\n/));
    let html = "";
    let listTag = "";
    let inTable = false;
    let inCode = false;
    let codeLines = [];

    const closeList = () => {
      if (listTag) {
        html += `</${listTag}>`;
        listTag = "";
      }
    };

    const fmtInline = (s) =>
      escHtml(s)
        .replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, '<a href="$2" target="_blank" rel="noopener noreferrer" class="aq-cp-link">$1</a>')
        .replace(/`([^`]+)`/g, (_, code) => {
          const cleanSym = code.trim().replace(/\.(NS|BO)$/i, "");
          if (/^[A-Z0-9&-]{2,14}(\.(NS|BO))?$/.test(code.trim()) && !NON_TICKER_ACRONYMS.has(cleanSym)) {
            return `<button type="button" class="aq-cp-ticker-chip" onclick="window.aqCopilotOpenTickerMenu('${escHtml(cleanSym)}', event)" title="Actions for ${escHtml(cleanSym)}">${escHtml(code)}</button>`;
          }
          return `<code class="aq-cp-code">${escHtml(code)}</code>`;
        })
        .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
        .replace(/\*([^*]+)\*/g, "<em>$1</em>");

    for (let i = 0; i < lines.length; i++) {
      const raw = lines[i];
      const line = raw.trim();

      if (line.startsWith("```")) {
        closeList();
        if (inTable) { html += "</tbody></table></div>"; inTable = false; }
        if (!inCode) {
          inCode = true;
          codeLines = [];
        } else {
          html += `<pre class="aq-cp-code-block"><code>${escHtml(codeLines.join("\n"))}</code></pre>`;
          inCode = false;
          codeLines = [];
        }
        continue;
      }
      if (inCode) {
        codeLines.push(raw);
        continue;
      }

      if (line.startsWith("|") && line.endsWith("|")) {
        const cells = line
          .slice(1, -1)
          .replace(/\\\|/g, "\u0000")
          .split("|")
          .map((c) => c.replace(/\u0000/g, "|").trim());
        if (cells.every((c) => /^[:\- ]+$/.test(c))) continue;
        if (!inTable) {
          closeList();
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
        closeList();
        continue;
      }

      if (/^#{1,6}\s+/.test(line)) {
        closeList();
        const lvl = Math.min(4, line.match(/^#+/)[0].length);
        const txt = line.replace(/^#+\s+/, "");
        html += `<h${lvl} class="aq-cp-h aq-cp-h${lvl}">${fmtInline(txt)}</h${lvl}>`;
      } else if (line.startsWith("> ")) {
        closeList();
        html += `<blockquote class="aq-cp-quote">${fmtInline(line.slice(2))}</blockquote>`;
      } else if (/^[-*•]\s+/.test(line)) {
        if (listTag !== "ul") { closeList(); html += '<ul class="aq-cp-ul">'; listTag = "ul"; }
        html += `<li>${fmtInline(line.replace(/^[-*•]\s+/, ""))}</li>`;
      } else if (/^\d+\.\s+/.test(line)) {
        if (listTag !== "ol") { closeList(); html += '<ol class="aq-cp-ol">'; listTag = "ol"; }
        html += `<li>${fmtInline(line.replace(/^\d+\.\s+/, ""))}</li>`;
      } else if (line === "---") {
        closeList();
        html += '<hr class="aq-cp-hr">';
      } else {
        closeList();
        html += `<p class="aq-cp-p">${fmtInline(line)}</p>`;
      }
    }
    if (inCode) html += `<pre class="aq-cp-code-block"><code>${escHtml(codeLines.join("\n"))}</code></pre>`;
    if (inTable) html += "</tbody></table></div>";
    closeList();
    return html || `<p class="aq-cp-p">${fmtInline(md)}</p>`;
  }

  function syncActiveSymbolFromApp() {
    const appSym = (window.currentActiveSymbol || "").trim().toUpperCase().replace(/\.(NS|BO)$/i, "");
    if (appSym && !state.activeSymbol) {
      state.activeSymbol = appSym;
    }
  }

  function resolveTemplateSymbol() {
    if (state.activeSymbol) return state.activeSymbol;
    for (let i = state.messages.length - 1; i >= 0; i--) {
      const m = state.messages[i];
      if (Array.isArray(m.tools_used)) {
        for (let j = m.tools_used.length - 1; j >= 0; j--) {
          const t = m.tools_used[j];
          const raw = (t && t.args && t.args.symbol) || (t && t.data && typeof t.data === "object" && t.data.symbol) || "";
          const s = String(raw).trim().toUpperCase().replace(/\.(NS|BO)$/i, "");
          if (s && /^[A-Z0-9&-]{2,14}$/.test(s)) return s;
        }
      }
    }
    return "<STOCK>";
  }

  function _fillPromptAndSelectPlaceholder(el, promptText) {
    if (!el) return;
    el.value = promptText;
    el.focus();
    const phIdx = promptText.indexOf("<STOCK>");
    if (phIdx !== -1 && typeof el.setSelectionRange === "function") {
      try {
        el.setSelectionRange(phIdx, phIdx + 7);
      } catch (_e) {}
    }
  }

  function buildTemplatesHtml(prefix) {
    const sym = resolveTemplateSymbol();
    const q = (state.tplQuery || "").trim().toLowerCase();
    const favSet = new Set((state.favoritesList || []).map((f) => String(f.prompt || "").trim()));
    const catsHtml = CATEGORIES.map(
      (c) => {
        const isActive = c.id === state.activeCat && (!state.cardsCollapsed || !!q);
        const lbl = c.id === "favorites" ? `⭐ Favorites (${(state.favoritesList || []).length})` : c.label;
        return `<button type="button" class="aq-cp-cat-btn ${isActive ? "active" : ""}" onclick="window.aqCopilotSelectCat('${c.id}')">${escHtml(lbl)}</button>`;
      }
    ).join("");

    let list = state.activeCat === "favorites" ? (state.favoritesList || []) : (TEMPLATES[state.activeCat] || []);
    let subBarHtml = "";
    if (q) {
      list = [];
      Object.values(TEMPLATES).forEach((arr) => {
        arr.forEach((t) => {
          const hay = `${t.slash || ""} ${t.title} ${t.desc || ""} ${t.prompt}`.toLowerCase();
          if (hay.includes(q)) list.push(t);
        });
      });
    } else if (state.activeCat === "watchdogs") {
      const sub = state.activeWatchdogSub || "all";
      const subTabs = [
        { id: "all", lbl: `All (${list.length})` },
        { id: "portfolio", lbl: "Portfolio (26)" },
        { id: "watchlist", lbl: "Watchlist (30)" },
        { id: "value", lbl: "Value & GARP (20)" },
        { id: "smartmoney", lbl: "Smart Money (16)" },
        { id: "stock", lbl: `Stock ${sym} (14)` },
        { id: "manage", lbl: "Manage (2)" },
      ];
      subBarHtml = `<div class="aq-cp-subfilter-bar">${subTabs
        .map((st) => `<button type="button" class="aq-cp-subfilter-btn ${sub === st.id ? "active" : ""}" onclick="window.aqCopilotSelectWatchdogSub('${st.id}')">${escHtml(st.lbl)}</button>`)
        .join("")}</div>`;
      if (sub !== "all") {
        list = list.filter((t) => t.sub === sub);
      }
    } else if (state.activeCat === "dcf") {
      const sub = state.activeDcfSub || "all";
      const subTabs = [
        { id: "all", lbl: `All (${list.length})` },
        { id: "individual", lbl: "Individual (12)" },
        { id: "workflows", lbl: "Workflows (14)" },
      ];
      subBarHtml = `<div class="aq-cp-subfilter-bar">${subTabs
        .map((st) => `<button type="button" class="aq-cp-subfilter-btn ${sub === st.id ? "active" : ""}" onclick="window.aqCopilotSelectDcfSub('${st.id}')">${escHtml(st.lbl)}</button>`)
        .join("")}</div>`;
      if (sub !== "all") {
        list = list.filter((t) => t.sub === sub);
      }
    } else if (state.activeCat === "smc") {
      const sub = state.activeSmcSub || "all";
      const subTabs = [
        { id: "all", lbl: `All (${list.length})` },
        { id: "timeframes", lbl: "Timeframes (10)" },
        { id: "patterns", lbl: "SMC & Patterns (14)" },
        { id: "workflows", lbl: "Workflows (12)" },
      ];
      subBarHtml = `<div class="aq-cp-subfilter-bar">${subTabs
        .map((st) => `<button type="button" class="aq-cp-subfilter-btn ${sub === st.id ? "active" : ""}" onclick="window.aqCopilotSelectSmcSub('${st.id}')">${escHtml(st.lbl)}</button>`)
        .join("")}</div>`;
      if (sub !== "all") {
        list = list.filter((t) => t.sub === sub);
      }
    } else if (state.activeCat === "dcf") {
      const sub = state.activeDcfSub || "all";
      const subTabs = [
        { id: "all", lbl: `All (${list.length})` },
        { id: "individual", lbl: "Individual (12)" },
        { id: "workflows", lbl: "Workflows (14)" },
      ];
      subBarHtml = `<div class="aq-cp-subfilter-bar">${subTabs
        .map((st) => `<button type="button" class="aq-cp-subfilter-btn ${sub === st.id ? "active" : ""}" onclick="window.aqCopilotSelectDcfSub('${st.id}')">${escHtml(st.lbl)}</button>`)
        .join("")}</div>`;
      if (sub !== "all") {
        list = list.filter((t) => t.sub === sub);
      }
    }
    const cardsHtml = list.length
      ? list
          .map((t) => {
            const rawPrompt = String(t.prompt || "");
            const pText = rawPrompt.replace(/\{SYM\}/g, sym);
            const dText = (t.desc || pText).replace(/\{SYM\}/g, sym);
            const tTitle = String(t.title || rawPrompt.slice(0, 60)).replace(/\{SYM\}/g, sym);
            const isFav = state.activeCat === "favorites" || favSet.has(rawPrompt.trim());
            const favId = t.id ? escHtml(t.id) : "";
            return `<button type="button" class="aq-cp-tpl-card" style="padding-right:52px;" onclick="window.aqCopilotUseTemplate('${prefix}', this.dataset.prompt)" data-prompt="${escHtml(pText)}">
              <div class="aq-cp-tpl-acts">
                <span role="button" tabindex="0" class="aq-cp-tpl-act" title="Prefill in input to edit" onclick="event.stopPropagation(); window.aqCopilotPrefillTemplate('${prefix}', this.closest('.aq-cp-tpl-card').dataset.prompt)">✎</span>
                <span role="button" tabindex="0" class="aq-cp-tpl-act ${isFav ? "fav" : ""}" title="${isFav ? "Remove from Favorites" : "Pin to Favorites"}" onclick="event.stopPropagation(); window.aqCopilotToggleFavTemplate(this.dataset.title, this.dataset.rawprompt, '${favId}')" data-title="${escHtml(t.title || "")}" data-rawprompt="${escHtml(rawPrompt)}">${isFav ? "★" : "☆"}</span>
              </div>
              <div class="aq-cp-tpl-title">${escHtml(tTitle)}</div>
              <div class="aq-cp-tpl-sub">${escHtml(dText)}</div>
            </button>`;
          })
          .join("")
      : `<div style="font-size:12px; color:var(--text-secondary,#94a3b8); padding:8px;">${
          state.activeCat === "favorites" && !q
            ? "No pinned prompts yet. Tap ☆ on any template or ☆ next to any sent message!"
            : `No matching templates for "${escHtml(q)}".`
        }</div>`;
    const chipsHtml = `${subBarHtml}${cardsHtml}`;

    return { catsHtml, chipsHtml };
  }

  function extractKpiStrip(tools) {
    if (!Array.isArray(tools) || !tools.length) return [];
    const kpis = [];
    const seen = new Set();
    const pushKpi = (label, value, tone = "neutral") => {
      if (!label || value === undefined || value === null || value === "" || seen.has(label)) return;
      seen.add(label);
      kpis.push({ label, value: String(value), tone });
    };
    const fmtNum = (n, suffix = "", prefix = "") => {
      const num = Number(n);
      if (!Number.isFinite(num)) return "";
      return `${prefix}${num.toLocaleString("en-IN", { maximumFractionDigits: 2 })}${suffix}`;
    };

    for (const t of tools) {
      if (!t || !t.ok || !t.data || typeof t.data !== "object") continue;
      const d = t.data;
      const prof = d.profile || d.stock_profile || d;
      const dcf = d.reverse_dcf || d.dcf || d;
      const tech = d.technicals || d.technical_snapshot || d;

      const cmp = prof.cmp ?? prof.current_price ?? dcf.cmp ?? d.cmp;
      if (Number(cmp) > 0) pushKpi("CMP", fmtNum(cmp, "", "₹"));

      const iv = dcf.intrinsic_value ?? dcf.fair_value;
      if (Number(iv) > 0) pushKpi("DCF Value", fmtNum(iv, "", "₹"), "accent");

      const mos = dcf.margin_of_safety_pct ?? dcf.mos_pct ?? prof.margin_of_safety_pct;
      if (mos !== undefined && mos !== null && Number.isFinite(Number(mos))) {
        const mVal = Number(mos);
        pushKpi("MoS %", `${mVal > 0 ? "+" : ""}${mVal.toFixed(1)}%`, mVal >= 0 ? "pos" : "neg");
      }

      const pe = prof.pe_matrix?.current_pe ?? prof.pe_ratio ?? prof.pe;
      if (Number(pe) > 0) pushKpi("P/E", `${Number(pe).toFixed(1)}x`);

      const roce = prof.roce ?? prof.roce_pct;
      if (roce !== undefined && roce !== null && Number.isFinite(Number(roce))) {
        pushKpi("ROCE", `${Number(roce).toFixed(1)}%`, Number(roce) >= 15 ? "pos" : "neutral");
      }

      const rsi = tech.rsi_14 ?? tech.rsi;
      if (Number(rsi) > 0) {
        const rVal = Number(rsi);
        pushKpi("RSI (14)", rVal.toFixed(1), rVal >= 70 ? "neg" : rVal <= 35 ? "pos" : "neutral");
      }

      const stage = tech.stage ?? d.stage;
      if (stage) pushKpi("Stage", String(stage).replace(/\(.*\)/, "").trim());

      const portVal = d.total_current_value ?? d.portfolio_value ?? d.summary?.total_current_value;
      if (Number(portVal) > 0) pushKpi("Portfolio", fmtNum(portVal, "", "₹"));

      const pnlPct = d.total_pnl_pct ?? d.summary?.total_pnl_pct;
      if (pnlPct !== undefined && pnlPct !== null && Number.isFinite(Number(pnlPct))) {
        const pVal = Number(pnlPct);
        pushKpi("Total P&L", `${pVal > 0 ? "+" : ""}${pVal.toFixed(1)}%`, pVal >= 0 ? "pos" : "neg");
      }
    }
    return kpis.slice(0, 5);
  }

  function buildGroundednessHtml(m) {
    const g = m.groundedness;
    const tools = Array.isArray(m.tools_used) ? m.tools_used : [];
    if (!g && tools.length === 0) return "";
    if (!g) {
      const okCount = tools.filter((t) => t && t.ok).length;
      if (!okCount) return "";
      return `<div class="aq-cp-ground-badge ok">✓ Tool-Grounded · ${okCount} Live Engine${okCount > 1 ? "s" : ""}</div>`;
    }
    if (g.mode === "general") {
      return `<div class="aq-cp-ground-badge general">ℹ Concept / General Answer (No Live Engine Needed)</div>`;
    }
    if (g.mode === "grounded") {
      const claimsTxt = g.total_claims > 0 ? ` · ${g.verified_count}/${g.total_claims} Metrics Verified` : "";
      return `<div class="aq-cp-ground-badge ok">✓ ${g.score_pct}% Tool-Grounded · ${g.engines_count} Live Engine${g.engines_count > 1 ? "s" : ""}${claimsTxt}</div>`;
    }
    const unv = Array.isArray(g.unverified) && g.unverified.length
      ? ` <span class="aq-cp-ground-note">(Derived/Other: ${escHtml(g.unverified.join(", "))})</span>`
      : "";
    return `<div class="aq-cp-ground-badge partial">⚠ ${g.verified_count}/${g.total_claims} Metrics Directly Matched · ${g.engines_count} Engine${g.engines_count > 1 ? "s" : ""}${unv}</div>`;
  }

  function buildEvidenceHtml(tools) {
    if (!Array.isArray(tools) || !tools.length) return "";
    const cards = tools.map((t) => {
      const args = t.args || {};
      const tag = args.symbol || args.symbols || args.screener || args.mode || "";
      const title = tag ? `${t.tool} (${String(tag)})` : t.tool;
      const pairs = [];
      const flatten = (obj, prefix = "") => {
        if (!obj || typeof obj !== "object" || pairs.length >= 14) return;
        for (const [k, v] of Object.entries(obj)) {
          if (pairs.length >= 14) break;
          if (v === null || v === undefined || v === "") continue;
          const cleanKey = (prefix ? `${prefix}.${k}` : k).replace(/_/g, " ");
          if (typeof v === "number" || typeof v === "boolean" || (typeof v === "string" && v.length <= 42)) {
            pairs.push([cleanKey, String(v)]);
          } else if (typeof v === "object" && !Array.isArray(v)) {
            flatten(v, k);
          }
        }
      };
      flatten(t.data);
      const gridHtml = pairs.length
        ? `<div class="aq-cp-ev-grid">${pairs
            .map(([k, v]) => `<div class="aq-cp-ev-item"><span class="aq-cp-ev-k">${escHtml(k)}</span><span class="aq-cp-ev-v">${escHtml(v)}</span></div>`)
            .join("")}</div>`
        : `<div class="aq-cp-ev-empty">Structured list/text payload — inspect Raw JSON for full array.</div>`;
      return `<div class="aq-cp-ev-card"><div class="aq-cp-ev-head">${t.ok ? "✓" : "✕"} ${escHtml(title)}</div>${gridHtml}</div>`;
    });
    return cards.join("");
  }

  function buildMessagesHtml(prefix) {
    return state.messages
      .map((m, idx) => {
        if (m.role === "user") {
          const isFavUser = (state.favoritesList || []).some((f) => f.prompt === m.text || (state.activeSymbol && f.prompt === m.text.replace(new RegExp(`\\b${state.activeSymbol.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}\\b`, "gi"), "{SYM}")));
          return `<div class="aq-cp-msg-row user">
            <button type="button" class="aq-cp-user-fav-btn ${isFavUser ? "fav" : ""}" title="${isFavUser ? "Pinned to Favorites" : "Bookmark prompt to Favorites"}" onclick="window.aqCopilotBookmarkUserMsg(${idx})">${isFavUser ? "★" : "☆"}</button>
            <div class="aq-cp-bubble user">${escHtml(m.text)}</div>
          </div>`;
        }
        const tools = Array.isArray(m.tools_used) ? m.tools_used : [];
        const evId = `${prefix}-ev-${idx}`;
        const rawId = `${prefix}-raw-${idx}`;
        const groundHtml = buildGroundednessHtml(m);
        let toolsHtml = "";
        if (tools.length > 0 || groundHtml) {
          const pills = tools
            .map((t) => {
              const args = t.args || {};
              const tag = args.symbol || args.symbols || args.screener || args.mode || "";
              const label = tag ? `${t.tool} (${String(tag).slice(0, 18)})` : t.tool;
              return `<button type="button" class="aq-cp-tool-pill ${t.ok ? "ok" : "err"}" onclick="document.getElementById('${evId}').classList.toggle('open')" title="Tap to inspect live engine metrics">⚙️ ${escHtml(label)}</button>`;
            })
            .join("");
          const rawJson = tools.length ? escHtml(JSON.stringify(tools, null, 2)) : "";
          const evHtml = tools.length ? buildEvidenceHtml(tools) : "";
          const thinkBadgeHtml = m.thinking_label ? `<span class="aq-cp-think-badge">${escHtml(m.thinking_label)}</span>` : "";
          toolsHtml = `
            <div class="aq-cp-provenance">
              ${groundHtml}
              ${tools.length ? `<div class="aq-cp-provenance-pills"><span class="aq-cp-prov-lbl">Tools Used:</span>${pills}${thinkBadgeHtml}</div>` : ""}
              ${tools.length ? `<div id="${evId}" class="aq-cp-ev-drawer">${evHtml}</div>` : ""}
              ${tools.length ? `<pre id="${rawId}" class="aq-cp-raw-pre">${rawJson}</pre>` : ""}
            </div>`;
        }

        const kpis = extractKpiStrip(tools);
        const kpiHtml = kpis.length >= 2
          ? `<div class="aq-cp-kpi-strip">${kpis
              .map(
                (k) => `<div class="aq-cp-kpi-tile ${k.tone}"><span class="aq-cp-kpi-lbl">${escHtml(k.label)}</span><span class="aq-cp-kpi-val">${escHtml(k.value)}</span></div>`
              )
              .join("")}</div>`
          : "";

        const chartSpecs = extractChartSpecs(tools);
        const chartsHtml = chartSpecs.length
          ? `<div class="aq-cp-charts-grid">${chartSpecs
              .map(
                (spec, cIdx) => `
              <div class="aq-cp-chart-card">
                <div class="aq-cp-chart-title">${escHtml(spec.title)}</div>
                <div class="aq-cp-chart-box"><canvas id="${prefix}-chart-${idx}-${cIdx}"></canvas></div>
              </div>`
              )
              .join("")}</div>`
          : "";

        const isLatestAssistant = idx === state.messages.length - 1;
        const followups = isLatestAssistant && !state.loading && Array.isArray(m.followups) ? m.followups : [];
        const followupsHtml = followups.length > 0
          ? `<div class="aq-cp-followups">
              <div class="aq-cp-followups-lbl">💡 Suggested Follow-ups</div>
              <div class="aq-cp-followups-list">
                ${followups
                  .map((q, fIdx) => `<button type="button" class="aq-cp-followup-pill" onclick="window.aqCopilotClickFollowup(${idx}, ${fIdx})">${escHtml(q)}</button>`)
                  .join("")}
              </div>
            </div>`
          : "";

        const isSpeaking = state.speakingIdx === idx;
        const canRegen = idx > 0 && state.messages[idx - 1]?.role === "user";
        const evToggleBtn = tools.length > 0
          ? `<button type="button" class="aq-cp-act-btn" onclick="document.getElementById('${evId}').classList.toggle('open')">🔍 Evidence</button>`
          : "";
        const rawToggleBtn = tools.length > 0
          ? `<button type="button" class="aq-cp-act-btn" onclick="document.getElementById('${rawId}').classList.toggle('open')">{} Raw JSON</button>`
          : "";
        const regenBtn = canRegen
          ? `<button type="button" class="aq-cp-act-btn" onclick="window.aqCopilotRegenerate(${idx})">🔄 Regenerate</button>`
          : "";

        const actionBar = `
          <div class="aq-cp-action-bar">
            <button type="button" class="aq-cp-act-btn" id="${prefix}-copy-${idx}" onclick="window.aqCopilotCopyMsg(${idx}, '${prefix}-copy-${idx}')">📋 Copy</button>
            <button type="button" class="aq-cp-act-btn ${isSpeaking ? "active" : ""}" onclick="window.aqCopilotSpeakMsg(${idx}, '${prefix}')">${isSpeaking ? "⏹ Stop" : "🔊 Listen"}</button>
            <button type="button" class="aq-cp-act-btn" onclick="window.aqCopilotPrintMemo(${idx}, '${prefix}')">📄 PDF</button>
            ${regenBtn}
            ${evToggleBtn}
            ${rawToggleBtn}
          </div>`;

        const wdChips = !state.loading && Array.isArray(m.watchdog_chips) ? m.watchdog_chips : [];
        const watchdogHtml = wdChips.length > 0
          ? `<div class="aq-cp-wd-strip">
              <div class="aq-cp-wd-lbl">⚡ 1-Click Watchdogs</div>
              <div class="aq-cp-wd-list">
                ${wdChips
                  .map((c, cIdx) => {
                    const isBusy = !!c._busy;
                    const isArmed = !!c.armed_id;
                    const cleanLbl = String(c.label || "").replace(/^🔔\s*/, "");
                    const txt = isBusy
                      ? (isArmed ? "⏳ Disarming..." : "⏳ Arming...")
                      : (isArmed ? `✅ Armed · ${cleanLbl} (Tap to Disarm)` : c.label);
                    return `<button type="button" class="aq-cp-wd-pill ${isArmed ? "armed" : ""}" ${isBusy ? "disabled" : ""} onclick="window.aqCopilotToggleWatchdogChip(${idx}, ${cIdx})">${escHtml(txt)}</button>`;
                  })
                  .join("")}
              </div>
            </div>`
          : "";

        const dcfW = m.dcf_widget && Number(m.dcf_widget.shares_cr) > 0 ? m.dcf_widget : null;
        const dcfWidgetHtml = dcfW ? (() => {
          const gCur = dcfW._cur_growth !== undefined ? Number(dcfW._cur_growth) : Number(dcfW.growth_pct || 12);
          const wCur = dcfW._cur_wacc !== undefined ? Number(dcfW._cur_wacc) : Number(dcfW.wacc_pct || 11.5);
          const horizon = Number(dcfW._horizon) === 10 ? 10 : 5;
          const calc = computeLiveDcf(dcfW, gCur, wCur);
          const mosCls = calc.vsCmpPct >= 0 ? "pos" : "neg";
          const mosSign = calc.vsCmpPct >= 0 ? "+" : "";
          const mosTip = calc.mosPct >= 0
            ? `Margin of Safety: +${calc.mosPct.toFixed(1)}% (relative to Fair Value)`
            : `CMP is ${Math.abs(calc.mosPct).toFixed(1)}% above Fair Value`;
          const tblHtml = renderFcfScenarioTableHtml(dcfW, gCur, wCur, horizon);
          return `<div class="aq-cp-dcf-card">
            <div class="aq-cp-dcf-hdr">
              <span class="aq-cp-dcf-title">🎛️ Live What-If DCF · ${escHtml(dcfW.symbol || "")}</span>
              <button type="button" class="aq-cp-dcf-reset" onclick="window.aqCopilotResetDcf(${idx}, '${prefix}')">Reset</button>
            </div>
            <div class="aq-cp-dcf-stats">
              <span class="aq-cp-dcf-fv" id="${prefix}-dcf-fv-${idx}">₹${Math.round(calc.fairValue).toLocaleString("en-IN")}</span>
              <span class="aq-cp-dcf-mos ${mosCls}" id="${prefix}-dcf-mos-${idx}" title="${mosTip}">${mosSign}${calc.vsCmpPct.toFixed(1)}% vs CMP</span>
              ${dcfW.cmp ? `<span class="aq-cp-dcf-cmp">CMP ₹${Number(dcfW.cmp).toLocaleString("en-IN")} · Exit ${Number(dcfW.exit_mult).toFixed(1)}x ${escHtml(dcfW.exit_metric || "EV/EBITDA")}</span>` : ""}
              ${(() => {
                const tvPct = Number(dcfW.tv_share_of_ev_pct || 0) || (() => {
                  const pvf = Array.isArray(dcfW.pv_fcf_0) ? dcfW.pv_fcf_0.reduce((a, b) => a + Number(b || 0), 0) : 0;
                  const pvt = Number(dcfW.pv_tv_0 || 0);
                  return (pvf + pvt) > 0 ? (pvt / (pvf + pvt)) * 100 : 0;
                })();
                return tvPct > 0 ? `<span class="aq-cp-dcf-cmp" style="${tvPct >= 75 ? 'color:#fbbf24;font-weight:700;' : ''}" title="Share of Enterprise Value driven by Terminal Value">Terminal Value: ${tvPct.toFixed(0)}% of EV</span>` : "";
              })()}
            </div>
            <div class="aq-cp-dcf-sliders">
              <div class="aq-cp-dcf-row">
                <div class="aq-cp-dcf-lbl"><span id="${prefix}-dcf-glbl-${idx}">${horizon}Y Growth Rate</span><span id="${prefix}-dcf-gval-${idx}">${gCur.toFixed(1)}%</span></div>
                <input type="range" class="aq-cp-dcf-range" id="${prefix}-dcf-gr-${idx}" min="0" max="35" step="0.5" value="${gCur}" oninput="window.aqCopilotSlideDcf(${idx}, '${prefix}')" />
              </div>
              <div class="aq-cp-dcf-row">
                <div class="aq-cp-dcf-lbl"><span>Discount Rate (WACC)</span><span id="${prefix}-dcf-wval-${idx}">${wCur.toFixed(2)}%</span></div>
                <input type="range" class="aq-cp-dcf-range" id="${prefix}-dcf-wr-${idx}" min="7" max="18" step="0.25" value="${wCur}" oninput="window.aqCopilotSlideDcf(${idx}, '${prefix}')" />
              </div>
            </div>
            ${tblHtml ? `<div class="aq-cp-ftbl-wrap">
              <div class="aq-cp-ftbl-hdr">
                <div>
                  <span class="aq-cp-ftbl-title">Bear / Base / Bull FCF Comparison</span>
                  <span class="aq-cp-ftbl-sub" id="${prefix}-dcf-hsub-${idx}">${horizon}Y Gordon Growth TV (headline above uses Exit Multiple)</span>
                </div>
                <div class="aq-cp-ftbl-seg" role="group" aria-label="FCF Horizon">
                  <button type="button" class="aq-cp-ftbl-hbtn${horizon === 5 ? " active" : ""}" id="${prefix}-dcf-h5-${idx}" onclick="window.aqCopilotSetDcfHorizon(${idx}, '${prefix}', 5)">5Y</button>
                  <button type="button" class="aq-cp-ftbl-hbtn${horizon === 10 ? " active" : ""}" id="${prefix}-dcf-h10-${idx}" onclick="window.aqCopilotSetDcfHorizon(${idx}, '${prefix}', 10)">10Y</button>
                </div>
              </div>
              ${dcfW.is_lending_fin ? `<div style="margin-bottom:7px;padding:6px 9px;border-radius:7px;font-size:10.5px;font-weight:600;background:rgba(245,158,11,0.12);border:1px solid rgba(245,158,11,0.32);color:#fbbf24;">🏦 Lending stock — prefer P/B &amp; ROE alongside FCF DCF.</div>` : ""}
              <div class="aq-cp-ftbl-scroll" id="${prefix}-dcf-tbl-${idx}">${tblHtml}</div>
            </div>` : ""}
          </div>`;
        })() : "";

        const revDcfHtml = (m.rev_dcf_widget && Number(m.rev_dcf_widget.cmp) > 0 && Number(m.rev_dcf_widget.trailing_eps) > 0 && typeof window.aqBuildReverseDcfSandboxHtml === "function")
          ? `<div style="margin-top:10px;">${window.aqBuildReverseDcfSandboxHtml(m.rev_dcf_widget, `cp-${prefix}-${idx}`, { compact: true, showChart: true, showCaveat: true })}</div>`
          : "";

        return `<div class="aq-cp-msg-row assistant">
          <div class="aq-cp-bubble assistant">
            ${kpiHtml}
            <div class="aq-cp-md" id="${prefix}-md-${idx}">${renderMarkdown(m.text)}</div>
            ${dcfWidgetHtml}
            ${revDcfHtml}
            ${chartsHtml}
            ${toolsHtml}
            ${followupsHtml}
            ${watchdogHtml}
            ${actionBar}
          </div>
        </div>`;
      })
      .join("");
  }

  function renderMobileContainer(prefix, root) {
    const { catsHtml, chipsHtml } = buildTemplatesHtml(prefix);
    const msgsHtml = buildMessagesHtml(prefix);
    const sym = resolveTemplateSymbol();
    const inputEl = document.getElementById(`${prefix}-input`);
    const draftVal = inputEl ? inputEl.value : "";

    const isFreshWelcome = state.messages.length <= 1 && !state.loading;
    const bodyHtml = isFreshWelcome
      ? `<div class="aq-cp-mob-hero">
          <div class="aq-cp-mob-orb">🤖</div>
          <h3>ApexQuant AI Copilot</h3>
          <p>35 live quant engines, charts &amp; portfolio tools — zero hallucination.</p>
          <div class="aq-cp-mob-starters">
            <button type="button" class="aq-cp-mob-starter" onclick="window.aqCopilotRunBriefing()">☀️ Morning Pulse<span>Alerts, risk &amp; movers</span></button>
            <button type="button" class="aq-cp-mob-starter" onclick="window.aqCopilotSendText(&quot;Run get_smart_money_fii_dii(mode='fii', opportunity_filter='EARLY', limit=10).&quot;)">🏛️ FII Early Buys<span>Fresh smart money</span></button>
            <button type="button" class="aq-cp-mob-starter" onclick="window.aqCopilotSendText('Run Reverse DCF for ${escHtml(sym)} and summarize implied growth & 5Y targets.')">⚖️ ${escHtml(sym)} DCF<span>Implied 5Y growth</span></button>
            <button type="button" class="aq-cp-mob-starter" onclick="window.aqCopilotSendText('Run get_sector_radar(limit_per_sector=4) and highlight leading vs lagging sectors.')">🌊 Sector Radar<span>Leaders vs laggards</span></button>
          </div>
          <button type="button" class="aq-cp-mob-browse" onclick="window.aqCopilotToggleMobSheet(true)">📚 Browse 270+ Prompts &amp; /Slash</button>
        </div>`
      : `${msgsHtml}${state.loading ? buildLiveTickerHtml() : ""}`;

  function renderHistoryMenuHtml(prefix, extraStyle) {
    if (!state.historyOpen) return "";
    const styleAttr = extraStyle ? ` style="${extraStyle}"` : "";
    const rowsHtml = state.threadsList.length
      ? state.threadsList
          .map((t) => {
            const tid = escHtml(t.id);
            const isPinned = Number(t.is_pinned) === 1;
            const isRenaming = state.renamingThreadId === t.id;
            const menuOpen = state.historyMenuId === t.id;
            const inputId = `${prefix}-rename-${t.id}`;
            if (isRenaming) {
              return `<div class="aq-cp-history-item ${t.id === state.threadId ? "active" : ""} ${isPinned ? "pinned" : ""}" onclick="event.stopPropagation()">
                <div class="aq-cp-history-rename-row">
                  <input type="text" class="aq-cp-history-rename-input" id="${escHtml(inputId)}" value="${escHtml(state.renameDraft)}" maxlength="80" oninput="window.aqCopilotRenameDraftInput(this.value)" onkeydown="if(event.key==='Enter'){event.preventDefault();window.aqCopilotCommitRename('${tid}','${escHtml(inputId)}');}else if(event.key==='Escape'){event.preventDefault();window.aqCopilotCancelRename();}" />
                  <button type="button" class="aq-cp-history-rename-act" title="Save title" onclick="event.stopPropagation(); window.aqCopilotCommitRename('${tid}','${escHtml(inputId)}')">✓</button>
                  <button type="button" class="aq-cp-history-rename-act cancel" title="Cancel" onclick="event.stopPropagation(); window.aqCopilotCancelRename()">✕</button>
                </div>
              </div>`;
            }
            return `<div class="aq-cp-history-item ${t.id === state.threadId ? "active" : ""} ${isPinned ? "pinned" : ""}" onclick="window.aqCopilotLoadThread('${tid}')">
              <div style="min-width:0; flex:1;">
                <div class="aq-cp-history-title">${isPinned ? "📌 " : ""}${escHtml(t.title)}</div>
                <div class="aq-cp-history-meta">${t.active_symbol ? `${escHtml(t.active_symbol)} · ` : ""}${t.message_count || 0} msgs · ${escHtml(t.updated_at || "")}</div>
              </div>
              <button type="button" class="aq-cp-history-more-btn" title="Thread options" onclick="event.stopPropagation(); window.aqCopilotToggleThreadMenu('${tid}')">⋮</button>
              ${menuOpen ? `
                <div class="aq-cp-thread-actions-menu" onclick="event.stopPropagation()">
                  <button type="button" class="aq-cp-thread-action-btn" onclick="window.aqCopilotTogglePin('${tid}')">${isPinned ? "📌 Unpin" : "📌 Pin"}</button>
                  <button type="button" class="aq-cp-thread-action-btn" onclick="window.aqCopilotStartRename('${tid}','${escHtml(prefix)}')">✏️ Rename</button>
                  <button type="button" class="aq-cp-thread-action-btn danger" onclick="window.aqCopilotDeleteThread('${tid}')">🗑️ Delete</button>
                </div>
              ` : ""}
            </div>`;
          })
          .join("")
      : `<div style="font-size:12px; color:#94a3b8; padding:8px;">No saved research threads yet. Ask a question to save automatically!</div>`;
    return `
      <div class="aq-cp-history-menu"${styleAttr} onclick="event.stopPropagation()">
        <div class="aq-cp-history-hdr">
          <span>Saved Research Threads</span>
          <button type="button" class="aq-cp-history-del" onclick="window.aqCopilotToggleHistory('${escHtml(prefix)}')">✕</button>
        </div>
        ${rowsHtml}
      </div>
    `;
  }

    root.innerHTML = `
      <div class="aq-cp-shell">
        <div class="aq-cp-mob-hdr">
          <div class="aq-cp-mob-hgroup">
            <button type="button" class="aq-cp-mob-pill" onclick="window.aqCopilotToggleHistory('${prefix}')" title="Saved History">🕒${state.threadsList.length ? ` ${state.threadsList.length}` : ""}</button>
            <button type="button" class="aq-cp-mob-pill ctx" onclick="window.aqCopilotToggleMobCtx()">${state.activeSymbol ? escHtml(state.activeSymbol) : "Global"} ▾</button>
          </div>
          <div class="aq-cp-mob-title">ApexQuant AI</div>
          <div class="aq-cp-mob-hgroup">
            <button type="button" class="aq-cp-mob-pill" onclick="window.aqCopilotResetChat()" title="New Chat">✎</button>
            <button type="button" class="aq-cp-mob-pill" onclick="window.aqCopilotToggleMobMore()" title="More Options">⋯</button>
            <button type="button" class="aq-cp-mob-pill close" onclick="window.closeApexCopilotDrawer && window.closeApexCopilotDrawer()" title="Close">✕</button>
          </div>

          ${renderHistoryMenuHtml(prefix, "left:0; right:auto; top:42px;")}

          ${state.mobileMoreOpen ? `
            <div class="aq-cp-mob-more-menu">
              <button type="button" class="aq-cp-mob-more-btn" onclick="window.aqCopilotToggleMobSheet(true)">📚 270+ Prompts &amp; /Slash</button>
              <button type="button" class="aq-cp-mob-more-btn" onclick="window.aqCopilotExportMd(); window.aqCopilotToggleMobMore();">⬇️ Export Markdown</button>
              <button type="button" class="aq-cp-mob-more-btn" onclick="window.aqCopilotClearChat(); window.aqCopilotToggleMobMore();">🗑️ Clear Chat</button>
            </div>
          ` : ""}
        </div>

        ${state.mobileCtxOpen ? `
          <div class="aq-cp-mob-pop">
            <div class="aq-cp-mob-pop-row" style="position:relative;">
              <input type="text" id="${prefix}-sym-input" class="aq-cp-mob-ctx-input" placeholder="Ticker (e.g. POLYCAB)" autocomplete="off" value="${escHtml(state.activeSymbol)}" oninput="window.aqCopilotSuggest('${prefix}', this.value)" onkeydown="if(event.key==='Enter'){window.aqCopilotSetSymbol(this.value); window.aqCopilotToggleMobCtx(false);}" />
              <button type="button" class="aq-cp-mob-pill ctx" onclick="window.aqCopilotSetSymbol(document.getElementById('${prefix}-sym-input').value); window.aqCopilotToggleMobCtx(false);">Set</button>
              ${state.activeSymbol ? `<button type="button" class="aq-cp-mob-pill" onclick="window.aqCopilotSetSymbol(''); window.aqCopilotToggleMobCtx(false);">Global</button>` : ""}
              <div id="${prefix}-sym-ac" class="aq-cp-sym-ac" style="display:none;"></div>
            </div>
          </div>
        ` : ""}

        <div id="${prefix}-thread" class="aq-cp-thread">
          ${bodyHtml}
        </div>

        ${state.pendingAttachment || state.uploadingAttachment ? `
          <div class="aq-cp-att-bar">
            ${state.uploadingAttachment
              ? `<span class="aq-cp-att-chip">⏳ Uploading file...</span>`
              : `<span class="aq-cp-att-chip">📎 ${escHtml(state.pendingAttachment.filename)} (${escHtml(state.pendingAttachment.size_kb)} KB) <button type="button" onclick="window.aqCopilotClearAttachment()" title="Remove attachment">✕</button></span>`
            }
          </div>
        ` : ""}
        <div class="aq-cp-mob-2row">
          <div id="${prefix}-slash" class="aq-cp-slash-menu" style="display:none;"></div>
          <input type="file" id="${prefix}-file-input" accept=".pdf,image/png,image/jpeg,image/webp" style="display:none;" onchange="window.aqCopilotHandleFile('${prefix}', this)" />
          <textarea id="${prefix}-input" class="aq-cp-mob-input" rows="1" placeholder="Ask anything or paste BSE PDF link..." oninput="window.aqCopilotHandleInput('${prefix}', this.value)" onkeydown="window.aqCopilotHandleKey(event, '${prefix}')">${escHtml(draftVal)}</textarea>
          <div class="aq-cp-mob-2row-bar">
            <div class="aq-cp-mob-2row-grp">
              <button type="button" class="aq-cp-mob-zap" onclick="window.aqCopilotToggleMobSheet(true)" title="Browse Prompts & /Slash">⚡</button>
              <button type="button" class="aq-cp-mob-zap" onclick="window.aqCopilotPickFile('${prefix}')" title="Attach PDF or Chart Screenshot">📎</button>
            </div>
            <div class="aq-cp-mob-2row-grp">
              ${buildThinkingSelectorHtml(prefix, false)}
              <button type="button" class="aq-cp-mob-zap ${state.listening ? "listening" : ""}" onclick="window.aqCopilotVoiceInput('${prefix}')" title="Voice Input">🎤</button>
              <button type="button" class="aq-cp-mob-send" ${state.loading ? "disabled" : ""} onclick="window.aqCopilotSend('${prefix}')" title="Send">↑</button>
            </div>
          </div>
        </div>
      </div>

      ${state.mobileSheetOpen ? `
        <div class="aq-cp-mob-sheet-backdrop" onclick="if(event.target===this) window.aqCopilotToggleMobSheet(false);">
          <div class="aq-cp-mob-sheet">
            <div class="aq-cp-mob-sheet-handle"></div>
            <div style="display:flex; justify-content:space-between; align-items:center;">
              <strong style="font-size:14px;">📚 Prompts &amp; /Slash Commands</strong>
              <button type="button" class="aq-cp-mob-pill" onclick="window.aqCopilotToggleMobSheet(false)">✕</button>
            </div>
            <input type="text" id="${prefix}-tpl-search" class="aq-cp-tpl-search" style="width:100%;" placeholder="🔍 Search 270+ prompts..." value="${escHtml(state.tplQuery)}" oninput="window.aqCopilotFilterTemplates('${prefix}', this.value)" />
            <div class="aq-cp-cat-strip">${catsHtml}</div>
            <div class="aq-cp-mob-sheet-list">${chipsHtml}</div>
          </div>
        </div>
      ` : ""}
    `;

    const thread = document.getElementById(`${prefix}-thread`);
    if (thread) thread.scrollTop = thread.scrollHeight;
    renderChartsForContainer(prefix);
  }

  function renderContainer(prefix) {
    const root = document.getElementById(`${prefix}-root`);
    if (!root) return;
    if (isMobileView()) {
      renderMobileContainer(prefix, root);
      return;
    }

    const { catsHtml, chipsHtml } = buildTemplatesHtml(prefix);
    const msgsHtml = buildMessagesHtml(prefix);
    const ctxPill = state.activeSymbol
      ? `<span class="aq-cp-ctx-pill">Context: <strong>${escHtml(state.activeSymbol)}</strong> <button type="button" onclick="window.aqCopilotSetSymbol('')" title="Clear stock context for generic queries">✕</button></span>`
      : `<span class="aq-cp-ctx-pill generic">Mode: <strong>Global / Any Market Query</strong></span>`;

    const inputEl = document.getElementById(`${prefix}-input`);
    const draftVal = inputEl ? inputEl.value : "";

  function renderHistoryMenuHtml(prefix, extraStyle) {
    if (!state.historyOpen) return "";
    const styleAttr = extraStyle ? ` style="${extraStyle}"` : "";
    const rowsHtml = state.threadsList.length
      ? state.threadsList
          .map((t) => {
            const tid = escHtml(t.id);
            const isPinned = Number(t.is_pinned) === 1;
            const isRenaming = state.renamingThreadId === t.id;
            const menuOpen = state.historyMenuId === t.id;
            const inputId = `${prefix}-rename-${t.id}`;
            if (isRenaming) {
              return `<div class="aq-cp-history-item ${t.id === state.threadId ? "active" : ""} ${isPinned ? "pinned" : ""}" onclick="event.stopPropagation()">
                <div class="aq-cp-history-rename-row">
                  <input type="text" class="aq-cp-history-rename-input" id="${escHtml(inputId)}" value="${escHtml(state.renameDraft)}" maxlength="80" oninput="window.aqCopilotRenameDraftInput(this.value)" onkeydown="if(event.key==='Enter'){event.preventDefault();window.aqCopilotCommitRename('${tid}','${escHtml(inputId)}');}else if(event.key==='Escape'){event.preventDefault();window.aqCopilotCancelRename();}" />
                  <button type="button" class="aq-cp-history-rename-act" title="Save title" onclick="event.stopPropagation(); window.aqCopilotCommitRename('${tid}','${escHtml(inputId)}')">✓</button>
                  <button type="button" class="aq-cp-history-rename-act cancel" title="Cancel" onclick="event.stopPropagation(); window.aqCopilotCancelRename()">✕</button>
                </div>
              </div>`;
            }
            return `<div class="aq-cp-history-item ${t.id === state.threadId ? "active" : ""} ${isPinned ? "pinned" : ""}" onclick="window.aqCopilotLoadThread('${tid}')">
              <div style="min-width:0; flex:1;">
                <div class="aq-cp-history-title">${isPinned ? "📌 " : ""}${escHtml(t.title)}</div>
                <div class="aq-cp-history-meta">${t.active_symbol ? `${escHtml(t.active_symbol)} · ` : ""}${t.message_count || 0} msgs · ${escHtml(t.updated_at || "")}</div>
              </div>
              <button type="button" class="aq-cp-history-more-btn" title="Thread options" onclick="event.stopPropagation(); window.aqCopilotToggleThreadMenu('${tid}')">⋮</button>
              ${menuOpen ? `
                <div class="aq-cp-thread-actions-menu" onclick="event.stopPropagation()">
                  <button type="button" class="aq-cp-thread-action-btn" onclick="window.aqCopilotTogglePin('${tid}')">${isPinned ? "📌 Unpin" : "📌 Pin"}</button>
                  <button type="button" class="aq-cp-thread-action-btn" onclick="window.aqCopilotStartRename('${tid}','${escHtml(prefix)}')">✏️ Rename</button>
                  <button type="button" class="aq-cp-thread-action-btn danger" onclick="window.aqCopilotDeleteThread('${tid}')">🗑️ Delete</button>
                </div>
              ` : ""}
            </div>`;
          })
          .join("")
      : `<div style="font-size:12px; color:#94a3b8; padding:8px;">No saved research threads yet. Ask a question to save automatically!</div>`;
    return `
      <div class="aq-cp-history-menu"${styleAttr} onclick="event.stopPropagation()">
        <div class="aq-cp-history-hdr">
          <span>Saved Research Threads</span>
          <button type="button" class="aq-cp-history-del" onclick="window.aqCopilotToggleHistory('${escHtml(prefix)}')">✕</button>
        </div>
        ${rowsHtml}
      </div>
    `;
  }

    root.innerHTML = `
      <div class="aq-cp-shell">
        <div class="aq-cp-topbar">
          <div class="aq-cp-ctx-row">
            ${ctxPill}
            <div class="aq-cp-sym-picker" style="position: relative;">
              <input type="text" id="${prefix}-sym-input" placeholder="Ticker (e.g. POLYCAB)" autocomplete="off" value="${escHtml(state.activeSymbol)}" oninput="window.aqCopilotSuggest('${prefix}', this.value)" onkeydown="if(event.key==='Enter'){window.aqCopilotSetSymbol(this.value)}" />
              <button type="button" onclick="window.aqCopilotSetSymbol(document.getElementById('${prefix}-sym-input').value)">Set</button>
              <div id="${prefix}-sym-ac" class="aq-cp-sym-ac" style="display:none;"></div>
            </div>
          </div>
          <div class="aq-cp-header-actions">
            <button type="button" class="aq-cp-clear-btn" onclick="window.aqCopilotToggleTemplates()" title="Show/Hide workflow templates">${state.templatesCollapsed ? "📚 Templates ▾" : "📚 Hide Templates ▴"}</button>
            <div class="aq-cp-history-wrap">
              <button type="button" class="aq-cp-clear-btn" onclick="window.aqCopilotToggleHistory('${prefix}')" title="Saved Research Threads (SQLite)">🕒 History${state.threadsList.length ? ` (${state.threadsList.length})` : ""} ▾</button>
              ${renderHistoryMenuHtml(prefix, "")}
            </div>
            <button type="button" class="aq-cp-clear-btn" onclick="window.aqCopilotExportMd()" title="Download chat as Markdown">⬇️ Export</button>
            <button type="button" class="aq-cp-clear-btn" onclick="window.aqCopilotClearChat()" title="Clear chat messages">🗑️ Clear</button>
            <button type="button" class="aq-cp-clear-btn" onclick="window.aqCopilotResetChat()" title="Start a new chat">New Chat</button>
          </div>
        </div>

        ${state.showBriefingBanner && state.messages.length <= 1 ? `
          <div class="aq-cp-briefing-banner">
            <span>☀️ <strong>Morning Command Briefing</strong> — Check overnight alerts, portfolio risk flags &amp; market pulse.</span>
            <button type="button" class="aq-cp-briefing-btn" onclick="window.aqCopilotRunBriefing()">Run Briefing →</button>
          </div>
        ` : ""}

        ${state.templatesCollapsed ? "" : `
          <div class="aq-cp-tpl-toolbar">
            <div class="aq-cp-cat-strip">${catsHtml}</div>
            <input type="text" id="${prefix}-tpl-search" class="aq-cp-tpl-search" placeholder="🔍 Search 270+ prompts..." value="${escHtml(state.tplQuery)}" oninput="window.aqCopilotFilterTemplates('${prefix}', this.value)" />
          </div>
          ${(!state.cardsCollapsed || (state.tplQuery || "").trim()) ? `<div class="aq-cp-tpl-grid">${chipsHtml}</div>` : ""}
        `}

        <div id="${prefix}-thread" class="aq-cp-thread">
          ${msgsHtml}
          ${state.loading ? buildLiveTickerHtml() : ""}
        </div>

        ${state.pendingAttachment || state.uploadingAttachment ? `
          <div class="aq-cp-att-bar">
            ${state.uploadingAttachment
              ? `<span class="aq-cp-att-chip">⏳ Uploading PDF / image...</span>`
              : `<span class="aq-cp-att-chip">📎 ${escHtml(state.pendingAttachment.filename)} (${escHtml(state.pendingAttachment.size_kb)} KB) <button type="button" onclick="window.aqCopilotClearAttachment()" title="Remove attachment">✕</button></span>`
            }
          </div>
        ` : ""}
        <div class="aq-cp-composer" style="position: relative;">
          <div id="${prefix}-slash" class="aq-cp-slash-menu" style="display:none;"></div>
          <input type="file" id="${prefix}-file-input" accept=".pdf,image/png,image/jpeg,image/webp" style="display:none;" onchange="window.aqCopilotHandleFile('${prefix}', this)" />
          <button type="button" class="aq-cp-mic-btn" onclick="window.aqCopilotPickFile('${prefix}')" title="Attach Concall/Brokerage PDF or Chart Screenshot">📎</button>
          <textarea id="${prefix}-input" rows="1" placeholder="Type / for Slash Prompts, paste a BSE PDF URL, or ask anything..." oninput="window.aqCopilotHandleInput('${prefix}', this.value)" onkeydown="window.aqCopilotHandleKey(event, '${prefix}')">${escHtml(draftVal)}</textarea>
          ${buildThinkingSelectorHtml(prefix, false)}
          <button type="button" class="aq-cp-mic-btn ${state.listening ? "listening" : ""}" onclick="window.aqCopilotVoiceInput('${prefix}')" title="Speak your query">🎤</button>
          <button type="button" class="aq-cp-send-btn" ${state.loading ? "disabled" : ""} onclick="window.aqCopilotSend('${prefix}')">${state.loading ? "Running..." : "Ask AI"}</button>
        </div>
      </div>
    `;

    const thread = document.getElementById(`${prefix}-thread`);
    if (thread) thread.scrollTop = thread.scrollHeight;
    renderChartsForContainer(prefix);
  }

  const _chartInstances = {};

  function extractChartSpecs(tools) {
    const specs = [];
    if (!Array.isArray(tools) || typeof Chart === "undefined") return specs;

    for (const t of tools) {
      if (!t || !t.ok || !t.data || typeof t.data !== "object" || t.data._truncated) continue;
      const d = t.data;

      // 1. Reverse DCF Bear / Base / Bull 5Y Target Bars
      const revObj = t.tool === "get_reverse_dcf" ? d : (t.tool === "get_full_dossier_context" ? d.reverse_dcf : null);
      if (revObj && revObj.scenarios && revObj.scenarios.base) {
        const sc = revObj.scenarios;
        const cmp = Number(revObj.cmp || 0);
        const sym = revObj.symbol || d.symbol || "";
        specs.push({
          title: `📊 ${sym} 5Y Target Scenarios (CMP ₹${cmp.toLocaleString("en-IN")})`,
          type: "bar",
          data: {
            labels: ["CMP", `Bear ${sc.bear?.cagr_pct ?? ""}%`, `Base ${sc.base?.cagr_pct ?? ""}%`, `Bull ${sc.bull?.cagr_pct ?? ""}%`],
            datasets: [{
              label: "Price (₹)",
              data: [cmp, Number(sc.bear?.future_price || 0), Number(sc.base?.future_price || 0), Number(sc.bull?.future_price || 0)],
              backgroundColor: ["#64748b", "#ef4444", "#38bdf8", "#10b981"],
              borderRadius: 6,
            }],
          },
        });
      }

      // 2. Portfolio Top Holdings Weight & P&L % Bars
      if (t.tool === "audit_portfolio_health" && Array.isArray(d.holdings) && d.holdings.length > 0) {
        const top = d.holdings.slice().sort((a, b) => (b.value || 0) - (a.value || 0)).slice(0, 8);
        specs.push({
          title: "💼 Top Portfolio Holdings: Weight % vs P&L %",
          type: "bar",
          data: {
            labels: top.map((h) => String(h.symbol || "").replace(/\.(NS|BO)$/i, "")),
            datasets: [
              { label: "Weight %", data: top.map((h) => Number(h.weight_pct || 0)), backgroundColor: "#38bdf8", borderRadius: 4 },
              { label: "P&L %", data: top.map((h) => Number(h.pnl_pct || 0)), backgroundColor: top.map((h) => (Number(h.pnl_pct || 0) >= 0 ? "#10b981" : "#ef4444")), borderRadius: 4 },
            ],
          },
        });
      }

      // 3. Sector Radar 1M Performance Bars
      if (t.tool === "get_sector_radar" && Array.isArray(d.sectors) && d.sectors.length > 0) {
        const secs = d.sectors.slice(0, 10);
        specs.push({
          title: "🔥 Sector Radar: 1-Month Return (%)",
          type: "bar",
          data: {
            labels: secs.map((s) => String(s.sector || "").slice(0, 18)),
            datasets: [{
              label: "1M Return %",
              data: secs.map((s) => Number(s.return_1m || 0)),
              backgroundColor: secs.map((s) => (Number(s.return_1m || 0) >= 0 ? "#10b981" : "#ef4444")),
              borderRadius: 4,
            }],
          },
        });
      }

      // 4. 5Y-6Y Sales, Net Profit & CFO Trend
      if (t.tool === "get_stock_financials_screener" && d.profit_loss && Array.isArray(d.profit_loss.headers) && Array.isArray(d.profit_loss.rows)) {
        const plH = d.profit_loss.headers;
        const plRows = d.profit_loss.rows;
        const findRow = (rows, kw) => (rows || []).find((r) => String(r.label || "").toLowerCase().includes(kw));
        const salesRow = findRow(plRows, "sales");
        const patRow = findRow(plRows, "net profit");
        const cfRows = (d.cash_flow && d.cash_flow.rows) || [];
        const cfoRow = findRow(cfRows, "operating activity");
        if (salesRow && patRow) {
          const validIdx = [];
          for (let i = 1; i < plH.length; i++) {
            if (plH[i] && plH[i] !== "TTM") validIdx.push(i);
          }
          const lastIdx = validIdx.slice(-6);
          const labels = lastIdx.map((i) => plH[i]);
          const datasets = [
            { label: "Sales (₹ Cr)", data: lastIdx.map((i) => Number((salesRow.values || [])[i - 1] || 0)), backgroundColor: "#38bdf8", borderRadius: 4 },
            { label: "Net Profit (₹ Cr)", data: lastIdx.map((i) => Number((patRow.values || [])[i - 1] || 0)), backgroundColor: "#10b981", borderRadius: 4 },
          ];
          if (cfoRow && Array.isArray(d.cash_flow.headers)) {
            const cfMap = {};
            for (let j = 1; j < d.cash_flow.headers.length; j++) {
              cfMap[d.cash_flow.headers[j]] = Number((cfoRow.values || [])[j - 1] || 0);
            }
            datasets.push({
              label: "CFO (₹ Cr)",
              data: labels.map((lbl) => (lbl in cfMap ? cfMap[lbl] : 0)),
              backgroundColor: "#a855f7",
              borderRadius: 4,
            });
          }
          specs.push({
            title: `📈 ${String(d.symbol || "").replace(/\.(NS|BO)$/i, "")} Annual Sales, PAT & CFO (₹ Cr)`,
            type: "bar",
            data: { labels, datasets },
          });

          // 4b. Annual EPS (₹) & OPM (%) Trend
          const epsRow = findRow(plRows, "eps");
          const opmRow = findRow(plRows, "opm");
          if (epsRow || opmRow) {
            const ds2 = [];
            if (epsRow) ds2.push({ label: "EPS (₹)", data: lastIdx.map((i) => Number((epsRow.values || [])[i - 1] || 0)), backgroundColor: "#f59e0b", borderRadius: 4 });
            if (opmRow) ds2.push({ label: "OPM %", data: lastIdx.map((i) => Number((opmRow.values || [])[i - 1] || 0)), backgroundColor: "#06b6d4", borderRadius: 4 });
            specs.push({
              title: `💰 ${String(d.symbol || "").replace(/\.(NS|BO)$/i, "")} Annual EPS (₹) & OPM (%)`,
              type: "bar",
              data: { labels, datasets: ds2 },
            });
          }
        }
      }

      // 4c. Quarterly Sales & Net Profit (Last 8 Quarters)
      if (t.tool === "get_stock_financials_screener" && d.quarterly_results) {
        const qr = d.quarterly_results;
        const symShort = String(d.symbol || "").replace(/\.(NS|BO)$/i, "");
        if (Array.isArray(qr.headers) && Array.isArray(qr.rows)) {
          const findQr = (kw) => qr.rows.find((r) => String(r.label || "").toLowerCase().includes(kw));
          const qSales = findQr("sales");
          const qPat = findQr("net profit");
          if (qSales && qPat) {
            const idxs = [];
            for (let i = 1; i < qr.headers.length; i++) if (qr.headers[i]) idxs.push(i);
            const lastQ = idxs.slice(-8);
            specs.push({
              title: `📅 ${symShort} Quarterly Sales & Net Profit (₹ Cr)`,
              type: "bar",
              data: {
                labels: lastQ.map((i) => qr.headers[i]),
                datasets: [
                  { label: "Sales (₹ Cr)", data: lastQ.map((i) => Number((qSales.values || [])[i - 1] || 0)), backgroundColor: "#38bdf8", borderRadius: 4 },
                  { label: "Net Profit (₹ Cr)", data: lastQ.map((i) => Number((qPat.values || [])[i - 1] || 0)), backgroundColor: "#10b981", borderRadius: 4 },
                ],
              },
            });
          }
        } else if (Array.isArray(qr.net_profit) && qr.net_profit.length > 0) {
          const np = qr.net_profit.slice(-8);
          const epsQ = Array.isArray(qr.eps) ? qr.eps.slice(-8) : [];
          const qLabels = np.map((_, i) => `Q-${np.length - 1 - i === 0 ? "Latest" : np.length - 1 - i}`);
          const dsQ = [{ label: "Net Profit (₹ Cr)", data: np.map(Number), backgroundColor: "#10b981", borderRadius: 4 }];
          if (epsQ.length === np.length) dsQ.push({ label: "EPS (₹)", data: epsQ.map(Number), backgroundColor: "#f59e0b", borderRadius: 4 });
          specs.push({
            title: `📅 ${symShort} Quarterly Net Profit & EPS`,
            type: "bar",
            data: { labels: qLabels, datasets: dsQ },
          });
        }
      }

      // 5. 60-Day Volume Profile & POC
      if (t.tool === "get_vsa_and_delivery_audit" && Array.isArray(d.volume_profile) && d.volume_profile.length > 0) {
        const poc = Number(d.poc_price || 0);
        const vp = d.volume_profile;
        specs.push({
          title: `📦 ${String(d.symbol || "").replace(/\.(NS|BO)$/i, "")} 60D Volume Profile (POC: ₹${poc.toLocaleString("en-IN")})`,
          type: "bar",
          data: {
            labels: vp.map((v) => `₹${Math.round(Number(v.price || 0))}`),
            datasets: [{
              label: "Volume",
              data: vp.map((v) => Number(v.volume || 0)),
              backgroundColor: vp.map((v) => (Math.abs(Number(v.price || 0) - poc) < 1 ? "#f59e0b" : "#38bdf8")),
              borderRadius: 4,
            }],
          },
        });
      }

      // 6. Smart Money FII / DII Delta & Opportunity Score
      if (t.tool === "get_smart_money_fii_dii" && Array.isArray(d.stocks) && d.stocks.length > 0) {
        const topSm = d.stocks.slice(0, 8);
        specs.push({
          title: `🏦 Smart Money (${String(d.mode || "FII").toUpperCase()}): QoQ Stake Δ %`,
          type: "bar",
          data: {
            labels: topSm.map((s) => String(s.symbol || "").replace(/\.(NS|BO)$/i, "")),
            datasets: [{
              label: "QoQ Stake Δ %",
              data: topSm.map((s) => Number(s.active_delta || s.fii_delta || s.dii_delta || 0)),
              backgroundColor: topSm.map((s) => {
                const st = String(s.stage || "").toUpperCase();
                return st === "EARLY" ? "#10b981" : (st === "BREAKOUT" ? "#38bdf8" : "#f59e0b");
              }),
              borderRadius: 4,
            }],
          },
        });
      }

      // 7. Shareholding Shift (Prev Qtr vs Current Qtr)
      const profObj = t.tool === "get_stock_profile_summary" ? d : (t.tool === "get_full_dossier_context" ? d.profile : (t.tool === "get_stock_financials_screener" ? d : null));
      if (profObj && profObj.shareholding && typeof profObj.shareholding === "object" && profObj.shareholding.Promoter !== undefined) {
        const sh = profObj.shareholding;
        const symSh = String(profObj.symbol || d.symbol || "").replace(/\.(NS|BO)$/i, "");
        specs.push({
          title: `🏛️ ${symSh} Shareholding Shift (%): Prev vs Current`,
          type: "bar",
          data: {
            labels: ["Promoter", "FIIs", "DIIs", "Public"],
            datasets: [
              { label: sh.FIIs_prev_quarter || "Prev Qtr", data: [Number(sh.Promoter_prev || 0), Number(sh.FIIs_prev || 0), Number(sh.DIIs_prev || 0), Number(sh.Public_prev || 0)], backgroundColor: "#64748b", borderRadius: 4 },
              { label: sh.FIIs_quarter || "Current Qtr", data: [Number(sh.Promoter || 0), Number(sh.FIIs || 0), Number(sh.DIIs || 0), Number(sh.Public || 0)], backgroundColor: "#38bdf8", borderRadius: 4 },
            ],
          },
        });
      }

      // 8. Battleground Comparison Bars
      if (t.tool === "compare_stocks_battleground" && d.comparison) {
        const rows = d.comparison.comparison || d.comparison.stocks || d.comparison.metrics || [];
        if (Array.isArray(rows) && rows.length >= 2) {
          specs.push({
            title: "⚔️ Battleground Comparison: Score, ROCE % & P/E",
            type: "bar",
            data: {
              labels: rows.map((r) => String(r.symbol || r.ticker || "").replace(/\.(NS|BO)$/i, "")),
              datasets: [
                { label: "ApexScore", data: rows.map((r) => Number(r.final_score || r.score || 0)), backgroundColor: "#38bdf8", borderRadius: 4 },
                { label: "ROCE %", data: rows.map((r) => Number(r.roce || r.roce_pct || 0)), backgroundColor: "#10b981", borderRadius: 4 },
                { label: "P/E (x)", data: rows.map((r) => Number(r.pe || r.pe_ratio || 0)), backgroundColor: "#a855f7", borderRadius: 4 },
              ],
            },
          });
        }
        if (Array.isArray(d.deep_metrics) && d.deep_metrics.length >= 2) {
          specs.push({
            title: "⚔️ Battleground Risk vs. Reward: 5Y CAGR %, Max DD % & DCF MoS %",
            type: "bar",
            data: {
              labels: d.deep_metrics.map((m) => String(m.symbol || "").replace(/\.(NS|BO)$/i, "")),
              datasets: [
                { label: "5Y CAGR %", data: d.deep_metrics.map((m) => Number(m.cagr_5y_pct || 0)), backgroundColor: "#10b981", borderRadius: 4 },
                { label: "DCF MoS %", data: d.deep_metrics.map((m) => Number(m.dcf_mos_pct || 0)), backgroundColor: "#38bdf8", borderRadius: 4 },
                { label: "5Y Max DD %", data: d.deep_metrics.map((m) => -Math.abs(Number(m.max_drawdown_5y_pct || 0))), backgroundColor: "#ef4444", borderRadius: 4 },
              ],
            },
          });
        }
      }

      // 9. Dossier: 6-Pillar ApexScore Conviction Breakdown (%)
      if (profObj && profObj.score_metrics && profObj.score_metrics.final_score !== undefined) {
        const sm = profObj.score_metrics;
        const symSm = String(profObj.symbol || d.symbol || "").replace(/\.(NS|BO)$/i, "");
        const pct = (v, m) => (m > 0 ? Math.round((Number(v || 0) / Number(m)) * 100) : 0);
        const vals = [
          pct(sm.fundamental_score, sm.fundamental_max || 30),
          pct(sm.valuation_score, sm.valuation_max || 20),
          pct(sm.technical_score, sm.technical_max || 20),
          pct(sm.earnings_quality_score, sm.earnings_quality_max || 15),
          pct(sm.growth_score, sm.growth_max || 10),
          pct(sm.sentiment_score, sm.sentiment_max || 5),
        ];
        specs.push({
          title: `🎯 ${symSm} 6-Pillar Conviction Breakdown (Total: ${sm.final_score}/100)`,
          type: "bar",
          data: {
            labels: ["Fundamental", "Valuation", "Technical", "Earnings Qual", "Growth", "Sentiment"],
            datasets: [{
              label: "Score %",
              data: vals,
              backgroundColor: vals.map((v) => (v >= 70 ? "#10b981" : (v >= 45 ? "#f59e0b" : "#ef4444"))),
              borderRadius: 4,
            }],
          },
        });
      }

      // 10. Dossier: Price vs Moving Averages & DCF Fair Value Ladder
      if (profObj && profObj.technicals && profObj.technicals.current_price) {
        const tc = profObj.technicals;
        const dc = profObj.dcf_model || {};
        const symTc = String(profObj.symbol || d.symbol || "").replace(/\.(NS|BO)$/i, "");
        const pts = [
          { lbl: "52W Low", val: Number(tc.low_52w || 0), col: "#64748b" },
          { lbl: "CMP", val: Number(tc.current_price || 0), col: "#38bdf8" },
          { lbl: "20 SMA", val: Number(tc.sma_20 || 0), col: "#a855f7" },
          { lbl: "50 SMA", val: Number(tc.sma_50 || 0), col: "#f59e0b" },
          { lbl: "200 SMA", val: Number(tc.sma_200 || 0), col: "#ef4444" },
          { lbl: "52W High", val: Number(tc.high_52w || 0), col: "#94a3b8" },
          { lbl: "DCF Value", val: Number(dc.intrinsic_value || 0), col: "#10b981" },
        ].filter((p) => p.val > 0);
        if (pts.length >= 4) {
          specs.push({
            title: `📐 ${symTc} Price vs SMAs & DCF Fair Value (₹)`,
            type: "bar",
            data: {
              labels: pts.map((p) => p.lbl),
              datasets: [{ label: "Price (₹)", data: pts.map((p) => p.val), backgroundColor: pts.map((p) => p.col), borderRadius: 4 }],
            },
          });
        }
      }

      // 11. Dossier: Historical P/E Matrix (Current vs 1Y / 3Y / 5Y Median & Sector P/E)
      if (profObj && profObj.pe_matrix && profObj.pe_matrix.current_pe) {
        const pm = profObj.pe_matrix;
        const symPe = String(profObj.symbol || d.symbol || "").replace(/\.(NS|BO)$/i, "");
        const pePts = [
          { lbl: "Current P/E", val: Number(pm.current_pe || 0), col: "#38bdf8" },
          { lbl: "1Y Med P/E", val: Number(pm.pe_1y_median || 0), col: "#10b981" },
          { lbl: "3Y Med P/E", val: Number(pm.pe_3y_median || 0), col: "#a855f7" },
          { lbl: "5Y Med P/E", val: Number(pm.pe_5y_median || 0), col: "#f59e0b" },
          { lbl: "Sector P/E", val: Number(pm.sector_pe || 0), col: "#64748b" },
        ].filter((p) => p.val > 0);
        if (pePts.length >= 2) {
          specs.push({
            title: `⚖️ ${symPe} P/E Matrix: Current vs 1Y / 3Y / 5Y Median (x)`,
            type: "bar",
            data: {
              labels: pePts.map((p) => p.lbl),
              datasets: [{ label: "P/E (x)", data: pePts.map((p) => p.val), backgroundColor: pePts.map((p) => p.col), borderRadius: 4 }],
            },
          });
        }
      }

      // 12. Portfolio What-If Simulator: Before vs. After Key Ratios & Sector Shift
      if (t.tool === "simulate_portfolio_whatif" && d.before && d.after) {
        const b = d.before;
        const a = d.after;
        specs.push({
          title: "🧪 What-If Impact: Before vs. After (%)",
          type: "bar",
          data: {
            labels: ["Top-1 Wt%", "Top-3 Wt%", "Weighted MoS%", "Weighted ROCE%", "Stage 2%"],
            datasets: [
              {
                label: "Before",
                data: [
                  Number(b.top1_weight_pct || 0),
                  Number(b.top3_weight_pct || 0),
                  Number(b.weighted_mos_pct || 0),
                  Number(b.weighted_roce_pct || 0),
                  Number(b.stage2_pct || 0),
                ],
                backgroundColor: "#64748b",
                borderRadius: 4,
              },
              {
                label: "After",
                data: [
                  Number(a.top1_weight_pct || 0),
                  Number(a.top3_weight_pct || 0),
                  Number(a.weighted_mos_pct || 0),
                  Number(a.weighted_roce_pct || 0),
                  Number(a.stage2_pct || 0),
                ],
                backgroundColor: "#38bdf8",
                borderRadius: 4,
              },
            ],
          },
        });
      }

      // 13. SMC & Price Trend Line Chart (6M / 1Y / 3Y / 5Y — 1D / 1W / 1M)
      if (t.tool === "get_smc_and_price_chart" && Array.isArray(d.chart_series) && d.chart_series.length >= 3) {
        const symSmc = String(d.symbol || "").replace(/\.(NS|BO)$/i, "");
        const perLbl = String(d.period || "1y").toUpperCase();
        const intLbl = String(d.interval || "1d").toUpperCase();
        const pts = d.chart_series;
        specs.push({
          title: `📐 ${symSmc} Price, 50/200-EMA & S/R (${perLbl} · ${intLbl})`,
          type: "line",
          data: {
            labels: pts.map((p) => String(p.time || "").slice(2)),
            datasets: [
              { label: "Close (₹)", data: pts.map((p) => p.close), borderColor: "#38bdf8", backgroundColor: "rgba(56,189,248,0.12)", fill: true, tension: 0.25, borderWidth: 2, pointRadius: 1.5 },
              { label: "50-EMA", data: pts.map((p) => p.ema_50), borderColor: "#f59e0b", borderDash: [5, 4], tension: 0.25, borderWidth: 1.5, pointRadius: 0 },
              { label: "200-EMA", data: pts.map((p) => p.ema_200), borderColor: "#ef4444", borderDash: [3, 3], tension: 0.25, borderWidth: 1.4, pointRadius: 0 },
            ],
          },
        });
      }
    }
    return specs.slice(0, 6);
  }

  function renderChartsForContainer(prefix) {
    if (typeof Chart === "undefined") return;
    const isLight =
      document.documentElement.getAttribute("data-theme") === "light" ||
      document.documentElement.getAttribute("data-mode") === "light";
    const tickColor = isLight ? "#334155" : "#cbd5e1";
    const gridColor = isLight ? "rgba(15, 23, 42, 0.08)" : "rgba(255, 255, 255, 0.08)";

    state.messages.forEach((m, idx) => {
      if (m.role !== "assistant" || !Array.isArray(m.tools_used)) return;
      const specs = extractChartSpecs(m.tools_used);
      specs.forEach((spec, cIdx) => {
        const canvasId = `${prefix}-chart-${idx}-${cIdx}`;
        const canvas = document.getElementById(canvasId);
        if (!canvas) return;
        if (_chartInstances[canvasId]) {
          try { _chartInstances[canvasId].destroy(); } catch (_e) {}
        }
        _chartInstances[canvasId] = new Chart(canvas.getContext("2d"), {
          type: spec.type,
          data: spec.data,
          options: {
            responsive: true,
            maintainAspectRatio: false,
            layout: { padding: { bottom: 6 } },
            plugins: {
              legend: {
                display: (spec.data.datasets || []).length > 1,
                labels: { color: tickColor, font: { size: 11 } },
              },
            },
            scales: {
              x: { ticks: { color: tickColor, font: { size: 10.5 } }, grid: { color: gridColor } },
              y: { ticks: { color: tickColor, font: { size: 10.5 } }, grid: { color: gridColor } },
            },
          },
        });
      });
    });
  }

  function renderAll() {
    const pageRoot = typeof document !== "undefined" ? document.getElementById("aq-cp-page-root") : null;
    if (pageRoot && (pageRoot.offsetParent !== null || !pageRoot.hasChildNodes())) {
      renderContainer("aq-cp-page");
    }
    if (state.drawerOpen) renderContainer("aq-cp-drawer");
    if (state.spotlightOpen) renderSpotlight();
  }

  window.aqCopilotSelectCat = function (catId) {
    const hasQuery = Boolean((state.tplQuery || "").trim());
    if (!state.templatesCollapsed && state.activeCat === catId && !hasQuery) {
      state.cardsCollapsed = !state.cardsCollapsed;
    } else {
      state.activeCat = catId;
      state.templatesCollapsed = false;
      state.cardsCollapsed = false;
    }
    renderAll();
  };

  window.aqCopilotSelectWatchdogSub = function (subId) {
    state.activeWatchdogSub = subId || "all";
    renderAll();
  };

  window.aqCopilotSelectSmcSub = function (subId) {
    state.activeSmcSub = subId || "all";
    renderAll();
  };

  window.aqCopilotSelectDcfSub = function (subId) {
    state.activeDcfSub = subId || "all";
    renderAll();
  };

  window.aqCopilotToggleTemplates = function () {
    state.templatesCollapsed = !state.templatesCollapsed;
    if (!state.templatesCollapsed) state.cardsCollapsed = false;
    renderAll();
  };

  window.aqCopilotFilterTemplates = function (prefix, val) {
    state.tplQuery = String(val || "");
    renderAll();
    const el = document.getElementById(`${prefix}-tpl-search`);
    if (el) {
      el.focus();
      el.setSelectionRange(el.value.length, el.value.length);
    }
  };

  function getSlashMatches(qLower) {
    const sym = resolveTemplateSymbol();
    const all = [];
    Object.entries(TEMPLATES).forEach(([cat, arr]) => {
      arr.forEach((t) => all.push({ cat, ...t }));
    });
    const matches = !qLower
      ? all.filter((t) => t.cat === "slash")
      : all.filter((t) => `${t.slash || ""} ${t.title} ${t.desc || ""}`.toLowerCase().includes(qLower));
    return matches.slice(0, 10).map((t) => ({
      slash: t.slash || `/${t.title.toLowerCase().replace(/[^a-z0-9]+/g, "_")}`,
      title: t.title,
      desc: (t.desc || "").replace(/\{SYM\}/g, sym),
      prompt: t.prompt.replace(/\{SYM\}/g, sym),
    }));
  }

  window.aqCopilotHandleInput = function (prefix, val) {
    const box = document.getElementById(`${prefix}-slash`);
    if (!box) return;
    const trimmed = String(val || "").trimStart();
    if (!trimmed.startsWith("/")) {
      box.style.display = "none";
      box.innerHTML = "";
      return;
    }
    const q = trimmed.slice(1).split(/\s+/)[0].toLowerCase();
    const matches = getSlashMatches(q);
    if (!matches.length) {
      box.style.display = "none";
      return;
    }
    box.innerHTML = matches
      .map(
        (m, i) => `<button type="button" class="aq-cp-slash-item ${i === 0 ? "first" : ""}" data-prompt="${escHtml(m.prompt)}" onclick="window.aqCopilotPickSlash('${prefix}', this.dataset.prompt)">
          <span class="aq-cp-slash-cmd">${escHtml(m.slash)}</span>
          <span class="aq-cp-slash-desc">${escHtml(m.desc || m.title)}</span>
        </button>`
      )
      .join("");
    box.style.display = "block";
  };

  window.aqCopilotPickSlash = function (prefix, promptText) {
    const box = document.getElementById(`${prefix}-slash`);
    if (box) box.style.display = "none";
    const el = document.getElementById(`${prefix}-input`);
    _fillPromptAndSelectPlaceholder(el, promptText);
  };

  window.aqCopilotHandleKey = function (e, prefix) {
    const box = document.getElementById(`${prefix}-slash`);
    if (box && box.style.display === "block" && (e.key === "Tab" || (e.key === "Enter" && !e.shiftKey))) {
      const firstBtn = box.querySelector(".aq-cp-slash-item.first");
      if (firstBtn) {
        e.preventDefault();
        window.aqCopilotPickSlash(prefix, firstBtn.dataset.prompt);
        return;
      }
    }
    if (e.key === "Escape" && box) {
      box.style.display = "none";
      return;
    }
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      window.aqCopilotSend(prefix);
    }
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

  window.aqCopilotToggleMobCtx = function (force) {
    state.mobileCtxOpen = typeof force === "boolean" ? force : !state.mobileCtxOpen;
    state.historyOpen = false;
    state.mobileMoreOpen = false;
    renderAll();
  };

  window.aqCopilotToggleMobMore = function (force) {
    state.mobileMoreOpen = typeof force === "boolean" ? force : !state.mobileMoreOpen;
    state.historyOpen = false;
    state.mobileCtxOpen = false;
    renderAll();
  };

  window.aqCopilotToggleMobSheet = function (force) {
    state.mobileSheetOpen = typeof force === "boolean" ? force : !state.mobileSheetOpen;
    state.mobileMoreOpen = false;
    state.historyOpen = false;
    state.mobileCtxOpen = false;
    renderAll();
  };

  window.aqCopilotUseTemplate = function (prefix, promptText) {
    state.mobileSheetOpen = false;
    if (isMobileView()) renderAll();
    const el = document.getElementById(`${prefix}-input`);
    _fillPromptAndSelectPlaceholder(el, promptText);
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

  let _ttsAudio = null;
  let _ttsAudioUrl = null;

  function _stopAllTts() {
    if ("speechSynthesis" in window) {
      try { window.speechSynthesis.cancel(); } catch (_e) {}
    }
    if (_ttsAudio) {
      try { _ttsAudio.pause(); _ttsAudio.currentTime = 0; } catch (_e) {}
      _ttsAudio = null;
    }
    if (_ttsAudioUrl) {
      try { URL.revokeObjectURL(_ttsAudioUrl); } catch (_e) {}
      _ttsAudioUrl = null;
    }
  }

  window.aqCopilotSpeakMsg = async function (idx, prefix) {
    if (state.speakingIdx === idx) {
      _stopAllTts();
      if (window.SpeechPlayer && typeof window.SpeechPlayer.stop === "function") {
        try { window.SpeechPlayer.stop(); } catch (_e) {}
      }
      state.speakingIdx = null;
      renderAll();
      return;
    }
    const m = state.messages[idx];
    if (!m) return;
    _stopAllTts();

    // Prefer the app's native SpeechPlayer + AndroidTts (proven on Android APK & Desktop)
    const elId = `${prefix || "aq-cp-drawer"}-md-${idx}`;
    if (
      window.SpeechPlayer &&
      typeof window.SpeechPlayer.startSpeakingSection === "function" &&
      document.getElementById(elId)
    ) {
      try {
        if (typeof window.SpeechPlayer.stop === "function") window.SpeechPlayer.stop();
        state.speakingIdx = idx;
        renderAll();
        window.SpeechPlayer.startSpeakingSection(elId, "ApexQuant AI Copilot");
        return;
      } catch (_e) {}
    }

    state.speakingIdx = idx;
    renderAll();

    // Fallback: browser speechSynthesis on Desktop or server-side /api/copilot/tts
    const useServerTts = isMobileView() || !("speechSynthesis" in window) || typeof SpeechSynthesisUtterance === "undefined";
    if (!useServerTts) {
      try {
        const utter = new SpeechSynthesisUtterance(stripMarkdownForSpeech(m.text));
        utter.rate = 1.02;
        utter.onend = function () { state.speakingIdx = null; renderAll(); };
        utter.onerror = function () { state.speakingIdx = null; renderAll(); };
        window.speechSynthesis.speak(utter);
        return;
      } catch (_e) {}
    }

    try {
      const resp = await fetch("/api/copilot/tts", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text: m.text || "" }),
      });
      if (!resp.ok) throw new Error("TTS failed");
      const blob = await resp.blob();
      _ttsAudioUrl = URL.createObjectURL(blob);
      _ttsAudio = new Audio(_ttsAudioUrl);
      _ttsAudio.onended = function () {
        _stopAllTts();
        state.speakingIdx = null;
        renderAll();
      };
      _ttsAudio.onerror = function () {
        _stopAllTts();
        state.speakingIdx = null;
        renderAll();
      };
      await _ttsAudio.play();
    } catch (_err) {
      _stopAllTts();
      state.speakingIdx = null;
      renderAll();
    }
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

  async function loadFavoritesFromServer(skipRender) {
    try {
      const resp = await fetch("/api/copilot/favorites?limit=50");
      if (!resp.ok) return;
      const data = await resp.json();
      if (Array.isArray(data.favorites)) {
        state.favoritesList = data.favorites;
        if (state.favoritesList.length > 0 && !state.autoSwitchedFav) {
          state.activeCat = "favorites";
          state.autoSwitchedFav = true;
        }
        if (!skipRender) renderAll();
      }
    } catch (_e) {}
  }

  window.aqCopilotPrefillTemplate = function (prefix, promptText) {
    state.mobileSheetOpen = false;
    renderAll();
    const el = document.getElementById(`${prefix}-input`);
    if (el) {
      el.value = String(promptText || "");
      el.focus();
    }
  };

  window.aqCopilotToggleFavTemplate = async function (title, rawPrompt, existingFavId) {
    const cleanPrompt = String(rawPrompt || "").trim();
    if (!cleanPrompt) return;
    const match = (existingFavId && state.favoritesList.find((f) => f.id === existingFavId))
      || state.favoritesList.find((f) => String(f.prompt || "").trim() === cleanPrompt);
    try {
      if (match) {
        const resp = await fetch(`/api/copilot/favorites/${encodeURIComponent(match.id)}`, { method: "DELETE" });
        if (resp.ok) {
          state.favoritesList = state.favoritesList.filter((f) => f.id !== match.id);
        }
      } else {
        const resp = await fetch("/api/copilot/favorites", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            title: String(title || cleanPrompt.slice(0, 60)).trim(),
            prompt: cleanPrompt,
            category: state.activeCat || "template",
          }),
        });
        if (resp.ok) {
          const saved = await resp.json();
          if (saved && saved.id) state.favoritesList = [saved, ...state.favoritesList.filter((f) => f.id !== saved.id)];
        }
      }
    } catch (_e) {}
    renderAll();
  };

  window.aqCopilotBookmarkUserMsg = async function (msgIdx) {
    const m = state.messages[msgIdx];
    if (!m || !m.text) return;
    let tmpl = String(m.text).trim();
    if (state.activeSymbol) {
      const escSym = state.activeSymbol.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
      tmpl = tmpl.replace(new RegExp(`\\b${escSym}\\b`, "gi"), "{SYM}");
    }
    const smartTitle = buildSmartThreadTitle(tmpl.replace(/\{SYM\}/g, state.activeSymbol || "{SYM}"), state.activeSymbol || "{SYM}");
    await window.aqCopilotToggleFavTemplate(smartTitle, tmpl, "");
  };

  async function loadThreadsFromServer(skipRender) {
    try {
      const resp = await fetch("/api/copilot/threads?limit=20");
      if (!resp.ok) return;
      const data = await resp.json();
      if (Array.isArray(data.threads)) {
        state.threadsList = data.threads;
        if (!skipRender) renderAll();
      }
    } catch (_e) {}
  }

  function buildSmartThreadTitle(rawText, activeSymbol) {
    const clean = String(rawText || "Research Thread").replace(/\s+/g, " ").trim();
    const symMatch = clean.match(/symbol\s*=\s*['"]([A-Za-z0-9_.-]+)['"]/i) || clean.match(/\(\s*['"]([A-Za-z0-9_.-]{2,15})['"]\s*\)/);
    const sym = ((symMatch && symMatch[1]) || activeSymbol || "").trim().toUpperCase();

    const toolLabelMap = {
      get_full_dossier_context: "Full Dossier",
      get_dcf_valuation: "DCF Valuation",
      get_reverse_dcf: "Reverse DCF",
      get_stock_profile_summary: "Stock Profile",
      get_vsa_and_delivery_audit: "VSA & Delivery",
      get_smc_and_price_chart: "SMC & Price Chart",
      analyze_company_filing: "Concall & Filings",
      get_confluence_story_and_setups: "Confluence Setups",
      get_smart_money_and_divergence: "Smart Money Audit",
      audit_portfolio_health: "Portfolio Health",
      compare_stocks_battleground: "Peer Comparison",
    };

    const toolMatch = clean.match(/^(?:Run|Compare|Audit|Analyze|Fetch)\s+([a-z0-9_]+)\s*\(/i);
    if (toolMatch) {
      const fn = toolMatch[1].toLowerCase();
      const label = toolLabelMap[fn] || fn.replace(/^get_/, "").replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
      return (sym ? `${sym} — ${label}` : label).slice(0, 60);
    }

    if (/bull\s*vs\.?\s*bear/i.test(clean)) {
      return (sym ? `${sym} — Bull vs. Bear Memo` : "Bull vs. Bear Memo").slice(0, 60);
    }

    return clean.slice(0, 60);
  }

  async function syncThreadToServer() {
    const userMsgs = state.messages.filter((m) => m.role === "user");
    if (userMsgs.length === 0) return;
    const title = buildSmartThreadTitle(userMsgs[0].text, state.activeSymbol);
    try {
      const resp = await fetch("/api/copilot/threads", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          id: state.threadId,
          title,
          active_symbol: state.activeSymbol || null,
          messages: state.messages,
        }),
      });
      if (resp.ok) {
        loadThreadsFromServer();
    loadFavoritesFromServer();
      }
    } catch (_e) {}
  }

  window.aqCopilotToggleHistory = function () {
    state.historyOpen = !state.historyOpen;
    if (!state.historyOpen) {
      state.historyMenuId = null;
      state.renamingThreadId = null;
    } else {
      loadThreadsFromServer();
    loadFavoritesFromServer();
    }
    renderAll();
  };

  window.aqCopilotToggleThreadMenu = function (threadId) {
    state.historyMenuId = state.historyMenuId === threadId ? null : threadId;
    state.renamingThreadId = null;
    renderAll();
  };

  window.aqCopilotStartRename = function (threadId, prefix) {
    const t = state.threadsList.find((x) => x.id === threadId);
    state.renamingThreadId = threadId;
    state.renameDraft = t ? t.title : "";
    state.historyMenuId = null;
    renderAll();
    const focusInput = () => {
      const el = document.getElementById(`${prefix || "tab"}-rename-${threadId}`);
      if (el) {
        el.focus();
        el.select();
      }
    };
    if (typeof requestAnimationFrame === "function") requestAnimationFrame(focusInput);
    else setTimeout(focusInput, 0);
  };

  window.aqCopilotRenameDraftInput = function (val) {
    state.renameDraft = val;
  };

  window.aqCopilotCancelRename = function () {
    state.renamingThreadId = null;
    state.renameDraft = "";
    renderAll();
  };

  window.aqCopilotCommitRename = async function (threadId, inputElId) {
    const el = inputElId ? document.getElementById(inputElId) : null;
    const nextTitle = String((el ? el.value : state.renameDraft) || "").trim().slice(0, 80);
    if (!nextTitle) {
      window.aqCopilotCancelRename();
      return;
    }
    try {
      const resp = await fetch(`/api/copilot/threads/${encodeURIComponent(threadId)}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ title: nextTitle }),
      });
      if (resp.ok) {
        const updated = await resp.json();
        state.threadsList = state.threadsList.map((t) => (t.id === threadId ? { ...t, ...updated } : t));
      }
    } catch (_e) {}
    state.renamingThreadId = null;
    state.renameDraft = "";
    renderAll();
  };

  window.aqCopilotTogglePin = async function (threadId) {
    const cur = state.threadsList.find((x) => x.id === threadId);
    if (!cur) return;
    const nextPinned = !(Number(cur.is_pinned) === 1);
    state.historyMenuId = null;
    try {
      const resp = await fetch(`/api/copilot/threads/${encodeURIComponent(threadId)}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ is_pinned: nextPinned }),
      });
      if (resp.ok) {
        await loadThreadsFromServer();
        return;
      }
    } catch (_e) {}
    renderAll();
  };

  window.aqCopilotLoadThread = async function (threadId) {
    try {
      const resp = await fetch(`/api/copilot/threads/${encodeURIComponent(threadId)}`);
      if (!resp.ok) return;
      const t = await resp.json();
      if (Array.isArray(t.messages) && t.messages.length > 0) {
        state.threadId = t.id;
        state.activeSymbol = t.active_symbol || "";
        state.messages = t.messages;
        state.templatesCollapsed = true;
        state.historyOpen = false;
        saveMessages(state.messages);
        renderAll();
      }
    } catch (_e) {}
  };

  window.aqCopilotDeleteThread = async function (threadId) {
    try {
      await fetch(`/api/copilot/threads/${encodeURIComponent(threadId)}`, { method: "DELETE" });
      state.threadsList = state.threadsList.filter((t) => t.id !== threadId);
      renderAll();
    } catch (_e) {}
  };

  window.aqCopilotRunBriefing = function () {
    markBriefingSeen();
    _dispatchMessage("Run audit_portfolio_health, get_alerts_summary, and get_market_movers to give me a concise Morning Command Briefing.");
  };

  window.aqCopilotPrintMemo = async function (idx, prefix) {
    const m = state.messages[idx];
    if (!m) return;
    const specs = extractChartSpecs(m.tools_used || []);
    const chartImages = [];
    specs.forEach((spec, cIdx) => {
      const canvas = document.getElementById(`${prefix}-chart-${idx}-${cIdx}`);
      if (canvas && typeof canvas.toDataURL === "function") {
        try {
          chartImages.push({ title: spec.title || "", data_url: canvas.toDataURL("image/png") });
        } catch (_e) {}
      }
    });
    const toolsList = (m.tools_used || []).map((t) => t.tool).filter(Boolean);
    const filename = `ApexQuant_${(state.activeSymbol || "Research").toUpperCase()}_Memo.pdf`;
    if (window.showToast) window.showToast("📄 Generating PDF Research Memo...", "info");

    try {
      const resp = await fetch("/api/copilot/export-pdf", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          markdown: m.text || "",
          active_symbol: state.activeSymbol || null,
          tools: toolsList,
          chart_images: chartImages,
        }),
      });
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      const blob = await resp.blob();

      if (window.AndroidPrint && typeof window.AndroidPrint.openPdf === "function") {
        const reader = new FileReader();
        reader.onloadend = function () {
          const base64Data = String(reader.result || "").split(",")[1];
          if (base64Data) {
            window.AndroidPrint.openPdf(base64Data, filename);
            if (window.showToast) window.showToast("🚀 Opening PDF in viewer...", "success");
          }
        };
        reader.readAsDataURL(blob);
        return;
      }

      const blobUrl = URL.createObjectURL(blob);
      const opened = window.open(blobUrl, "_blank");
      if (!opened) {
        const a = document.createElement("a");
        a.href = blobUrl;
        a.download = filename;
        document.body.appendChild(a);
        a.click();
        a.remove();
      }
      setTimeout(() => URL.revokeObjectURL(blobUrl), 15000);
    } catch (pdfErr) {
      if (window.showToast) {
        window.showToast(`⚠️ PDF export failed (${pdfErr.message}). Ensure server is updated.`, "danger");
      } else {
        alert(`PDF export failed: ${pdfErr.message}`);
      }
    }
  };

  window.aqCopilotVoiceInput = function (prefix) {
    const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SR) {
      alert("Voice input is not supported in this browser/WebView. Use the keyboard mic button on Android.");
      return;
    }
    if (state.listening && window._aqCpRec) {
      try { window._aqCpRec.stop(); } catch (_e) {}
      state.listening = false;
      renderAll();
      return;
    }
    const rec = new SR();
    window._aqCpRec = rec;
    rec.lang = "en-IN";
    rec.interimResults = false;
    rec.maxAlternatives = 1;
    state.listening = true;
    renderAll();

    rec.onresult = function (event) {
      const transcript = event.results?.[0]?.[0]?.transcript || "";
      state.listening = false;
      renderAll();
      const el = document.getElementById(`${prefix}-input`);
      if (el && transcript) {
        el.value = transcript;
        el.focus();
      }
    };
    rec.onerror = function () {
      state.listening = false;
      renderAll();
    };
    rec.onend = function () {
      state.listening = false;
      renderAll();
    };
    rec.start();
  };

  window.aqCopilotCloseTickerMenu = function () {
    const old = document.getElementById("aq-cp-ticker-menu");
    if (old) old.remove();
  };

  window.aqCopilotOpenTickerMenu = function (sym, ev) {
    if (ev && ev.stopPropagation) ev.stopPropagation();
    window.aqCopilotCloseTickerMenu();
    const clean = String(sym || "").trim().toUpperCase().replace(/\.(NS|BO)$/i, "");
    if (!clean) return;
    const menu = document.createElement("div");
    menu.id = "aq-cp-ticker-menu";
    menu.className = "aq-cp-ticker-menu";
    menu.innerHTML = `
      <div class="aq-cp-ticker-menu-hdr">${escHtml(clean)} Quick Actions</div>
      <button type="button" onclick="window.aqCopilotTickerAction('${escHtml(clean)}','terminal')">📊 Open Equity Terminal</button>
      <button type="button" onclick="window.aqCopilotTickerAction('${escHtml(clean)}','ichart')">📈 Open i-Chart</button>
      <button type="button" onclick="window.aqCopilotTickerAction('${escHtml(clean)}','watchlist')">⭐ Add to Watchlist</button>
      <button type="button" onclick="window.aqCopilotTickerAction('${escHtml(clean)}','alerts')">🔔 Open Price Alerts</button>
      <button type="button" onclick="window.aqCopilotTickerAction('${escHtml(clean)}','context')">🎯 Set Copilot Context</button>
    `;
    document.body.appendChild(menu);
    const rect = ev?.target?.getBoundingClientRect ? ev.target.getBoundingClientRect() : { left: 24, bottom: 120 };
    const left = Math.min(Math.max(12, rect.left), window.innerWidth - 220);
    const top = Math.min(rect.bottom + 6, window.innerHeight - 230);
    menu.style.left = `${left}px`;
    menu.style.top = `${top}px`;
    setTimeout(() => {
      document.addEventListener("click", window.aqCopilotCloseTickerMenu, { once: true });
    }, 10);
  };

  window.aqCopilotTickerAction = function (sym, action) {
    window.aqCopilotCloseTickerMenu();
    if (action === "context") {
      window.aqCopilotSetSymbol(sym);
      return;
    }
    if (action === "watchlist") {
      _dispatchMessage(`Add ${sym} to my ApexQuant watchlist using add_to_watchlist(symbol='${sym}').`);
      return;
    }
    if (typeof window.closeApexCopilotDrawer === "function") window.closeApexCopilotDrawer();
    if (action === "terminal") {
      const inp = document.getElementById("stock-symbol-input") || document.getElementById("symbol-input");
      if (inp) inp.value = sym;
      if (window.switchTab) window.switchTab("analyzer");
      if (typeof window.analyzeStock === "function") window.analyzeStock(sym);
      else if (typeof window.fetchStockAnalysis === "function") window.fetchStockAnalysis(sym);
    } else if (action === "ichart") {
      if (window.switchTab) window.switchTab("interactive-chart");
      if (typeof window.loadInteractiveChart === "function") window.loadInteractiveChart(sym);
    } else if (action === "alerts") {
      if (window.switchTab) window.switchTab("alerts");
    }
  };

  window.askApexCopilot = function (promptText, sym) {
    if (sym) {
      state.activeSymbol = String(sym).trim().toUpperCase().replace(/\.(NS|BO)$/i, "");
    }
    window.openApexCopilotDrawer();
    if (promptText && !state.loading) {
      _dispatchMessage(promptText);
    }
  };

  window.aqCopilotClearChat = function () {
    if ("speechSynthesis" in window) window.speechSynthesis.cancel();
    state.speakingIdx = null;
    state.templatesCollapsed = false;
    state.historyOpen = false;
    state.threadId = `thr_${Date.now().toString(36)}`;
    state.messages = DEFAULT_WELCOME.slice();
    saveMessages(state.messages);
    renderAll();
  };

  window.aqCopilotResetChat = function () {
    if ("speechSynthesis" in window) window.speechSynthesis.cancel();
    state.speakingIdx = null;
    state.templatesCollapsed = false;
    state.historyOpen = false;
    state.threadId = `thr_${Date.now().toString(36)}`;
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
    markBriefingSeen();
    const history = state.messages
      .filter((m) => m.role === "user" || m.role === "assistant")
      .slice(-8)
      .map((m) => ({ role: m.role, content: m.text }));

    const att = state.pendingAttachment;
    const displayMsg = att ? `📎 ${att.filename}\n${msg}` : msg;
    state.messages.push({ role: "user", text: displayMsg });
    state.pendingAttachment = null;
    state.templatesCollapsed = true;
    state.historyOpen = false;
    state.liveStatus = "Selecting ApexQuant tools...";
    state.liveSteps = [];
    state.liveStreamText = "";
    saveMessages(state.messages);
    state.loading = true;
    renderAll();

    try {
      const reqBody = JSON.stringify({
        message: msg,
        history,
        active_symbol: state.activeSymbol || null,
        attachment_id: att ? att.attachment_id : null,
        attachment_name: att ? att.filename : null,
        thinking_mode: state.thinkingMode || "fast",
      });

      let finalData = null;
      const _fetchWithNetRetry = async (url, opts) => {
        try {
          return await fetch(url, opts);
        } catch (netErr) {
          const msgTxt = String((netErr && netErr.message) || netErr || "");
          if (/resolve host|failed to fetch|networkerror|load failed|err_name_not_resolved|connection abort|econnreset|socket|broken pipe/i.test(msgTxt)) {
            state.liveStatus = "Reconnecting...";
            renderAll();
            await new Promise((r) => setTimeout(r, 1000));
            return await fetch(url, opts);
          }
          throw netErr;
        }
      };
      const resp = await _fetchWithNetRetry("/api/copilot/chat/stream", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: reqBody,
      });

      if (!resp.ok) {
        const errData = await resp.json().catch(() => ({}));
        throw new Error(errData.detail || `HTTP ${resp.status}`);
      }

      const processSseChunk = (chunk) => {
        const line = chunk.trim();
        if (!line.startsWith("data:")) return;
        try {
          const ev = JSON.parse(line.slice(5).trim());
          if (ev.type === "status") {
            state.liveStatus = ev.message || "Processing...";
            renderAll();
          } else if (ev.type === "tool_start") {
            state.liveStatus = `Calling ${ev.tool}...`;
            state.liveSteps.push({ tool: ev.tool, args: ev.args || {}, status: "running", ok: true });
            renderAll();
          } else if (ev.type === "tool_done") {
            const idx = [...state.liveSteps].reverse().findIndex((s) => s.tool === ev.tool && s.status === "running");
            if (idx !== -1) {
              const realIdx = state.liveSteps.length - 1 - idx;
              state.liveSteps[realIdx].status = "done";
              state.liveSteps[realIdx].ok = !!ev.ok;
            }
            renderAll();
          } else if (ev.type === "delta") {
            state.liveStreamText += (ev.text || "");
            const cleanStream = stripPartialFollowups(state.liveStreamText);
            const mdHtml = cleanStream ? renderMarkdown(cleanStream) : "";
            document.querySelectorAll(".aq-cp-live-stream-md").forEach((el) => {
              el.style.display = cleanStream ? "" : "none";
              el.innerHTML = mdHtml;
            });
            document.querySelectorAll(".aq-cp-thread").forEach((th) => {
              th.scrollTop = th.scrollHeight;
            });
          } else if (ev.type === "final") {
            state.liveStreamText = "";
            finalData = ev.data;
          } else if (ev.type === "error") {
            throw new Error(ev.detail || "Streaming error");
          }
        } catch (parseErr) {
          if (parseErr && parseErr.message && parseErr.message.includes("Streaming error")) throw parseErr;
        }
      };

      if (resp.body && typeof resp.body.getReader === "function") {
        const reader = resp.body.getReader();
        const decoder = new TextDecoder();
        let buffer = "";
        while (true) {
          const { value, done } = await reader.read();
          if (done) break;
          buffer += decoder.decode(value, { stream: true });
          const chunks = buffer.split("\n\n");
          buffer = chunks.pop() || "";
          for (const chunk of chunks) processSseChunk(chunk);
        }
        buffer += decoder.decode();
        if (buffer.trim()) {
          for (const chunk of buffer.split("\n\n")) processSseChunk(chunk);
        }
      } else {
        const rawText = await resp.text();
        for (const chunk of rawText.split("\n\n")) processSseChunk(chunk);
      }

      if (!finalData && state.liveStreamText && state.liveStreamText.trim()) {
        finalData = {
          reply: stripPartialFollowups(state.liveStreamText).trim(),
          tools_used: state.liveSteps.map((s) => ({ tool: s.tool, args: s.args || {}, ok: s.ok !== false })),
          followups: [],
        };
        state.liveStreamText = "";
      }

      if (!finalData) {
        const fallbackResp = await _fetchWithNetRetry("/api/copilot/chat", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: reqBody,
        });
        finalData = await fallbackResp.json();
        if (!fallbackResp.ok) throw new Error(finalData.detail || `HTTP ${fallbackResp.status}`);
      }

      state.messages.push({
        role: "assistant",
        text: finalData.reply || "Completed.",
        tools_used: finalData.tools_used || [],
        followups: Array.isArray(finalData.followups) ? finalData.followups : [],
        watchdog_chips: Array.isArray(finalData.watchdog_chips) ? finalData.watchdog_chips : [],
        dcf_widget: finalData.dcf_widget || null,
        rev_dcf_widget: finalData.rev_dcf_widget || null,
        groundedness: finalData.groundedness || null,
        thinking_label: finalData.thinking_label || "",
      });
      syncThreadToServer();
    } catch (err) {
      state.liveStreamText = "";
      state.messages.push({
        role: "assistant",
        text: `Error reaching ApexQuant AI Copilot: ${err.message}`,
        tools_used: [],
      });
    } finally {
      state.loading = false;
      state.liveSteps = [];
      saveMessages(state.messages);
      renderAll();
    }
  }

  window.aqCopilotSendText = function (text) {
    if (state.loading) return;
    const msg = String(text || "").trim();
    if (!msg) return;
    _dispatchMessage(msg);
  };

  window.aqCopilotPickFile = function (prefix) {
    const inp = document.getElementById(`${prefix}-file-input`);
    if (inp) inp.click();
  };

  window.aqCopilotClearAttachment = function () {
    state.pendingAttachment = null;
    renderAll();
  };

  window.aqCopilotHandleFile = async function (_prefix, inputEl) {
    const file = inputEl && inputEl.files && inputEl.files[0];
    if (!file) return;
    state.uploadingAttachment = true;
    renderAll();
    try {
      const fd = new FormData();
      fd.append("file", file);
      const resp = await fetch("/api/copilot/upload-attachment", { method: "POST", body: fd });
      const data = await resp.json();
      if (!resp.ok) throw new Error(data.detail || `HTTP ${resp.status}`);
      state.pendingAttachment = data;
    } catch (err) {
      alert(`Attachment upload failed: ${err.message}`);
      state.pendingAttachment = null;
    } finally {
      state.uploadingAttachment = false;
      if (inputEl) inputEl.value = "";
      renderAll();
    }
  };

  window.aqCopilotClickFollowup = function (msgIdx, fIdx) {
    const m = state.messages[msgIdx];
    const q = m && Array.isArray(m.followups) ? m.followups[fIdx] : "";
    if (q) window.aqCopilotSendText(q);
  };

  function computeLiveDcf(w, gPct, waccPct) {
    const g0 = Math.min(Math.max(Number(w.growth_pct || 12) / 100.0, -0.2), 0.5);
    const r0 = Math.min(Math.max(Number(w.wacc_pct || 11.5) / 100.0, 0.06), 0.25);
    const g = Math.min(Math.max(Number(gPct) / 100.0, -0.2), 0.5);
    const r = Math.min(Math.max(Number(waccPct) / 100.0, 0.06), 0.25);
    const gRatio = (1.0 + g) / Math.max(1.0 + g0, 0.01);
    const rRatio = (1.0 + r0) / Math.max(1.0 + r, 0.01);
    const pvFcf0 = Array.isArray(w.pv_fcf_0) ? w.pv_fcf_0 : [];
    const pvTv0 = Number(w.pv_tv_0 || 0);
    const shares = Math.max(Number(w.shares_cr || 1), 1e-4);
    const netCash = Number(w.net_cash_cr || 0);
    const isLending = !!w.is_lending_fin;
    const cmp = Number(w.cmp || 0);

    let pv5y = 0;
    for (let i = 0; i < 5; i++) {
      const basePv = Number(pvFcf0[i] || 0);
      pv5y += basePv * Math.pow(gRatio, i + 1) * Math.pow(rRatio, i + 1);
    }
    const pvTv = pvTv0 * Math.pow(gRatio, 5) * Math.pow(rRatio, 5);
    const ev = pv5y + pvTv;
    const eq = isLending ? Math.max(ev, shares * 10.0) : Math.max(ev + netCash, shares * 10.0);
    const fairValue = eq / shares;
    const mosPct = fairValue > 0 && cmp > 0 ? ((fairValue - cmp) / fairValue) * 100.0 : 0;
    const vsCmpPct = fairValue > 0 && cmp > 0 ? ((fairValue - cmp) / cmp) * 100.0 : 0;
    return { fairValue, mosPct, vsCmpPct };
  }

  function computeGordonEv(fcf0, gPct, waccPct, tgPct, horizon) {
    const g = gPct / 100.0;
    const r = Math.max(waccPct / 100.0, (tgPct + 1.0) / 100.0);
    const tg = tgPct / 100.0;
    let pvFcf = 0;
    let fcf = fcf0;
    for (let t = 1; t <= horizon; t++) {
      fcf = fcf * (1.0 + g);
      pvFcf += fcf / Math.pow(1.0 + r, t);
    }
    const tv = (fcf * (1.0 + tg)) / (r - tg);
    const pvTv = tv / Math.pow(1.0 + r, horizon);
    return pvFcf + pvTv;
  }

  function solveImpliedFcfCagr(fcf0, targetEv, waccPct, tgPct, horizon) {
    if (fcf0 <= 0 || targetEv <= 0) return null;
    let lo = -25.0;
    let hi = 60.0;
    if (computeGordonEv(fcf0, hi, waccPct, tgPct, horizon) < targetEv) return ">60%";
    if (computeGordonEv(fcf0, lo, waccPct, tgPct, horizon) > targetEv) return "<-25%";
    for (let i = 0; i < 40; i++) {
      const mid = (lo + hi) / 2.0;
      const ev = computeGordonEv(fcf0, mid, waccPct, tgPct, horizon);
      if (ev < targetEv) lo = mid;
      else hi = mid;
    }
    return `${((lo + hi) / 2.0).toFixed(2)}%`;
  }

  function getBaseFcf0(w) {
    const direct = Number(w.base_fcf_cr || 0);
    if (direct > 0) return direct;
    const pvFcf0 = Array.isArray(w.pv_fcf_0) ? w.pv_fcf_0 : [];
    const p1 = Number(pvFcf0[0] || 0);
    if (p1 <= 0) return 0;
    const g0 = Number(w.growth_pct || 12) / 100.0;
    const r0 = Number(w.wacc_pct || 11.5) / 100.0;
    return (p1 * (1.0 + r0)) / Math.max(1.0 + g0, 0.01);
  }

  function renderFcfScenarioTableHtml(w, gPct, waccPct, horizon) {
    const fcf0 = getBaseFcf0(w);
    const shares = Math.max(Number(w.shares_cr || 0), 0);
    const cmp = Number(w.cmp || 0);
    if (fcf0 <= 0 || shares <= 0) return "";
    const netCash = !!w.is_lending_fin ? 0 : Number(w.net_cash_cr || 0);
    const baseTg = Math.min(Math.max(Number(w.terminal_growth_pct || 4.5), 2.5), 5.5);
    const h = Number(horizon) === 10 ? 10 : 5;
    const cases = [
      { key: "bear", label: "Bear Case", color: "#f87171", g: Math.max(0, gPct - 5.0), w: Math.min(20, waccPct + 1.0), tg: Math.max(2.0, baseTg - 0.5) },
      { key: "base", label: "Base Case", color: "#38bdf8", g: gPct, w: waccPct, tg: baseTg },
      { key: "bull", label: "Bull Case", color: "#34d399", g: Math.min(40, gPct + 5.0), w: Math.max(7.0, waccPct - 1.0), tg: Math.min(6.0, baseTg + 0.5) },
    ];
    const targetEv = cmp > 0 ? Math.max(cmp * shares - netCash, 1) : 0;
    const cols = cases.map((c) => {
      const safeTg = Math.min(c.tg, c.w - 1.0);
      const ev = computeGordonEv(fcf0, c.g, c.w, safeTg, h);
      const eq = Math.max(ev + netCash, 0);
      const iv = eq / shares;
      const up = cmp > 0 ? ((iv - cmp) / cmp) * 100.0 : 0;
      const imp = targetEv > 0 ? solveImpliedFcfCagr(fcf0, targetEv, c.w, safeTg, h) : null;
      return { ...c, tg: safeTg, ev, eq, iv, up, imp };
    });
    const fmtCr = (v) => `₹${Math.round(v).toLocaleString("en-IN")} Cr`;
    const fmtP = (v) => `₹${v.toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
    const bCls = (c) => (c.key === "base" ? ' class="aq-base-col"' : "");
    const gordonBaseIv = cols[1].iv;
    const exitBaseFv = Number(w.base_fair_value || computeLiveDcf(w, gPct, waccPct).fairValue || 0);
    const readBothHtml = (cmp > 0 && exitBaseFv > 0 && gordonBaseIv > 0) ? (() => {
      const lo = Math.min(gordonBaseIv, exitBaseFv);
      const hi = Math.max(gordonBaseIv, exitBaseFv);
      const verdict = cmp < lo
        ? `<span style="color:#10b981;font-weight:700;">🟢 CMP (₹${Math.round(cmp).toLocaleString("en-IN")}) is below both</span> — undervalued on both cash flow and market multiple.`
        : (cmp > hi
          ? `<span style="color:#ef4444;font-weight:700;">🔴 CMP (₹${Math.round(cmp).toLocaleString("en-IN")}) is above both</span> — stretched under both methods (Aligned Bearish).`
          : `<span style="color:#d97706;font-weight:700;">🟡 CMP (₹${Math.round(cmp).toLocaleString("en-IN")}) sits between both</span> — fair only if the quality exit multiple holds.`);
      return `<div style="padding:8px 10px;border-top:1px solid rgba(148,163,184,0.22);font-size:11px;line-height:1.45;background:rgba(148,163,184,0.06);">
        <div style="font-size:10px;font-weight:800;text-transform:uppercase;letter-spacing:0.04em;opacity:0.75;margin-bottom:3px;">How to Read Both Together</div>
        <div>• <strong>Gordon Growth (${h}Y): ₹${Math.round(gordonBaseIv).toLocaleString("en-IN")}</strong> — conservative pure cash-flow floor (no premium multiple).</div>
        <div>• <strong>Exit Multiple (Base): ₹${Math.round(exitBaseFv).toLocaleString("en-IN")}</strong> — market-anchored fair value (assumes quality multiple holds).</div>
        <div>• ${verdict}</div>
      </div>`;
    })() : "";
    return `<table class="aq-cp-ftbl">
      <thead>
        <tr>
          <th class="aq-mcol">Metric / Assumption</th>
          ${cols.map((c) => `<th${bCls(c)} style="color:${c.color};">${c.key === "bear" ? "🐻 " : c.key === "base" ? "⚖️ " : "🐂 "}${c.label}</th>`).join("")}
        </tr>
      </thead>
      <tbody>
        <tr><td class="aq-mcol">Assumed ${h}Y FCF CAGR</td>${cols.map((c) => `<td${bCls(c)}>${c.g.toFixed(2)}%</td>`).join("")}</tr>
        <tr><td class="aq-mcol">WACC (Discount Rate)</td>${cols.map((c) => `<td${bCls(c)}>${c.w.toFixed(1)}%</td>`).join("")}</tr>
        <tr><td class="aq-mcol">Terminal Growth Rate</td>${cols.map((c) => `<td${bCls(c)}>${c.tg.toFixed(1)}%</td>`).join("")}</tr>
        <tr class="aq-grp-sep"><td class="aq-mcol">Implied Enterprise Value</td>${cols.map((c) => `<td${bCls(c)}>${fmtCr(c.ev)}</td>`).join("")}</tr>
        <tr><td class="aq-mcol">Implied Equity Value</td>${cols.map((c) => `<td${bCls(c)}>${fmtCr(c.eq)}</td>`).join("")}</tr>
        <tr class="aq-iv-row"><td class="aq-mcol">Intrinsic Value / Share</td>${cols.map((c) => `<td${bCls(c)} style="color:${c.color};">${fmtP(c.iv)}</td>`).join("")}</tr>
        <tr><td class="aq-mcol">Implied Upside / (Downside)</td>${cols.map((c) => `<td${bCls(c)}><span class="aq-cp-ftbl-pill ${c.up >= 0 ? "pos" : "neg"}">${c.up >= 0 ? "+" : ""}${c.up.toFixed(1)}%</span></td>`).join("")}</tr>
        <tr class="aq-hurdle-row"><td class="aq-mcol">Reverse DCF Implied CAGR</td>${cols.map((c) => `<td${bCls(c)} style="font-weight:800;color:#d97706;">${c.imp !== null ? c.imp : "—"}</td>`).join("")}</tr>
      </tbody>
    </table>${readBothHtml}`;
  }

  window.aqCopilotSetDcfHorizon = function (msgIdx, prefix, horizon) {
    const m = state.messages[msgIdx];
    const w = m && m.dcf_widget;
    if (!w) return;
    w._horizon = Number(horizon) === 10 ? 10 : 5;
    const h5 = document.getElementById(`${prefix}-dcf-h5-${msgIdx}`);
    const h10 = document.getElementById(`${prefix}-dcf-h10-${msgIdx}`);
    const hSub = document.getElementById(`${prefix}-dcf-hsub-${msgIdx}`);
    const gLbl = document.getElementById(`${prefix}-dcf-glbl-${msgIdx}`);
    if (h5) h5.classList.toggle("active", w._horizon === 5);
    if (h10) h10.classList.toggle("active", w._horizon === 10);
    if (hSub) hSub.textContent = `${w._horizon}Y Gordon Growth TV (headline above uses Exit Multiple)`;
    if (gLbl) gLbl.textContent = `${w._horizon}Y Growth Rate`;
    const gCur = w._cur_growth !== undefined ? Number(w._cur_growth) : Number(w.growth_pct || 12);
    const wCur = w._cur_wacc !== undefined ? Number(w._cur_wacc) : Number(w.wacc_pct || 11.5);
    const tblEl = document.getElementById(`${prefix}-dcf-tbl-${msgIdx}`);
    if (tblEl) tblEl.innerHTML = renderFcfScenarioTableHtml(w, gCur, wCur, w._horizon);
  };

  window.aqCopilotSlideDcf = function (msgIdx, prefix) {
    const m = state.messages[msgIdx];
    const w = m && m.dcf_widget;
    if (!w) return;
    const gEl = document.getElementById(`${prefix}-dcf-gr-${msgIdx}`);
    const wEl = document.getElementById(`${prefix}-dcf-wr-${msgIdx}`);
    if (!gEl || !wEl) return;
    const gPct = parseFloat(gEl.value);
    const waccPct = parseFloat(wEl.value);
    w._cur_growth = gPct;
    w._cur_wacc = waccPct;
    const calc = computeLiveDcf(w, gPct, waccPct);
    const fvEl = document.getElementById(`${prefix}-dcf-fv-${msgIdx}`);
    const mosEl = document.getElementById(`${prefix}-dcf-mos-${msgIdx}`);
    const gValEl = document.getElementById(`${prefix}-dcf-gval-${msgIdx}`);
    const wValEl = document.getElementById(`${prefix}-dcf-wval-${msgIdx}`);
    const tblEl = document.getElementById(`${prefix}-dcf-tbl-${msgIdx}`);
    if (fvEl) fvEl.textContent = `₹${Math.round(calc.fairValue).toLocaleString("en-IN")}`;
    if (mosEl) {
      const sign = calc.vsCmpPct >= 0 ? "+" : "";
      mosEl.textContent = `${sign}${calc.vsCmpPct.toFixed(1)}% vs CMP`;
      mosEl.title = calc.mosPct >= 0
        ? `Margin of Safety: +${calc.mosPct.toFixed(1)}% (relative to Fair Value)`
        : `CMP is ${Math.abs(calc.mosPct).toFixed(1)}% above Fair Value`;
      mosEl.className = `aq-cp-dcf-mos ${calc.vsCmpPct >= 0 ? "pos" : "neg"}`;
    }
    if (gValEl) gValEl.textContent = `${gPct.toFixed(1)}%`;
    if (wValEl) wValEl.textContent = `${waccPct.toFixed(2)}%`;
    if (tblEl) tblEl.innerHTML = renderFcfScenarioTableHtml(w, gPct, waccPct, Number(w._horizon) === 10 ? 10 : 5);
  };

  window.aqCopilotResetDcf = function (msgIdx, prefix) {
    const m = state.messages[msgIdx];
    const w = m && m.dcf_widget;
    if (!w) return;
    w._cur_growth = w.growth_pct;
    w._cur_wacc = w.wacc_pct;
    const gEl = document.getElementById(`${prefix}-dcf-gr-${msgIdx}`);
    const wEl = document.getElementById(`${prefix}-dcf-wr-${msgIdx}`);
    if (gEl) gEl.value = w.growth_pct;
    if (wEl) wEl.value = w.wacc_pct;
    window.aqCopilotSlideDcf(msgIdx, prefix);
  };

  window.aqCopilotToggleWatchdogChip = async function (msgIdx, cIdx) {
    const m = state.messages[msgIdx];
    const chip = m && Array.isArray(m.watchdog_chips) ? m.watchdog_chips[cIdx] : null;
    if (!chip || chip._busy) return;
    chip._busy = true;
    renderAll();
    try {
      if (chip.armed_id) {
        const resp = await fetch("/api/copilot/watchdog-chip/disarm", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ kind: chip.kind, id: String(chip.armed_id) }),
        });
        if (resp.ok) {
          chip.armed_id = null;
        }
      } else {
        const resp = await fetch("/api/copilot/watchdog-chip/arm", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ kind: chip.kind, payload: chip.payload || {} }),
        });
        if (resp.ok) {
          const res = await resp.json();
          if (res && res.id) chip.armed_id = String(res.id);
        }
      }
    } catch (_e) {
    } finally {
      chip._busy = false;
      saveMessages(state.messages);
      syncThreadToServer();
      renderAll();
    }
  };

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

  window.aqCopilotTogglePin = function () {
    state.drawerPinned = !state.drawerPinned;
    const drawer = document.getElementById("aq-copilot-drawer");
    const btn = document.getElementById("aq-cp-pin-btn");
    if (drawer) drawer.classList.toggle("pinned", state.drawerPinned);
    if (btn) btn.classList.toggle("active", state.drawerPinned);
  };

  window.aqCopilotToggleExpand = function () {
    state.drawerExpanded = !state.drawerExpanded;
    const drawer = document.getElementById("aq-copilot-drawer");
    const btn = document.getElementById("aq-cp-expand-btn");
    if (drawer) drawer.classList.toggle("expanded", state.drawerExpanded);
    if (btn) {
      btn.classList.toggle("active", state.drawerExpanded);
      btn.textContent = state.drawerExpanded ? "🗗 Restore" : "⛶ Expand";
    }
  };

  function initDrawerResizer() {
    const resizer = document.getElementById("aq-cp-drawer-resizer");
    const panel = document.getElementById("aq-cp-drawer-panel");
    if (!resizer || !panel) return;
    try {
      const savedW = Number(localStorage.getItem("aq_copilot_drawer_width"));
      if (savedW >= 420 && savedW <= 1120) {
        panel.style.setProperty("--aq-cp-drawer-w", `${savedW}px`);
      }
    } catch (_e) {}

    let dragging = false;
    resizer.addEventListener("mousedown", function (e) {
      if (state.drawerExpanded) return;
      dragging = true;
      resizer.classList.add("dragging");
      document.body.style.userSelect = "none";
      e.preventDefault();
    });
    window.addEventListener("mousemove", function (e) {
      if (!dragging) return;
      const maxW = Math.min(1120, window.innerWidth - 40);
      const w = Math.max(420, Math.min(maxW, window.innerWidth - e.clientX));
      panel.style.setProperty("--aq-cp-drawer-w", `${w}px`);
    });
    window.addEventListener("mouseup", function () {
      if (!dragging) return;
      dragging = false;
      resizer.classList.remove("dragging");
      document.body.style.userSelect = "";
      const w = parseInt(panel.style.getPropertyValue("--aq-cp-drawer-w"), 10);
      if (w) {
        try { localStorage.setItem("aq_copilot_drawer_width", String(w)); } catch (_e) {}
      }
    });
  }

  function renderSpotlight() {
    const root = document.getElementById("aq-cp-spot-root");
    const ctxEl = document.getElementById("aq-cp-spot-ctx");
    if (!root) return;

    if (ctxEl) {
      ctxEl.innerHTML = state.activeSymbol
        ? `<span class="aq-cp-ctx-pill">Context: <strong>${escHtml(state.activeSymbol)}</strong></span>`
        : `<span class="aq-cp-ctx-pill generic">Global Mode</span>`;
    }

    const sym = state.activeSymbol || "POLYCAB";
    const quickChips = [
      { label: "☀️ Morning Briefing", prompt: "Give me my morning portfolio & market briefing." },
      { label: "🏛️ FII Early Buys", prompt: "Run get_smart_money_fii_dii(mode='fii', opportunity_filter='EARLY', limit=10)." },
      { label: `⚖️ ${sym} Reverse DCF`, prompt: `Run Reverse DCF for ${sym} and summarize implied growth & 5Y targets.` },
      { label: "🌊 Sector Radar", prompt: "Run get_sector_radar(limit_per_sector=4) and highlight leading vs lagging sectors." },
    ];

    const lastUser = [...state.messages].reverse().find((m) => m.role === "user");
    const lastIdx = state.messages.length - 1;
    const lastMsg = state.messages[lastIdx];

    let resultHtml = "";
    if (state.spotlightHasTurn) {
      if (lastUser) {
        resultHtml += `<div class="aq-cp-msg-row user"><div class="aq-cp-bubble user">${escHtml(lastUser.text)}</div></div>`;
      }
      if (state.loading) {
        resultHtml += buildLiveTickerHtml();
      } else if (lastMsg && lastMsg.role === "assistant") {
        const fups = Array.isArray(lastMsg.followups) ? lastMsg.followups : [];
        const fupHtml = fups.length
          ? `<div class="aq-cp-followups"><div class="aq-cp-followups-lbl">💡 Suggested Follow-ups</div><div class="aq-cp-followups-list">${fups
              .map((q, fIdx) => `<button type="button" class="aq-cp-followup-pill" onclick="window.aqCopilotClickFollowup(${lastIdx}, ${fIdx})">${escHtml(q)}</button>`)
              .join("")}</div></div>`
          : "";
        resultHtml += `<div class="aq-cp-msg-row assistant"><div class="aq-cp-bubble assistant"><div class="aq-cp-md">${renderMarkdown(lastMsg.text)}</div>${fupHtml}</div></div>`;
      }
    }

    const prevInput = document.getElementById("aq-cp-spot-input");
    const draft = prevInput ? prevInput.value : "";

  function renderHistoryMenuHtml(prefix, extraStyle) {
    if (!state.historyOpen) return "";
    const styleAttr = extraStyle ? ` style="${extraStyle}"` : "";
    const rowsHtml = state.threadsList.length
      ? state.threadsList
          .map((t) => {
            const tid = escHtml(t.id);
            const isPinned = Number(t.is_pinned) === 1;
            const isRenaming = state.renamingThreadId === t.id;
            const menuOpen = state.historyMenuId === t.id;
            const inputId = `${prefix}-rename-${t.id}`;
            if (isRenaming) {
              return `<div class="aq-cp-history-item ${t.id === state.threadId ? "active" : ""} ${isPinned ? "pinned" : ""}" onclick="event.stopPropagation()">
                <div class="aq-cp-history-rename-row">
                  <input type="text" class="aq-cp-history-rename-input" id="${escHtml(inputId)}" value="${escHtml(state.renameDraft)}" maxlength="80" oninput="window.aqCopilotRenameDraftInput(this.value)" onkeydown="if(event.key==='Enter'){event.preventDefault();window.aqCopilotCommitRename('${tid}','${escHtml(inputId)}');}else if(event.key==='Escape'){event.preventDefault();window.aqCopilotCancelRename();}" />
                  <button type="button" class="aq-cp-history-rename-act" title="Save title" onclick="event.stopPropagation(); window.aqCopilotCommitRename('${tid}','${escHtml(inputId)}')">✓</button>
                  <button type="button" class="aq-cp-history-rename-act cancel" title="Cancel" onclick="event.stopPropagation(); window.aqCopilotCancelRename()">✕</button>
                </div>
              </div>`;
            }
            return `<div class="aq-cp-history-item ${t.id === state.threadId ? "active" : ""} ${isPinned ? "pinned" : ""}" onclick="window.aqCopilotLoadThread('${tid}')">
              <div style="min-width:0; flex:1;">
                <div class="aq-cp-history-title">${isPinned ? "📌 " : ""}${escHtml(t.title)}</div>
                <div class="aq-cp-history-meta">${t.active_symbol ? `${escHtml(t.active_symbol)} · ` : ""}${t.message_count || 0} msgs · ${escHtml(t.updated_at || "")}</div>
              </div>
              <button type="button" class="aq-cp-history-more-btn" title="Thread options" onclick="event.stopPropagation(); window.aqCopilotToggleThreadMenu('${tid}')">⋮</button>
              ${menuOpen ? `
                <div class="aq-cp-thread-actions-menu" onclick="event.stopPropagation()">
                  <button type="button" class="aq-cp-thread-action-btn" onclick="window.aqCopilotTogglePin('${tid}')">${isPinned ? "📌 Unpin" : "📌 Pin"}</button>
                  <button type="button" class="aq-cp-thread-action-btn" onclick="window.aqCopilotStartRename('${tid}','${escHtml(prefix)}')">✏️ Rename</button>
                  <button type="button" class="aq-cp-thread-action-btn danger" onclick="window.aqCopilotDeleteThread('${tid}')">🗑️ Delete</button>
                </div>
              ` : ""}
            </div>`;
          })
          .join("")
      : `<div style="font-size:12px; color:#94a3b8; padding:8px;">No saved research threads yet. Ask a question to save automatically!</div>`;
    return `
      <div class="aq-cp-history-menu"${styleAttr} onclick="event.stopPropagation()">
        <div class="aq-cp-history-hdr">
          <span>Saved Research Threads</span>
          <button type="button" class="aq-cp-history-del" onclick="window.aqCopilotToggleHistory('${escHtml(prefix)}')">✕</button>
        </div>
        ${rowsHtml}
      </div>
    `;
  }

    root.innerHTML = `
      <div class="aq-cp-composer" style="position:relative;">
        <textarea id="aq-cp-spot-input" rows="2" placeholder="Ask anything about Indian stocks, portfolio, sectors, or type a quick query..." onkeydown="if(event.key==='Enter'&&!event.shiftKey){event.preventDefault();window.aqCopilotSpotSend();}">${escHtml(draft)}</textarea>
        ${buildThinkingSelectorHtml("spot", false)}
        <button type="button" class="aq-cp-send-btn" ${state.loading ? "disabled" : ""} onclick="window.aqCopilotSpotSend()">${state.loading ? "Running..." : "Ask AI"}</button>
      </div>
      <div class="aq-cp-spot-chips">
        ${quickChips
          .map((c) => `<button type="button" class="aq-cp-spot-chip" data-prompt="${escHtml(c.prompt)}" onclick="window.aqCopilotSpotChip(this.dataset.prompt)">${escHtml(c.label)}</button>`)
          .join("")}
      </div>
      ${resultHtml ? `<div class="aq-cp-thread" style="max-height:48vh;">${resultHtml}</div>` : ""}
    `;
  }

  window.aqCopilotSpotChip = function (promptText) {
    if (state.loading || !promptText) return;
    state.spotlightHasTurn = true;
    _dispatchMessage(promptText);
  };

  window.aqCopilotSpotSend = function () {
    if (state.loading) return;
    const el = document.getElementById("aq-cp-spot-input");
    const msg = el ? el.value.trim() : "";
    if (!msg) return;
    el.value = "";
    state.spotlightHasTurn = true;
    _dispatchMessage(msg);
  };

  window.openApexCopilotSpotlight = function () {
    syncActiveSymbolFromApp();
    state.spotlightOpen = true;
    const modal = document.getElementById("aq-copilot-spotlight");
    if (modal) {
      modal.style.display = "flex";
      renderSpotlight();
      setTimeout(() => {
        const inp = document.getElementById("aq-cp-spot-input");
        if (inp) inp.focus();
      }, 30);
    }
  };

  window.closeApexCopilotSpotlight = function () {
    state.spotlightOpen = false;
    const modal = document.getElementById("aq-copilot-spotlight");
    if (modal) modal.style.display = "none";
  };

  window.aqCopilotSpotlightToDrawer = function () {
    window.closeApexCopilotSpotlight();
    window.openApexCopilotDrawer();
  };

  function _initCopilotApp() {
    initDrawerResizer();
    refreshBriefingBadge();
    renderAll();
    Promise.all([loadThreadsFromServer(true), loadFavoritesFromServer(true)]).then(() => renderAll());
    const pageRoot = document.getElementById("aq-cp-page-root");
    if (pageRoot && typeof IntersectionObserver === "function") {
      new IntersectionObserver((entries) => {
        if (entries.some((e) => e.isIntersecting)) renderContainer("aq-cp-page");
      }).observe(pageRoot);
    }
    let _lastMob = isMobileView();
    window.addEventListener("resize", function () {
      const curMob = isMobileView();
      if (curMob !== _lastMob) {
        _lastMob = curMob;
        renderAll();
      }
    });
    document.addEventListener("click", function () {
      if (state.thinkingMenuOpen) {
        state.thinkingMenuOpen = null;
        if (state.spotlightOpen) renderSpotlight();
        renderAll();
      }
    });
    document.addEventListener("keydown", function (e) {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        if (state.spotlightOpen) window.closeApexCopilotSpotlight();
        else window.openApexCopilotSpotlight();
      } else if (e.key === "Escape") {
        if (state.spotlightOpen) window.closeApexCopilotSpotlight();
        else if (state.drawerOpen && !state.drawerPinned) window.closeApexCopilotDrawer();
      }
    });
    const sidebarBtn = document.getElementById("tab-copilot-btn");
    if (sidebarBtn) {
      sidebarBtn.addEventListener("click", function () {
        if (isMobileView()) {
          if (window.closeMobileSidebar) window.closeMobileSidebar();
          window.openApexCopilotDrawer();
          return;
        }
        if (window.switchTab) window.switchTab("copilot");
        window.initApexCopilotPage();
      });
    }
  }
  if (document.readyState !== "loading") {
    _initCopilotApp();
  } else {
    document.addEventListener("DOMContentLoaded", _initCopilotApp);
  }
})();
