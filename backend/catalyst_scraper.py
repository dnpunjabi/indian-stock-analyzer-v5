import os
import re
import time
import requests
import urllib.parse
from typing import Optional, List, Dict, Any
from bs4 import BeautifulSoup

def fetch_latest_news_for_query(
    query: str, 
    timeframe: str = "7d", 
    use_tavily: bool = False, 
    use_serpapi: bool = False,
    use_brave: bool = False,
    serpapi_api_key: str = "",
    tavily_api_key: str = ""
) -> tuple[list[str], str]:
    """
    Fetch news snippets from multiple search endpoints in priority order,
    complying with user authorization toggles.
    
    Returns a tuple of (snippets_list, provider_name).
    """
    timeframe_map_qdr = {
        "1d": "d",
        "5d": "d5",
        "7d": "w",
        "14d": "w2",
        "30d": "m",
        "1m": "m",
        "3m": "m3",
        "6m": "m6",
        "1y": "y",
        "5y": "y5",
        "ytd": "ytd"
    }
    qdr = timeframe_map_qdr.get(timeframe.lower().strip(), "w")
    
    # Get all configured API keys
    serpapi_keys = []
    if isinstance(serpapi_api_key, list):
        serpapi_keys = serpapi_api_key
    elif isinstance(serpapi_api_key, str) and serpapi_api_key:
        serpapi_keys = [k.strip() for k in serpapi_api_key.split(",") if k and k.strip()]
    else:
        for k, v in os.environ.items():
            if k.startswith("SERPAPI_API_KEY"):
                val = v.strip()
                if val and val not in serpapi_keys:
                    serpapi_keys.append(val)
            
    tavily_keys = []
    if isinstance(tavily_api_key, list):
        tavily_keys = tavily_api_key
    elif isinstance(tavily_api_key, str) and tavily_api_key:
        tavily_keys = [k.strip() for k in tavily_api_key.split(",") if k and k.strip()]
    else:
        for k, v in os.environ.items():
            if k.startswith("TAVILY_API_KEY"):
                val = v.strip()
                if val and val not in tavily_keys:
                    tavily_keys.append(val)
            
    brave_key = os.environ.get("BRAVE_API_KEY", "")

    # 1. TIER 1: SerpApi (If toggled ON and Key configured)
    if use_serpapi and serpapi_keys:
        for sk in serpapi_keys:
            if not sk:
                continue
            try:
                masked_sk = f"{sk[:6]}...{sk[-4:]}" if len(sk) > 10 else sk
                print(f"[Catalyst Scraper] Querying SerpApi with key {masked_sk} for: {query}")
                encoded_query = urllib.parse.quote(query)
                tbs = f"qdr:{qdr}"
                url = f"https://serpapi.com/search.json?engine=google&q={encoded_query}&api_key={sk}&tbs={tbs}"
                r = requests.get(url, timeout=8.0)
                if r.status_code == 200:
                    data = r.json()
                    ai_overview = data.get("ai_overview", {})
                    if ai_overview:
                        text = ai_overview.get("text", "")
                        if text:
                            print("[Catalyst Scraper] SerpApi SGE successfully returned AI Overview.")
                            return [f"Google AI Overview: {text}"], "SerpApi AI Overview"
                    
                    organic_results = data.get("organic_results", [])
                    snippets = []
                    for item in organic_results[:6]:
                        title = item.get("title", "")
                        snippet = item.get("snippet", "")
                        if title or snippet:
                            snippets.append(f"Title: {title}\nSnippet: {snippet}")
                    if snippets:
                        print(f"[Catalyst Scraper] SerpApi successfully returned {len(snippets)} organic snippets.")
                        return snippets, "SerpApi Search"
                else:
                    print(f"[Catalyst Scraper] SerpApi key {masked_sk} returned status {r.status_code}. Rotating key.")
                    continue
            except Exception as e:
                print(f"[Catalyst Scraper] SerpApi query failed for key {masked_sk}: {e}. Rotating key.")
                continue

    # 2. TIER 2: Brave Search API (If toggled ON and Key configured)
    if use_brave and brave_key:
        try:
            print(f"[Catalyst Scraper] Querying Brave Search for: {query}")
            headers = {
                "Accept": "application/json",
                "X-Subscription-Token": brave_key
            }
            # Map timeframe to freshness codes
            freshness_map = {
                "1d": "pd",
                "5d": "pw",
                "7d": "pw",
                "14d": "pw",
                "30d": "pm",
                "1m": "pm"
            }
            freshness = freshness_map.get(timeframe.lower().strip(), "pw")
            params = {
                "q": query,
                "count": 8,
                "freshness": freshness,
                "extra_snippets": 1,
                "summary": 1
            }
            r = requests.get("https://api.search.brave.com/res/v1/web/search", headers=headers, params=params, timeout=8.0)
            if r.status_code == 200:
                data = r.json()
                snippets = []
                
                # Check for Brave AI Answer/Summarizer
                summarizer = data.get("summarizer", {})
                if summarizer:
                    answer = summarizer.get("answer") or summarizer.get("text") or ""
                    if answer:
                        snippets.append(f"Brave AI Summary: {answer}")
                
                # Parse organic results
                web = data.get("web", {})
                results = web.get("results", [])
                for item in results:
                    title = item.get("title", "")
                    description = item.get("description", "")
                    url = item.get("url", "")
                    extra = " ".join(item.get("extra_snippets", []) or [])
                    full_desc = f"{description} {extra}".strip()
                    if title or full_desc:
                        snippets.append(f"Title: {title}\nSnippet: {full_desc}\nLink: {url}")
                
                if snippets:
                    print(f"[Catalyst Scraper] Brave Search successfully returned {len(snippets)} snippets.")
                    return snippets, "Brave Search"
        except Exception as e:
            print(f"[Catalyst Scraper] Brave Search failed: {e}. Moving to next tier.")

    # 3. TIER 3: Tavily Search API (If toggled ON and Key configured)
    if use_tavily and tavily_keys:
        for tk in tavily_keys:
            if not tk:
                continue
            try:
                masked_tk = f"{tk[:6]}...{tk[-4:]}" if len(tk) > 10 else tk
                print(f"[Catalyst Scraper] Querying Tavily with key {masked_tk} for: {query}")
                payload = {
                    "api_key": tk,
                    "query": query,
                    "search_depth": "basic",
                    "max_results": 5
                }
                r = requests.post("https://api.tavily.com/search", json=payload, timeout=6.0)
                if r.status_code == 200:
                    data = r.json()
                    snippets = []
                    for item in data.get("results", []):
                        title = item.get("title", "")
                        content = item.get("content", "")
                        if title or content:
                            snippets.append(f"Title: {title}\nSnippet: {content}")
                    if snippets:
                        print(f"[Catalyst Scraper] Tavily successfully returned {len(snippets)} snippets.")
                        return snippets, "Tavily Search"
                else:
                    print(f"[Catalyst Scraper] Tavily key {masked_tk} returned status {r.status_code}. Rotating key.")
                    continue
            except Exception as e:
                print(f"[Catalyst Scraper] Tavily search failed for key {masked_tk}: {e}. Rotating key.")
                continue

    # 3. TIER 3: Free Google News RSS feed (Fallback)
    try:
        # Translate timeframe to Google News 'when' parameter
        rss_query = f"{query} when:{timeframe}"
        encoded_query = urllib.parse.quote(rss_query)
        rss_url = f"https://news.google.com/rss/search?q={encoded_query}&hl=en-IN&gl=IN&ceid=IN:en"
        print(f"[Catalyst Scraper] Querying free Google News RSS for: {rss_query}")
        
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/115.0.0.0 Safari/537.36"
        }
        r = requests.get(rss_url, headers=headers, timeout=6.0)
        if r.status_code == 200:
            soup = BeautifulSoup(r.content, "html.parser")
            items = soup.find_all("item")
            snippets = []
            for item in items[:8]:
                title = item.find("title").text if item.find("title") else ""
                description = item.find("description").text if item.find("description") else ""
                clean_desc = ""
                if description:
                    clean_desc = BeautifulSoup(description, "html.parser").get_text()
                pub_date = item.find("pubdate").text if item.find("pubdate") else ""
                
                if title:
                    snippets.append(f"Title: {title}\nDate: {pub_date}\nSnippet: {clean_desc}")
            if snippets:
                print(f"[Catalyst Scraper] Google News RSS successfully returned {len(snippets)} snippets.")
                return snippets, "Google News RSS"
    except Exception as e:
        print(f"[Catalyst Scraper] Google News RSS failed: {e}")
        
    return [], "None"


