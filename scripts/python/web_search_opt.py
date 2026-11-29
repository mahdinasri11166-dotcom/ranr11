# -*- coding: utf-8 -*-
"""
Optimized multi-source web search for Elf Ranr (no API key).

Sources (in order, with fallbacks):
  1) DuckDuckGo HTML
  2) DuckDuckGo Lite
  3) Bing HTML
  4) Wikipedia OpenSearch (JSON)

Features: short timeouts, retry, URL normalize, domain dedupe, score ranking.
"""
from __future__ import annotations

import re
import time
from typing import Any
from urllib.parse import parse_qs, quote_plus, unquote, urlencode, urlparse
from urllib.request import Request, urlopen

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)


def _http_get(url: str, timeout: float = 12.0) -> tuple[int, str]:
    last_err = ""
    for attempt in range(2):
        try:
            req = Request(url, headers={"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9,fa;q=0.8"})
            with urlopen(req, timeout=timeout) as resp:
                raw = resp.read()
                code = getattr(resp, "status", 200) or 200
                try:
                    text = raw.decode("utf-8", errors="replace")
                except Exception:
                    text = raw.decode("latin-1", errors="replace")
                return int(code), text
        except Exception as e:
            last_err = str(e)
            time.sleep(0.35 * (attempt + 1))
    return 0, last_err


