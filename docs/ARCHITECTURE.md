# Architecture

Version 2.42, written 2026-12-29.

## In short

One small Python program on your own computer. It downloads stats and prices, judges and rates
every bet, saves everything in one file, and shows it in your browser. There is no server to
rent. The only cost is the price feed, PropLine, at $9 a month.

```
hoopR files ──> stats ──> model ──> judge ──┐
(once a day)            (chances)           ├─> rate at each book ─> screens
PropLine ────> odds ──> database ───────────┘          │
(1 to 5 min)                                           v
                             forecasts and picks ─> graded after the game ─> Results

PropLine scores ─> model/live.py ─> Games (every minute while games are on)
```

## Software

| Part | Used | Why |
| --- | --- | --- |
| Language | Python 3.12, managed by uv | Best tools for statistics; one command installs everything |
| Tables | Polars | Fast enough to rebuild every factor in seconds |
| Model | LightGBM, NumPy, SciPy | The best results on this kind of data, without a graphics card |
| Service | FastAPI, uvicorn, APScheduler | Small, checked inputs, timetable in the same process |
| Database | SQLite | One file, no server, safe against crashes |
| Screens | Plain HTML, CSS and JavaScript, Material Design 3 | Nothing to build or update, about 250 KB |
| Checks | pytest, ruff, mypy | About 390 tests, and a crawler that uses every screen, see the README |

## The parts

Each part may only use the ones above it. A test fails if somebody breaks that.

| Part | Does |
| --- | --- |
| `stats` | Downloads and checks box scores, shots and the schedule |
| `model` | Factors, training, chances. **Cannot reach any price** |
| `odds`, `storage` | Reads the price feeds; keeps everything in the database |
| `rating` | Matches prices to players, judges, applies the rules, builds parlays, finds both sides at two sportsbooks |
| `tracking` | Saves forecasts and picks before tip-off, grades them minutes after each game, and again from the full box scores. Also keeps and settles the bets a person says were placed (`tracking/diary.py`), and follows every pair of Both sides (`tracking/pairs.py`) |
| `collect`, `daily` | The jobs: get prices, get results, train, grade |
| `workers` | Extra processes for training, which end when the app ends |
| `service` | The timetable, the web service and the screens |

## Where the data comes from

| Source | Gives | How often |
| --- | --- | --- |
| hoopR files on GitHub | Box scores, every shot, schedule | Published once a day, about 7:30 AM. From 6 AM we ask every 2 minutes whether they changed, and download them only then. Again at 3 PM for corrections |
| PropLine | Prices, injuries, lineups | From midnight to 9 AM prices every 10 minutes and injuries every hour, or both every hour when few requests are left. Then, until midnight, both every 5 minutes while the next game is more than 6 hours away, then every 2, and every minute in the last hour before a tip-off. Lineups every 20 |
| PropLine, scores | Live scores and clock, players' numbers | One request for all games every minute while any is on. Players' numbers once after each quarter and at the end. A game's bets are settled as soon as it is final |
| Kalshi, official market data | Past prices, for tests only | Not used by the app. Free, no key |
| PropLine, player details | Deflections, passes, touches and more for each player and game | Once a day at 6:45 PM (23:45 UTC), with the requests that would expire 15 minutes later. Newest games first, one request per game. The app works without them |
| Matchup files on GitHub | Who guarded whom in each past game | With the stats. The app works without them |

We do not scrape NBA.com, Basketball-Reference or any sportsbook, because their terms forbid it.
The matchup files come from the same project as the box scores, but NBA.com published them first and
its terms forbid use for gambling. Raymond chose to use them for himself only. `MATCHUPS=false` in
`.env` turns them off at the next start: the files are removed and the model trains again without
them, which takes about five minutes. `MATCHUPS=true` brings both back. Settings shows which it is. They must go before anyone else uses the app.

**How the stats stay fresh.** The full files come once a day, around 7:30 AM. PropLine has nearly every
number of a game minutes after it ends. `stats/early.py` keeps those games in `data/tables/early`. Once
all games of the night are in, the model trains on them and rates the next day, usually around 1 AM. In
the morning the full files replace them and it trains once more. Only shot locations and plus-minus are
missing at night. That costs nothing we could measure: 0.000% ± 0.002 on 42 past nights.

### The 5,000 requests a day

PropLine Hobby, bought by Raymond on December 28, 2026, for $9 a month. They start again at midnight UTC, 7 PM in Toronto in
winter. `service/pace.py` decides how often to ask, from the number that is left. On the free plan, with 1,000 a day, it goes back
to every 3 and 2 minutes by itself. If too few are left for prices and injuries, live scores slow down to every 5 minutes first,
because prices matter for picks and scores do not. What the app does not need is used to test ideas on past prices.

## Live games

