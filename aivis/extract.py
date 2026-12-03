"""Turn each answer into structured data: brands in order, stance, and top pick.

Two parts, kept separate on purpose:
  1. A reader (an LLM, or a rule-based reader in mock mode) proposes brands + stance + top pick.
  2. Plain code checks the proposal: every brand must appear in the answer text, names are
     mapped through aliases.yaml, and order is taken from the text itself, not from the LLM.
"""
from __future__ import annotations

import csv
import json
import random
import re
from datetime import datetime, timezone
from pathlib import Path

import yaml

from aivis import pricing
from aivis.store import append_jsonl, data_dir, latest_by_call, read_jsonl

STANCES = ["recommended", "warned_against", "mentioned"]
NOT_BRAND = "__not_a_brand__"

PROMPT = """You are labeling an AI assistant's answer to a shopping question about {category}.

List every {category} BRAND named in the answer, in the order they first appear.
Write each name exactly as it appears in the answer text (copy it, do not correct it).
Only product brands. Do NOT list websites, review sites, publications, or retailers.
For each brand choose a stance:
- recommended: presented as a good option to buy
- warned_against: presented negatively (avoid, too much sugar, not recommended)
- mentioned: named in passing, neither recommended nor warned against

top_pick: the single brand the answer clearly names as the best choice.
Use "none" if the answer gives several options without one clear winner, says "it depends",
or you are unsure. Do not guess.

ANSWER:
<<<
{answer}
>>>"""

TOOL = {
    "name": "record_brands",
    "description": "Record the brands found in the answer.",
    "input_schema": {
        "type": "object",
        "properties": {
            "brands": {"type": "array", "items": {"type": "object", "properties": {
                "name": {"type": "string"}, "stance": {"type": "string", "enum": STANCES}},
                "required": ["name", "stance"]}},
            "top_pick": {"type": "string"},
        },
        "required": ["brands", "top_pick"],
    },
}


# ---------- aliases and verification (pure functions, unit tested) ----------

def load_aliases(path: str = "aliases.yaml") -> dict[str, str]:
    """Returns {lowercase variant: canonical}. Each canonical maps to itself too."""
    raw = yaml.safe_load(Path(path).read_text()) or {}
    table = {n.lower(): NOT_BRAND for n in raw.pop("_not_brands", None) or []}
    for canonical, variants in raw.items():
        for v in [canonical] + list(variants or []):
            table[v.lower()] = canonical
    return table


def canonicalize(name: str, aliases: dict[str, str]) -> str:
    key = _norm(name).lower()
    if key in aliases:
        return aliases[key]
    # Longest alias that the name starts with, on a word boundary ("C4 Smart" -> C4, "C4x" -> no).
    for alias in sorted(aliases, key=len, reverse=True):
        if re.match(re.escape(alias) + r"\b", key):
            return aliases[alias]
    return _norm(name)


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s.replace("’", "'").replace("®", "").replace("™", "")).strip()


def find_in_text(name: str, text: str) -> int:
    """Position of name in text (case-insensitive), or -1 if absent."""
    return _norm(text).lower().find(_norm(name).lower()) if name.strip() else -1


def verify_and_normalize(proposal: dict, text: str, aliases: dict[str, str]) -> dict:
    """Check the reader's proposal against the actual answer text."""
    kept, unverified, excluded = {}, [], []
    for b in proposal.get("brands", []):
        pos = find_in_text(b["name"], text)
        if pos < 0:
            unverified.append(b["name"])  # reader claimed a brand that isn't in the text: drop it
            continue
        canon = canonicalize(b["name"], aliases)
        if canon == NOT_BRAND:
            excluded.append(b["name"])  # listed in aliases.yaml under _not_brands
            continue
        stance = b["stance"] if b["stance"] in STANCES else "mentioned"
        if canon not in kept:
            kept[canon] = {"brand": canon, "as_written": b["name"], "stance": stance, "pos": pos}
        else:  # same brand named twice: earliest position, strongest stance wins
            k = kept[canon]
            k["pos"] = min(k["pos"], pos)
            if STANCES.index(stance) < STANCES.index(k["stance"]):
                k["stance"] = stance
    brands = sorted(kept.values(), key=lambda x: x["pos"])  # order comes from the text
    for b in brands:
        del b["pos"]

    top = (proposal.get("top_pick") or "none").strip()
    top_note = None
    if top.lower() in ("none", "", "n/a", "null"):
        top = "none"
    elif find_in_text(top, text) < 0:
        top_note, top = f"top pick '{top}' not found in text", "none"
    else:
        top = canonicalize(top, aliases)
        if top == NOT_BRAND:
            top_note, top = "top pick is on the _not_brands list", "none"
    # If the answer names no single winner, its top pick is the FIRST brand it recommends
    # (answers list their strongest option first). The basis is saved so the rule stays visible.
    basis = "stated"
    if top == "none":
        first = next((b["brand"] for b in brands if b["stance"] == "recommended"), None)
        top, basis = (first, "first recommended") if first else ("none", None)
    return {"brands": brands, "top_pick": top, "top_pick_basis": basis, "unverified": unverified,
            "excluded": excluded, "top_pick_note": top_note}