def _parse_sge_text_blocks(text_blocks: list) -> str:
    """Parses SerpApi google_ai_overview text_blocks (headings, lists, tables, paragraphs) into clean WhatsApp-ready markdown."""
    lines = []
    for tb in text_blocks:
        tb_type = tb.get("type")
        snippet = str(tb.get("snippet", "")).strip()
        items = tb.get("list", [])

        if tb_type == "heading" and snippet:
            clean_head = re.sub(r"^\d+\.\s*", "", snippet)
            lines.append(f"\n➡️ *{clean_head}*")
        elif tb_type == "paragraph" and snippet:
            # Skip intro metadata sentences and interactive follow-up prompts from Google AI output
            lower_s = snippet.lower()
            if any(w in lower_s for w in [
                "let me know", "manage your exposure", "looking for specific", "follow-up",
                "the following table", "would you like", "to help you rebalance", "overview of the latest"
            ]):
                continue
            lines.append(f"_{snippet}_")
        elif tb_type == "list" and items:
            for it in items:
                text = str(it.get("snippet", it)).strip()
                if text and not any(w in text.lower() for w in ["technical analysis support", "financial metric comparison table"]):
                    lines.append(f"• {text}")
        elif tb_type == "table":
            table = tb.get("table", [])
            if len(table) > 1:
                headers = [h.strip() for h in table[0]]
                for row in table[1:]:
                    if not row:
                        continue
                    company = str(row[0]).strip()
                    clean_company = re.sub(r"^\d+\.\s*", "", company)
                    lines.append(f"\n➡️ *{clean_company}*")
                    for h_idx in range(1, len(row)):
                        header_name = headers[h_idx] if h_idx < len(headers) else "Update"
                        header_name = header_name.replace(" (YoY)", "").replace("Financial Highlights", "Earnings").replace("Key Order Wins / Corporate Updates", "Orders & Updates").replace("Competitor Threats / Risks", "Threats & Risks").replace("Recent Brokerage Ratings", "Brokerage Ratings")
                        val = str(row[h_idx]).strip()
                        if not val:
                            continue
                        sub_items = [s.strip() for s in re.split(r'[\u2022•]', val) if s.strip()]
                        if len(sub_items) > 1:
                            lines.append(f"• *{header_name}*:")
                            for s in sub_items:
                                lines.append(f"   – {s}")
                        elif sub_items:
                            lines.append(f"• *{header_name}*: {sub_items[0]}")
    return "\n".join(lines).strip()


