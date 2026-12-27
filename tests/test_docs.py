"""The documents and agents must not point at files that have moved or gone."""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
AGENTS = sorted((ROOT / ".claude" / "agents").glob("*.md"))
PAGES = [ROOT / "README.md", ROOT / "CLAUDE.md", *sorted((ROOT / "docs").glob("*.md")), *AGENTS]
NAMED = re.compile(r"\b((?:src|docs|tests|rating|tracking|stats|model|odds)/[\w./-]*\w)")


@pytest.mark.parametrize("page", PAGES, ids=lambda page: page.name)
def test_files_named_in_a_document_exist(page):
    for name in NAMED.findall(page.read_text(encoding="utf-8")):
        places = (ROOT / name, ROOT / "src" / "nba_picks" / name)
        assert any(place.exists() for place in places), f"{page.name} names {name}"


@pytest.mark.parametrize("page", AGENTS, ids=lambda page: page.stem)
def test_agents_are_well_formed(page):
    _, head, body = page.read_text(encoding="utf-8").split("---\n", 2)
    fields = dict(line.split(": ", 1) for line in head.strip().splitlines())
    assert fields["name"] == page.stem
    assert {"description", "tools", "model", "maxTurns"} <= set(fields)
    assert len(fields["description"]) < 400
    assert len(body.split()) < 500
    if page.stem in {"backtest-auditor", "code-reviewer", "training-analyst", "research-scout"}:
        assert not {"Edit", "Write"} & set(fields["tools"].split(", "))
