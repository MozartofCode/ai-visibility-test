"""All numbers in the report come from here. Pure functions on plain lists, so they are easy to test.

A "row" is one valid answer: {model, q_index, repeat, brands: [{brand, stance}], top_pick, sources}.
Every rate is kept as a count AND a denominator ("6 of 10"), never a blended score.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from itertools import combinations
from urllib.parse import urlparse


def brand_table(rows: list[dict]) -> list[dict]:
    n = len(rows)
    stats = defaultdict(lambda: {"mentioned": 0, "recommended": 0, "warned_against": 0, "top_pick": 0})
    for r in rows:
        for b in r["brands"]:
            s = stats[b["brand"]]
            s["mentioned"] += 1  # any stance counts as a mention
            if b["stance"] in ("recommended", "warned_against"):
                s[b["stance"]] += 1
        if r["top_pick"] != "none":
            stats[r["top_pick"]]["top_pick"] += 1
    table = [{"brand": k, "n": n, **v} for k, v in stats.items()]
    return sorted(table, key=lambda x: (-x["mentioned"], -x["top_pick"], x["brand"]))


def jaccard(a: set, b: set) -> float:
    """Overlap of two sets: shared / total distinct. 1.0 = identical, 0.0 = nothing shared."""
    if not a and not b:
        return 1.0
    return len(a & b) / len(a | b)


def modal(values: list[str]) -> tuple[str, int]:
    """Most common value; ties broken alphabetically so results are reproducible."""
    if not values:
        return "none", 0
    counts = Counter(values)
    best = max(counts.values())
    return sorted(v for v, c in counts.items() if c == best)[0], best


def avg_pairwise_jaccard(sets: list[set]) -> float | None:
    pairs = list(combinations(sets, 2))
    return round(sum(jaccard(a, b) for a, b in pairs) / len(pairs), 3) if pairs else None


def consistency(rows: list[dict]) -> list[dict]:
    """For each model x question: how often repeats agree with each other."""
    groups = defaultdict(list)
    for r in rows:
        groups[(r["model"], r["q_index"])].append(r)
    out = []
    for (model, q), rs in sorted(groups.items()):
        top, count = modal([r["top_pick"] for r in rs])
        out.append({"model": model, "q_index": q, "n": len(rs), "modal_top_pick": top,
                    "modal_top_pick_count": count,
                    "brand_overlap": avg_pairwise_jaccard([{b["brand"] for b in r["brands"]} for r in rs])})
    return out


def core_brands(rows: list[dict]) -> set:
    """Brands mentioned in at least half of the repeats: a model's 'usual' answer."""
    c = Counter(b["brand"] for r in rows for b in r["brands"])
    return {b for b, k in c.items() if k >= len(rows) / 2}


def agreement(rows: list[dict]) -> list[dict]:
    """For each question: do the models give the same usual top pick and similar brand lists?"""
    by_q = defaultdict(lambda: defaultdict(list))
    for r in rows:
        by_q[r["q_index"]][r["model"]].append(r)
    out = []
    for q, by_model in sorted(by_q.items()):
        tops = {m: modal([r["top_pick"] for r in rs])[0] for m, rs in sorted(by_model.items())}
        cores = [core_brands(rs) for _, rs in sorted(by_model.items())]
        out.append({"q_index": q, "modal_top_by_model": tops,
                    "same_top_pick": len(set(tops.values())) == 1 and len(tops) > 1,
                    "core_brand_overlap": avg_pairwise_jaccard(cores)})
    return out


def domain(url: str) -> str:
    d = urlparse(url).netloc.lower()
    return d[4:] if d.startswith("www.") else d


def cited_domains(rows: list[dict], top: int = 15) -> list[dict]:
    """Number of answers citing each website (a site cited 3x in one answer counts once)."""
    c = Counter(d for r in rows for d in {domain(s["url"]) for s in r["sources"]} if d)
    return [{"domain": d, "answers": k, "n": len(rows)} for d, k in c.most_common(top)]


def build_rows(raw_latest: dict, ext_latest: dict) -> tuple[list[dict], list[dict]]:
    """Join answers with extractions. Returns (valid rows, excluded/failed list with reasons)."""
    rows, excluded = [], []
    for cid, r in raw_latest.items():
        e = ext_latest.get(cid)
        reason = None
        if r["status"] != "ok":
            reason = f"API call failed: {r['error']}"
        elif not r["answer_text"].strip():
            reason = "empty answer"
        elif not e:
            reason = "not extracted yet"
        elif e["status"] != "ok":
            reason = f"extraction failed: {e['error']}"
        if reason:
            excluded.append({"call_id": cid, "model": r["model_requested"], "q_index": r["q_index"],
                             "reason": reason})
            continue
        rows.append({"call_id": cid, "model": r["model_requested"], "q_index": r["q_index"],
                     "repeat": r["repeat"], "brands": e["brands"], "top_pick": e["top_pick"],
                     "sources": r["sources"], "search_used": r["search_used"]})
    return rows, excluded
