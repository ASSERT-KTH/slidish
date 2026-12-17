"""Rules: each one is a design tell of Claude-made HTML slide decks.

A rule takes a parsed :class:`~slidish._html.Deck` and its parameters and returns
``(line, match)`` hits. Every rule here was kept because, on the labeled corpus
(``corpus/``), it fires on Claude decks far more often than on human decks; the README
lists the measured rates. ``message`` says what the tell is and what to do instead, so
Claude can act on it.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from ._html import CssRule, Deck

__all__ = ["Rule", "RULES", "Hit", "MAX_HITS"]

Hit = tuple[int, str]
Check = Callable[[Deck, dict[str, Any]], list[Hit]]

# A rule reports at most this many locations per file: the tell matters, not its count.
MAX_HITS = 5


@dataclass(frozen=True)
class Rule:
    id: str
    category: str
    message: str
    check: Check
    defaults: dict[str, Any]


RULES: list[Rule] = []


def rule(rule_id: str, category: str, message: str, **defaults: Any) -> Callable[[Check], Check]:
    def deco(fn: Check) -> Check:
        RULES.append(Rule(rule_id, category, message, fn, dict(defaults)))
        return fn

    return deco


def _em(v: str, base_px: float = 16.0) -> float | None:
    """A CSS length as em (px converted against ``base_px``); None if not a length."""
    m = re.fullmatch(r"(-?\d*\.?\d+)(em|rem|px)?", v.strip())
    if not m:
        return None
    n = float(m.group(1))
    if m.group(2) == "px":
        return n / base_px
    return n if m.group(2) else None


def _where(r: CssRule, prop: str, value: str) -> str:
    where = r.selector or 'style=""'
    return f"{where} {{{prop}: {value[:60]}}}"


def _decl_hits(deck: Deck, pred: Callable[[CssRule], tuple[str, str] | None]) -> list[Hit]:
    hits = []
    for r in deck.css:
        found = pred(r)
        if found:
            hits.append((r.line, _where(r, *found)))
    return hits


def _at_least(hits: list[Hit], k: int) -> list[Hit]:
    return hits if len(hits) >= k else []


# --- typography -----------------------------------------------------------------------


@rule(
    "eyebrow-label",
    "typography",
    "Small uppercase, widely letter-spaced 'eyebrow' label above titles: the signature "
    "kicker of Claude slides. Drop it, or fold the section name into the title.",
    min_spacing_em=0.06,
)
def eyebrow_label(deck: Deck, p: dict[str, Any]) -> list[Hit]:
    def pred(r: CssRule) -> tuple[str, str] | None:
        ls = r.get("letter-spacing")
        if r.get("text-transform") != "uppercase" or not ls:
            return None
        em = _em(ls)
        return ("letter-spacing", ls) if em is not None and em >= p["min_spacing_em"] else None

    return _decl_hits(deck, pred)


@rule(
    "tight-heavy-headline",
    "typography",
    "Extra-bold headlines with negative letter-spacing (font-weight 700-900, "
    "letter-spacing -0.02em): the stock 'modern landing page' headline. Set headlines at "
    "normal tracking and a weight that fits the typeface.",
)
def tight_heavy_headline(deck: Deck, p: dict[str, Any]) -> list[Hit]:
    def pred(r: CssRule) -> tuple[str, str] | None:
        w, ls = r.get("font-weight"), r.get("letter-spacing")
        if w in ("700", "800", "900", "bold", "bolder") and ls and ls.startswith("-"):
            return ("letter-spacing", f"{ls}; font-weight: {w}")
        return None

    return _decl_hits(deck, pred)


_STOCK_FONTS = (
    "inter", "space grotesk", "jetbrains mono", "ibm plex", "fraunces", "dm sans", "dm mono",
    "plus jakarta sans", "instrument serif", "manrope", "outfit", "sora", "geist",
)  # fmt: skip


@rule(
    "stock-webfont",
    "typography",
    "Stock 'tasteful default' Google Fonts pairing (Inter, Space Grotesk, JetBrains Mono, "
    "IBM Plex, Fraunces, DM Sans ...). Choose a typeface for this talk's subject and venue.",
)
def stock_webfont(deck: Deck, p: dict[str, Any]) -> list[Hit]:
    hits = []
    for m in re.finditer(r"fonts\.googleapis\.com/css2?\?([^\"'>)]+)", deck.source):
        fams = [f.replace("+", " ").lower() for f in re.findall(r"family=([^:&]+)", m.group(1))]
        found = [f for f in fams if f.startswith(_STOCK_FONTS)]
        if found:
            hits.append((deck.source.count("\n", 0, m.start()) + 1, ", ".join(found)))
    return hits


@rule(
    "fluid-clamp-type",
    "typography",
    "Font sizes written as clamp(min, vw, max): responsive-web boilerplate on a "
    "fixed-ratio slide. Size type for the slide canvas.",
    min=4,
)
def fluid_clamp_type(deck: Deck, p: dict[str, Any]) -> list[Hit]:
    def pred(r: CssRule) -> tuple[str, str] | None:
        v = r.get("font-size")
        return ("font-size", v) if v and v.startswith("clamp(") else None

    return _at_least(_decl_hits(deck, pred), p["min"])


# --- colour ---------------------------------------------------------------------------

_TAILWIND = {
    "#0f172a", "#1e293b", "#334155", "#475569", "#64748b", "#94a3b8", "#cbd5e1", "#e2e8f0",
    "#f1f5f9", "#f8fafc", "#111827", "#1f2937", "#374151", "#4b5563", "#6b7280", "#9ca3af",
    "#d1d5db", "#e5e7eb", "#f3f4f6", "#f9fafb", "#3b82f6", "#2563eb", "#1d4ed8", "#60a5fa",
    "#6366f1", "#4f46e5", "#818cf8", "#8b5cf6", "#7c3aed", "#a78bfa", "#a855f7", "#ec4899",
    "#10b981", "#059669", "#34d399", "#22c55e", "#16a34a", "#f59e0b", "#d97706", "#fbbf24",
    "#ef4444", "#dc2626", "#f87171", "#06b6d4", "#0ea5e9", "#14b8a6", "#f97316",
}  # fmt: skip


@rule(
    "tailwind-palette",
    "colour",
    "Colours are Tailwind defaults (slate #0f172a, indigo #6366f1, emerald #10b981, "
    "amber #f59e0b ...). Derive a palette from the subject or the speaker's brand.",
    min=5,
)
def tailwind_palette(deck: Deck, p: dict[str, Any]) -> list[Hit]:
    seen: dict[str, int] = {}
    for m in re.finditer(r"#[0-9a-fA-F]{6}\b", deck.source):
        h = m.group(0).lower()
        if h in _TAILWIND and h not in seen:
            seen[h] = deck.source.count("\n", 0, m.start()) + 1
    if len(seen) < p["min"]:
        return []
    return [(min(seen.values()), f"{len(seen)} Tailwind colours: {', '.join(sorted(seen)[:8])}")]


@rule(
    "near-black-background",
    "colour",
    "Near-black blue-slate page background (#0b0f19, #0f172a, #111827 ...): the default "
    "'dark mode' of Claude decks. Pick a background for the room and the content.",
)
def near_black_background(deck: Deck, p: dict[str, Any]) -> list[Hit]:
    dark = re.compile(r"#[01][0-9a-f][01][0-9a-f][012][0-9a-f]\b")
    roots = {":root", "body", "html", "html,body", "html, body", "body,html", ".slide", ".deck"}

    def pred(r: CssRule) -> tuple[str, str] | None:
        if r.selector not in roots:
            return None
        for prop, v in r.decls:
            if prop in ("background", "background-color", "--bg") and dark.search(v):
                return (prop, v)
        return None

    return _decl_hits(deck, pred)


@rule(
    "gradient-text",
    "colour",
    "Gradient-filled headline text (background-clip: text). Use a solid colour.",
)
def gradient_text(deck: Deck, p: dict[str, Any]) -> list[Hit]:
    def pred(r: CssRule) -> tuple[str, str] | None:
        for prop in ("background-clip", "-webkit-background-clip"):
            if r.get(prop) == "text":
                return (prop, "text")
        return None

    return _decl_hits(deck, pred)


@rule(
    "diagonal-gradient",
    "colour",
    "135deg linear-gradient fills on backgrounds and panels. Use flat colour, or an image "
    "that carries content.",
    min=2,
)
def diagonal_gradient(deck: Deck, p: dict[str, Any]) -> list[Hit]:
    def pred(r: CssRule) -> tuple[str, str] | None:
        for prop, v in r.decls:
            if prop in ("background", "background-image") and "linear-gradient(135deg" in v:
                return (prop, v)
        return None

    return _at_least(_decl_hits(deck, pred), p["min"])


_TOKEN_NAMES = {
    "ink", "ink-2", "ink-soft", "muted", "mute", "dim", "faint", "accent", "accent-2",
    "accent-soft", "paper", "line", "rule", "hairline", "surface", "card", "panel", "bg-2",
}  # fmt: skip


@rule(
    "design-token-names",
    "colour",
    "The :root token set Claude always writes (--ink, --muted, --accent, --paper, --line "
    "...). It brings the same ink-on-paper, one-accent palette every time; choose colours "
    "for this deck.",
    min=3,
)
def design_tokens(deck: Deck, p: dict[str, Any]) -> list[Hit]:
    found: dict[str, int] = {}
    for r in deck.css:
        for prop, _ in r.decls:
            if prop.startswith("--") and prop[2:] in _TOKEN_NAMES and prop not in found:
                found[prop] = r.line
    if len(found) < p["min"]:
        return []
    return [(min(found.values()), " ".join(sorted(found)))]


# --- layout & decoration --------------------------------------------------------------


@rule(
    "card-grid",
    "layout",
    "Content chopped into a grid of equal rounded cards (repeat(N, 1fr) or 1fr 1fr 1fr, "
    "with rounded corners). Let one idea fill the slide, or draw a real diagram.",
)
def card_grid(deck: Deck, p: dict[str, Any]) -> list[Hit]:
    rounded = any(
        (v := r.get("border-radius")) and re.fullmatch(r"(8|10|12|14|16|18|20|22|24)px", v)
        for r in deck.css
    )
    if not rounded:
        return []
    equal = re.compile(r"repeat\(\s*[2-4]\s*,\s*(1fr|minmax\([^)]*\))\s*\)|1fr( 1fr){1,3}")

    def pred(r: CssRule) -> tuple[str, str] | None:
        v = r.get("grid-template-columns")
        return ("grid-template-columns", v) if v and equal.fullmatch(v) else None

    return _decl_hits(deck, pred)


@rule(
    "pill-chips",
    "decoration",
    "Pill-shaped chips and badges (border-radius: 999px with padding). Tags on slides are "
    "noise; cut them or write the word in the sentence.",
)
def pill_chips(deck: Deck, p: dict[str, Any]) -> list[Hit]:
    def pred(r: CssRule) -> tuple[str, str] | None:
        v = r.get("border-radius")
        if v in ("999px", "9999px", "100px", "999em", "100vmax") and r.get("padding"):
            return ("border-radius", v)
        return None

    return _decl_hits(deck, pred)


@rule(
    "circle-badges",
    "decoration",
    "Numbered or icon circles (fixed square, border-radius: 50%, centred content) marking "
    "steps and list items. Use plain numbers or a real sequence diagram.",
)
def circle_badges(deck: Deck, p: dict[str, Any]) -> list[Hit]:
    def pred(r: CssRule) -> tuple[str, str] | None:
        w = r.get("width")
        if (
            r.get("border-radius") == "50%"
            and w
            and w == r.get("height")
            and re.fullmatch(r"[2-5]\dpx", w)
            and r.get("display") in ("flex", "grid", "inline-flex", "inline-grid")
        ):
            return ("border-radius", f"50%; width: {w}")
        return None

    return _decl_hits(deck, pred)


@rule(
    "accent-edge",
    "decoration",
    "Rounded callout boxes with a thick coloured left or top edge (border-left / "
    "border-top: 3-6px solid). Use layout or type weight for emphasis.",
)
def accent_edge(deck: Deck, p: dict[str, Any]) -> list[Hit]:
    def pred(r: CssRule) -> tuple[str, str] | None:
        for prop in ("border-left", "border-top"):
            v = r.get(prop)
            rounded = prop == "border-top" or r.get("border-radius")
            if v and re.match(r"[3-6]px solid", v) and rounded:
                return (prop, v)
        return None

    return _decl_hits(deck, pred)


@rule(
    "glassmorphism",
    "decoration",
    "Frosted-glass panels (backdrop-filter: blur). Drop the effect.",
)
def glassmorphism(deck: Deck, p: dict[str, Any]) -> list[Hit]:
    def pred(r: CssRule) -> tuple[str, str] | None:
        for prop in ("backdrop-filter", "-webkit-backdrop-filter"):
            v = r.get(prop)
            if v and "blur" in v:
                return (prop, v)
        return None

    return _decl_hits(deck, pred)[:1]


@rule(
    "stat-callouts",
    "layout",
    "Big-number stat callouts (.stat, .big-number, .metric, .kpi): the stock 'impressive "
    "figure' slide. Show the number in a chart with its context, or say it in a sentence.",
    min=2,
)
def stat_callouts(deck: Deck, p: dict[str, Any]) -> list[Hit]:
    names = {"stat", "stats", "stat-number", "stat-value", "big-number", "metric", "kpi", "big"}
    hits = [
        (e.line, f'<{e.tag} class="{" ".join(e.classes)}">')
        for e in deck.elements
        if names.intersection(e.classes)
    ]
    return _at_least(hits, p["min"])


_EMOJI = re.compile("[\U0001f300-\U0001faff\u2600-\u27bf\u2b50\u2b06\u2705\u274c]")


@rule(
    "emoji-icons",
    "decoration",
    "Emoji used as icons on headings, cards or bullets. Remove them, or use real pictures.",
    min=4,
)
def emoji_icons(deck: Deck, p: dict[str, Any]) -> list[Hit]:
    hits = [(e.line, e.text[:40]) for e in deck.elements if e.text and _EMOJI.search(e.text)]
    return _at_least(hits, p["min"])


# --- deck chrome ----------------------------------------------------------------------

_KEY_HINT = re.compile(
    r"(←|→|arrow keys?|space(bar)?)\s*.{0,30}(navigate|next|move|advance)|press\s+(→|←|space)",
    re.I,
)


@rule(
    "keyboard-hint",
    "chrome",
    "On-screen 'use ← → to navigate' hint. The presenter knows the keys; keep the slide "
    "surface for content.",
)
def keyboard_hint(deck: Deck, p: dict[str, Any]) -> list[Hit]:
    return [(e.line, e.text[:60]) for e in deck.elements if _KEY_HINT.search(e.text)][:1]
