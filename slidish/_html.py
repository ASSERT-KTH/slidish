"""Parse an HTML slide deck into what the rules look at: CSS rules, elements, slides, text."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from html.parser import HTMLParser

__all__ = ["CssRule", "Element", "Deck", "parse"]

_VOID = {
    "area", "base", "br", "col", "embed", "hr", "img", "input",
    "link", "meta", "source", "track", "wbr",
}  # fmt: skip

_RULE_RE = re.compile(r"([^{}]+)\{([^{}]*)\}")
_DECL_RE = re.compile(r"(--[\w-]+|[a-zA-Z-]+)\s*:\s*([^;]+)")
_COMMENT_RE = re.compile(r"/\*.*?\*/", re.S)


@dataclass(frozen=True)
class CssRule:
    """One ``selector { decls }`` block (inline ``style=""`` has selector ``""``)."""

    selector: str
    decls: tuple[tuple[str, str], ...]
    line: int

    def get(self, prop: str) -> str | None:
        for p, v in self.decls:
            if p == prop:
                return v
        return None


@dataclass
class Element:
    tag: str
    classes: tuple[str, ...]
    attrs: dict[str, str]
    line: int
    text: str = ""
    children: list[Element] = field(default_factory=list)

    def iter(self) -> list[Element]:
        out = [self]
        for c in self.children:
            out.extend(c.iter())
        return out


@dataclass
class Deck:
    source: str
    css: list[CssRule]
    root: Element
    slides: list[Element]
    title: str

    @property
    def elements(self) -> list[Element]:
        return self.root.iter()

    @property
    def text(self) -> str:
        return " ".join(e.text for e in self.elements if e.text)


def _norm_value(v: str) -> str:
    v = re.sub(r"\s+", " ", v.strip().lower())
    return v.replace("!important", "").strip()


def parse_css(css: str, first_line: int = 1) -> list[CssRule]:
    """Flat, forgiving CSS parse: innermost ``sel{decls}`` blocks, @media bodies included."""
    css = _COMMENT_RE.sub(lambda m: "\n" * m.group(0).count("\n"), css)
    rules = []
    for m in _RULE_RE.finditer(css):
        sel = re.sub(r"\s+", " ", m.group(1).split(";")[-1].strip())
        if sel.startswith("@media") or sel.startswith("@supports"):
            sel = ""
        decls = tuple(
            (d.group(1).lower(), _norm_value(d.group(2))) for d in _DECL_RE.finditer(m.group(2))
        )
        line = first_line + css.count("\n", 0, m.start(2))
        rules.append(CssRule(sel, decls, line))
    return rules


def _parse_inline(style: str, line: int) -> CssRule:
    decls = tuple((d.group(1).lower(), _norm_value(d.group(2))) for d in _DECL_RE.finditer(style))
    return CssRule("", decls, line)


class _Builder(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root = Element("#root", (), {}, 1)
        self.stack = [self.root]
        self.css: list[CssRule] = []
        self.in_style = False
        self.in_skip = 0
        self.style_buf: list[str] = []
        self.style_line = 1
        self.title = ""
        self.in_title = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        a = {k: (v or "") for k, v in attrs}
        line = self.getpos()[0]
        if tag == "style":
            self.in_style = True
            self.style_buf = []
            self.style_line = line
            return
        if tag in ("script", "template", "noscript"):
            self.in_skip += 1
            return
        if tag == "title":
            self.in_title = True
        if a.get("style"):
            self.css.append(_parse_inline(a["style"], line))
        el = Element(tag, tuple(a.get("class", "").split()), a, line)
        self.stack[-1].children.append(el)
        if tag not in _VOID:
            self.stack.append(el)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        if tag not in _VOID and self.stack[-1].tag == tag and len(self.stack) > 1:
            self.stack.pop()

    def handle_endtag(self, tag: str) -> None:
        if tag == "style":
            self.in_style = False
            self.css.extend(parse_css("".join(self.style_buf), self.style_line))
            return
        if tag in ("script", "template", "noscript"):
            self.in_skip = max(0, self.in_skip - 1)
            return
        if tag == "title":
            self.in_title = False
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i].tag == tag:
                del self.stack[i:]
                break

    def handle_data(self, data: str) -> None:
        if self.in_style:
            self.style_buf.append(data)
            return
        if self.in_skip:
            return
        if self.in_title:
            self.title += data
        t = data.strip()
        if t:
            cur = self.stack[-1]
            cur.text = f"{cur.text} {t}".strip() if cur.text else t


def _find_slides(root: Element) -> list[Element]:
    els = root.iter()
    slides = [e for e in els if "slide" in e.classes]
    if len(slides) >= 2:
        return slides
    # reveal.js and many hand-written decks: one <section> per slide
    sections = [e for e in els if e.tag == "section"]
    return sections if len(sections) >= 2 else slides


def parse(html: str) -> Deck:
    b = _Builder()
    b.feed(html)
    b.close()
    return Deck(html, b.css, b.root, _find_slides(b.root), b.title.strip())
