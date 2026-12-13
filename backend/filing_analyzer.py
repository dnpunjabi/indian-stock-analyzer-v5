"""
backend/filing_analyzer.py — Multimodal Filing PDF & Chart Screenshot Intelligence

Supports:
1. Uploaded PDFs (<= 15 MB) and Images (<= 5 MB) cached in data/cache/filings/ (24h TTL)
2. Direct BSE / NSE / Screener PDF URLs (downloaded safely & cached)
3. Auto-fetching latest Concall Transcript / Investor PPT for a stock via Screener.in
   Documents -> BSE India Corporate Announcements fallback
4. Direct Gemini multimodal analysis with Indian ₹ Crore / ₹ Lakh unit normalization
"""

import base64
import hashlib
import json
import os
import re
import time
import urllib.parse
import uuid
from typing import Any, Dict, List, Optional, Tuple

import requests
from bs4 import BeautifulSoup

FILINGS_CACHE_DIR = os.path.join("data", "cache", "filings")
MAX_PDF_BYTES = 15 * 1024 * 1024   # 15 MB
MAX_IMG_BYTES = 5 * 1024 * 1024    # 5 MB
CACHE_TTL_SECS = 86400             # 24 hours

_ALLOWED_PDF_HOSTS = (
    "bseindia.com",
    "www.bseindia.com",
    "nseindia.com",
    "www.nseindia.com",
    "nsearchives.nseindia.com",
    "archives.nseindia.com",
    "screener.in",
    "www.screener.in",
)


def _ensure_cache_dir() -> str:
    os.makedirs(FILINGS_CACHE_DIR, exist_ok=True)
    now = time.time()
    try:
        for fn in os.listdir(FILINGS_CACHE_DIR):
            fp = os.path.join(FILINGS_CACHE_DIR, fn)
            if os.path.isfile(fp) and (now - os.path.getmtime(fp)) > CACHE_TTL_SECS:
                os.remove(fp)
    except Exception:
        pass
    return FILINGS_CACHE_DIR


