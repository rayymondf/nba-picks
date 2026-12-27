# Plan: where we are and what is next

Written 2026-12-27. Start here if you are new to the project, or a new AI chat.

## The project in short

A personal app that rates NBA bets and parlays for sportsbooks in Ontario. It must be free, light
and honest. Raymond uses it on a Windows PC, in `D:\sports-betting`. Other users are optional and
come last.

| Read | For |
| --- | --- |
| `docs/MODEL.md` | How chances are made, trained and tested |
| `docs/APP.md` | The screens and how to use them |
| `docs/ARCHITECTURE.md` | The parts, software, database and design check |
| `docs/RULES.md` | The exact rating rules |
| `docs/EXPERIMENTS.md` | Every measurement, including the failures |
| `docs/RESEARCH.md` | What other projects do, and what we took |

## Decisions that stand

1. Odds never influence the judgment of a bet. They are for the return and for reference.
2. Recent games count more than old ones.
3. Only free sources whose terms allow it. No scraping of NBA.com, Basketball-Reference or
   sportsbooks, and no paid feed.
4. The app never places bets.
5. Nothing is called proven without enough results. Bad results are reported too.
6. Raymond starts the app by hand. It does not start with the PC.
7. Work goes in sprints, with a report of changes, problems and questions after each.

## Where we are

| Phase | State |
| --- | --- |
| 1. Data | Works. **Open:** a week of price checks against the real apps |
| 2. Model | Version 3. Beats simple averages; its chances are within 0.9 points of reality |
| 3. Rating | Rules version 3. Every bet type in the free feed that a fair test was possible for |
| 4. Paper trading | Running since 2026-12-27. **Open:** 300 graded picks |
| 5. Screens | Rebuilt in version 2.0. **Open:** Raymond uses them for a week |
| 6. Others using it | Not started, and optional |

**Not proven yet:** that the picks make money. On 33 days of past prices, bets that passed the
rules returned +2.5% to +4.7%, with a margin of error of 2 to 2.5. That could still be luck.

## Next, in this order

1. **Let it run.** Keep the app open so it logs picks, collects closing prices and grades. After
   300 graded picks, compare them with the closing prices. If they do not beat them, the app must
   stop recommending and only compare prices.
2. **Check prices.** For DraftKings, BetRivers and BET99, compare 15 bets with the real app
   (`price-sheet`, then `price-score`). A book passes with 90% on the same line and an average
   payout gap under 1%.
3. **Test threes, combined stats, steals, blocks, double-doubles and moved lines against real
   prices**, once the app has saved a
   few weeks of them.
4. **Assists.** Find out why sportsbooks are better at closing. Late changes in who brings the
   ball up are the first suspect.
5. **Bet earlier?** Our edge was larger at opening prices. Measure it on our own picks before
   changing anything.
6. **Quarters and halves,** only if the free feed gets prices for them.

## Questions for Raymond

- Which sportsbooks do you have an account with? The price checks should start there.

## Working on the code

- Windows app folder: `D:\sports-betting`. Update by copying changed files, then changing the
  text in `control.txt` (`stop 8`, then `run 9`). Never open `.env` or `data\phone-key.txt`.
- Checks before every change is saved: `uv run ruff format . && uv run ruff check . && uv run
  mypy && uv run pytest`.
- Raise `VERSION` in `tracking/log.py` whenever the model or rules change by hand, so records are
  never mixed.
- Test new factors on past seasons first, then once on the season kept for the final test.
- Beware of leaks. Twice, a factor looked wonderful because it knew who had really played.

## If others should use it one day

It needs written permission for each data source, legal advice, a check that users are 19 or
older, accounts, and a real server. PropLine's free plan is for one person.
