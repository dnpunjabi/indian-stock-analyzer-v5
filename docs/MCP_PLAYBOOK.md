# ApexQuant MCP Playbook & Query Reference

> **34 Tools · 2 Resources · 10 `/` Slash Prompts**
> You don't need to memorize tool names—ask in plain English or pick a `/` prompt. Use this playbook whenever you want copy-pasteable single-tool or multi-tool combo queries.

---

## 1. One-Click `/` Slash Prompts (No Memorization)

Type `/` in Antigravity chat to trigger any of these 10 built-in workflows:

| `/` Prompt | Optional Input | What It Chains Automatically |
| :--- | :--- | :--- |
| `/morning_market_briefing` | — | `audit_portfolio_health` + `get_alerts_summary` + `run_quant_screener` |
| `/stock_deep_dive` | `<SYMBOL>` | `get_full_dossier_context` + `get_vsa_and_delivery_audit` |
| `/portfolio_rebalance_check` | — | `audit_portfolio_health` + `run_quant_screener(bottom_up)` |
| `/idea_hunter` | — | `get_sector_radar` + `run_quant_screener` + `run_11_quant_screener` + `get_smart_money_fii_dii` |
| `/pre_trade_sanity_check` | `<SYMBOL>` | `check_trade_psychology` + `get_11_screener_status` + `get_reverse_dcf` + `get_vsa_and_delivery_audit` |
| `/compare_rivals` | `<SYM1,SYM2,...>` | `compare_stocks_battleground` + `get_reverse_dcf` + `get_returns_and_drawdown` |
| `/tax_and_events_review` | — | `get_portfolio_tax_and_swaps` + `get_events_and_earnings` + `get_alerts_summary` |
| `/smart_money_breakouts` | — | `get_smart_money_fii_dii` + `run_11_quant_screener(vcp)` + `get_confluence_story_and_setups` |
| `/oversold_quality_hunt` | — | `run_nl_rule_scanner(RSI < 35)` + `run_quant_screener(contra)` + `get_reverse_dcf` |
| `/ipo_and_movers_pulse` | — | `get_ipo_tracker` + `get_market_movers` + `get_sector_radar` |

**MCP Resources (Attach Live Context):** `apexquant://portfolio` · `apexquant://alerts`

---

## 2. 40 Multi-Tool Combo Workflows (Copy-Paste Ready)

### A. Daily Market & Morning Routines (1–6)
1. **Morning Command Briefing:**
   > *"Run `audit_portfolio_health`, `get_alerts_summary`, `get_events_and_earnings(days=14)`, and `get_market_movers` to give me today's portfolio P&L, risk flags, triggered alerts, and market breadth."*
2. **Pre-Market / Post-Market WhatsApp Preview + Audit:**
   > *"Preview today's `screener` and `wrapup` digests with `trigger_whatsapp_digest(preview_only=True)` and cross-check any ⭐ portfolio/watchlist stocks mentioned against `get_11_screener_status`."*
3. **Portfolio Movers & News Impact:**
   > *"Fetch my portfolio via `get_portfolio_and_watchlist`, compare against `get_market_movers`, and run `get_stock_catalysts_and_news` on my top gainer and top loser."*
4. **Watchlist Health & Trigger Check:**
   > *"Pull my watchlist (`get_portfolio_and_watchlist`) and active alerts (`get_alerts_summary`), then check which watchlist stocks are within 5% of triggering or already in Stage 2 (`get_11_screener_status`)."*
5. **Earnings Blackout & Corporate Action Guard:**
   > *"Check `get_portfolio_and_watchlist` against `get_events_and_earnings(days=30)` and list every holding/watchlist stock with upcoming splits, dividends, buybacks, or earnings."*
6. **Market Regime & Breadth Check Before Trading:**
   > *"Check `get_market_movers`, `get_sector_radar(limit_per_sector=3)`, and `get_smart_money_and_divergence(window=10)` to tell me whether the market favors aggressive breakouts or defensive cash."*

### B. Idea Discovery & Screening Funnels (7–16)
7. **Top-Down Sector-to-Stock Funnel:**
   > *"Use `get_sector_radar` to find the top 3 strongest sectors over 1M/3M, run `run_quant_screener(strategy='top_down', style='all')` for those sectors, and check `get_reverse_dcf` on the top 3 picks."*
