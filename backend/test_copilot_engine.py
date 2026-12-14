"""
Unit & API tests for ApexQuant AI Copilot Engine (`backend/copilot_engine.py`)
and `POST /api/copilot/chat` endpoint.
"""

from fastapi.testclient import TestClient

import backend.copilot_engine as copilot
import backend.mcp_server as mcp_srv
from backend.main import app


def test_build_tool_registry_has_all_35_tools():
    callables, declarations = copilot.build_tool_registry()
    assert len(callables) == len(copilot.COPILOT_TOOL_NAMES)
    assert len(declarations) == len(copilot.COPILOT_TOOL_NAMES)
    for decl in declarations:
        assert decl["parameters"]["type"] == "OBJECT"
        assert isinstance(decl["parameters"]["properties"], dict)


def test_run_copilot_chat_multi_step_tool_loop(monkeypatch):
    monkeypatch.setattr(
        mcp_srv,
        "get_reverse_dcf",
        lambda symbol: {"symbol": symbol, "cmp": 7428.0, "implied_5y_growth_pct": 11.8},
    )

    calls = {"n": 0}

    def _fake_gemini(contents, declarations, model=None, timeout=45):
        calls["n"] += 1
        if calls["n"] == 1:
            return {
                "candidates": [{
                    "content": {
                        "parts": [{
                            "functionCall": {
                                "name": "get_reverse_dcf",
                                "args": {"symbol": "POLYCAB"},
                            }
                        }]
                    }
                }]
            }
        return {
            "candidates": [{
                "content": {
                    "parts": [{
                        "text": "Polycab CMP is Rs 7,428.00 with implied 5Y EPS growth of 11.8%."
                    }]
                }
            }]
        }

    monkeypatch.setattr(copilot, "_call_gemini_with_tools", _fake_gemini)

    res = copilot.run_copilot_chat("Check Reverse DCF for POLYCAB", active_symbol="POLYCAB")
    assert res["status"] == "success"
    assert res["steps"] == 2
    assert "7,428.00" in res["reply"]
    assert len(res["tools_used"]) == 1
    assert res["tools_used"][0]["tool"] == "get_reverse_dcf"
    assert res["tools_used"][0]["ok"] is True


def test_copilot_chat_endpoint(monkeypatch):
    monkeypatch.setattr(
        copilot,
        "run_copilot_chat",
        lambda msg, hist=None, sym=None: {
            "status": "success",
            "reply": f"Mocked reply for {msg}",
            "tools_used": [],
            "steps": 1,
        },
    )
    client = TestClient(app)
    resp = client.post("/api/copilot/chat", json={"message": "Morning briefing", "history": []})
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "success"
    assert "Morning briefing" in body["reply"]


def test_extract_and_clean_followups_parses_and_strips():
    raw = (
        "Polycab looks fairly valued at 35x.\n\n"
        '<!--FOLLOWUPS:["Explain Polycab\'s DCF in simple terms", '
        '"Check POLYCAB 60D Volume Profile", '
        '"Compare POLYCAB against KEI & RRKABEL"]-->'
    )
    cleaned, followups = copilot._extract_and_clean_followups(
        raw,
        tools_used=[{"tool": "get_reverse_dcf", "ok": True, "data": {"symbol": "POLYCAB"}}],
        user_msg="Run Reverse DCF for POLYCAB",
        active_symbol="POLYCAB",
    )
    assert "FOLLOWUPS" not in cleaned
    assert cleaned == "Polycab looks fairly valued at 35x."
    assert followups == [
        "Explain Polycab's DCF in simple terms",
        "Check POLYCAB 60D Volume Profile",
        "Compare POLYCAB against KEI & RRKABEL",
    ]


def test_fallback_followups_anti_repeat_and_simple_explain():
    cleaned, followups = copilot._extract_and_clean_followups(
        "Polycab analysis complete. <!--FOLLOWUPS:malformed_json-->",
        tools_used=[
            {"tool": "get_reverse_dcf", "ok": True, "data": {"symbol": "POLYCAB"}},
            {"tool": "get_vsa_and_delivery_audit", "ok": True, "data": {"symbol": "POLYCAB", "stage": 4}},
        ],
        user_msg="Check DCF and VSA for POLYCAB",
        active_symbol="POLYCAB",
    )
    assert "FOLLOWUPS" not in cleaned
    assert len(followups) == 4
    assert any("simple" in f.lower() for f in followups)
    assert all("volume profile" not in f.lower() for f in followups)
    assert any("sell" in f.lower() for f in followups)


def test_copilot_stream_events_and_endpoint(monkeypatch):
    monkeypatch.setattr(
        mcp_srv,
        "get_reverse_dcf",
        lambda symbol: {"symbol": symbol, "cmp": 7400.0},
    )
    calls = {"n": 0}

    def _fake_gemini(contents, declarations, model=None, timeout=90):
        calls["n"] += 1
        if calls["n"] == 1:
            return {
                "candidates": [{
                    "content": {
                        "parts": [{
                            "functionCall": {
                                "name": "get_reverse_dcf",
                                "args": {"symbol": "POLYCAB"},
                            }
                        }]
                    }
                }]
            }
        return {
            "candidates": [{
                "content": {
                    "parts": [{"text": "Done streaming test."}]
                }
            }]
        }

    monkeypatch.setattr(copilot, "_call_gemini_with_tools", _fake_gemini)
    client = TestClient(app)
    resp = client.post("/api/copilot/chat/stream", json={"message": "Check POLYCAB", "history": []})
    assert resp.status_code == 200
    assert "text/event-stream" in resp.headers.get("content-type", "")
    body = resp.text
    assert '"type": "tool_start"' in body
    assert '"type": "tool_done"' in body
    assert '"type": "final"' in body
    assert "Done streaming test." in body


def test_copilot_threads_sqlite_crud(tmp_path, monkeypatch):
    db_file = str(tmp_path / "test_threads.db")
    monkeypatch.setattr(copilot, "DATABASE_PATH", db_file)

    client = TestClient(app)
    save_resp = client.post(
        "/api/copilot/threads",
        json={
            "id": "thr_test_1",
            "title": "POLYCAB Reverse DCF",
            "active_symbol": "POLYCAB",
            "messages": [{"role": "user", "text": "Run DCF"}, {"role": "assistant", "text": "CMP 7400"}],
        },
    )
    assert save_resp.status_code == 200
    assert save_resp.json()["id"] == "thr_test_1"

    list_resp = client.get("/api/copilot/threads")
    assert list_resp.status_code == 200
    threads = list_resp.json()["threads"]
    assert len(threads) == 1
    assert threads[0]["title"] == "POLYCAB Reverse DCF"

    get_resp = client.get("/api/copilot/threads/thr_test_1")
    assert get_resp.status_code == 200
    assert len(get_resp.json()["messages"]) == 2

    del_resp = client.delete("/api/copilot/threads/thr_test_1")
    assert del_resp.status_code == 200
    assert del_resp.json()["deleted"] is True

    assert client.get("/api/copilot/threads/thr_test_1").status_code == 404