def fetch_serpapi_google_ai_overview(query: str, serpapi_keys: Optional[list] = None) -> dict:
    """
    Queries SerpApi with Google AI Overview (SGE) engine and extracts
    structured sections, bullet points, source citation badges, and
    Google AI generated follow-up prompts.
    Supports both direct response and page_token google_ai_overview engine with key rotation.
    """
    if not serpapi_keys:
        serpapi_keys = []
        for k, v in sorted(os.environ.items()):
            if k.startswith("SERPAPI_API_KEY") and v.strip() and v.strip() not in serpapi_keys:
                serpapi_keys.append(v.strip())

    if not serpapi_keys:
        print("[Catalyst Scraper] No SerpApi keys found in environment.")
        return {}

    for sk in serpapi_keys:
        if not sk:
            continue
        try:
            masked_sk = f"{sk[:6]}...{sk[-4:]}" if len(sk) > 10 else sk
            print(f"[Catalyst Scraper] Querying SerpApi SGE for Google AI Overview with key {masked_sk}: '{query}'")
            encoded_query = urllib.parse.quote(query)
            url = f"https://serpapi.com/search.json?engine=google&q={encoded_query}&api_key={sk}&gl=in&hl=en"
            r = requests.get(url, timeout=15.0)
            if r.status_code == 200:
                data = r.json()
                ai_overview = data.get("ai_overview", {})

                # Check for page_token (SerpApi SGE sub-engine)
                page_token = ai_overview.get("page_token") if isinstance(ai_overview, dict) else None
                if page_token:
                    print(f"[Catalyst Scraper] Fetching SGE text_blocks via page_token for key {masked_sk}...")
                    ai_url = f"https://serpapi.com/search.json?engine=google_ai_overview&page_token={page_token}&api_key={sk}"
                    r_ai = requests.get(ai_url, timeout=15.0)
                    if r_ai.status_code == 200:
                        data_ai = r_ai.json()
                        ai_sub = data_ai.get("ai_overview", {})
                        text_blocks = ai_sub.get("text_blocks", [])
                        if text_blocks:
                            formatted_text = _parse_sge_text_blocks(text_blocks)
                            top_sources = []
                            top_refs = []
                            for ref in ai_sub.get("references", []):
                                if isinstance(ref, dict):
                                    src_name = ref.get("source", ref.get("title", ""))
                                    if src_name and src_name not in top_sources:
                                        top_sources.append(src_name)
                                    if ref.get("link"):
                                        top_refs.append({
                                            "title": ref.get("title", src_name or "Source"),
                                            "source": src_name or "Web",
                                            "link": ref.get("link", ""),
                                            "snippet": ref.get("snippet", "")
                                        })

                            print(f"[Catalyst Scraper] Successfully extracted {len(text_blocks)} SGE text_blocks ({len(formatted_text)} chars).")
                            return {
                                "text": formatted_text,
                                "formatted_text": formatted_text,
                                "text_blocks": text_blocks,
                                "sources": top_sources,
                                "references": top_refs,
                                "data_source": "SerpApi SGE"
                            }

                # Direct response fallback (if text or sections returned directly)
                if ai_overview and isinstance(ai_overview, dict):
                    text = ai_overview.get("text", "")
                    sections = []
                    raw_sections = ai_overview.get("sections", [])
                    if isinstance(raw_sections, list):
                        for sec in raw_sections:
                            if isinstance(sec, dict):
                                title = sec.get("title", "Market Update")
                                bullets = sec.get("bullet_points", [])
                                if isinstance(bullets, list):
                                    clean_bullets = [str(b.get("text", b)) if isinstance(b, dict) else str(b) for b in bullets]
                                else:
                                    clean_bullets = [str(bullets)] if bullets else []
                                sources = [str(s.get("name", s.get("title", s))) if isinstance(s, dict) else str(s) for s in sec.get("sources", sec.get("references", []))]
                                sections.append({
                                    "title": title,
                                    "bullet_points": clean_bullets,
                                    "sources": sources
                                })

                    top_sources = []
                    top_refs = []
                    for ref in ai_overview.get("references", []):
                        if isinstance(ref, dict):
                            src_name = ref.get("source", ref.get("title", "Web"))
                            if src_name and src_name not in top_sources:
                                top_sources.append(src_name)
                            if ref.get("link"):
                                top_refs.append({
                                    "title": ref.get("title", src_name),
                                    "source": src_name,
                                    "link": ref.get("link", ""),
                                    "snippet": ref.get("snippet", "")
                                })

                    if text or sections:
                        print(f"[Catalyst Scraper] SerpApi SGE successfully returned direct AI Overview.")
                        return {
                            "text": text,
                            "formatted_text": text,
                            "sections": sections,
                            "sources": top_sources,
                            "references": top_refs,
                            "data_source": "SerpApi SGE"
                        }
                else:
                    print(f"[Catalyst Scraper] SerpApi returned HTTP 200 but no 'ai_overview' block for key {masked_sk}.")
            else:
                print(f"[Catalyst Scraper] SerpApi key {masked_sk} returned status {r.status_code}. Rotating to next key.")
                continue
        except Exception as e:
            print(f"[Catalyst Scraper] SerpApi SGE query failed for key {masked_sk}: {e}. Rotating to next key.")
            continue

    return {}


