"""Builds one self-contained HTML file (no CDN, no build step) for GitHub Pages.

Python computes every number (see metrics.py); the page's JavaScript only picks which
precomputed table to show for the chosen filters and draws the bars.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path

from aivis import metrics
from aivis.extract import renormalize
from aivis.runner import total_spent
from aivis.store import data_dir, latest_by_call, read_jsonl, slug


def _views(rows: list[dict], models: list[str], n_q: int) -> dict:
    """Precompute brand table + cited sites for every (model, question) filter combination."""
    views = {}
    for m in ["all"] + models:
        for q in ["all"] + list(range(n_q)):
            sub = [r for r in rows if (m == "all" or r["model"] == m) and (q == "all" or r["q_index"] == q)]
            views[f"{m}|{q}"] = {"n": len(sub), "brands": metrics.brand_table(sub),
                                 "domains": metrics.cited_domains(sub, 10)}
    return views


def build_report(cfg: dict) -> Path:
    d = data_dir(cfg)
    models = [m["model"] for m in cfg["active_models"]]
    # Only the models this study is set to use. Answers from a model that was later switched off stay
    # saved in raw.jsonl but don't count in the report.
    raw = {k: v for k, v in latest_by_call(read_jsonl(d / "raw.jsonl")).items() if v["model_requested"] in models}
    ext = renormalize(latest_by_call(read_jsonl(d / "extractions.jsonl")), raw)
    rows, excluded = metrics.build_rows(raw, ext)
    review = json.loads((d / "review_score.json").read_text()) if (d / "review_score.json").exists() else None
    answers = []
    for cid, r in raw.items():
        if r["status"] != "ok":
            continue
        e = ext.get(cid, {})
        answers.append({k: r.get(k) for k in ["call_id", "model_requested", "model_version", "q_index", "repeat",
                                              "timestamp", "answer_text", "sources", "search_used",
                                              "search_count", "input_tokens", "output_tokens", "cost_usd",
                                              "location_applied"]}
                       | {"brands": e.get("brands", []), "top_pick": e.get("top_pick", "—"),
                          "unverified": e.get("unverified", [])})
    # A model that gave no answers (e.g. out of credit) gets no empty column in the report.
    models = [m for m in models if any(x["model_requested"] == m for x in answers)]
    spent = total_spent(cfg)  # every call ever made for this study, incl. superseded extraction rounds
    data = {
        "meta": {"study": cfg["study_name"], "category": cfg["category"], "focus": cfg["focus_brand"],
                 "location": cfg["location"]["label"], "models": models,
                 "questions": cfg["questions"], "repeats": cfg["repeats"],
                 "planned": len(models) * len(cfg["questions"]) * cfg["repeats"],
                 "valid": len(rows), "extractor": cfg["extractor"]["model"], "spent": round(spent, 4),
                 "generated": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
                 "first_call": min((a["timestamp"] for a in answers), default=""),
                 "last_call": max((a["timestamp"] for a in answers), default="")},
        "views": _views(rows, models, len(cfg["questions"])),
        "consistency": metrics.consistency(rows),
        "agreement": metrics.agreement(rows),
        "excluded": excluded,
        "no_search": [a["call_id"] for a in answers if not a["search_used"]],
        "review": review,
        "answers": sorted(answers, key=lambda a: (a["model_requested"], a["q_index"], a["repeat"])),
    }
    commentary = Path("commentary.html").read_text() if Path("commentary.html").exists() else ""
    commentary = re.sub(r"<!--.*?-->", "", commentary, flags=re.S).strip()
    if commentary:  # the section only appears once you've written something
        commentary = f'<div class="commentary"><h2 class="wide">Commentary</h2>{commentary}</div>'
    html = (Path(__file__).parent / "template.html").read_text()
    html = (html.replace("__TITLE__", f"AI visibility: {cfg['category']}")
                .replace("__COMMENTARY__", commentary)
                .replace("__DATA__", json.dumps(data, ensure_ascii=False).replace("</", "<\\/")))
    out = Path("docs") / slug(cfg["study_name"]) / "index.html"  # docs/ is the GitHub Pages folder
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html)
    build_index()
    return out


def build_index() -> Path:
    """docs/index.html: the GitHub Pages home page, listing every published study."""
    studies = []
    for page in sorted(Path("docs").glob("*/index.html")):
        m = re.search(r"<title>(.*?)</title>", page.read_text())
        studies.append((page.parent.name, m.group(1).replace("AI visibility: ", "") if m else page.parent.name))
    links = "".join(f'<a href="{s}/"><b>{t}</b><span>{s}</span></a>' for s, t in studies)
    html = (Path(__file__).parent / "index_template.html").read_text().replace("__LINKS__", links)
    out = Path("docs") / "index.html"
    out.write_text(html)
    return out
