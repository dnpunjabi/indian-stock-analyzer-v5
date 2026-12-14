import os
import base64
import json
import sqlite3
import threading
import requests
from datetime import datetime, timedelta
from dotenv import load_dotenv

# Task-type constants for hybrid routing
TASK_HEAVY = "heavy"   # CFA Fundamentals, CIO Synthesis, Portfolio Doctor
TASK_FAST  = "fast"    # Co-Pilot Chat, Sentiment, Technical, News synthesis

# Dynamic Key Rotation State Manager Structures
_rotation_lock = threading.Lock()
_active_key_index = 0

GEMINI_KEYS_COOLDOWN = {}   # key_mask -> datetime
GEMINI_KEYS_BLACKLIST = set() # key_mask
MODEL_KEY_COOLDOWN = {}     # (key_mask, model_name) -> unix_ts
MODEL_RR_INDEX = {}         # model_name -> int

TIER_MODEL_CHAINS = {
    "fast": [
        "gemini-3.6-flash",
        "gemini-3.5-flash-lite",
        "gemini-3.1-flash-lite",
        "gemini-3.8-flash",
        "gemini-2.5-flash",
    ],
    "auto": [
        "gemini-3.8-flash",
        "gemini-3.6-flash",
        "gemini-4-hydrogen",
        "gemini-3.5-flash-lite",
        "gemini-3.1-flash-lite",
        "gemini-2.5-flash",
    ],
    "medium": [
        "gemini-4-hydrogen",
        "gemini-3.8-flash",
        "gemini-3.6-flash",
        "gemini-3.5-flash-lite",
        "gemini-2.5-flash",
    ],
    "expert": [
        "gemini-4-hydrogen",
        "gemini-3.8-flash",
        "gemini-3.6-flash",
        "gemini-3-flash",
        "gemini-3.5-flash-lite",
        "gemini-2.5-flash",
    ],
    "heavy": [
        "gemini-4-hydrogen",
        "gemini-3.8-flash",
        "gemini-3.6-flash",
        "gemini-3-flash",
        "gemini-3.5-flash-lite",
        "gemini-2.5-flash",
    ],
}

TIER_THINKING_DEFAULTS = {
    "fast": (0, 35.0),
    "auto": (1024, 50.0),
    "medium": (3072, 45.0),
    "expert": (4096, 65.0),
    "heavy": (8192, 90.0),
}

# SerpAPI Dynamic Key Rotation State Manager Structures
_serpapi_lock = threading.Lock()
SERPAPI_KEYS_COOLDOWN = {}    # key_mask -> datetime
SERPAPI_KEYS_BLACKLIST = set()  # key_mask

def _decode_key(encoded_str: str) -> str:
    if not encoded_str:
        return ""
    try:
        if encoded_str.startswith("b64_"):
            return base64.b64decode(encoded_str[4:].encode("utf-8")).decode("utf-8")
        return encoded_str
    except Exception:
        return encoded_str

def _mask_key(key: str) -> str:
    if not key:
        return ""
    if len(key) < 10:
        return f"{key[:3]}...{key[-3:]}" if len(key) > 6 else key
    return f"{key[:6]}...{key[-4:]}"

def _get_gemini_keys_pool() -> list:
    """Aggregates all Gemini keys from environment variables and the database."""
    pool = []
    
    # 1. Load from environment variables (GEMINI_API_KEY, GEMINI_API_KEY_1, GEMINI_API_KEY_99, etc.)
    for k, v in os.environ.items():
        if k.startswith("GEMINI_API_KEY"):
            val = v.strip()
            if val and val not in pool:
                pool.append(val)
        
    # 2. Load from SQLite database
    db_dir = os.environ.get("DATABASE_DIR", os.path.join(os.path.dirname(__file__), "data"))
    db_path = os.path.join(db_dir, "watchlist_database.db")
    
    if os.path.exists(db_path):
        try:
            conn = sqlite3.connect(db_path)
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute("SELECT value FROM alert_settings WHERE key = 'gemini_keys_pool'")
            row = cursor.fetchone()
            if row and row["value"]:
                encoded_list = json.loads(row["value"])
                if isinstance(encoded_list, list):
                    for k in encoded_list:
                        decoded = _decode_key(k)
                        if decoded and decoded not in pool:
                            pool.append(decoded)
            conn.close()
        except Exception as e:
            print(f"[LLM Rotation] Error loading keys from database: {e}")
            
    return pool


def _parse_serpapi_raw_keys(raw_value) -> list:
    """Normalizes a SerpAPI key string, JSON list string, or list into a clean list of keys."""
    if not raw_value:
        return []
    if isinstance(raw_value, list):
        items = raw_value
    else:
        s = str(raw_value).strip()
        if not s:
            return []
        if s.startswith("["):
            try:
                parsed = json.loads(s)
                items = parsed if isinstance(parsed, list) else [s]
            except Exception:
                items = s.split(",")
        else:
            items = s.split(",")
    out = []
    for item in items:
        k = str(item).strip()
        if k and k not in out:
            out.append(k)
    return out


