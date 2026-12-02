"""Ask one model one prompt, the way a buyer would, and keep the evidence.

Every provider goes through AGNT5's `lm.generate` with its built-in web
search, and each answer is its own checkpointed step: the full answer text,
its links and the searches the model ran are in the step's output in Studio,
and a resumed run never asks again for an answer it already has.
"""
from __future__ import annotations

import json
import time

from agnt5 import FunctionContext, function, lm
from agnt5.lm import BuiltInTool

from aeo_analyzer.config import LINK_SOURCES_PROMPT, LINK_SOURCES_PROVIDERS, provider_of
from aeo_analyzer.matching import extract_citations

#: Errors that will fail the same way again: no retry, so no extra spend.
_PERMANENT = ("(400)", "(401)", "(402)", "(403)", "(404)", "invalid x-api-key", "must be set", "Invalid configuration")


def _is_permanent(error: Exception) -> bool:
    return any(marker in str(error) for marker in _PERMANENT)


def _search_queries(tool_calls: list | None) -> tuple[bool | None, list[str]]:
    """Whether the model searched the web, and the queries it ran, from the
    provider's tool calls. None when the provider reports no tool calls, so
    'did not search' and 'did not say' stay apart."""
    if not tool_calls:
        return None, []
    searched = False
    queries: list[str] = []
    for call in tool_calls:
        name = str(call.get("name") or call.get("function", {}).get("name") or "")
        if "search" not in name.lower():
            continue
        searched = True
        arguments = call.get("arguments")
        if isinstance(arguments, str):
            try:
                arguments = json.loads(arguments or "{}")
            except ValueError:
                arguments = {}
        arguments = arguments if isinstance(arguments, dict) else {}
        action = arguments.get("action") if isinstance(arguments.get("action"), dict) else arguments
        for key in ("queries", "query"):
            value = action.get(key)
            for query in value if isinstance(value, list) else [value]:
                if isinstance(query, str) and query.strip() and query.strip() not in queries:
                    queries.append(query.strip())
    return searched, queries[:20]


def _source_urls(citations: list | None) -> list[str]:
    """URLs of the sources the provider returned with the answer. Gemini sends
    Google redirect URLs with the page's domain as the title, so those count
    as the domain's home page."""
    urls = []
    for citation in citations or []:
        url, title = citation.url or "", (citation.title or "").strip().lower()
        if "grounding-api-redirect" in url:
            if title and "." in title and " " not in title:
                urls.append(f"https://{title}/")
        elif url:
            urls.append(url)
    return urls


@function(retries=3, backoff="exponential", timeout_ms=240_000)
async def ask_model(ctx: FunctionContext, model: str, prompt: str, web_search: bool = True) -> dict:
    """Ask `model` the buyer's question and return the answer with its
    citations: the pages the answer links plus the sources the provider
    returns. No system prompt, so the answer is the model's own, except a
    one-line request to link sources for providers that return none (see
    config.LINK_SOURCES_PROVIDERS)."""
    started = time.monotonic()
    link_sources = web_search and provider_of(model) in LINK_SOURCES_PROVIDERS
    try:
        response = await lm.generate(
            model=model,
            prompt=prompt,
            system_prompt=LINK_SOURCES_PROMPT if link_sources else None,
            built_in_tools=[BuiltInTool.WEB_SEARCH] if web_search else None,
        )
    except Exception as error:  # noqa: BLE001 - provider errors arrive as ValueError
        if _is_permanent(error):
            ctx.logger.warning("%s refused the prompt: %s", model, error)
            return {"status": "failed", "error": str(error)[:500], "model": model, "permanent": True}
        raise  # rate limit, timeout, 5xx: the platform retries with backoff

    text = (response.text or "").strip()
    searched, queries = _search_queries(response.tool_calls)
    rust = getattr(response, "_rust_response", None)
    usage = response.usage
    result = {
        "status": "answered" if text else "no_answer",
        "model": model,
        "model_returned": getattr(rust, "model", None) or model.split("/", 1)[1],
        "text": text,
        "citations": [c.url for c in extract_citations(text, _source_urls(response.citations))],
        "searched": searched,
        "asked_to_link_sources": link_sources,
        "queries": queries,
        "usage": {
            "input_tokens": getattr(usage, "prompt_tokens", 0) or 0,
            "output_tokens": getattr(usage, "completion_tokens", 0) or 0,
        },
        "latency_ms": int((time.monotonic() - started) * 1000),
    }
    ctx.logger.info("%s answered in %d ms with %d citations", model, result["latency_ms"], len(result["citations"]))
    return result