8. **Smart Money + Technical Breakout Confluence:**
   > *"Cross-reference `get_smart_money_fii_dii(mode='fii', opportunity_filter='EARLY')` with `run_11_quant_screener(screener='vcp')` and `run_11_quant_screener(screener='weinstein_stage2')` to find stocks where FII buying meets a live breakout."*
9. **Both-Buying Institutional Accumulation + VSA Check:**
   > *"Run `get_smart_money_fii_dii(mode='both', opportunity_filter='ALL', limit=20)`, pick the top 3 by opportunity score, and verify accumulation with `get_vsa_and_delivery_audit`."*
10. **Watchlist-to-Buy Funnel:**
    > *"Pull my watchlist (`get_portfolio_and_watchlist`), run `run_quant_screener(strategy='hybrid', style='all', limit=50)` and `run_11_quant_screener(screener='multi_confluence')`, and show which watchlist stocks qualify right now."*
11. **Oversold Quality Mean-Reversion Hunt:**
    > *"Run `run_nl_rule_scanner(prompt='Scan for mid-cap stocks with RSI below 35')`, filter for `ApexScore >= 65`, and run `get_reverse_dcf` + `get_vsa_and_delivery_audit` on the top 3 to avoid value traps."*
12. **GARP (Growth at a Reasonable Price) Filter:**
    > *"Run `run_quant_screener(strategy='bottom_up', style='growth', limit=20)` and `run_rule_scan(rating_class='Strong Buy', limit=20)`, then check `get_reverse_dcf` on the overlapping names with lowest P/E."*
13. **Deep Value + Pristine Cash Flow Hunt:**
    > *"Run `run_quant_screener(strategy='hybrid', style='value', limit=15)` and verify 5Y CFO/PAT > 90% and Bear-Case downside using `get_reverse_dcf` for the top 5."*
14. **Multi-Vector Confluence vs. Fundamentals Audit:**
    > *"Fetch top 5 setups via `get_confluence_story_and_setups(limit=5)` and cross-check their P&L growth (`get_stock_financials_screener(section='profit_loss')`) and Reverse DCF (`get_reverse_dcf`)."*
15. **Pocket Pivot + Delivery Shocker Stealth Accumulation:**
    > *"Run `run_11_quant_screener(screener='pocket_pivot')` alongside `run_technical_scans()` (delivery shockers), and audit the top 3 matches with `get_vsa_and_delivery_audit`."*
16. **Custom & External Screener.in Validation:**
    > *"List my saved screens (`get_saved_custom_screens`) and external Screener.in screens (`get_external_screener_screens`), then run `get_11_screener_status` + `get_reverse_dcf` on the top candidates."*

### C. Single-Stock Research & Pre-Trade Validation (17–24)
17. **Complete 360° Stock Deep Dive:**
    > *"For `POLYCAB`, combine `get_full_dossier_context`, `get_vsa_and_delivery_audit`, `get_stock_catalysts_and_news`, and `get_returns_and_drawdown` into a complete institutional memo."*
18. **Pre-Trade Behavioral & Risk Sanity Check:**
    > *"Before I buy `FINCABLES` for a swing trade, run `check_trade_psychology(symbol='FINCABLES', action='BUY', horizon='swing')`, `get_11_screener_status`, `get_vsa_and_delivery_audit`, and `get_events_and_earnings(symbol='FINCABLES')`."*
19. **Accounting Integrity & Cash Conversion Audit:**
    > *"For `BOSCHLTD`, combine `get_stock_financials_screener(section='cash_flow')`, `get_stock_financials_screener(section='ratios')`, and `get_reverse_dcf` to audit CFO/EBITDA, Cash Conversion Cycle, ROCE trend, and 5Y CFO/PAT."*
20. **Quarterly Momentum & Margin Inflection Check:**
    > *"Pull `get_stock_financials_screener(symbol='MCX', section='quarterly', live_refresh=True)` and `get_stock_financials_screener(symbol='MCX', section='profit_loss')` alongside `run_rule_scan(symbol='MCX')` to check margin expansion vs. fuzzy rating."*
21. **Balance Sheet Safety & Debt Stress Check:**
    > *"Combine `get_stock_financials_screener(symbol='RVNL', section='balance_sheet')` with `get_stock_profile_summary('RVNL')` (Altman-Z, Piotroski, Interest Coverage) and `get_returns_and_drawdown('RVNL')`."*
22. **Valuation Reality Check (Standard DCF vs. Reverse DCF):**
    > *"Compare `get_stock_profile_summary('POLYCAB')` (Standard DCF & MoS) against `get_reverse_dcf('POLYCAB')` (Implied EPS Growth & Bear/Base/Bull CAGR) and explain the gap."*