def renormalize(ext_latest: dict, raw_latest: dict) -> dict:
    """Re-apply the CURRENT aliases.yaml to saved extractions. Free (no API calls), so you can
    fix aliases any time and rebuild the report without re-extracting."""
    aliases = load_aliases()
    out = {}
    for cid, e in ext_latest.items():
        if e["status"] == "ok" and cid in raw_latest:
            e = {**e, **verify_and_normalize(e["proposal"], raw_latest[cid]["answer_text"], aliases)}
        out[cid] = e
    return out


# ---------- readers ----------

def mock_reader(text: str, cfg: dict | None = None) -> dict:
    """Rule-based stand-in used in demo mode (free, no API). It understands the demo's phrasing."""
    from aivis.providers.mock_p import BRANDS, demo_brands
    top = re.search(r"My pick: ([^.*]+)\.", text)
    brands = []
    for b in (demo_brands(cfg) if cfg else BRANDS):
        if b not in text:
            continue
        stance = ("warned_against" if f"Avoid {b} " in text else
                  "mentioned" if f"{b} is also widely available" in text else "recommended")
        brands.append({"name": b, "stance": stance})
    return {"brands": brands, "top_pick": top.group(1) if top else "none"}


def llm_reader(text: str, cfg: dict) -> tuple[dict, int, int]:
    from anthropic import Anthropic
    client = Anthropic(max_retries=2)
    msg = client.messages.create(
        model=cfg["extractor"]["model"], max_tokens=1000,
        tools=[TOOL], tool_choice={"type": "tool", "name": "record_brands"},
        messages=[{"role": "user", "content": PROMPT.format(category=cfg["category"], answer=text)}],
    )
    block = next(b for b in msg.content if b.type == "tool_use")
    return block.input, msg.usage.input_tokens, msg.usage.output_tokens


# ---------- pipeline commands ----------

def run_extraction(cfg: dict, mock: bool, spent: float) -> None:
    d = data_dir(cfg, mock)
    aliases = load_aliases()
    answers = [r for r in latest_by_call(read_jsonl(d / "raw.jsonl")).values() if r["status"] == "ok"]
    done = {cid for cid, r in latest_by_call(read_jsonl(d / "extractions.jsonl")).items() if r["status"] == "ok"}
    model = "mock" if mock else cfg["extractor"]["model"]
    todo = [a for a in answers if a["call_id"] not in done]
    print(f"{len(answers) - len(todo)} already extracted, {len(todo)} to go.")
    for a in todo:
        est = pricing.cost_usd(model, 10_000, 1_000, 0)
        if spent + est > cfg["max_spend_usd"]:
            print("STOP: extraction would exceed max_spend_usd.")
            break
        rec = {"call_id": a["call_id"], "extractor": model,
               "timestamp": datetime.now(timezone.utc).isoformat()}
        try:
            if mock:
                proposal, tin, tout = mock_reader(a["answer_text"], cfg), 0, 0
            else:
                proposal, tin, tout = llm_reader(a["answer_text"], cfg)
            cost = pricing.cost_usd(model, tin, tout, 0)
            spent += cost
            rec.update(status="ok", error=None, cost_usd=round(cost, 6), proposal=proposal,
                       **verify_and_normalize(proposal, a["answer_text"], aliases))
        except Exception as e:  # noqa: BLE001
            rec.update(status="error", error=f"{type(e).__name__}: {str(e)[:300]}", cost_usd=0.0)
        append_jsonl(d / "extractions.jsonl", rec)
    print("Extraction done.")


REVIEW_COLS = ["call_id", "model", "question", "answer_text", "extracted_brands", "extracted_top_pick",
               "brands_correct (y/n)", "top_pick_correct (y/n)", "your_correction_notes"]


def export_sample(cfg: dict, mock: bool, n: int = 30) -> Path:
    d = data_dir(cfg, mock)
    raw = latest_by_call(read_jsonl(d / "raw.jsonl"))
    ext = [e for e in renormalize(latest_by_call(read_jsonl(d / "extractions.jsonl")), raw).values()
           if e["status"] == "ok"]
    sample = random.Random(cfg["seed"]).sample(ext, min(n, len(ext)))
    out = d / "review_sample.csv"
    with out.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(REVIEW_COLS)
        for e in sample:
            r = raw[e["call_id"]]
            w.writerow([e["call_id"], r["model_requested"], r["question"], r["answer_text"],
                        "; ".join(f"{b['brand']} ({b['stance']})" for b in e["brands"]),
                        e["top_pick"], "", "", ""])
    return out


def score_sample(cfg: dict, mock: bool) -> dict:
    """Reads your y/n marks and reports the error rate for each field."""
    d = data_dir(cfg, mock)
    rows = list(csv.DictReader((d / "review_sample.csv").open()))
    result = {}
    for col, label in [("brands_correct (y/n)", "brands"), ("top_pick_correct (y/n)", "top_pick")]:
        marked = [r[col].strip().lower() for r in rows if r[col].strip().lower() in ("y", "n")]
        wrong = marked.count("n")
        result[label] = {"reviewed": len(marked), "wrong": wrong,
                         "error_rate": round(wrong / len(marked), 3) if marked else None}
    (d / "review_score.json").write_text(json.dumps(result, indent=2))
    return result
