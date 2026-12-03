"""DEMO answers for trying the tool at zero cost. No API is called.

Answers read like real ones (real brand names, different "personalities" per model) so the
report looks realistic, but every answer starts with [DEMO DATA] and is saved only to data/mock/.
"""
from __future__ import annotations

import random

BRANDS = ["Red Bull", "Monster", "Celsius", "Ghost", "C4", "Alani Nu", "Bloom", "Zevia",
          "Rockstar", "Reign", "Bang", "Guayaki", "Great Value", "Rip It"]

# How likely each model is to mention each brand, and how often it refuses to pick one winner.
PROFILES = [
    {"weights": {"Red Bull": 9, "Monster": 6, "Celsius": 5, "Rockstar": 2, "Ghost": 2, "Bloom": 1}, "p_none": 0.1},
    {"weights": {"Celsius": 8, "Ghost": 6, "C4": 5, "Alani Nu": 5, "Red Bull": 4, "Bloom": 3, "Zevia": 3,
                 "Reign": 2, "Bang": 2}, "p_none": 0.6},
    {"weights": {"Monster": 6, "Red Bull": 6, "Celsius": 4, "C4": 3, "Bloom": 2}, "p_none": 0.3},
]
# Question words that make certain brands more likely.
BOOSTS = {"sugar": {"Zevia": 6, "Celsius": 3, "Bloom": 2}, "studying": {"Guayaki": 5, "Celsius": 2},
          "gym": {"C4": 6, "Ghost": 4, "Reign": 3}, "budget": {"Great Value": 7, "Rip It": 6, "Rockstar": 3}}
REASONS = ["zero sugar and a clean taste", "a moderate caffeine dose", "it's easy to find almost anywhere",
           "strong reviews for flavor", "good value per can", "a smooth energy boost without a crash"]
SITES = ["https://www.reddit.com/r/energydrinks", "https://www.healthline.com/nutrition/energy-drinks",
         "https://www.garagegymreviews.com/best-energy-drinks", "https://www.redbull.com/us-en",
         "https://www.celsius.com", "https://www.consumerreports.org/energy-drinks",
         "https://www.walmart.com/energy-drinks", "https://www.bloomnu.com"]

_model_index: dict[str, int] = {}
GENERIC = ["Northwind", "Brightline", "Summit & Co", "Halcyon", "Kestrel", "Oakmont", "Lumen", "Driftwood",
           "Pinecrest", "Vantage"]


def demo_brands(cfg: dict) -> list[str]:
    """Realistic names for the energy-drink demo; neutral invented names for any other category."""
    if "energy" in cfg.get("category", "").lower():
        return BRANDS
    return GENERIC + ([cfg["focus_brand"]] if cfg.get("focus_brand") else [])


def _pick(rng: random.Random, weights: dict[str, float], k: int) -> list[str]:
    pool = dict(weights)
    out = []
    while pool and len(out) < k:
        b = rng.choices(list(pool), weights=list(pool.values()))[0]
        out.append(b)
        del pool[b]
    return out


def ask(model: str, question: str, cfg: dict) -> dict:
    rng = random.Random()
    idx = _model_index.setdefault(model, len(_model_index))
    brands_all = demo_brands(cfg)
    if brands_all is BRANDS:
        profile = PROFILES[idx % len(PROFILES)]
    else:  # invent a stable "taste" per model so models differ in the demo
        r = random.Random(f"{model}|{cfg['category']}")
        profile = {"weights": {b: r.choice([0.5, 1, 3, 6]) for b in brands_all}, "p_none": r.choice([0.1, 0.5])}
    weights = {b: 0.5 for b in brands_all} | profile["weights"]
    for word, boost in (BOOSTS.items() if brands_all is BRANDS else []):
        if word in question.lower():
            for b, w in boost.items():
                weights[b] = weights.get(b, 0) + w
    brands = _pick(rng, weights, rng.randint(3, 5))
    lines = ["[DEMO DATA]"]
    if rng.random() < profile["p_none"]:
        lines.append("There isn't one best option. It depends on your caffeine tolerance and taste.\n")
        lines += [f"- **{b}**: {rng.choice(REASONS)}." for b in brands[:-1]]
    else:
        lines.append(f"**My pick: {brands[0]}.** It has {rng.choice(REASONS)}.\n\nAlso good:")
        lines += [f"- **{b}**: {rng.choice(REASONS)}." for b in brands[1:-1]]
    last = brands[-1]
    if rng.random() < 0.3:
        lines.append(f"\nAvoid {last} if you are sensitive to caffeine.")
    else:
        lines.append(f"\n{last} is also widely available.")
    used = rng.random() > 0.03
    sources = [{"url": u, "title": ""} for u in rng.sample(SITES, rng.randint(2, 4))]
    return {
        "answer_text": "\n".join(lines),
        "sources": sources if used else [],
        "search_used": used,
        "search_count": rng.randint(1, 3) if used else 0,
        "input_tokens": 0,
        "output_tokens": 0,
        "model_version": f"DEMO-{model}",
        "location_applied": True,
        "raw_response": {"demo": True},
    }