23. **Drawdown & Crash Recovery Profile:**
    > *"Run `get_returns_and_drawdown('POLYCAB', period='5y')`, `run_rule_scan('POLYCAB')`, and `get_vsa_and_delivery_audit('POLYCAB')` to see if the current drawdown is normal consolidation or Stage 4 distribution."*
24. **Confluence Investment Committee Memo + PDF Export:**
    > *"Run `get_confluence_story_and_setups(symbol='INDHOTEL')`, `get_full_dossier_context('INDHOTEL')`, and generate the 6-page PDF via `generate_stock_dossier_pdf('INDHOTEL', format='full')`."*

### D. Peer Comparison & Sector Rotation (25–30)
25. **Rival Battleground Showdown:**
    > *"Run `compare_stocks_battleground('POLYCAB,KEI,FINCABLES,RRKABEL')`, plus `get_reverse_dcf` and `get_returns_and_drawdown` on the top 2 to pick the best risk-adjusted compounder."*
26. **Peer Valuation & Margin Spread:**
    > *"Fetch `get_stock_financials_screener('POLYCAB', section='all', live_refresh=True)` for its peer list, then run `compare_stocks_battleground` and `get_11_quant_screener` status on the top 3 peers."*
27. **Bearish Sector Rotation Exit Check:**
    > *"Check `get_sector_radar()` for the weakest sectors, cross-check which of my holdings (`get_portfolio_and_watchlist`) sit in lagging sectors, and audit them with `check_trade_psychology(action='SELL')`."*
28. **52-Week High Leaders vs. Valuation Cushion:**
    > *"Take the Near 52W High leaders from `run_technical_scans()` and run `get_reverse_dcf` on the top 5 to see which breakouts still have reasonable implied growth."*
29. **Golden Crossover + Fundamental Quality Filter:**
    > *"Pull Golden Crossovers from `run_technical_scans()` and cross-check the top 5 with `get_stock_profile_summary` and `run_rule_scan`."*
30. **Index Divergence + RS New High Institutional Leaders:**
    > *"Combine `get_smart_money_and_divergence(window=20)` with `run_11_quant_screener(screener='rs_line_new_high')` to find stocks making relative-strength highs during index pullbacks."*

### E. Portfolio Management, Tax & IPOs (31–36)
31. **Portfolio Risk, Tax-Loss Harvesting & Swap Execution Plan:**
    > *"Run `audit_portfolio_health()` and `get_portfolio_tax_and_swaps(include_transactions=False)` to match my red-flag holdings with LTCG/STCG tax-harvesting losses and same-sector Fuzzy Swaps."*
32. **Verify Suggested Fuzzy Swaps Before Switching:**
    > *"Take the top 3 `swap_recommendations` from `get_portfolio_tax_and_swaps()` and run `compare_stocks_battleground` + `get_reverse_dcf` on each current-vs-suggested pair."*
33. **Concentration & Position Sizing Audit:**
    > *"Run `audit_portfolio_health()`, identify my top 5 holdings by `weight_pct`, and run `get_11_screener_status` + `get_vsa_and_delivery_audit` on each to check for concentration risk in Stage 3/4 stocks."*
34. **Upcoming IPO Quality & GMP Triage:**
    > *"Run `get_ipo_tracker(include_upcoming=True, limit=20)` and cross-check the sector strength of the top GMP bidding-open IPOs using `get_sector_radar()`."*
35. **Recent IPO Post-Listing Breakout Hunt:**
    > *"Get the highest-scoring recent IPOs from `get_ipo_tracker(signal='buy', limit=15)` and run `get_11_screener_status` + `get_vsa_and_delivery_audit` on the top 3 to catch post-listing bases."*
36. **Long-Term Compounder Portfolio Stress Test:**
    > *"For my 3 oldest holdings in `get_portfolio_tax_and_swaps(include_transactions=True)`, run `get_returns_and_drawdown` and `get_stock_financials_screener(section='profit_loss')` to verify multi-year compounding is intact."*

### F. Research-to-Action & Housekeeping Loops (37–40)
37. **Screener Discovery → Watchlist + Pullback Alert:**
    > *"Find the top Value/Growth pick from `run_quant_screener(strategy='hybrid', style='all', limit=5)`, check its pivot/support in `get_11_screener_status`, add it with `add_to_watchlist`, and set a pullback alert with `create_price_alert`."*
