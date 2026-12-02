"""What an audit takes, validated once at the start of the run."""
from __future__ import annotations

from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from aeo_analyzer.config import DEFAULT_MODELS, MAX_COMPETITORS, MAX_PROMPTS, MAX_SAMPLES, provider_of
from aeo_analyzer.matching import normalize_domain

_BRAND_PROPERTIES: dict[str, Any] = {
    "name": {"type": "string", "description": "The brand as people write it, e.g. 'HubSpot'."},
    "domain": {"type": "string", "description": "Its website domain, e.g. 'hubspot.com'."},
    "aliases": {
        "type": "array",
        "items": {"type": "string"},
        "description": "Other names that count as a mention, e.g. product names ('HubSpot CRM').",
    },
}
_BRAND_SCHEMA: dict[str, Any] = {"type": "object", "properties": _BRAND_PROPERTIES, "required": ["name", "domain"]}

# Tool argument types: the JSON Schema an MCP client sees for each argument.
BrandArg = Annotated[dict, Field(description="The brand you are auditing.", json_schema_extra=_BRAND_SCHEMA)]
CompetitorsArg = Annotated[
    list,
    Field(
        description=f"Competitor brands to compare against (up to {MAX_COMPETITORS}).",
        json_schema_extra={"items": _BRAND_SCHEMA},
    ),
]
PromptsArg = Annotated[
    list[str],
    Field(description=f"Buying-intent questions to ask, as a buyer would type them (up to {MAX_PROMPTS})."),
]
ModelsArg = Annotated[
    list[str],
    Field(description="Models to ask, as provider/model. Defaults to one model each from OpenAI, Anthropic and Google."),
]
SamplesArg = Annotated[
    int,
    Field(description=f"Times each model answers each prompt (1-{MAX_SAMPLES}); answers vary, so 3 gives a steadier rate."),
]


class Brand(BaseModel):
    """A tracked brand: its name, domain, and other names that count as a mention."""

    model_config = ConfigDict(extra="ignore")
    name: str = Field(min_length=1)
    domain: str = Field(min_length=3)
    aliases: list[str] = []

    @field_validator("name")
    @classmethod
    def _strip(cls, value: str) -> str:
        return value.strip()

    @field_validator("domain")
    @classmethod
    def _domain(cls, value: str) -> str:
        domain = normalize_domain(value)
        if "." not in domain:
            raise ValueError(f"{value!r} is not a domain, like 'hubspot.com'")
        return domain

    @field_validator("aliases")
    @classmethod
    def _aliases(cls, value: list[str]) -> list[str]:
        return [a.strip() for a in value if a and a.strip()]


class AuditRequest(BaseModel):
    """A whole audit request, with defaults filled in."""

    brand: Brand
    competitors: list[Brand] = Field(default_factory=list, max_length=MAX_COMPETITORS)
    prompts: list[str] = Field(min_length=1, max_length=MAX_PROMPTS)
    models: list[str] = Field(default_factory=lambda: list(DEFAULT_MODELS), min_length=1, max_length=6)
    samples: int = Field(default=3, ge=1, le=MAX_SAMPLES)
    web_search: bool = True

    @field_validator("prompts")
    @classmethod
    def _prompts(cls, value: list[str]) -> list[str]:
        cleaned = list(dict.fromkeys(" ".join(p.split()) for p in value if p and p.strip()))
        if not cleaned:
            raise ValueError("give at least one prompt")
        too_long = [p for p in cleaned if len(p) > 500]
        if too_long:
            raise ValueError(f"prompts are up to 500 characters; {too_long[0][:60]!r}... is longer")
        return cleaned

    @field_validator("models")
    @classmethod
    def _models(cls, value: list[str]) -> list[str]:
        cleaned = list(dict.fromkeys(m.strip() for m in value if m and m.strip()))
        for model in cleaned:
            provider_of(model)
        return cleaned