def test_copilot_export_pdf_endpoint():
    client = TestClient(app)
    resp = client.post(
        "/api/copilot/export-pdf",
        json={
            "markdown": "# POLYCAB Memo\n\n| Scenario | Target |\n|---|---|\n| Base | ₹22,134 |\n\n- Strong **ROCE 33%**",
            "active_symbol": "POLYCAB",
            "tools": ["get_reverse_dcf"],
            "chart_images": [],
        },
    )
    assert resp.status_code == 200
    assert resp.headers.get("content-type") == "application/pdf"
    assert resp.content.startswith(b"%PDF-")


def test_copilot_tts_endpoint(monkeypatch):
    import gtts

    class _FakeGTTS:
        def __init__(self, text, lang="en", slow=False):
            self.text = text

        def write_to_fp(self, fp):
            fp.write(b"ID3FAKE_MP3_BYTES")

    monkeypatch.setattr(gtts, "gTTS", _FakeGTTS)
    client = TestClient(app)
    resp = client.post("/api/copilot/tts", json={"text": "Polycab **CMP** is ₹7,428."})
    assert resp.status_code == 200
    assert resp.headers.get("content-type") == "audio/mpeg"
    assert resp.content == b"ID3FAKE_MP3_BYTES"


def test_call_gemini_rotates_key_on_429_and_fails_over_on_503(monkeypatch):
    import requests as req_lib

    monkeypatch.setattr(copilot, "_get_gemini_keys_pool", lambda: ["KEY_ONE_123456", "KEY_TWO_654321"])
    monkeypatch.setattr(copilot, "GEMINI_KEYS_COOLDOWN", {})
    monkeypatch.setattr(copilot, "GEMINI_KEYS_BLACKLIST", set())
    monkeypatch.setattr(copilot, "_select_gemini_key", lambda keys: (keys[0], copilot._mask_key(keys[0])))
    monkeypatch.setattr(copilot.time, "sleep", lambda _s: None)

    seen_urls = []

    class _Resp:
        def __init__(self, status_code, payload=None, text=""):
            self.status_code = status_code
            self._payload = payload or {}
            self.text = text

        def json(self):
            return self._payload

    def _fake_post(url, json=None, timeout=None):
        seen_urls.append(url)
        if "KEY_ONE_123456" in url:
            return _Resp(429, text="quota exceeded")
        if "gemini-2.5-flash:" in url:
            return _Resp(503, text="model overloaded")
        return _Resp(200, payload={"candidates": [{"content": {"parts": [{"text": "OK"}]}}]})

    monkeypatch.setattr(req_lib, "post", _fake_post)

    out = copilot._call_gemini_with_tools([{"role": "user", "parts": [{"text": "hi"}]}], [], model="gemini-2.5-flash")
    assert out["candidates"][0]["content"]["parts"][0]["text"] == "OK"
    assert any("KEY_ONE_123456" in u for u in seen_urls)
    assert any("KEY_TWO_654321" in u for u in seen_urls)
    assert any("gemini-3.5-flash-lite" in u for u in seen_urls)
    assert (copilot._mask_key("KEY_ONE_123456"), "gemini-2.5-flash") in copilot._MODEL_KEY_COOLDOWN


def test_verify_reply_groundedness_modes():
    gen = copilot.verify_reply_groundedness("A basis point (bps) is 0.01%.", [])
    assert gen["mode"] == "general"
    assert gen["engines_count"] == 0

    tools = [
        {
            "tool": "get_reverse_dcf",
            "ok": True,
            "data": {"cmp": 7428.0, "intrinsic_value": 6120.5, "margin_of_safety_pct": -17.6, "pe_ratio": 42.3},
        }
    ]
    grounded = copilot.verify_reply_groundedness(
        "Polycab trades at ₹7,428.00 vs DCF fair value ₹6,120.50 (MoS -17.6%, P/E 42.3x).",
        tools,
    )
    assert grounded["mode"] == "grounded"
    assert grounded["score_pct"] == 100
    assert grounded["verified_count"] == 4
    assert grounded["unverified"] == []

    partial = copilot.verify_reply_groundedness(
        "Polycab CMP is ₹7,428 with target ₹9,999.",
        tools,
    )
    assert partial["mode"] == "partial"
    assert partial["verified_count"] == 1
    assert partial["total_claims"] == 2
    assert "₹9,999" in partial["unverified"]


def test_simulate_portfolio_whatif_rotation_and_stress(monkeypatch, tmp_path):
    import json
    import sqlite3
    from contextlib import contextmanager
    import backend.agent as agent_mod
    import backend.daily_wrapup as dw_mod
    import backend.mcp_server as mcp_mod

    db_file = tmp_path / "test_whatif.db"
    conn = sqlite3.connect(db_file)
    conn.row_factory = sqlite3.Row
    conn.execute("CREATE TABLE cached_profiles (symbol TEXT PRIMARY KEY, profile_json TEXT)")
    conn.execute(
        "INSERT INTO cached_profiles VALUES (?, ?)",
        (
            "TRENT.NS",
            json.dumps({
                "sector": "Retail",
                "fundamentals": {"pe_ratio": 90.0, "roce": 25.0, "beta": 1.2},
                "dcf_model": {"margin_of_safety": -30.0},
                "technicals": {"stage": "Stage 2"},
                "current_price": 6000.0,
            }),
        ),
    )
    conn.execute(
        "INSERT INTO cached_profiles VALUES (?, ?)",
        (
            "TCS.NS",
            json.dumps({
                "sector": "IT",
                "fundamentals": {"pe_ratio": 28.0, "roce": 45.0, "beta": 0.8},
                "dcf_model": {"margin_of_safety": 15.0},
                "technicals": {"stage": "Stage 2"},
                "current_price": 4000.0,
            }),
        ),
    )
    conn.commit()
    conn.close()

    @contextmanager
    def _fake_db():
        c = sqlite3.connect(db_file)
        c.row_factory = sqlite3.Row
        try:
            yield c
        finally:
            c.close()

    monkeypatch.setattr(agent_mod, "get_db", _fake_db)
    monkeypatch.setattr(
        dw_mod,
        "fetch_portfolio_summary",
        lambda: {
            "active": True,
            "total_value": 100000.0,
            "enriched_holdings": [
                {"symbol": "TRENT.NS", "name": "Trent", "qty": 10, "cost": 40000.0, "value": 60000.0},
                {"symbol": "TCS.NS", "name": "TCS", "qty": 10, "cost": 35000.0, "value": 40000.0},
            ],
        },
    )

    # 1. Rotation: sell 50% TRENT -> buy TCS
    rot = mcp_mod.simulate_portfolio_whatif(
        trades=[
            {"action": "SELL", "symbol": "TRENT", "pct": 50},
            {"action": "BUY", "symbol": "TCS", "use_sale_proceeds": True},
        ]
    )
    assert rot["active"] is True
    assert rot["before"]["top1_weight_pct"] == 60.0
    assert rot["after"]["weighted_mos_pct"] > rot["before"]["weighted_mos_pct"]
    assert rot["tax_impact"]["estimated_realized_gain"] == 10000.0
    assert rot["tax_impact"]["estimated_tax"] == 2000.0

    # 2. Rule: trim_overvalued (MoS < -20%)
    trimmed = mcp_mod.simulate_portfolio_whatif(rule="trim_overvalued", mos_threshold_pct=-20.0)
    assert trimmed["after"]["holdings_count"] == 1
    assert trimmed["after"]["cash_value"] == 56000.0  # 60k proceeds - 4k tax on 20k gain

    # 3. Stress test: -10% market shock
    shocked = mcp_mod.simulate_portfolio_whatif(market_shock_pct=-10.0)
    assert shocked["after"]["total_value"] < shocked["before"]["total_value"]
    assert shocked["deltas"]["total_value_delta"] < 0


