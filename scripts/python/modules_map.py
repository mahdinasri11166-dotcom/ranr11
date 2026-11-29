# -*- coding: utf-8 -*-
"""
Module map — logical groups for Elf Ranr (documentation + introspection).

Layout (all under scripts/python/ unless noted):

  core/
    config_loader, app_logging, engine, engine_server, engine_http
    memory_defaults, gpu_autotune, model_formats, hardware_detect

  ui/
    app_hub (shell), hub_bootstrap, ui_theme
    chat_ui, models_ui, settings_ui, agent_ui, osint_ui, doctor_ui, git_ui
    security_tools (mixin + toolbox UI)

  agent/
    agent_tools, tool_gate, tool_chain, planner_agent, intent_router
    approval / policy via profiles

  learn/
    continuous_learn, auto_learn, finetune_pipeline, qlora_pipeline
    lora_params, lora_alpha, dataset_quality, feedback_loop

  memory/
    long_term_memory, session_store, session_memory, rag_local
    search_cache, cache_manager, runtime_metrics

  cloud/
    cloud_llm

  security/
    cyber_risk, audit_log, zero_day_tools, pentest wrappers

  ops/
    doctor, first_run_wizard, update_check, downloader
"""
from __future__ import annotations

GROUPS: dict[str, list[str]] = {
    "core": [
        "config_loader", "app_logging", "engine", "engine_server", "engine_http",
        "memory_defaults", "gpu_autotune", "model_formats", "hardware_detect",
    ],
    "ui": [
        "app_hub", "hub_bootstrap", "ui_theme", "chat_ui", "models_ui", "settings_ui",
        "agent_ui", "osint_ui", "doctor_ui", "git_ui", "security_tools",
    ],
    "agent": [
        "agent_tools", "tool_gate", "tool_chain", "planner_agent", "intent_router",
    ],
    "learn": [
        "continuous_learn", "qlora_pipeline", "finetune_pipeline", "lora_params",
        "lora_alpha", "dataset_quality", "feedback_loop",
    ],
    "memory": [
        "long_term_memory", "session_store", "rag_local", "search_cache",
        "cache_manager", "runtime_metrics",
    ],
    "cloud": ["cloud_llm"],
    "security": ["cyber_risk", "audit_log", "zero_day_tools"],
    "ops": ["doctor", "first_run_wizard", "update_check", "downloader", "package_manager", "semver_util"],
}


def describe() -> dict:
    return {"ok": True, "groups": {k: list(v) for k, v in GROUPS.items()}}