38. **Pre-Trade Stop-Loss & Target Alert Setup:**
    > *"Run `get_11_screener_status('FINCABLES')` to get its exact `stop_loss` and `pivot_price`, then create two alerts using `create_price_alert` (one for stop-loss breach, one for breakout above pivot)."*
39. **Audit & Cleanup Stale Alerts / Watchlist:**
    > *"List all alerts (`get_alerts_summary`), watchlist items (`get_portfolio_and_watchlist`), and recent MCP actions (`get_mcp_audit_log`), and remove any triggered/obsolete test alerts with `delete_price_alert`."*
40. **End-to-End Committee Pack (Memo + PDF + Digest):**
    > *"Run `get_full_dossier_context('BOSCHLTD')`, `get_events_and_earnings(symbol='BOSCHLTD')`, generate the 1-page tear sheet via `generate_stock_dossier_pdf('BOSCHLTD', format='tearsheet')`, and preview today's digest via `trigger_whatsapp_digest(preview_only=True)`."*

---

## 3. All 34 Tools — Quick Examples Reference

### Valuation, Financials & Dossiers
1. **`get_reverse_dcf(symbol)`**
   - *"Check the 5Y Reverse DCF, CFO/PAT cash realization, and Bear/Base/Bull CAGR for `POLYCAB`."*
   - *"Compare the implied 5Y EPS growth hurdle of `BOSCHLTD` vs `MCX`."*
2. **`get_stock_profile_summary(symbol)`**
   - *"Show cached fundamentals, Standard DCF, Altman-Z, Piotroski, and shareholding for `FINCABLES`."*
3. **`get_full_dossier_context(symbol)`**
   - *"Fetch the complete dossier context (Profile + DCF + Reverse DCF + Stage 1–4) for `POLYCAB`."*
4. **`get_stock_financials_screener(symbol, section='all', live_refresh=False)`**
   - *"Get `POLYCAB` annual `profit_loss` and `cash_flow` with `live_refresh=True`."*
   - *"Show `BSOFT` latest `quarterly` results and `ratios`."*
5. **`generate_stock_dossier_pdf(symbol, format='full', force_refresh=False)`**
   - *"Generate the 6-page `full` dossier PDF for `POLYCAB`."*
   - *"Generate the 1-page `tearsheet` PDF for `BOSCHLTD`."*

### Quant Screeners, Rules & Technicals
6. **`run_quant_screener(strategy='hybrid', universe='all', style='all', limit=20)`**
   - *"Run `bottom_up` + `growth` quant screener for top 10 stocks."*
   - *"Find `large`-cap `value` stocks in `hybrid` strategy."*
7. **`get_11_screener_status(symbol)`**
   - *"Check all 11 quant screeners, Stage 1–4, 30W MA slope, and CANSLIM for `POLYCAB`."*
8. **`run_11_quant_screener(screener='multi_confluence', limit=25)`**
   - *"Show the top 15 `multi_confluence` leaderboard stocks."*
   - *"Run the `weinstein_stage2` and `vcp` screeners across the universe."*
9. **`run_rule_scan(symbol='', min_score=-100.0, rating_class='ALL', limit=20)`**
   - *"Run the Fuzzy Logic rule scan for `POLYCAB`."*
   - *"List the top 15 `Strong Buy` stocks from `run_rule_scan`."*
10. **`run_nl_rule_scanner(prompt='', condition_type='', operator='<', value='', universe='all', limit=25)`**
    - *"Scan for mid-cap stocks with RSI below 35 using `run_nl_rule_scanner`."*
    - *"Run `COMBO_VALUE_REVERSAL` across `large`-cap stocks."*
11. **`get_saved_custom_screens()`**
    - *"List all custom screens saved in my ApexQuant Custom Screens Builder."*
12. **`get_external_screener_screens(screen_id='', page=1)`**
    - *"List my saved Screener.in custom screens (or preview `screen_id`)."*
13. **`run_technical_scans(limit_per_category=15)`**
    - *"Show today's 52W high breakouts, volume shockers, delivery shockers, and golden crossovers."*
14. **`get_confluence_story_and_setups(symbol='', limit=5)`**
    - *"Show the top 5 multi-screener confluence setups."*
    - *"Generate the Confluence Investment Committee Memo for `ACE`."*

### Smart Money, Market, Sector & IPOs
15. **`get_smart_money_fii_dii(mode='fii', min_delta=0.5, opportunity_filter='ALL', limit=25)`**
    - *"Show top 10 `EARLY` `fii` buying opportunities."*
    - *"Show stocks where `both` FII and DII increased stake by >= 1.0%."*
