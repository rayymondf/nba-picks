# Today: Monday, December 28, 2026

Day 1 of 3. What gets done until 11:59 PM, Toronto time. This page is written again every morning. The
three-day plan and the log of everything done are in `PLAN.md`.

**The one goal for today:** find out exactly where the sportsbooks predict better than we do, and which
facts would close that gap.

## What runs side by side

| Track | Job | Finished when | State |
| --- | --- | --- | --- |
| **A. The gap** | Compare our forecasts with the sportsbooks' on 33 past nights and December 27. For each kind of player and situation: who was closer, and why | A ranked list of our weak spots, with margins of error | Under way |
| **A. The gap** | Build a fix for the largest one and test it on four past stretches of games | It wins by 3 margins of error, or is dropped | To do |
| **B. The live app** | After 7:30 AM, forecast December 27 again from the full stats and compare with what the app said that evening | Every gap is explained or fixed | Waits for the stats |
| **C. New facts** | Look for free, allowed sources of facts the model does not have, such as confirmed starters or minutes limits | A short list with what each could gain, or the answer that there is none | To do |
| **D. The app** | Today screen: never show bets that break a rule as if they were picks | Tested on phone, tablet and computer, and installed | Under way |

Tracks run at the same time. Within a track, one job at a time.

## At fixed times

| When | What |
| --- | --- |
| 7:30 AM | Full stats of December 27 arrive. The app trains on them, about 5 minutes |
| 8:20 AM | Report |
| By 6 PM | Everything that passed its test is installed. After that no updates until the games are over |
| 7:30 PM | Night 2: Pelicans at Raptors 7:30, Cavaliers at Celtics 8:00, Warriors at Suns 9:00, Timberwolves at Nuggets 10:30 |
| 1:05 AM | Results of the night |

## Done today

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