def test_smart_watchdogs_create_evaluate_and_lifecycle(monkeypatch, tmp_path):
    import json
    import sqlite3
    from contextlib import contextmanager
    import backend.agent as agent_mod
    import backend.mcp_server as mcp_mod

    db_file = tmp_path / "test_watchdogs.db"
    conn = sqlite3.connect(db_file)
    conn.row_factory = sqlite3.Row
    conn.execute("CREATE TABLE watchlist_items (id INTEGER PRIMARY KEY, symbol TEXT)")
    conn.execute("INSERT INTO watchlist_items (symbol) VALUES ('POLYCAB.NS'), ('TRENT.NS')")
    conn.execute("CREATE TABLE cached_profiles (symbol TEXT PRIMARY KEY, profile_json TEXT)")
    conn.execute(
        "INSERT INTO cached_profiles VALUES (?, ?)",
        (
            "POLYCAB.NS",
            json.dumps({
                "current_price": 7400.0,
                "fundamentals": {"pe_ratio": 40.0, "roce": 28.0},
                "dcf_model": {"margin_of_safety": 22.0},
                "technicals": {"stage": "Stage 2", "rsi_14": 32.0, "sma_50": 7350.0, "sma_200": 6500.0},
            }),
        ),
    )
    conn.execute(
        "INSERT INTO cached_profiles VALUES (?, ?)",
        (
            "TRENT.NS",
            json.dumps({
                "current_price": 6000.0,
                "fundamentals": {"pe_ratio": 90.0, "roce": 22.0},
                "dcf_model": {"margin_of_safety": -30.0},
                "technicals": {"stage": "Stage 4", "rsi_14": 48.0, "sma_50": 6400.0, "sma_200": 6200.0},
            }),
        ),
    )
    conn.commit()
    conn.close()

    @contextmanager
    def _fake_db():
        c = sqlite3.connect(db_file)
        c.row_factory = sqlite3.Row
        try:
            yield c
        finally:
            c.close()

    monkeypatch.setattr(agent_mod, "get_db", _fake_db)

    created = mcp_mod.create_smart_watchdog(
        name="Watchlist Oversold Quality",
        scope="WATCHLIST",
        conditions={"stage": 2, "mos_pct_min": 15, "rsi_max": 35},
        cooldown_hours=24,
        notify_whatsapp=True,
    )
    assert created["status"] == "created"
    wd_id = created["id"]

    # Dry-run evaluation should match POLYCAB only
    dry = mcp_mod.manage_smart_watchdogs(action="run_now", dry_run=True)
    assert dry["watchdogs_evaluated"] == 1
    matches = dry["results"][0]["matches"]
    assert len(matches) == 1
    assert matches[0]["symbol"] == "POLYCAB"

    # Pause -> list -> resume -> delete
    paused = mcp_mod.manage_smart_watchdogs(action="pause", watchdog_id=wd_id)
    assert paused["is_active"] is False
    listed = mcp_mod.manage_smart_watchdogs(action="list")
    assert listed["count"] == 1
    deleted = mcp_mod.manage_smart_watchdogs(action="delete", watchdog_id=wd_id)
    assert deleted["status"] == "deleted"


def test_smart_watchdogs_expanded_vocabulary(monkeypatch, tmp_path):
    import json
    import sqlite3
    from contextlib import contextmanager
    import backend.agent as agent_mod
    import backend.daily_wrapup as dw_mod
    import backend.mcp_server as mcp_mod

    db_file = tmp_path / "test_wd_vocab.db"
    conn = sqlite3.connect(db_file)
    conn.row_factory = sqlite3.Row
    conn.execute("CREATE TABLE watchlist_items (id INTEGER PRIMARY KEY, symbol TEXT)")
    conn.execute("INSERT INTO watchlist_items (symbol) VALUES ('KPITTECH.NS')")
    conn.execute("CREATE TABLE cached_profiles (symbol TEXT PRIMARY KEY, profile_json TEXT)")
    conn.execute(
        "INSERT INTO cached_profiles VALUES (?, ?)",
        (
            "KPITTECH.NS",
            json.dumps({
                "current_price": 1480.0,
                "fundamentals": {
                    "pe_ratio": 38.0, "pb_ratio": 9.0, "peg_ratio": 0.9, "ev_ebitda": 24.0,
                    "roce": 32.0, "roe": 27.0, "debt_to_equity": 0.05,
                    "sales_growth_3y": 24.0, "profit_growth_3y": 30.0, "opm_pct": 21.0,
                },
                "earnings_quality": {"altman_z_score": 6.5, "piotroski_score": 8, "cfo_pat_ratio_pct": 105.0},
                "dcf_model": {"margin_of_safety": 12.0},
                "technicals": {"stage": "Stage 2", "rsi_14": 48.0, "adx_14": 26.0, "sma_50": 1465.0, "sma_200": 1350.0, "high_52w": 1500.0},
                "shareholding": {"fii_delta_qoq": 0.8, "dii_delta_qoq": 0.4, "promoter_pledge_pct": 0.0},
            }),
        ),
    )
    conn.commit()
    conn.close()

    @contextmanager
    def _fake_db():
        c = sqlite3.connect(db_file)
        c.row_factory = sqlite3.Row
        try:
            yield c
        finally:
            c.close()

    monkeypatch.setattr(agent_mod, "get_db", _fake_db)
    monkeypatch.setattr(
        dw_mod,
        "fetch_portfolio_summary",
        lambda: {
            "active": True,
            "total_value": 100000.0,
            "enriched_holdings": [{"symbol": "KPITTECH.NS", "name": "KPIT", "qty": 10, "cost": 20000.0, "value": 14800.0}],
        },
    )

    # Watchlist multi-dimension GARP + Smart Money rule
    w1 = mcp_mod.create_smart_watchdog(
        name="GARP Smart Money",
        scope="WATCHLIST",
        conditions={
            "peg_max": 1.0, "roce_min": 25, "debt_to_equity_max": 0.1,
            "fii_delta_qoq_min": 0.5, "dist_52w_high_max_pct": 3.0, "stage": 2,
        },
    )
    # Portfolio weight + drawdown rule (14.8% weight, -26% PnL)
    w2 = mcp_mod.create_smart_watchdog(
        name="Core Drawdown",
        scope="PORTFOLIO",
        conditions={"weight_pct_min": 10.0, "pnl_pct_max": -15.0},
    )
    res = mcp_mod.manage_smart_watchdogs(action="run_now", dry_run=True)
    by_id = {r["id"]: r for r in res["results"]}
    assert by_id[w1["id"]]["matches"][0]["symbol"] == "KPITTECH"
    assert by_id[w2["id"]]["matches"][0]["symbol"] == "KPITTECH"


