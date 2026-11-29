# -*- coding: utf-8 -*-
"""Elf Ranr selftest — critical path for CI; soft checks do not fail the build."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
ok = fail = soft_fail = 0


def check(name, cond, detail="", *, hard=True):
    global ok, fail, soft_fail
    if cond:
        ok += 1
        print(f"  [OK]  {name}")
    elif hard:
        fail += 1
        print(f"  [FAIL] {name}  {detail}")
    else:
        soft_fail += 1
        print(f"  [SOFT] {name}  {detail}")


def main():
    print("=== Elf Ranr selftest ===")
    # Critical files for GUI + engine
    critical = [
        "app_hub", "engine", "config_loader", "chat_ui", "models_ui",
        "settings_ui", "agent_tools", "hub_bootstrap", "ui_theme",
    ]
    for m in critical:
        check(f"file:{m}", (ROOT / "scripts/python" / f"{m}.py").is_file())

    check("CHAT.bat", (ROOT / "CHAT.bat").is_file())
    check("RUN_GUI.bat", (ROOT / "RUN_GUI.bat").is_file())
    check("NSI", (ROOT / "installer" / "GGUF-Runner.nsi").is_file())
    check("version.json", (ROOT / "version.json").is_file())

    # Import critical modules
    for m in critical:
        try:
            __import__(m)
            check(f"import:{m}", True)
        except Exception as e:
            check(f"import:{m}", False, str(e)[:100])

    # Soft: agent tools presence
    try:
        from agent_tools import execute_tool
        r = execute_tool("session_list", {})
        check("session_list", isinstance(r, dict), str(r)[:80], hard=False)
    except Exception as e:
        check("session_list", False, str(e)[:80], hard=False)

    try:
        from hub_bootstrap import read_version, load_mixins
        check("version", bool(read_version()), hard=False)
        check("mixins>=1", len(load_mixins()) >= 1, hard=False)
    except Exception as e:
        check("hub_bootstrap", False, str(e)[:80], hard=False)

    print(f"\n=== result: ok={ok} fail={fail} soft={soft_fail} ===")
    # Only hard fails stop CI
    return 0 if fail == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