def get_serpapi_keys_pool(extra_keys=None, include_cooldown: bool = False) -> list:
    """
    Aggregates all SerpAPI keys from .env (SERPAPI_API_KEY*) and SQLite alert_settings,
    filtering out blacklisted (401/403) and cooled-down (429) keys unless include_cooldown=True.
    If extra_keys is explicitly provided and non-empty, those keys are used (still filtered
    against blacklist/cooldown) before falling back to env/DB only when extra_keys is empty.
    """
    pool = []

    def _add_many(candidates):
        for k in _parse_serpapi_raw_keys(candidates):
            if k not in pool:
                pool.append(k)

    if extra_keys:
        _add_many(extra_keys)
    else:
        # 1. Load from environment variables in deterministic sorted order
        for env_name, env_val in sorted(os.environ.items()):
            if env_name.startswith("SERPAPI_API_KEY") and env_val and env_val.strip():
                _add_many(env_val)

        # 2. Load from SQLite database (saved via Settings UI)
        db_dir = os.environ.get("DATABASE_DIR", os.path.join(os.path.dirname(__file__), "data"))
        db_path = os.path.join(db_dir, "watchlist_database.db")
        if os.path.exists(db_path):
            try:
                conn = sqlite3.connect(db_path)
                conn.row_factory = sqlite3.Row
                cursor = conn.cursor()
                cursor.execute("SELECT value FROM alert_settings WHERE key = 'serpapi_api_key'")
                row = cursor.fetchone()
                if row and row["value"]:
                    decoded = _decode_key(row["value"])
                    _add_many(decoded)
                conn.close()
            except Exception as e:
                print(f"[SerpApi Key Pool] DB fetch error: {e}")

    if include_cooldown:
        return pool

    now = datetime.now()
    active = []
    with _serpapi_lock:
        for k in pool:
            mask = _mask_key(k)
            if mask in SERPAPI_KEYS_BLACKLIST:
                continue
            exp = SERPAPI_KEYS_COOLDOWN.get(mask)
            if exp:
                if exp > now:
                    continue
                SERPAPI_KEYS_COOLDOWN.pop(mask, None)
            active.append(k)
    return active


def mark_serpapi_key_failed(key: str, status_code: int) -> None:
    """Marks a SerpAPI key in cooldown (429 quota) or blacklist (401/403 invalid)."""
    if not key:
        return
    mask = _mask_key(key)
    cooldown_mins = int(os.environ.get("SERPAPI_COOLDOWN_MINUTES", "60"))
    with _serpapi_lock:
        if status_code in (401, 403):
            SERPAPI_KEYS_BLACKLIST.add(mask)
            print(f"[SerpApi Key Pool] Blacklisted invalid key {mask} (HTTP {status_code}).")
        elif status_code == 429:
            SERPAPI_KEYS_COOLDOWN[mask] = datetime.now() + timedelta(minutes=cooldown_mins)
            print(f"[SerpApi Key Pool] Key {mask} quota exhausted (HTTP 429). Cooldown for {cooldown_mins}m.")


def clear_serpapi_key_state(keys=None) -> None:
    """Clears cooldown/blacklist state for specific keys (e.g. after UI save) or all keys."""
    with _serpapi_lock:
        if keys is None:
            SERPAPI_KEYS_COOLDOWN.clear()
            SERPAPI_KEYS_BLACKLIST.clear()
            return
        for k in _parse_serpapi_raw_keys(keys):
            mask = _mask_key(k)
            SERPAPI_KEYS_COOLDOWN.pop(mask, None)
            SERPAPI_KEYS_BLACKLIST.discard(mask)

def get_gemini_keys_health() -> list:
    """Returns the masked status of all configured keys for dynamic health API."""
    keys = _get_gemini_keys_pool()
    health_list = []
    now = datetime.now()
    
    with _rotation_lock:
        for k in keys:
            mask = _mask_key(k)
            status = "active"
            cooldown_rem = 0
            
            if mask in GEMINI_KEYS_BLACKLIST:
                status = "blacklisted"
            elif mask in GEMINI_KEYS_COOLDOWN:
                rem = (GEMINI_KEYS_COOLDOWN[mask] - now).total_seconds()
                if rem > 0:
                    status = "cooldown"
                    cooldown_rem = int(rem)
                else:
                    # Cooldown expired
                    GEMINI_KEYS_COOLDOWN.pop(mask, None)
                    
            health_list.append({
                "masked_key": mask,
                "status": status,
                "cooldown_remaining": cooldown_rem
            })
            
    return health_list

def _select_gemini_key(keys: list) -> tuple:
    """Selects the next available key that is not blacklisted and not in cooldown."""
    global _active_key_index
    if not keys:
        return None, None
        
    now = datetime.now()
    
    with _rotation_lock:
        strategy = os.environ.get("GEMINI_ROTATION_STRATEGY", "sequential").lower()
        start_idx = _active_key_index if strategy == "round_robin" else 0
        pool_len = len(keys)
        
        for offset in range(pool_len):
            idx = (start_idx + offset) % pool_len
            candidate_key = keys[idx]
            mask = _mask_key(candidate_key)
            
            if mask in GEMINI_KEYS_BLACKLIST:
                continue
                
            if mask in GEMINI_KEYS_COOLDOWN:
                if GEMINI_KEYS_COOLDOWN[mask] > now:
                    continue
                else:
                    GEMINI_KEYS_COOLDOWN.pop(mask, None)
                    
            if strategy == "round_robin":
                _active_key_index = (idx + 1) % pool_len
            else:
                _active_key_index = idx
                
            return candidate_key, mask
            
    return None, None

def _format_model_label(model_id: str) -> str:
    if not model_id:
        return "Gemini"
    name = model_id.split("/")[-1]
    parts = [p.capitalize() if p not in ("pro", "flash", "lite") else p.title() for p in name.split("-")]
    label = " ".join(parts)
    if "Gemini" not in label:
        label = "Gemini " + label
    return label

def _get_config():
    """Dynamically load and return configuration from environment variables."""
    from dotenv import load_dotenv
    load_dotenv(override=True)
    
    provider = os.environ.get("LLM_PROVIDER", "groq").lower()
    base_url = os.environ.get("LLM_BASE_URL", "")
    api_key = os.environ.get("LLM_API_KEY", "") or os.environ.get("GROQ_API_KEY", "")
    
    if provider == "gemini":
        heavy_model = os.environ.get("GEMINI_HEAVY_MODEL", "gemini-2.5-flash")
        fast_model = os.environ.get("GEMINI_FAST_MODEL", "gemini-2.5-flash")
        heavy_label = _format_model_label(heavy_model)
        fast_label = _format_model_label(fast_model)
    else:
        heavy_model = os.environ.get("LLM_HEAVY_MODEL", "openai/gpt-oss-120b")
        fast_model = os.environ.get("LLM_FAST_MODEL", "openai/gpt-oss-20b")
        heavy_label = os.environ.get("LLM_HEAVY_LABEL", "Groq GPT OSS 120B")
        fast_label = os.environ.get("LLM_FAST_LABEL", "Groq GPT OSS 20B")
    
    temperature = float(os.environ.get("LLM_TEMPERATURE", "0.2"))
    
    return {
        "provider": provider,
        "base_url": base_url,
        "api_key": api_key,
        "heavy_model": heavy_model,
        "fast_model": fast_model,
        "heavy_label": heavy_label,
        "fast_label": fast_label,
        "temperature": temperature
    }

