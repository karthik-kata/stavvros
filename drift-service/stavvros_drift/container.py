"""Dependency injection: build the object graph from settings.

Swap the language model without touching the engine:

    STAVVROS_LLM=stavvros_drift.llm.mock:MockLLM          # default
    STAVVROS_LLM=stavvros_drift.llm.gemini:GeminiLLM      # automatic when GEMINI_API_KEY is in .env
    STAVVROS_LLM=my_models.anthropic_backend:ClaudeBackend
    STAVVROS_LLM=my_models.ollama_backend:OllamaBackend

or, in code and tests, pass an instance: build_container(llm=MyBackend()).
"""
from __future__ import annotations

import importlib
import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from .detect.engine import Detector
from .identity import IdentityProvider
from .llm.base import LLMBackend
from .llm.reasoner import Reasoner
from .models import Person
from .risk import RiskScorer
from .workflow import Workflow

HERE = Path(__file__).resolve().parent.parent
GEMINI = "stavvros_drift.llm.gemini:GeminiLLM"


def load_env_file(path: Path = HERE / ".env") -> None:
    """Read KEY=value lines into the environment, which wins over the file. Called by the service only,
    so tests and scripts never pick up a real key."""
    if path.is_file():
        for line in path.read_text().splitlines():
            key, sep, value = line.strip().removeprefix("export ").partition("=")
            if sep and not key.startswith("#"):
                value = value.strip().strip("\"'")
                if value:
                    os.environ.setdefault(key.strip(), value)
    if os.environ.get("GEMINI_API_KEY", "").strip():
        os.environ.setdefault("STAVVROS_LLM", GEMINI)


def _env(name: str, default: object):
    """A setting read when `Settings` is made, not when this module is imported."""
    return field(default_factory=lambda: os.environ.get(name, str(default)))


@dataclass
class Settings:
    codebase: Path = field(default_factory=lambda: Path(os.environ.get("STAVVROS_CODEBASE", HERE.parent / "acme-shop")))
    data_dir: Path = field(default_factory=lambda: Path(os.environ.get("STAVVROS_DATA", HERE / ".stavvros-data")))
    llm: str = _env("STAVVROS_LLM", "stavvros_drift.llm.mock:MockLLM")
    identity: str = _env("STAVVROS_IDENTITY", "stavvros_drift.identity:ViewAsIdentity")
    risk: str = _env("STAVVROS_RISK", "stavvros_drift.risk.rules:RuleRiskScorer")
    cache_llm: bool = field(default_factory=lambda: os.environ.get("STAVVROS_LLM_CACHE", "1") == "1")
    user_name: str = _env("STAVVROS_USER", "Alex")
    user_team: str = _env("STAVVROS_USER_TEAM", "Checkout")


def load(spec: str, base: type):
    """'package.module:ClassName' -> instance of `base`. The class reads its own config (API keys, URLs) from env."""
    module_name, _, cls_name = spec.partition(":")
    instance = getattr(importlib.import_module(module_name), cls_name)()
    if not isinstance(instance, base):
        raise TypeError(f"{spec} must subclass {base.__module__}.{base.__name__}")
    return instance


def load_backend(spec: str) -> LLMBackend:
    return load(spec, LLMBackend)


@dataclass
class Container:
    settings: Settings
    llm: LLMBackend
    reasoner: Reasoner
    detector: Detector
    workflow: Workflow
    identity: IdentityProvider


def make_workflow(s: Settings, backend: LLMBackend, root: Path, cfg: dict, data_dir: Path,
                  store=None, keep_pristine: bool = True, risk: Optional[RiskScorer] = None) -> tuple[Reasoner, Detector, Workflow]:
    """One repository's engine: its own reasoner (call counters, cache), detector and workflow."""
    cache = data_dir / f"llm-cache-{backend.name.split()[0]}.json" if s.cache_llm and not backend.name.startswith("mock") else None
    reasoner = Reasoner(backend, cache_file=cache)
    detector = Detector(reasoner, risk or load(s.risk, RiskScorer))
    workflow = Workflow(root, cfg, detector, data_dir, Person(name=s.user_name, team=s.user_team, role="Tech lead"),
                        store=store, keep_pristine=keep_pristine)
    return reasoner, detector, workflow


def build_container(settings: Optional[Settings] = None, llm: Optional[LLMBackend] = None,
                    risk: Optional[RiskScorer] = None, identity: Optional[IdentityProvider] = None) -> Container:
    """A single-repository engine (tests, scripts). The HTTP service uses `Registry` instead."""
    s = settings or Settings()
    cfg_file = s.codebase / "stavvros.json"
    if not cfg_file.exists():
        raise FileNotFoundError(f"No stavvros.json in {s.codebase}. Set STAVVROS_CODEBASE to the codebase to scan.")
    cfg = json.loads(cfg_file.read_text())
    backend = llm or load_backend(s.llm)
    reasoner, detector, workflow = make_workflow(s, backend, s.codebase, cfg, s.data_dir, risk=risk)
    return Container(s, backend, reasoner, detector, workflow, identity or load(s.identity, IdentityProvider))
