# -*- coding: utf-8 -*-
"""Stronger OSINT one-shot dossier helpers."""
from __future__ import annotations
from typing import Any

def osint_quick(query: str, max_results: int = 8) -> dict[str, Any]:
    """Web search + optional domain enrichment if query looks like domain/IP."""
    from web_search_opt import web_search
    q = (query or "").strip()
    out: dict[str, Any] = {"ok": True, "query": q, "search": web_search(q, max_results=max_results)}
    # domain-like
    import re
    dom = None
    m = re.search(r"\b([a-z0-9-]+(?:\.[a-z0-9-]+)+)\b", q, re.I)
    if m:
        dom = m.group(1).lower()
        if not any(dom.endswith(x) for x in (".png", ".jpg", ".css", ".js")):
            try:
                from osint_tools import osint_dns, osint_whois_rdap
                out["dns"] = osint_dns(dom) if "osint_dns" in dir() or True else {}
            except Exception as e:
                out["dns_error"] = str(e)
            try:
                from osint_tools import osint_whois
                out["whois"] = osint_whois(dom)
            except Exception:
                try:
                    from osint_plus import osint_rdap
                    out["rdap"] = osint_rdap(dom)
                except Exception as e:
                    out["whois_error"] = str(e)
    return out

OSINT_BOOST_TOOLS = {"osint_quick": osint_quick}