# Client cache references
_cached_client = None
_cached_key = None
_cached_provider = None
_cached_base_url = None

def _get_client(config=None):
    """Return appropriate client, recreating it dynamically if config changes."""
    global _cached_client, _cached_key, _cached_provider, _cached_base_url
    if config is None:
        config = _get_config()
        
    api_key = config["api_key"]
    provider = config["provider"]
    base_url = config["base_url"]
    
    if provider == "gemini":
        class DummyClient:
            pass
        return DummyClient()
        
    # Recreate client if configuration has changed
    if (_cached_client is None or 
        _cached_key != api_key or 
        _cached_provider != provider or 
        _cached_base_url != base_url):
        
        _cached_client = None
        _cached_key = api_key
        _cached_provider = provider
        _cached_base_url = base_url
        
        try:
            if provider == "groq":
                from groq import Groq
                _cached_client = Groq(api_key=api_key) if api_key else Groq()
                print("[LLM Config] Reinitialized Groq client dynamically.")
            else:
                from openai import OpenAI
                if base_url:
                    _cached_client = OpenAI(api_key=api_key, base_url=base_url)
                else:
                    _cached_client = OpenAI(api_key=api_key)
                print(f"[LLM Config] Reinitialized OpenAI client dynamically (base_url={base_url}).")
        except Exception as e:
            print(f"[LLM Config] Error dynamically initializing client: {e}")
            _cached_client = None
            
    return _cached_client

def call_gemini_smart(
    payload: dict,
    tier: str = "auto",
    primary_model: str = None,
    fallback_models: list = None,
    thinking_budget: int = None,
    timeout: float = None,
    cooldown_store: dict = None,
    rr_store: dict = None,
    key_selector=None,
    keys_pool: list = None,
) -> tuple:
    """
    Shared Flagship-First Gemini REST router:
    - Tries all keys in round-robin order per model before failing over.
    - Tracks 429 cooldowns per (key_mask, model_name): 60s for RPM bursts, 900s for RPD exhaustion.
    - Applies thinkingBudget (or thinkingLevel for gemini-4*) with auto-retry on 400.
    Returns (resp_json_or_None, model_used, last_err).
    """
    keys = _get_gemini_keys_pool() if keys_pool is None else keys_pool
    if not keys:
        return None, "", "No Gemini API keys configured."

    norm_tier = (tier or "auto").strip().lower()
    if norm_tier not in TIER_MODEL_CHAINS:
        norm_tier = "auto"

    default_budget, default_timeout = TIER_THINKING_DEFAULTS[norm_tier]
    t_budget = default_budget if thinking_budget is None else int(thinking_budget)
    req_timeout = float(default_timeout if timeout is None else timeout)
    cd_map = MODEL_KEY_COOLDOWN if cooldown_store is None else cooldown_store
    rr_map = MODEL_RR_INDEX if rr_store is None else rr_store
    sel_fn = _select_gemini_key if key_selector is None else key_selector

    raw_candidates = []
    if primary_model:
        raw_candidates.append(primary_model)
    if fallback_models:
        raw_candidates.extend(fallback_models)
    else:
        raw_candidates.extend(TIER_MODEL_CHAINS[norm_tier])

    candidates = []
    for m in raw_candidates:
        if m and m not in candidates:
            candidates.append(m)

    last_err = "Unknown Gemini error"

    for model_name in candidates:
        tried_keys = set()
        max_key_tries = max(len(keys), 1)
        saw_retryable = False
        with _rotation_lock:
            rr_start = rr_map.get(model_name, 0) % len(keys)
            rr_map[model_name] = (rr_start + 1) % len(keys)
        ordered_keys = keys[rr_start:] + keys[:rr_start]

        for attempt in range(max_key_tries):
            if attempt == 0 and rr_start == 0:
                key, mask = sel_fn(ordered_keys)
            else:
                key, mask = "", ""
            now_ts = time.time()
            if not key or key in tried_keys or cd_map.get((mask, model_name), 0.0) > now_ts:
                next_k = next(
                    (
                        k for k in ordered_keys
                        if k not in tried_keys
                        and _mask_key(k) not in GEMINI_KEYS_BLACKLIST
                        and cd_map.get((_mask_key(k), model_name), 0.0) <= now_ts
                    ),
                    None,
                )
                if next_k:
                    key, mask = next_k, _mask_key(next_k)
                else:
                    if any(cd_map.get((_mask_key(k), model_name), 0.0) > now_ts for k in ordered_keys):
                        saw_retryable = True
                    break

            tried_keys.add(key)
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={key}"
            req_payload = dict(payload)
            gen_cfg = dict(req_payload.get("generationConfig") or {})
            if model_name.startswith("gemini-4"):
                t_lvl = "low" if t_budget <= 2048 else ("medium" if t_budget <= 4096 else "high")
                gen_cfg["thinkingConfig"] = {"thinkingLevel": t_lvl}
            elif "thinkingConfig" not in gen_cfg:
                gen_cfg["thinkingConfig"] = {"thinkingBudget": t_budget}
            req_payload["generationConfig"] = gen_cfg

            try:
                resp = requests.post(url, json=req_payload, timeout=(10, req_timeout))
                if resp.status_code == 400 and "thinkingConfig" in gen_cfg:
                    no_think_cfg = dict(gen_cfg)
                    no_think_cfg.pop("thinkingConfig", None)
                    req_no_think = dict(req_payload)
                    req_no_think["generationConfig"] = no_think_cfg
                    resp = requests.post(url, json=req_no_think, timeout=(10, req_timeout))

                if resp.status_code == 200:
                    res_json = resp.json()
                    if isinstance(res_json, dict):
                        res_json["_model_used"] = model_name
                    return res_json, model_name, ""

                last_err = f"HTTP {resp.status_code} ({mask}, {model_name}): {resp.text[:300]}"
                if resp.status_code == 429:
                    saw_retryable = True
                    low_err = (resp.text or "").lower()
                    cd_sec = 900.0 if ("per day" in low_err or "rpd" in low_err or "daily" in low_err) else 60.0
                    with _rotation_lock:
                        cd_map[(mask, model_name)] = time.time() + cd_sec
                    continue
                if resp.status_code in (401, 403):
                    with _rotation_lock:
                        GEMINI_KEYS_BLACKLIST.add(mask)
                    continue
                if resp.status_code in (400, 404):
                    saw_retryable = True
                    break
                if resp.status_code in (500, 502, 503, 504):
                    saw_retryable = True
                    if attempt + 1 < max_key_tries:
                        time.sleep(0.5)
                    continue
            except (requests.exceptions.Timeout, requests.exceptions.ConnectionError) as e:
                saw_retryable = True
                last_err = f"Request error ({mask}, {model_name}): {e}"
                if attempt + 1 < max_key_tries:
                    time.sleep(0.5)
            except Exception as e:
                last_err = f"Request error ({mask}, {model_name}): {e}"

        if not saw_retryable:
            break

    return None, "", last_err