def _detect_mime_from_bytes(raw: bytes, filename: str = "") -> Optional[str]:
    if not raw:
        return None
    if raw[:5] == b"%PDF-":
        return "application/pdf"
    if raw[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if raw[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        return "image/webp"
    ext = os.path.splitext(filename or "")[1].lower()
    if ext == ".pdf" and b"%PDF-" in raw[:1024]:
        return "application/pdf"
    return None


def save_uploaded_attachment(filename: str, raw_bytes: bytes) -> Dict[str, Any]:
    """Validates and caches an uploaded PDF or image attachment, returning attachment_id."""
    _ensure_cache_dir()
    safe_name = re.sub(r"[^a-zA-Z0-9._-]", "_", os.path.basename(filename or "attachment"))[:80]
    mime = _detect_mime_from_bytes(raw_bytes, safe_name)
    if not mime:
        return {"error": "Unsupported file type. Upload a valid PDF, PNG, JPEG, or WEBP file."}

    max_bytes = MAX_PDF_BYTES if mime == "application/pdf" else MAX_IMG_BYTES
    if len(raw_bytes) > max_bytes:
        lim_mb = int(max_bytes / (1024 * 1024))
        return {"error": f"File exceeds {lim_mb} MB limit ({round(len(raw_bytes) / (1024 * 1024), 1)} MB)."}

    att_id = uuid.uuid4().hex[:12]
    data_path = os.path.join(FILINGS_CACHE_DIR, f"att_{att_id}.bin")
    meta_path = os.path.join(FILINGS_CACHE_DIR, f"att_{att_id}.json")

    with open(data_path, "wb") as f:
        f.write(raw_bytes)
    meta = {
        "attachment_id": att_id,
        "filename": safe_name,
        "mime_type": mime,
        "size_kb": round(len(raw_bytes) / 1024.0, 1),
        "created_at": time.time(),
    }
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(meta, f)
    return meta


def load_uploaded_attachment(attachment_id: str) -> Tuple[Optional[bytes], Dict[str, Any]]:
    clean_id = re.sub(r"[^a-zA-Z0-9]", "", str(attachment_id or ""))
    if not clean_id:
        return None, {"error": "Invalid attachment_id."}
    data_path = os.path.join(FILINGS_CACHE_DIR, f"att_{clean_id}.bin")
    meta_path = os.path.join(FILINGS_CACHE_DIR, f"att_{clean_id}.json")
    if not os.path.exists(data_path) or not os.path.exists(meta_path):
        return None, {"error": f"Attachment '{clean_id}' expired or not found. Please re-attach the file."}
    with open(meta_path, "r", encoding="utf-8") as f:
        meta = json.load(f)
    with open(data_path, "rb") as f:
        return f.read(), meta


def _is_allowed_filing_url(url: str) -> bool:
    try:
        parsed = urllib.parse.urlparse(url.strip())
        if parsed.scheme not in ("http", "https"):
            return False
        host = (parsed.hostname or "").lower()
        return any(host == h or host.endswith(f".{h}") for h in _ALLOWED_PDF_HOSTS)
    except Exception:
        return False


def download_filing_pdf(pdf_url: str) -> Tuple[Optional[bytes], Dict[str, Any]]:
    """Downloads and caches a filing PDF from trusted exchange/filing domains."""
    _ensure_cache_dir()
    url = (pdf_url or "").strip()
    if not _is_allowed_filing_url(url):
        return None, {"error": "URL must be from bseindia.com, nseindia.com, or screener.in."}

    url_hash = hashlib.sha256(url.encode("utf-8")).hexdigest()[:16]
    cache_bin = os.path.join(FILINGS_CACHE_DIR, f"url_{url_hash}.pdf")
    if os.path.exists(cache_bin) and (time.time() - os.path.getmtime(cache_bin)) < CACHE_TTL_SECS:
        with open(cache_bin, "rb") as f:
            raw = f.read()
        if raw[:5] == b"%PDF-":
            return raw, {"pdf_url": url, "size_kb": round(len(raw) / 1024.0, 1), "cached": True}

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
        "Referer": "https://www.bseindia.com/" if "bseindia" in url.lower() else "https://www.nseindia.com/",
        "Accept": "application/pdf,*/*",
    }
    try:
        resp = requests.get(url, headers=headers, timeout=25)
        if resp.status_code != 200:
            return None, {"error": f"Failed to download PDF (HTTP {resp.status_code})."}
        raw = resp.content
        if len(raw) > MAX_PDF_BYTES:
            return None, {"error": f"PDF is {round(len(raw)/(1024*1024), 1)} MB (exceeds 15 MB limit)."}
        if _detect_mime_from_bytes(raw, url) != "application/pdf":
            return None, {"error": "Downloaded URL did not return a valid PDF document."}
        with open(cache_bin, "wb") as f:
            f.write(raw)
        return raw, {"pdf_url": url, "size_kb": round(len(raw) / 1024.0, 1), "cached": False}
    except Exception as e:
        return None, {"error": f"PDF download error: {e}"}


def discover_latest_filing_url(symbol: str, doc_type: str = "concall") -> Dict[str, Any]:
    """
    Auto-discovers the latest Concall Transcript, Investor PPT, or Results PDF URL
    for an Indian stock via Screener.in #documents -> BSE India Corporate Announcements fallback.
    """
    clean_sym = (symbol or "").strip().upper().replace(".NS", "").replace(".BO", "")
    if not clean_sym:
        return {"error": "Symbol is required to auto-fetch filings."}

    want = (doc_type or "concall").strip().lower()
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
    }

    # Tier 1: Screener.in #documents
    for path_suffix in (f"/company/{clean_sym}/consolidated/", f"/company/{clean_sym}/"):
        try:
            r = requests.get(f"https://www.screener.in{path_suffix}", headers=headers, timeout=10)
            if r.status_code != 200:
                continue
            soup = BeautifulSoup(r.text, "html.parser")
            doc_sec = soup.find("section", id="documents")
            if not doc_sec:
                continue

            candidates: List[Dict[str, str]] = []
            for a in doc_sec.find_all("a", href=True):
                href = a["href"].strip()
                if ".pdf" not in href.lower() and "AttachHis" not in href:
                    continue
                if href.startswith("/"):
                    href = f"https://www.screener.in{href}"
                text = " ".join(a.get_text(" ", strip=True).split())
                parent_txt = " ".join((a.parent.get_text(" ", strip=True) if a.parent else "").split())
                combined = f"{text} {parent_txt}".lower()

                score = 0
                if want in ("concall", "transcript"):
                    if "transcript" in combined:
                        score = 100
                    elif "ppt" in combined or "presentation" in combined:
                        score = 70
                    elif "notes" in combined:
                        score = 50
                elif want in ("ppt", "presentation", "investor_ppt"):
                    if "ppt" in combined or "presentation" in combined:
                        score = 100
                    elif "transcript" in combined:
                        score = 60
                elif want in ("annual_report", "annual", "ar"):
                    if "financial year" in combined or "annual" in combined:
                        score = 100
                else:
                    if "result" in combined or "press" in combined or "transcript" in combined:
                        score = 80

                if score > 0 and _is_allowed_filing_url(href):
                    candidates.append({
                        "score": str(score),
                        "title": parent_txt[:120] or text or f"{clean_sym} {want}",
                        "pdf_url": href,
                        "source": "Screener.in Documents",
                    })
            if candidates:
                candidates.sort(key=lambda x: int(x["score"]), reverse=True)
                best = candidates[0]
                return {
                    "symbol": clean_sym,
                    "doc_type": want,
                    "title": best["title"],
                    "pdf_url": best["pdf_url"],
                    "source": best["source"],
                }
        except Exception:
            continue

    # Tier 2: BSE India Official Corporate Announcements API (lookup via BSE scrip or company search)
    try:
        bse_headers = {
            **headers,
            "Referer": "https://www.bseindia.com/",
            "Origin": "https://www.bseindia.com",
        }
        s_resp = requests.get(
            f"https://api.bseindia.com/BseIndiaAPI/api/Suggest/w?flag=1&ddlVal=All&text={urllib.parse.quote(clean_sym)}",
            headers=bse_headers,
            timeout=8,
        )
        scrip_code = ""
        if s_resp.status_code == 200:
            m = re.search(r"\b(\d{6})\b", s_resp.text)
            if m:
                scrip_code = m.group(1)

        if scrip_code:
            from datetime import datetime, timedelta
            to_dt = datetime.utcnow().strftime("%Y%m%d")
            fr_dt = (datetime.utcnow() - timedelta(days=150)).strftime("%Y%m%d")
            ann_url = (
                f"https://api.bseindia.com/BseIndiaAPI/api/AnnSubCategoryGetData/w"
                f"?pageno=1&strCat=-1&strPrevDate={fr_dt}&strScrip={scrip_code}&strSearch=P&strToDate={to_dt}&strType=C"
            )
            a_resp = requests.get(ann_url, headers=bse_headers, timeout=10)
            if a_resp.status_code == 200:
                table = (a_resp.json() or {}).get("Table") or []
                for row in table:
                    att = (row.get("ATTACHMENTNAME") or "").strip()
                    subj = (row.get("NEWSSUB") or row.get("HEADLINE") or "").strip()
                    sl = subj.lower()
                    if not att or not att.lower().endswith(".pdf"):
                        continue
                    is_match = (
                        (want in ("concall", "transcript") and any(k in sl for k in ("transcript", "conference call", "earnings call", "analyst")))
                        or (want in ("ppt", "presentation", "investor_ppt") and any(k in sl for k in ("presentation", "investor presentation")))
                        or (want not in ("concall", "transcript", "ppt", "presentation", "investor_ppt") and "result" in sl)
                    )
                    if is_match:
                        return {
                            "symbol": clean_sym,
                            "doc_type": want,
                            "title": subj[:140],
                            "date": (row.get("NEWS_DT") or "")[:10],
                            "pdf_url": f"https://www.bseindia.com/xml-data/corpfiling/AttachHis/{att}",
                            "source": "BSE India Corporate Filings",
                        }
    except Exception:
        pass

    return {
        "error": f"Could not auto-fetch a {want} PDF for {clean_sym} (Screener/BSE may be rate-limited). Paste a direct BSE/NSE PDF URL or upload the PDF via the paperclip button."
    }


