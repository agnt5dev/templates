"""Turn collected answers into the audit report. Pure functions, no I/O.

Definitions (every rate counts answered responses only; coverage says how
many that is):

- mention rate   answers that mention the brand / answered
- citation rate  answers that cite a page on the brand's domain / answered
- share of voice answers mentioning the brand / answers mentioning any
                 tracked brand, summed over tracked brands
- rank           the brand's place in the answer's recommendation list
                 (1 = first); top-3 rate = answers ranking it 1-3 / answered
- sentiment      how answers that mention the brand portray it
"""
from __future__ import annotations

import json
from collections import Counter, defaultdict
from typing import Any

from aeo_analyzer.matching import Citation, match_brand, normalize_domain, owns_domain, rank_in, mention_spans

#: The gateway hands a run's output to the client as structured content only
#: up to 100,000 characters; stay well under it.
MAX_REPORT_CHARS = 90_000

NOTES = [
    "Answers come from each provider's API with web search on. They approximate, but are not, what the "
    "ChatGPT, Claude and Gemini apps show a signed-in user.",
    "AI answers vary between asks; rates are over the samples collected, so treat small differences as noise.",
    "A citation means the answer linked a page on that domain, not that it endorsed the brand.",
    "Citations are the pages an answer links plus the sources its provider returns with it. Claude is "
    "asked to link the pages it used, since its answers come back without sources otherwise.",
    "Rank is the place in the answer's recommendation list, read by a model; mention and citation are matched in code.",
]


def _rate(part: int, whole: int) -> float | None:
    return round(part / whole, 4) if whole else None


def _pct(value: float | None) -> str:
    return "–" if value is None else f"{value * 100:.0f}%"


def _short(model: str) -> str:
    return model.split("/", 1)[-1]


def score_observation(observation: dict, brands: list[dict]) -> dict:
    """One answer's evidence for every tracked brand."""
    answer = observation["answer"]
    text = answer.get("text") or ""
    citations = [Citation(url=u, domain=normalize_domain(u)) for u in answer.get("citations", [])]
    extraction = observation.get("extraction") or {}
    recommended = extraction.get("recommended", [])
    portrayal = extraction.get("portrayal", {})
    per_brand = {}
    for brand in brands:
        match = match_brand(text, citations, brand)
        sentiment = (portrayal.get(brand["name"]) or {}).get("sentiment") if match["mentioned"] else None
        per_brand[brand["name"]] = {
            **match,
            "rank": rank_in(recommended, brand) if extraction else None,
            "sentiment": sentiment,
            "description": (portrayal.get(brand["name"]) or {}).get("description") if match["mentioned"] else None,
        }
    return {"citations": citations, "brands": per_brand, "recommended": recommended}


def _brand_stats(scored: list[dict], name: str, mentions_any: int) -> dict:
    answered = len(scored)
    mentions = sum(1 for s in scored if s["brands"][name]["mentioned"])
    cited = sum(1 for s in scored if s["brands"][name]["cited"])
    ranks = [s["brands"][name]["rank"] for s in scored if s["brands"][name]["rank"]]
    sentiment = Counter(s["brands"][name]["sentiment"] for s in scored if s["brands"][name]["sentiment"])
    return {
        "answered": answered,
        "mentions": mentions,
        "mention_rate": _rate(mentions, answered),
        "citations": cited,
        "citation_rate": _rate(cited, answered),
        "share_of_voice": _rate(mentions, mentions_any),
        "avg_rank": round(sum(ranks) / len(ranks), 2) if ranks else None,
        "top3_rate": _rate(sum(1 for r in ranks if r <= 3), answered),
        "sentiment": {k: sentiment.get(k, 0) for k in ("positive", "neutral", "negative")},
    }