def call_gemini_smart_stream(
    payload: dict,
    on_delta,
    tier: str = "auto",
    primary_model: str = None,
    fallback_models: list = None,
    thinking_budget: int = None,
    timeout: float = None,
    cooldown_store: dict = None,
    rr_store: dict = None,
    key_selector=None,
    keys_pool: list = None,
) -> tuple:
    """
    Streaming variant of call_gemini_smart using :streamGenerateContent?alt=sse.
    Calls on_delta(text_chunk) live for visible text parts (ignoring hidden thought parts).
    Falls back cleanly to non-streaming call_gemini_smart if streaming returns no text.
    """
    keys = _get_gemini_keys_pool() if keys_pool is None else keys_pool
    if not keys:
        return None, "", "No Gemini API keys configured."

    norm_tier = (tier or "auto").strip().lower()
    if norm_tier not in TIER_MODEL_CHAINS:
        norm_tier = "auto"

    default_budget, default_timeout = TIER_THINKING_DEFAULTS[norm_tier]
    t_budget = default_budget if thinking_budget is None else int(thinking_budget)
    req_timeout = float(default_timeout if timeout is None else timeout)
    cd_map = MODEL_KEY_COOLDOWN if cooldown_store is None else cooldown_store
    rr_map = MODEL_RR_INDEX if rr_store is None else rr_store
    sel_fn = _select_gemini_key if key_selector is None else key_selector

    raw_candidates = []
    if primary_model:
        raw_candidates.append(primary_model)
    if fallback_models:
        raw_candidates.extend(fallback_models)
    else:
        raw_candidates.extend(TIER_MODEL_CHAINS[norm_tier])

    candidates = []
    for m in raw_candidates:
        if m and m not in candidates:
            candidates.append(m)

    last_err = "Unknown Gemini stream error"
    emitted_any = False

    for model_name in candidates:
        tried_keys = set()
        max_key_tries = max(len(keys), 1)
        saw_retryable = False
        with _rotation_lock:
            rr_start = rr_map.get(model_name, 0) % len(keys)
            rr_map[model_name] = (rr_start + 1) % len(keys)
        ordered_keys = keys[rr_start:] + keys[:rr_start]

        for attempt in range(max_key_tries):
            if attempt == 0 and rr_start == 0:
                key, mask = sel_fn(ordered_keys)
            else:
                key, mask = "", ""
            now_ts = time.time()
            if not key or key in tried_keys or cd_map.get((mask, model_name), 0.0) > now_ts:
                next_k = next(
                    (
                        k for k in ordered_keys
                        if k not in tried_keys
                        and _mask_key(k) not in GEMINI_KEYS_BLACKLIST
                        and cd_map.get((_mask_key(k), model_name), 0.0) <= now_ts
                    ),
                    None,
                )
                if next_k:
                    key, mask = next_k, _mask_key(next_k)
                else:
                    if any(cd_map.get((_mask_key(k), model_name), 0.0) > now_ts for k in ordered_keys):
                        saw_retryable = True
                    break

            tried_keys.add(key)
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:streamGenerateContent?alt=sse&key={key}"
            req_payload = dict(payload)
            gen_cfg = dict(req_payload.get("generationConfig") or {})
            if model_name.startswith("gemini-4"):
                t_lvl = "low" if t_budget <= 2048 else ("medium" if t_budget <= 4096 else "high")
                gen_cfg["thinkingConfig"] = {"thinkingLevel": t_lvl}
            elif "thinkingConfig" not in gen_cfg:
                gen_cfg["thinkingConfig"] = {"thinkingBudget": t_budget}
            req_payload["generationConfig"] = gen_cfg

            try:
                resp = requests.post(url, json=req_payload, timeout=(10, req_timeout), stream=True)
                if resp.status_code == 400 and "thinkingConfig" in gen_cfg:
                    no_think_cfg = dict(gen_cfg)
                    no_think_cfg.pop("thinkingConfig", None)
                    req_no_think = dict(req_payload)
                    req_no_think["generationConfig"] = no_think_cfg
                    resp = requests.post(url, json=req_no_think, timeout=(10, req_timeout), stream=True)

                if resp.status_code == 200:
                    resp.encoding = "utf-8"
                    text_chunks = []
                    fn_parts = []
                    for raw_line in resp.iter_lines(decode_unicode=True):
                        if not raw_line:
                            continue
                        line = raw_line.strip()
                        if not line.startswith("data:"):
                            continue
                        data_str = line[5:].strip()
                        if not data_str or data_str == "[DONE]":
                            continue
                        try:
                            chunk_obj = json.loads(data_str)
                        except Exception:
                            continue
                        cands = chunk_obj.get("candidates") or []
                        if not cands:
                            continue
                        parts = (cands[0].get("content") or {}).get("parts") or []
                        for p in parts:
                            if not isinstance(p, dict):
                                continue
                            if "functionCall" in p:
                                fn_parts.append(p)
                            elif "text" in p and not p.get("thought", False):
                                txt = p.get("text") or ""
                                if txt:
                                    text_chunks.append(txt)
                                    emitted_any = True
                                    if on_delta:
                                        try:
                                            on_delta(txt)
                                        except Exception:
                                            pass
                    out_parts = list(fn_parts)
                    if text_chunks:
                        out_parts.append({"text": "".join(text_chunks)})
                    if out_parts:
                        return {
                            "candidates": [{"content": {"parts": out_parts}}],
                            "_model_used": model_name,
                        }, model_name, ""
                    break

                last_err = f"HTTP {resp.status_code} ({mask}, {model_name}): {resp.text[:300]}"
                if resp.status_code == 429:
                    saw_retryable = True
                    low_err = (resp.text or "").lower()
                    cd_sec = 900.0 if ("per day" in low_err or "rpd" in low_err or "daily" in low_err) else 60.0
                    with _rotation_lock:
                        cd_map[(mask, model_name)] = time.time() + cd_sec
                    continue
                if resp.status_code in (401, 403):
                    with _rotation_lock:
                        GEMINI_KEYS_BLACKLIST.add(mask)
                    continue
                if resp.status_code in (400, 404):
                    saw_retryable = True
                    break
                if resp.status_code in (500, 502, 503, 504):
                    saw_retryable = True
                    if attempt + 1 < max_key_tries:
                        time.sleep(0.5)
                    continue
            except (requests.exceptions.Timeout, requests.exceptions.ConnectionError) as e:
                saw_retryable = True
                last_err = f"Stream error ({mask}, {model_name}): {e}"
                if emitted_any:
                    break
                if attempt + 1 < max_key_tries:
                    time.sleep(0.5)
            except Exception as e:
                last_err = f"Stream error ({mask}, {model_name}): {e}"
                if emitted_any:
                    break

        if not saw_retryable or emitted_any:
            break

    if not emitted_any:
        return call_gemini_smart(
            payload=payload,
            tier=norm_tier,
            primary_model=primary_model,
            fallback_models=fallback_models,
            thinking_budget=t_budget,
            timeout=req_timeout,
            cooldown_store=cd_map,
            rr_store=rr_map,
            key_selector=sel_fn,
            keys_pool=keys,
        )
    return None, "", last_err


