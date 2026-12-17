from __future__ import annotations

from pathlib import Path

import pytest

from slidish._config import Config
from slidish._html import parse, parse_css
from slidish._rules import RULES
from slidish.detector import detect, is_deck

FIX = Path(__file__).parent / "fixtures"
CLAUDE = (FIX / "claude_deck.html").read_text()
HUMAN = (FIX / "human_deck.html").read_text()


def deck(css: str = "", body: str = "") -> str:
    slides = "".join(
        f'<div class="slide"><h2>S{i}</h2>{body if i == 0 else ""}</div>' for i in range(3)
    )
    return f"<html><head><style>{css}</style></head><body>{slides}</body></html>"


def rules_fired(html: str) -> set[str]:
    return {f.rule for f in detect(html)}


def test_human_deck_is_clean() -> None:
    assert detect(HUMAN) == []


def test_claude_deck_fires_every_rule() -> None:
    assert rules_fired(CLAUDE) == {r.id for r in RULES}


def test_findings_are_sorted_with_lines() -> None:
    fs = detect(CLAUDE)
    assert [f.line for f in fs] == sorted(f.line for f in fs)
    assert all(f.line >= 1 and f.message for f in fs)


def test_is_deck() -> None:
    assert is_deck(CLAUDE) and is_deck(HUMAN)
    assert not is_deck("<html><body><p>hi</p></body></html>")
    assert not is_deck('<div class="slide">a</div><div class="slide">b</div>')
    reveal = "<div class='reveal'><div class='slides'>" + "<section>a</section>" * 3
    assert is_deck(reveal)


def test_parse_css_media_and_comments() -> None:
    css = "/* x\n */ a{color:red}\n@media (max-width:1px){ b{ TEXT-TRANSFORM:Uppercase } }"
    rules = parse_css(css)
    assert rules[0].selector == "a" and rules[0].line == 2
    assert rules[1].get("text-transform") == "uppercase"


def test_inline_style_is_parsed() -> None:
    d = parse('<p style="text-transform:uppercase;letter-spacing:2px">x</p>')
    assert d.css[0].get("letter-spacing") == "2px"


def test_script_text_is_ignored() -> None:
    d = parse("<script>var s='🚀🚀🚀🚀🚀';</script><p>plain</p>")
    assert d.text == "plain"