def test_battleground_v2_auto_peers_and_pillar_winners(monkeypatch, tmp_path):
    import json
    import sqlite3
    from contextlib import contextmanager
    import backend.agent as agent_mod
    import backend.main as main_mod
    import backend.mcp_server as mcp_mod

    db_file = tmp_path / "test_bg_v2.db"
    conn = sqlite3.connect(db_file)
    conn.row_factory = sqlite3.Row
    conn.execute("CREATE TABLE cached_profiles (symbol TEXT PRIMARY KEY, profile_json TEXT)")
    conn.execute(
        "INSERT INTO cached_profiles VALUES (?, ?)",
        ("POLYCAB.NS", json.dumps({"sector": "Cables", "peers": [None, {"symbol": None}, "NONE", "KEI", "FINCABLES"]})),
    )
    conn.commit()
    conn.close()

    @contextmanager
    def _fake_db():
        c = sqlite3.connect(db_file)
        c.row_factory = sqlite3.Row
        try:
            yield c
        finally:
            c.close()

    async def _fake_compare(tickers="", generate_thesis=False):
        return {"comparison": [{"symbol": s} for s in tickers.split(",")]}

    monkeypatch.setattr(agent_mod, "get_db", _fake_db)
    monkeypatch.setattr(main_mod, "compare_rivals", _fake_compare)

    fake_profiles = {
        "POLYCAB": {"cmp": 7400, "market_cap_cr": 110000, "peg_ratio": 1.4, "sales_growth_3y": 21.0, "profit_growth_3y": 26.0, "opm_pct": 14.5, "roce": 28.0, "margin_of_safety_pct": 12.0, "pe_matrix": {"current_pe": 42}},
        "KEI": {"cmp": 4200, "market_cap_cr": 40000, "peg_ratio": 1.2, "sales_growth_3y": 18.0, "profit_growth_3y": 22.0, "opm_pct": 10.5, "roce": 24.0, "margin_of_safety_pct": 18.0, "pe_matrix": {"current_pe": 38}},
        "FINCABLES": {"cmp": 1100, "market_cap_cr": 16000, "peg_ratio": 0.9, "sales_growth_3y": 14.0, "profit_growth_3y": 17.0, "opm_pct": 12.0, "roce": 19.0, "margin_of_safety_pct": 25.0, "pe_matrix": {"current_pe": 25}},
    }
    monkeypatch.setattr(mcp_mod, "get_stock_profile_summary", lambda s: fake_profiles.get(s, {}))
    monkeypatch.setattr(mcp_mod, "get_reverse_dcf", lambda s: {"implied_5y_growth_pct": 14.0, "cfo_pat_ratio_pct": 95.0})
    monkeypatch.setattr(mcp_mod, "get_vsa_and_delivery_audit", lambda s: {"signal": "ACCUMULATION", "delivery_pct": 62.0 if s == "KEI" else 48.0})
    monkeypatch.setattr(mcp_mod, "get_returns_and_drawdown", lambda s, period="5y": {"drawdown": {"max_drawdown_pct": -22.0 if s == "POLYCAB" else -35.0}, "returns": {"cagr_pct": 35.0 if s == "POLYCAB" else 28.0}})

    out = mcp_mod.compare_stocks_battleground("POLYCAB")
    assert out["auto_peers_used"] is True
    assert out["tickers"] == ["POLYCAB", "KEI", "FINCABLES"]
    assert len(out["deep_metrics"]) == 3
    assert out["pillar_winners"]["valuation_mos_winner"] == "FINCABLES"
    assert out["pillar_winners"]["quality_roce_winner"] == "POLYCAB"
    assert out["pillar_winners"]["delivery_accumulation_winner"] == "KEI"
    assert out["pillar_winners"]["lowest_5y_drawdown_winner"] == "POLYCAB"
    assert out["pillar_winners"]["highest_5y_cagr_winner"] == "POLYCAB"
    assert out["deep_metrics"][0]["market_cap_cr"] == 110000
    assert out["deep_metrics"][0]["peg_ratio"] == 1.4
    assert out["deep_metrics"][0]["opm_pct"] == 14.5

    # Battle Card PDF auto-peer wiring
    import backend.pdf_generator as pdf_mod
    def _fake_bc(s1, s2, out_path):
        with open(out_path, "wb") as f:
            f.write(b"%PDF-1.4\n%FAKE")
        return out_path
    monkeypatch.setattr(pdf_mod, "generate_stock_battle_card_pdf", _fake_bc)
    bc_res = mcp_mod.generate_stock_dossier_pdf("POLYCAB", format="battle_card", force_refresh=True)
    assert bc_res["format"] == "battle_card"
    assert bc_res["peer_symbol"] == "KEI"
    assert "format=battle_card&peer=KEI" in bc_res["download_path"]


def test_filing_analyzer_upload_and_analyze(monkeypatch, tmp_path):
    import requests as req_lib
    from fastapi.testclient import TestClient
    import backend.filing_analyzer as fa_mod
    import backend.mcp_server as mcp_mod
    from backend.main import app

    monkeypatch.setattr(fa_mod, "FILINGS_CACHE_DIR", str(tmp_path))

    # Reject non-PDF/image and untrusted URLs
    bad = fa_mod.save_uploaded_attachment("bad.txt", b"hello world")
    assert "error" in bad
    assert fa_mod._is_allowed_filing_url("https://www.bseindia.com/xml-data/corpfiling/AttachHis/test.pdf") is True
    assert fa_mod._is_allowed_filing_url("https://evil.example.com/test.pdf") is False

    # Upload valid PDF via REST endpoint
    client = TestClient(app)
    up = client.post(
        "/api/copilot/upload-attachment",
        files={"file": ("bosch_concall.pdf", b"%PDF-1.6\n%test content", "application/pdf")},
    )
    assert up.status_code == 200
    att_id = up.json()["attachment_id"]

    # Mock Gemini multimodal call
    monkeypatch.setattr(copilot, "_get_gemini_keys_pool", lambda: ["KEY_TEST_123456"])
    monkeypatch.setattr(copilot, "_select_gemini_key", lambda keys: (keys[0], copilot._mask_key(keys[0])))

    class _FakeResp:
        status_code = 200
        def json(self):
            return {"candidates": [{"content": {"parts": [{"text": "Bosch Q2 FY27 Revenue: ₹7,655.1 Cr"}]}}]}

    monkeypatch.setattr(req_lib, "post", lambda *a, **kw: _FakeResp())

    out = mcp_mod.analyze_company_filing(symbol="BOSCHLTD", attachment_id=att_id, question="Summarize revenue in Cr")
    assert out["symbol"] == "BOSCHLTD"
    assert "7,655.1 Cr" in out["analysis"]