def _call_gemini_with_rotation(task_type: str,
                              system_prompt: str,
                              user_prompt: str = None,
                              max_tokens: int = 2500,
                              messages: list = None,
                              structured_schema: dict = None,
                              enable_web_search: bool = False) -> tuple:
    """
    Executes a content generation request using the Gemini API key pool.
    Rotates keys dynamically on 429 rate limit or 401/403 auth failures.
    Returns (response_text, success_boolean).
    """
    start_time = time.time()
    keys = _get_gemini_keys_pool()
    if not keys:
        return "ERROR: No Gemini API keys configured.", False
        
    config = _get_config()
    model = config["heavy_model"] if task_type == TASK_HEAVY else config["fast_model"]
    temperature = config["temperature"]
    
    contents = []
    gemini_system = system_prompt
    
    if messages:
        for msg in messages:
            role = msg.get("role")
            content = msg.get("content")
            if role == "system":
                gemini_system = content
            else:
                role_mapped = "user" if role == "user" else "model"
                contents.append({
                    "role": role_mapped,
                    "parts": [{"text": content}]
                })
    else:
        if user_prompt:
            contents.append({
                "role": "user",
                "parts": [{"text": user_prompt}]
            })
            
    safe_max_tokens = min(16384, max(max_tokens, 4096))
    payload = {
        "contents": contents,
        "generationConfig": {
            "temperature": temperature,
            "maxOutputTokens": safe_max_tokens
        }
    }
    
    if gemini_system:
        payload["systemInstruction"] = {
            "parts": [{"text": gemini_system}]
        }
        
    if structured_schema:
        payload["generationConfig"]["responseMimeType"] = "application/json"
    elif enable_web_search:
        payload["tools"] = [{"google_search": {}}]
        
    tier_name = "expert" if task_type == TASK_HEAVY else "fast"
    gemini_timeout = float(os.environ.get("GEMINI_TIMEOUT", "60.0"))
    res_json, model_used, last_err = call_gemini_smart(
        payload=payload,
        tier=tier_name,
        primary_model=model,
        fallback_models=TIER_MODEL_CHAINS[tier_name],
        timeout=gemini_timeout,
    )
    if res_json and "candidates" in res_json and len(res_json["candidates"]) > 0:
        candidate = res_json["candidates"][0]
        finish_reason = candidate.get("finishReason")
        if finish_reason and finish_reason != "STOP":
            print(f"[LLM Rotation Warning] Candidate finishReason: {finish_reason}")
        parts = candidate.get("content", {}).get("parts", [])
        text = "".join([p.get("text", "") for p in parts if "text" in p and not p.get("thought", False)])
        if text:
            _set_last_llm_meta(model_used or model, "gemini", start_time, is_fallback=(model_used != model))
            return text, True
    if "Timeout" in last_err or "timed out" in last_err.lower():
        return f"ERROR_TIMEOUT: Gemini requests timed out: {last_err}", False
    return f"ERROR_ALL_KEYS_EXHAUSTED: {last_err}", False

