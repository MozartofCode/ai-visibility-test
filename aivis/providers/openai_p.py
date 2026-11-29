"""OpenAI Responses API with the built-in web_search tool.
Docs: https://developers.openai.com/api/docs/guides/tools-web-search"""
from __future__ import annotations

from openai import OpenAI

from aivis.providers import dedupe

_client = None


def ask(model: str, question: str, cfg: dict) -> dict:
    global _client
    _client = _client or OpenAI(max_retries=0)  # we do our own, visible retries
    resp = _client.responses.create(
        model=model,
        input=question,  # the question exactly as written, no system prompt
        tools=[{"type": "web_search",
                "user_location": {"type": "approximate", "country": cfg["location"]["country"]}}],
        max_output_tokens=cfg["max_output_tokens"],
    )
    sources, searches = [], 0
    for item in resp.output:
        if item.type == "web_search_call":
            searches += 1
        if item.type == "message":
            for part in item.content:
                for a in getattr(part, "annotations", None) or []:
                    if a.type == "url_citation":
                        sources.append({"url": a.url, "title": a.title})
    return {
        "answer_text": resp.output_text,
        "sources": dedupe(sources),
        "search_used": searches > 0,
        "search_count": searches,
        "input_tokens": resp.usage.input_tokens,
        "output_tokens": resp.usage.output_tokens,
        "model_version": resp.model,
        "location_applied": True,
        "raw_response": resp.model_dump(mode="json"),
    }
