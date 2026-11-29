# -*- coding: utf-8 -*-
"""Simple tool chaining: plan steps then execute via execute_tool + approval upstream."""
from __future__ import annotations
from typing import Any, Callable

# Preset security test chains (names must exist in agent_tools)
CHAINS: dict[str, list[dict[str, Any]]] = {
    "web_recon": [
        {"tool": "web_search", "args_from": "query", "map": {"query": "{target}"}},
        {"tool": "osint_quick", "map": {"query": "{target}"}},
    ],
    "port_then_web": [
        {"tool": "run_nmap", "map": {"target": "{target}", "args": "-sV -T4 --top-ports 100"}},
        {"tool": "osint_quick", "map": {"query": "{target}"}},
    ],
}

def list_chains() -> dict[str, Any]:
    return {"ok": True, "chains": {k: [s.get("tool") for s in v] for k, v in CHAINS.items()}}

def run_chain(chain_id: str, target: str, execute_fn: Callable[[str, dict], dict] | None = None) -> dict[str, Any]:
    steps = CHAINS.get(chain_id)
    if not steps:
        return {"ok": False, "error": f"unknown chain: {chain_id}", "available": list(CHAINS)}
    if not execute_fn:
        from agent_tools import execute_tool
        execute_fn = execute_tool
    results = []
    ctx = {"target": target, "query": target}
    for i, step in enumerate(steps):
        tool = step["tool"]
        args = {}
        for k, tmpl in (step.get("map") or {}).items():
            args[k] = str(tmpl).format(**ctx)
        res = execute_fn(tool, args)
        results.append({"step": i + 1, "tool": tool, "args": args, "result": res})
        # feed summary into ctx for next
        ctx[f"out_{i}"] = str(res)[:2000]
        try:
            from long_term_memory import remember_scan
            remember_scan(target, f"{tool}: {str(res)[:500]}")
        except Exception:
            pass
    return {"ok": True, "chain": chain_id, "target": target, "steps": results}
