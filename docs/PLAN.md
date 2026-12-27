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

## Phase 1: data

- [x] NBA stats since 2021-22, with automatic checks
- [x] Odds, injury and lineup collectors, tested on sample replies
- [x] Price history database
- [x] Odds maths
- [ ] Live test of the collectors with a PropLine key
- [ ] One week of price checks against the apps (`price-sheet`, `price-score`)

A book passes with 15 or more bets checked, at least 90% on the same line, and an
average payout gap of 1% or less. A book that fails stays available, but its price
must be confirmed by hand.

## Phase 2: prediction model

1. Player profiles: minutes, role, shot mix, form, results with teammates out.
2. Defence profiles: shots allowed by zone, three-point rate, assists, rebounds, pace.
3. Minutes model, then points, rebounds, assists and threes.
4. Game model for moneyline, spread and total.
5. Simulation, giving a chance for any line and for legs in the same game.
6. Walk-forward test: tune on 2023-24 and 2024-25, final test on 2025-26.

## Phase 3: rating engine

### Rating rules

Final chance = half basketball model, half market. Testing decides the final split.

| Rule | Requirement |
| --- | --- |
| Basketball case | The model alone gives the bet positive expected value |
| Supporting factors | At least two in favour and no major one against |
| Expected value | At least +3% (parlays +5%) |
| Cautious expected value | Zero or better |
| Chance of winning | At least 40%; lower goes to a long-shot list |
| Price | Under 5 minutes old, quoted by two or more books |
| Player | Not questionable, doubtful or out; 15+ games; 15+ projected minutes |
| Too good to be true | Model and market within 8 percentage points |
| Allowed bet | Not one the NBA told sportsbooks to drop in October 2026 |

| Score part | Points | Full marks | Zero |
| --- | --- | --- | --- |
| Reward (expected value) | 35 | +10% | 0% |
| Risk (chance of winning) | 25 | 70% | 35% |
| Matchup | 15 | All relevant factors agree | They cancel out |
| Confidence (final minus cautious chance) | 15 | 0 points | 5 points |
| Price against other books | 10 | Best available | 2% worse payout |

Grades: A 70+, B 55-69, C 40-54, lower is not shown. Parlays have at most three legs,
one per player, from different games by default. Stakes are a quarter of Kelly, at most
1% of the bankroll.

## Data sources

| Source | Used for | Notes |
| --- | --- | --- |
| hoopR files | Box scores, play-by-play, schedule | Free. From ESPN; rights unclear for a public app |
| PropLine | Odds, props, injuries, lineups | Free key, 1,000 requests a day |
| The Odds API | Ontario game lines for BetMGM and BetRivers | Optional. Free key, 500 credits a month |

Where PropLine's prices apply, by its own documentation: FanDuel Ontario matches the US
price, theScore Bet is the Ontario board, BetMGM is New Jersey, and DraftKings is not
stated. bet365 needs a paid plan, so its prices are typed in by hand.
