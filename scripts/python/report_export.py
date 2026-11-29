# -*- coding: utf-8 -*-
"""Export tool/chat findings to JSON / HTML (PDF best-effort)."""
from __future__ import annotations
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from config_loader import workspace_dir

def export_report(title: str, sections: list[dict[str, str]], fmt: str = "html") -> dict[str, Any]:
    out_dir = workspace_dir() / "reports"
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    base = out_dir / f"report_{stamp}"
    data = {"title": title, "created": datetime.now(timezone.utc).isoformat(), "sections": sections}
    json_path = base.with_suffix(".json")
    json_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    html_parts = [f"<html><head><meta charset='utf-8'><title>{title}</title></head><body>",
                  f"<h1>{title}</h1><p>{data['created']}</p>"]
    for s in sections:
        html_parts.append(f"<h2>{s.get('heading','')}</h2><pre>{s.get('body','')}</pre>")
    html_parts.append("</body></html>")
    html_path = base.with_suffix(".html")
    html_path.write_text("\n".join(html_parts), encoding="utf-8")
    pdf_path = None
    if fmt == "pdf":
        try:
            # minimal: user can print HTML; optional weasy/pdfkit not required
            pdf_path = str(html_path) + " (چاپ از مرورگر به PDF)"
        except Exception:
            pass
    return {"ok": True, "json": str(json_path), "html": str(html_path), "pdf": pdf_path}
