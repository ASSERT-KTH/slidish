"""Harvest the labeled corpus of HTML slide decks into corpus/data/ and corpus/manifest.tsv.

Sources (label):
  artifacts   (claude) public claude.ai artifacts, UUIDs from GitHub code search + HN Algolia,
              fetched with headed Chrome (Cloudflare blocks curl and headless browsers;
              run under ``xvfb-run -a`` on a headless host).
  claude-code (claude) .html decks touched by GitHub commits co-authored by Claude Code.
  human       (human)  decks with >=1.5 KB inline CSS from repos last pushed before 2022-11-01
              (pre-ChatGPT, so no LLM wrote them).

Every source keeps only decks (``slidish.detector.is_deck``) and at most CAP files per repo.
Needs ``gh`` (authenticated) and, for artifacts, ``pip install -e .[corpus]``.

Usage: python corpus/harvest.py {artifacts,claude-code,human} [--chrome PATH]
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import re
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent))
from slidish.detector import is_deck  # noqa: E402

DATA = ROOT / "data"
MANIFEST = ROOT / "manifest.tsv"
CAP = 3
# "discovery": decks seen while the rules were designed; "holdout": collected after the
# rules were frozen, so the README numbers on it are out of sample.
SPLIT = "holdout"
_LOCK = threading.Lock()
UUID = r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"


def gh(*args: str) -> str:
    for _ in range(5):
        r = subprocess.run(["gh", "api", *args], capture_output=True, text=True)
        if r.returncode == 0:
            return r.stdout
        if "rate limit" in r.stderr.lower():
            time.sleep(65)
            continue
        return ""
    return ""


def known() -> dict[str, str]:
    """sha1 → id of the files already in the manifest."""
    if not MANIFEST.exists():
        return {}
    return {ln.split("\t")[4]: ln.split("\t")[0] for ln in MANIFEST.read_text().splitlines()[1:]}


def repo_counts() -> dict[str, int]:
    out: dict[str, int] = {}
    if MANIFEST.exists():
        for ln in MANIFEST.read_text().splitlines()[1:]:
            group = ln.split("\t")[5]
            out[group] = out.get(group, 0) + 1
    return out


def add(doc_id: str, label: str, source: str, url: str, group: str, html: str) -> bool:
    """Store one deck if it is a new deck and its group (repo) is under the cap."""
    if not is_deck(html):
        return False
    with _LOCK:
        return _add(doc_id, label, source, url, group, html)


def _add(doc_id: str, label: str, source: str, url: str, group: str, html: str) -> bool:
    sha = hashlib.sha1(html.encode()).hexdigest()
    if sha in known() or repo_counts().get(group, 0) >= CAP:
        return False
    DATA.mkdir(exist_ok=True)
    # named by content hash: ids can exceed the 143-byte file-name limit of encrypted homes
    (DATA / f"{sha}.html").write_text(html, encoding="utf-8")
    if not MANIFEST.exists():
        MANIFEST.write_text("id\tlabel\tsource\tsplit\tsha1\tgroup\turl\n")
    split = SPLIT
    with MANIFEST.open("a") as f:
        f.write(f"{doc_id}\t{label}\t{source}\t{split}\t{sha}\t{group}\t{url}\n")
    return True


def fetch_raw(url: str) -> str | None:
    try:
        return urllib.request.urlopen(url, timeout=20).read().decode("utf-8", "replace")
    except Exception:
        return None


def slug(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", s)[:150]


# --- artifacts ------------------------------------------------------------------------


def artifact_ids() -> set[str]:
    ids: set[str] = set()
    for q in ["claude.ai/public/artifacts", "claude.site/artifacts"]:
        for ext in ["", "md", "html", "txt", "json", "yml", "rst", "tex"]:
            query = f"{q} extension:{ext}" if ext else q
            args = ["-X", "GET", "search/code", "-f", f"q={query}"]
            args += ["-f", "per_page=100", "-H", "Accept: application/vnd.github.text-match+json"]
            ids |= set(re.findall(r"artifacts/(" + UUID + ")", gh(*args)))
            time.sleep(7)
        for tags in ["comment", "story"]:
            for page in range(20):
                qs = urllib.parse.urlencode(
                    {"query": q, "tags": tags, "hitsPerPage": 1000, "page": page}
                )
                url = f"https://hn.algolia.com/api/v1/search_by_date?{qs}"
                body = fetch_raw(url) or "{}"
                ids |= set(re.findall(r"artifacts/(" + UUID + ")", body))
                if page >= json.loads(body).get("nbPages", 0) - 1:
                    break
    ids.discard("00000000-0000-0000-0000-000000000000")
    return {i for i in ids if not i.startswith("00000000")}


async def fetch_artifacts(ids: list[str], chrome: str | None) -> None:
    from playwright.async_api import async_playwright

    async with async_playwright() as p:
        ctx = await p.chromium.launch_persistent_context(
            str(ROOT / ".chrome-profile"),
            executable_path=chrome,
            headless=False,
            args=["--disable-blink-features=AutomationControlled"],
            ignore_default_args=["--enable-automation"],
        )
        page = ctx.pages[0] if ctx.pages else await ctx.new_page()
        for u in ids:
            hit: dict[str, str] = {}

            async def on_resp(r: object, u: str = u, hit: dict[str, str] = hit) -> None:
                url, status = r.url, r.status  # type: ignore[attr-defined]
                if url.endswith(f"published_artifacts/{u}") and status == 200:
                    hit["body"] = await r.text()  # type: ignore[attr-defined]

            async def one(u: str = u, hit: dict[str, str] = hit) -> None:
                await page.goto(f"https://claude.ai/public/artifacts/{u}", timeout=45000)
                for _ in range(30):
                    if "body" in hit:
                        return
                    await page.wait_for_timeout(1000)

            page.on("response", on_resp)
            try:
                await asyncio.wait_for(one(), 60)
            except Exception as e:
                print(u, "error", e, file=sys.stderr)
            page.remove_listener("response", on_resp)
            if "body" in hit:
                d = json.loads(hit["body"])
                if d.get("type") == "text/html":
                    url = f"https://claude.ai/public/artifacts/{u}"
                    if add(f"artifact-{u}", "claude", "artifact", url, u, d.get("content") or ""):
                        print(u, "deck", flush=True)
        await ctx.close()


# --- GitHub ---------------------------------------------------------------------------

CC_QUERIES = [
    "slides Co-Authored-By: Claude", "presentation Co-Authored-By: Claude",
    "deck Co-Authored-By: Claude", "slide Co-Authored-By: Claude", "talk slides Claude Code",
    "pitch deck Claude", "keynote Co-Authored-By: Claude", "lecture Co-Authored-By: Claude",
    "presentation Generated with Claude Code", "slides Generated with Claude Code",
    "reveal.js Co-Authored-By: Claude", "html presentation Claude",
]  # fmt: skip


def claude_code() -> None:
    commits: set[tuple[str, str]] = set()
    for q in CC_QUERIES:
        for page in range(1, 11):
            out = gh(
                "-X", "GET", "search/commits", "-f", f"q={q}", "-f", "per_page=100",
                "-f", f"page={page}", "--jq", '.items[]|.repository.full_name+" "+.sha',
            )  # fmt: skip
            lines = [tuple(ln.split()) for ln in out.splitlines() if ln]
            commits |= {(a, b) for a, b in lines}
            time.sleep(7)
            if len(lines) < 100:
                break

    def work(c: tuple[str, str]) -> None:
        repo, sha = c
        jq = '.files[]|select(.status!="removed")|.filename'
        files = gh(f"repos/{repo}/commits/{sha}", "--jq", jq)
        for path in files.splitlines():
            if not path.endswith(".html") or "node_modules" in path:
                continue
            url = f"https://raw.githubusercontent.com/{repo}/{sha}/{path}"
            html = fetch_raw(url)
            if html and len(html) >= 2000:
                doc_id = f"cc-{slug(repo)}-{slug(path)}-{sha[:7]}"
                add(doc_id, "claude", "claude-code", url, repo, html)

    with ThreadPoolExecutor(4) as ex:
        list(ex.map(work, sorted(commits)))


HUMAN_QUERIES = [
    "slides", "presentation", "talk", "deck", "keynote", "slideshow", "conference talk slides",
    "lecture slides", "workshop slides",
]  # fmt: skip
YEARS = ["2018-01-01..2018-12-31", "2019-01-01..2019-12-31", "2020-01-01..2020-12-31",
         "2021-01-01..2021-12-31", "2022-01-01..2022-10-31"]  # fmt: skip


def human(years: list[str]) -> None:
    repos: dict[str, str] = {}
    for q in HUMAN_QUERIES:
        for created in years:
            out = gh(
                "-X", "GET", "search/repositories", "-f", "per_page=100",
                "-f", f"q={q} language:HTML created:{created} pushed:<2022-11-01",
                "--jq", ".items[]|[.full_name,.default_branch]|@tsv",
            )  # fmt: skip
            for ln in out.splitlines():
                name, branch = ln.split("\t")
                repos[name] = branch
            time.sleep(3)
    skip = re.compile(r"node_modules|(^|/)(lib|dist|plugin|vendor|test|examples?|demo)/")

    def work(item: tuple[str, str]) -> None:
        repo, branch = item
        tree = gh(
            f"repos/{repo}/git/trees/{branch}?recursive=1",
            "--jq", '.tree[]|select(.type=="blob")|.path',
        )  # fmt: skip
        paths = [p for p in tree.split() if p.endswith(".html") and not skip.search(p)]
        paths.sort(key=lambda p: (p.count("/"), p != "index.html"))
        for path in paths[:6]:
            url = f"https://raw.githubusercontent.com/{repo}/{branch}/{path}"
            html = fetch_raw(url)
            styles = re.findall(r"<style[^>]*>(.*?)</style>", html or "", re.S | re.I)
            css = sum(len(x) for x in styles)
            if html and css >= 1500:
                add(f"human-{slug(repo)}-{slug(path)}", "human", "github-pre2022", url, repo, html)

    with ThreadPoolExecutor(6) as ex:
        list(ex.map(work, sorted(repos.items())))


def main() -> None:
    global SPLIT
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("source", choices=["artifacts", "claude-code", "human"])
    ap.add_argument("--chrome", help="Chrome/Chromium executable (default: Playwright's)")
    ap.add_argument("--split", default="holdout", choices=["discovery", "holdout"])
    ap.add_argument(
        "--created",
        action="append",
        help="human: repo creation range(s), e.g. 2016-01-01..2016-12-31",
    )
    a = ap.parse_args()
    SPLIT = a.split
    if a.source == "artifacts":
        asyncio.run(fetch_artifacts(sorted(artifact_ids()), a.chrome))
    elif a.source == "claude-code":
        claude_code()
    else:
        human(a.created or YEARS)


if __name__ == "__main__":
    main()
