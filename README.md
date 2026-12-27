# slidish

Detector of the design tells of Claude-made HTML slide decks.

Slides made with Claude all look alike: an uppercase letter-spaced kicker above every title,
a grid of rounded cards, pill chips, Inter or Space Grotesk, an ink-on-paper palette with one
accent, big-number stat callouts. `slidish` finds these tells in an HTML deck and says what to
do instead, so the report can be handed back to Claude as design feedback. It is the slide
counterpart of [llmism](https://github.com/ASSERT-KTH/llmism), which does the same for prose.

## Install

```sh
uv tool install git+https://github.com/ASSERT-KTH/slidish
```

No runtime dependencies (Python >= 3.11, stdlib only).

## Detect

```sh
slidish detect deck.html            # JSON findings on stdout, exit 1 if any
slidish detect deck.html --human    # compiler-style diagnostics, advice once per rule
slidish detect talks/               # walks *.html / *.htm (skips .git, node_modules, dist ...)
slidish detect - < deck.html        # stdin
slidish rules                       # every rule, its message and tunable parameters, as JSON
```

Exit codes: 0 clean (and silent), 1 findings, 2 usage, config or read error.

Each JSON finding is self-contained:

```json
{
  "path": "deck.html",
  "line": 13,
  "category": "typography",
  "rule": "eyebrow-label",
  "match": ".eyebrow {letter-spacing: 0.12em}",
  "message": "Small uppercase, widely letter-spaced 'eyebrow' label above titles: ... Drop it, or fold the section name into the title."
}
```

A rule reports at most 5 locations per file.

### Feedback loop with Claude

```sh
slidish detect deck.html > findings.json || claude -p "Revise deck.html: fix every finding in findings.json"
```

### Configuration

A `.slidish.toml` in the working directory (or `--config PATH`):

```toml
ignore = ["emoji-icons"]     # disable rules
exclude = ["vendor"]         # extra directory names skipped in walks

[rules.fluid-clamp-type]
min = 8                      # tune a threshold (see `slidish rules` for the parameters)
```

Unknown rules or keys are an error (exit 2), so a typo never silently disables nothing.

## Rules and how well they discriminate

Holdout split, 1133 claude, 335 human decks (claude-code 1133, github-pre2022 335); `python corpus/evaluate.py --split holdout --markdown`:

| rule | fires on Claude decks | fires on human decks | precision |
|---|---|---|---|
| `eyebrow-label` | 0.51 | 0.00 | 1.00 |
| `tight-heavy-headline` | 0.30 | 0.00 | 1.00 |
| `stock-webfont` | 0.32 | 0.00 | 1.00 |
| `fluid-clamp-type` | 0.12 | 0.00 | 1.00 |
| `tailwind-palette` | 0.05 | 0.00 | 1.00 |
| `near-black-background` | 0.23 | 0.02 | 0.97 |
| `gradient-text` | 0.09 | 0.00 | 1.00 |
| `diagonal-gradient` | 0.07 | 0.00 | 1.00 |
| `design-token-names` | 0.45 | 0.00 | 1.00 |
| `card-grid` | 0.50 | 0.00 | 1.00 |
| `pill-chips` | 0.36 | 0.00 | 1.00 |
| `circle-badges` | 0.20 | 0.00 | 1.00 |
| `accent-edge` | 0.30 | 0.11 | 0.90 |
| `glassmorphism` | 0.21 | 0.00 | 1.00 |
| `stat-callouts` | 0.34 | 0.01 | 0.99 |
| `emoji-icons` | 0.19 | 0.04 | 0.94 |
| `keyboard-hint` | 0.14 | 0.01 | 0.98 |
| `>= 1 rules` | 0.88 | 0.19 | 0.94 |
| `>= 2 rules` | 0.74 | 0.00 | 1.00 |
| `>= 3 rules` | 0.67 | 0.00 | 1.00 |
| `>= 4 rules` | 0.58 | 0.00 | 1.00 |
| `>= 5 rules` | 0.49 | 0.00 | 1.00 |

Rates are shares of decks on which the rule fires. Precision is at this split's class balance
(1133 Claude : 335 human), so it overstates precision on a corpus with more human decks; the
human column is the rate to read. `accent-edge` and `emoji-icons` are the weakest rules (11% and
4% of human decks).

`>= k rules` is the deck-level verdict: the share of decks on which at least k distinct rules
fire. On the holdout split, two or more rules fire on 74% of Claude decks and on 1 of the 335
human decks (0.3%); three or more on 67% and on none. A single finding is a design note, not proof of authorship.

## Corpus and method

The labeled corpus (`corpus/manifest.tsv`; the pages themselves are not committed, they belong
to their authors) has three sources:

- **claude / artifact**: public claude.ai artifacts whose links were posted on GitHub or Hacker
  News. Of the 877 artifacts fetched, 60 are HTML slide decks; slides are rare among shared
  artifacts.
- **claude / claude-code**: `.html` decks touched by GitHub commits co-authored by Claude Code
  (commit search for `Co-Authored-By: Claude` and `Generated with Claude Code` plus
  slides/deck/presentation words).
- **human / github-pre2022**: decks with at least 1.5 KB of inline CSS from GitHub repos last
  pushed before 2022-11-01, before ChatGPT, so no LLM wrote them. The inline-CSS floor keeps
  the comparison to hand-styled decks: framework decks with external themes would make any
  hand-written CSS look like a tell.

Every source keeps only decks (>= 3 `.slide` elements or `<section>`s) and at most 3 files per
repo.

Rules were mined by contrasting CSS declarations, class names and fonts between Claude and
human decks of the **discovery** split, then written as named design tells. Generic modern CSS
(`display: grid`, `gap`, `inset`) separates the two classes as well, but only because the human
decks are older; it is not a Claude tell and is not a rule. The **holdout** split holds decks
collected after the rules were frozen, from repos absent from discovery (Claude Code decks
downloaded after the freeze, human decks from repos created 2012-2017); the table above is
computed on it.

Known limits:

- Label noise: a Claude Code commit may only edit a human deck, and a vendored framework demo
  can ride along with a Claude commit.
- Era confound: the human decks are pre-2022. A rule that fires on "modern CSS" rather than on
  a Claude habit would look good here; the rules were reviewed to be design choices, not CSS
  features.
- Decks that put their content in JavaScript (common in Claude decks) are judged on their CSS
  only.

Rebuild the corpus and rerun the evaluation:

```sh
uv pip install -p .venv -e ".[corpus]" && .venv/bin/playwright install chromium
xvfb-run -a .venv/bin/python corpus/harvest.py artifacts   # headed Chrome: Cloudflare blocks headless
.venv/bin/python corpus/harvest.py claude-code
.venv/bin/python corpus/harvest.py human
.venv/bin/python corpus/evaluate.py --split holdout
```

Fetched pages land in `corpus/data/<sha1>.html` (gitignored); new decks join the `holdout` split.

## Development

```sh
uv venv .venv && uv pip install -p .venv -e ".[dev]"
.venv/bin/pytest --cov=slidish
.venv/bin/ruff check . && .venv/bin/ruff format --check . && .venv/bin/mypy
```

## License

MIT