def _clean_company_for_news(comp_name: str, symbol: str) -> tuple[str, str]:
    """Normalize company name and base NSE symbol for exact news matching."""
    clean_sym = (symbol or "").replace(".NS", "").replace(".BO", "").strip().upper()
    clean_comp = re.sub(
        r"\b(?:LTD|LIMITED|PVT|PRIVATE|CORP|CORPORATION|INC|INDIA)\b\.?",
        "",
        comp_name or clean_sym,
        flags=re.IGNORECASE,
    )
    clean_comp = re.sub(r"[()]", " ", clean_comp)
    clean_comp = re.sub(r"\s+", " ", clean_comp).strip(" .,-")
    if len(clean_comp) < 3:
        clean_comp = (comp_name or clean_sym).strip()
    return clean_comp, clean_sym


def _is_relevant_news_title(title: str, clean_comp: str, clean_sym: str) -> tuple[bool, bool]:
    """
    Returns (is_relevant, is_roundup).
    Filters out competitor/sector noise (e.g. 'Orient Cables' or 'Finolex Industries' for 'Finolex Cables').
    """
    low = (title or "").lower()
    comp_low = (clean_comp or "").lower().strip()
    sym_low = (clean_sym or "").lower().strip()

    # Reject low-value SEO quote/price-target boilerplate and foreign/non-BSE-stock exchange mentions
    seo_noise = (
        "price target",
        "prediction for 20",
        "forecast —",
        "stock price forecast",
        "should you buy",
        "share price - live",
        "stock price & chart",
        "share price today live updates",
    )
    if any(n in low for n in seo_noise):
        return False, True

    if sym_low == "bse":
        if any(bad in low for bad in ("sofix", "bulgaria", "bse share indices")):
            return False, True
        if not any(k in low for k in ("bse ltd", "bse share", "bse stock", "bse q", "bse profit", "bse revenue", "why is bse")):
            return False, True

    is_roundup = any(
        kw in low
        for kw in (
            "stocks to watch",
            "stocks in news",
            "buzzing stocks",
            "share price today",
            "shares in focus",
            "market live",
            "gainers and losers",
        )
    )

    if comp_low and comp_low in low:
        return True, is_roundup

    # Match leading 2 words together when clean_comp has >= 2 words (e.g. 'apl apollo', 'jsw infra')
    words = [w for w in re.split(r"[\s&-]+", comp_low) if len(w) >= 2]
    if len(words) >= 2:
        if f"{words[0]} {words[1]}" in low:
            return True, is_roundup
        if len(words[1]) >= 5 and re.search(rf"\b{re.escape(words[0])}\s+{re.escape(words[1][:5])}", low):
            return True, is_roundup
    if len(words) == 1 and re.search(rf"\b{re.escape(words[0])}\b", low):
        return True, is_roundup

    if len(sym_low) >= 3 and re.search(rf"\b{re.escape(sym_low)}\b", low):
        return True, is_roundup

    return False, is_roundup


