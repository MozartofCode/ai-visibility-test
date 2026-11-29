"""Load config.yaml and fail early with a clear message if something is missing."""
from __future__ import annotations

from pathlib import Path

import yaml

REQUIRED = ["study_name", "category", "focus_brand", "questions", "models", "repeats", "max_spend_usd"]


def load_config(path: str = "config.yaml") -> dict:
    cfg = yaml.safe_load(Path(path).read_text())
    missing = [k for k in REQUIRED if k not in cfg]
    if missing:
        raise SystemExit(f"config.yaml is missing: {', '.join(missing)}")
    cfg.setdefault("location", {"country": "US", "label": "United States"})
    cfg.setdefault("max_retries", 3)
    cfg.setdefault("max_output_tokens", 4000)
    cfg.setdefault("seed", 42)
    cfg["active_models"] = [m for m in cfg["models"] if m.get("enabled", True)]
    if not cfg["active_models"]:
        raise SystemExit("config.yaml: no models are enabled")
    return cfg