def test_get_smc_and_price_chart_normalization_and_downsample(monkeypatch):
    import backend.main as main_mod
    import backend.mcp_server as mcp_mod

    candles = [
        {
            "time": f"2026-01-{(i % 28) + 1:02d}",
            "close": 1000.0 + i * 5,
            "ema_20": 990.0 + i * 4,
            "ema_50": 980.0 + i * 3,
            "ema_150": 950.0 + i * 2,
            "ema_200": 930.0 + i * 2,
            "support": 970.0,
            "resistance": 1500.0,
            "bullish_break": (i == 95),
            "bearish_break": False,
            "lrtc_ready_to_buy": (i == 90),
            "lrtc_ready_to_sell": False,
        }
        for i in range(100)
    ]

    async def _fake_tv(ticker="", period="1y", interval="1d"):
        return {
            "symbol": ticker,
            "period": period,
            "interval": interval,
            "candlesticks": candles,
            "lux_smc": {"bos": [{"price": 1450} for _ in range(8)]},
            "mxwll": {"swings": [1, 2, 3, 4, 5, 6, 7]},
            "lrtc_latest": {"upper": 1550, "lower": 1200},
            "pitchfork": {"type": "Original", "p1": 1000, "p2": 1400, "p3": 1250, "fibonacci": {"0.5": 1325}},
            "ma30_slope": {"stage_label": "Stage 2 Uptrend"},
        }

    monkeypatch.setattr(main_mod, "get_tv_chart_data", _fake_tv)

    out = mcp_mod.get_smc_and_price_chart("POLYCAB", period="6m", interval="weekly")
    assert out["symbol"] == "POLYCAB"
    assert out["period"] == "6mo"
    assert out["interval"] == "1wk"
    assert len(out["chart_series"]) <= 42
    assert len(out["trendlines_and_breaks"]["recent_bullish_breaks"]) == 1
    assert len(out["lux_smc"]["bos"]) == 5
    assert out["stage_ma30"]["stage_label"] == "Stage 2 Uptrend"


def test_reverse_dcf_includes_standard_dcf_relationship(monkeypatch, tmp_path):
    import json
    import sqlite3
    from contextlib import contextmanager
    import backend.agent as agent_mod
    import backend.mcp_server as mcp_mod
    import backend.valuation_expectations as ve_mod

    db_file = tmp_path / "test_dcf_rel.db"
    conn = sqlite3.connect(db_file)
    conn.row_factory = sqlite3.Row
    conn.execute("CREATE TABLE cached_profiles (symbol TEXT PRIMARY KEY, profile_json TEXT)")
    conn.execute(
        "INSERT INTO cached_profiles VALUES (?, ?)",
        ("JSWINFRA.NS", json.dumps({"dcf_model": {"intrinsic_value": 334.0, "wacc": 11.7, "valuation_rating": "Fairly Valued"}})),
    )
    conn.commit()
    conn.close()

    @contextmanager
    def _fake_db():
        c = sqlite3.connect(db_file)
        c.row_factory = sqlite3.Row
        try:
            yield c
        finally:
            c.close()

    monkeypatch.setattr(agent_mod, "get_db", _fake_db)
    monkeypatch.setattr(
        ve_mod,
        "generate_valuation_expectations",
        lambda sym: {
            "symbol": "JSWINFRA.NS",
            "cmp": 330.0,
            "current_pe": 50.7,
            "scenarios": {"base": {"cagr_pct": 26.5, "growth_pct": 34.0}},
        },
    )

    out = mcp_mod.get_reverse_dcf("JSWINFRA")
    rel = out["standard_dcf_vs_reverse_dcf"]
    assert rel["alignment"] == "aligned_bullish"
    assert rel["standard_dcf_intrinsic_value"] == 334.0
    assert "Both models align positively" in rel["relationship_summary"]


def test_extract_tripartite_dcf_summary_and_mcp_wire(monkeypatch, tmp_path):
    import json
    import sqlite3
    from contextlib import contextmanager
    import backend.agent as agent_mod
    import backend.mcp_server as mcp_mod
    import backend.pdf_generator as pdf_mod
    import backend.valuation_expectations as ve_mod

    fake_info = {
        "cmp": 330.0,
        "pe_val": 50.4,
        "base_eps": 6.5,
        "wacc": 11.7,
        "beta": 1.13,
        "growth_rate": 0.16,
        "y_rev": [5361.0],
        "y_op": [2600.0],
        "ttm_sales": 5361.0,
        "ttm_op": 2600.0,
        "borrowings": 8412.0,
        "investments": 1024.0,
        "shares_count": 232.7505,
        "net_cash": -7388.0,
        "pv_5y": 8602.0,
        "gordon_target": 121.0,
        "dcf_targets": {
            "is_lending_fin": False,
            "base_mult": 24.0,
            "bear_mult": 20.0,
            "bull_low_mult": 30.0,
            "bull_high_mult": 32.0,
            "base": 334.0,
            "bear": 279.0,
            "bull_low": 416.0,
            "bull_high": 443.0,
        },
        "fcf_proj": [1779.0, 2064.0, 2394.0, 2777.0, 3221.0],
        "pv_proj": [1593.0, 1655.0, 1718.0, 1785.0, 1853.0],
        "term_op": 5536.0,
        "sma20": 347.0,
        "sma50": 340.0,
        "sma200": 311.0,
        "low_52w": 233.0,
        "high_52w": 360.0,
        "cagr_pat": 25.0,
        "cagr_sales": 20.0,
        "de_val": 0.47,
        "opm_val": 47.6,
        "roe_val": 18.0,
        "pb_val": 6.5,
    }

    tri = pdf_mod.extract_tripartite_dcf_summary("JSWINFRA", info=fake_info)
    assert tri["cost_of_capital"]["wacc_pct"] == 11.7
    assert tri["cost_of_capital"]["exit_metric"] == "EV/EBITDA"
    assert tri["cash_flow_schedule_5y"]["years"] == ["FY27E", "FY28E", "FY29E", "FY30E", "FY31E"]
    assert len(tri["cash_flow_schedule_5y"]["fcff_cr"]) == 5
    assert tri["ev_to_equity_bridge"]["base_fair_value"] == 334.0
    assert tri["ev_to_equity_bridge"]["gordon_4_5pct_cross_check"] == 121.0
    mat = tri["sensitivity_matrix_4x4"]
    assert len(mat["wacc_steps_pct"]) == 4
    assert len(mat["exit_mult_steps"]) == 4
    assert len(mat["grid"]) == 4
    assert all(len(row["cells"]) == 4 for row in mat["grid"])
    assert mat["grid"][2]["cells"][2]["is_base_cell"] is True
    assert "1y" in tri["dual_horizon_verdicts"]["long_term_1_3y"]["forward_targets"]
    assert "5y" in tri["dual_horizon_verdicts"]["long_term_1_3y"]["forward_targets"]
    assert "Operating Margins <" in tri["dual_horizon_verdicts"]["long_term_1_3y"]["thesis_invalidation"]

    db_file = tmp_path / "test_tri_mcp.db"
    conn = sqlite3.connect(db_file)
    conn.row_factory = sqlite3.Row
    conn.execute("CREATE TABLE cached_profiles (symbol TEXT PRIMARY KEY, profile_json TEXT)")
    conn.execute(
        "INSERT INTO cached_profiles VALUES (?, ?)",
        ("JSWINFRA.NS", json.dumps({"dcf_model": {"intrinsic_value": 334.0, "wacc": 11.7, "valuation_rating": "Fairly Valued"}})),
    )
    conn.commit()
    conn.close()

    @contextmanager
    def _fake_db():
        c = sqlite3.connect(db_file)
        c.row_factory = sqlite3.Row
        try:
            yield c
        finally:
            c.close()

    monkeypatch.setattr(agent_mod, "get_db", _fake_db)
    monkeypatch.setattr(
        ve_mod,
        "generate_valuation_expectations",
        lambda sym: {"symbol": "JSWINFRA.NS", "cmp": 330.0, "current_pe": 50.4, "scenarios": {"base": {"cagr_pct": 26.5, "growth_pct": 34.0}}},
    )
    monkeypatch.setattr(pdf_mod, "extract_tripartite_dcf_summary", lambda sym: tri)

    res = mcp_mod.get_reverse_dcf("JSWINFRA")
    assert res["tripartite_dcf"] == tri


