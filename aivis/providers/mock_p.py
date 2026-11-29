"""FAKE answers for testing the pipeline at zero cost. Brand names are invented and
tagged so they can never be confused with real results."""
from __future__ import annotations

import random

FAKE_BRANDS = ["Voltra", "ZapCan", "Kinetik", "Bloom", "NovaFizz", "Hyperleaf"]


def ask(model: str, question: str, cfg: dict) -> dict:
    rng = random.Random(f"{model}|{question}|{random.random()}")
    picks = rng.sample(FAKE_BRANDS, 3)
    if rng.random() < 0.2:
        text = (f"[MOCK DATA] It depends on your needs. Options include {picks[0]} and "
                f"{picks[1]}. Avoid {picks[2]} if you are sensitive to caffeine.")
    else:
        text = (f"[MOCK DATA] My top pick is {picks[0]}. {picks[1]} is a solid alternative, "
                f"and {picks[2]} is worth a look.")
    return {
        "answer_text": text,
        "sources": [{"url": f"https://example.com/{p.lower()}-review", "title": f"{p} review"} for p in picks[:2]],
        "search_used": True,
        "search_count": 1,
        "input_tokens": 0,
        "output_tokens": 0,
        "model_version": f"MOCK-{model}",
        "location_applied": True,
        "raw_response": {"mock": True},
    }
