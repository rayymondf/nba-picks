# Today: Monday, December 28, 2026

Day 1 of 3. What gets done until 11:59 PM, Toronto time. This page is written again every morning. The
three-day plan and the log of everything done are in `PLAN.md`.

**The one goal for today:** lose less in the hours when nobody knows yet who starts. That part is built, and
so is a better forecast for assists, our weakest stat. The reasons are in `PLAN.md`.

## What runs side by side

| Track | Job | Finished when | State |
| --- | --- | --- | --- |
| **A. Starting five** | Estimate each player's chance to start, and weigh both outcomes until the team confirms | Built, tested and installed before 6 PM | Done, version 2.14 |
| **G. Lean to unders** | Find out why nearly all picks were unders, and cure it | The picks are no longer nearly all unders | Three causes cured, versions 2.14 to 2.16. The rest is mostly one game, Cavaliers at Celtics. Counted again after tonight |
| **B. Assists** | Who passes when the usual passer is out, and how his teammates shoot | It wins on past seasons by 3 margins of error, or is dropped | Done, version 2.17. +0.147% ± 0.036 on five stretches. Potential assists not proven, left out |
| **C. Early or late picks** | Count picks made before and after the five is known | Results shows it every night | Built, version 2.17. Overs and unders are counted apart too |
| **D. The live app** | After 7:30 AM, forecast December 27 again from the full stats and compare with what the app said that evening | Every gap is explained or fixed | Waits for the stats |
| **F. Fresh right away** | After the last game: take in the stats, train, and rate the next day | First seen working after tonight's games | Built, version 2.13. Training on the night's stats worked at 2:09 AM |
| **E. The screens** | Today shows only bets that pass every rule | Tested on phone, tablet and computer, and installed | Done, version 2.12 |
| **I. The pass rules** | Test each rule on past prices, and change only what is proven | Every rule has a verdict in `EXPERIMENTS.md` | Done, version 2.19. One limit changed, realistic return from 0% to 2%. Live results now test every rule |
| **J. Minutes** | Find out how much of our 4-minute misses could be known before the game | A table of causes in `EXPERIMENTS.md`, and one idea to test or none | Next |
| **H. As a new user** | Go through every screen as someone who has never seen the app | Every unclear word or number is fixed | Done, version 2.18. Four things changed |

Tracks run at the same time. Within a track, one job at a time.

## At fixed times

| When | What |
| --- | --- |
| 7:30 AM | Full stats of December 27 confirm the early ones. The app trains once more, about 5 minutes |
| 8:20 AM | Report |
| By 6 PM | Everything that passed its test is installed. After that no updates until the games are over |
| 7:30 PM | Night 2: Pelicans at Raptors 7:30, Cavaliers at Celtics 8:00, Warriors at Suns 9:00, Timberwolves at Nuggets 10:30 |
| About 1 AM | Results of the night, training, and the first picks for Tuesday |

## Done today

- Pass rules: each one tested on 44 days of past prices. One changed. Two show no sign of helping and are followed on live results.
- Assists: slower averages, and how often tonight's teammates score from a pass. About a tenth of the books' lead is gone.
- Too many unders: two causes found and cured. One in the shape of points, one in who counts as available. And a player ruled out overnight no longer counts as playing.
- Starting-five estimate built. Bets show the chance to start.
- Research: how sportsbooks make their lines. Not public, but much like ours, with faster news.
- Repairing minutes afterwards: four ways tested, no real gain, dropped.
- What a wrong starting five costs: measured on 49 past days.
- Research: papers, seven projects, and 6,750 past lines compared with ours.
- Six new kinds of models tested, none better. The algorithm stays as it is.
- The random overnight search is stopped. Over 500 tries gained about 0.05%.
- Results lists every pick with won or lost (version 2.11).
- The code and its history are on GitHub, private.
- Results, the plan and the report come by themselves. Files survive a sudden stop.

## Not today

- Changing the model because of one night. A change must win on past seasons.
- Bets with real money. There is no proof yet that the picks make a profit.
- Other wishes and ideas. They wait in `PLAN.md`.

## Rules

1. Sportsbook prices show us where to look. They never go into a forecast.
2. An idea gets one fair test. If it does not win, it is written down and dropped the same day.
3. A number is only written down after it was measured. Guesses are called guesses.
4. If Claude Desktop is closed, the work stops and goes on at the first unfinished job.