@pytest.mark.parametrize(
    ("rule", "css", "body", "fires"),
    [
        ("eyebrow-label", ".k{text-transform:uppercase;letter-spacing:.1em}", "", True),
        ("eyebrow-label", ".k{text-transform:uppercase;letter-spacing:2px}", "", True),
        ("eyebrow-label", ".k{text-transform:uppercase;letter-spacing:.02em}", "", False),
        ("eyebrow-label", ".k{letter-spacing:.2em}", "", False),
        ("pill-chips", ".c{border-radius:999px;padding:2px 8px}", "", True),
        ("pill-chips", ".c{border-radius:999px}", "", False),
        ("pill-chips", ".c{border-radius:4px;padding:2px}", "", False),
        ("pill-chips", ".c{border-radius:9999px;padding:2px}", "", True),
        ("gradient-text", "h1{-webkit-background-clip:text}", "", True),
        ("gradient-text", "h1{background-clip:padding-box}", "", False),
        ("glassmorphism", ".g{backdrop-filter:blur(8px)}", "", True),
        ("glassmorphism", ".g{filter:blur(8px)}", "", False),
        ("card-grid", ".g{grid-template-columns:repeat(3,1fr)}.c{border-radius:12px}", "", True),
        ("card-grid", ".g{grid-template-columns:repeat(3,1fr)}", "", False),
        ("card-grid", ".g{grid-template-columns:200px 1fr}.c{border-radius:12px}", "", False),
        ("accent-edge", ".n{border-left:4px solid #f00;border-radius:8px}", "", True),
        ("accent-edge", ".n{border-left:4px solid #f00}", "", False),
        ("accent-edge", ".n{border-top:3px solid #f00}", "", True),
        ("accent-edge", ".n{border-left:1px solid #f00;border-radius:8px}", "", False),
        ("tight-heavy-headline", "h1{font-weight:800;letter-spacing:-.02em}", "", True),
        ("tight-heavy-headline", "h1{font-weight:400;letter-spacing:-.02em}", "", False),
        ("tight-heavy-headline", "h1{font-weight:800;letter-spacing:.02em}", "", False),
        ("circle-badges", ".n{width:32px;height:32px;border-radius:50%;display:grid}", "", True),
        ("circle-badges", ".n{width:32px;height:32px;border-radius:50%}", "", False),
        ("circle-badges", ".n{width:200px;height:200px;border-radius:50%;display:flex}", "", False),
        ("near-black-background", "body{background:#0b0f19}", "", True),
        ("near-black-background", ":root{--bg:#0f172a}", "", True),
        ("near-black-background", ".card{background:#0b0f19}", "", False),
        ("near-black-background", "body{background:#ffffff}", "", False),
        ("stat-callouts", "", '<b class="stat">3x</b><b class="stat">9%</b>', True),
        ("stat-callouts", "", '<b class="stat">3x</b>', False),
        ("design-token-names", ":root{--ink:#111;--muted:#666;--accent:red}", "", True),
        ("design-token-names", ":root{--ink:#111;--brand:#666}", "", False),
        ("fluid-clamp-type", "a{font-size:clamp(1px,1vw,2px)}" * 4, "", True),
        ("fluid-clamp-type", "a{font-size:clamp(1px,1vw,2px)}" * 3, "", False),
        ("diagonal-gradient", "a{background:linear-gradient(135deg,#000,#fff)}" * 2, "", True),
        ("diagonal-gradient", "a{background:linear-gradient(90deg,#000,#fff)}" * 2, "", False),
        ("emoji-icons", "", "<p>🚀 a</p><p>✅ b</p><p>💡 c</p><p>🎯 d</p>", True),
        ("emoji-icons", "", "<p>🚀 a</p><p>b</p>", False),
        ("keyboard-hint", "", "<p>Press → to advance</p>", True),
        ("keyboard-hint", "", "<p>Use the arrow keys to navigate</p>", True),
        ("keyboard-hint", "", "<p>Turn right → at the gate</p>", False),
    ],
)
def test_rule_cases(rule: str, css: str, body: str, fires: bool) -> None:
    assert (rule in rules_fired(deck(css, body))) is fires


def test_stock_webfont() -> None:
    link = (
        '<link href="https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@400&family=Lora">'
    )
    assert "stock-webfont" in rules_fired(link + deck())
    other = '<link href="https://fonts.googleapis.com/css2?family=Lora&family=Merriweather">'
    assert "stock-webfont" not in rules_fired(other + deck())


def test_tailwind_palette_threshold() -> None:
    five = "a{color:#0f172a;background:#1e293b;border-color:#64748b;fill:#6366f1;stroke:#10b981}"
    four = "a{color:#0f172a;background:#1e293b;border-color:#64748b;fill:#6366f1}"
    assert "tailwind-palette" in rules_fired(deck(five))
    assert "tailwind-palette" not in rules_fired(deck(four))


def test_config_ignore_and_params() -> None:
    cfg = Config(ignore=frozenset({"eyebrow-label"}))
    assert "eyebrow-label" not in {f.rule for f in detect(CLAUDE, cfg)}
    cfg = Config(rules={"emoji-icons": {"min": 50}})
    assert "emoji-icons" not in {f.rule for f in detect(CLAUDE, cfg)}


def test_hits_are_capped_per_rule() -> None:
    from slidish._rules import MAX_HITS

    css = "".join(f".k{i}{{text-transform:uppercase;letter-spacing:.1em}}" for i in range(20))
    assert sum(f.rule == "eyebrow-label" for f in detect(deck(css))) == MAX_HITS


def test_keyboard_hint_reported_once() -> None:
    body = "<p>Press → to advance</p><p>Use arrow keys to navigate</p>"
    assert sum(f.rule == "keyboard-hint" for f in detect(deck("", body))) == 1
