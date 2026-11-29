"""Anthropic Messages API with the server-side web search tool.
Docs: https://platform.claude.com/docs/en/agents-and-tools/tool-use/web-search-tool"""
from __future__ import annotations

from anthropic import Anthropic

from aivis.providers import dedupe

_client = None


def ask(model: str, question: str, cfg: dict) -> dict:
    global _client
    _client = _client or Anthropic(max_retries=0)
    msg = _client.messages.create(
        model=model,
        max_tokens=cfg["max_output_tokens"],
        messages=[{"role": "user", "content": question}],
        tools=[{"type": "web_search_20250305", "name": "web_search", "max_uses": 5,
                "user_location": {"type": "approximate", "country": cfg["location"]["country"]}}],
    )
    # Claude often writes "Let me search..." before searching. The answer is the text
    # AFTER the last search result block, so we skip that narration.
    blocks = msg.content
    last_result = max((i for i, b in enumerate(blocks) if b.type == "web_search_tool_result"), default=-1)
    text_blocks = [b for b in blocks[last_result + 1:] if b.type == "text"]
    sources = []
    for b in text_blocks:
        for c in getattr(b, "citations", None) or []:
            if getattr(c, "url", None):
                sources.append({"url": c.url, "title": c.title})
    stu = getattr(msg.usage, "server_tool_use", None)
    searches = getattr(stu, "web_search_requests", 0) if stu else 0
    return {
        "answer_text": "".join(b.text for b in text_blocks).strip(),
        "sources": dedupe(sources),
        "search_used": searches > 0,
        "search_count": searches,
        "input_tokens": msg.usage.input_tokens,
        "output_tokens": msg.usage.output_tokens,
        "model_version": msg.model,
        "location_applied": True,
        "raw_response": msg.model_dump(mode="json"),
    }
