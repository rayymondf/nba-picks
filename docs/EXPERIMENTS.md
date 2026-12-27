# Experiments

Settings are chosen on 2023-24 and 2024-25. 2025-26 is the final test and is scored
once per model version. Only players with 15 or more games this season and 15 or more
recent minutes are scored, unless noted. Lower error is better.

## Model 1

Scored on 2025-26: not yet.

### How much recent games should count

43,707 player games. Squared error when a player's past average predicts the next game.

| Predicting | Best fade for past games | Error | All seasons counted equally | This season only, equally |
| --- | --- | --- | --- | --- |
| Minutes | half every 5 games | 40.5 | 59.6 | 46.4 |
| Points | half every 20 games | 28.65 | 30.18 | 29.53 |
| Rebounds | half every 40 games | 5.01 | 5.13 | 5.20 |
| Assists | half every 12 games | 3.20 | 3.42 | 3.33 |
| Threes | half every 40 games | 1.496 | 1.539 | 1.537 |

Keeping about 30% of last season's weight was best for most, so it is used for all.
Very short memories are worse: with points halved every 3 games the error rises to 29.98.

### Whether old seasons should be used in training

Training examples were faded by age. 42,305 player games.

| Fade | Minutes error | Points error |
| --- | --- | --- |
| None | 32.49 | 3.390 |
| Half every 2 years (used) | 32.46 | 3.390 |
| Half every year | 32.56 | 3.391 |
| Half every 6 months | 32.75 | 3.399 |
| Half every 3 months | 33.11 | 3.411 |

Old seasons do not describe players here, only general patterns. Dropping them hurts.

### Which factors help

Change in error after removing a group and training again. Positive means it helped.
Changes under about 0.05% are within noise.

| Group | Minutes | Points | Rebounds | Assists | Threes | Decision |
| --- | --- | --- | --- | --- | --- | --- |
| Teammates out | +2.68% | +1.37% | +0.63% | +1.02% | +0.31% | Keep |
| Teammates available tonight | +2.35% | +0.87% | +0.59% | +0.53% | +0.25% | Added |
| Recent form | +1.50% | +0.20% | +0.10% | +0.11% | +0.09% | Keep |
| Results by position against this defence | -0.01% | +0.14% | +0.02% | +0.19% | +0.16% | Keep |
| Rest, travel, home | +0.37% | +0.03% | 0.00% | +0.06% | +0.11% | Keep |
| Opponents out | +0.24% | -0.03% | +0.01% | 0.00% | +0.02% | Keep |
| Team strength and pace | +0.13% | -0.02% | -0.04% | +0.02% | +0.05% | Keep |
| Player's record against this opponent | -0.10% | 0.00% | -0.03% | +0.05% | +0.07% | Keep, weak |
| Shot zones allowed and matchup fit | -0.07% | -0.02% | -0.01% | 0.00% | +0.05% | Keep, weak |
| Player's shot mix | 0.00% | 0.00% | -0.02% | +0.06% | +0.04% | Keep, weak |
| Own team's defensive style | -0.26% | -0.05% | -0.03% | +0.07% | +0.02% | Removed |
| Past games without a star teammate | +0.01% | +0.02% | -0.01% | -0.07% | +0.01% | Removed |

### Shape of the results

- One spread around the expected value made points too confident: bets given 94% won
  90%. Modelling playing time separately and fitting the spread to total misses brought
  every player band within 2.5 points on the validation seasons.
- League scoring can shift within a season, as in March 2024. A league average over the
  last two weeks of game days was added to the totals model.
