# Experiments

Settings are chosen on 2023-24 and 2024-25. 2025-26 is the final test and is scored
once per model version. Only players with 15 or more games this season and 15 or more
recent minutes are scored, unless noted. Lower error is better.

## Model 1

Never scored on 2025-26. Model 2 replaced it first.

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

## Model 2

Model 1 plus the factor groups below, team power ratings, and a blend of 70% tree model
and 30% Poisson regression. Everything was chosen on 2023-24 and 2024-25.

### New factors

Change in error on 33,053 player games, with its standard error. Negative is better.

| Group | Minutes | Points | Rebounds | Assists | Decision |
| --- | --- | --- | --- | --- | --- |
| Minutes over the last 4, 7 and 14 days | -0.63% ± 0.12 | -0.22% ± 0.05 | -0.15% ± 0.05 | -0.08% | Added |
| Plus-minus | -0.21% ± 0.08 | | | | Added |
| Win record and stage of season | -0.20% ± 0.08 | -0.06% | -0.08% | | Added |
| Tip time and national TV | -0.19% ± 0.08 | -0.10% ± 0.04 | | | Added |
| Opponents available tonight | -0.14% ± 0.08 | -0.07% | -0.07% | | Added |
| Form at several speeds | | | | -0.15% ± 0.05 | Added |
| Games since an injury | -0.12% ± 0.08 | | | | Left out, weak |
| Shooting luck, former team, home and away split, referees | | | | | Left out, noise |

For games, plus-minus cut the margin error by 0.62% ± 0.30 and power ratings cut the
total error by about 2% ± 0.46. Referees cut the total error by 1.45% ± 0.38, but no
permitted source gives tonight's crew automatically, so they are left out.

A 25% share of Poisson regression cut the error of all four stats by 0.11% to 0.25%
(standard error 0.04) and did not help minutes. Predictions were not off by a constant
amount, so no recalibration step was added.

### Scores

Improvement in log loss over the better of two simple averages (season, last ten games).
For games the comparison is a team rating alone.

| Bet | 2023-24 and 2024-25 (tuning) | 2025-26 (final test) | 2026-27 to Dec 25 |
| --- | --- | --- | --- |
| Points | 5.4% | 5.7% | 3.9% |
| Rebounds | 4.3% | 4.5% | 3.8% |
| Assists | 5.3% | 5.5% | 3.5% |
| Threes | 2.9% | 3.0% | 1.9% |
| Margin | 1.4% | 1.5% | 1.8% |
| Total | 7.3% | 5.8% | 2.7% |

- Player chances in 2025-26 were within 2.3 points of what happened in every band.
- Totals came out too high: overs won 2.8 points less often than predicted in 2025-26
  and 5.2 points less in 2026-27.
- The first two attempts at the final test failed. One crashed. The other left player
  chances empty because ten games had only one team's rows. The fixes changed no setting,
  but game results from the second attempt had been seen by then.
- Player lines here are made up around each player's average, so this shows honest
  chances, not that the model beats a sportsbook.

### Against real point spreads

2,454 games in 2023-24 and 2024-25, spreads as recorded in the play-by-play files.

| | Average miss | Winner picked |
| --- | --- | --- |
| Sportsbooks | 10.68 points | 69.3% |
| Our model | 10.99 points | 67.4% |

Betting our side of every spread would have won 49.0% (52.4% is needed at -110). Larger
disagreements did no better, and no blend of the two beat the spread itself. Game lines
are therefore rated but not recommended until paper trading shows otherwise.

## Same-game parlays (2026-12-27)

Links between results in one game, after allowing for what the model already expected.
Measured on 2023-24 and 2024-25 (33,053 player games), then checked on 2025-26 and
2026-27 to Dec 25 (19,740 player games) without changes. Each value is the correlation
that best explains how often two bets near even odds won together.

| Pair | Measured | Unseen games |
| --- | --- | --- |
| Same player: points and threes | 0.72 | 0.73 |
| Same player: points and rebounds | 0.28 | 0.27 |
| Same player: assists and rebounds | 0.22 | 0.21 |
| Same player: points and assists | 0.16 | 0.16 |
| Points and own team's margin | 0.15 | 0.14 |
| Points and total points | 0.15 | 0.13 |
| Teammates: points and points | -0.05 | -0.06 |
| Opponents, any pair | -0.02 to 0.01 | -0.02 to 0.02 |

The full list is in `rating/together.py`. Opponents are treated as unrelated.

Three-leg parlays on the unseen games, 6,481 of each kind:

| Kind | Our chance | If unrelated | Won |
| --- | --- | --- | --- |
| One player, three stats, same side | 18.8% | 12.7% | 18.5% |
| Points, threes and own team's margin | 20.0% | 12.4% | 18.7% |
| Three random bets | 12.6% | 12.6% | 13.0% |

The second kind came out 1.2 points too high, about 2.5 standard errors. Sportsbooks price
these links too, so a same-game parlay is only worth it at the whole price the app shows.

## Model 3 (2026-12-27)

Change in error on 15,053 unseen player games in 2023-24 and 2024-25, compared with model 2.
Negative is better.

| Idea | Minutes | Points | Rebounds | Assists | Threes | Decision |
| --- | --- | --- | --- | --- | --- | --- |
| Three kinds of trees, averaged | -0.36% ± 0.08 | -0.04% ± 0.02 | -0.04% | -0.04% | -0.02% | Kept |
| The same with team shares, shared chances and middle results | -0.49% ± 0.10 | -0.07% ± 0.02 | -0.06% ± 0.02 | -0.16% ± 0.03 | -0.05% ± 0.02 | **Model 3** |
| Four kinds of trees | about the same | | | | | Left out, slower |
| One kind, four random starts | -0.30% | | | | | Left out |
| Slower learning | -0.22% | | | | | Left out |
| Simpler trees, per-possession stats, competitive minutes, game strength | | | | | | Left out, no gain |
| Other shapes for the spread of results | | | | | | Left out, no gain |

