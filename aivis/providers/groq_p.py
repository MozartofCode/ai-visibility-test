"""Groq chat completions with the built-in browser_search tool (gpt-oss models only).
Docs: https://console.groq.com/docs/browser-search
Limits (documented in the report): no location setting, and no structured source list,
so URLs are pulled from executed tool output when present."""
from __future__ import annotations

import re

from groq import Groq

from aivis.providers import dedupe

_client = None
URL_RE = re.compile(r"https?://[^\s\)\]\"'<>]+")


def ask(model: str, question: str, cfg: dict) -> dict:
    global _client
    _client = _client or Groq(max_retries=0)
    resp = _client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": question}],
        tools=[{"type": "browser_search"}],
        max_completion_tokens=cfg["max_output_tokens"],
        reasoning_effort="low",  # Groq's advice: keeps browsing (and input tokens) down
    )
    m = resp.choices[0].message
    tools = getattr(m, "executed_tools", None) or []
    urls = [u for t in tools for u in URL_RE.findall(str(getattr(t, "output", "")))]
    # Skip the search engine's own query URLs (exa.ai/search?q=...): they're searches, not sources.
    sources = [{"url": u, "title": ""} for u in urls if "exa.ai/search" not in u]
    return {
        "answer_text": m.content or "",
        "sources": dedupe(sources),
        "search_used": len(tools) > 0,
        "search_count": len(tools),
        "input_tokens": resp.usage.prompt_tokens,
        "output_tokens": resp.usage.completion_tokens,
        "model_version": resp.model,
        "location_applied": False,
        "raw_response": resp.model_dump(mode="json"),
    }
