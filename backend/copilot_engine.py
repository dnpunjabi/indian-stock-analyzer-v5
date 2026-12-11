"""
ApexQuant AI Copilot Engine (Gemini Function Calling + 34 MCP Tools).

Reuses the exact deterministic/cached functions from `backend.mcp_server` and
Gemini key rotation from `backend.llm_config`, enforcing strict anti-hallucination
grounding and returning full tool-provenance metadata.
"""

import inspect
import json
import os
import re
from typing import Any, Callable, Dict, List, Optional, Tuple

import requests

import backend.mcp_server as mcp_srv
from backend.llm_config import (
    _get_gemini_keys_pool,
    _mask_key,
    _select_gemini_key,
)

# All 34 ApexQuant MCP tool names exposed to the in-app Copilot
COPILOT_TOOL_NAMES: List[str] = [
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
]

SYSTEM_PROMPT = (
    "You are ApexQuant AI Copilot, an institutional Indian equity research assistant.\n"
    "STRICT ANTI-HALLUCINATION RULES:\n"
    "1. NEVER invent, estimate, or guess stock prices, ratios, P&L, portfolio holdings, dates, or screener results.\n"
    "2. Always call the relevant ApexQuant tool(s) before answering data questions.\n"
    "3. Only cite numbers, symbols, dates, and verdicts directly returned in tool outputs in this turn.\n"
    "4. If a tool returns an error or empty data, state that clearly instead of guessing.\n"
    "5. Format answers cleanly with Markdown headings, bullet points, and tables (use Rs. or ₹ for INR).\n"
    "6. For write actions (add_to_watchlist, remove_from_watchlist, create_price_alert, delete_price_alert, "
    "or live WhatsApp sends with preview_only=False), only invoke them when the user explicitly requests that action."
)


def _python_type_to_gemini(ann: Any) -> str:
    if ann is int:
        return "INTEGER"
    if ann is float:
        return "NUMBER"
    if ann is bool:
        return "BOOLEAN"
    return "STRING"


def build_tool_registry() -> Tuple[Dict[str, Callable[..., Any]], List[Dict[str, Any]]]:
    """Builds the callable map and Gemini functionDeclarations for all ApexQuant tools."""
    callables: Dict[str, Callable[..., Any]] = {}
    declarations: List[Dict[str, Any]] = []

    for name in COPILOT_TOOL_NAMES:
        fn = getattr(mcp_srv, name, None)
        if not callable(fn):
            continue
        callables[name] = fn

        sig = inspect.signature(fn)
        props: Dict[str, Any] = {}
        required: List[str] = []

        for param_name, param in sig.parameters.items():
            schema: Dict[str, Any] = {
                "type": _python_type_to_gemini(param.annotation),
                "description": f"Parameter {param_name}",
            }
            if param.default is inspect.Parameter.empty:
                required.append(param_name)
            else:
                schema["description"] = f"Parameter {param_name} (default: {param.default!r})"
            props[param_name] = schema

        doc = inspect.getdoc(fn) or f"Executes ApexQuant tool {name}."
        # Keep declaration concise for Gemini token efficiency
        doc_clean = re.sub(r"\s+", " ", doc).strip()[:500]

        decl: Dict[str, Any] = {
            "name": name,
            "description": doc_clean,
            "parameters": {
                "type": "OBJECT",
                "properties": props,
            },
        }
        if required:
            decl["parameters"]["required"] = required
        declarations.append(decl)

    return callables, declarations


def _compact_tool_payload(res: Any, max_chars: int = 24000) -> Any:
    """Keeps tool payloads within safe Gemini context size while preserving JSON structure."""
    try:
        raw = json.dumps(res, default=str)
        if len(raw) <= max_chars:
            return res
        return {
            "_truncated": True,
            "_original_chars": len(raw),
            "preview_json": raw[:max_chars],
        }
    except Exception:
        return {"result": str(res)[:max_chars]}