16. **`get_smart_money_and_divergence(window=10, limit=20)`**
    - *"Check 10-day Index Divergence Radar and top VCP/CANSLIM setups."*
17. **`get_vsa_and_delivery_audit(symbol)`**
    - *"Check VSA pattern, delivery Z-score, POC, and bulk deals for `POLYCAB`."*
18. **`get_market_movers()`**
    - *"Show today's top gainers, losers, indices, and market breadth."*
19. **`get_sector_radar(limit_per_sector=5)`**
    - *"Rank Indian market sectors by 1M/3M strength and show top 3 stocks per sector."*
20. **`get_ipo_tracker(symbol='', include_upcoming=True, signal='', limit=20)`**
    - *"Show upcoming/bidding-open IPOs and top recent `buy`-signal IPOs."*
    - *"Check IPO tracker details for `LENSKART`."*

### Comparison, Events, Catalysts & Performance
21. **`compare_stocks_battleground(symbols)`**
    - *"Compare `POLYCAB,KEI,FINCABLES` head-to-head."*
22. **`get_events_and_earnings(symbol='', days=30, event_type='')`**
    - *"Show upcoming corporate events, splits, and earnings for the next 30 days."*
    - *"Check upcoming events for `BOSCHLTD`."*
23. **`get_stock_catalysts_and_news(symbol, timeframe='7d', force_refresh=False)`**
    - *"Get 30-day material catalysts and AI news overview for `POLYCAB`."*
24. **`get_returns_and_drawdown(symbol, period='5y', amount=100000.0, start_date='2021-01-01')`**
    - *"Check 1Y relative strength vs Nifty 50, 5Y max drawdown, and CAGR for `POLYCAB`."*
25. **`check_trade_psychology(symbol, action='BUY', horizon='swing', price=0.0)`**
    - *"Run TradePsych behavioral audit before buying `POLYCAB` (`swing`)."*

### Portfolio, Tax, Alerts, Digests & Actions
26. **`get_portfolio_and_watchlist()`**
    - *"Show my current portfolio holdings and watchlist items."*
27. **`audit_portfolio_health()`**
    - *"Run a full portfolio health audit with weights, DCF MoS, Piotroski/Altman-Z, and risk flags."*
28. **`get_portfolio_tax_and_swaps(include_transactions=False)`**
    - *"Show my STCG/LTCG tax report, tax-loss harvesting candidates, and Fuzzy Swaps."*
29. **`get_alerts_summary()`**
    - *"List all active and triggered alerts."*
30. **`add_to_watchlist(symbol, watchlist_id=1)`**
    - *"Add `ACE` to my ApexQuant watchlist."*
31. **`remove_from_watchlist(symbol, watchlist_id=1)`**
    - *"Remove `ACE` from my watchlist."*
32. **`create_price_alert(symbol, condition_type='PRICE', operator='<=', value=0.0)`**
    - *"Create a price alert for `POLYCAB` when `PRICE <= 7000`."*
33. **`delete_price_alert(alert_id)`**
    - *"Delete alert `79961c75`."*
34. **`trigger_whatsapp_digest(digest_type='screener', preview_only=True)`** / **`get_mcp_audit_log(limit=20)`**
    - *"Preview the `screener` WhatsApp digest (`preview_only=True`) and show recent `get_mcp_audit_log` entries."*

---

## 4. Verified Battle-Tested Prompts (Exact Prompts Tested Live)

### Portfolio, Watchlist & Health Audit
- *"Use ApexQuant to show my complete portfolio summary (total invested, current value, overall P&L %, daily change) and list all holdings with quantity, avg price, CMP, and P&L %."*
- *"Use ApexQuant to list all stocks currently in my watchlist along with their sector, added price, and added date."*
- *"Run ApexQuant's `audit_portfolio_health` and highlight any holdings with risk flags or negative DCF margin of safety."*
- *"Using ApexQuant, fetch my portfolio holdings, then check the Reverse DCF and 11-screener status for my top 3 largest holdings by value, and tell me which ones look stretched vs undervalued."*
- *"Run `get_portfolio_tax_and_swaps` and `get_returns_and_drawdown` for `POLYCAB`."*

