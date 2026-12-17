"""Run the rules over a deck and return findings."""

from __future__ import annotations

from dataclasses import dataclass

from ._config import Config
from ._html import parse
from ._rules import MAX_HITS, RULES

__all__ = ["Finding", "detect", "is_deck", "KNOWN"]

KNOWN = {r.id: r.defaults for r in RULES}


@dataclass(frozen=True)
class Finding:
    rule: str
    category: str
    line: int
    match: str
    message: str


def is_deck(html: str) -> bool:
    """True when the page has at least three slides (``.slide`` elements or ``<section>``s)."""
    return len(parse(html).slides) >= 3


def detect(html: str, config: Config | None = None) -> list[Finding]:
    config = config or Config()
    deck = parse(html)
    out: list[Finding] = []
    for r in RULES:
        if r.id in config.ignore:
            continue
        params = {k: config.param(r.id, k, v) for k, v in r.defaults.items()}
        for line, match in r.check(deck, params)[:MAX_HITS]:
            out.append(Finding(r.id, r.category, line, match, r.message))
    out.sort(key=lambda f: (f.line, f.rule))
    return out
