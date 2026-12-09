"""The audit: ask every model every prompt N times, read each answer, report.

    prepare          validate the request, check API keys           1 step
    ask + extract    per prompt x model x sample, in parallel       2 steps each
    report           aggregate in code (no step: pure and cheap)

Each answer is its own checkpointed step with a stable key, so a worker
restart resumes at the next missing answer and never pays for one twice.
A model that keeps failing costs its own answers, not the run: failures are
recorded and the report says how much was collected.
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone

from agnt5 import FunctionContext, WorkflowContext, function, workflow

from aeo_analyzer.config import DEFAULT_MODELS, EXTRACT_CONCURRENCY, PROVIDER_CONCURRENCY, missing_keys, provider_of
from aeo_analyzer.extract import extract_positioning
from aeo_analyzer.inputs import AuditRequest, BrandArg, CompetitorsArg, ModelsArg, PromptsArg, SamplesArg
from aeo_analyzer.providers import ask_model
from aeo_analyzer.report import build_report


@function
async def prepare_audit(ctx: FunctionContext, request: dict) -> dict:
    """Validate the request and check every provider's key before any spend.

    Default models whose provider has no key are skipped and listed in the
    report; a model the caller named without its key fails the run."""
    skipped: list[str] = []
    if not request.get("models"):
        available = [m for m in DEFAULT_MODELS if not missing_keys([m])]
        skipped = [m for m in DEFAULT_MODELS if m not in available]
        if not available:
            raise ValueError(
                "No provider API key is set. Set at least one of OPENAI_API_KEY, ANTHROPIC_API_KEY "
                "or GEMINI_API_KEY where the worker runs (.env for agnt5 dev), then restart it."
            )
        request = {**request, "models": available}
    audit = AuditRequest.model_validate(request)
    missing = missing_keys(audit.models)
    if missing:
        raise ValueError(
            "Missing API keys for " + ", ".join(missing) + ". Set them where the worker runs "
            "(.env for agnt5 dev) and restart it, or leave those models out."
        )
    return {**audit.model_dump(), "skipped_models": skipped}


async def _now(*_: object) -> str:
    """The current UTC time, checkpointed by the step that calls it."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@workflow
async def run_aeo_audit(
    ctx: WorkflowContext,
    brand: BrandArg,
    prompts: PromptsArg,
    competitors: CompetitorsArg = None,
    models: ModelsArg = None,
    samples: SamplesArg = 3,
    web_search: bool = True,
) -> dict:
    """Run an AEO audit: ask OpenAI, Claude and Gemini (with web search) each
    buying-intent prompt several times, then report how often each brand is
    mentioned, cited and recommended, which sources the answers rely on, and
    where competitors appear without you. Takes a few minutes for 20 prompts."""
    request = {"brand": brand, "prompts": prompts, "competitors": competitors or [], "samples": samples, "web_search": web_search}
    if models:
        request["models"] = models
    audit = await ctx.step(prepare_audit, request=request, key="prepare")
    started_at = await ctx.step("started_at", _now)

    brands = [audit["brand"], *audit["competitors"]]
    brand_names = [b["name"] for b in brands]
    tasks = [
        (p, model, s)
        for p in range(len(audit["prompts"]))
        for model in audit["models"]
        for s in range(audit["samples"])
    ]
    total = len(tasks)
    done = 0
    ctx.progress(0, total=total, message=f"Asking {len(audit['models'])} models {len(audit['prompts'])} prompts × {audit['samples']}")

    asking = {provider_of(m): asyncio.Semaphore(PROVIDER_CONCURRENCY) for m in audit["models"]}
    reading = asyncio.Semaphore(EXTRACT_CONCURRENCY)

    async def observe(p: int, model: str, s: int) -> dict:
        nonlocal done
        prompt = audit["prompts"][p]
        tag = f"{model}:{p}:{s}"
        async with asking[provider_of(model)]:
            try:
                answer = await ctx.step(ask_model, model=model, prompt=prompt, web_search=audit["web_search"], key=f"ask:{tag}")
            except Exception as error:  # retries exhausted: record it, keep the run going
                answer = {"status": "failed", "error": str(error)[:500], "model": model}
        extraction = None
        if answer.get("status") == "answered":
            async with reading:
                try:
                    extraction = await ctx.step(
                        extract_positioning, prompt=prompt, answer=answer["text"], brands=brand_names, key=f"extract:{tag}"
                    )
                except Exception:  # the mention and citation evidence still counts
                    extraction = None
        done += 1
        ctx.progress(done, total=total, message=f"{done}/{total} answers · last: {model.split('/', 1)[1]}, prompt {p + 1}")
        return {"prompt_index": p, "model": model, "sample": s, "answer": answer, "extraction": extraction}

    observations = await ctx.parallel(*[observe(p, m, s) for p, m, s in tasks])
    finished_at = await ctx.step("finished_at", _now)
    ctx.progress(total, total=total, message="Building the report")
    return build_report(audit, observations, started_at, finished_at)
