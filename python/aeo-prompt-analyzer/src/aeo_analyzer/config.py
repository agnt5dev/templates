"""Audit settings: which models answer, how many at once, and the limits a
single audit stays inside.

Change a default here or override it with an environment variable; nothing
else in the package hardcodes a model name.
"""
from __future__ import annotations

import os

#: One model per provider: the model a buyer most likely meets in that
#: provider's own assistant. Repeated samples, not extra models, are what
#: make a mention rate trustworthy.
DEFAULT_MODELS: list[str] = [
    os.environ.get("AEO_OPENAI_MODEL", "openai/gpt-6-luna"),
    os.environ.get("AEO_ANTHROPIC_MODEL", "anthropic/claude-sonnet-5-5"),
    os.environ.get("AEO_GOOGLE_MODEL", "google/gemini-4-hydrogen"),
]

#: Reads each answer for ranking and sentiment. No web search, so it is cheap.
EXTRACTOR_MODEL = os.environ.get("AEO_EXTRACTOR_MODEL", "openai/gpt-6-luna")

#: Drafts buying-intent prompts for suggest_prompts.
SUGGESTER_MODEL = os.environ.get("AEO_SUGGESTER_MODEL", "openai/gpt-6-luna")

#: Anthropic doesn't attach source URLs to Claude's web-search answers, so
#: Claude is asked to link its sources inline, the way OpenAI answers already
#: arrive. Remove this once Claude's answers come back with citations.
LINK_SOURCES_PROVIDERS = frozenset({"anthropic"})
LINK_SOURCES_PROMPT = (
    "When your answer uses information from web search, cite each page you relied on as an inline "
    "Markdown link to its URL."
)

#: Answers in flight per provider. Web-search calls take 20-90 s, so this
#: sets how long an audit takes; raise it if your rate limits allow.
PROVIDER_CONCURRENCY = int(os.environ.get("AEO_PROVIDER_CONCURRENCY", "4"))
EXTRACT_CONCURRENCY = int(os.environ.get("AEO_EXTRACT_CONCURRENCY", "8"))

MAX_PROMPTS = 50
MAX_SAMPLES = 5
MAX_COMPETITORS = 10

#: The API key each provider prefix needs (any one of them).
PROVIDER_KEYS: dict[str, tuple[str, ...]] = {
    "openai": ("OPENAI_API_KEY",),
    "anthropic": ("ANTHROPIC_API_KEY",),
    "google": ("GOOGLE_API_KEY", "GEMINI_API_KEY"),
    "gemini": ("GOOGLE_API_KEY", "GEMINI_API_KEY"),
}


def provider_of(model: str) -> str:
    """'openai/gpt-6-luna' -> 'openai'."""
    if "/" not in model:
        raise ValueError(f"Model {model!r} needs a provider prefix, like 'openai/gpt-6-luna'.")
    return model.split("/", 1)[0].strip().lower()


def missing_keys(models: list[str]) -> list[str]:
    """The providers among `models` whose API key is not set."""
    missing = []
    for provider in dict.fromkeys(provider_of(m) for m in models):
        names = PROVIDER_KEYS.get(provider)
        if names is None:
            raise ValueError(f"Unsupported provider {provider!r}. Use openai, anthropic or google.")
        if not any(os.environ.get(name) for name in names):
            missing.append(f"{provider} ({' or '.join(names)})")
    return missing
