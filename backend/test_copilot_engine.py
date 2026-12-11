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