def _parse_news_datetime(date_str: str) -> tuple[Optional[float], str]:
    """Parse RSS RFC-822, SerpApi 'MM/DD/YYYY, HH:MM AM, +0000 UTC', or relative strings into (unix_ts, '04 Dec')."""
    from datetime import datetime, timedelta, timezone
    from email.utils import parsedate_to_datetime

    s = (date_str or "").strip()
    if not s:
        return None, ""

    # 1. RFC-822 (Google News RSS)
    try:
        dt = parsedate_to_datetime(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        ist_dt = dt.astimezone(timezone(timedelta(hours=5, minutes=30)))
        return dt.timestamp(), ist_dt.strftime("%d %b")
    except Exception:
        pass

    # 2. SerpApi format e.g. '11/09/2026, 07:00 AM, +0000 UTC'
    m_serp = re.match(r"(\d{2}/\d{2}/\d{4})(?:,\s*(\d{1,2}:\d{2}\s*[AP]M))?", s, re.IGNORECASE)
    if m_serp:
        try:
            d_part = m_serp.group(1)
            t_part = m_serp.group(2)
            if t_part:
                dt = datetime.strptime(f"{d_part} {t_part.upper()}", "%m/%d/%Y %I:%M %p").replace(tzinfo=timezone.utc)
            else:
                dt = datetime.strptime(d_part, "%m/%d/%Y").replace(tzinfo=timezone.utc)
            ist_dt = dt.astimezone(timezone(timedelta(hours=5, minutes=30)))
            return dt.timestamp(), ist_dt.strftime("%d %b")
        except Exception:
            pass

    # 3. Relative strings: '3 hours ago', '2 days ago', '1 week ago'
    m = re.match(r"(\d+)\s+(min|minute|hour|hr|day|week|month)s?\s+ago", s, re.IGNORECASE)
    if m:
        qty = int(m.group(1))
        unit = m.group(2).lower()
        mult = {"min": 60, "minute": 60, "hour": 3600, "hr": 3600, "day": 86400, "week": 7 * 86400, "month": 30 * 86400}.get(unit, 86400)
        ts = time.time() - qty * mult
        ist_dt = datetime.fromtimestamp(ts, tz=timezone(timedelta(hours=5, minutes=30)))
        return ts, ist_dt.strftime("%d %b")

    # 4. Other common date strings
    head = s.split(",")[0].strip() if "," in s and not re.match(r"^[A-Za-z]+\s+\d+,", s) else s
    for fmt in ("%b %d, %Y", "%d %b %Y", "%Y-%m-%d", "%m/%d/%Y"):
        try:
            dt = datetime.strptime(head[:12].strip(), fmt).replace(tzinfo=timezone.utc)
            return dt.timestamp(), dt.strftime("%d %b")
        except Exception:
            continue

    return None, head[:12]


def fetch_stock_news_headlines(
    comp_name: str,
    symbol: str,
    max_items: int = 3,
    use_serpapi: bool = True,
    max_age_days: int = 30
) -> tuple[list[dict], str]:
    """
    Fetches real-time, company-verified recent financial news headlines for an Indian listed stock.
    Priority 1: SerpApi Google News Engine (quoted exact company + ticker, relevance-filtered, <=30d).
    Priority 2: Free Google News RSS Feed (when:14d then when:30d, sorted newest-first, relevance-filtered).

    Returns a tuple of (list_of_news_dicts, provider_name).
    Each dict contains: {'title': str, 'source': str, 'date': str, 'date_label': str, 'link': str}
    """
    serpapi_keys = []
    for k, v in os.environ.items():
        if k.startswith("SERPAPI_API_KEY"):
            val = v.strip()
            if val and val not in serpapi_keys:
                serpapi_keys.append(val)

    clean_comp, clean_sym = _clean_company_for_news(comp_name, symbol)
    query_terms = f'"{clean_comp}" OR "{clean_sym}"' if (clean_sym and clean_sym.lower() != clean_comp.lower()) else f'"{clean_comp}"'
    query_str = f"{query_terms} share OR stock OR results OR order"
    now_ts = time.time()
    max_age_secs = max_age_days * 86400

    def _finalize_candidates(cands: list[dict]) -> list[dict]:
        cands.sort(key=lambda x: (0 if not x.get("_roundup") else 1, -(x.get("_ts") or 0.0)))
        out = []
        for c in cands[:max_items]:
            out.append({
                "title": c["title"],
                "source": c["source"],
                "date": c["date"],
                "date_label": c.get("date_label", ""),
                "link": c.get("link", ""),
            })
        return out

    # Tier 1: SerpApi google_news engine (strict 14d window first so recent catalysts aren't buried by old articles)
    serp_candidates: list[dict] = []
    if use_serpapi and serpapi_keys:
        for sk in serpapi_keys:
            if not sk:
                continue
            try:
                masked_sk = f"{sk[:6]}...{sk[-4:]}" if len(sk) > 10 else sk
                encoded = urllib.parse.quote(f"{query_str} when:14d")
                url = f"https://serpapi.com/search.json?engine=google_news&q={encoded}&gl=in&hl=en&sort_by=date&api_key={sk}"
                r = requests.get(url, timeout=8.0)
                if r.status_code == 200:
                    data = r.json()
                    raw_items = []
                    for it in data.get("news_results", []):
                        raw_items.append(it)
                        for st in (it.get("stories") or []):
                            raw_items.append(st)
                    seen_titles = set()
                    for it in raw_items:
                        t = (it.get("title") or "").strip()
                        norm_t = re.sub(r"[^a-zA-Z0-9]", "", t).lower()
                        if not norm_t or norm_t in seen_titles:
                            continue
                        is_rel, is_roundup = _is_relevant_news_title(t, clean_comp, clean_sym)
                        if not is_rel:
                            continue
                        date_str = it.get("date", "")
                        ts, date_lbl = _parse_news_datetime(date_str)
                        if ts is not None and (now_ts - ts) > max_age_secs:
                            continue
                        seen_titles.add(norm_t)
                        src_obj = it.get("source")
                        src_name = src_obj.get("name") if isinstance(src_obj, dict) else str(src_obj or "Financial Press")
                        serp_candidates.append({
                            "title": t,
                            "source": src_name,
                            "date": date_str,
                            "date_label": date_lbl,
                            "link": it.get("link", ""),
                            "_ts": ts or 0.0,
                            "_roundup": is_roundup,
                        })
                    final_serp = _finalize_candidates(serp_candidates)
                    recent_14d = [c for c in serp_candidates if c.get("_ts", 0.0) >= (now_ts - 14 * 86400)]
                    if len(recent_14d) >= min(max_items, 2) or len(final_serp) >= max_items:
                        print(f"[Catalyst Scraper] SerpApi google_news returned {len(final_serp)} verified headlines with key {masked_sk}.")
                        return final_serp, "SerpApi Google News"
                    break  # Key worked; let Google News RSS top up recent 14d coverage if sparse
                elif r.status_code in (401, 403, 429):
                    print(f"[Catalyst Scraper] SerpApi key {masked_sk} returned {r.status_code}. Rotating.")
                    continue
            except Exception as e:
                print(f"[Catalyst Scraper] SerpApi google_news exception: {e}")
                continue

    # Tier 2: Free Google News RSS (14d window first, then 30d window if sparse; merged with SerpApi hits)
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/115.0.0.0 Safari/537.36"
    }
    for win in ("14d", "30d"):
        try:
            rss_query = f"{query_terms} (share OR stock OR results OR order OR NSE) when:{win}"
            encoded_rss = urllib.parse.quote(rss_query)
            rss_url = f"https://news.google.com/rss/search?q={encoded_rss}&hl=en-IN&gl=IN&ceid=IN:en"
            r = requests.get(rss_url, headers=headers, timeout=6.0)
            if r.status_code != 200:
                continue
            try:
                soup = BeautifulSoup(r.content, "xml")
            except Exception:
                soup = BeautifulSoup(r.content, "html.parser")
            items = soup.find_all("item")
            candidates = list(serp_candidates)
            seen_titles = {re.sub(r"[^a-zA-Z0-9]", "", c["title"]).lower() for c in candidates}
            for it in items:
                raw_title = it.find("title").text if it.find("title") else ""
                if not raw_title:
                    continue
                src_name = "Google News"
                if " - " in raw_title:
                    parts = raw_title.rsplit(" - ", 1)
                    title = parts[0].strip()
                    src_name = parts[1].strip()
                else:
                    title = raw_title.strip()
                norm_t = re.sub(r"[^a-zA-Z0-9]", "", title).lower()
                if not norm_t or norm_t in seen_titles:
                    continue
                is_rel, is_roundup = _is_relevant_news_title(title, clean_comp, clean_sym)
                if not is_rel:
                    continue
                pub_el = it.find("pubDate") or it.find("pubdate")
                pub_date = pub_el.text if pub_el else ""
                ts, date_lbl = _parse_news_datetime(pub_date)
                if ts is not None and (now_ts - ts) > max_age_secs:
                    continue
                seen_titles.add(norm_t)
                candidates.append({
                    "title": title,
                    "source": src_name,
                    "date": pub_date,
                    "date_label": date_lbl,
                    "link": it.find("link").text if it.find("link") else "",
                    "_ts": ts or 0.0,
                    "_roundup": is_roundup,
                })
            final = _finalize_candidates(candidates)
            if len(final) >= min(max_items, 2) or (win == "30d" and final):
                print(f"[Catalyst Scraper] Merged/Google News RSS ({win}) returned {len(final)} verified headlines.")
                return final, "Google News RSS"
        except Exception as e:
            print(f"[Catalyst Scraper] Google News RSS ({win}) fallback failed: {e}")

    if serp_candidates:
        return _finalize_candidates(serp_candidates), "SerpApi Google News"

    return [], "None"