The team-share factors first looked far better, with 4% off the minutes error. That was a leak:
they added up only the teammates who really played. Counted over everyone available, the gain is
the small one above.

### Final test, 2025-26

| Bet | Model 2 | Model 3 |
| --- | --- | --- |
| Points | 5.7% | 5.8% |
| Rebounds | 4.5% | 4.6% |
| Assists | 5.5% | 5.6% |
| Threes | 3.0% | 3.0% |
| Points + rebounds, points + assists | | 6.1%, 6.5% |
| Rebounds + assists, all three | | 6.0%, 6.7% |
| Margin, total | 1.5%, 5.8% | 1.5%, 5.8% |

The largest gap between our chance and what happened was 0.9 points, over 388,044 player chances
in ten bands. It was 2.3 points in model 2. Totals still come out too high.

This season was already used once for model 2, so it is no longer fully untouched. It was not
used to choose anything in model 3.

### First night of training: version 3.1

A 25-minute trial tested 13 changed versions. One won twice, so it is in use: more and more
detailed trees that need fewer games to see a pattern.

| Games | Change in all mistakes together |
| --- | --- |
| Four stretches of 2024-25 and 2025-26 | -0.054% ± 0.009 |
| The latest 45 days of this season, checked once | -0.035% ± 0.013 |

The gain is real but tiny. It will not turn a losing bet into a winning one. The final test and
the test against real prices were done with version 3.0.

## Real sportsbook prices (2026-12-27)

6,669 main player lines (points, rebounds, assists) quoted by two or more books on 33 days, Nov 12
to Dec 25, 2026. Each month was predicted by a model that had not seen it. The prices come from a
public record without a licence, so they are used for this private test only and are not in the
app.

| Smaller is better | Ours | Books | Difference |
| --- | --- | --- | --- |
| Opening, all | 0.6878 | 0.6881 | -0.0003 ± 0.0018 |
| Closing, all | 0.6903 | 0.6880 | +0.0023 ± 0.0016 |
| Closing, points | 0.6957 | 0.6928 | +0.0029 ± 0.0029 |
| Closing, rebounds | 0.6835 | 0.6868 | -0.0034 ± 0.0025 |
| Closing, assists | 0.6918 | 0.6834 | +0.0084 ± 0.0029 |

How much of our disagreement with the books was right: 52% ± 9 at opening, 36% ± 10 at closing.
Model 2 gave 39% ± 9 at closing, on 6,881 lines. The app uses 39%.

Bets by rule. The share was learned without the week being tested. Errors allow for bets in the
same game.

| Prices | Our estimate at least +3% | And a realistic return above zero |
| --- | --- | --- |
| Closing, each book on its own line | +1.0% ± 1.8, claimed +8.1% | +4.7% ± 2.5 (4,036 bets at 7 books) |
| Opening | +0.9% ± 1.9, claimed +8.4% | +2.5% ± 2.0 (9,272 bets at 7 books) |
| Best of eight books, closing | +2.8% ± 1.7 | +3.2% ± 2.0 |

- Our own estimate promises several times too much. The realistic return is far closer.
- The same bet at seven books is counted seven times above, so there are far fewer separate bets.
- Tuning for each book: +3.6% ± 2.4 closing, +2.4% ± 2.0 opening. No better than one setting.
- Tuning for each stat: +3.8% ± 2.5 closing, +2.9% ± 2.2 opening. No better either.
- None of these returns is two full margins above zero. Profit is not proven.

## More bet types (2026-12-27)

### Steals, blocks and turnovers

Chosen on four past stretches of games, then scored on all of 2025-26. "Better" is against the
better of two simple averages.

| Bet | Past stretches | 2025-26 |
| --- | --- | --- |
| Steals | 1.7% to 2.7% | 2.3% |
| Blocks | 1.8% to 2.7% | 1.9% |
| Steals + blocks | | 2.4% |
| Turnovers | 3.7% to 3.9% | 4.3% |
| Double-double | 6.5% | 5.9% |
| Triple-double | 8% | 5.5% |
| Home points, away points | | 4.3%, 4.6% |

- One small set of trees with a half share for the simple model did about as well as the full
  model, so the light one is used.
- Extra facts about the opponent's steals, blocks and turnovers added less than 0.3%. Left out.
- Double-doubles are counted from points, rebounds and assists rising and falling together. The
  chances needed no tuning.
- The largest gap between a player chance and what happened was 1.0 point. Game lines were up to
  about 3 points too high, so team totals are held back like the other game lines.

Against 29,590 live bets on 2026-12-27, our chances and the sportsbooks' moved together closely:
0.96 for steals, 0.95 for blocks, 0.97 for double-doubles, 0.88 for steals + blocks and 0.72 for
turnovers. This checks for errors. It does not show that the bets make money.

### Who is on court

Every line-up since 2021 was rebuilt from the substitutions in the play files. Minutes matched the
box scores. Change in error on unseen games, negative is better:

| Idea | Change | Decision |
| --- | --- | --- |
| How much each available defender lowers scoring | -0.017% ± 0.013 | Left out |
| How a player does with tonight's absent teammates off the floor | +0.020% ± 0.016 | Left out |
| Both | +0.024% ± 0.016 | Left out |

### Back after a long absence

Players in their first game after 17 or more days out played 0.7 to 1.25 minutes less than
forecast, and overs were rated about 2 points too high. Those bets are now held.