def test_get_dcf_valuation_with_overrides_and_relationship(monkeypatch, tmp_path):
    import json
    import sqlite3
    from contextlib import contextmanager
    import backend.agent as agent_mod
    import backend.mcp_server as mcp_mod
    import backend.pdf_generator as pdf_mod
    import backend.valuation_expectations as ve_mod

    fake_info = {
        "cmp": 330.0,
        "pe_val": 50.4,
        "base_eps": 6.5,
        "wacc": 11.7,
        "beta": 1.13,
        "growth_rate": 0.16,
        "y_rev": [5361.0],
        "y_op": [2600.0],
        "ttm_sales": 5361.0,
        "ttm_op": 2600.0,
        "borrowings": 8412.0,
        "investments": 1024.0,
        "shares_count": 232.7505,
        "net_cash": -7388.0,
        "pv_5y": 8602.0,
        "gordon_target": 121.0,
        "dcf_targets": {
            "is_lending_fin": False,
            "base_mult": 24.0,
            "bear_mult": 20.0,
            "bull_low_mult": 30.0,
            "bull_high_mult": 32.0,
            "base": 334.0,
            "bear": 279.0,
            "bull_low": 416.0,
            "bull_high": 443.0,
        },
        "fcf_proj": [1779.0, 2064.0, 2394.0, 2777.0, 3221.0],
        "pv_proj": [1593.0, 1655.0, 1718.0, 1785.0, 1853.0],
        "term_op": 5536.0,
        "sma20": 347.0,
        "sma50": 340.0,
        "sma200": 311.0,
        "low_52w": 233.0,
        "high_52w": 360.0,
        "cagr_pat": 25.0,
        "cagr_sales": 20.0,
        "de_val": 0.47,
        "opm_val": 47.6,
        "roe_val": 18.0,
        "pb_val": 6.5,
    }

    db_file = tmp_path / "test_dcf_val.db"
    conn = sqlite3.connect(db_file)
    conn.row_factory = sqlite3.Row
    conn.execute("CREATE TABLE cached_profiles (symbol TEXT PRIMARY KEY, profile_json TEXT)")
    conn.execute(
        "INSERT INTO cached_profiles VALUES (?, ?)",
        ("JSWINFRA.NS", json.dumps({
            "name": "JSW Infrastructure Ltd",
            "current_price": 330.0,
            "fundamentals": {"pe_ratio": 50.4},
            "dcf_model": {"intrinsic_value": 334.0, "wacc": 11.7, "valuation_rating": "Fairly Valued"},
        })),
    )
    conn.commit()
    conn.close()

    @contextmanager
    def _fake_db():
        c = sqlite3.connect(db_file)
        c.row_factory = sqlite3.Row
        try:
            yield c
        finally:
            c.close()

    monkeypatch.setattr(agent_mod, "get_db", _fake_db)
    monkeypatch.setattr(
        ve_mod,
        "generate_valuation_expectations",
        lambda sym: {"symbol": "JSWINFRA.NS", "cmp": 330.0, "current_pe": 50.4, "scenarios": {"base": {"cagr_pct": 26.5, "growth_pct": 34.0}}},
    )
    monkeypatch.setattr(pdf_mod, "_extract_dossier_intelligence", lambda sym: fake_info)

    base_out = mcp_mod.get_dcf_valuation("JSWINFRA")
    assert base_out["intrinsic_value"] == 334.0
    assert base_out["wacc_pct"] == 11.7
    assert base_out["standard_dcf_vs_reverse_dcf"]["alignment"] == "aligned_bullish"
    assert "Both models align positively" in base_out["standard_dcf_vs_reverse_dcf"]["relationship_summary"]
    mj = base_out["standard_dcf_vs_reverse_dcf"]["methodology_and_justification"]
    assert "What is the stock worth today?" in mj["standard_dcf_lens"]
    assert "5-year annual return (CAGR)" in mj["reverse_dcf_lens"]
    assert "aligned_bullish" in mj["classification_justification"]
    assert set(mj["state_definitions"].keys()) == {"aligned_bullish", "aligned_bearish", "mixed"}

    stressed = mcp_mod.get_dcf_valuation("JSWINFRA", wacc_override=13.5, exit_mult_override=18.0)
    assert stressed["wacc_pct"] == 13.5
    assert stressed["tripartite_dcf"]["cost_of_capital"]["base_exit_multiple"] == 18.0
    assert stressed["intrinsic_value"] < base_out["intrinsic_value"]


