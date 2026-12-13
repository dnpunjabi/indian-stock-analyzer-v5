"""
Automated test suite for ApexQuant MCP Server (Option 3 & Option 5).

Tests:
1. Real stdio MCP handshake: tools, resources, and prompts discovery + prompts/get.
2. Controlled write tools (add_to_watchlist, create_price_alert) & audit log against
   an isolated temporary SQLite database.
3. Safe error handling for invalid inputs.
"""

import asyncio
import contextlib
import json
import sqlite3
from pathlib import Path

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

import backend.agent as agent_mod
import backend.mcp_server as mcp_srv


@pytest.fixture()
def temp_db(tmp_path: Path, monkeypatch):
    db_file = tmp_path / "test_mcp.db"
    conn = sqlite3.connect(db_file)
    conn.row_factory = sqlite3.Row
    conn.executescript(
        """
        CREATE TABLE watchlist_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            watchlist_id INTEGER DEFAULT 1,
            symbol TEXT NOT NULL,
            name TEXT,
            sector TEXT,
            quantity REAL DEFAULT 0.0,
            purchase_price REAL DEFAULT 0.0,
            in_portfolio INTEGER DEFAULT 0,
            added_price REAL DEFAULT 0.0,
            added_date TEXT,
            alert_config TEXT
        );
        CREATE TABLE alerts (
            id TEXT PRIMARY KEY,
            ticker TEXT NOT NULL,
            condition_type TEXT NOT NULL,
            operator TEXT NOT NULL,
            value REAL,
            status TEXT DEFAULT 'Active',
            triggered INTEGER DEFAULT 0,
            trigger_date TEXT,
            ai_context TEXT
        );
        CREATE TABLE portfolio_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            symbol TEXT,
            name TEXT,
            sector TEXT,
            quantity REAL,
            purchase_price REAL,
            purchase_date TEXT,
            transaction_type TEXT
        );
        """
    )
    conn.commit()
    conn.close()

    @contextlib.contextmanager
    def _mock_get_db():
        c = sqlite3.connect(db_file)
        c.row_factory = sqlite3.Row
        try:
            yield c
        finally:
            c.close()

    monkeypatch.setattr(agent_mod, "get_db", _mock_get_db)
    return db_file


def test_mcp_stdio_discovery_and_prompts():
    async def _run():
        params = StdioServerParameters(command="python", args=["-m", "backend.mcp_server"])
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                tools = {t.name for t in (await session.list_tools()).tools}
                expected_tools = {
                    "get_dcf_valuation",
                    "get_reverse_dcf",
                    "run_quant_screener",
                    "get_stock_profile_summary",
                    "get_11_screener_status",
                    "get_portfolio_and_watchlist",
                    "get_full_dossier_context",
                    "get_vsa_and_delivery_audit",
                    "audit_portfolio_health",
                    "get_alerts_summary",
                    "add_to_watchlist",
                    "create_price_alert",
                    "trigger_whatsapp_digest",
                    "generate_stock_dossier_pdf",
                    "get_mcp_audit_log",
                    "run_rule_scan",
                    "compare_stocks_battleground",
                    "get_ipo_tracker",
                    "get_smart_money_and_divergence",
                    "run_technical_scans",
                    "get_market_movers",
                    "get_sector_radar",
                    "get_smart_money_fii_dii",
                    "run_11_quant_screener",
                    "get_stock_financials_screener",
                    "get_events_and_earnings",
                    "get_stock_catalysts_and_news",
                    "get_portfolio_tax_and_swaps",
                    "get_returns_and_drawdown",
                    "get_confluence_story_and_setups",
                    "get_external_screener_screens",
                    "check_trade_psychology",
                    "delete_price_alert",
                    "remove_from_watchlist",
                    "run_nl_rule_scanner",
                    "get_saved_custom_screens",
                }
                assert expected_tools.issubset(tools)

                resources = {str(r.uri) for r in (await session.list_resources()).resources}
                assert {"apexquant://portfolio", "apexquant://alerts"}.issubset(resources)

                prompts = {p.name for p in (await session.list_prompts()).prompts}
                expected_prompts = {
                    "morning_market_briefing",
                    "stock_deep_dive",
                    "portfolio_rebalance_check",
                    "idea_hunter",
                    "pre_trade_sanity_check",
                    "compare_rivals",
                    "tax_and_events_review",
                    "smart_money_breakouts",
                    "oversold_quality_hunt",
                    "ipo_and_movers_pulse",
                }
                assert expected_prompts.issubset(prompts)

                # Verify prompts/get works both with {} and with explicit symbol
                for pname in ("stock_deep_dive", "pre_trade_sanity_check", "compare_rivals"):
                    p_empty = await session.get_prompt(pname, {})
                    assert len(p_empty.messages) == 1
                p_sym = await session.get_prompt("stock_deep_dive", {"symbol": "POLYCAB"})
                assert len(p_sym.messages) == 1
                assert "POLYCAB" in str(p_sym.messages[0].content)

    asyncio.run(_run())


