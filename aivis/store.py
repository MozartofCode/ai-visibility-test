"""Append-only JSONL storage. Real and mock data live in different folders."""
from __future__ import annotations

import json
import re
from pathlib import Path


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "study"


def data_dir(cfg: dict, mock: bool) -> Path:
    """data/<study>/real or data/<study>/mock. Each study, and real vs demo, gets its own folder."""
    d = Path("data") / slug(cfg["study_name"]) / ("mock" if mock else "real")
    d.mkdir(parents=True, exist_ok=True)
    return d


def read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def append_jsonl(path: Path, record: dict) -> None:
    # One line per record, flushed immediately: a crash loses at most the call in flight.
    with path.open("a") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


def latest_by_call(records: list[dict]) -> dict[str, dict]:
    """If a call failed and was retried on a later run, the newest record wins."""
    out = {}
    for r in records:
        out[r["call_id"]] = r
    return out
