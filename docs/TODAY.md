# Today: Monday, December 28, 2026

Day 1 of 3. What gets done until 11:59 PM, Toronto time. This page is written again every morning. The
three-day plan and the log of everything done are in `PLAN.md`.

**The one goal for today:** replace the way picks are chosen by one that did better in a fair race, and start proving it
on real nights. The reasons are in `PLAN.md`.

## What runs side by side

| Track | Job | Finished when | State |
| --- | --- | --- | --- |
| **1. New way to pick** | Other sportsbooks' prices and our own chance choose together | Installed before 6 PM | Version 2.20 |
| **2. Race of prototypes** | One base and several different ideas, the same test for all | Every version has a result in `EXPERIMENTS.md` | First round done, 15 versions. Second round done: Kalshi's past prices, and slow sportsbooks after news. No change to the app yet |
| **3. Old against new** | Follow the old way in the background | Results shows both after tonight | Built, version 2.20 |
| **4. Prediction markets** | Polymarket and Kalshi as extra judges | Prices are saved for tonight's games | Built, version 2.20 |
| **5. The live app** | After 7:30 AM, forecast December 27 again from the full stats and compare with what the app said that evening | Every gap is explained or fixed | Waits for the stats |
| **6. Fresh right away** | After the last game: take in the stats, train, and rate the next day | First seen working after tonight's games | Built, version 2.13 |

Stopped today, because it gains too little: training for better settings, and new basketball factors.

## At fixed times

| When | What |
| --- | --- |
| 7:30 AM | Full stats of December 27 confirm the early ones. The app trains once more, about 5 minutes |
| 8:20 AM | Report |
| By 6 PM | Everything that passed its test is installed. After that no updates until the games are over |
| 7:30 PM | Night 2: Pelicans at Raptors 7:30, Cavaliers at Celtics 8:00, Warriors at Suns 9:00, Timberwolves at Nuggets 10:30 |
| About 1 AM | Results of the night, training, and the first picks for Tuesday |

## Done today

- Every price change is now kept in a small file a day (version 2.21). Moved lines tested and dropped.
- Third round: early bets beat the last price by more. Nothing else held up twice, so no rule changes.
- Kalshi's past prices: as accurate as the sportsbooks, and it moves first. Not enough proof to give it a bigger say.
- Slow sportsbooks: when the others just moved, the one that had not was the best place to bet. 224 bets on 12 games, so not proven.
- Other free price feeds compared: none worth adding. Asking more often would find few more bets.
- A race of 15 versions of 7 different ideas. Reading every sportsbook's line, also when it differs a little, wins clearly.
- Missed minutes: most of it happens during the game, so it cannot be known before.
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