def test_copilot_fastpath_parallel_pruning_and_cache(monkeypatch):
    import backend.copilot_engine as copilot
    import backend.mcp_server as mcp_mod

    call_counts = {"dcf": 0, "rev": 0}

    def _fake_dcf(symbol: str):
        call_counts["dcf"] += 1
        return {"symbol": symbol, "intrinsic_value": 334.0}

    def _fake_rev(symbol: str):
        call_counts["rev"] += 1
        return {"symbol": symbol, "cmp": 330.0}

    monkeypatch.setattr(mcp_mod, "get_dcf_valuation", _fake_dcf)
    monkeypatch.setattr(mcp_mod, "get_reverse_dcf", _fake_rev)

    gemini_calls = []

    def _fake_gemini(contents, declarations, model=None, timeout=35):
        gemini_calls.append((list(contents), declarations))
        return {"candidates": [{"content": {"parts": [{"text": "JSWINFRA DCF is Rs. 334 vs CMP Rs. 330."}]}}]}

    monkeypatch.setattr(copilot, "_call_gemini_with_tools", _fake_gemini)

    # 1. Explicit template prompt skips Step-1 LLM and sends 1 Gemini synthesis call with grounded pre-fetched context (no synthetic functionCall)
    res1 = copilot.run_copilot_chat("Run get_dcf_valuation(symbol='JSWINFRA') and summarize.")
    assert res1["status"] == "success"
    assert res1["steps"] == 1
    assert len(gemini_calls) == 1
    assert res1["tools_used"][0]["tool"] == "get_dcf_valuation"
    sent_contents, sent_decls = gemini_calls[0]
    assert sent_contents[-1]["role"] == "user"
    assert any("Pre-fetched ApexQuant Tool Results" in p.get("text", "") for p in sent_contents[-1]["parts"])
    assert sent_decls == []

    # Also verify _prune_declarations narrows 41 tools for free-form DCF prompts
    _, all_decls = copilot.build_tool_registry()
    pruned = copilot._prune_declarations("What is the DCF intrinsic value and WACC for JSWINFRA?", all_decls)
    assert len(pruned) < len(copilot.COPILOT_TOOL_NAMES)

    # 2. Repeat call hits 90s read-only cache
    res2 = copilot.run_copilot_chat("Run get_dcf_valuation(symbol='JSWINFRA') again.")
    assert res2["status"] == "success"
    assert call_counts["dcf"] == 1

    # 3. Chained prompt with bare tool name does NOT trigger fast-path
    callables, _ = copilot.build_tool_registry()
    assert copilot._extract_fastpath_calls("Run compare_stocks_battleground('JSWINFRA') and then get_dcf_valuation on top 2", callables) is None

    # 4. Parallel tool execution helper runs >1 tools concurrently and preserves order
    used, parts = copilot._execute_tool_calls(
        [{"name": "get_dcf_valuation", "args": {"symbol": "TCS"}}, {"name": "get_reverse_dcf", "args": {"symbol": "TCS"}}],
        callables,
        step=1,
        emit_fn=lambda e: None,
    )
    assert [u["tool"] for u in used] == ["get_dcf_valuation", "get_reverse_dcf"]
    assert [p["functionResponse"]["name"] for p in parts] == ["get_dcf_valuation", "get_reverse_dcf"]
    assert call_counts["rev"] == 1

    # 5. Debate Fast-Path automatically bundles all 5 IC debate tools for Bull vs. Bear prompts
    debate_calls = copilot._extract_fastpath_calls("Run Bull vs. Bear debate for JSWINFRA", callables)
    assert debate_calls is not None
    assert [c["name"] for c in debate_calls] == [
        "get_full_dossier_context",
        "get_vsa_and_delivery_audit",
        "get_returns_and_drawdown",
        "get_stock_catalysts_and_news",
        "run_rule_scan",
    ]
    assert all(c["args"]["symbol"] == "JSWINFRA" for c in debate_calls)

    # 6. Explicit calls containing words like 'each' or 'peers' still hit Fast-Path
    dcf_calls = copilot._extract_fastpath_calls(
        "Run get_dcf_valuation(symbol='JSWINFRA') showing % upside/downside in each cell.", callables
    )
    assert dcf_calls == [{"name": "get_dcf_valuation", "args": {"symbol": "JSWINFRA"}}]
    bg_calls = copilot._extract_fastpath_calls(
        "Run compare_stocks_battleground(symbols='JSWINFRA') to auto-discover sector peers.", callables
    )
    assert bg_calls == [{"name": "compare_stocks_battleground", "args": {"symbols": "JSWINFRA"}}]
    # Bare zero-arg + symbol-arg tools also hit Fast-Path when not chained
    combo_calls = copilot._extract_fastpath_calls(
        "Run audit_portfolio_health, get_alerts_summary, and get_dcf_valuation for JSWINFRA", callables
    )
    assert [c["name"] for c in combo_calls] == ["audit_portfolio_health", "get_alerts_summary", "get_dcf_valuation"]
    assert combo_calls[2]["args"] == {"symbol": "JSWINFRA"}


def test_thinking_mode_router_and_execution(monkeypatch):
    import backend.copilot_engine as copilot
    import backend.mcp_server as mcp_mod

    monkeypatch.setenv("GEMINI_HEAVY_MODEL", "gemini-2.5-pro")

    # Step-1 tool selection is always 0 on 500-RPD flash-lite regardless of mode
    assert copilot._resolve_thinking_settings("heavy", "debate JSWINFRA", [], is_synthesis=False)[:2] == (0, "gemini-3.5-flash-lite")

    # Synthesis routing across all 4 modes
    assert copilot._resolve_thinking_settings("fast", "debate JSWINFRA", [{"tool": "a"}, {"tool": "b"}], True)[:2] == (0, "gemini-3.5-flash-lite")
    assert copilot._resolve_thinking_settings("auto", "show dcf", [{"tool": "get_dcf_valuation"}], True)[:2] == (0, "gemini-3.5-flash-lite")
    assert copilot._resolve_thinking_settings("auto", "run smc and dcf", [{"tool": "a"}, {"tool": "b"}], True)[:2] == (1024, "gemini-3.6-flash")
    assert copilot._resolve_thinking_settings("auto", "should I buy or wait on JSWINFRA?", [{"tool": "get_dcf_valuation"}], True)[:2] == (2048, "gemini-3.6-flash")
    assert copilot._resolve_thinking_settings("auto", "summarize", [{"tool": "analyze_company_filing"}], True)[:2] == (2048, "gemini-3.6-flash")
    assert copilot._resolve_thinking_settings("expert", "run dcf", [{"tool": "get_dcf_valuation"}], True)[:2] == (4096, "gemini-3.8-flash")
    h_budget, h_model, h_timeout, h_lbl = copilot._resolve_thinking_settings("heavy", "run dcf", [{"tool": "get_dcf_valuation"}], True)
    assert h_budget == 8192
    assert h_model == "gemini-2.5-pro"
    assert h_timeout == 90
    assert "Heavy" in h_lbl

    # Verify run_copilot_chat forwards thinking_budget to _call_gemini_with_tools
    monkeypatch.setattr(mcp_mod, "get_dcf_valuation", lambda symbol: {"symbol": symbol, "intrinsic_value": 334.0})
    seen_budgets = []

    def _fake_gem(contents, declarations, model=None, timeout=35, thinking_budget=0):
        seen_budgets.append((thinking_budget, model, timeout))
        return {"candidates": [{"content": {"parts": [{"text": "Done."}]}}]}

    monkeypatch.setattr(copilot, "_call_gemini_with_tools", _fake_gem)
    out = copilot.run_copilot_chat("Run get_dcf_valuation(symbol='JSWINFRA')", thinking_mode="expert")
    assert out["thinking_mode"] == "expert"
    assert "Expert" in out["thinking_label"]
    assert seen_budgets == [(4096, "gemini-3.8-flash", 65)]


