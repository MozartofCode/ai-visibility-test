"""Prices in USD, copied from the official pricing pages on 2026-11-29.

If you change models in config.yaml, add them here. Unknown models raise an error
on purpose: we never want to run without knowing the cost.
  OpenAI:    https://developers.openai.com/api/docs/pricing
  Anthropic: https://platform.claude.com/docs/en/about-claude/pricing
  Groq:      https://console.groq.com/docs/models
"""
from __future__ import annotations

PRICES = {
    # model: $ per 1M input tokens, $ per 1M output tokens, $ per web search
    "gpt-6.2-sol":         {"in": 2.00, "out": 10.00, "search": 0.01},
    "claude-sonnet-5-5":   {"in": 2.00, "out": 10.00, "search": 0.01},
    "claude-haiku-5-5":    {"in": 0.10, "out": 0.50,  "search": 0.01},  # <=100k-token prompts
    "openai/gpt-oss-120b": {"in": 0.15, "out": 0.60,  "search": 0.0},   # search price not published
    "mock":                {"in": 0.0,  "out": 0.0,   "search": 0.0},
}


def price_for(model: str) -> dict:
    if model not in PRICES:
        raise SystemExit(f"No price for '{model}'. Add it to aivis/pricing.py from the official page.")
    return PRICES[model]


def cost_usd(model: str, input_tokens: int, output_tokens: int, searches: int) -> float:
    p = price_for(model)
    return input_tokens / 1e6 * p["in"] + output_tokens / 1e6 * p["out"] + searches * p["search"]


def worst_case_guess(model: str, max_output_tokens: int) -> float:
    """Pessimistic cost of one call before we have real data: search results can add
    tens of thousands of input tokens, so assume 30k input, full output, 5 searches."""
    return cost_usd(model, 30_000, max_output_tokens, 5)


def typical_guess(model: str) -> float:
    """Typical cost of one web-search answer, from our real pilot (~14k input tokens incl.
    search results, ~800 output tokens, 1-2 searches). Used for estimates before any pilot."""
    return cost_usd(model, 14_000, 800, 1.5)
