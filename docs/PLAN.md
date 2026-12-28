# Plan and work log

A personal app that rates NBA bets and parlays for sportsbooks in Ontario. It must be free, light
and honest. Raymond uses it on a Windows PC, in `D:\sports-betting`. Other users are optional and
come last.

This page holds the whole project: where it stands, what needs work, what may come later, open problems,
and a log of every change. **What gets done today is in `TODAY.md`.** The numbers behind each decision are
in `EXPERIMENTS.md`, and every version of the code is in Git (`git log`). Times are Toronto time.

Last updated: Monday, December 28, 2026, 5:20 AM.

## Where we are

| Phase | State |
| --- | --- |
| 1. Data | Works. Prices match FanDuel, DraftKings and theScore Bet in Ontario |
| 2. Model | Model 9. Beats simple averages by 3% to 6%. Its player chances are within about 1 point of reality |
| 3. Rating | Rules version 6. Every bet type in the free feed that a fair test was possible for |
| 4. Paper trading | Night 1 of 14 was with model 6. The count starts again with model 9, because it makes other picks. **No proof yet that picks make money** |
| 5. Screens | Live games, "?" explanations and a new My bet. Raymond is trying them |
| Running it | Version 2.19 on the PC. Updates, results, daily plan and report run by themselves while Claude Desktop is open |
| 6. Others using it | Not started, and optional |

On 33 days of past prices, bets that passed the rules returned +2.5% to +4.7%, with a margin of error
of 2 to 2.5. That could still be luck.

## The three days

Raymond gives the model three more real nights. On **Thursday, December 31, in the morning**, we look at the
results together and decide how to go on. This plan was rewritten after reading papers and other projects, and after
measuring 6,750 past lines. The numbers are in `EXPERIMENTS.md`, "Where the sportsbooks beat us".

**What we learned first**

1. **Another kind of model does not help.** We tried six, and the papers and projects say the same.
2. **Knowing who starts matters far more than the model.** Not knowing the five costs about 0.35%. Weighing both
   outcomes by each player's chance to start wins that back.
3. **Assists are a weak spot of their own.** Sportsbooks are clearly better there.
4. **Repairing minutes afterwards gains nothing**, although bench players do play a little more than we say.
5. **We don't know yet if betting early is better.** The past test that suggested it already knew who would play.

| Day | Work | Games that night |
| --- | --- | --- |
| Mon, Dec 28 | Starting-five estimate, three causes of too many unders, and better assists: done, versions 2.14 to 2.17. Compare last night's live forecasts with the full stats | 4 |
| Tue, Dec 29 | Test the winners once more on games kept apart. Install before the evening | 9 |
| Wed, Dec 30 | Leave the model alone. Repair only faults. Prepare the review | 6 |
| Thu, Dec 31 | Review: go on, change direction, or stop | |

**The targets**

| Smaller is better | Now | Good result by December 31 |
| --- | --- | --- |
| Sportsbooks ahead of us at the last price, 6,750 past lines | 0.0014 ± 0.0018 | Zero or below |
| The same, assists only | 0.0078 ± 0.0025 | Half of it |
| Sportsbooks ahead of us on real nights, December 27 | 0.0094 ± 0.0037 | Under 0.004 over all nights |

These are goals, not promises. **What we will not know by then:** whether the picks make a profit. Three nights are
too few for that. The app keeps counting by itself, without any work.

## What needs work

Most important first. Jobs move from here to `TODAY.md`.

| Job | Why |
| --- | --- |
| Minutes: where do the misses of 4 minutes come from? | This is what holds us back most. Split them into blowouts, fouls, injuries and coaches, to see how much could be known before the game. Then work only on that part |
| Assists, the rest of the gap | Version 2.17 closes about a tenth of it. Most of the books' lead in assists is still unexplained |
| When to bet | The app counts picks made before and after the fives are known apart. If early picks keep doing worse, the app says so or waits |
| What the live app loses | December 27 was worse than the past nights. That can be luck, or something past tests cannot show |
| Watch unders and overs | The app counts them apart since 2.17. All causes found so far were real, but we don't know yet if that is all |

## Being tested