def fetch_macro_news_headlines(
    max_items: int = 3,
    use_serpapi: bool = True
) -> tuple[list[dict], str]:
    """
    Fetches real-time Indian macroeconomic headlines (RBI, Nifty, FII/DII, Inflation).
    Priority 1: SerpApi Google News Engine.
    Priority 2: Free Google News RSS failover.
    
    Returns (list_of_news_dicts, provider_name).
    """
    # Get all configured SerpApi keys
    serpapi_keys = []
    for k, v in os.environ.items():
        if k.startswith("SERPAPI_API_KEY"):
            val = v.strip()
            if val and val not in serpapi_keys:
                serpapi_keys.append(val)

    query_str = "Nifty Sensex market news"

    # Tier 1: SerpApi google_news engine
    if use_serpapi and serpapi_keys:
        for sk in serpapi_keys:
            if not sk:
                continue
            try:
                masked_sk = f"{sk[:6]}...{sk[-4:]}" if len(sk) > 10 else sk
                encoded = urllib.parse.quote(query_str)
                url = f"https://serpapi.com/search.json?engine=google_news&q={encoded}&gl=in&hl=en&sort_by=date&api_key={sk}"
                r = requests.get(url, timeout=8.0)
                if r.status_code == 200:
                    data = r.json()
                    news_results = data.get("news_results", [])
                    if news_results:
                        headlines = []
                        seen_topics = set()
                        for it in news_results:
                            t = (it.get("title") or "").strip()
                            norm_t = re.sub(r"[^a-zA-Z0-9]", "", t).lower()
                            if (
                                not norm_t
                                or any(w in t.lower() for w in ["calculator", "crorepati", "penny stock", "small nii", "big nii"])
                            ):
                                continue
                            
                            # Deduplicate similar themes (e.g. multiple "markets snap rally" titles)
                            topic_key = " ".join([w for w in re.findall(r"\b\w{4,}\b", norm_t) if w not in ["today", "share", "stock", "market", "points", "drops", "falls"]][:3])
                            if topic_key and topic_key in seen_topics:
                                continue
                            seen_topics.add(topic_key)

                            src_obj = it.get("source")
                            src_name = src_obj.get("name") if isinstance(src_obj, dict) else str(src_obj or "Financial Press")
                            date_str = it.get("date", "")
                            link = it.get("link", "")
                            headlines.append({
                                "title": t,
                                "source": src_name,
                                "date": date_str,
                                "link": link
                            })
                            if len(headlines) >= max_items:
                                break
                        if headlines:
                            print(f"[Catalyst Scraper] SerpApi macro news returned {len(headlines)} headlines with key {masked_sk}.")
                            return headlines, "SerpApi Google News"
                elif r.status_code in (401, 403, 429):
                    continue
            except Exception as e:
                print(f"[Catalyst Scraper] SerpApi macro news error: {e}")
                continue

    # Tier 2: Free Google News RSS fallback
    try:
        rss_query = "Indian stock market macro news Nifty RBI inflation when:7d"
        encoded_rss = urllib.parse.quote(rss_query)
        rss_url = f"https://news.google.com/rss/search?q={encoded_rss}&hl=en-IN&gl=IN&ceid=IN:en"
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/115.0.0.0 Safari/537.36"
        }
        r = requests.get(rss_url, headers=headers, timeout=6.0)
        if r.status_code == 200:
            soup = BeautifulSoup(r.content, "html.parser")
            items = soup.find_all("item")
            headlines = []
            seen_titles = set()
            for it in items:
                raw_title = it.find("title").text if it.find("title") else ""
                if not raw_title or any(w in raw_title.lower() for w in ["calculator", "crorepati", "penny stock"]):
                    continue
                src_name = "Financial Press"
                if " - " in raw_title:
                    parts = raw_title.rsplit(" - ", 1)
                    title = parts[0].strip()
                    src_name = parts[1].strip()
                else:
                    title = raw_title.strip()
                norm_t = re.sub(r"[^a-zA-Z0-9]", "", title).lower()
                if norm_t in seen_titles:
                    continue
                seen_titles.add(norm_t)
                pub_date = it.find("pubdate").text if it.find("pubdate") else ""
                headlines.append({
                    "title": title,
                    "source": src_name,
                    "date": pub_date,
                    "link": it.find("link").text if it.find("link") else ""
                })
                if len(headlines) >= max_items:
                    break
            if headlines:
                print(f"[Catalyst Scraper] Google News RSS macro returned {len(headlines)} headlines.")
                return headlines, "Google News RSS"
    except Exception as e:
        print(f"[Catalyst Scraper] Google News RSS macro error: {e}")

    return [], "None"


