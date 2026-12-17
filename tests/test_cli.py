from __future__ import annotations

import io
import json
import shutil
from pathlib import Path

import pytest

from slidish.cli import main

FIX = Path(__file__).parent / "fixtures"


def run(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, str, str]:
    code = main(list(argv))
    out, err = capsys.readouterr()
    return code, out, err


def test_clean_file_is_silent(capsys: pytest.CaptureFixture[str]) -> None:
    assert run(capsys, "detect", str(FIX / "human_deck.html")) == (0, "", "")


def test_json_findings(capsys: pytest.CaptureFixture[str]) -> None:
    code, out, _ = run(capsys, "detect", str(FIX / "claude_deck.html"))
    assert code == 1
    data = json.loads(out)
    assert {"path", "line", "category", "rule", "match", "message"} <= set(data[0])


def test_human_output(capsys: pytest.CaptureFixture[str]) -> None:
    code, out, _ = run(capsys, "detect", str(FIX / "claude_deck.html"), "--human")
    assert code == 1
    assert "claude_deck.html:" in out and "[typography/eyebrow-label]" in out
    assert out.rstrip().endswith("in 1 file(s)")


def test_directory_walk(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    shutil.copy(FIX / "claude_deck.html", tmp_path / "a.html")
    (tmp_path / "node_modules").mkdir()
    shutil.copy(FIX / "claude_deck.html", tmp_path / "node_modules" / "b.html")
    code, out, _ = run(capsys, "detect", str(tmp_path))
    assert code == 1
    assert {d["path"] for d in json.loads(out)} == {str(tmp_path / "a.html")}


def test_stdin(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setattr("sys.stdin", io.StringIO((FIX / "claude_deck.html").read_text()))
    code, out, _ = run(capsys, "detect", "-")
    assert code == 1 and json.loads(out)[0]["path"] == "-"


def test_config(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    cfg = tmp_path / ".slidish.toml"
    cfg.write_text('ignore = ["eyebrow-label"]\n[rules.emoji-icons]\nmin = 99\n')
    code, out, _ = run(capsys, "detect", str(FIX / "claude_deck.html"), "--config", str(cfg))
    rules = {d["rule"] for d in json.loads(out)}
    assert code == 1 and "eyebrow-label" not in rules and "emoji-icons" not in rules


@pytest.mark.parametrize(
    "text",
    [
        'ignore = ["nope"]',
        "[rules.nope]\nmin = 1",
        "[rules.emoji-icons]\nmax = 1",
        "bogus = 1",
        "x =",
    ],
)
def test_bad_config_exits_2(tmp_path: Path, capsys: pytest.CaptureFixture[str], text: str) -> None:
    cfg = tmp_path / "c.toml"
    cfg.write_text(text)
    code, _, err = run(capsys, "detect", str(FIX / "human_deck.html"), "--config", str(cfg))
    assert code == 2 and err.startswith("error:")


def test_missing_file_exits_2(capsys: pytest.CaptureFixture[str]) -> None:
    code, _, err = run(capsys, "detect", "/nonexistent.html")
    assert code == 2 and "nonexistent" in err


def test_rules_listing(capsys: pytest.CaptureFixture[str]) -> None:
    code, out, _ = run(capsys, "rules")
    assert code == 0 and any(r["rule"] == "eyebrow-label" for r in json.loads(out))