def _stream_gemini_with_rotation(task_type: str,
                                 system_prompt: str,
                                 user_prompt: str = None,
                                 max_tokens: int = 2500,
                                 messages: list = None):
    """
    Executes a streaming content generation request using the Gemini API key pool.
    Yields chunks of text. Rotates keys on failure before streaming starts.
    """
    keys = _get_gemini_keys_pool()
    if not keys:
        yield "ERROR: No Gemini API keys configured."
        return
        
    config = _get_config()
    model = config["heavy_model"] if task_type == TASK_HEAVY else config["fast_model"]
    temperature = config["temperature"]
    
    contents = []
    gemini_system = system_prompt
    
    if messages:
        for msg in messages:
            role = msg.get("role")
            content = msg.get("content")
            if role == "system":
                gemini_system = content
            else:
                role_mapped = "user" if role == "user" else "model"
                contents.append({
                    "role": role_mapped,
                    "parts": [{"text": content}]
                })
    else:
        if user_prompt:
            contents.append({
                "role": "user",
                "parts": [{"text": user_prompt}]
            })
            
    safe_max_tokens = min(16384, max(max_tokens, 4096))
    payload = {
        "contents": contents,
        "generationConfig": {
            "temperature": temperature,
            "maxOutputTokens": safe_max_tokens
        }
    }
    
    if gemini_system:
        payload["systemInstruction"] = {
            "parts": [{"text": gemini_system}]
        }
        
    gemini_timeout = float(os.environ.get("GEMINI_TIMEOUT", "60.0"))
    max_attempts = len(keys) * 2
    for attempt in range(max_attempts):
        key, mask = _select_gemini_key(keys)
        if not key:
            yield "ERROR_ALL_KEYS_EXHAUSTED: All Gemini API keys are rate-limited or invalid. Falling back."
            return
            
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:streamGenerateContent?key={key}"
        headers = {"Content-Type": "application/json"}
        
        try:
            print(f"[LLM Rotation] Requesting streaming {model} with key {mask} (Attempt {attempt+1}, timeout={gemini_timeout}s)...")
            res = requests.post(url, headers=headers, json=payload, timeout=gemini_timeout, stream=True)
            
            if res.status_code == 200:
                decoder = json.JSONDecoder()
                buffer = ""
                for chunk in res.iter_content(chunk_size=1024, decode_unicode=True):
                    if not chunk:
                        continue
                    buffer += chunk
                    buffer = buffer.strip()
                    
                    if buffer.startswith("["):
                        buffer = buffer[1:].strip()
                    if buffer.startswith(","):
                        buffer = buffer[1:].strip()
                        
                    while buffer:
                        try:
                            obj, idx = decoder.raw_decode(buffer)
                            try:
                                candidate = obj.get("candidates", [{}])[0]
                                finish_reason = candidate.get("finishReason")
                                if finish_reason and finish_reason != "STOP":
                                    print(f"[LLM Stream] Candidate finishReason: {finish_reason}")
                                parts = candidate.get("content", {}).get("parts", [])
                                text_parts = [p.get("text", "") for p in parts if "text" in p and not p.get("thought", False)]
                                text = "".join(text_parts)
                                if text:
                                    yield text
                            except (KeyError, IndexError):
                                pass
                            
                            buffer = buffer[idx:].strip()
                            if buffer.startswith(","):
                                buffer = buffer[1:].strip()
                            if buffer.startswith("]"):
                                buffer = buffer[1:].strip()
                        except json.JSONDecodeError:
                            break

                # Final flush for trailing unparsed buffer
                buffer = buffer.strip()
                if buffer.startswith(","): buffer = buffer[1:].strip()
                if buffer.startswith("]"): buffer = buffer[1:].strip()
                if buffer:
                    try:
                        obj, idx = decoder.raw_decode(buffer)
                        candidate = obj.get("candidates", [{}])[0]
                        parts = candidate.get("content", {}).get("parts", [])
                        text_parts = [p.get("text", "") for p in parts if "text" in p and not p.get("thought", False)]
                        text = "".join(text_parts)
                        if text:
                            yield text
                    except Exception:
                        pass
                return

                
            elif res.status_code == 429:
                print(f"[LLM Rotation] Key {mask} streaming rate-limited (429). Placing on 5s cooldown.")
                with _rotation_lock:
                    GEMINI_KEYS_COOLDOWN[mask] = datetime.now() + timedelta(seconds=5)
                continue
                
            elif res.status_code in [401, 403]:
                print(f"[LLM Rotation] Key {mask} streaming unauthorized ({res.status_code}). Blacklisting key.")
                with _rotation_lock:
                    GEMINI_KEYS_BLACKLIST.add(mask)
                continue
                
            else:
                print(f"[LLM Rotation] Key {mask} streaming returned status {res.status_code}. Rotating.")
                with _rotation_lock:
                    GEMINI_KEYS_COOLDOWN[mask] = datetime.now() + timedelta(seconds=5)
                continue
                
        except Exception as e:
            print(f"[LLM Rotation] Streaming request failed for key {mask}: {e}. Rotating.")
            with _rotation_lock:
                GEMINI_KEYS_COOLDOWN[mask] = datetime.now() + timedelta(seconds=10)
            continue
            
    yield "ERROR: Exceeded maximum key rotation retry attempts for streaming."

import threading
import time

_llm_meta_local = threading.local()
_last_global_llm_meta = None

def get_last_llm_meta() -> dict:
    """Retrieve execution metadata for the most recent LLM call on the current thread or globally."""
    meta = getattr(_llm_meta_local, "meta", None)
    if meta is not None:
        return meta
    if _last_global_llm_meta is not None:
        return _last_global_llm_meta
    return {
        "model_used": "Gemini 1.5 Flash",
        "provider": "gemini",
        "latency_ms": 0,
        "is_fallback": False
    }

def _set_last_llm_meta(model_used: str, provider: str, start_time: float, is_fallback: bool = False):
    global _last_global_llm_meta
    latency = int((time.time() - start_time) * 1000)
    meta_dict = {
        "model_used": model_used,
        "provider": provider,
        "latency_ms": latency,
        "is_fallback": is_fallback
    }
    _llm_meta_local.meta = meta_dict
    _last_global_llm_meta = meta_dict