def test_watchlist_alert_and_audit_log(temp_db, monkeypatch):
    monkeypatch.setattr(mcp_srv, "_resolve_symbol", lambda s: f"{s.strip().upper()}.NS")
    monkeypatch.setattr(
        agent_mod,
        "get_complete_financial_profile",
        lambda sym: {
            "company_name": "Polycab India Ltd.",
            "sector": "Industrials",
            "fundamentals": {"current_price": 7350.0},
        },
    )

    res1 = mcp_srv.add_to_watchlist("POLYCAB")
    assert res1["status"] == "added"
    assert res1["symbol"] == "POLYCAB.NS"
    assert res1["added_price"] == 7350.0

    res2 = mcp_srv.add_to_watchlist("POLYCAB")
    assert res2["status"] == "already_exists"

    alert_res = mcp_srv.create_price_alert("POLYCAB", condition_type="PRICE", operator="<=", value=7000.0)
    assert alert_res["status"] == "created"
    assert alert_res["ticker"] == "POLYCAB.NS"
    assert alert_res["value"] == 7000.0

    alerts_summary = mcp_srv.get_alerts_summary()
    assert alerts_summary["active_count"] == 1
    assert alerts_summary["active_alerts"][0]["ticker"] == "POLYCAB.NS"

    audit = mcp_srv.get_mcp_audit_log(limit=10)
    assert audit["count"] >= 3
    logged_tools = {e["tool_name"] for e in audit["entries"]}
    assert {"add_to_watchlist", "create_price_alert"}.issubset(logged_tools)


def test_trigger_whatsapp_digest_invalid_type():
    res = mcp_srv.trigger_whatsapp_digest(digest_type="invalid_kind", preview_only=True)
    assert "error" in res


def test_generate_stock_dossier_pdf(tmp_path, monkeypatch):
    import backend.pdf_generator as pdf_gen

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(mcp_srv, "_resolve_symbol", lambda s: f"{s.strip().upper()}.NS")

    def _fake_pdf(sym, out_path):
        Path(out_path).write_bytes(b"%PDF-1.4\n%Mock\n")

    monkeypatch.setattr(pdf_gen, "generate_stock_research_dossier_pdf", _fake_pdf)
    monkeypatch.setattr(pdf_gen, "generate_stock_tearsheet_pdf", _fake_pdf)

    res_full = mcp_srv.generate_stock_dossier_pdf("POLYCAB", format="full", force_refresh=True)
    assert res_full["status"] == "generated"
    assert res_full["symbol"] == "POLYCAB"
    assert res_full["format"] == "full"
    assert Path(res_full["pdf_path"]).exists()

    res_cached = mcp_srv.generate_stock_dossier_pdf("POLYCAB", format="full", force_refresh=False)
    assert res_cached["status"] == "cached"

    res_ts = mcp_srv.generate_stock_dossier_pdf("POLYCAB", format="tearsheet", force_refresh=True)
    assert res_ts["status"] == "generated"
    assert res_ts["format"] == "tearsheet"
    assert res_ts["filename"] == "POLYCAB_Executive_TearSheet.pdf"


def test_smart_money_11screener_and_financials(temp_db, monkeypatch):
    bad_sm = mcp_srv.get_smart_money_fii_dii(mode="invalid")
    assert "error" in bad_sm

    bad_11 = mcp_srv.run_11_quant_screener(screener="unknown_scan")
    assert "error" in bad_11

    with agent_mod.get_db() as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS cached_profiles (symbol TEXT PRIMARY KEY, profile_json TEXT)")
        sample_profile = {
            "company_name": "Polycab India Ltd.",
            "sector": "Industrials",
            "industry": "Cables - Electricals",
            "financial_statements": {
                "quarterly_results": {"sales": [5000, 5500]},
                "profit_loss": {"headers": ["Mar 2025"], "rows": []},
                "balance_sheet": {"headers": ["Mar 2025"], "rows": []},
                "cash_flow": {"headers": ["Mar 2025"], "rows": []},
                "ratios": {"headers": ["Mar 2025"], "rows": []},
            },
            "shareholding": {"Promoter": 61.44},
        }
        conn.execute(
            "INSERT OR REPLACE INTO cached_profiles (symbol, profile_json) VALUES (?, ?)",
            ("POLYCAB.NS", json.dumps(sample_profile)),
        )
        conn.commit()

    monkeypatch.setattr(mcp_srv, "_resolve_symbol", lambda s: f"{s.strip().upper()}.NS")
    fin_q = mcp_srv.get_stock_financials_screener("POLYCAB", section="quarterly")
    assert fin_q["symbol"] == "POLYCAB.NS"
    assert fin_q["quarterly_results"] == {"sales": [5000, 5500]}


def test_delete_alert_and_remove_watchlist(temp_db, monkeypatch):
    monkeypatch.setattr(mcp_srv, "_resolve_symbol", lambda s: f"{s.strip().upper()}.NS")
    monkeypatch.setattr(
        agent_mod,
        "get_complete_financial_profile",
        lambda sym: {"company_name": "Polycab India Ltd.", "sector": "Industrials", "fundamentals": {"current_price": 7350.0}},
    )

    mcp_srv.add_to_watchlist("POLYCAB")
    rem = mcp_srv.remove_from_watchlist("POLYCAB")
    assert rem["status"] == "removed"
    assert mcp_srv.remove_from_watchlist("POLYCAB")["status"] == "not_found"

    alert = mcp_srv.create_price_alert("POLYCAB", value=7000.0)
    del_res = mcp_srv.delete_price_alert(alert["id"])
    assert del_res["status"] == "deleted"
    assert mcp_srv.delete_price_alert(alert["id"])["status"] == "not_found"
