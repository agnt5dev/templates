"""Deterministic evidence: which brands an answer names, which pages it cites.

Mentions and citations are kept apart. A brand is *mentioned* when its name,
an alias or its domain appears in the answer's prose; it is *cited* when the
answer links a page on its domain or a subdomain. A link's own text (a
citation pill like "[hubspot.com](https://...)") is a citation, not a
mention.

The brand-boundary rules follow OpenSEO's aiVisibilityMatching.ts
(github.com/every-app/open-seo, MIT, Copyright (c) Every App): URLs and email
addresses are not mentions, and a name must not be part of a longer word.
A generic brand name ("Notion", "Close") can still match ordinary prose;
aliases and the domain are the way to be precise.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

_MARKDOWN_LINK = re.compile(r"\[([^\]\n]*)\]\((https?://[^\s)]+)\)")
_BARE_URL = re.compile(r"(?:https?://|www\.)[^\s<>()\[\]]+", re.IGNORECASE)
_EMAIL = re.compile(r"[\w.%+-]+@[\w.-]+\.[^\W\d_]{2,}", re.UNICODE)
_TRACKING_PARAMS = re.compile(r"^(utm_\w+|gclid|fbclid|msclkid|mc_cid|mc_eid|ref|ref_src)$", re.IGNORECASE)
_DOMAINISH = re.compile(r"^[\w.-]+\.[a-z]{2,}(/\S*)?$", re.IGNORECASE)


@dataclass(frozen=True)
class Citation:
    url: str
    domain: str


def _blank(match: re.Match) -> str:
    return " " * len(match.group(0))


def _prose(text: str) -> str:
    """The answer with links, URLs and emails blanked out, same length, so
    span offsets still address the original text."""

    def link(match: re.Match) -> str:
        label = match.group(1).strip()
        # "[hubspot.com](...)" is a citation pill: blank all of it. A label
        # in words ("[HubSpot's pricing](...)") stays prose.
        if not label or _DOMAINISH.match(label):
            return " " * len(match.group(0))
        return "[" + match.group(1) + "]" + " " * (len(match.group(0)) - len(match.group(1)) - 2)

    text = _MARKDOWN_LINK.sub(link, text)
    text = _BARE_URL.sub(_blank, text)
    return _EMAIL.sub(_blank, text)


def _is_word_char(char: str) -> bool:
    return char.isalnum() or char == "_" or unicodedata.category(char).startswith("M")


def mention_spans(text: str, names: list[str]) -> list[tuple[int, int]]:
    """Where any of `names` appears in `text` as a whole word, as (start, end)
    offsets; overlapping matches keep the longest. Case is ignored, except for
    one-letter names such as X, where "x" in "5 x 3" is not the brand."""
    prose = unicodedata.normalize("NFC", _prose(text))
    found: set[tuple[int, int]] = set()
    for name in dict.fromkeys(n.strip() for n in names):
        if not name:
            continue
        pattern = re.escape(unicodedata.normalize("NFC", name)).replace(r"\ ", r"\s+")
        flags = 0 if len(name) == 1 else re.IGNORECASE
        for match in re.finditer(pattern, prose, flags):
            start, end = match.span()
            before = prose[start - 1] if start > 0 else " "
            after = prose[end] if end < len(prose) else " "
            if not _is_word_char(before) and not _is_word_char(after):
                found.add((start, end))
    spans = sorted(found, key=lambda s: (s[0], -s[1]))
    kept: list[tuple[int, int]] = []
    for span in spans:
        if not any(o[0] <= span[0] and o[1] >= span[1] for o in kept):
            kept.append(span)
    return kept


def normalize_domain(value: str) -> str:
    """'https://www.HubSpot.com/x' or 'www.hubspot.com' -> 'hubspot.com'.
    A string that isn't a URL, such as the product name '[24]7.ai', has no
    domain: urlsplit raises on it, and a crash here would lose a finished audit."""
    value = value.strip().lower()
    if "://" not in value:
        value = "http://" + value
    try:
        host = urlsplit(value).hostname or ""
    except ValueError:
        return ""
    return host[4:] if host.startswith("www.") else host


def owns_domain(host: str, domain: str) -> bool:
    """True for the domain itself and its subdomains, never for a lookalike
    such as hubspot.com.evil.example."""
    host, domain = normalize_domain(host), normalize_domain(domain)
    return bool(domain) and (host == domain or host.endswith("." + domain))


def _clean_url(url: str) -> str:
    parts = urlsplit(url.rstrip(".,;:!?'\""))
    query = urlencode([(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if not _TRACKING_PARAMS.match(k)])
    return urlunsplit((parts.scheme.lower(), (parts.hostname or "").lower(), parts.path or "/", query, ""))


def extract_citations(text: str, extra_urls: list[str] | None = None) -> list[Citation]:
    """Every http(s) page the answer links, in order of first appearance,
    without tracking parameters or fragments, each once."""
    urls = [m.group(2) for m in _MARKDOWN_LINK.finditer(text)]
    urls += [m.group(0) for m in _BARE_URL.finditer(_MARKDOWN_LINK.sub(_blank, text))]
    urls += extra_urls or []
    seen: dict[str, Citation] = {}
    for raw in urls:
        if raw.lower().startswith("www."):
            raw = "https://" + raw
        if not raw.lower().startswith(("http://", "https://")):
            continue
        try:
            url = _clean_url(raw)
        except ValueError:
            continue
        domain = normalize_domain(url)
        if domain and url not in seen:
            seen[url] = Citation(url=url, domain=domain)
    return list(seen.values())


def brand_names(brand: dict) -> list[str]:
    """The strings that count as naming a brand: name, aliases, domain."""
    return [brand["name"], *brand.get("aliases", []), brand["domain"]]


def match_brand(text: str, citations: list[Citation], brand: dict) -> dict:
    spans = mention_spans(text, brand_names(brand))
    return {
        "mentioned": bool(spans),
        "cited": any(owns_domain(c.domain, brand["domain"]) for c in citations),
        "first_mention": spans[0][0] if spans else None,
    }


def rank_in(recommended: list[str], brand: dict) -> int | None:
    """The brand's 1-based place in an answer's recommendation list."""
    for index, item in enumerate(recommended, start=1):
        if mention_spans(item, brand_names(brand)) or owns_domain(item, brand["domain"]):
            return index
    return None