`service/scoreboard.py` keeps tonight's games in `data/tonight.json`, so a restart loses nothing.
It holds the last prediction made before each tip-off and never changes it afterwards. The score,
the clock and that prediction give the current one, see `docs/MODEL.md`. The Games screen asks for
news every 20 seconds.

**Live predictions are not picks.** Today's bets and the track record use only predictions made
before tip-off. Live odds move within seconds and our scores can be two minutes old, so a live
"pick" would often be a price that is already gone.

**Other ways we looked at.** A paid feed would be faster but costs money. Reading ESPN's or
NBA.com's pages is against their terms. Training a separate live model on every play was not
needed: the simple update is well calibrated on games it had not seen.

## How every bet goes through the model

1. One download brings the prices of all sportsbooks: about 32,000 prices, 640 KB.
2. Prices for the same bet are grouped: about 30,000 offers become 10,900 different bets.
3. Each different bet is judged **once**. All lines of one player and stat are worked out in one
   step, and the answers are kept until stats, injuries or lineups change.
4. Each bet is then compared with the other sportsbooks' lines close by, rated at each sportsbook's own price, checked
   against the rules and ranked.

With 58,000 rated bets this takes about 9 seconds after new stats or news, and 3 seconds
otherwise, because a bet is judged again only when the forecast changes. Reading and saving the
prices takes about 2 seconds more, every one to five minutes.

This is the right way for two reasons. The chance cannot depend on the sportsbook, so nothing is
worked out nine times. And because step 3 has no access to prices, a price can never influence our
forecast. We tested the alternative, tuning for each sportsbook, and it did no better.

## How light it is

Measured on a small cloud computer with four cores.

| | Version 2.0 | Since version 2.1 |
| --- | --- | --- |
| First screen on a PC | 0.34 s | 0.36 s |
| First screen on a phone with a slow processor | 0.48 s | 0.56 s |
| Other screens | 0.05 to 0.25 s | about the same |
| Size of the day's bets | 820 KB | 90 KB |
| Memory after a morning's training | 930 MB | 370 MB |
| New forecast after injury news | 15 s | 6 s |
| Processor use while waiting | | under 1% |

The forecast runs in a process of its own. It needs up to 2 GB for about two minutes each morning
and gives all of it back.

## The database

`data/nba-picks.db`, one SQLite file. On December 29, 2026, it was 500 MB, and the whole `data` folder about 900 MB.

| Table | Holds | Kept |
| --- | --- | --- |
| `odds_quotes` | Every change of a main line before tip-off | 3 days, then its opening and closing price for good |
| `extra_lines` | The last price of moved lines and "20 or more" bets | 3 days |
| `injury_history`, `lineup_history` | Every change | For good |
| `forecasts` | Our forecast of every player line, and what happened | For good |
| `pairs` | Every pair of Both sides, its prices some minutes later, and the player's number | For good |
| `data/prices`, one small file a day | Every price change before tip-off, and the last price of each moved line. For testing new ways to pick, not used by the app | For good |
| `picks` | Picks that passed the rules, with price and result. Also bets that one rule held back and those of the old way, marked as such | For good, never edited |
| `placed_bets` | Bets a person says were placed, with price, stake and result | For good |
| `poll_log` | When each source answered | For good |

## Safety

- The price key is in `.env` and is never shown, logged or saved with the code.
- Only this computer, and phones that scanned the code, can open the app.
- Pages can only load the app's own files, and other websites cannot start its jobs or pose as it.
- A failed download changes nothing and is written to `data/app.log`. The app restarts by
  itself after a crash.

## Design check, 2026-12-27

What was already right: one direction of dependencies, one place for each rule, ratings that are
replaced as a whole and never half updated, saved picks that cannot be edited, all changes to the
database saved together or not at all, and strict type checks.

| Found | Fixed |
| --- | --- |
| Two pairs of parts depended on each other | Moved three files, and added a test that keeps it that way |
| Two web requests no screen used any more | Removed |
| An unexpected error left old ratings on screen without a warning | The app now says so |
| Another website could have posed as the app in your browser | Refused, and pages may only load their own files |
| Bets were judged one by one | Judged in bulk, so 16 times as many take seconds |
| Raw price downloads grew by about 350 MB a week | Only the last 20 are kept, about 60 MB |
| The price history would have reached several GB a season | After three days, only the opening and closing price of each main line are kept |
| Tests took 2.5 minutes | 22 seconds |
| My bet stopped working with more than eight sportsbooks chosen | All ten work |
| Prices such as 1e99 were accepted, and bets that cannot exist gave an unexplained error | Both get a clear answer |
| An error on a screen was seen by nobody | It is written to `data/app.log`, on this computer only |
| Packing the price replies took longer than all other work on them | Light packing, 7 times as fast |

Left as it is, on purpose: no Docker, no separate database server, no JavaScript framework and no
message queue. They solve problems that one person on one computer does not have. If the app is
ever opened to the public, the service and the database are the first parts to change.