| What | Since | Decided when |
| --- | --- | --- |
| Two rules that show no sign of helping: "two reasons for it" and "nothing strongly against it" | Dec 28 | First look on December 31. Dropped only if the bets they hold back keep doing as well as the picks |
| Every other pass rule, on live results | Dec 28 | Results counts the bets that each rule alone held back |
| Do the picks beat the closing price? | Dec 27 | First look on December 31. Proof needs about 300 players on 14 nights, which the app counts by itself |
| How much of our disagreement with sportsbooks is right, for each stat | Dec 27 | Learned a little every night |
| Threes: 9 of 28 won on the first night | Dec 27 | After 100 threes picks |
| Potential assists as a factor for assists | Dec 27 | Second test: +0.061% ± 0.038, not proven. Again at the end of January, with one more stretch of games |
| Winners and spreads from adding up the players | Dec 27 | Promising at +0.25% ± 0.10, to be tested again |

## Later, if it proves useful

**The algorithm**

1. **Test threes, combined stats, steals, blocks and moved lines against real prices**, once the app has
   saved a few weeks of them.
2. **Quarters and halves**, only if the free feed gets prices for them.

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
| 5:20 AM | Research | What holds us back, asked by Raymond: minutes nobody knows beforehand, luck, and the sportsbooks' cut of 6.6%. Ours and their chances mixed beat their last price by three margins |
| 5:20 AM | Changed, 2.19 | Rules 6: the realistic return must be at least 2%, not 0%. On past prices, bets under 2% were worth nothing against the last price and those over it +3.1% ± 0.5, in both halves of the test. About 4 in 10 picks fall away |
| 5:20 AM | New, 2.19 | The app follows every bet that a single rule held back. Results shows how they do, so each rule is tested every night |
| 5:20 AM | Test | Every pass rule on 44 days of past prices, asked by Raymond. Only the realistic return is proven to help. Dropping rules or ranking differently: not proven better |
| 4:35 AM | Changed, 2.18 | Went through every screen as a new user. Reasons say "+3%" instead of "+3 points", which looked like points scored. Results shows overs, unders, early and late picks and every sportsbook in one table. One sentence about nightly training was out of date |
| 4:10 AM | New, 2.17 | Better assists: slower averages, and how often tonight's teammates score from a pass. +0.147% ± 0.036 on five past stretches. Other stats unchanged. On 1,993 past lines the sportsbooks' lead goes from 0.0078 to 0.0069 |
| 4:10 AM | New, 2.17 | Results counts overs and unders apart, and picks made before and after the starting fives are known |
| 4:10 AM | Test, left out | Potential assists: +0.061% ± 0.038, not proven. Pairs of passer and scorer: nothing |
| 4:10 AM | Changed | The three shared documents describe the newest version |
| 3:32 AM | Bug, fixed, 2.16 | A player ruled out overnight still counted as playing, because the league's report of his last game called him available. Draymond Green for tonight |
| 3:32 AM | New rule, 2.16 | A pick waits when we and the sportsbooks are more than 20 points apart on who wins that game. With everyone known that happened in 1.6% of 2,867 games, so somebody is probably missing |
| 3:32 AM | Checked | 50 of the 97 picks for tonight are unders in Cavaliers at Celtics. On past games where we forecast far under the season averages, we were right on average. No fault found |
| 3:20 AM | Bug, fixed, 2.15 | The live app counted deep reserves who were not in uniform, about one per team, so regulars got too few minutes and points. On 45 past days the cure is better on all five stretches, +0.16% ± 0.08 |
| 3:20 AM | Result | The points fix of 2.14 was real but small: still 67 of 74 picks for December 28 were unders |
| 2:28 AM | New, 2.14 | The app estimates who starts and weighs both outcomes until the team confirms its five. The bet shows the chance to start |
| 2:28 AM | Bug, fixed | The app leaned to unders for points: 75 of the first 83 different picks for December 28. The shape around our forecast was wrong. Better on all five past stretches, +0.074% ± 0.021 |
| 2:28 AM | Bug, fixed | After an update, bets already picked by the old version kept the old numbers in the record |
| 2:05 AM | New, 2.13 | Right after the last game the app takes in the night's stats, trains and rates the next day. Asked by Raymond. Test on 42 past nights: nothing lost against waiting for the morning |
| 2:05 AM | Changed | Clearer words for two warnings: few minutes, and far from the sportsbooks |
| 1:52 AM | New, 2.12 | Today never shows bets that break a rule as if they were picks. The overnight search is off on the PC too |
| 1:52 AM | Test, wins | An estimate of the starting five, weighing both outcomes: +0.34% ± 0.11 on 49 past days. To be built next |
| 1:52 AM | Test, left out | Four ways to repair the minutes afterwards: no real gain |
| 1:33 AM | Research | Papers, seven projects and 6,750 past lines: we are weakest at assists and at minutes of changing roles. Plan rewritten |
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