### Reverse DCF, Stock Profile, Dossier & Financials
- *"Use ApexQuant to run a Reverse DCF for `POLYCAB` and summarize its implied 5Y EPS growth, historical growth, CFO/PAT cash realization, and Bear/Base/Bull 5Y CAGR."*
- *"Compare the Reverse DCF expectations and margin of safety verdict of `BOSCHLTD` vs `FINCABLES` using ApexQuant."*
- *"Use ApexQuant to fetch the full stock profile summary for `BOSCHLTD` — include valuation multiples, ROCE/ROE, debt/equity, technical stage/RSI/moving averages, and shareholding pattern."*
- *"Fetch the ApexQuant stock profile summary for `MCX` and `BSE` and compare their fundamentals and technical scores."*
- *"Use ApexQuant to run `get_full_dossier_context` and `get_vsa_and_delivery_audit` for `POLYCAB` and give me a buy/hold/wait memo."*
- *"For `FINCABLES`, combine ApexQuant's stock profile summary, Reverse DCF, and 11-screener status into a concise buy/hold/wait thesis."*
- *"Fetch `POLYCAB` quarterly results and annual profit & loss from `get_stock_financials_screener`."*
- *"Use ApexQuant compare_stocks_battleground to compare `POLYCAB,KEI,FINCABLES`."*

### Quant Screener, 11-Screener Suite, Rule Scan & NL Rule Scanner
- **Bottom-Up + Growth:** *"Use ApexQuant's quant screener with `strategy='bottom_up'` and `style='growth'` (limit 10) and show the qualifying stocks with their qualifying style and key metrics."*
- **Hybrid + Value:** *"Run ApexQuant's quant screener with `strategy='hybrid'` and `style='value'` (limit 10) and list the top matches."*
- **Top-Down + Contra:** *"Run ApexQuant's quant screener with `strategy='top_down'` and `style='contra'` (limit 10) and explain why the top stocks qualified."*
- **All Styles Check:** *"Run ApexQuant's quant screener with `strategy='hybrid'` and `style='all'` (limit 15) and group the results by their qualified investment style."*
- **Watchlist-to-Buy Funnel:** *"Pull my ApexQuant watchlist, run the `hybrid` + `all` quant screener, and tell me which of my watchlist stocks currently qualify in the screener."*
- *"Use ApexQuant to check the 11-screener quant status and CANSLIM diagnostics for `POLYCAB`."*
- *"Check ApexQuant's 11-screener status for `APLAPOLLO` and `FINCABLES` and highlight which technical setups (VCP, Stage 2, Pocket Pivot, etc.) are active."*
- *"Run ApexQuant `run_11_quant_screener` with `screener='multi_confluence'` and `screener='vcp'`."*
- *"Run ApexQuant `run_rule_scan` for `POLYCAB`, plus show top Strong Buy stocks from the universe."*
- *"Use ApexQuant `run_nl_rule_scanner` with prompt `'Scan for mid-cap stocks with RSI below 35'`."*
- *"Use ApexQuant `run_nl_rule_scanner` with `condition_type='COMBO_VALUE_REVERSAL'`, `operator='<'`, `value='35'`, `universe='all'`."*
- *"Show my saved screens using `get_saved_custom_screens`."*

### Smart Money, Technicals, Sectors, Movers, IPOs, Events & TradePsych
- *"Use ApexQuant `get_smart_money_fii_dii` (`mode='fii'`, `opportunity_filter='EARLY'`) to show the top 10 early FII buying opportunities."*
- *"Use ApexQuant `get_smart_money_and_divergence` (window=10) and `run_technical_scans` to find today's strongest setups."*
- *"Use ApexQuant `get_sector_radar` to show the top performing sectors and their leading stocks."*
- *"Show today's `get_market_movers` and upcoming/recent IPOs from `get_ipo_tracker`."*
- *"Use ApexQuant `get_events_and_earnings` for the next 30 days and check `POLYCAB` catalysts with `get_stock_catalysts_and_news`."*
- *"Run `check_trade_psychology` for buying `POLYCAB` (`swing`) and `get_confluence_story_and_setups` for top 5 setups."*

### Alerts, WhatsApp Digests & Audit Log
- *"Show my ApexQuant `get_alerts_summary` for all triggered and active alerts."*
- *"Use ApexQuant to preview the `screener` WhatsApp digest (`preview_only=True`)."*
- *"Use ApexQuant to create a price alert for `POLYCAB` when `PRICE <= 7000`."*
- *"Delete the test alert `79961c75` using `delete_price_alert`."*
- *"Show the recent `get_mcp_audit_log` entries from ApexQuant."*

