"""Per-rule configuration loaded from ``.slidish.toml``.

.. code-block:: toml

    # .slidish.toml
    ignore = ["emoji-icons"]          # disable rules everywhere
    exclude = ["vendor"]              # extra directory names skipped in walks

    [rules.eyebrow-labels]
    min = 4                           # tune a threshold

Unknown rules or keys are a hard error so typos never silently no-op.
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

__all__ = ["Config", "ConfigError", "load_config"]


class ConfigError(ValueError):
    """Raised when ``.slidish.toml`` is malformed or names unknown rules or keys."""


@dataclass(frozen=True)
class Config:
    ignore: frozenset[str] = field(default_factory=frozenset)
    exclude: frozenset[str] = field(default_factory=frozenset)
    rules: dict[str, dict[str, Any]] = field(default_factory=dict)

    def param(self, rule_id: str, key: str, default: Any) -> Any:
        return self.rules.get(rule_id, {}).get(key, default)


def load_config(path: str | Path, known: dict[str, dict[str, Any]]) -> Config:
    """Load ``path``; a missing file yields the defaults. ``known`` maps rule id → defaults."""
    p = Path(path)
    if not p.is_file():
        return Config()
    try:
        data = tomllib.loads(p.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as e:
        raise ConfigError(f"{p}: {e}") from e
    allowed_top = {"ignore", "exclude", "rules"}
    extra = set(data) - allowed_top
    if extra:
        raise ConfigError(f"{p}: unknown top-level key(s): {', '.join(sorted(extra))}")
    ignore = data.get("ignore", [])
    for r in ignore:
        if r not in known:
            raise ConfigError(f"{p}: unknown rule in ignore: {r}")
    rules = data.get("rules", {})
    for r, params in rules.items():
        if r not in known:
            raise ConfigError(f"{p}: unknown rule: {r}")
        for k in params:
            if k not in known[r]:
                raise ConfigError(f"{p}: unknown key for rule {r}: {k}")
    return Config(frozenset(ignore), frozenset(data.get("exclude", [])), rules)