def call_llm(task_type: str,
             system_prompt: str,
             user_prompt: str = None,
             max_tokens: int = 2500,
             messages: list = None,
             enable_web_search: bool = False) -> str:
    """
    Provider-agnostic LLM call. Routes to the correct model based on task_type.
    """
    start_time = time.time()
    config = _get_config()
    
    # Ensure system prompt suppresses thinking process/chain-of-thought metadata
    suppress_instructions = (
        "\n\nIMPORTANT CONSTRUCT LIMITS:\n"
        "1. Do NOT output any chain of thought, thinking process, planning steps, or self-correction commentary (such as 'Here's a thinking process' or 'Analyzing inputs').\n"
        "2. Do NOT include any introductory greetings, meta-explanations, or conversational filler.\n"
        "3. Start your response directly with the requested output (HTML, markdown, JSON, or paragraphs) in its final formatted state."
    )
    
    # Build messages if not pre-built
    if messages is None:
        messages_with_suppression = [
            {"role": "system", "content": system_prompt + suppress_instructions},
        ]
        if user_prompt:
            messages_with_suppression.append({"role": "user", "content": user_prompt})
    else:
        # If pre-built messages are provided, inject the suppression into the system message
        messages_with_suppression = [m.copy() for m in messages]
        for msg in messages_with_suppression:
            if msg.get("role") == "system":
                msg["content"] = msg["content"] + suppress_instructions
                break

    # Route to Gemini custom provider if requested
    if config["provider"] == "gemini":
        structured_schema = None
        if "json" in system_prompt.lower() or (user_prompt and "json" in user_prompt.lower()):
            structured_schema = {"type": "object"}
            
        result, success = _call_gemini_with_rotation(
            task_type=task_type,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            max_tokens=max_tokens,
            messages=messages,
            structured_schema=structured_schema,
            enable_web_search=enable_web_search
        )
        if success:
            return _clean_reasoning_metadata(result)
            
        print(f"[LLM Config] Gemini rotation failed ({result}). Falling back to Groq...")
        config["provider"] = "groq"
        config["heavy_model"] = os.environ.get("LLM_HEAVY_MODEL", "openai/gpt-oss-120b")
        config["fast_model"] = os.environ.get("LLM_FAST_MODEL", "openai/gpt-oss-20b")
        config["heavy_label"] = "Fallback Groq GPT OSS 120B"
        config["fast_label"] = "Fallback Groq GPT OSS 20B"

    client = _get_client(config)
    if client is None:
        return "ERROR_401: LLM client is not initialized. Please verify your API key and LLM_PROVIDER settings."

    model = config["heavy_model"] if task_type == TASK_HEAVY else config["fast_model"]
    label = config["heavy_label"] if task_type == TASK_HEAVY else config["fast_label"]
    temperature = config["temperature"]
    safe_max_tokens = min(16384, max(max_tokens, 4096))

    # Candidate models for resilient fallback if primary model returns 404 or fails
    groq_candidates = [
        model,
        "openai/gpt-oss-120b",
        "openai/gpt-oss-20b",
        "qwen/qwen3.6-27b",
        "groq/compound-mini",
        "groq/compound"
    ]
    
    tried_models = set()
    last_err_msg = ""

    for target_model in groq_candidates:
        if not target_model or target_model in tried_models:
            continue
        tried_models.add(target_model)
        
        try:
            print(f"[LLM] Calling {label} (model: {target_model}, task: {task_type}, tokens: {safe_max_tokens})...")
            chat_completion = client.chat.completions.create(
                messages=messages_with_suppression,
                model=target_model,
                max_tokens=safe_max_tokens,
                temperature=temperature
            )
            response_content = chat_completion.choices[0].message.content
            print(f"[LLM] Successfully received response from {label} ({target_model}) ({len(response_content)} chars)")
            is_fallback = (config["provider"] != "gemini")
            _set_last_llm_meta(f"{label} ({target_model})", config["provider"], start_time, is_fallback=is_fallback)
            return _clean_reasoning_metadata(response_content)
        except Exception as e:
            last_err_msg = str(e)
            print(f"[LLM] Error calling model {target_model}: {last_err_msg}")
            if "invalid_api_key" in last_err_msg or "401" in last_err_msg or "Invalid API Key" in last_err_msg:
                return "ERROR_401: Invalid API Key. Activating local high-fidelity fallback reasoning."
            continue

    return f"ERROR: Failed to query LLM models {list(tried_models)}. Last error: {last_err_msg}"

def call_llm_with_meta(task_type: str,
                       system_prompt: str,
                       user_prompt: str = None,
                       max_tokens: int = 2500,
                       messages: list = None,
                       enable_web_search: bool = False) -> tuple[str, dict]:
    """
    Executes call_llm and returns a tuple of (response_text, llm_meta_dict).
    """
    text = call_llm(task_type, system_prompt, user_prompt, max_tokens, messages, enable_web_search=enable_web_search)
    return text, get_last_llm_meta()

def _clean_reasoning_metadata(text: str) -> str:
    """Strip out any internal thinking process or chain-of-thought blocks from the text."""
    if not text:
        return text

    import re
    # 1. Remove explicit <think>...</think> or <reasoning>...</reasoning> tags
    text = re.sub(r'<think>.*?</think>', '', text, flags=re.DOTALL | re.IGNORECASE)
    text = re.sub(r'<reasoning>.*?</reasoning>', '', text, flags=re.DOTALL | re.IGNORECASE)

    lower_text = text.lower().strip()
    thinking_prefixes = [
        "thinking process:", "reasoning process:", "analysis process:",
        "here's a thinking process", "here is the thinking process",
        "here is a thinking process", "here's the thinking process"
    ]
    
    starts_with_thinking = any(lower_text.startswith(p) for p in thinking_prefixes)
    if not starts_with_thinking:
        return text.strip()

    # 2. If it starts with an explicit thinking header block, look for markdown header transition
    header_match = re.search(r'\n\s*(?:#+\s*(?:final response|answer|summary|output|analysis|recommendation))\b', text, flags=re.IGNORECASE)
    if header_match:
        return text[header_match.start():].strip()

    # 3. Look for double blank lines after thinking block
    blocks = re.split(r'\n\s*\n', text.strip())
    if len(blocks) > 1:
        non_thinking_blocks = [b for b in blocks if not any(b.lower().strip().startswith(p) for p in thinking_prefixes)]
        if non_thinking_blocks:
            return "\n\n".join(non_thinking_blocks).strip()

    return text.strip()