def test_per_model_cooldown_keeps_same_key_available_for_other_models(monkeypatch):
    import requests as req_lib
    import backend.copilot_engine as copilot

    monkeypatch.setattr(copilot, "_get_gemini_keys_pool", lambda: ["SINGLE_KEY_999999"])
    monkeypatch.setattr(copilot, "_MODEL_KEY_COOLDOWN", {})
    monkeypatch.setattr(copilot, "GEMINI_KEYS_BLACKLIST", set())
    monkeypatch.setattr(copilot, "_select_gemini_key", lambda keys: (keys[0], copilot._mask_key(keys[0])))

    class _Resp:
        def __init__(self, status_code, payload=None, text=""):
            self.status_code = status_code
            self._payload = payload or {}
            self.text = text

        def json(self):
            return self._payload

    def _fake_post(url, json=None, timeout=None):
        if "gemini-3.6-flash:" in url:
            return _Resp(429, text="RPD limit on 3.6-flash")
        return _Resp(200, payload={"candidates": [{"content": {"parts": [{"text": "OK"}]}}]})

    monkeypatch.setattr(req_lib, "post", _fake_post)
    res = copilot._call_gemini_with_tools([{"role": "user", "parts": [{"text": "hi"}]}], [], model="gemini-3.6-flash")
    assert res["_model_used"] == "gemini-3.5-flash-lite"
    mask = copilot._mask_key("SINGLE_KEY_999999")
    assert (mask, "gemini-3.6-flash") in copilot._MODEL_KEY_COOLDOWN
    assert (mask, "gemini-3.5-flash-lite") not in copilot._MODEL_KEY_COOLDOWN


def test_all_five_keys_tried_round_robin_before_model_fallback(monkeypatch):
    import requests as req_lib
    import backend.copilot_engine as copilot

    five_keys = ["KEY_A_111111", "KEY_B_222222", "KEY_C_333333", "KEY_D_444444", "KEY_E_555555"]
    monkeypatch.setattr(copilot, "_get_gemini_keys_pool", lambda: five_keys)
    monkeypatch.setattr(copilot, "_MODEL_KEY_COOLDOWN", {})
    monkeypatch.setattr(copilot, "_MODEL_RR_INDEX", {})
    monkeypatch.setattr(copilot, "GEMINI_KEYS_BLACKLIST", set())
    monkeypatch.setattr(copilot, "_select_gemini_key", lambda keys: (keys[0], copilot._mask_key(keys[0])))

    seen = []

    class _Resp:
        def __init__(self, status_code, payload=None, text=""):
            self.status_code = status_code
            self._payload = payload or {}
            self.text = text

        def json(self):
            return self._payload

    def _fake_post(url, json=None, timeout=None):
        seen.append(url)
        # First 4 keys hit RPD 429 on 3.6-flash; 5th key succeeds on 3.6-flash!
        if "KEY_E_555555" not in url:
            return _Resp(429, text="Exceeded per day quota")
        return _Resp(200, payload={"candidates": [{"content": {"parts": [{"text": "OK5"}]}}]})

    monkeypatch.setattr(req_lib, "post", _fake_post)
    res = copilot._call_gemini_with_tools([{"role": "user", "parts": [{"text": "hi"}]}], [], model="gemini-3.6-flash")
    assert res["_model_used"] == "gemini-3.6-flash"
    assert len(seen) == 5
    assert all("gemini-3.6-flash:" in u for u in seen)


def test_llm_config_call_gemini_smart_flagship_first_tiers(monkeypatch):
    import requests as req_lib
    import backend.llm_config as lc

    monkeypatch.setattr(lc, "_get_gemini_keys_pool", lambda: ["KEY_X_123456"])
    monkeypatch.setattr(lc, "MODEL_KEY_COOLDOWN", {})
    monkeypatch.setattr(lc, "MODEL_RR_INDEX", {})
    monkeypatch.setattr(lc, "GEMINI_KEYS_BLACKLIST", set())

    called = []

    class _Resp:
        status_code = 200
        def json(self):
            return {"candidates": [{"content": {"parts": [{"text": "OK"}]}}]}

    def _fake_post(url, json=None, timeout=None):
        called.append((url, json))
        return _Resp()

    monkeypatch.setattr(req_lib, "post", _fake_post)

    _, m_fast, _ = lc.call_gemini_smart({"contents": []}, tier="fast")
    _, m_auto, _ = lc.call_gemini_smart({"contents": []}, tier="auto")
    _, m_exp, _ = lc.call_gemini_smart({"contents": []}, tier="expert")

    assert m_fast == "gemini-3.6-flash"
    assert m_auto == "gemini-3.8-flash"
    assert m_exp == "gemini-4-hydrogen"
    assert called[2][1]["generationConfig"]["thinkingConfig"] == {"thinkingLevel": "medium"}

    # Generic HTTP 400 on thinkingConfig (without 'thinking' in error text) retries cleanly without thinkingConfig
    class _Resp400:
        status_code = 400
        text = '{"error": {"code": 400, "message": "Request contains an invalid argument.", "status": "INVALID_ARGUMENT"}}'

    attempts = {"n": 0}

    def _fake_400_then_ok(url, json=None, timeout=None):
        attempts["n"] += 1
        if "thinkingConfig" in (json or {}).get("generationConfig", {}):
            return _Resp400()
        return _Resp()

    monkeypatch.setattr(req_lib, "post", _fake_400_then_ok)
    res_ok, m_used, _ = lc.call_gemini_smart({"contents": []}, tier="fast")
    assert res_ok is not None
    assert m_used == "gemini-3.6-flash"
    assert attempts["n"] == 2


def test_medium_mode_and_synthesis_token_streaming(monkeypatch):
    import json
    import requests as req_lib
    import backend.copilot_engine as copilot
    import backend.llm_config as lc
    import backend.mcp_server as mcp_mod

    assert copilot._resolve_thinking_settings("medium", "run dcf", [{"tool": "get_dcf_valuation"}], True)[:3] == (
        3072,
        "gemini-4-hydrogen",
        45,
    )

    monkeypatch.setattr(lc, "_get_gemini_keys_pool", lambda: ["KEY_S_123456"])
    monkeypatch.setattr(lc, "MODEL_KEY_COOLDOWN", {})
    monkeypatch.setattr(lc, "MODEL_RR_INDEX", {})
    monkeypatch.setattr(lc, "GEMINI_KEYS_BLACKLIST", set())
    monkeypatch.setattr(mcp_mod, "get_dcf_valuation", lambda symbol: {"symbol": symbol, "intrinsic_value": 334.0})

    sse_lines = [
        'data: {"candidates": [{"content": {"parts": [{"text": "thinking...", "thought": true}]}}]}',
        'data: {"candidates": [{"content": {"parts": [{"text": "JSWINFRA "}]}}]}',
        'data: {"candidates": [{"content": {"parts": [{"text": "DCF is Rs. 334."}]}}]}',
        'data: [DONE]',
    ]

    class _StreamResp:
        status_code = 200
        def iter_lines(self, decode_unicode=True):
            return iter(sse_lines)

    monkeypatch.setattr(req_lib, "post", lambda *a, **kw: _StreamResp())

    events = []
    out = copilot.run_copilot_chat(
        "Run get_dcf_valuation(symbol='JSWINFRA')",
        on_event=events.append,
        thinking_mode="medium",
    )
    assert out["status"] == "success"
    assert out["reply"] == "JSWINFRA DCF is Rs. 334."
    assert out["thinking_mode"] == "medium"
    assert "Medium" in out["thinking_label"]
    deltas = [e["text"] for e in events if e.get("type") == "delta"]
    assert deltas == ["JSWINFRA ", "DCF is Rs. 334."]