def analyze_filing_with_gemini(
    symbol: str = "",
    pdf_url: str = "",
    attachment_id: str = "",
    doc_type: str = "concall",
    question: str = "",
) -> Dict[str, Any]:
    """
    Reads an uploaded PDF/image (via attachment_id), a direct BSE/NSE PDF URL,
    or auto-discovers the latest Concall/PPT PDF for `symbol`, then runs Gemini
    multimodal analysis enforcing ₹ Crore / ₹ Lakh unit normalization.
    """
    from backend.copilot_engine import _get_gemini_keys_pool, _select_gemini_key, _mask_key
    from backend.llm_config import GEMINI_KEYS_BLACKLIST, GEMINI_KEYS_COOLDOWN, _rotation_lock
    from datetime import datetime, timedelta

    raw_bytes: Optional[bytes] = None
    meta: Dict[str, Any] = {}

    if attachment_id and attachment_id.strip():
        raw_bytes, meta = load_uploaded_attachment(attachment_id.strip())
        if not raw_bytes:
            return meta
    else:
        target_url = (pdf_url or "").strip()
        if not target_url:
            if not symbol or not symbol.strip():
                return {"error": "Provide a stock symbol, a BSE/NSE PDF URL, or an attachment_id."}
            disc = discover_latest_filing_url(symbol, doc_type=doc_type)
            if "error" in disc:
                return disc
            target_url = disc["pdf_url"]
            meta.update(disc)
        raw_bytes, dl_meta = download_filing_pdf(target_url)
        if not raw_bytes:
            return dl_meta
        meta.update(dl_meta)
        meta.setdefault("mime_type", "application/pdf")

    keys = _get_gemini_keys_pool()
    if not keys:
        return {"error": "No Gemini API keys configured on server."}

    mime_type = meta.get("mime_type") or "application/pdf"
    b64 = base64.b64encode(raw_bytes).decode("utf-8")
    user_q = (question or "").strip() or (
        "Extract a structured institutional summary of this document: "
        "(1) Company, Document Type & Period/Date, "
        "(2) Key Financial Numbers & Margins (ALL INR amounts converted to ₹ Crore or ₹ Lakh: 10 million = ₹1 Cr, 1 billion = ₹100 Cr), "
        "(3) Management Guidance, Order Book & Capex Plans, "
        "(4) Key Risks / Headwinds & Notable Management Quotes."
    )
    prompt_txt = (
        "Analyze the attached financial document or chart carefully.\n"
        "UNIT RULE: Always convert INR figures into ₹ Crore (Cr) or ₹ Lakh (10 million = ₹1 Cr, 1 billion = ₹100 Cr). "
        "Only cite numbers directly visible in the document.\n\n"
        f"Question: {user_q}"
    )

    primary_model = os.environ.get("GEMINI_FAST_MODEL") or os.environ.get("GEMINI_HEAVY_MODEL") or "gemini-2.5-flash"
    models = []
    for m in [primary_model, "gemini-2.5-flash-lite", "gemini-3.8-flash", "gemini-flash-latest", "gemini-2.5-flash"]:
        if m and m not in models:
            models.append(m)

    payload = {
        "contents": [
            {
                "role": "user",
                "parts": [
                    {"inline_data": {"mime_type": mime_type, "data": b64}},
                    {"text": prompt_txt},
                ],
            }
        ],
        "generationConfig": {"temperature": 0.15},
    }

    last_err = "Unknown Gemini error"
    for model_name in models:
        tried = set()
        saw_retryable = False
        for _ in range(len(keys)):
            key, mask = _select_gemini_key(keys)
            if not key or key in tried:
                next_k = next((k for k in keys if k not in tried and _mask_key(k) not in GEMINI_KEYS_BLACKLIST), None)
                if not next_k:
                    break
                key, mask = next_k, _mask_key(next_k)
            tried.add(key)
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={key}"
            try:
                resp = requests.post(url, json=payload, timeout=(15, 60))
                if resp.status_code == 200:
                    cands = resp.json().get("candidates") or []
                    parts = (cands[0].get("content") or {}).get("parts") or [] if cands else []
                    txt = "\n".join(p.get("text", "") for p in parts if isinstance(p, dict)).strip()
                    return {
                        "symbol": (symbol or "").strip().upper().replace(".NS", "").replace(".BO", ""),
                        "doc_title": meta.get("title") or meta.get("filename") or "Uploaded Filing / Chart",
                        "doc_date": meta.get("date") or "",
                        "doc_type": meta.get("doc_type") or mime_type,
                        "pdf_url": meta.get("pdf_url") or "",
                        "source": meta.get("source") or ("Uploaded Attachment" if attachment_id else "Direct PDF URL"),
                        "size_kb": meta.get("size_kb"),
                        "analysis": txt,
                    }
                last_err = f"HTTP {resp.status_code} ({mask}, {model_name})"
                if resp.status_code == 429:
                    saw_retryable = True
                    with _rotation_lock:
                        GEMINI_KEYS_COOLDOWN[mask] = datetime.now() + timedelta(seconds=120)
                elif resp.status_code in (401, 403):
                    with _rotation_lock:
                        GEMINI_KEYS_BLACKLIST.add(mask)
                elif resp.status_code in (404, 500, 502, 503, 504):
                    saw_retryable = True
                    if resp.status_code == 404:
                        break
            except Exception as e:
                saw_retryable = True
                last_err = str(e)
        if not saw_retryable:
            break

    return {"error": f"Filing analysis failed: {last_err}"}
