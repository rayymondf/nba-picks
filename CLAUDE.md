# NBA Picks

Finds underpriced NBA bets for Ontario sportsbooks. `docs/PLAN.md` holds the phases,
the rating rules and the approved data sources. Work on the current phase only.

## Commands

- `uv sync`: install
- `uv run nba-picks --help`: list app commands
- Checks, all required before a commit:
  `uv run ruff format . && uv run ruff check . && uv run mypy && uv run pytest`
- Database tests are skipped unless `TEST_DATABASE_URL` points at a PostgreSQL server.

## Rules

- The basketball model never sees odds. Predictions use only earlier games.
- Use only the data sources listed in the plan. Do not scrape sportsbooks or NBA.com.
- API keys live in `.env`, which is never committed, printed or logged.
- The app never places bets.
- Report results with sample sizes, including the bad ones.
- Seasons are named by the year they end: 2027 is 2026-27.

## Agents

Specialists live in `.claude/agents/`. Builders: `data-engineer`, `prediction-modeler`,
`betting-analyst`. Reviewers, which cannot edit files: `backtest-auditor`,
`code-reviewer`. The builder of a change does not review it.