def build_report(request: dict, observations: list[dict], started_at: str, finished_at: str) -> dict:
    """The audit report from every planned observation (answered or not)."""
    own = {**request["brand"], "own": True}
    brands = [own, *({**c, "own": False} for c in request["competitors"])]
    names = [b["name"] for b in brands]
    models = request["models"]
    prompts = request["prompts"]

    answered = [o for o in observations if o["answer"].get("status") == "answered"]
    scored_by_obs = {id(o): score_observation(o, brands) for o in answered}

    coverage: dict[str, Any] = {"planned": len(observations), "by_model": {}}
    for status in ("answered", "no_answer", "failed"):
        coverage[status] = sum(1 for o in observations if o["answer"].get("status") == status)
    for model in models:
        mine = [o for o in observations if o["model"] == model]
        coverage["by_model"][model] = {
            "planned": len(mine),
            **{s: sum(1 for o in mine if o["answer"].get("status") == s) for s in ("answered", "no_answer", "failed")},
            "searched": sum(1 for o in mine if o["answer"].get("searched")),
        }
    coverage["answer_rate"] = _rate(coverage["answered"], coverage["planned"])
    errors = Counter(o["answer"].get("error", "")[:200] for o in observations if o["answer"].get("status") == "failed")
    coverage["errors"] = [{"error": e, "count": n} for e, n in errors.most_common(5) if e]
    coverage["extraction_failed"] = sum(1 for o in answered if not o.get("extraction"))

    def stats_for(subset: list[dict]) -> dict[str, dict]:
        scored = [scored_by_obs[id(o)] for o in subset]
        mentions_any = sum(sum(1 for s in scored if s["brands"][n]["mentioned"]) for n in names)
        return {n: _brand_stats(scored, n, mentions_any) for n in names}

    overall = stats_for(answered)
    per_model = {m: stats_for([o for o in answered if o["model"] == m]) for m in models}
    brand_rows = [
        {
            "name": b["name"],
            "domain": b["domain"],
            "own": b["own"],
            "overall": overall[b["name"]],
            "by_model": {m: per_model[m][b["name"]] for m in models},
        }
        for b in brands
    ]

    prompt_rows = []
    for index, text in enumerate(prompts):
        cells = {}
        for model in models:
            cell_obs = [o for o in answered if o["prompt_index"] == index and o["model"] == model]
            scored = [scored_by_obs[id(o)] for o in cell_obs]
            domains = Counter(d for s in scored for d in dict.fromkeys(c.domain for c in s["citations"]))
            own_ranks = [s["brands"][own["name"]]["rank"] for s in scored if s["brands"][own["name"]]["rank"]]
            cells[model] = {
                "answered": len(scored),
                "mentions": {n: sum(1 for s in scored if s["brands"][n]["mentioned"]) for n in names},
                "own_cited": sum(1 for s in scored if s["brands"][own["name"]]["cited"]),
                "own_best_rank": min(own_ranks) if own_ranks else None,
                "top_domains": [d for d, _ in domains.most_common(3)],
            }
        prompt_rows.append({"index": index, "text": text, "cells": cells})

    domain_answers: Counter = Counter()
    domain_models: dict[str, Counter] = defaultdict(Counter)
    url_answers: Counter = Counter()
    for o in answered:
        s = scored_by_obs[id(o)]
        for domain in dict.fromkeys(c.domain for c in s["citations"]):
            domain_answers[domain] += 1
            domain_models[domain][o["model"]] += 1
        for url in dict.fromkeys(c.url for c in s["citations"]):
            url_answers[url] += 1

    def owner(domain: str) -> str | None:
        return next((b["name"] for b in brands if owns_domain(domain, b["domain"])), None)

    top_domains = [
        {
            "domain": d,
            "answers": n,
            "share": _rate(n, len(answered)),
            "by_model": {m: domain_models[d].get(m, 0) for m in models},
            "brand": owner(d),
        }
        for d, n in domain_answers.most_common(25)
    ]

    # A gap: a competitor is mentioned and the brand is not.
    gap_prompts = []
    for row in prompt_rows:
        for model, cell in row["cells"].items():
            rivals = [n for n in names[1:] if cell["mentions"][n] > 0]
            if cell["answered"] and cell["mentions"][own["name"]] == 0 and rivals:
                gap_prompts.append({"index": row["index"], "text": row["text"], "model": model, "competitors": rivals})
    gap_domains: Counter = Counter()
    for o in answered:
        s = scored_by_obs[id(o)]
        rival_present = any(s["brands"][n]["mentioned"] for n in names[1:])
        if rival_present and not s["brands"][own["name"]]["mentioned"]:
            for domain in dict.fromkeys(c.domain for c in s["citations"]):
                if not owner(domain):
                    gap_domains[domain] += 1

    others: Counter = Counter()
    labels: dict[str, str] = {}
    for o in answered:
        for item in dict.fromkeys(scored_by_obs[id(o)]["recommended"]):
            if any(mention_spans(item, [b["name"], *b.get("aliases", [])]) for b in brands):
                continue
            key = item.casefold()
            labels.setdefault(key, item)
            others[key] += 1

    usage = {}
    for model in models:
        mine = [o["answer"].get("usage") or {} for o in observations if o["model"] == model]
        usage[model] = {
            "input_tokens": sum(u.get("input_tokens", 0) for u in mine),
            "output_tokens": sum(u.get("output_tokens", 0) for u in mine),
        }

    report = {
        "kind": "aeo_report",
        "version": 1,
        "audit": {
            "brand": request["brand"],
            "competitors": request["competitors"],
            "models": models,
            "skipped_models": request.get("skipped_models", []),
            "samples": request["samples"],
            "web_search": request["web_search"],
            "prompts": prompts,
            "started_at": started_at,
            "finished_at": finished_at,
        },
        "coverage": coverage,
        "brands": brand_rows,
        "prompts": prompt_rows,
        "citations": {
            "top_domains": top_domains,
            "top_urls": [{"url": u, "answers": n} for u, n in url_answers.most_common(20)],
        },
        "gaps": {
            "prompts": gap_prompts,
            "domains": [{"domain": d, "answers": n} for d, n in gap_domains.most_common(15)],
        },
        "other_brands": [{"name": labels[k], "answers": n} for k, n in others.most_common(12)],
        "usage": usage,
        "notes": NOTES,
    }
    report["summary_markdown"] = summary_markdown(report)
    return fit(report)


