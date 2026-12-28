# Plan and work log

A personal app that rates NBA bets and parlays for sportsbooks in Ontario. It must be free, light
and honest. Raymond uses it on a Windows PC, in `D:\sports-betting`. Other users are optional and
come last.

This page holds the whole project: where it stands, what needs work, what may come later, open problems,
and a log of every change. **What gets done today is in `TODAY.md`.** The numbers behind each decision are
in `EXPERIMENTS.md`, and every version of the code is in Git (`git log`). Times are Toronto time.

Last updated: Monday, December 28, 2026, 1:35 AM.

## Where we are

| Phase | State |
| --- | --- |
| 1. Data | Works. Prices match FanDuel, DraftKings and theScore Bet in Ontario |
| 2. Model | Model 6. Beats simple averages by 3% to 6%. Its player chances are within about 1 point of reality |
| 3. Rating | Rules version 4. Every bet type in the free feed that a fair test was possible for |
| 4. Paper trading | Night 1 of 14, 84 of 300 players on the present version. **No proof yet that picks make money** |
| 5. Screens | Live games, "?" explanations and a new My bet. Raymond is trying them |
| Running it | Version 2.11 on the PC. Updates, results, daily plan and report run by themselves while Claude Desktop is open |
| 6. Others using it | Not started, and optional |

On 33 days of past prices, bets that passed the rules returned +2.5% to +4.7%, with a margin of error
of 2 to 2.5. That could still be luck.

## The three days

Raymond gives the model three more real nights. On **Thursday, December 31, in the morning**, we look at the
results together and decide how to go on.

| Day | Work | Games that night |
| --- | --- | --- |
| Mon, Dec 28 | Find where sportsbooks beat us and why. Test the first fixes | 4 |
| Tue, Dec 29 | Build what won on past seasons. Test it once more on games kept apart. Install before the evening | 9 |
| Wed, Dec 30 | Leave the model alone. Repair only faults. Prepare the review | 6 |
| Thu, Dec 31 | Review: go on, change direction, or stop | |

**What we will know by then:** how close our chances are to the sportsbooks', over 31 real games and 33 past nights
of prices, and how much each change gained on past seasons. **What we will not know:** whether the picks make a
profit. Three nights are too few for that. The app keeps counting by itself, without any work.

| Measured so far, smaller is better | Sportsbooks ahead of us by |
| --- | --- |
| 33 past nights, last price before the game, points, rebounds and assists | 0.0023 ± 0.0016 |
| The same, assists only | 0.0084 ± 0.0029 |
| December 27, all player bets | 0.0094 ± 0.0037 |

## What needs work

Most important first. Jobs move from here to `TODAY.md`.

| Job | Why |
| --- | --- |
| Close the gap to the sportsbooks | See the table above. Prices show where to look, and never go into a forecast |
| Find what the live app loses | December 27 was worse than the past nights. That can be luck, or something past tests cannot show |
| Facts the model does not have yet | Four kinds of models end at the same place, so new facts are what is left |
| Go through every screen as a new user | It must be clear without explanations |
| Use the night's stats right after the last game | Asked by Raymond. Results are settled minutes after each game already. The stats behind the forecasts and the training wait for the full files at about 7:30 AM, and until then nothing is recommended. The price feed has minutes and main stats at night, but no shots or starters. First test on past games how much a forecast loses without those |
| Bring the three shared documents up to version 2.11 | They describe 2.9 |

## Being tested

| What | Since | Decided when |
| --- | --- | --- |
| Do the picks beat the closing price? | Dec 27 | First look on December 31. Proof needs about 300 players on 14 nights, which the app counts by itself |
| How much of our disagreement with sportsbooks is right, for each stat | Dec 27 | Learned a little every night |
| Threes: 9 of 28 won on the first night | Dec 27 | After 100 threes picks |
| Potential assists as a factor for assists | Dec 27 | When there are about 500 more player games |
| Winners and spreads from adding up the players | Dec 27 | Promising at +0.25% ± 0.10, to be tested again |

## Later, if it proves useful

**The algorithm**

1. **Better minutes forecasts.** Knowing the real minutes would remove 9.5% of our mistakes. Eight ideas failed
   so far, so this needs new information, not new settings.
2. **Bet earlier?** Our edge was larger at opening prices. Measure it on our own picks first.
3. **Test threes, combined stats, steals, blocks and moved lines against real prices**, once the app has
   saved a few weeks of them.
4. **Quarters and halves**, only if the free feed gets prices for them.

**The app**

1. **A diary of bets Raymond really placed**, with stake, result and profit, settled by itself.
2. **Check BetRivers and BET99 prices** against the real apps, 15 bets each (`price-sheet`, then
   `price-score`). A book passes with 90% on the same line and an average payout gap under 1%.
3. **Use by others**, see the end of this page.

Ideas that were tested and left out are in `EXPERIMENTS.md`, so nobody tests them twice.

