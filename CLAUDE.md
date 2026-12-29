# NBA Picks

Finds underpriced NBA bets for Ontario sportsbooks. Read `docs/TODAY.md` first, for the
jobs of the day in order, then `docs/PLAN.md`: where the project is, what was decided, what comes later. `docs/MODEL.md` has the model and the rating
rules, `docs/EXPERIMENTS.md` every test so far, `docs/ARCHITECTURE.md` the parts and the approved
data sources. `README.md` explains the app to its user.

## Commands

- `uv sync`: install
- `uv run nba-picks --help`: list app commands
- Checks, all required before a commit:
  `uv run ruff format . && uv run ruff check . && uv run mypy && uv run pytest`
- `uv run nba-picks start`: run the whole app at http://127.0.0.1:8321

## Plan first

**Do not change code, rules, settings or the installed app before Raymond clearly says to start.** Explain the plan, then wait. A wish, an idea or "build on
top of it" describes the plan, it does not start it. Reading, tests on past data and these documents are fine. What waits for his yes is in `docs/PLAN.md`
under "What Raymond asked for, waiting for his yes".

On his PC, `D:\sports-betting` is the app he uses. A change to a web file there shows at once, and other changes after a restart.

## Rules

- The basketball model never sees odds. Predictions use only earlier games.
- Use only the data sources in `docs/ARCHITECTURE.md`. Do not scrape sportsbooks or NBA.com.
- API keys live in `.env`, which is never committed, printed or logged.
- The app never places bets.
- A part of the app may only use the parts below it; `tests/test_structure.py` checks this.
- Report results with sample sizes, including the bad ones.
- Seasons are named by the year they end: 2027 is 2026-27.

## Documents

One place for each fact; link to it instead of repeating it. Do not add a new document: a result
goes in `EXPERIMENTS.md`, a decision or next step in `PLAN.md`, today's jobs in `TODAY.md`, how it works in `MODEL.md` or
`ARCHITECTURE.md`. `tests/test_docs.py` checks that every file named in them exists.

## Agents

Specialists live in `.claude/agents/`. Use one when a task fits its description and is large
enough to be worth a fresh start; do small changes directly.

| Kind | Agents |
| --- | --- |
| Builders, each with its own folders | `data-engineer`, `prediction-modeler`, `betting-analyst`, `frontend-designer` |
| Checkers, which must not change files | `backtest-auditor`, `code-reviewer`, `training-analyst` |
| Finder of ideas | `research-scout` |

The builder of a change does not review it. Two builders never work on the same files at once.
