"""The AI assistant a theme build runs: which CLI (Claude Code or Codex), which model, and how much effort.

The choice is remembered in the app's settings, once per engine, and applies to every AI session the
app opens (a new build, Continue, Fix and Edit with AI).  An empty model or effort means "whatever the
CLI is set to": the app then passes no option and the CLI's own settings decide, as before.

The models offered come from the CLIs themselves where they publish them:
    Claude Code   its model aliases (always the latest model of each family); any full model name
                  can be typed in as well
    Codex         its model catalog (~/.codex/models_cache.json), with each model's effort levels

Standard library only.
"""

from __future__ import annotations

import json
import os
import shutil

from src.model.settings import SETTINGS

ENGINES = {"claude": "Claude Code", "codex": "Codex"}
# AWT_CLAUDE_BIN / AWT_CODEX_BIN: run this program instead of the one on PATH (a non-standard install
# location; also how the launch path is tested without starting a real AI session)
ENGINE_BIN = {e: os.environ.get(f"AWT_{e.upper()}_BIN") or e for e in ENGINES}

# Claude Code: aliases for the latest model of each family (claude --help), and its effort levels
CLAUDE_MODELS = [("fable", "Fable"), ("opus", "Opus"), ("sonnet", "Sonnet"), ("haiku", "Haiku")]
CLAUDE_EFFORTS = ["low", "medium", "high", "xhigh", "max"]
CLAUDE_SETTINGS = os.path.expanduser("~/.claude/settings.json")
CODEX_HOME = os.path.expanduser(os.environ.get("CODEX_HOME") or "~/.codex")
CODEX_EFFORTS = ["minimal", "low", "medium", "high", "xhigh"]      # when the catalog cannot be read


def engines() -> list[str]:
    """the AI CLIs installed on this computer"""
    return [e for e in ENGINES if shutil.which(ENGINE_BIN[e])]


def _read_json(path: str) -> dict:
    try:
        with open(path) as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _codex_config() -> dict:
    try:
        import tomllib
        with open(os.path.join(CODEX_HOME, "config.toml"), "rb") as fh:
            return tomllib.load(fh)
    except (ImportError, OSError, ValueError):
        return {}


def models(engine: str) -> list[dict]:
    """the models offered for an engine: [{"id", "label", "efforts": [...]}], best known first"""
    if engine == "claude":
        return [{"id": mid, "label": f"{label} (latest)", "efforts": list(CLAUDE_EFFORTS)}
                for mid, label in CLAUDE_MODELS]
    if engine == "codex":
        catalog = _read_json(os.path.join(CODEX_HOME, "models_cache.json")).get("models") or []
        out = []
        for m in sorted((m for m in catalog if isinstance(m, dict)), key=lambda m: m.get("priority", 999)):
            if m.get("visibility", "list") != "list" or not m.get("slug"):
                continue
            levels = [lv.get("effort") for lv in m.get("supported_reasoning_levels") or []
                      if isinstance(lv, dict) and lv.get("effort")]
            out.append({"id": str(m["slug"]), "label": str(m.get("display_name") or m["slug"]),
                        "efforts": levels or list(CODEX_EFFORTS)})
        return out
    return []


def efforts(engine: str, model: str = "") -> list[str]:
    """the effort levels that can be chosen for this model (every level the engine knows when the model
    is the CLI's default or one typed in by hand)"""
    known = models(engine)
    for m in known:
        if m["id"] == model:
            return m["efforts"]
    if engine == "claude":
        return list(CLAUDE_EFFORTS)
    levels = list(dict.fromkeys(e for m in known for e in m["efforts"]))
    return levels or list(CODEX_EFFORTS)


def configured(engine: str) -> dict:
    """what the CLI itself is set to use when the app passes no option: {"model", "effort"} ("" = unknown)"""
    if engine == "claude":
        s = _read_json(CLAUDE_SETTINGS)
        return {"model": str(s.get("model") or ""), "effort": ""}
    if engine == "codex":
        c = _codex_config()
        return {"model": str(c.get("model") or ""), "effort": str(c.get("model_reasoning_effort") or "")}
    return {"model": "", "effort": ""}


def model_label(engine: str, model: str) -> str:
    for m in models(engine):
        if m["id"] == model:
            return m["label"]
    return model


def session_args(engine: str, model: str = "", effort: str = "") -> list[str]:
    """the CLI options that select this model and effort (none for the CLI's own setting)"""
    args: list[str] = []
    if engine == "claude":
        if model:
            args += ["--model", model]
        if effort:
            args += ["--effort", effort]
    elif engine == "codex":
        if model:
            args += ["--model", model]
        if effort:
            args += ["-c", f'model_reasoning_effort="{effort}"']
    return args


def _stored() -> dict:
    stored = SETTINGS.get("assistant") or {}
    return stored if isinstance(stored, dict) else {}


def remembered(engine: str) -> dict:
    """the model, effort and flags last chosen for this engine: {"engine", "model", "effort", "flags"}"""
    per = (_stored().get("engines") or {}).get(engine) or {}
    per = per if isinstance(per, dict) else {}
    choice = {"engine": engine, "model": str(per.get("model") or ""), "effort": str(per.get("effort") or ""),
              "flags": str(per.get("flags") or "")}
    if choice["effort"] and choice["effort"] not in efforts(engine, choice["model"]):
        choice["effort"] = ""                  # the model no longer offers it: the CLI's own setting
    return choice


def chosen(installed: list[str] | None = None) -> dict:
    """the remembered choice {"engine", "model", "effort", "flags"}, for an installed engine.
    engine is None when no AI CLI is installed."""
    installed = engines() if installed is None else installed
    want = _stored().get("engine")
    engine = want if want in installed else (installed or [None])[0]
    return remembered(engine) if engine else {"engine": None, "model": "", "effort": "", "flags": ""}


def catalog(installed: list[str]) -> dict:
    """everything the assistant window offers, per installed engine:
    {engine: {"name", "models", "all_efforts", "configured", "choice"}}"""
    return {e: {"name": ENGINES[e], "models": models(e), "all_efforts": efforts(e), "configured": configured(e),
                "choice": remembered(e)} for e in installed}


def choose(engine: str, model: str = "", effort: str = "", flags: str = "") -> dict:
    """remember a choice; each engine keeps its own model, effort and flags"""
    if engine not in ENGINES:
        raise ValueError(f"unknown engine: {engine}")
    per = dict(_stored().get("engines") or {})
    per[engine] = {"model": model.strip(), "effort": effort.strip(), "flags": flags.strip()}
    SETTINGS.save(assistant={"engine": engine, "engines": per})
    return chosen()


def describe(choice: dict) -> str:
    """one line for the user, e.g. "Claude Code · Opus (latest) · high effort" """
    engine = choice.get("engine")
    if not engine:
        return "No AI assistant installed"
    conf = configured(engine)
    model = choice.get("model") or ""
    effort = choice.get("effort") or ""
    model_text = model_label(engine, model) if model else \
        (f"{model_label(engine, conf['model'])} (CLI default)" if conf["model"] else "CLI default model")
    effort_text = f"{effort} effort" if effort else \
        (f"{conf['effort']} effort (CLI default)" if conf["effort"] else "CLI default effort")
    return " · ".join([ENGINES[engine], model_text, effort_text] + (["extra flags"] if choice.get("flags") else []))