def call_llm_stream(task_type: str,
                    system_prompt: str,
                    user_prompt: str = None,
                    max_tokens: int = 2500,
                    messages: list = None):
    """
    Provider-agnostic streaming LLM call. Routes to the correct model based on task_type.
    Yields chunks of generated text.
    """
    config = _get_config()
    
    suppress_instructions = (
        "\n\nIMPORTANT CONSTRUCT LIMITS:\n"
        "1. Do NOT output any chain of thought, thinking process, planning steps, or self-correction commentary.\n"
        "2. Do NOT include any introductory greetings or conversational filler.\n"
        "3. Start your response directly with the requested output."
    )

    if messages is None:
        messages_with_suppression = [
            {"role": "system", "content": system_prompt + suppress_instructions},
        ]
        if user_prompt:
            messages_with_suppression.append({"role": "user", "content": user_prompt})
    else:
        messages_with_suppression = [m.copy() for m in messages]
        for msg in messages_with_suppression:
            if msg.get("role") == "system":
                msg["content"] = msg["content"] + suppress_instructions
                break

    if config["provider"] == "gemini":
        for chunk in _stream_gemini_with_rotation(
            task_type=task_type,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            max_tokens=max_tokens,
            messages=messages
        ):
            yield chunk
        return

    client = _get_client(config)
    if client is None:
        yield "ERROR_401: LLM client is not initialized. Please verify your API key and LLM_PROVIDER settings."
        return

    model = config["heavy_model"] if task_type == TASK_HEAVY else config["fast_model"]
    temperature = config["temperature"]
    safe_max_tokens = min(16384, max(max_tokens, 4096))

    try:
        chat_completion = client.chat.completions.create(
            messages=messages_with_suppression,
            model=model,
            max_tokens=safe_max_tokens,
            temperature=temperature,
            stream=True
        )
        for chunk in chat_completion:
            if chunk.choices and len(chunk.choices) > 0:
                delta = chunk.choices[0].delta
                if delta and delta.content:
                    yield delta.content
    except Exception as e:
        fallback_model = config["fast_model"] if task_type == TASK_HEAVY else config["heavy_model"]
        if fallback_model != model:
            try:
                chat_completion = client.chat.completions.create(
                    messages=messages_with_suppression,
                    model=fallback_model,
                    max_tokens=safe_max_tokens,
                    temperature=temperature,
                    stream=True
                )
                for chunk in chat_completion:
                    if chunk.choices and len(chunk.choices) > 0:
                        delta = chunk.choices[0].delta
                        if delta and delta.content:
                            yield delta.content
                return
            except Exception as e2:
                yield f"ERROR: Failed to query LLM. Details: {str(e2)}"
                return
        yield f"ERROR: Failed to query LLM model {model}. Details: {str(e)}"

# ---------------------------------------------------------------------------
# Status & Configuration API (consumed by frontend via /api/llm-config)
# ---------------------------------------------------------------------------
def is_llm_available() -> bool:
    """Check whether a valid LLM client can be initialized."""
    config = _get_config()
    if config["provider"] == "gemini":
        return len(_get_gemini_keys_pool()) > 0
    return _get_client() is not None

def get_llm_config() -> dict:
    """Return active LLM configuration for the frontend API endpoint."""
    config = _get_config()
    available = is_llm_available()
    
    # Load SerpApi and Tavily keys from SQLite Database or .env fallback
    db_serpapi, db_tavily = "", ""
    try:
        db_dir = os.environ.get("DATABASE_DIR", os.path.join(os.path.dirname(__file__), "data"))
        db_path = os.path.join(db_dir, "watchlist_database.db")
        if os.path.exists(db_path):
            conn = sqlite3.connect(db_path)
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute("SELECT value FROM alert_settings WHERE key = 'serpapi_api_key'")
            row = cursor.fetchone()
            if row:
                db_serpapi = _decode_key(row["value"])
            cursor.execute("SELECT value FROM alert_settings WHERE key = 'tavily_api_key'")
            row = cursor.fetchone()
            if row:
                db_tavily = _decode_key(row["value"])
            conn.close()
    except Exception:
        pass
        
    has_serp = bool(db_serpapi or get_serpapi_keys_pool(include_cooldown=True))
    has_tav = bool(db_tavily or os.environ.get("TAVILY_API_KEY", ""))
    
    # Determine active provider and label
    active_provider = config["provider"]
    active_label = config["heavy_label"]
    
    if config["provider"] == "gemini":
        keys = _get_gemini_keys_pool()
        available_key, _ = _select_gemini_key(keys)
        if not available_key:
            # Fallback to Groq
            active_provider = "groq"
            groq_label = os.environ.get("LLM_FAST_LABEL") or os.environ.get("LLM_HEAVY_LABEL") or "Groq Llama 3.3"
            if "Groq" not in groq_label and "llama" in groq_label.lower():
                groq_label = "Groq " + groq_label
            active_label = groq_label
        else:
            active_provider = "gemini"
            active_label = config["fast_label"]
    else:
        active_provider = config["provider"]
        active_label = config["heavy_label"]
        
    return {
        "provider": config["provider"],
        "heavy_model": config["heavy_model"],
        "fast_model": config["fast_model"],
        "heavy_label": config["heavy_label"],
        "fast_label": config["fast_label"],
        "status": "connected" if available else "disconnected",
        "base_url": config["base_url"] or "(default provider endpoint)",
        "has_brave_key": bool(os.environ.get("BRAVE_API_KEY", "")),
        "has_serpapi_key": has_serp,
        "has_tavily_key": has_tav,
        "active_provider": active_provider,
        "active_label": active_label
    }