def _call_gemini_with_tools(
    contents: List[Dict[str, Any]],
    declarations: List[Dict[str, Any]],
    model: Optional[str] = None,
    timeout: int = 45,
) -> Dict[str, Any]:
    """Calls Gemini generateContent with tool declarations and key rotation."""
    keys = _get_gemini_keys_pool()
    if not keys:
        raise RuntimeError("No Gemini API keys configured on server.")

    model_name = model or os.environ.get("GEMINI_FAST_MODEL", "gemini-2.5-flash")
    payload = {
        "systemInstruction": {"parts": [{"text": SYSTEM_PROMPT}]},
        "contents": contents,
        "tools": [{"functionDeclarations": declarations}],
        "toolConfig": {"functionCallingConfig": {"mode": "AUTO"}},
        "generationConfig": {"temperature": 0.15},
    }

    last_err = "Unknown Gemini error"
    tried = set()
    for _ in range(len(keys)):
        key, mask = _select_gemini_key(keys)
        if not key or key in tried:
            break
        tried.add(key)
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={key}"
        try:
            resp = requests.post(url, json=payload, timeout=timeout)
            if resp.status_code == 200:
                return resp.json()
            last_err = f"HTTP {resp.status_code} ({_mask_key(key)}): {resp.text[:300]}"
            if resp.status_code in (400, 404):
                # Bad request / invalid model — don't spin through all keys
                break
        except Exception as e:
            last_err = f"Request error ({mask}): {e}"

    raise RuntimeError(f"Gemini Copilot request failed: {last_err}")


def run_copilot_chat(
    message: str,
    history: Optional[List[Dict[str, str]]] = None,
    active_symbol: Optional[str] = None,
    max_steps: int = 6,
) -> Dict[str, Any]:
    """
    Runs a grounded multi-step Gemini Function Calling loop against ApexQuant's 34 tools.
    Returns:
      {
        "status": "success" | "error",
        "reply": str,
        "tools_used": [{"tool": str, "args": dict, "ok": bool, "data": any}],
        "steps": int
      }
    """
    user_msg = (message or "").strip()
    if not user_msg:
        return {"status": "error", "reply": "Please enter a question or select a workflow template.", "tools_used": [], "steps": 0}

    callables, declarations = build_tool_registry()
    contents: List[Dict[str, Any]] = []

    for h in (history or [])[-8:]:
        role = "model" if h.get("role") in ("assistant", "model") else "user"
        txt = str(h.get("content") or h.get("text") or "").strip()
        if txt:
            contents.append({"role": role, "parts": [{"text": txt}]})

    if active_symbol and active_symbol.strip():
        user_msg_with_ctx = (
            f"[Active UI Stock Context: {active_symbol.strip().upper()} — use this symbol only if the user's request refers to 'this stock' or omits a symbol when one is required]\n"
            f"{user_msg}"
        )
    else:
        user_msg_with_ctx = user_msg

    contents.append({"role": "user", "parts": [{"text": user_msg_with_ctx}]})
    tools_used: List[Dict[str, Any]] = []

    for step in range(1, max_steps + 1):
        resp_json = _call_gemini_with_tools(contents, declarations)
        candidates = resp_json.get("candidates") or []
        if not candidates:
            return {
                "status": "error",
                "reply": "Gemini returned an empty response. Please try again.",
                "tools_used": tools_used,
                "steps": step,
            }

        model_content = candidates[0].get("content") or {}
        parts = model_content.get("parts") or []
        contents.append({"role": "model", "parts": parts})

        fn_calls = [p["functionCall"] for p in parts if isinstance(p, dict) and "functionCall" in p]
        if not fn_calls:
            text_parts = [p.get("text", "") for p in parts if isinstance(p, dict) and "text" in p]
            final_text = "\n".join(t for t in text_parts if t).strip()
            return {
                "status": "success",
                "reply": final_text or "Completed.",
                "tools_used": tools_used,
                "steps": step,
            }

        fn_response_parts: List[Dict[str, Any]] = []
        for fc in fn_calls:
            t_name = fc.get("name", "")
            t_args = fc.get("args") or {}
            fn = callables.get(t_name)
            if not fn:
                tool_out: Any = {"error": f"Unknown tool '{t_name}'"}
                ok = False
            else:
                try:
                    tool_out = fn(**t_args)
                    ok = not (isinstance(tool_out, dict) and "error" in tool_out)
                except Exception as e:
                    tool_out = {"error": f"Tool '{t_name}' failed: {e}"}
                    ok = False

            compact = _compact_tool_payload(tool_out)
            tools_used.append({
                "tool": t_name,
                "args": t_args,
                "ok": ok,
                "data": compact,
            })
            fn_response_parts.append({
                "functionResponse": {
                    "name": t_name,
                    "response": {"result": compact},
                }
            })

        contents.append({"role": "user", "parts": fn_response_parts})

    return {
        "status": "success",
        "reply": "Reached tool execution step limit. Here are the tool results collected so far.",
        "tools_used": tools_used,
        "steps": max_steps,
    }