def _strip_html(s: str) -> str:
    s = re.sub(r"(?is)<script[^>]*>.*?</script>", " ", s or "")
    s = re.sub(r"(?is)<style[^>]*>.*?</style>", " ", s)
    s = re.sub(r"(?is)<[^>]+>", " ", s)
    s = re.sub(r"&\w+;", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _unwrap_ddg(href: str) -> str:
    href = (href or "").replace("&amp;", "&")
    if "uddg=" in href:
        try:
            qs = parse_qs(urlparse(href).query)
            href = unquote(qs.get("uddg", [href])[0])
        except Exception:
            pass
    return href


def _domain(url: str) -> str:
    try:
        return (urlparse(url).netloc or "").lower().removeprefix("www.")
    except Exception:
        return ""


def _score(item: dict[str, Any], query: str) -> float:
    q = (query or "").lower()
    tokens = [t for t in re.split(r"\W+", q) if len(t) > 2]
    title = (item.get("title") or "").lower()
    snip = (item.get("snippet") or "").lower()
    url = (item.get("url") or "").lower()
    s = 0.0
    for t in tokens:
        if t in title:
            s += 3.0
        if t in snip:
            s += 1.5
        if t in url:
            s += 0.5
    if item.get("snippet"):
        s += 0.8
    # prefer non-spammy domains lightly
    dom = _domain(url)
    if dom.endswith(".edu") or dom.endswith(".gov") or "wikipedia.org" in dom:
        s += 1.2
    if item.get("source") == "wikipedia":
        s += 1.0
    return s


def _dedupe(results: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen_url = set()
    seen_dom = {}
    out = []
    for r in results:
        url = (r.get("url") or "").strip()
        if not url.startswith("http"):
            continue
        key = url.rstrip("/").lower()
        if key in seen_url:
            continue
        dom = _domain(url)
        # max 2 per domain
        if seen_dom.get(dom, 0) >= 2:
            continue
        seen_url.add(key)
        seen_dom[dom] = seen_dom.get(dom, 0) + 1
        out.append(r)
    return out


def _parse_ddg_html(body: str, max_results: int) -> list[dict[str, Any]]:
    results = []
    # paired title+snippet
    for m in re.finditer(
        r'class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>.*?class="result__snippet"[^>]*>(.*?)</',
        body,
        re.I | re.S,
    ):
        href = _unwrap_ddg(m.group(1))
        title = _strip_html(m.group(2))[:200]
        snip = _strip_html(m.group(3))[:400]
        if "duckduckgo.com" in href:
            continue
        results.append({"title": title, "url": href, "snippet": snip, "source": "ddg"})
        if len(results) >= max_results:
            return results
    if results:
        return results
    for m in re.finditer(r'class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>', body, re.I | re.S):
        href = _unwrap_ddg(m.group(1))
        title = _strip_html(m.group(2))[:200]
        if "duckduckgo.com" in href or not title:
            continue
        results.append({"title": title, "url": href, "snippet": "", "source": "ddg"})
        if len(results) >= max_results:
            break
    snippets = re.findall(r'class="result__snippet"[^>]*>(.*?)</', body, re.I | re.S)
    for i, sn in enumerate(snippets[: len(results)]):
        if not results[i].get("snippet"):
            results[i]["snippet"] = _strip_html(sn)[:400]
    return results


def _search_ddg(query: str, max_results: int) -> list[dict[str, Any]]:
    url = "https://html.duckduckgo.com/html/?" + urlencode({"q": query})
    code, body = _http_get(url, timeout=12)
    if code and body:
        return _parse_ddg_html(body, max_results)
    return []


def _search_ddg_lite(query: str, max_results: int) -> list[dict[str, Any]]:
    url = "https://lite.duckduckgo.com/lite/?" + urlencode({"q": query})
    code, body = _http_get(url, timeout=10)
    if not code or not body:
        return []
    results = []
    # lite uses simple table links
    for m in re.finditer(r' rel="nofollow" href="(https?://[^"]+)"[^>]*>(.*?)</a>', body, re.I | re.S):
        href, title = m.group(1), _strip_html(m.group(2))[:200]
        if any(x in href for x in ("duckduckgo.com", "javascript:")):
            continue
        results.append({"title": title or href, "url": href, "snippet": "", "source": "ddg_lite"})
        if len(results) >= max_results:
            break
    return results


def _search_bing(query: str, max_results: int) -> list[dict[str, Any]]:
    url = "https://www.bing.com/search?" + urlencode({"q": query, "setLang": "en-US"})
    code, body = _http_get(url, timeout=12)
    if not code or not body:
        return []
    results = []
    for m in re.finditer(
        r'<li class="b_algo".*?<a href="(https?://[^"]+)"[^>]*>(.*?)</a>.*?<p>(.*?)</p>',
        body,
        re.I | re.S,
    ):
        href = m.group(1)
        title = _strip_html(m.group(2))[:200]
        snip = _strip_html(m.group(3))[:400]
        results.append({"title": title, "url": href, "snippet": snip, "source": "bing"})
        if len(results) >= max_results:
            break
    return results


def _search_wikipedia(query: str, max_results: int = 3) -> list[dict[str, Any]]:
    api = (
        "https://en.wikipedia.org/w/api.php?"
        + urlencode({
            "action": "opensearch",
            "search": query,
            "limit": str(max(1, min(max_results, 5))),
            "namespace": "0",
            "format": "json",
        })
    )
    code, body = _http_get(api, timeout=8)
    if not code or not body:
        # try Persian wiki if query has Arabic/Persian letters
        if re.search(r"[\u0600-\u06FF]", query):
            api = (
                "https://fa.wikipedia.org/w/api.php?"
                + urlencode({
                    "action": "opensearch",
                    "search": query,
                    "limit": "3",
                    "namespace": "0",
                    "format": "json",
                })
            )
            code, body = _http_get(api, timeout=8)
    if not code or not body:
        return []
    try:
        import json
        data = json.loads(body)
        # [query, titles[], descs[], urls[]]
        titles = data[1] if len(data) > 1 else []
        descs = data[2] if len(data) > 2 else []
        urls = data[3] if len(data) > 3 else []
        out = []
        for i, title in enumerate(titles):
            out.append({
                "title": title,
                "url": urls[i] if i < len(urls) else "",
                "snippet": descs[i] if i < len(descs) else "",
                "source": "wikipedia",
            })
        return out
    except Exception:
        return []


def web_search(query: str, max_results: int = 8, use_cache: bool = True) -> dict[str, Any]:
    """
    Optimized public web search. Returns ranked, deduped results.
    use_cache: read/write workspace search_cache (TTL).
    """
    q = (query or "").strip()
    if not q:
        return {"ok": False, "error": "query required"}
    max_results = max(1, min(int(max_results or 8), 15))
    if use_cache:
        try:
            from search_cache import cache_get, cache_put
            hit = cache_get(q, max_results)
            if hit and hit.get("results"):
                hit["from_cache"] = True
                return hit
        except Exception:
            pass
    t0 = time.time()
    collected: list[dict[str, Any]] = []
    engines_ok = []

    for name, fn in (
        ("ddg", lambda: _search_ddg(q, max_results)),
        ("ddg_lite", lambda: _search_ddg_lite(q, max_results)),
        ("bing", lambda: _search_bing(q, max_results)),
        ("wikipedia", lambda: _search_wikipedia(q, min(3, max_results))),
    ):
        try:
            batch = fn() or []
            if batch:
                engines_ok.append(name)
                collected.extend(batch)
        except Exception:
            continue
        if len(_dedupe(collected)) >= max_results and name in ("ddg", "bing"):
            # enough from primary engines
            if name == "bing":
                break

    ranked = _dedupe(collected)
    ranked.sort(key=lambda r: _score(r, q), reverse=True)
    ranked = ranked[:max_results]
    out = {
        "ok": bool(ranked),
        "query": q,
        "count": len(ranked),
        "results": ranked,
        "engines": engines_ok,
        "seconds": round(time.time() - t0, 2),
        "engine": "+".join(engines_ok) if engines_ok else "none",
        "from_cache": False,
    }
    if use_cache and out["ok"]:
        try:
            from search_cache import cache_put
            cache_put(q, max_results, out)
        except Exception:
            pass
    return out


# Aliases for agent
def osint_search_opt(query: str, max_results: int = 8) -> dict[str, Any]:
    return web_search(query, max_results=max_results)