## Open problems

| Problem | What it means |
| --- | --- |
| Live scores can be 2 minutes old | The free feed allows 1,000 requests a day. Live predictions are not picks |
| bet365 is not in any free feed | Its prices are typed by hand |
| The files on who guarded whom are for personal use only | `MATCHUPS=false` before anyone else uses the app |

## If something is interrupted

- **The PC is switched off or the black window is closed:** nothing is damaged. Files are saved whole or not at
  all. At the next start the app gets what it missed, grades open bets and goes on. A training that was cut off
  continues if it is still night. Prices, live scores and picks of the hours in between are missed.
- **To stop the app:** close the black window, at any moment.
- **Claude Desktop is closed:** Claude stops working on the app. The app itself keeps running.
- **An update is cut off:** the app keeps running the version it has.

## Work log

Newest first.

### Monday, December 28, 2026

| Time | Kind | What |
| --- | --- | --- |
| 1:35 AM | Plan | Three days instead of 14 nights, then a review on December 31. Work runs in four tracks side by side |
| 1:35 AM | Changed | The random overnight search is stopped. The training on each morning's new stats stays |
| 1:23 AM | Safer | The code and its full history are on GitHub, in Raymond's private repository. No keys or data in it |
| 1:25 AM | New, 2.11 | Results lists every pick of a night, with won or lost |
| 1:20 AM | Test, left out | Six new kinds of models next to ours: none better. Better forecasts need new facts, not another model |
| 1:10 AM | Plan | Added: use the night's stats and train right after the last game |
| 1:10 AM | Plan | `TODAY.md` added for the jobs of the day. This page keeps the whole project |
| 12:56 AM | Plan | A plan and a report every morning at 8:24 AM |
| 12:50 AM | Safer | Every file is saved whole or not at all. 25 forced stops in the middle of saving: no damage |
| 12:50 AM | Safer | Updates no longer pause the app, so a cut-off update cannot leave it off |
| 12:41 AM | Problem, fixed | The first start of 2.10 answered slowly for 2 minutes while it removed wrong closing prices |
| 12:41 AM | Bug, fixed | 748 of 779 closing prices of moved lines came from during the game |
| 12:41 AM | Bug, fixed | A price of 76.0 that must be a mistake was recommended |
| 12:41 AM | Bug, fixed | Several bets on one player counted as separate tests |
| 12:34 AM | Result | December 27: 283 of 518 bets won, +5.4% ± 6.6. Sportsbooks were a little more accurate than us |

### Sunday, December 27, 2026

| Version | What |
| --- | --- |
| 2.9 | Live games with predictions that follow the score, "?" help, new My bet, clearer Results. Two bugs from the browser test fixed. Code history in Git |
| 2.8 | Deflections for steals. Picks settled minutes after each game. Live scores and prices at a pace that fits the free requests. A crawler that tests every screen |
| 2.7 | Neural network next to the trees, and stats that start from tonight's minutes: 0.15% to 0.25% better |
| 2.4 to 2.6 | Training for small stats and game results. Winners of the training built in. League-wide scoring surprises |
| 2.1 to 2.3 | Lighter app, more kinds of bets, likely defenders, questionable players |
| 2.0 | Better model for every bet type, tests for each sportsbook, safer service |
| 1.0 | First version: data, model, ratings, screens, record |

## Decisions that stand

1. Odds never influence the judgment of a bet. They are for the return and for reference.
2. Recent games count more than old ones.
3. Only free sources, and no scraping of NBA.com, Basketball-Reference or sportsbooks. One
   exception, Raymond's choice for himself only: files on who guarded whom, which NBA.com's terms do
   not allow for gambling. They must go before anyone else uses the app.
4. The app never places bets.
5. Nothing is called proven without enough results. Bad results are reported too.
6. Raymond starts the app by hand. It does not start with the PC.
7. Work goes in sprints, with a report of changes, problems and questions after each.

## Working on the code

- Windows app folder: `D:\sports-betting`. Update by copying changed files, then changing the
  text in `control.txt` to `run` and a new number. The app keeps running while files are replaced and
  restarts once, so an update that is cut off never leaves it paused. Never open `.env` or `data\phone-key.txt`.
- Checks before every change is saved: `uv run ruff format . && uv run ruff check . && uv run
  mypy && uv run pytest`.
- Every version goes to GitHub as well: `git push origin main`. The repository stays private.
- Raise `VERSION` in `tracking/log.py` whenever the model or rules change by hand, so records are
  never mixed. A rule that only rejects mistakes in the price feed does not count.
- Test new factors on past seasons first, then once on the season kept for the final test.
- Beware of leaks. Twice, a factor looked wonderful because it knew who had really played.

## If others should use it one day

First remove the matchup files. It also needs written permission for each data source, legal advice, a check that users are 19 or
older, accounts, and a real server. PropLine's free plan is for one person.
