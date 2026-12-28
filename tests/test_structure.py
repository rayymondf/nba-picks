"""The parts of the app may only depend on the parts below them."""

import ast
from pathlib import Path

import nba_picks

# Each part, and what it may use. Above all, `model` can never see a price.
ALLOWED = {
    "config": set(),
    "files": set(),
    "workers": set(),
    "stats": {"config", "files"},
    "model": {"files", "stats", "workers"},
    "odds": set(),
    "storage": {"files", "odds"},
    "rating": {"model", "odds", "stats", "storage"},
    "tracking": {"model", "odds", "rating", "stats", "storage"},
    "collect": {"odds", "stats", "storage"},
    "daily": {"config", "model", "stats", "storage", "tracking"},
    "service": {
        "collect", "config", "daily", "files", "model", "odds", "rating", "stats", "storage",
        "tracking", "workers",
    },
}  # fmt: skip


def test_parts_depend_only_on_the_ones_below():
    root = Path(nba_picks.__file__).parent
    for path in root.rglob("*.py"):
        part = path.relative_to(root).parts[0].removesuffix(".py")
        if part in ("cli", "__init__"):
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.ImportFrom) and (node.module or "").startswith("nba_picks"):
                inside = (node.module or "").split(".")[1:2]
                used = set(inside or [name.name for name in node.names]) - {
                    part,
                    "VERSION",
                    "TRAINED_BY",
                }
                assert used <= ALLOWED[part], f"{path.name} should not use {used - ALLOWED[part]}"
