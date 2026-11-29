"""Every provider exposes ask(model, question, cfg) and returns the same dict shape:

  answer_text, sources [{url, title}], search_used, search_count,
  input_tokens, output_tokens, model_version, location_applied, raw_response

Keeping the shape identical is what lets the rest of the pipeline ignore which API answered.
"""
from __future__ import annotations


def get_provider(name: str):
    if name == "openai":
        from aivis.providers import openai_p as p
    elif name == "anthropic":
        from aivis.providers import anthropic_p as p
    elif name == "groq":
        from aivis.providers import groq_p as p
    elif name == "mock":
        from aivis.providers import mock_p as p
    else:
        raise SystemExit(f"Unknown provider: {name}")
    return p


def dedupe(sources: list[dict]) -> list[dict]:
    seen, out = set(), []
    for s in sources:
        if s.get("url") and s["url"] not in seen:
            seen.add(s["url"])
            out.append(s)
    return out