def summary_markdown(report: dict) -> str:
    audit, coverage = report["audit"], report["coverage"]
    own = report["brands"][0]
    models = audit["models"]
    lines = [
        f"## AEO audit: {own['name']}",
        "",
        f"{len(audit['prompts'])} prompts × {len(models)} models × {audit['samples']} samples: "
        f"{coverage['answered']}/{coverage['planned']} answered ({_pct(coverage['answer_rate'])} coverage).",
        "",
        "| Brand | Mention rate | Share of voice | Citation rate | Avg rank | " + " | ".join(_short(m) for m in models) + " |",
        "|---|---|---|---|---|" + "---|" * len(models),
    ]
    for row in report["brands"]:
        o = row["overall"]
        name = f"**{row['name']}**" if row["own"] else row["name"]
        per_model = " | ".join(_pct(row["by_model"][m]["mention_rate"]) for m in models)
        rank = "–" if o["avg_rank"] is None else f"{o['avg_rank']:.1f}"
        lines.append(
            f"| {name} | {_pct(o['mention_rate'])} | {_pct(o['share_of_voice'])} | {_pct(o['citation_rate'])} | {rank} | {per_model} |"
        )
    lines += ["", "Per-model columns are mention rates."]
    sentiment = own["overall"]["sentiment"]
    if any(sentiment.values()):
        lines += [
            "",
            f"**How answers portray {own['name']}:** {sentiment['positive']} positive, "
            f"{sentiment['neutral']} neutral, {sentiment['negative']} negative.",
        ]
    top = report["citations"]["top_domains"][:8]
    if top:
        lines += ["", "**Most-cited domains:** " + ", ".join(
            f"{d['domain']} ({d['answers']})" + (" ← you" if d["brand"] == own["name"] else "") for d in top
        )]
    gaps = report["gaps"]["prompts"]
    if gaps:
        lines += ["", f"**Gaps ({len(gaps)}):** prompts where a competitor appears and {own['name']} never does:"]
        for gap in gaps[:8]:
            lines.append(f"- “{gap['text']}” on {_short(gap['model'])}: {', '.join(gap['competitors'])}")
        if len(gaps) > 8:
            lines.append(f"- …and {len(gaps) - 8} more")
    if report["gaps"]["domains"]:
        lines += ["", "**Sources behind those gaps:** " + ", ".join(
            f"{d['domain']} ({d['answers']})" for d in report["gaps"]["domains"][:6]
        )]
    if report["other_brands"]:
        lines += ["", "**Also recommended, not tracked:** " + ", ".join(
            f"{b['name']} ({b['answers']})" for b in report["other_brands"][:8]
        )]
    if coverage["failed"]:
        lines += ["", f"_{coverage['failed']} answers failed; rates exclude them._"]
    if audit.get("skipped_models"):
        lines += ["", f"_Skipped (no API key set): {', '.join(audit['skipped_models'])}._"]
    return "\n".join(lines)


def fit(report: dict) -> dict:
    """Keep the report under MAX_REPORT_CHARS by trimming detail, most
    expendable first, and say what was trimmed."""
    def size() -> int:
        return len(json.dumps(report, ensure_ascii=False))

    trimmed = []
    steps = [
        ("top URLs", lambda: report["citations"].update(top_urls=report["citations"]["top_urls"][:5])),
        ("per-cell domains", lambda: [c.update(top_domains=[]) for p in report["prompts"] for c in p["cells"].values()]),
        ("gap list", lambda: report["gaps"].update(prompts=report["gaps"]["prompts"][:20])),
        ("domain list", lambda: report["citations"].update(top_domains=report["citations"]["top_domains"][:10])),
        ("prompt grid", lambda: report.update(prompts=[])),
    ]
    for label, step in steps:
        if size() <= MAX_REPORT_CHARS:
            break
        step()
        trimmed.append(label)
    if trimmed:
        report["trimmed"] = trimmed
    return report
