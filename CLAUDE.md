# NBA Picks

Finds underpriced NBA bets for Ontario sportsbooks. Read `docs/PLAN.md` first: it says where
the project is, what was decided and what comes next. `docs/RULES.md` has the rating rules,
`docs/ARCHITECTURE.md` the parts and the approved data sources.

## Commands

- `uv sync`: install
- `uv run nba-picks --help`: list app commands
- Checks, all required before a commit:
  `uv run ruff format . && uv run ruff check . && uv run mypy && uv run pytest`
- `uv run nba-picks start`: run the whole app at http://127.0.0.1:8321

## Rules

- The basketball model never sees odds. Predictions use only earlier games.
- Use only the data sources listed in the plan. Do not scrape sportsbooks or NBA.com.
- API keys live in `.env`, which is never committed, printed or logged.
- The app never places bets.
- A part of the app may only use the parts below it; `tests/test_structure.py` checks this.
- Report results with sample sizes, including the bad ones.
- Seasons are named by the year they end: 2027 is 2026-27.

## Agents

Specialists live in `.claude/agents/`. Builders: `data-engineer`, `prediction-modeler`,
`betting-analyst`, `frontend-designer`. Finder of new ideas: `research-scout`, which writes
to `docs/RESEARCH.md`. Reviewers, which cannot edit files: `backtest-auditor`,
`code-reviewer`. The builder of a change does not review it.
