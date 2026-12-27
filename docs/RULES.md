# Rating rules, version 3

Used by `src/nba_picks/rating`. The order is fixed, because the owner asked that odds never
influence the judgment of a bet.

1. **Judge.** The model gives a chance and a cautious chance without seeing any price.
2. **Price.** The payout at the chosen book gives the expected value.
3. **Compare.** The sportsbooks' chance is shown next to ours. It can hold a bet back and make
   the stake smaller. It never changes our chance or the score.

| Rule | Requirement |
| --- | --- |
| Supporting factors | At least two in favour and no major one against |
| Expected value | At least +3% (parlays +5%) at the chosen book |
| Cautious expected value | Zero or better |
| Realistic value | Zero or better after keeping 39% of our disagreement with the sportsbooks |
| Chance of winning | At least 40% |
| Price | Under 5 minutes old, quoted by two or more books, and priced on both sides somewhere |
| Player | Not questionable, doubtful or out; 15+ games; 15+ projected minutes; not the first game after 17 or more days out |
| Too good to be true | Within 12 percentage points of the market, or held for a news check |
| Fresh stats | Last night's games are included |
| Kind of bet | Player bets only. Game lines are rated but held back |
| Allowed bet | Not one the NBA told sportsbooks to drop in October 2026 |

A factor is in favour or against when replacing it with a league-average value moves the chance
by 1 point or more. Three points or more against is major.

| Score part | Points | Full marks | Zero |
| --- | --- | --- | --- |
| Reward (expected value) | 35 | +15% | 0% |
| Risk (chance of winning) | 25 | 70% | 35% |
| Basketball factors | 15 | All agree | They cancel out |
| Confidence (chance minus cautious chance) | 15 | 0 points | 10 points |
| Payout against other books | 10 | Best available | 2% worse payout |

Grades: A 70+, B 55-69, C 40-54, lower is not recommended. Parlays have at most three legs. The
app only suggests parlays with one leg per game. Your own parlay can use one game: legs are
combined with measured links and rated at the whole price your app shows. Stakes are a quarter
of Kelly on the realistic chance, at most 1% of the bankroll.

The rules stay locked while picks are tracked, so the record means something. The 39% was
measured on 6,881 real lines with version 2 of the model. Version 3 gave 36% ± 10 at closing
prices and 52% ± 9 at opening prices, so the cautious value was kept.
