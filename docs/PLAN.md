# Build plan

A phase ends only when its exit test passes.

| Phase | Builds | Exit test |
| --- | --- | --- |
| 1. Data | Stats, odds, injury and lineup collection | Stats checks pass; feed prices match the Ontario apps |
| 2. Prediction model | Chances for player and game bets, from basketball data only | Beats a simple baseline on unseen games; each probability band is within 3 points of reality |
| 3. Rating engine | Fair prices, rules, 0-100 scores, parlays, stakes | Rules behave as written on recorded odds; independent audit passes |
| 4. Paper trading | Daily picks, grading, track record, FastAPI service | At least 300 picks with no money; they beat the closing price on average |
| 5. Frontend | Web app in Google's Material Design 3 | Every pick can be found, understood and checked on a phone and a computer |
| 6. Public readiness | Data rights, legal review, 19+ gate, hosting | Written clearance for each data source and legal advice received |

If phase 2 or 4 fails, the app may compare prices but must not recommend bets.

## What the app does for the user

- Pick a sportsbook and see the day's top picks at that book's prices.
- Build your own pick or parlay and have it rated by the same rules, at that book's
  price. Where the book has no feed (bet365), type the price in.
- A bet that breaks a rule still gets its rating, with the broken rules listed.
- Picks rebuild through the day as injuries, lineups and prices change.
- Stay light: one small service and one database, no paid servers needed for one user.

## Phase 1: data

- [x] NBA stats since 2021-22, with automatic checks
- [x] Odds, injury and lineup collectors, tested on sample replies
- [x] Price history database
- [x] Odds maths
- [x] Live test of the collectors with a PropLine key (2026-12-26)
- [ ] One week of price checks against the apps (`price-sheet`, `price-score`)

A book passes with 15 or more bets checked, at least 90% on the same line, and an
average payout gap of 1% or less. A book that fails stays available, but its price
must be confirmed by hand.

## Phase 2: prediction model

Approved by the owner on 2026-12-26, with more weight on recent games.

1. Profiles describe players and teams as they are now. Recent games count more and
   earlier seasons fade; how fast was measured, not assumed (docs/EXPERIMENTS.md).
   Older seasons only teach general patterns, such as what a rest day does.
2. Player factors: minutes, role, shot mix, form, days off, results against this
   opponent.
3. Team factors: who is out, pace, shots allowed by zone and style, results allowed by
   position, strength, rest, travel, altitude.
4. Minutes model, then points, rebounds, assists and threes.
5. Game model for moneyline, spread and total.
6. Simulation, giving a chance for any line and for legs in the same game.
7. Walk-forward test: choose settings on 2023-24 and 2024-25, then score 2025-26 once.
   The season under way is a second unseen check.
8. A group of factors stays only if removing it makes unseen predictions worse.
9. Stats refresh twice a day, and the model retrains after the morning refresh. If the
   stats are more than a day behind, no picks are shown.

## Phase 3: rating engine

The order is fixed. The owner asked that odds never influence the judgment of a bet.

1. **Judge.** The model gives a chance and a cautious chance without seeing any price.
   The cautious chance allows for how far eight models, each trained on a random half of
   the games, stray from the full one.
2. **Price.** The payout at the chosen book gives the expected value. A payout is needed
   to know the return; it does not change the chance.
3. **Compare.** The market's implied chance is shown next to ours for reference. It never
   changes the chance or the score. A gap over 12 points holds the pick for a news check.

### Rating rules

| Rule | Requirement |
| --- | --- |
| Supporting factors | At least two in favour and no major one against |
| Expected value | At least +3% (parlays +5%) at the chosen book |
| Cautious expected value | Zero or better |
| Chance of winning | At least 40%; lower goes to a long-shot list |
| Price | Under 5 minutes old, quoted by two or more books |
| Player | Not questionable, doubtful or out; 15+ games; 15+ projected minutes |
| Too good to be true | Within 12 percentage points of the market, or held for a news check |
| Fresh stats | Last night's games are included |
| Kind of bet | Player bets only. Game lines are rated but held back until paper trading supports them |
| Allowed bet | Not one the NBA told sportsbooks to drop in October 2026 |

A factor is in favour or against when replacing it with a league-average value moves the
chance by 1 point or more. Three points or more against is major.

| Score part | Points | Full marks | Zero |
| --- | --- | --- | --- |
| Reward (expected value) | 35 | +15% | 0% |
| Risk (chance of winning) | 25 | 70% | 35% |
| Basketball factors | 15 | All agree | They cancel out |
| Confidence (chance minus cautious chance) | 15 | 0 points | 10 points |
| Payout against other books | 10 | Best available | 2% worse payout |

Grades: A 70+, B 55-69, C 40-54, lower is not shown. Parlays have at most three legs.
The app only suggests parlays with one leg per game. Your own parlay can use one game: legs
are combined with measured links between results, and rated at the whole price your app shows.
Stakes are a quarter of Kelly, at most
1% of the bankroll.

Limits and weights are starting values. They stay locked during paper trading and
change only on its evidence, because no free source has past prices to test them on.

## Phase 4: paper trading

- [x] Every pick that passes the rules is logged once, with its price, before tip-off. The
      log also keeps game lines that pass every other rule, to test them without
      recommending them.
- [x] Closing price: the last one the book showed within 30 minutes of tip-off
- [x] Grading from the box score. A player who does not play voids the bet.
- [x] Track record: the same bet at several books counts once, at the best price
- [x] FastAPI service on this computer only (`nba-picks start`)
- [ ] 300 graded picks. The app must be running before tip-off to log picks and closing
      prices; days it is off are simply missing.

Everything is stored in one SQLite file, `data/nba-picks.db`, so no database server is
needed.

## Phase 5: frontend

Plain HTML, CSS and JavaScript in `src/nba_picks/service/web`, with Google's Material
Design 3 colors, type, shapes and layouts. There is nothing to compile and it is under
100 KB, font included. `theme.css` was made with Google's material-color-utilities.

- [x] Picks, My bet and Record screens, for phone and computer sizes, light and dark
- [x] Each pick shows its reasons, score, broken rules and price age
- [ ] The owner has used it for a week and can find and understand every pick
- [x] Reaching it from a phone on the same Wi-Fi, through a private link shown as a code in
      Settings. Other devices on that Wi-Fi are refused.

## Data sources

| Source | Used for | Notes |
| --- | --- | --- |
| hoopR files | Box scores, play-by-play, schedule | Free. From ESPN; rights unclear for a public app |
| PropLine | Odds, props, injuries, lineups | Free key, 1,000 requests a day |
| The Odds API | Ontario game lines for BetMGM and BetRivers | Optional. Free key, 500 credits a month |

Where PropLine's prices apply, by its own documentation: FanDuel Ontario matches the US
price, theScore Bet is the Ontario board, BetMGM is New Jersey, and DraftKings is not
stated. bet365 needs a paid plan, so its prices are typed in by hand.
