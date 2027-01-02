# Experiments and training results

Newest at the end: [bet types](#more-bet-types-2026-12-27),
[defenders and injury reports](#defenders-and-injury-reports-2026-12-27),
[nightly training](#nightly-training), [other projects](#what-other-projects-do).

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

### First trial of the training: version 3.1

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

| Bets that passed both rules, by sportsbook | Bets | Return at closing prices |
| --- | --- | --- |
| BetRivers | 766 | +6.5% ± 3.4 |
| FanDuel | 820 | +5.8% ± 3.4 |
| Caesars | 492 | +5.2% ± 4.7 |
| DraftKings | 910 | +4.6% ± 3.0 |
| BetMGM | 751 | +4.1% ± 3.6 |
| BetOnline | 609 | +2.9% ± 4.3 |
| Fanatics | 229 | -0.3% ± 6.6 |

These are mostly the same bets at different books, so they are not seven separate proofs.

### Are the prices the ones an Ontario account sees?

Raymond took screenshots of Nets at Knicks from an Ontario account between 3:09 and 3:19 PM on
2026-12-27. Each price was compared with what the app had at 3:18 PM (the first six at 3:09 PM).

| Sportsbook | Points | Rebounds | The same |
| --- | --- | --- | --- |
| FanDuel | 6 | 10 | 16 of 16 |
| DraftKings | 12 | 16 | 28 of 28 |
| theScore Bet | 31 | 31 | 62 of 62 |

The feed does not say where DraftKings' prices apply, so this was the open question. It covers one
game and two stats. DraftKings sells "25+" and "over 24.5" apart, at prices 0 to 3 cents from each
other, and the app keeps both.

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

## Defenders and injury reports (2026-12-27)

Raymond chose to use files that NBA.com first published, for himself only. Its terms forbid use for
gambling, so they must go if anyone else uses the app (`MATCHUPS=false` in `.env`).

### Who guards whom

1.3 million pairs of attacker and defender from 7,054 games since 2021. A formula guesses tonight's
defenders from their minutes and the kind of player they usually guard. Its guess and the real
share agree at 0.61, against 0.36 for minutes alone.

A correction was learned on earlier games only and tested on eight stretches from March 2024 to
December 2026, about 43,000 player games. Positive is better.

| Forecast | With our guess | If we knew the real defenders |
| --- | --- | --- |
| Threes | **+0.041% ± 0.016** | +0.15% ± 0.03 |
| Points | 0.00% ± 0.01 | +0.04% ± 0.01 |
| Assists | +0.01% ± 0.01 | +0.05% ± 0.02 |
| Rebounds | -0.01% ± 0.01 | about 0 |

- Compared with our forecast, players made more threes against the easiest third of defenders than
  against the toughest in all ten stretches: 0.4 to 11% more, 4% in the middle. So the factor is
  used for threes, as one number on top of the model.
- As a normal factor for every stat it only added noise: -0.005% ± 0.012 overall.
- The last column shows the most that matchups could ever give. It is small, because the model
  already knows the opponent's defence by shot type and position.
- Ten versions were compared, so part of the +0.041% is luck in choosing. All ten helped threes, by
  0.023% to 0.041%.
- Our guess picks the real main defender 40% of the time.

### Zone defence

Files exist for two seasons, as season totals only, so there is no fair test on past games. Teams
play zone on 0.3% to 13% of possessions, about 2.5% for the middle team. Opponents score 0.88
points a possession against zone and 0.80 otherwise. That is too rare to move a player's forecast
much, so it is left out.

### Injury reports

Official reports since 2021, with the time of each. 52,800 player games since November 2023.

| Listed as | Games | Minutes against our forecast | Overs rated too high by |
| --- | --- | --- | --- |
| Not listed that morning | 48,987 | +0.02 ± 0.03 | 0.1 points |
| Questionable or doubtful that morning, but played | 2,137 | -0.57 ± 0.12 | 0.9 ± 0.6 |
| Probable that morning | 1,145 | +0.05 ± 0.17 | 0.1 ± 0.9 |
| Note about managing his workload | 292 | -1.28 ± 0.34 | 0.9 ± 1.6 |

Taking half a minute off everyone who was questionable cuts the gap from 1.3 to 0.6 points. The
chances themselves got better by only 0.04% ± 0.04, so this is a small repair. The app uses its own
injury feed for it, not these files.

### Settings for team totals, winners and spreads

2,484 games of 2024-25 and 2025-26, forecast from earlier games. Plus means fewer mistakes on both
teams' points.

| Change | Result |
| --- | --- |
| Total: without pace | -2.89% ± 0.36 |
| Total: without the playoffs | -0.36% ± 0.13 |
| Margin: without plus-minus of the available players | -0.13% ± 0.06 |
| Total: only the last months count | -0.18% ± 0.08 |
| Total: without the talent of the available players | +0.05% ± 0.02 |
| Everything else that was tried | Within luck, or worse |

Then the search itself was tested. It was run eight times with different random changes, 100 versions
each. All eight found a "winner" of about +0.10% at 3.3 to 3.5 margins, and all eight also looked
good on the latest 45 days. On the 2023-24 season, which they had not seen, the gains mostly vanished:
-0.07% to +0.08%. So **the usual rule would have accepted luck**. Game results now need three margins in
the second test too, with 2023-24 added to it. None of the eight passes.

### League-wide surprises

Total points of a game can drift for the whole league within a week or two, for example when referees
change how they call fouls. The model had the average total of recent games, but that also moves with who
happened to play. The new factor compares every recent game with what those two teams should have scored
together, and fades it by half after seven game days.

| Season, forecast week by week | Game totals | Average lean before | After |
| --- | --- | --- | --- |
| 2022-23, not looked at while choosing | +0.43% ± 0.20 | 1.6 points too high | 0.7 too high |
| 2023-24 | +0.68% | 1.1 too high | 0.7 too high |
| 2024-25 | +0.14% | 0.6 too low | 0.4 too low |
| 2025-26 | +0.66% | 0.8 too high | 0.1 too high |
| 2026-27 to Dec 26 | +0.39% | 2.2 too high | 1.7 too high |
| 2023-24 onwards together | **+0.48% ± 0.11** | | |

**Added.** Team totals gain 0.21% ± 0.05. Fading by half after 5 to 10 game days works about equally
well, and 20 or more is too slow.

Tried at the same time and left out: the same idea for points, rebounds, assists and threes (nothing, or
worse), for single teams, and for home advantage; one-sided games; the start and end of the season. The
spread around a forecast margin or total is already right.

### Adding up the players

Every player's forecast points were added up, scaled to a full game of 240 minutes and mixed into the
game forecast. The weight was learned from earlier unseen games only. 3,552 games since November 2023.

| Bet | Result | By season, 2023-24 to 2026-27 |
| --- | --- | --- |
| Winners and spreads | +0.25% ± 0.10 | +0.46%, +0.04%, +0.24%, +0.27% |
| Game totals | +0.27% ± 0.20 | -0.05%, +0.66%, +0.34%, -0.32% |

**Not added yet.** It is the most promising idea left for winners and spreads, but it does not win by
three times its margin of error. This test also knew who really played, which the app only knows from
injury reports. To be tested again when this season has more games.

### How steady each player is

Every player got his own spread of results or of minutes, learned from his past games. Tested on 52,793
unseen player games since 2023-24.

| Change | Points | Rebounds | Assists | Threes |
| --- | --- | --- | --- | --- |
| Own spread, a third of the way | +0.020% ± 0.004 | +0.006% | +0.003% | +0.001% |
| Own spread, all the way | +0.017% ± 0.014 | -0.013% | -0.042% | -0.056% |
| Own steadiness of minutes | +0.016% ± 0.004 | +0.011% | +0.003% | 0.000% |
| Everyone's spread 5% wider | +0.012% ± 0.005 | 0.000% | +0.009% | +0.015% |

**Left out.** The gains are real for points but far too small to matter. It also shows that the model is
about as sure of itself as it should be.

## Better ways to improve (2026-12-27)

The question was what helps more than trying settings for hours. Four past stretches of games, 12,035
player games in 2024-25 and 2025-26.

### Where the mistakes come from

| If we knew | Fewer mistakes |
| --- | --- |
| Every player's real minutes | **9.5% ± 0.4** (points 14.3%, rebounds 10.2%, threes 6.2%, assists 6.0%) |

This is a ceiling, not a goal. Half of our minutes forecasts are within 3.4 minutes. The final margin
explains only 6% of the misses and fouls 5%. In 6% of games a player gets less than 60% of the minutes
we expected, through injury, fouls or a blowout, and those games make up 28% of the squared misses.

### A neural network next to the trees

One small network for minutes and all four stats, 256 and 64 cells, written in NumPy.

| Share of the network | Four past stretches |
| --- | --- |
| 20% | +0.052% ± 0.013 |
| 35% | +0.065% ± 0.023 |
| 100%, an earlier version | -0.11% ± 0.07 |

Alone it is no better than the trees, but it errs on other games. Nine versions of the network were
compared and all nine helped at a share of 20 to 35%. The one above, at 25%, was then checked once on
the latest 45 days, which had not been looked at: **+0.067% ± 0.026**. **Added** in version 2.7. The
finished version was then trained again on all five stretches: **+0.062% ± 0.014**, better on every
one of them and for every stat. The nightly training may now change its share.

### Our own recent misses

Each player's forecast was corrected by how far our last forecasts for him were off, with 9 settings
each for minutes and for the stats. Minutes: -0.08% to +0.02%. Stats: -1.4% to +0.02%. **Left out.** The
model already follows his form.

### More information about minutes

Smaller squared misses in minutes, on the four past stretches. Each group was added to the factors and
trained again. Retraining alone moves these numbers by about 0.1%.

| Added | Result |
| --- | --- |
| Minutes of his last three games, middle and extremes of the last ten | -0.12% ± 0.11 |
| How long he has had tonight's role, and his minutes in it | -0.06% ± 0.12 |
| Foul trouble | +0.02% ± 0.12 |
| Minutes in close games and in blowouts | +0.10% ± 0.12 |
| How many players the coach uses | -0.01% ± 0.11 |
| Days until the next game | -0.06% ± 0.11 |
| His place among those available, six numbers | +0.45% ± 0.13, but none of the six by itself |
| Pulling each team's forecast 30% of the way to 240 minutes | +0.36% ± 0.12 |

The last one is real for minutes, but moved the stats by 0.00% ± 0.01. **All left out.**

### Stats that start from tonight's minutes

The better minutes above did nothing for the stats, which showed the real problem: the stats started from
a player's usual minutes and never saw the minutes forecast. Now they start from it. In training, each
past game's minutes come from a model that did not see that game, otherwise the stats trust them too much.

| Change, with two sets of trees | Four past stretches |
| --- | --- |
| Start from the minutes forecast, 5 parts | **+0.127% ± 0.033** |
| Keep the old start, minutes as one more factor | +0.093% ± 0.026 |

Then the finished version 2.7, with the network, was compared with version 2.5. The last column was not
looked at while choosing.

| Stats | Together | Four stretches: winter 2025, winter 2026, spring 2026, latest 45 days |
| --- | --- | --- |
| Points, rebounds, assists, threes | **+0.188% ± 0.034** | +0.11%, +0.16%, +0.45%, +0.18% |
| Combined stats | **+0.252% ± 0.049** | +0.20%, +0.16%, +0.66%, +0.23% |
| Steals, blocks, turnovers | **+0.153% ± 0.028** | +0.19%, +0.03%, +0.53%, +0.06% |

Every stat gained. The chances stay honest: over 254,907 of them, the largest gap in ten bands is 1.1
points. All the hours of nightly training so far gave about 0.05%. **Added** in version 2.7.

### New kinds of models next to ours (2026-12-28)

A large comparison of model types ([TabArena](https://arxiv.org/abs/2506.16791)) finds that mixes of
trees and networks beat any single one, and names CatBoost and TabM among the best. So each kind below was
added to version 2.7, as a share of the forecast, on the four past stretches. The last 45 days were kept
apart and not used.

| Added | Best share | Change in the misses |
| --- | --- | --- |
| A model that reads his last 20 games one by one, and looks for games like tonight's | 10% | +0.007% ± 0.005 |
| CatBoost, another kind of trees | 15% | -0.010% ± 0.006 |
| Four more sets of our own trees | 15% | -0.010% ± 0.003 |
| Three more copies of our own kind of network | 10% | -0.009% ± 0.004 |
| [TabM](https://arxiv.org/abs/2410.24210), 16 networks in one. One stretch only | 15% | -0.045% ± 0.013 |
| A network that cuts each factor in 8 pieces first. One stretch only | 15% | -0.054% ± 0.011 |
| The first three together | 40% | -0.009% ± 0.010 |

A change had to win by three margins of error. None did, in 13 versions with different settings. The model
that reads games one by one is the only one that did not make things worse, and is a little better at threes
(+0.022% ± 0.014), which with this many tries can be luck. **All left out.**

What it means: four very different kinds of models end at the same place, so our model already gets out of
these factors what is in them. Better forecasts need facts it does not have yet, not another model.

### Learning how far to trust ourselves

The share of our disagreement with the sportsbooks that proves right was fixed at 39%. It is now learned
from every graded player line, for each stat. On the 33 days of past prices, going day by day and using
only earlier days, learning did as well as the fixed 39% (difference 0.0000 ± 0.0001 at closing prices).
That is expected, as 39% came from the same prices. It is meant for what those prices did not cover:
threes, combined stats, steals, blocks and turnovers. At closing prices the share was 50% ± 11 for
rebounds, 40% ± 10 for points and 28% ± 11 for assists.

## What the box score leaves out (2026-12-27)

PropLine also counts what players do besides scoring: deflections, passes, touches, chances for a rebound
and more, for each game since October 2025. The history for these tests was 714 player seasons.

Question: after our own forecast, does a player's recent record in one of these still say something about
tonight? The first column is how much of the difference shows up in the next game: 0 is nothing, 1 is all.
The second is how much better the forecasts get when the correction is set on the other stretches.

| Detail, for which stat | Share that shows up | Better forecasts |
| --- | --- | --- |
| **Deflections, for steals** | **0.34 ± 0.06** | **+0.20% ± 0.07** |
| Contested twos, for blocks | 0.12 ± 0.05 | +0.05% ± 0.05 |
| Potential assists, for assists | 0.23 ± 0.06 | 0.00% ± 0.07 |
| Passes, for assists | 0.10 ± 0.03 | +0.04% ± 0.05 |
| Rebound chances, for rebounds | 0.08 ± 0.05 | -0.01% ± 0.02 |
| Catch-and-shoot threes, for threes | 0.04 ± 0.03 | not tested further |
| Touches or drives, for points and turnovers | 0.03 or less | not tested further |

Deflections also held on two older stretches, from January and April 2025. PropLine has nothing that old, so
that test used each player's totals of the season before: 0.28 ± 0.04 over all five stretches.

**Added** in the simplest form: the steals forecast moves 30% of the way toward what the last dozen or so
games of deflections usually bring. The finished code gives +0.22% ± 0.07: +0.30% in winter 2026, +0.11% in
spring 2026 and +0.16% on the latest 45 days. Feeding deflections to the trees did about the same (+0.28% ±
0.08) but would need two seasons of history first. The app collects the details by itself from now on.

Two more stretches, November 2025 and February to April 2026, were kept aside until the choice was made.
Each number is how much better the forecasts get:

| Detail, and how far to go | November 2025 | January 2026 | February to April 2026 | Spring 2026 | Latest 45 days | Together |
| --- | --- | --- | --- | --- | --- | --- |
| **Deflections, 30%** | +0.22% | +0.30% | +0.22% | +0.12% | +0.16% | **+0.22% ± 0.05** |
| Potential assists, 15% | +0.16% | +0.13% | -0.01% | -0.13% | +0.17% | +0.07% ± 0.03 |

Deflections held again. Potential assists look useful until February and not after it, and without the
latest games they miss the bar of three margins of error. **Left out for now.** The app keeps
collecting them, so this can be tested again on more games.

### Also tested that day

| Idea | Result |
| --- | --- |
| Some arenas hand out more assists and other counted stats | Real, but too small: 0.43 ± 0.23 of the past difference comes back. Left out |
| Unders pay when a big blowout is expected | Lost 7.9% ± 2.3 on 33 days of real prices. Left out |
| The numbers right after the final whistle | 1,195 of 1,197 equal the next morning's files, so picks are settled the same night |

## Predictions during a game (2026-12-27)

Learned from play-by-play of earlier seasons and tested on seasons it had not seen. The numbers
are typical misses, 2025-26 first and this season so far second.

| Known at | Winning margin | Total points | Error of the chance to win |
| --- | --- | --- | --- |
| Before the game | 14.4 | 18.6 / 18.2 | 0.593 |
| After the 1st quarter | 12.8 / 12.9 | 16.0 / 16.0 | 0.554 / 0.586 |
| Halftime | 10.8 / 10.6 | 13.9 / 13.4 | 0.470 / 0.483 |
| After the 3rd quarter | 8.0 / 7.6 | 10.6 / 10.0 | 0.364 / 0.357 |
| 6 minutes left | 5.8 / 5.5 | 8.3 / 8.1 | 0.268 / 0.264 |

For a player's points, on two stretches it had not seen: 6.1 and 6.0 before the game, 5.3 and 5.4
after the 1st quarter, 4.2 and 4.3 at halftime, 3.0 and 3.1 after the 3rd.

- Simply adding what we expected for the time left is nearly as good. The extra rules gain 1% to 4%.
- Following a player's pace tonight is much worse: a miss of 10.2 points after one quarter.
- The final constants use all 5,367 games and 44,808 player games since 2022.

## Do the rules do what they say? (2026-12-27)

At 6:51 PM the app had 34,349 prices from 9 sportsbooks, for about 12,000 different bets. The rules
were written a second time, apart from the app, and gave the same answer for every price. 230
prices passed, for 129 different bets. The two sides of a bet always added up to 100% (6,364
pairs), and a higher line was never rated more likely (8,000 pairs). This shows the rules work as
written. It does not show that the picks win.

## Is every number in the app right and clear? (2026-12-28)

Asked by Raymond, who saw the chances change a lot and found the screens worse than before. Checked on all 27,880 prices of
December 28 at 4:58 PM, which are 10,122 different bets, in versions 2.18, 2.34 and 2.38 side by side.

**Why the numbers changed**

| Compared | Ring | Our own number | What the price needs |
| --- | --- | --- | --- |
| 34 bets saved in the morning and again now | 5.4 points on average, 8.7 at most | 0.9 | 1.2 |
| The same prices, before and after leaving out leftover prices | 0.4 on average, over 10 points for 235 bets | 0 | 0 |

The ring changed because it means something else since 5:25 AM: 80% what the other sources think and 20% our own forecast,
instead of our forecast alone. Our forecast itself hardly moved.

**What was right:** the chances, returns and scores of all bets follow from their prices. Our own chance never rises when a line
gets harder. **What was wrong or unclear:**

- What a price needs was rounded down in one place and up in another, so 11,071 bets showed two numbers, such as 71% and 72.
- 15 of 16,433 neighbouring lines show a higher chance for the harder line, by 9.8 points at most. The cause: Polymarket, which has
  no say because it added nothing on past games, still decided alone where nobody else had a price (222 bets). Since 2.39 it no
  longer does. That leaves 2 such lines, both below 1%, and changes no pick.
- For 8 of 29 picks the facts shown under "What moves our own number" were against the bet. The real reason was not on the
  screen: 28 of the 29 are picks because the sportsbook pays more than the other prices say it should.
- 24 of the 29 picks are unders, and they are on 20 players, so tonight they largely win or lose together.
- Sidebar: 267 words in 2.18, 418 in 2.34, 454 in 2.38. The first chart moved from 892 to 1,479 pixels.
- Today: the first pick started at 870 pixels on a screen of 835. Results: 5,271 pixels long.

**Can a bet be more likely than the price that others ask for it?** Their price already contains their cut, so our chance should
not be far above it. On 590,754 past bets with a return of -6% or more:

| Our chance above the middle price of the others | Bets | Chance we gave | Won less than that by |
| --- | --- | --- | --- |
| Below it | 470,742 | 54% to 59% | not less, 0.3 to 0.7 points more |
| 0 to 1.5 points | 6,255 | 59.2% | 0.2 ± 1.7 |
| 1.5 to 3 points | 1,465 | 62.1% | 4.2 ± 3.0 |
| 3 to 6 points | 900 | 65.8% | **15.9 ± 5.0** |

So a chance more than 3 points above what the others ask is not to be trusted. Leaving such bets out moves the return of the
picks from +5.7% ± 1.8 to +6.3% ± 1.9, which is far too little to prove anything. The rules stay as they are until the review.

**Why are most picks unders?** It is normal for these rules, not a fault of tonight. On 191 past games with rules 11:

| Picks | Share | Chance we gave | Won more or less than that | Return |
| --- | --- | --- | --- | --- |
| Unders | 70% of 5,085 | 55.1% | -0.1 ± 1.2 points | +5.9% ± 2.4 |
| Overs | 30% | 55.8% | -1.5 ± 1.7 points | +5.1% ± 3.5 |

In a game with eight picks or more, typically 3 in 4 were unders. Among all bets with a return of -6% or more, before any rule,
overs lost 3.3% ± 0.9 and unders 1.6% ± 1.0, so sportsbooks charge a little more for overs. Both sides did about equally well as picks,
so nothing is changed.

**Does that lean make a night more risky?** Hardly. Two picks on different players almost never move together. 0 means not at all, 1 means always:

| Two picks | Together | Pairs |
| --- | --- | --- |
| Same player and stat, another line or sportsbook | 0.46 ± 0.03 | 4,559 |
| Same player, another stat | 0.03 ± 0.03 | 1,216 |
| Same game, one pick per player | 0.01 ± 0.01 | 8,532 |
| Same night, both unders | 0.003 ± 0.005 | 38,064 |

What decides the risk of a night is the number of players. 28 past nights, the same money every way, best price of each bet:

| Way to spread the money | Return | Typical swing of a night | Losing nights | Worst night |
| --- | --- | --- | --- | --- |
| One pick per player, 66 a night | +5.9% ± 2.4 | 13% | 36% | -21% |
| The same, stakes of the app | +6.0% ± 2.4 | 12% | 36% | -20% |
| The same, unders at most 60% of the money | +5.7% ± 2.2 | 12% | 36% | -15% |
| The same, unders at most 50% | +5.7% ± 2.2 | 12% | 43% | -17% |
| Best 10, one per player | -5.5% ± 5.1 | 27% | 54% | -49% |
| Best 5, one per player | +1.4% ± 7.5 | 39% | 43% | -67% |
| One per game, 7 a night | +9.4% ± 8.1 | 43% | 43% | -69% |

Swings are in percent of the money staked that night. With 21 players it is about 20%, and about 4 nights in 10 would lose even if the
return on past games is real. Balancing unders and overs changes the swing by 6% ± 5 of itself, so no rule is made of it.

**Is a very high return too good to be true?** It looked like it on the basketball games:

| Promised return, one pick per player | Picks | Promised | Won more or less than we said | Made |
| --- | --- | --- | --- | --- |
| Under 10% | 1,427 | +6.2% | +0.7 ± 1.3 points | +7.2% ± 2.5 |
| 10% or more | 408 | +13.7% | -6.5 ± 2.5 points | +1.4% ± 4.9 |
| 10% or more, first half of the games | 198 | +14.0% | -9.3 ± 3.2 points | -5.1% ± 6.5 |
| 10% or more, second half | 210 | +13.5% | -3.8 ± 3.7 points | +7.4% ± 7.2 |

The best 10 of a night also did 11 points ± 4 worse than all. But an earlier test, before leftover prices were left out, said the opposite ("Do the best
picks stand first?"). So we asked the games of other sports, which had no part in the idea:

| Picks that promise 10% or more, one per player | Picks | Won more or less than we said | Made |
| --- | --- | --- | --- |
| Hockey | 60 | -15.0 ± 6.1 points | -20.2% ± 14.1 |
| Football | 124 | -1.6 ± 3.9 points | +9.3% ± 8.2 |
| Both | 184 | -6.0 ± 3.4 points | -0.3% ± 7.3 |
| Both, under 10% | 1,294 | -3.9 ± 1.3 points | -2.6% ± 2.7 |

There the high promises did no worse than the low ones. **So there is no rule against high returns, and no proof that the top of our list is better than the rest
either.** The order is counted on the new nights. Programs: `experiments/ladder/night*.py`.

**One chance for the line slider.** The slider showed our forecast alone, so a bet had two chances. Since 2.39 it moves both
together: what the others add at the bet's own line is added at the next lines too. Against the chances of lines that
really have prices:

| Lines away | Pairs | Off by | Our forecast alone was off by |
| --- | --- | --- | --- |
| 1 | 8,581 | 0.35 points | 2.78 |
| 2 | 8,226 | 0.55 | 2.58 |
| 3 | 6,179 | 0.70 | 2.39 |
| 5 | 4,449 | 1.08 | 2.29 |

**What research says about explaining chances:** with a picture next to the numbers, 55% of patients read a medical test
correctly, against 32% with numbers alone ([108 people](https://pmc.ncbi.nlm.nih.gov/articles/PMC4504147)). A
[review](https://hcp.hms.harvard.edu/publication/evidence-based-risk-communication-systematic-review) also found that charts
help, and no clear winner between "1 in 5" and "20%". Both are about health, not betting.
[Props.Cash](https://www.fantasylife.com/articles/betting/what-is-propscash) puts the chart of past games first, then the
fair price next to the sportsbooks' prices.

## Real nights

Everything here was saved before tip-off. "Give or take" is one margin of error, measured between games.

| Night | Bets that passed | Won | Return | One bet per player | Our chances against the sportsbooks' |
| --- | --- | --- | --- | --- | --- |
| 2026-12-27, 12 games | 518 on 128 players | 54.6% (57.8% expected) | +5.4% ± 6.6 | -5.0% ± 9.5 | Worse: 58.8% on the right side against 60.0%, over 2,126 lines. Log loss 0.009 ± 0.004 higher |
| 2026-12-28, 4 games, rules 11 | 134, every sportsbook's version | 54.5% | +6.3% ± 10.5 | The record of the app, 79 picks: 39 won, 43 expected, -$46 at $10 each | A little better: 474 of 808 lines right, log loss 0.006 lower. Both nights together 0.009 ± 0.006 higher |

The nights cannot be added up as one test: December 27 was picked with old rules. More on December 28 is under "The first full night of rules 11".

What December 27 taught us:

- **One night proves nothing.** The two returns have different signs and both are within luck.
- **Winners** were right in 8 of 12 games. Margins and totals were 12 points off on average, player points 4.2.
- **Threes** won 9 of 28. They will be watched, not changed because of one night.
- **A price of 76.0** for a bet that others had at 1.2 was recommended. FanDuel showed it for every line
  of one player. A price that pays over 25% more than the other sportsbooks think fair is now held back.
- **Closing prices of moved lines were wrong.** They went on being updated during the game: 748 of 779 were
  from after tip-off. Prices are no longer saved after tip-off, and the wrong ones were removed. What is left
  says +1.4% ± 1.5 at the closing price.
- **518 bets are not 518 tests.** Bets on one game now share one margin of error, and the record needs 300
  players on 14 nights.

## Nightly training

Every night the app tests changed settings from 2 to 7 AM. A version is used only if it wins on four
past stretches by three times its margin of error, and then on the latest 45 days. Since version 2.4,
steals, blocks, turnovers, team totals, winners and spreads are searched too, at the same time.

| Night | Versions tested | Won | Best result | In use afterwards |
| --- | --- | --- | --- | --- |
| Trial, 2026-12-27, 25 minutes | 13 | 1 | -0.054% ± 0.009 | 3.1 |
| 2026-12-27, 4:00 to 5:52 AM, app 2.0 | 39 | 0, stopped early for the update | +0.033% ± 0.008 | 3.1 |
| 2026-12-27, 6:05 to 11:11 AM, app 2.4, points to threes | 83 | 1 | +0.053%, then +0.025% ± 0.015 on the latest games | 3.3 |
| The same night, steals, blocks, turnovers | 148 | 1 | +0.077%, then +0.044% ± 0.019 on the latest games | 3.2 |
| The same night, team totals, winners, spreads | 100 | 0 | +0.114% ± 0.035, then +0.015% on other games | 3.1 |

| 2026-12-27, 11:20 AM to 2:46 PM, app 2.5, points to threes | 54 | 0, stopped early | +0.019% ± 0.004, never got its second test | 3.3 |
| The same day, steals, blocks, turnovers | 40 | 0, stopped at 12:55 PM | +0.022% ± 0.006, never got its second test | 3.3 |
| The same day, team totals, winners, spreads | 100 | 0 | +0.065% ± 0.023 | 3.3 |

The second training stopped because the computer ran out of memory while it was in use. Since version 2.7
a test waits two minutes and tries again, and each test needs less memory.

What the winners changed: a fourth set of trees and more detailed trees for points, rebounds, assists and
threes. Steals, blocks and turnovers went from one set of trees to four, and look further back. Both are
built into version 2.5. The gains are small but proven twice.

## Where the sportsbooks beat us (2026-12-28)

6,750 main lines for points, rebounds and assists from the same private price record as before, Nov 11 to
Dec 26, 2026. Our forecasts come from version 2.7, trained only on games before that. Prices were used to find weak
spots, never to make a forecast.

| Smaller is better | Ours | Books | Ours minus books |
| --- | --- | --- | --- |
| First price of the day | 0.6865 | 0.6883 | -0.0018 ± 0.0020 |
| Last price | 0.6888 | 0.6873 | +0.0014 ± 0.0018 |
| Last price, points | 0.6940 | 0.6924 | +0.0016 ± 0.0027 |
| Last price, rebounds | 0.6813 | 0.6855 | -0.0042 ± 0.0027 |
| Last price, assists | 0.6911 | 0.6833 | +0.0078 ± 0.0025 |

- **We know something the last prices do not.** Mixing 35% of our chance into them improves them by
  0.0013 ± 0.0006.
- **The comparison with the first prices flatters us.** Our past forecasts knew who really played and who started.
  Nobody knew that when the first prices came out. So it does not prove that betting early is better.
- **Much of the disagreement is about minutes.** When a book is lower than us on a player's points, it is lower on
  his rebounds and assists too (correlations 0.48 to 0.64). About a third of that shared difference comes true in his
  real minutes (0.34 ± 0.07).
- **It is about players in the rotation, not stars.** The slope is 0.41 ± 0.12 for players we expect to play under 24
  minutes and 0.14 ± 0.12 for 30 or more. Bench players with a line played 3.0% ± 1.0 more than we expected, and those
  who had just lost a bigger role 6.1% ± 2.7 more.
- **Assists are a weak spot of their own.** There the book's difference from us comes true in full (0.99 ± 0.14),
  against 0.61 ± 0.13 for points and 0.17 ± 0.15 for rebounds.

### Can the minutes be repaired afterwards?

Tested on five stretches of games since January 2025, 14,952 player games, without any prices. Bench players who had
just lost a bigger role really played 4.9% ± 1.0 more than we said, and scored 7.5% ± 2.3 more.

| Correction, learned on the other four stretches | Fewer mistakes |
| --- | --- |
| Bench players: usual minutes lately against minutes from the bench | +0.009% ± 0.017 |
| Starters: the same | +0.015% ± 0.008 |
| Minutes in the last game | -0.005% ± 0.011 |
| Minutes this season | +0.007% ± 0.006 |

**Dropped.** The miss is real, but correcting it gains almost nothing, because these games are few and very uneven.

## Not knowing the starting five (2026-12-28)

All tests above know who really started. The app often does not: teams confirm their five about half an hour before the
game. So we forecast 3,783 player games on 49 past days, spread over five stretches, as the app would have to do it
with only the injuries known.

| How the five were chosen | Wrong starters per team | Compared with knowing the five |
| --- | --- | --- |
| Whoever started his last game (what the app does without a list) | 0.43 to 0.49 | -0.35% ± 0.16 |
| Our estimate: recent starts, minutes, position, who is missing | 0.36 to 0.39 | -0.04% ± 0.13 |
| Both outcomes, weighed by each player's chance to start | | -0.01% ± 0.12 |

- Weighing both outcomes beats the present way by **+0.34% ± 0.11**, better in 4 of 5 stretches. That is far more than any
  other idea tested tonight.
- The price feed lists an expected five during the day. On December 27 it had 0.88 wrong per team seven hours before
  the five was confirmed, 0.54 at four hours and 0.42 at one hour. Only one night, 24 teams.
- That night, picks made while the expected five was wrong won 52.8% of 653, against 57.4% of 896 when it was right.
  Counted by game, the difference is 5 points ± 7. That is no proof yet, so it is counted again every night.

**Built in version 2.14.** Two choices came with it:

- Weighing the expected numbers is as good as weighing the chances (+0.002% ± 0.008), and simpler. The gain sits with
  the players whose start is in doubt: +0.76% ± 0.31.
- Our estimate and the feed's expected five each have half the say. This rests on **one night, 23 teams**, so it is a
  first setting and not a proven one:

| Before the confirmed five | Feed's miss | Our miss | Both, half each |
| --- | --- | --- | --- |
| 1 hour | 0.652 | 0.662 | 0.589 |
| 3 hours | 0.652 | 0.689 | 0.596 |
| 6 hours | 1.217 | 0.858 | 0.902 |
| 9 hours | 1.304 | 0.943 | 0.994 |

## Why the app liked unders (2026-12-28)

On December 28, 75 of the first 83 different picks were unders. That is suspicious, so we looked for the reason.

**The reason.** The app turned expected points into chances with a shape that leans to low numbers. Around our own
forecast, players went over their points 1.7 points of chance ± 0.4 more often than we said, and points + rebounds +
assists 1.1 ± 0.4. Rebounds and assists were fine. The expected points themselves were not too low.

**The cure.** Mix in an even bell shape. Tested on five stretches since January 2025, without any prices:

| Share of the bell, points | Fewer mistakes |
| --- | --- |
| 20% | +0.052% ± 0.011 |
| 40% | +0.074% ± 0.021, better on all five stretches |
| Chosen on the other four stretches each time | +0.070% ± 0.024 |

Sums with points gain 0.025% to 0.043%. Rebounds, assists and threes gain nothing and stay as they were. The chance to
go over is now within 0.3 points of reality at every line.

**Check against past prices**, which had no part in the choice, points only:

| | Before | After | Really |
| --- | --- | --- | --- |
| Average chance to go over | 47.4% | 48.8% | 49.4% |
| Sportsbooks ahead of us at the last price | 0.0016 | 0.0008 ± 0.0027 | |
| Unders we liked by 5 points or more | 795 | 579 | |
| Overs we liked by 5 points or more | 244 | 359 | |

**Built in version 2.14.** What it does not cure: unders on players expected to play under 15 minutes won about 2 points
of chance less often than we said. Those bets already fail the rule on few minutes.

### A second cause, only in the live app

After version 2.14, 67 of 74 different picks were still unders. So the first cause was not the main one.

Past tests know who was in uniform. The live app has to guess, and it counted everyone from the last three weeks who
was not reported out. Players sent to the second team are often not reported, so Boston had 17 available players. The
model then takes minutes and shots away from the regulars. We repeated 45 past days with the list the live app would
have made, 3,711 player games on five stretches:

| Who counts as available | Players per team | Points forecast, players over 15 minutes | Compared with the live list |
| --- | --- | --- | --- |
| The live list, as it was | 14.1 | 13.15 | |
| **Without reserves who were not in uniform for the last 3 games** | 13.2 | 13.34 | **+0.16% ± 0.08, better on all five stretches** |
| The same, last game only | 12.8 | 13.41 | +0.16% ± 0.09 |
| The 13 with the most minutes | 12.7 | 13.27 | +0.12% ± 0.03 |
| Who was really in uniform | 12.8 | 13.40 | +0.22% ± 0.07 |
| What really happened | | 13.38 | |

With 5 to 12 extra minutes on the list, regulars were forecast 0.25 points too low, and with more than 25 minutes
1.1 points. **Built in version 2.15.** The gain is 2 margins of error, less than our usual 3. We took it because it
repairs a difference between the live app and its own tests, and is not a new idea about basketball. The average
chance to go over goes from 45.1% to 46.4% for points. Really it was 47.6%, so a small lean may remain.

### What was left on December 28

After version 2.15 still 88 of 97 different picks were unders. We looked where they come from.

- **50 of them are one game, Cavaliers at Celtics.** We expect nearly everyone there below his season average. On the
  five past stretches, players forecast about 18% under their season average scored 1.6% ± 1.2 more than we said, and in
  the games forecast lowest 1.1% ± 1.0 less. So such forecasts were right on average, and we left them alone. If we
  are wrong about this one game, all 50 lose together: they are close to one bet, not 50.
- **The Warriors were a mistake.** We gave them 47% to win in Phoenix while sportsbooks had Phoenix by 9.5 points.
  Draymond Green had been ruled out at 12:10 AM, but the league's report of the game before still said available, and we
  trusted that. Fixed in version 2.16: an absence reported after 10 PM the evening before counts.
- **How far apart are we normally?** On 2,867 games since October 2024, with everyone known, our margin and the
  sportsbooks' spread differ by 2.8 points (standard deviation). The chance to win differs by more than 20 points in 1.6%
  of games. A bigger gap overnight mostly means news, so those picks now wait. The forecast itself does not change.

**How well did the score and the chance do on December 27?** 862 different bets, one night only:

| | Said | Won |
| --- | --- | --- |
| Overs | 58.9% | 54.6% |
| Unders | 59.8% | 58.1% |
| Score 80 and up, 158 bets | | 69.0% |
| Score 65 to 80, 409 bets | | 51.3% |
| Score 50 to 65 | | 56.1% |

The highest scores did best, but the middle group did worse than the lower one. One night cannot settle that.

## Better assists (2026-12-28)

Assists were our weakest stat next to the last prices. First we looked at where the books' lead comes from, on 1,993
priced assist lines. 22% of it is explained by facts we also have, 14% is shared with the player's other stats, and
59% belongs to assists alone. All three parts come true.

**What was tried.** Who set up whom, taken from every made basket on file. It agrees with the box score for 99.7% of
player games.

| Idea, assists only | Fewer mistakes | Decision |
| --- | --- | --- |
| Slower averages of a player's assist rate, plus how often tonight's teammates score from a pass | +0.147% ± 0.036, five stretches, four of them better | Built, version 2.17 |
| The slower averages alone | +0.056% ± 0.032, three stretches, all better | Not enough alone. Teammates add +0.099% ± 0.041 on the same stretches |
| Potential assists on top (passes that led to a shot) | +0.061% ± 0.038, three stretches, two of them better | Left out, not proven. |
| Pairs of passer and scorer | +0.002% ± 0.011 | Left out |

Each row is a full training on games before the stretch. The new factors are seen by every stat, so the whole model was
trained again on two stretches to look for harm: assists +0.167% ± 0.048, points -0.006% ± 0.027, rebounds
0.000% ± 0.027, threes -0.018% ± 0.022, and steals, blocks, turnovers and combined stats all within luck.

**What it means next to the sportsbooks.** On the same 1,993 lines our gap to the last price goes from 0.0078 to about
0.0069, a gain of 0.0009 ± 0.0008. So this closes a small part of the gap, about a tenth, and that part could still be
luck. Most of their lead in assists is still unexplained.

## Is each pass rule right? (2026-12-28)

Asked by Raymond. Today's model and the app's own rating code were run on real past prices: 44 days (Nov 11
to Dec 27, 2026), 298 games, 8 US sportsbooks, points, rebounds and assists. The model had only seen
games before November 10. Each rule was judged by the bets that it alone held back.

There are two measures. **Against the last price** takes the first price of the day and asks what the bet
was worth at the price just before tip-off (214 games). **Result** is the real return at the last
price. Results are honest but very noisy, so the first measure decides. Every player and stat counts once.

| Held back only by this rule | Bets | Against the last price | Bets | Result |
| --- | --- | --- | --- | --- |
| *Nothing: bets that pass every rule* | 447 | +1.9% ± 0.4 | 680 | +4.2% ± 3.9 |
| **Realistic value** | 392 | **-1.6% ± 0.4** | 502 | 0.0% ± 4.4 |
| Careful value | 76 | +0.3% ± 0.7 | 183 | -2.5% ± 6.9 |
| Two reasons for it | 189 | +1.3% ± 0.4 | 343 | +10.6% ± 4.9 |
| Nothing strongly against it | 154 | +2.2% ± 1.3 | 303 | +2.0% ± 6.4 |
| A second sportsbook | 165 | +2.1% ± 0.8 | 217 | +3.3% ± 6.0 |
| 15 games this season | 362 | +1.5% ± 0.5 | 601 | +0.1% ± 4.3 |
| Within 12 points of the market | 123 | +8.4% ± 1.4 | 80 | +16.2% ± 11.4 |

Too few bets to judge: 40% chance (1), 15 minutes (10), first game back (2). The rules on questionable
players, the 20 points on who wins, fresh stats and price mistakes could not be tested this way.

**The realistic value is the one that works.** The higher it is, the better the bet did against the last price:

| Realistic value | Bets | Against the last price | First half | Second half |
| --- | --- | --- | --- | --- |
| -2% to 0% | 360 | -1.5% ± 0.4 | -1.6% ± 0.8 | -1.5% ± 0.5 |
| 0% to 1% | 263 | -0.4% ± 0.4 | -0.3% ± 0.8 | -0.5% ± 0.5 |
| 1% to 2% | 203 | +0.9% ± 0.5 | +1.0% ± 1.4 | +0.8% ± 0.6 |
| 2% to 3% | 144 | +1.3% ± 0.6 | +2.9% ± 1.5 | +0.6% ± 0.7 |
| 3% to 5% | 128 | +3.2% ± 0.7 | +3.6% ± 1.2 | +3.0% ± 0.8 |
| Over 5% | 78 | +4.5% ± 0.9 | too few | +4.7% ± 1.1 |

- **Changed: it must be at least 2% instead of 0%** (rules 6). Bets over 2% were worth +3.1% ± 0.5, those from
  0% to 2% nothing. Against the old limit: +1.2% ± 0.3, and +1.1% ± 0.3 in the second half alone. Most
  picks for tonight are unders, and there it is clearest: unders from 0% to 2% -0.9% ± 0.3, over 2% +2.1% ± 0.4.
- About 4 in 10 picks fall away. In real results the change does not show: +3.1% ± 4.9 after it, against
  +4.2% ± 3.9 before.
- **Two reasons for it, and nothing strongly against it: no sign that they help.** On 196,000 past cases
  without prices, our chances were just as honest outside these rules as inside (all within 0.6 points).
  Next to the realistic value, the number of reasons says nothing about a bet. Dropping both would give
  more picks, not proven better ones, so they stay until live results are in.
- **15 minutes** has some support: under 12 minutes our chances were 2 to 4 points too high (overs from 8 to 12
  minutes, unders below 8).
- **Within 12 points** looks too strict here, but do not trust that number. See the next point.
- **The score** puts bets in a fair order: A picks +2.7% ± 0.5, B picks -0.3% ± 0.4 against the last price. Ranking by
  realistic value instead was not proven better: +0.7% ± 0.4 for the ten best of a night.

**What makes these numbers too good.** The test knew who played and who started, and the first price of
the day did not. That flatters overs and large gaps most. Many rules
and limits were tried on the same prices, so luck had many chances. The live app is the real test: it now records every
bet that one rule alone held back.

### Asked again with today's rules (2026-12-28)

Raymond doubted that "Passes every rule" makes a difference. Rules 10 on the 191 games with every price change (November 28 to
December 27), middle lines, last 6 hours, the first time that a bet qualifies. Judged by the sportsbooks' and exchanges' prices only,
so nothing knew who would play. "Minutes" are the average of his last ten games.

| Bets | Bets | Against the last price | Result |
| --- | --- | --- | --- |
| Pass every rule | 2,280 | +6.3% ± 0.2 | +7.0% ± 2.1 |
| Stopped only by the return, 2% to 4% | 3,071 | +3.0% ± 0.1 | +2.8% ± 1.8 |
| Stopped only by the return, 0% to 2% | 6,137 | +1.1% ± 0.1 | +0.2% ± 1.2 |
| Stopped only by the return, below 0% | 20,454 | -4.2% ± 0.0 | -4.5% ± 0.2 |
| Stopped only by 15 minutes | 74 | +7.7% ± 1.0 | +8.1% ± 10.7 |
| of these, unders | 56 | +7.3% ± 1.3 | +8.3% ± 15.0 |
| Stopped only by 70% | 24 | +7.4% ± 1.3 | +13.6% ± 13.6 |
| Stopped only by 40% | 10 | +4.9% ± 2.3 | -46.0% ± 30.5 |
| Every bet, no rules | 23,858 | -3.2% ± 0.0 | -3.6% ± 0.2 |

- **The return is the rule that works,** step by step, in both halves of the month. The rest is caution without proof.
- **These numbers are too good.** The 4% and the 70% were chosen on the same games. On the unseen games of three sports rules 10 made
  -0.8% ± 2.4. With all lines, also "20+" bets and Hard Rock's, the 70% rule has more support: 467 bets, -2.2% ± 3.3, that promised far more.
- **15 minutes finds no support here,** for overs or unders. It stops 3 bets in 100. It stays until live results say more, because our
  own chances were less honest there. When a player really played under 15 minutes, 88% of our unders won (137) and 9% of our overs
  (35), but nobody knows that before the game, and the line of a player with a small role is already lower.
- **Not tested here:** within 12 points, fresh injury news, questionable, first game back, who wins. They need our own forecast as it was
  before each game. With the forecast that knew who played, bets further than 12 points away made +12.5% ± 11.6 (103).
- Not checked by a second reader. No rule was changed because of it.

### Is "0 picks" at night right? (2026-12-29)

Raymond saw no picks at 3 AM for the nine games of December 29. With every rule except "within 6 hours", 65 bets would pass: BET99 35, Hard Rock 13,
FanDuel 5, BetRivers 5, DraftKings 4, theScore Bet 2, TonyBet 1, BetMGM and Bally Bet none. So it is the clock, not bad bets, and no fault. 18,730
returns worked out again from the chance and the price matched, and so did the other sources' chance of all 65, put together again from their prices. The sum was
checked, not whether the feed's prices are those in the apps.

**The 6-hour rule again.** 191 games, middle lines, all eight sportsbooks, bets of 4% or more with a chance of 40% to 70%, the first time each qualifies in its
period, placed 5 minutes later. Our own 20% is not in it.

| Hours before | Average of everybody (used early now) | 80% exchanges (used in the last 6 hours) | The same, older | Newer |
| --- | --- | --- | --- | --- |
| 12 to 24 | +0.2% ± 1.1 on 4,548 | +0.4% ± 1.1 on 5,215 | -0.5% ± 2.2 | +0.9% ± 1.3 |
| 6 to 12 | -0.7% ± 1.6 on 2,381 | +1.7% ± 1.6 on 2,720 | -3.3% ± 2.7 | +4.2% ± 2.0 |
| 0 to 6 | +2.0% ± 1.4 on 3,456 | +3.2% ± 1.3 on 4,009 | +4.9% ± 2.2 | +2.2% ± 1.6 |

At FanDuel, DraftKings and theScore Bet the same bets made -0.5% ± 1.7 at 12 to 24 hours, +2.1% ± 2.7 at 6 to 12 and +1.7% ± 2.1 in the last 6. A day ahead there is nothing. Between 6 and 12 hours it is
undecided, and there the exchanges look better than the average of everybody. These games were used to make the rules, so only new games can settle it. No rule changed.

**The list as it stands at one moment.** Raymond asked for picks right after the last game that keep updating. The test above takes the first good price in a period, also
a short spike. This one takes what is on the list at fixed times, two hours apart, which counts a standing bet several times. Same 191 games, 4% or more, eight sportsbooks:

| List made | 80% exchanges | Older | Newer | Average of everybody |
| --- | --- | --- | --- | --- |
| 18 to 22 hours before, about 1 AM | +1.0% ± 2.3 | -0.4% ± 5.2 | +1.4% ± 2.6 | +1.3% ± 2.7 |
| 8 to 16 hours before | +2.3% ± 2.3 | -8.6% ± 4.4 | +5.5% ± 2.6 | -0.8% ± 2.6 |
| 2 to 6 hours before | +4.3% ± 2.7 | +3.0% ± 5.2 | +4.7% ± 3.1 | -2.0% ± 3.0 |

- Later looks better, and against the last price too (+3.1%, +5.3%, +6.8%), but no difference is outside luck. **Six hours is a careful choice, not a proven best.**
- Of the list 18 hours before, 50% were picks again in the last 6 hours, of 12 hours 63%, of 9 hours 76%. At FanDuel, DraftKings and theScore Bet 28%, 56% and 72%.
- For those that came back, betting early or late made about the same: +2.1% ± 4.2 and +1.5% ± 4.4 (396 of the 18-hour list).
- Bets on players who did not play are left out, as sportsbooks refund them.

**What an early promise is worth.** The same lists, by the return they promised (80% exchanges). First the value against the last price, then the result:

| Promised | About 1 AM | 8 to 16 hours before | 2 to 6 hours before |
| --- | --- | --- | --- |
| 4% to 6% | +1.8% ± 0.4, +0.6% ± 3.3 | +3.4% ± 0.3, +1.8% ± 2.8 | +4.8% ± 0.3, +3.8% ± 3.5 |
| 6% to 9% | +3.0% ± 0.6, -2.3% ± 4.1 | +5.6% ± 0.4, +2.8% ± 3.5 | +6.6% ± 0.5, +4.8% ± 4.5 |
| 9% or more | +4.6% ± 0.6, +4.5% ± 4.8 | +7.8% ± 0.6, +2.6% ± 5.0 | +11.0% ± 0.7, +5.5% ± 5.4 |

At every hour a larger promise is worth more against the last price, so a ranking makes sense all day. But at 1 AM a promise is worth about half
of what it is near the game. That speaks for a lower score further from the game instead of a wall at 6 hours. The results
themselves have margins too wide to show it. The three best of each day: +9.8% ± 7.1 at 1 AM, -10.3% ± 6.2 in the morning, +4.2% ± 7.4 near the game, which is luck.

## What holds us back (2026-12-28)

Asked by Raymond: what is the limiting factor? Measured on the same past prices: 7,228 lines at the first price
of the day and 8,139 at the last one, all with two or more sportsbooks. Smaller mistakes are better, and a
minus means better than the sportsbooks.

| Forecast | First price | Last price |
| --- | --- | --- |
| Ours against the sportsbooks | -0.0014 ± 0.0019 | +0.0010 ± 0.0015 |
| Ours, when his minutes ended within 4 of our forecast (about 60%) | -0.0056 ± 0.0024 | -0.0037 ± 0.0018 |
| Ours, when we missed his minutes by more than 4 | +0.0047 ± 0.0029 | +0.0078 ± 0.0025 |
| Ours, if we had been told his real minutes | -0.0570 ± 0.0037 | -0.0558 ± 0.0032 |
| 80% sportsbooks and 20% ours | -0.0020 ± 0.0004 | **-0.0010 ± 0.0003** |

1. **Minutes.** We miss them by 4.0 on average. Knowing them would help about 50 times as much as better
   assists did. Nobody knows them beforehand, and part of the gain is hindsight: who plays well stays on. The
   sportsbooks beat us exactly in the games where the minutes surprise us.
2. **Luck.** Sportsbooks themselves are only 0.006 better than a coin toss (0.6871 against 0.6931). There is
   little left to win for anyone.
3. **The sportsbooks' cut.** 6.6% on player bets (5.7% at FanDuel, 7.1% at BetRivers), 5.8% with the best price of
   eight. Being as good as they are loses that much. We must be clearly better, on the bets we choose.
4. **News and other people's money.** From the first price to the last their mistakes shrink by 0.0020 ± 0.0011.

**Ours and theirs together beat the last price**, by three margins. The realistic return already works this way, so
it is the best forecast we have. Our own chance stays free of prices.

### Where the missed minutes come from

6,588 player games since November 10, 304 games. How much of our misses each cause explains, in games not used to
fit it:

| Cause | On its own | Only through it |
| --- | --- | --- |
| Played well or badly | 27% | 13% |
| Left early: did not play in the last quarter of a game that was close enough | 14% | 9% |
| Fouls, his own and teammates' | 10% | 3% |
| Blowout | 7% | 2% |
| Overtime | 2% | 1% |
| A teammate left early | 2% | 0% |
| All together | 42% | |

All of these happen during the game. The rest is mostly the coach and chance. A player's last miss says almost
nothing about the next (correlation 0.05, the last five 0.08). So better minutes forecasts are not the way out.

## Choosing picks with the sportsbooks' prices (2026-12-28)

Raymond asked for a real change, because training and new factors gain so little. The idea: take the average
chance of the *other* sportsbooks for a bet, mix in 20% of ours, and pick the prices that pay more than that. At
least two others must have the same line. No other rule is used in this test. The weights 20% and 35% were set beforehand.

Against the last price before tip-off, first price of the day, points, rebounds and assists:

| Way to pick | Bets | All | First half | Second half |
| --- | --- | --- | --- | --- |
| Rules 6 (version 2.19) | 263 | +3.1% ± 0.5 | +3.5% ± 1.1 | +3.0% ± 0.6 |
| Prices alone, 2% or more | 281 | +0.5% ± 0.4 | +0.2% ± 0.6 | +0.9% ± 0.7 |
| Prices and 20% ours, 0% or more | 1,427 | +3.4% ± 0.4 | +3.1% ± 0.5 | +3.8% ± 0.5 |
| **Prices and 20% ours, 2% or more** | 628 | **+5.7% ± 0.6** | +5.5% ± 0.8 | +6.1% ± 0.8 |
| Prices and 35% ours, 2% or more | 1,249 | +3.9% ± 0.4 | +3.7% ± 0.6 | +4.3% ± 0.5 |

**All of these are flattered,** because the test knew who would play and the first price did not. So only players whose
team had the same five and the same regulars as the game before (37% of teams):

| Way to pick | Bets | Against the last price | Bets | Real result at the last price |
| --- | --- | --- | --- | --- |
| Rules 6 (version 2.19) | 92 | +1.4% ± 0.6 | 160 | +9.3% ± 8.6 |
| **Prices and 20% ours, 2% or more** | 209 | **+2.9% ± 0.4** | 414 | +9.0% ± 4.9 |

This is the fairer number: about half of what the tables above and "Is each pass rule right?" show.

**December 27, with the prices and forecasts the live app had:** 147 bets on points, rebounds and assists, +1.9% ± 9.2.
On the other stats, such as threes, steals and combined ones, 180 bets lost 11.8% ± 6.5. Those stats were never
tested on past prices. Prices must be from the same minutes: with older ones mixed in, the odd price is usually
just an old one, and the bets lost 10%.

### A second stage that learns the weights

We let the data choose the weights day by day, as [Benter](https://www.gwern.net/doc/statistics/decision/1994-benter.pdf)
did for horse races. No sportsbook was sharper than the average of the others, so they all count the same. The learned
weight for our own chance was 27% for points, 47% for rebounds and 17% for assists at the last price, which was only
0.0004 ± 0.0002 better than a flat 20%. The flat 20% stays.

## The race of prototypes (2026-12-28)

Raymond asked for a base and several different algorithms, all tested the same way, before choosing a final one.

**The test.** 216,873 prices for points, rebounds and assists at 8 sportsbooks, 214 games on 32 days, each seen several
times a day. A bet is taken the first time that it returns 2% or more, at FanDuel, DraftKings, BetMGM, Caesars, BetRivers
or Fanatics. Prototypes that learn were trained on earlier days only. Days 8 to 21 were for choosing, days 22 to 32 for
one final exam. Each has two scores: its value according to the last average of the other sportsbooks, and the real
profit. Only teams with the same five and regulars as the game before count, because the test knew who would play.

| Prototype, days 8 to 21 | Bets | Against the last price | Real profit |
| --- | --- | --- | --- |
| **Base:** same line at 2 others, 20% ours | 261 | +2.6% ± 0.3 | -2.4% ± 5.5 |
| Same line, prices only | 132 | +1.6% ± 0.4 | -17.1% ± 7.4 |
| Every line, prices only | 228 | +1.7% ± 0.3 | -14.0% ± 5.6 |
| **Every line, 20% ours** | 359 | +2.9% ± 0.3 | +1.0% ± 4.1 |
| Every line, 20% the last ten games instead of ours | 615 | -0.2% ± 0.3 | -0.0% ± 3.5 |
| A sportsbook that is late to follow the others | 15 | +3.5% ± 1.6 | -21.5% ± 23.0 |
| Sharper sportsbooks count more | 231 | +1.6% ± 0.3 | -13.8% ± 5.6 |
| Forecast of the last price, with trees | 343 | +2.7% ± 0.3 | +4.8% ± 4.7 |
| The same without our numbers | 182 | +2.0% ± 0.4 | -19.7% ± 7.5 |
| The same with a simple formula | 372 | +2.5% ± 0.3 | +5.8% ± 4.4 |
| Mistake hunter: learns where the prices are wrong | 904 | -1.2% ± 0.2 | +1.0% ± 2.9 |
| Blend of "every line" and the forecast of the last price | 337 | +3.0% ± 0.3 | +3.5% ± 4.1 |
| The blend, and all judges must agree | 217 | +3.2% ± 0.3 | +0.7% ± 5.5 |
| The blend with 35% ours | 439 | +2.3% ± 0.3 | +3.3% ± 4.3 |

One more, the blend together with the base, was like the blend: +3.0% ± 0.3 on 326 bets.

| Final exam, days 22 to 32 | Bets | Against the last price | Real profit |
| --- | --- | --- | --- |
| Base | 176 | +2.3% ± 0.7 | +0.9% ± 7.0 |
| **Every line, 20% ours** | 255 | +2.7% ± 0.4 | -0.6% ± 5.1 |
| Blend | 256 | +2.8% ± 0.4 | +6.3% ± 6.0 |

**What we learned**

1. **Reading every line wins.** Its bets are as good as those of the base, and there are 40% more. On both parts together it earned
   6.3 ± 1.1 stakes more against the last price, six margins. The app uses a quick way to do this that gives the same chances
   within 0.1 point on average (+5.6 ± 1.0).
2. **Our own forecast is what makes it work.** Every version that used prices alone lost money. Last prices moved 15.5% ± 1.0 of the way from
   the sportsbooks' average towards our number, about the same for points, rebounds and assists. So 20% is about right.
3. **The blend is not better than the simple version** (6.5 against 6.3 stakes), and it needs training. It is left out.
4. **Real profit is not proven for any of them.** The version in the app made +2.1% ± 3.2 on 614 bets, days 8 to 32.

**Can the last price be trusted as a judge?** Yes, as far as we can see. On 18,140 lines the last average said over 55.3% of
the time and it happened 54.7%, a gap of 0.6 ± 0.6. The bets of the winner were worth +2.7% ± 0.2 by the last price, and
really earned +2.1% ± 3.2: that fits, but the real number alone could still be luck. Rebounds went over less often than
the last average said (-2.3 points ± 1.0), to be watched. The days for the final exam had been used before to choose the 20%, so it
was not a fully fresh exam. Trying about 15 versions also makes a lucky winner more likely, but six margins is far more than that explains.

### Prediction markets as extra judges

Polymarket and Kalshi are in the free price feed. PropLine's [own test](https://prop-line.com/sportsbook-accuracy), on 50,448 NBA
player bets in 30 days, calls Polymarket the only one clearly more accurate than the average of the others. That is the seller's own number, and we
have no past prices to check it. For tonight's games their margin is about 3%, against 7% at sportsbooks, and none of 124
lines is more than 8 points from the sportsbooks' average. Both count as extra judges since version 2.20, to be tested live.

### Public methods we learned from

| Source | What it shows | What we took |
| --- | --- | --- |
| [Benter, 1994](https://www.gwern.net/doc/statistics/decision/1994-benter.pdf) | Horse races: his model together with the public odds made money in 4 of 5 seasons | Mixing our chance with the prices |
| [Kaunitz and others, 2017](https://arxiv.org/pdf/1710.02824) | Soccer: prices better than the average of all sportsbooks returned 3.5% in 56,435 simulated bets, until accounts were limited | The average of the others as a judge |
| [Hubáček and Šír](https://arxiv.org/pdf/2010.12508) | A weaker model can still earn money if its mistakes differ from the sportsbooks' | The mistake hunter. It lost here |
| [Prices of tennis matches](https://arxiv.org/pdf/2612.08019) | Most disagreement with a market is the model's own error | Only 20% for our own chance |
| [Ways to turn odds into chances](https://arxiv.org/html/2604.17194) | Ways to take out the margin differ very little, on 90,014 matches | No change |

### What paid data would add

Raymond bought PropLine Hobby on December 28, 2026. The rest is not needed yet:

| Service | Price a month | What it adds |
| --- | --- | --- |
| PropLine Hobby | $9 | **In use.** 5,000 requests a day, last prices before the game, every price change of games up to 30 days old, results, and prices of same-game parlays |
| PropLine Pro | $19 | 25,000 requests a day and 90 days of history |
| PropLine Streaming Lite | $39 | bet365, 180 days of history, and a message when a price moves |
| [The Odds API](https://the-odds-api.com/historical-odds-data/) | from $30, 5 million credits for $119 | Player prices every 5 minutes since May 3, 2023, about 4,400 games. 10 credits for each stat, region and look at a game. Has FanDuel, DraftKings, theScore Bet, BET99, Novig, ProphetX and Kalshi now. Not known which of them it had in older seasons. Its terms allow keeping the data and training on it. No refunds |

### Other free price feeds, and connecting to a sportsbook directly

No sportsbook we use offers its prices to programs, and DraftKings is
[reported to forbid](https://www.smartstake.app/learn/draftkings-api) reading its site with one. Free plans on December 28, 2026:

| Service | Free | For us |
| --- | --- | --- |
| PropLine | 1,000 requests a day. One request holds every game, stat and book | In use |
| Kalshi | Official prices and past prices, no key | Tested below. One judge among the others |
| [OddsPapi](https://oddspapi.io/us/faq) | 250 requests a month, no player bets | No |
| [The Odds API](https://the-odds-api.com/liveapi/guides/v4/) | 500 credits a month. Three stats in 8 games cost 24 | No. About 20 looks a month |
| [SportsGameOdds](https://sportsgameodds.com/pricing) | 2,500 games a month, 10 minutes old | No. Lacks bet365 and theScore Bet, and asks for a card |

None of the free plans has bet365's player bets.

### Would asking more often help? (2026-12-28)

Prices of the evening of December 27, points, rebounds and assists. 2,215 times a book paid 2% or more above what the average
of at least three others on the same line said was right. How long that lasted, until less than 1% was left or the game began:

| After | Still there |
| --- | --- |
| 2 minutes | 91% |
| 3 minutes | 85% |
| 5 minutes | 75% |
| 10 minutes | 62% |
| 1 hour | 29% |

In the last five hours before a game it goes a little faster: 70% after 5 minutes. So asking twice as often would find few
more. Two limits: it is one night, and what came and went between two of our looks is not seen. It also does not
say that these bets win.

**BET99** often has another line than the rest: 49 of 140 were a full point or more away, about as often lower as
higher, against 12 to 22 at most others. Its prices do change all the time, so they are not old. It sets its own lines, and it gets most of our picks because of that.

### Kalshi's past prices (2026-12-28)

Kalshi is a prediction market: people bet against each other, so no sportsbook sets the price. Its official data is free. Bid and
ask of every hour, November 16 to December 27, for points, rebounds and assists, next to the past prices of the sportsbooks.

**Is it closer to the results?** No. On 3,228 lines of 185 games it was 0.04 ± 0.07 better, in hundredths of log loss, so the same.
Points -0.11 ± 0.14, rebounds +0.22 ± 0.10, assists -0.07 ± 0.11. Half Kalshi, half sportsbooks: +0.04 ± 0.03.

**Does it move first?** Yes. Where the two differ, the sportsbooks' last prices moved 54% ± 5 of the way towards Kalshi on
days 8 to 21, and 41% ± 7 on days 22 to 32, which were kept apart.

**Does it pick better bets?** Not proven. Unchanged teams, only lines that Kalshi has, against the last price:

| Way to pick | Days 8 to 21 | Days 22 to 32 |
| --- | --- | --- |
| In use: every line, 20% ours | +2.3% ± 0.5 (120 bets) | not looked at |
| 60% sportsbooks, 20% Kalshi, 20% ours | +2.6% ± 0.5 (120) | +2.2% ± 0.4 (92) |
| 40% sportsbooks, 40% Kalshi, 20% ours | +2.5% ± 0.5 (127) | |
| Kalshi alone | +1.4% ± 0.6 (105) | |
| In use, and Kalshi agrees that it pays | +3.6% ± 0.6 (71) | +2.8% ± 0.6 (61) |
| In use, but Kalshi says it does not pay | +1.5% ± 0.8 (62) | +1.2% ± 1.0 (36) |

Picks that Kalshi agrees with did better both times, but by about two margins, not three. The results of these few bets
say nothing: -16% ± 11 where it agreed on the first days, -2% ± 9 on the last.

**Decision.** Kalshi stays one judge among the others, as in version 2.20. Its yes or no is counted on live nights.

**Slow sportsbooks, tested with Kalshi: not possible.** The past prices of the sportsbooks are about three hours apart, so
only 28 bets came after a move at Kalshi. That is too few. This needs prices minute by minute: our own, or PropLine Hobby.

### Third round: when to bet, and which side (2026-12-28)

The picks of the way in use, split into groups. Unchanged teams, value against the last price. Days 22 to 32 were looked at only
after the first column, but they have been used for other questions before, so they are no longer a fully fresh exam.

| Group | Days 8 to 21 | Days 22 to 32 |
| --- | --- | --- |
| 9 hours or more before the game | +3.4% ± 0.5 (160 bets) | +3.9% ± 0.5 (117) |
| 4 to 9 hours | +2.7% ± 0.4 (146) | +2.5% ± 0.6 (112) |
| 1 to 4 hours | +1.9% ± 0.4 (105) | +1.5% ± 0.5 (63) |
| Under 1 hour | +1.3% ± 0.3 (69) | +1.4% ± 0.5 (35) |
| Overs | +1.8% ± 0.5 (145) | +2.7% ± 0.5 (107) |
| Unders | +3.6% ± 0.5 (214) | +2.7% ± 0.6 (148) |
| Other sportsbooks close together | +2.8% ± 0.5 (116) | +2.9% ± 0.7 (103) |
| Other sportsbooks far apart | +3.2% ± 0.4 (164) | +1.7% ± 0.5 (111) |

- **Early bets beat the last price by more, both times.** Results do not show it: +9% ± 7 and -5% ± 6 for the earliest
  group. This test also leaves out the games where a player turned out to miss, which is the real danger of betting early.
- **Unders are not better than overs.** The gap of 1.8 ± 0.8 was gone on the later days: -0.1 ± 0.7. Dropped.
- **How far the others are apart, or how many they are,** says nothing that held both times. Dropped.
- **Rebound unders** did well at first, +3.6% ± 0.6, and like the rest later, +2.7% ± 0.7. No special rule.

**Decision.** No rule changes. The app already shows a pick as soon as it appears, and counts picks made before and after the
starting fives are known apart. Live nights must show if early is really better.

### Fourth round: moved lines and "20 or more" bets (2026-12-28)

**The idea.** Sportsbooks may take less care over their many side lines than over the main one. The prices of tonight's games at
6:04 AM, against the average of the exchanges (Novig, ProphetX, Polymarket, Kalshi and Pinnacle, at least two of them, at most
6 points apart). 842 lines of points, rebounds, assists, threes and the three together.

| Average return, by the exchanges | Main line | Moved, 60% or more to win | Moved, 20 to 40% | Under 20% |
| --- | --- | --- | --- | --- |
| FanDuel | -6.5% | -8.3% | -6.0% | -6.3% |
| DraftKings | -6.2% | -7.4% | -8.7% | -7.9% |
| theScore Bet | -6.4% | -10.0% | -9.5% | -9.3% |
| Hard Rock | -6.2% | -5.1% | -6.9% | -11.6% |
| BetRivers | -7.0% | -7.5% | -13.2% | -22.2% |
| BET99 | -8.2% | | | |

**Dropped.** Side lines cost as much or more. Some long shots seem to pay (18% of DraftKings' and 20% of FanDuel's under 20%), but at an 11%
chance the exchanges differ by 1.7 points among themselves, and by the most careful one hardly anything is left.

**BET99 stands out.** 10% of its main lines pay 2% or more, against 0 to 2.4% elsewhere. On December 27 such bets were worth
+5.1% ± 0.5 against the last price of the others, but lost 6.4% ± 5.4. Live nights must show who is right.

### Slow sportsbooks after news (2026-12-28)

**The idea.** When something happens, some sportsbooks change their line first. A slow one still has the old price for some
minutes. Tested on the prices our own feed saved for 12 games of December 27, about every 3 minutes: points, rebounds and
assists. A bet counts when it first pays 2% more than the average of at least three others thinks right.

**How fast do they react?** LeBron James was ruled out at 4:05 PM, five hours before his game. Of 349 lines of that game's
players, 10% moved in the first 3 minutes, 27% from 3 to 10 minutes, and 32% from 10 to 30 minutes.

Seven sportsbooks you can bet at:

| Group | Bets | Against the last price | Result |
| --- | --- | --- | --- |
| Others just moved (2.5 points of chance or more in 10 minutes), this book did not follow | 224 | +5.2% ± 1.3 | +30% ± 12 |
| The books simply differ | 1,520 | +3.8% ± 0.3 | -1.7% ± 3.5 |
| This book moved away from the others | 642 | +2.2% ± 0.4 | -7.8% ± 5.3 |
| All, with 359 bets seen too early to tell | 2,745 | +3.5% ± 0.2 | +0.1% ± 1.9 |

By sportsbook against the last price: BET99 +5.1% ± 0.5, BetRivers +4.0% ± 0.5, TonyBet +4.0% ± 0.8, DraftKings +3.6% ± 0.6,
theScore Bet +2.4% ± 1.0, Hard Rock +1.8% ± 1.2, FanDuel -0.3% ± 0.7. So the others tend to follow FanDuel, not the other way round.

**What it means.** Promising, not proven. It is one night, the same bet counts at several sportsbooks, and the result of 224 bets
is mostly luck. The groups were set before looking at the results. No rule changes yet: the same count is made again
after every night. PropLine Hobby has every past price change, so one month of it could settle this in days.

## Every price change of 202 games (2026-12-28)

With PropLine Hobby we downloaded every price change of all games from November 28 to December 27, at about 40 sportsbooks and
exchanges. 185 games also had box scores: 8,257 lines for points, rebounds and assists. Prices are looked at every 5 minutes, and a
bet only counts if the same line is still there 5 minutes later at a good price. "Older" is before December 14, "newer" is the rest.

**The largest finding: betting exchanges are closer to the truth than sportsbooks.** On Novig, ProphetX and Kalshi people bet
against each other. When they and the sportsbooks disagree, this is how much of the difference turned out in favour of the exchanges:

| Time before the game | Points, rebounds, assists | Older | Newer |
| --- | --- | --- | --- |
| At the start | 80% ± 19 | 98% ± 29 | 61% ± 25 |
| 3 hours | 96% ± 19 | 108% ± 27 | 80% ± 26 |
| 8 hours | 49% ± 23 | 22% ± 31 | 73% ± 33 |
| 15 hours | 21% ± 21 | 7% ± 29 | 37% ± 32 |

One reason: players stayed about 2% below what sportsbooks' prices say, and below them by only 0.3% to 0.6% at the exchanges.
Polymarket's share was 10% ± 10, so it does not count any more.

**Bets of 2% or more in the last 6 hours, best of eight sportsbooks:**

| Who decides what a bet is worth | Bets | Result | Older | Newer |
| --- | --- | --- | --- | --- |
| Sportsbooks only | 5,513 | -1.5% ± 0.9 | -3.0% ± 1.5 | -0.5% ± 1.2 |
| Average of all | 5,615 | +0.9% ± 1.0 | +0.1% ± 1.5 | +1.4% ± 1.3 |
| **80% exchanges, 20% sportsbooks** | 5,877 | +2.4% ± 1.0 | +3.0% ± 1.5 | +2.1% ± 1.4 |
| Betting blindly on every under or over, 1 hour before | 6,996 each | -3.7% ± 1.2, -6.6% ± 1.2 | | |

Between 6 and 15 hours before the game none of them won: -0.7% ± 1.0 for the average, -0.3% ± 1.1 with the exchanges.

**Checked on bets it was not found on.** The same share for threes was 106% ± 36, for steals and blocks 122% ± 44, but for combined
stats such as points + rebounds only 5% ± 23. So it holds for single stats and not for combined ones, and all together it was 33% ± 19.
Profit on these other bets was no better with the exchanges (+1.6% ± 1.7) than with the average (+1.8% ± 1.7).

**Our own forecast still helps next to the exchanges.** On teams with the same players as the game before, 30% ± 14 of our difference
proved right. With 20% ours on top, those bets made +3.3% ± 3.2 against +1.7% ± 3.3 for version 2.20. Far too few to prove a profit.

**Checked on a night that had no part in finding it.** December 27, whose results came in later: 6 games.

| Bets of 2% or more on December 27 | Last 6 hours | 6 to 15 hours before |
| --- | --- | --- |
| Sportsbooks only | 203 bets, +0.1% ± 5.0 | 158 bets, -4.6% ± 3.1 |
| Average of all | 199 bets, +7.0% ± 3.8 | 197 bets, -4.6% ± 3.5 |
| **80% exchanges, 20% sportsbooks** | 203 bets, +10.4% ± 4.9 | 220 bets, -2.4% ± 3.0 |

Both findings went the same way again. It is one night, so the size means little. With it, all 191 games give +2.7% ± 1.0 (6,287 bets) in
the last 6 hours, and -0.3% ± 1.0 (5,610) between 6 and 15 hours before.

**In the app since 2.23, rules 9:** a bet is only picked within 6 hours of the game. Early ones are followed apart, to see on live nights
whether that stays true. The difference between early and late is about 3% ± 1.4, so it is likely but not proven.

**In the app since 2.22:** the exchanges get 80% of what "the others" say, for single stats, in the last 6 hours, when two or more have a price.

| Also tested on these games | Result | Decision |
| --- | --- | --- |
| Slow sportsbooks: others just moved, this one did not | 1,949 bets, +0.5% ± 2.7. The +30% of December 27 was mostly luck | Not a rule |
| A sportsbook that just moved away from the others | 3,385 bets, -1.5% ± 2.1 | Not a rule |
| BET99 knows something when it differs | 38% ± 14 of its difference was right. Others are near zero | Watch BET99 on live nights |
| First prices of the day | First 15 minutes +0.1% ± 1.6, later than 8 hours +2.1% ± 1.1 | First prices are not weak |
| After a player of 22+ minutes is ruled out, first 30 minutes, 69 cases | Bets on teammates' overs +20.5% ± 9.5 (113), opponents' unders +9.9% ± 5.2 (256), the rest near zero | **Not a rule.** Tested again below under "After news, looked at again": -2.8% ± 10.3 on 65 |
| Forecast of where the price goes, with trees and with a formula | Explains 1% to 3% of the moves. +2.3% ± 1.5 against +3.2% ± 1.8 for the simple rule | Dropped |
| Other bets with the average of all | Threes +7.0% ± 4.5 (1,279), combined +0.6% ± 2.1 (6,990), steals and blocks +3.4% ± 5.6 (755) | Not picks yet. Threes first |
| Threes again, last 6 hours only, chosen the way of 2.22 | 1,328 bets, +2.8% ± 2.1. Older +5.7% ± 3.7, newer +1.2% ± 2.5. Overs +13.0% ± 6.0 (342), unders -0.8% ± 3.0 (986). Blind bets lose about 6.7% | Better than blind, but a profit is not shown. Followed, not picked |
| Steals and blocks, the same way | Steals +4.8% ± 3.2 (836), blocks -2.2% ± 3.4 (589) | Followed, not picked |
| **First-quarter bets** on points, rebounds and assists, 5,310 lines, last 6.5 hours, average of the others | 738 bets, +1.0% ± 3.1. Points +2.1% ± 3.0, rebounds -4.5% ± 16.0 (38), assists -17% ± 21 (26). The sportsbooks keep 7% to 8% there, and blind bets lose 6% to 8% | Not added |

First-quarter numbers were counted from the play-by-play files, which match the full box scores for 99.1% to 99.9% of players.
Only FanDuel, BetRivers and Hard Rock had enough of these bets with both an over and an under. No exchange had them.

**Winners, spreads, totals and team totals leave almost nothing.** 197 games, six moments in the last 6 hours, main lines of eight sportsbooks, judged by ten
exchanges. A bet had to be there 5 minutes later. "At the last price" is what the bet was worth by everybody's price one minute before the game:

| Bets of 2% or more | Bets in 197 games | Promised | At the last price | Result |
| --- | --- | --- | --- | --- |
| Spreads | 33 | +4.6% | +3.4% ± 1.2 | -9% ± 11 |
| Winners | 19 | +2.9% | +1.1% ± 1.4 | +35% ± 35 |
| Totals | 5 | +2.4% | | |
| Team totals | 25 | +4.0% | about 0% | +30% ± 18 |

That is about two bets in every five games over all sportsbooks together, and the results are too few to read. Judged by Pinnacle and two other low-margin
sportsbooks it was no better. So game lines stay on the screen only. Two mistakes on the way, both found because the numbers were too good to be true:
the feed keeps team totals under the same name as game totals, and in its history Hard Rock's "main" spread is often a far one. The app reads both correctly.

**Combined bets, judged by single prices added up.** The exchanges hardly price points + rebounds + assists together. But they do price the three alone, and
those can be added. Does that say more than the average of the others' combined prices, which the app shows now? 60% of the difference was used, less the
usual gap between the two:

| Combined bets, last 6 hours | 168 games it was made on | 29 games kept apart |
| --- | --- | --- |
| 2% or more, as shown now | 6,105 bets, +0.5% ± 1.1 | 875 bets, +1.5% ± 3.0 |
| **2% or more, with the exchanges' singles** | 5,850 bets, +2.3% ± 1.2 | 843 bets, +3.2% ± 3.0 |
| 4% or more, as shown now | 3,771 bets, +0.9% ± 1.6 | 561 bets, +3.1% ± 2.5 |
| **4% or more, with the exchanges' singles** | 3,615 bets, +3.4% ± 1.8 | 559 bets, +5.0% ± 4.2 |
| Check: 2% or more, with the sportsbooks' singles | 5,227 bets, +0.7% ± 1.3 | 751 bets, +3.1% ± 2.6 |

Better both times, and the check with sportsbooks gained nothing on the first games, as it should. But 59% ± 42 of the difference was right an hour before the
game, and on the games kept apart that could not be measured at all (-42% ± 107). **Promising, not proven.** Combined bets stay out of the picks, and this way
is counted every night with the exam. These bets also lean on the same players as our picks, so they would add fewer new chances than their number says.

**Same-game parlays leave no room.** For three games of December 28 we asked four sportsbooks for 323 prices of two bets on one game, each
bet on its middle line. Our own chance that both win uses the links measured on past games, and the sportsbook's own chance for each bet.

| Two bets on one game | Prices | Average return | Best |
| --- | --- | --- | --- |
| Points and rebounds over, same player | 40 | -12.5% | -2.3% |
| Points and assists over, same player | 40 | -12.6% | -4.0% |
| Points over, two teammates | 36 | -17.6% | -12.6% |
| Points under, two teammates | 36 | -18.9% | -15.4% |
| Points over or under, two opponents | 58 | -21.0% | -15.3% |
| Points over and total over | 40 | -21.2% | -17.4% |
| Points over and rebounds under, same player | 39 | -28.6% | -21.6% |

By sportsbook: Hard Rock -16.6%, FanDuel -18.4%, BetMGM -19.5%, BetRivers -22.4%. DraftKings gave no price. Two bets on different games cost
about 12%. So the app keeps building parlays from different games only, and My bet now says what a same-game parlay costs.

**After news, looked at again: weaker.** The 69 cases above came from the injury feed, whose times can be late. The prices show the news themselves: all lines of a
regular vanish at most sportsbooks at once. That happened 20 times in the last 6 hours (17 games, 19 of them also in the feed), and none of these players played. In the first half
hour, bets of 2% or more on teammates' overs made -2.8% ± 10.3 (65) and on opponents' unders -2.5% ± 9.5 (101). Every teammate's over, blindly: -14.7% ± 8.5 (245).
So there is no rule here, and the +20.5% was probably luck.

**How long does a good price last?** 191 games, middle lines in the last 6 hours that promised 4% or more, 9,738 times at eight sportsbooks. This says nothing about
profit, only about time:

| After | Same price or better still there | Still promises 4% |
| --- | --- | --- |
| 5 minutes | 71% | 50% |
| 15 minutes | 55% | 34% |
| 30 minutes | 47% | 29% |
| 1 hour | 40% | 22% |

Half of the prices were gone after 20 minutes: 10 at FanDuel, theScore Bet and TonyBet, 15 at DraftKings, 25 to 40 at the others. So the app shows since version 2.29 when it found a
pick, and can show a message about a new one.

**Can the exchanges be read better?** Three ideas from papers, all on the last 6 hours, bets of 2% or more:

- *A small gap between the buying and the selling price means more money and more knowledge.* True for the forecast: an exchange
  with a gap under 4.5% was right in 95% ± 31 of the difference 3 hours before the game, one with a larger gap in 42% ± 24.
- *A chance counts more when the exchanges agree with each other.* Too little difference: 139% ± 55 against 90% ± 36.
- *Another way to take out the sportsbooks' cut* (the "power" method), which gives overs and unders a different share of it.

| Who decides what a bet is worth | Bets | Result | Older | Newer |
| --- | --- | --- | --- | --- |
| **As in 2.22** | 6,084 | +2.4% ± 1.0 | +3.3% ± 1.4 | +1.8% ± 1.3 |
| Exchanges weighted by how small their gap is | 5,498 | +2.5% ± 1.1 | +2.5% ± 1.6 | +2.4% ± 1.4 |
| Only exchanges with a small gap | 5,568 | +1.6% ± 1.0 | +2.1% ± 1.6 | +1.3% ± 1.3 |
| The power method | 6,104 | +2.0% ± 1.0 | +1.8% ± 1.5 | +2.1% ± 1.3 |
| Check: sportsbooks only, but all moved by the usual gap to the exchanges | 4,159 | +0.9% ± 1.3 | -0.3% ± 2.0 | +1.6% ± 1.6 |
| Check: exchanges without that usual gap | 5,874 | +1.7% ± 1.0 | +1.8% ± 1.6 | +1.6% ± 1.2 |

Nothing changes, since no version picks better. The two checks matter: the exchanges are not only right because they are lower for everybody
(1.1% to 1.6%), which would mean "bet more unders". Most of what they add is about single players.
Read for this: [Franck, Verbeek and Nüesch](https://ideas.repec.org/r/eee/intfor/v26yi3p448-459.html), who found Betfair closer than bookmakers on 5,478
football matches, a [test of Betfair on 200,622 matches](https://mpra.ub.uni-muenchen.de/126351/1/MPRA_paper_126351.pdf) that found no bias in its prices, and
[a comparison of ways to remove the cut](https://www.mdpi.com/2227-7390/13/24/3976).

**Learned weights.** How much each sportsbook and exchange should count, learned on one half of the games and used on the other: 6,471 bets,
+2.7% ± 1.0, against +2.4% ± 1.0 as it is. No real gain. BET99 got a little more weight in both halves, FanDuel, DraftKings, Hard Rock and TonyBet less.

**The app's exact way of picking, on every line.** Until here each sportsbook was tested on its middle line only. The app also reads the
lines around it: "over 18.5" next to 24.5, or "20+ points". So we took every line of eight sportsbooks at six moments in the last 6 hours, and
judged each with the prices closest to that line, as the app does. Our own 20% is not in it. 191 games, bets of 2% or more:

| Bets | Number | Result | Older | Newer |
| --- | --- | --- | --- | --- |
| First count, **wrong** | 11,376 | +5.4% ± 1.2 | | |
| **All, corrected** | 9,441 | **+4.6% ± 1.2** | | |
| **All, counted by the checker** | 8,952 | **+4.0% ± 1.2** | +1.0% ± 1.7 | +6.6% ± 1.7 |
| Middle lines | 4,202 | +3.6% ± 1.6 | +2.0% ± 2.6 | +4.4% ± 2.0 |
| Extra lines at Hard Rock, over and under | 3,469 | +5.8% ± 2.2 | +4.4% ± 2.8 | +7.2% ± 3.3 |
| "20+" bets, everywhere | 1,770 | +4.4% ± 2.8 | -3.6% ± 3.7 | +10.5% ± 3.9 |

**The mistake.** An independent check (the `backtest-auditor`) turned the first count down. Hard Rock offers extra lines only 1 and 2 above and below
its middle line. When that line moves, the feed keeps sending the old ones at their last price, with a fresh time, as if they could still be bet.
2,358 of its 5,798 bets were on such dead lines, and they made +9.9% on prices nobody could get. Another 1,379 were the middle line again
at an older price. Our own morning check, "48 of 48 agree", was misleading: we had asked for 100, and Hard Rock refused 52, which we should have
followed up. Since 2.26 the app only reads the lines around the present middle line. On the morning of December 28 Hard Rock itself still
priced 342 of 373 of those, and at 2:42 PM, about 5 hours before the first game, 390 of 391. At 6:30 PM, for the first three games,
it priced 395 of 398.

What the check says about the corrected number:

- **It leans on part of the games.** Before December 14 +1.0% ± 1.7, after it +6.6% ± 1.7. Without the ten best games +2.2%.
- **It drops when we are late.** Middle lines paid at the price of the next look: +1.0% ± 1.8.
- **One bet per player and game** gives +4.1% ± 1.9 on 2,470 bets.
- **The margin is too small.** About 30 tests used the same games, and the limit of 1.25 below was chosen after seeing them. Without that limit: +2.9% ± 1.2.
- Nothing was wrong with the times of the prices, the results, ties or the names.

**Who moved: the sportsbook, or the exchanges?** A bet can become good because this sportsbook raised its price, or because the others moved and it
did not follow. The first could be a warning. Same bets as above, against the look before (an hour or two earlier):

| This sportsbook's price since the look before | Bets | Result | Older | Newer |
| --- | --- | --- | --- | --- |
| At least 1% better | 2,548 | +1.4% ± 2.1 | -10.1% ± 3.6 | +6.6% ± 2.4 |
| About the same | 5,885 | +6.3% ± 1.5 | +5.0% ± 2.1 | +7.5% ± 2.1 |
| At least 1% worse, still good | 1,270 | +5.7% ± 3.1 | +3.2% ± 5.8 | +6.5% ± 3.6 |

The gap is 6.3 points ± 2.8, only two margins, and it is gone in the newer games. **No new rule.** Two more things from this test: bets with a higher
promise did better (2% to 4%: +2.9% ± 1.3, above 10%: +9.9% ± 3.4), as they should. And the same bets paid at the price of the next look made
+2.9% ± 1.3 instead of +5.3% ± 1.3. So **being quick matters:** about half of the profit is gone after an hour.

### Do the best picks stand first? (2026-12-28)

Nobody bets on 300 picks, so the first few matter most. We took the best picks of each night, one per player, at each of the six moments, and
compared our score with other ways to put the same picks in order. All of this is on the same 191 games as above, at any sportsbook.

| Order | Best 5 | Best 10 | Best 20 | Best 5, 10, 20 at FanDuel, DraftKings and theScore Bet |
| --- | --- | --- | --- | --- |
| **Score until 2.26**, full marks at +6% | -1.4% | +0.7% | +5.0% | +4.5%, +3.9%, +4.1% |
| At random, average of 40 draws | +4.5% | +4.6% | +4.9% | one draw: +6.1%, +3.0%, +3.8% |
| **Full marks at +10%** | +5.4% | +5.9% | +7.5% | +8.4%, +6.9%, +5.9% |
| Gain of that | 6.8 ± 3.4 | 5.2 ± 2.7 | 2.5 ± 1.4 | 4.0 ± 3.0, 3.0 ± 1.1, 1.7 ± 0.6 |
| By return alone | +16.8% | +12.1% | +9.5% | +12.0%, +7.1%, +4.3% |

So the score did not put the best picks first. From +6% on every return got the same 70 points, and then the chance decided. A high chance alone
said nothing good: bets above 70% returned -1.7% ± 1.8 (1,062), the others +4.9% ± 1.3.

**Which return is enough?** One bet per player, stat, side and line:

| Promised return | Bets | Result | Older | Newer |
| --- | --- | --- | --- | --- |
| Less than 4%, at its last look | 5,013 | +1.0% ± 1.4 | | |
| 4% or more, at its last look | 4,428 | +7.7% ± 1.8 | | |
| Gap | | 6.7 ± 2.1, **flattered** | 5.3 ± 3.5 | 7.6 ± 2.7 |
| **Gap at the first look, as the app picks** | | **4.3 ± 2.2** | 4.2 ± 3.4 | 4.2 ± 2.8 |

A small promise is mostly a small mistake in the measurement. **Rules 10, since 2.27:** a pick must promise 4%, and full marks need +10%. That gives about half as
many picks. What to doubt: these are the same games on which rules 9 were built, so the size of the gain is surely flattered. High promises
can also come from old prices in the feed: bets of 4% and more made +7.5% ± 2.0 at once, and +4.4% ± 2.0 paid an hour or two later (3,097, lines near the middle). Both rule sets are
now fixed, and get compared on every new night. Rules 9 can be worked out from the bets that only the return held back.

**Does 4% hold up elsewhere?** Checked after the change, on bets that played no part in it:

| Other bets | 2% to 4% | 4% or more | Says |
| --- | --- | --- | --- |
| Points, rebounds, assists, November 11 to 27, another price feed without exchanges, last 6 hours | +1.3% ± 3.8 (816) | +8.6% ± 5.3 (546) | For |
| The same, any time of the day | +3.9% ± 3.2 (1,323) | +14.2% ± 4.6 (791) | For |
| The same feed from November 28 on, last 6 hours | +5.4% ± 4.3 (617) | -0.0% ± 7.0 (390) | Against |
| Threes, last 6 hours, all of 2% or more next to those of 4% | +2.8% ± 2.1 (1,328) | +3.9% ± 4.0 (477) | Nothing |
| Steals, the same | +4.8% ± 3.2 (836) | -0.9% ± 5.5 (346) | Against |
| Blocks, the same | -2.2% ± 3.4 (589) | -8.7% ± 4.9 (316) | Against |

So it held on the earlier games for the three stats we pick, but not on the later ones in that feed, and not for the other stats. No reason yet to pick threes, steals or blocks at a higher promise.

**Why did likely bets not pay?** We compared how often every bet won with the chance we gave it, in points:

| Chance we gave | All prices | Prices that promise 2% or more |
| --- | --- | --- |
| 40% to 50% | -0.2 ± 0.3 | +1.6 ± 1.2 |
| 50% to 60% | +0.2 ± 0.3 | +0.5 ± 0.9 |
| 60% to 70% | +1.3 ± 0.4 | +1.8 ± 1.2 |
| **70% to 80%** | +1.9 ± 0.4 | **-6.7 ± 2.0** (1,731) |
| **80% to 90%** | +1.4 ± 0.4 | **-4.4 ± 2.9** (818) |

Likely bets as a whole won a little more often than we say. But when one sportsbook pays well for such a bet, it lost far more often. The worst were
overs (-7.9 ± 2.5) and points (-8.2 ± 2.2): "10 or more points" for someone who then plays little. Our reading: that sportsbook knows of a problem
before the others. That is a guess, the numbers are not. The older games say the same as the newer ones: 4.5 ± 3.2 and 7.6 ± 3.0 lower returns than other picks.

So **since 2.28 a pick may have a chance of 70% at most**, as part of rules 10. The limit was chosen after looking at four, so it can be off. Such bets are
followed apart, and Results will show if the rule is wrong. The table counts a bet again at each look. Counted once: -5.0 ± 1.3 points (1,046). Lines more than 0.6 spreads from the middle (+0.7% ± 2.0 against +4.8% ± 1.4) are mostly the same bets, so they get no rule of their own.

**What an independent check said about rules 10** (`backtest-auditor`, the same morning): reasonable, if judged on new games only.

- **4%: the direction is accepted, the size is not.** I had counted each bet at its last look, which nobody can know in advance. At the first look the gap is 4.3 ± 2.2.
  Without prices that look out of date it is 2.9 ± 2.3, and paid at the next look 1.8 ± 2.4. After so many tries on the same games, 2 to 4 points is a fair guess.
- **Order: half accepted.** The old score did not beat random order (-5.9 ± 3.2, -3.9 ± 2.6 and +0.1 ± 1.7 for the best 5, 10 and 20). The new one beats the old one,
  but not random order in a proven way (+0.9 ± 3.7, +1.3 ± 2.8, +2.6 ± 1.7).
- **70%: accepted, the strongest of the three.** It holds in both halves (-5.7 ± 1.8 and -4.3 ± 2.0) and without Hard Rock (-7.4 ± 2.2). But bets of 65% to 70% did well
  (+8.3% ± 2.1), so the exact limit is partly luck.
- **All together, at the first look:** rules 10 +8.5% ± 1.8 on 4,772 bets, rules 9 +4.6% ± 1.2 on 9,441. With one bet per player and night +5.0% against +3.4%, a
  difference of 1.5 ± 1.7. **Do not expect +8%.**

**Rules 10 on games nobody had looked at.** Of the 12 games on December 27, the last 6 were in no test yet. The rules were already fixed, so this was a real exam:

| December 27, last 6 games | Bets | Won | Expected | Result |
| --- | --- | --- | --- | --- |
| **Rules 10** | 196 | 50.0% | 54.2% | **-2.4% ± 7.9** |
| Rules 9 | 359 | 55.7% | 55.3% | +5.2% ± 5.5 |
| Left out by rules 10: 2% to 4% | 222 | 57.2% | 54.0% | +9.9% ± 5.3 |
| Left out by rules 10: above 70% | 23 | 82.6% | 77.7% | +11.3% ± 4.9 |
| Blind, every price of 40% to 70% | 1,432 | 54.7% | 54.4% | -3.5% ± 1.0 |

Here the old rules did better, by 7.6 points ± 4.5. Six games are too few to say which is right, but it is no support for rules 10. Every new night gets the
same exam with the same program (`experiments/exam` in the project files).

**How we decide, fixed before tonight's games.** Both kinds of evidence count by how sure they are: the 191 games as the checker saw them (rules 10 better by
2.9 ± 2.3) and all new nights together. After these six games that gives **+0.7 ± 2.0**. If it is below zero on December 31, we go back to rules 9.
Also fair to say: bets of 2% to 4% are not bad (+3.9% ± 1.4 on 5,973 bets of the 191 games). Rules 10 only aims at a better average for someone who places a few bets a day.

**Is the last price a better judge than results?** Results are mostly luck, so we valued each bet by everybody's price one minute before the game, without its own
sportsbook. Over 67,772 bets that value predicted the result almost one to one (0.99 ± 0.11), with a tenth of the noise. At first we thought this settles rules 10:
+6.9% ± 0.2 against +4.6% ± 0.1 for rules 9, and +5.1% ± 0.5 against +3.3% ± 0.3 on the six new games. **The independent check turned that down:**

- A higher promise almost always stays higher at the last price, since many exchange prices do not change in between. The gap in value (2.3) is simply the gap in promise (2.3).
  Rules 10 "won" in 188 of 191 games that way, but by results in only 112.
- Within the bets of rules 10 the link is unproven: 0.65 ± 0.27, and 0.51 ± 0.30 for bets made 2 hours or more before the game.
- **By results the gain of rules 10 comes late:** +4.0 ± 1.0 for all, but +0.8 ± 1.5 for bets 2 hours or more before, and +2.0 ± 1.2 when paid at the next look.
- Some groups did worse than their last price said: chances above 70% (-5.4 ± 1.9), assists (-5.4 ± 2.4) and BET99 (-5.5 ± 2.9). With about 25 groups looked at, the last two may be luck.

So the last price is used to see if our picks as a whole beat it, and to spot faults. It has **no vote** on limits, on the 70% rule or on how much the exchanges count.

*Also tried with it:* a small model that learns which promises hold, from 18 facts about each bet. On 20 later days it chose bets worth 0.2 to 0.5 points more than simply taking the
highest promise, and results did not differ. Dropped. *And the 6 hours:* middle lines of 4% or more 6 to 10 hours before a game made +3.3% ± 1.8 (2,295), as much as 3 to 6 hours before
(+3.2% ± 1.9, 2,171), but those of 2% or more 6 to 15 hours before fell 2.6 ± 1.0 short of their last price. Not clear enough to change the 6 hours.

So only new games can decide. The rules stay as they are now, and every night from December 28 on is a real test.

- **Nobody knows if Hard Rock pays the same in Ontario**, where it opened in July 2026. Raymond can see that in its app.
- **Far from the middle it does not work:** 0.6 to 1.2 spreads away, Hard Rock's extra lines made -2.6% ± 2.8 (811) and "20+" bets -2.8% ± 4.2 (373).
- By sportsbook, middle lines: theScore Bet +17.2% ± 5.4 (283), BetRivers +5.6% ± 3.5 (807), BetMGM +5.1% ± 3.6 (789), FanDuel +4.2% ± 8.1 (169),
  DraftKings +3.6% ± 4.2 (575), BET99 -1.4% ± 2.9 (1,348). These groups are small, so the order can be luck.

**Prices that cannot belong together.** At an exchange one side is sometimes a leftover: both sides together then cost far more than 1. With those
read as real prices, as the app did until 2.24, the checker counts +2.9% ± 1.2 instead of +4.0%. Since 2.25 they are left out when both sides
together cost more than 1.25. Limits of 1.12 and 1.06 gave about the same as 1.25, in the count that still had the dead lines.

**What to keep in mind.** The value against the last price of the other sportsbooks is too kind: a sportsbook's own last price knows
something too, about a third of the total. So results count more than that value from now on. First we had made a mistake: the easier and harder
lines of PrizePicks all pay the same and were read as real lines. Every number here is from after that was fixed.

### The same way of picking in hockey (2026-12-28)

The 191 games have been used for about 45 tests, so they can hardly show anything new. Hockey can: the same sportsbooks and exchanges price its
players, and no rule had seen those games. 204 NHL games of the last 30 days, shots, points, goals, assists and blocked shots, last 6 hours. What would be compared was
fixed before looking: 4% and more against 2% to 4%, and against every bet. A shorter version of our test was used, which compares only exactly the same line. The
basketball column is that same short version on our 191 games. **It is there to compare, not as a result:** the rules were made on those games.

| Bets | Hockey | Result | Basketball | Result |
| --- | --- | --- | --- | --- |
| Every bet of 40% to 70% | 18,829 | -3.1% ± 0.3 | 27,925 | -3.8% ± 0.2 |
| Promise of 2% to 4% | 1,841 | -1.0% ± 2.3 | 3,776 | +1.5% ± 1.5 |
| **Rules 10: 4% and more** | 937 | **-5.0% ± 3.2** | 2,912 | +7.5% ± 1.8 |
| Rules 9: 2% and more, no upper limit | 2,397 | -2.0% ± 1.9 | 5,270 | +3.8% ± 1.3 |
| 4% and more, sportsbooks alone as judge | 906 | -9.2% ± 3.7 | 1,564 | -1.4% ± 2.6 |
| Rules 10 without Hard Rock | 423 | -2.4% ± 5.0 | 2,824 | +7.5% ± 1.8 |

**What held up:** the exchanges are closest to the truth in hockey too. On 16,068 lines they beat the average sportsbook by 3.2 ± 0.5 thousandths (basketball
1.6 ± 0.5), and the best mix gives them 1.02 ± 0.19 and the sportsbooks 0.06 ± 0.22. This was the main finding of the morning, now seen on games that did not produce it.

**What did not hold up:** the profit. The picks promised +6.1% and lost 5.0%. A higher promise was not better (4.0 points ± 3.3 worse than 2% to 4%). So
knowing who is right on average is not enough: where one sportsbook stands far from the rest, it was often not a gift. Hockey has fewer such bets, and Hard Rock
made 570 of the 937, but without it there is no profit either.

**What it means.** It is another sport, so it has no vote on December 31 and no rule changes. But it is a real warning that the +4% on past basketball games could be partly luck, and
one more reason to wait for new games before betting real money on it. The test was not checked by an independent reader.

### And in football (2026-12-28)

The same test, compared in the same way, on 71 NFL games of the last 30 days: yards, catches, attempts, completions and touchdown passes.

| Bets | Number | Result |
| --- | --- | --- |
| Every bet of 40% to 70% | 22,440 | -3.9% ± 0.6 |
| Promise of 2% to 4% | 1,949 | +3.0% ± 3.1 |
| **Rules 10: 4% and more** | 1,526 | **+5.8% ± 3.9** |
| Rules 9: 2% and more, no upper limit | 2,795 | +5.1% ± 2.9 |
| 4% and more, sportsbooks alone as judge | 313 | -3.1% ± 5.7 |
| Rules 10, one bet per player and game | 643 | +0.8% ± 3.6 |

Better than hockey, but it leans on a few games: without the best five of 71 the +5.8% is +1.0%. In 68 cases a player still had prices 10 minutes before the game but has no
numbers. They were left out, as sportsbooks give the money back when a player does not play. Counting them all as zero gives +6.4%, so it hardly matters.
The exchanges were **not** closer to the truth here: 0.1 ± 0.8 thousandths, and the best mix gives both sides about the same say.

**Everything no rule had seen, together:** 204 hockey games, 71 football games and the last six basketball games of December 27.

| Bets | Hockey | Football | Basketball, 6 games | Together |
| --- | --- | --- | --- | --- |
| Rules 10 | -5.0% ± 3.2 | +5.8% ± 3.9 | -2.4% ± 7.9 | **-0.8% ± 2.4** |
| Rules 9 | -2.0% ± 1.9 | +5.1% ± 2.9 | +5.2% ± 5.5 | **+0.5% ± 1.5** |

So on unseen games the way of picking has about broken even. That is better than betting blindly, which loses 3% to 4%, but there is no proven profit, and the promise of
6% to 7% was not kept. Three sports in one number is a rough measure, since they can differ for good reasons. It has no vote on December 31.

**Who moved, asked again on these games.** In basketball, bets that became good because the sportsbook raised its own price did 6.3 points ± 2.8 worse than those whose
price had stayed. That was too little for a rule, so hockey and football were the judge. Bets of 2% and more, compared as before:

| This sportsbook's price since the look before | Hockey | Football |
| --- | --- | --- |
| At least 1% better | +0.2% ± 3.3 (793) | +3.0% ± 4.9 (437) |
| About the same | +1.9% ± 2.8 (1,074) | +8.2% ± 3.9 (1,595) |
| Difference | 1.6 ± 4.6 | 5.2 ± 5.8 |

The direction is the same in all three sports, but the new games alone say 3.0 ± 3.6, and all three together 5.1 ± 2.2. Our bar is three margins, so there is **no new rule**. It stays on the list.

### Learning which good prices are traps, from other sports (2026-12-28)

**Question.** Can the losing "good" prices be told from the winning ones? A model learned it from the 204 hockey and 71 football
games, from things known before the bet: which sportsbook moved, how many others agree, the age of the price, over or
under, the chance and the promised return. It had to help on games of those two sports it had not seen, before it was allowed near basketball.

| Return gained by leaving out what the model called traps | Gain |
| --- | --- |
| Hockey | +0.6% ± 1.3 |
| Football | -0.2% ± 1.4 |

**Result: dropped.** No basketball game was touched. College football has only one exchange and EuroLeague almost no
sportsbooks in the feed, so they cannot help either.

### Both sides at two sportsbooks (2026-12-28)

**Question.** Sportsbooks disagree. When one pays enough on the over and another on the under, both can be bet, and one always
wins. Is that a way to earn with little risk, without any forecast?

**Test.** 191 past games. The first chance for each player and stat, with the over's line never above the under's, a
profit of at least 1% with split stakes, and both prices still there 5 minutes later. The second bet is placed 5 minutes after the
first, at whatever the price is by then. An independent check found the first version too rosy, and these are its numbers:

| Sportsbooks | Pairs a game | Return | Locked in, without lucky failures | Lost money |
| --- | --- | --- | --- | --- |
| Eight, all in our feed | 4.6 | +2.3% ± 0.3 | +1.9% ± 0.1 | 7% |
| The same without BET99 | 1.4 | +2.0% ± 0.8 | +1.4% ± 0.2 | 15% |
| FanDuel, DraftKings, theScore Bet | 0.3 | +1.4% ± 1.6 | +2.2% ± 0.4 | 26% of 62 |

- **Real in the feed, not proven for Raymond's three sportsbooks.** There it rests on five games. Without them it is -0.2%.
- BET99 is in 72% of the pairs, and mostly the one that differs. Its prices reach the feed every 8 minutes in the middle, a quarter
  of them after 26 minutes or more, so part of this may be old prices. Placing the second bet 10 or 15 minutes later still gave +2.0% and +1.8%.
- The worst pair lost 20%. A pair is only safe once both bets stand.
- Mostly rebounds and assists. A quarter of the chances at the eight came between 1 and 9 AM.
- **Lines apart** ("middles", over 24.5 and under 25.5, where both can win) that cost up to 3%: +4.3% ± 1.8 on 183. Too few.

**What past prices cannot tell:** if the Ontario apps show the same prices, how much they accept, and whether they cancel a bet. On
December 28 at 3:41 PM, 12 prices of six players on BET99's Ontario page, over and under, matched the feed within 0.01. The best pair
of 3:35 PM, +5.7% on Ighodaro's rebounds, was down to +0.7% six minutes later, because BET99 went from 2.00 to 1.83.

**How long they last,** read from every price the app itself saved for tonight's four games until 3:42 PM, pairs of 1% or more:

| Sportsbooks | Times a pair stood | Middle | Gone within 5 minutes | Over an hour |
| --- | --- | --- | --- | --- |
| All nine | 155, on 48 player lines | 8 min | 46% | 14% |
| FanDuel, DraftKings, theScore Bet, BET99 | 115 | 4 min | 52% | 12% |
| Without BET99 | 2 | under a minute | 2 of 2 | none |

Pairs of 3% or more lasted 2 minutes in the middle. At night prices come once an hour, so these times are rough.

**What settles it:** the next 40 pairs, at least 20 with BET99 and 10 at his three. Open both apps within 2 minutes, note the line, the
price and the highest stake, and again 5 minutes later. If fewer than 70% are there on both sides, the method fails.

**Built in version 2.31** as its own page beside the picks, with this warning on top. It changes no pick.

**Which bet first?** 1,540 past pairs of 1% or more at the eight, the second bet 5 minutes after the first. The order hardly matters. With BET99
in the pair (887), BET99 first ended in a sure loss in 5.4% of pairs and BET99 second in 3.6%. The price far above the others first was
0.3 points ± 0.1 better over all pairs, but not with BET99. Twice the wait costs more than the wrong order: at 10 minutes 8.2% and 5.1%.

### Leftover prices at exchanges, and do the filters work? (2026-12-28)

Raymond asked why Paul George over 16.5 points + assists had a 93% chance and was still no pick. **The 93% was wrong.** The only other source was
ProphetX, with 1.01 on over 14.5 and 3.85 on the under. Nobody traded there. The two together cost 1.249, just under the limit of 1.25, and the app read
97% from them. FanDuel's own price means 82% at most, and our own numbers said 69%. James Harden and Dejounte Murray had the same fault that evening.

**Which prices can be trusted?** 1.3 million prices with both sides, points, rebounds and assists, main and extra lines, at five moments before 191 games. For the
favourite of each: what the source said, against how often it won. "Cost" is what both sides together cost for a bet that pays 1.

| Cost | Sportsbooks | Novig | ProphetX | ProphetX, 85% and more |
| --- | --- | --- | --- | --- |
| 1.03 to 1.06 | +0.4 ± 0.3 | -0.4 ± 0.2 | -0.5 ± 0.3 | -1.6 ± 0.4 |
| 1.06 to 1.09 | +0.3 ± 0.4 | -1.3 ± 0.4 | -0.9 ± 0.3 | -2.2 ± 0.3 |
| 1.09 to 1.12 | -0.2 ± 0.6 | -1.8 ± 0.7 | -1.1 ± 0.4 | -3.4 ± 0.5 |
| 1.12 to 1.16 | +4.3 ± 2.0 | -1.7 ± 0.8 | -2.1 ± 0.5 | -4.1 ± 0.7 |
| 1.16 to 1.20 | too few | -1.4 ± 1.1 | -3.1 ± 0.6 | -5.6 ± 0.9 |
| 1.20 to 1.25 | too few | -4.7 ± 1.2 | -3.9 ± 0.6 | -6.8 ± 0.9 |
| 1.25 to 1.40, already left out | too few | -5.7 ± 1.4 | -5.2 ± 0.4 | -8.9 ± 0.7 |

The more the two sides cost, the more an exchange overstates its favourite. Sportsbooks do not have this. **Built in version 2.36:** an exchange counts only when both
sides together cost less than 1.09. For sportsbooks the limit stays 1.25.

**Were the picks hurt by it?** Hardly. The same way of picking on the same 191 games, before our own 20% is added:

| Limit | Picks | Result | Above 70%, promised 4% or more |
| --- | --- | --- | --- |
| 1.25 | 5,029 | +7.9% ± 1.8 | -1.0% ± 2.7 (604) |
| 1.12 | 4,425 | +6.1% ± 1.8 | -0.7% ± 2.6 (629) |
| **1.09** | 4,258 | +6.8% ± 1.8 | +0.1% ± 2.5 (661) |
| 1.07 | 4,184 | +6.1% ± 1.8 | +1.5% ± 2.4 (697) |

The rules already kept most of these bets out. So this repairs the chance on the screen, not the profit. On unseen games in other sports: hockey -5.9% ± 3.8 instead of
-5.0% ± 3.2, football +7.3% ± 4.3 instead of +5.8% ± 3.9. Since 2.37 this is called rules 11, so that the record of picks starts clean. The 1.09 was chosen from the first table, not from the results of picks.

**Do the filters on Today do what they say?** What a person sees at one sportsbook at six moments before a game, limit 1.09, without our own 20%:

| Filter | Bets seen | Said | Won | Return |
| --- | --- | --- | --- | --- |
| All lines, rules off | 1,081,119 | 59.6% | 60.1% | -4.6% ± 0.3 |
| **All lines, picks only** | 9,563 | 55.8% | 55.0% | **+5.9% ± 2.3** |
| Best line only, rules off | 300,049 | 56.4% | 56.7% | -2.3% ± 0.5 |
| Best line only, picks only | 8,538 | 55.7% | 54.3% | +4.9% ± 2.2 |
| Chance 35% to 50%, rules off | 301,815 | 44.7% | 44.6% | -6.0% ± 0.8 |
| Chance 60% to 70% | 149,311 | 64.6% | 65.4% | -3.8% ± 0.6 |
| Chance 80% to 90% | 124,500 | 84.9% | 86.3% | -3.8% ± 0.5 |
| Chance 90% and more | 25,436 | 92.0% | 92.4% | -3.5% ± 0.6 |
| Return -5% to 0% | 384,830 | 60.7% | 61.2% | -2.4% ± 0.5 |
| Return 0% to 2% | 32,239 | 58.9% | 59.0% | +1.0% ± 1.0 |
| Return 4% to 7% | 7,732 | 57.8% | 56.4% | +3.1% ± 1.9 |
| Return 10% and more, picks only | 1,739 | 56.5% | 53.8% | +9.0% ± 5.1 |
| Return 10% and more, chance above 70% | 457 | 76.9% | 65.4% | +2.2% ± 6.8 |
| Return 10% and more, one other source | 122 | 67.6% | 50.8% | -11.1% ± 9.7 |

- **The chance is honest** in every group, within about 1.4 points. But a higher chance does not earn more.
- **The return sorts bets.** Below 0 loses, above 0 does not, though the biggest promises are kept only in part.
- **"Every line" finds as good picks as "best line"**, only more of them on the same players. The difference is within luck.
- **The rules make the difference**, but they were made on these same games, so the +5.9% is too kind. On unseen games the way of picking broke even.

### Covering a pick with the other side (2026-12-28)

**Question.** A pick can lose. What if the other side is bet at the same moment at another sportsbook, when that is cheap?

**Test.** The picks of rules 10 on the 191 games, middle lines, one per player and stat. "Covered" means both bets at that moment, split
so that both pay back the same. All per $100 on the pick itself. Both bets are assumed to be accepted at once.

| Picks that can be covered at no cost | Picks | Promised | Alone | Covered | Nights lost, alone | Nights lost, covered |
| --- | --- | --- | --- | --- | --- | --- |
| Eight sportsbooks | 559 of 2,180 | +7.6 | +6.0 ± 4.1 | **+4.1** | 9 of 27 | 0 |
| FanDuel, DraftKings, theScore Bet, BET99 | 346 of 1,502 | +7.6 | +3.3 ± 4.9 | **+3.3** | 10 of 25 | 0 |
| Without BET99 | 50 of 640 | +7.9 | -7.2 ± 13.8 | +3.8 | 9 of 18 | 0 |

- **It gives up about half of what a pick promises, and takes away the risk.** The promise is not proven on new games, the cover is
  arithmetic. So for a quarter of the picks this is the better deal for "greater return for lower risk".
- **Waiting for a better moment helps a little.** Looking until tip-off instead of only at once, and covering when 1% or more is locked in,
  covers 22% of the picks at the four sportsbooks instead of 12%, for +4.7 per $100 (+2.2 alone). Over all picks: +3.5 ± 2.3 covered when
  possible, +2.9 ± 2.7 never covered, and the deepest fall 16 bets instead of 27. Most picks can never be covered, so most of the risk
  stays. Not built: it needs the price at which a bet was really placed.
- Covering at a cost of up to 2% as well cut the deepest fall from 26 to 14 bets, but it gives the promised profit away. Not used.
- The limits of "Both sides" hold here too: a price can change between the two bets, and a sportsbook can cancel one.

**Built in version 2.34:** the details of a bet say when it can be covered at a profit at another of your apps, and with how much.

### Both sides, looked at again (2026-12-29)

**Question.** Raymond saw no pairs at 1 AM. Did none exist? Is there a better way to search, for later days too, and do game analytics help?

**Why the page was empty.** At night prices come once an hour, but a pair needs prices of at most 10 minutes old. In the prices of
12:40 AM there were 9 pairs of 1% or more at FanDuel, DraftKings, theScore Bet and BET99, the best +4.8%. All 9 needed BET99.

**Test.** About 200 past games. Points, rebounds and assists from 24 hours before the game, the other stats from 7 hours before. A pair is
1% or more and stood 5 minutes. The second bet comes 5 minutes after the first, at the price of then, averaged over both orders. "20+" means the
lists where a sportsbook sells only the over. Paid out with the real box scores.

These are the numbers of an independent rebuild from the raw prices of 202 games. "Locked in" is what both bets pay for sure.

| Sportsbooks | Lines searched | Pairs a game | Paid out | Locked in, 5 minutes later | 10 minutes later |
| --- | --- | --- | --- | --- | --- |
| FanDuel, DraftKings, theScore Bet, BET99 | Middle lines, as in the app | 5.7 | +1.9% ± 0.3 on 1,107 | +2.1% | +1.9% |
| The same | Also "20+" | 10.9 | +2.8% ± 0.4 on 2,117 | +2.4% | +2.1% |
| FanDuel, DraftKings, theScore Bet | Middle lines, as in the app | 0.9 | +0.7% ± 1.1 on 169 | +0.9% | +0.6% |
| The same | Also "20+" | 2.8 | +3.7% ± 1.4 on 552 | +1.6% | +1.0% |

- **With BET99, "20+" bets are worth adding.** With only the other three they about break even: most of the +3.7% was luck, from lines apart
  where both bets won and from pairs whose second line was gone. If a missing second bet costs 5%, a "20+" pair placed 10 minutes apart earns
  +1.6% ± 0.1 at the four and +0.1% ± 0.2 at the three.
- With the worse order of the two bets that is +0.2% and -2.7%. So speed and order matter more than the search.
- **Which bet first,** second bet 5 minutes later, a missing one counted as -5%: BET99 second is better, +2.7 against +2.5 on 1,109 "20+" pairs
  and +2.5 against +2.2 on 642 others, as in the test of December 28. Without BET99 the over first: +1.9 against +0.9 on 428. Same games, so a hint.
- The "20+" prices look live: at the same line they equal the sportsbook's own over. No pair ever lost both bets. BET99 is the under in 73%.
- Leaving out prices far above the others removes more than half of the pairs and earns no more, so it stays a warning.
- My first count was a little too kind: it left out games without a pair, and called two groups of games halves in time that were not.
- **When they appear.** Player lines open about 20 hours before a game (30 games). Pairs stand at all hours, and those of 9 hours or more
  before last longer: 97% still paid 5 minutes later, against 80% in the last hour. So the next day's games are worth watching.
- **How often to look at night.** Every 60 minutes finds 1.7 of 2.4 pairs a game that stand 10 to 24 hours before, every 15 minutes 2.1.
- **Only the better side,** by the prices of the others, on 1,054 pairs at eight sportsbooks: +4.1% ± 3.2, against +2.4% ± 0.3 for both
  sides. Not proven better, and far riskier. Our own forecast was not tried here. The pair itself needs no forecast.
- **Lines apart, hoping both win,** at a cost of up to 2%: +0.5% ± 2.0 at the four (175), -0.6% ± 3.2 at the three (78). Dropped.
- **Winner, spread, totals and team totals,** last 7 hours of 49 games: no pairs on the main lines of the four. On extra lines a pair in 12%
  to 20% of cases. Not worth a page now.
- **Bonus bets.** With the other side at another of the four, the best at 12:40 AM kept 58% to 64% of the bonus as cash, a typical line 40%.
- **Live.** Not tested. Others found gaps between two sportsbooks of about 13 seconds (Neely, Princeton thesis, 2025), and 16 seconds on Polymarket
  (arXiv 2605.00864). Too short for two apps by hand.
- **How long they lasted on December 28,** with all prices the app saved: 203 times at the four, half gone after 5 minutes, one in nine over an hour.

**Which size of pair is worth taking?** The same 202 games, counted as the app now counts real nights: BET99 second, otherwise the over
first, the second bet 5 minutes later at the price of then, and only the first bet if the second was gone. "Lost" is how many ended below zero.

| Profit when seen | The four, with "20+" | Lost | The four, middle lines only |
| --- | --- | --- | --- |
| 1% to 1.5% | +0.8% ± 0.4 on 663 | 7% | +0.3% ± 0.4 on 415 |
| 1.5% to 2% | +1.7% ± 0.8 on 319 | 8% | +1.3% ± 0.8 on 200 |
| 2% to 3% | +2.7% ± 0.6 on 413 | 8% | +1.6% ± 0.4 on 213 |
| 3% to 4% | +3.0% ± 1.1 on 228 | 10% | +2.0% ± 0.7 on 102 |
| 4% to 6% | +5.2% ± 1.1 on 234 | 7% | +4.2% ± 0.7 on 105 |
| 6% to 10% | +9.2% ± 1.9 on 191 | 10% | +7.3% ± 1.0 on 59 |
| 10% and more | +9.9% ± 2.2 on 69 | 9% | Too few |

- **The bigger the profit when seen, the more was left,** in both halves of the time. Pairs under 1.5% left almost nothing for the trouble.
- Big pairs did not lose more often. But the feed cannot tell whether a sportsbook would have accepted them, or cancelled them as a mistake.
- By stat, assists and rebounds came up most and held well (+4.2% ± 0.5 on 530, +2.2% ± 0.5 on 548, 80% or more still paid). Combined stats
  moved more: 58% to 63% still paid for those with points.
- At the three without BET99 (169) only 47% still paid and 28% lost. It is not worth cutting that into sizes.
- The app keeps its slider at 1% and follows every size. Real nights decide whether to start at 2%.

**The first hour on real prices, December 29, 1:49 to 2:40 AM.** All nine sportsbooks, games of the evening: 102 pairs of 1% or more on 38 players and
stats, all with BET99. 95 were there at the first look, and 7 came in the next 50 minutes. Seen again about 10 minutes later: 101 still paid,
+2.8% when found and +2.8% then. This is no proof that the prices are real: at night they hardly move, and one sportsbook in every pair means
that the method stands or falls with BET99's prices in the feed. Only a look at the real app can tell.

Limits: sportsbooks may cut the stakes of accounts that win, and a Canadian tax firm says that regular betting on both sides is taxed as a
business. What each app accepts is unknown.

### A profit boost with the other side at another sportsbook (2026-12-28)

**Question.** Sportsbooks hand out boosts, such as 30% more profit on one bet. Does that cover what the two sportsbooks keep, so that
both sides together earn something whoever wins?

**Test.** 28 nights, 8,519 player lines, a 30% boost on a price of at least 1.50, the other side at another of FanDuel, DraftKings
and theScore Bet. Both prices had to be there twice, 5 minutes apart, and the worse one counts. Profit is on both bets together. The numbers are from an independent check.

| Boost at | Best pair of a normal night | Fifth best | A typical line | Worst night, best pair |
| --- | --- | --- | --- | --- |
| Any of the three, 1 hour before | +6.5% | +4.8% | +1.3% | +5.1% |
| Any of the three, 3 hours before | +6.3% | +4.8% | +1.4% | +4.5% |
| FanDuel only | +5.9% to +6.1% | +4.6% | +1.3% to +1.4% | +4.5% |
| DraftKings only | +6.1% to +6.4% | +4.7% | +1.2% to +1.3% | +4.5% |
| theScore Bet only | +5.5% to +6.3% | +3.9% to +4.1% | +1.0% | +3.4% |

- **It holds, and it is simple arithmetic**, not a forecast. With $25 on the boosted bet, the best pair locks in about $3.
- The average of the best pairs was higher (7% to 8%), but odd prices pull it up: about half of the best pairs had a price more than 10%
  above the other sportsbooks. Without those the best is +5.9%.
- **The danger is again the second bet.** Placed 5 minutes later, its price was worse in 33 of 140 pairs, and the worst pair lost 13.9%.
- A random pair loses a little, so the choice of the pair is what counts. That is what the page in the app does.
- Unknown: which boosts Raymond gets, on which bets, and with what highest stake.

**Built in version 2.32**, on the page "Both sides".

### Every kind of bet, with the rules of today (2026-12-28)

Asked by Raymond: can every kind of bet be tested, so that not only points, rebounds and assists can be picks? The forecast already learned from all
of them. What was missing is a test with rules 11 on real prices, with all lines, the extra lines and the "20+" bets. 197 games from November 28 to December 27,
six moments in the last 6 hours, the first time a bet passes, at the sportsbook that paid most at that moment. The margin is by game, and by night in the last column.

| Kind | Bets | Result | At the last price | Older half | Newer half | Margin by night |
| --- | --- | --- | --- | --- | --- | --- |
| Points, rebounds, assists, the same way, to check the test | 4,292 | +7.0% ± 1.8 | +5.7% | +3.6% ± 3.0 | +9.4% ± 2.2 | |
| **Combined stats, all four** | 6,524 | **+7.8% ± 1.9** | +6.5% | +8.4% ± 3.1 | +7.5% ± 2.4 | ± 2.3 |
| Points + rebounds | 2,075 | +8.7% ± 2.5 | +6.6% | +7.6% ± 4.3 | +9.5% ± 2.9 | |
| Points + assists | 1,639 | +6.1% ± 2.5 | +6.4% | +8.8% ± 3.7 | +4.1% ± 3.4 | |
| Rebounds + assists | 994 | +6.4% ± 3.2 | +6.3% | +6.6% ± 6.0 | +6.3% ± 3.8 | |
| Points + rebounds + assists | 1,816 | +9.2% ± 2.6 | +6.7% | +9.6% ± 4.0 | +8.9% ± 3.5 | |
| Threes | 370 | +5.3% ± 5.0 | +5.1% | -1.9% ± 9.0 | +8.6% ± 5.9 | |
| Steals | 224 | +13.8% ± 7.0 | +5.9% | +16.4% ± 15.5 | +13.0% ± 7.8 | |
| Blocks | 146 | +12.2% ± 8.0 | +5.9% | +16.7% ± 18.1 | +11.0% ± 9.0 | |
| Turnovers | 0 | | | | | Only BET99 has them, so nobody confirms the price |

Bets of the same kinds picked blindly lost 3% to 5%.

**What speaks for combined stats:** placed 3 minutes later, at the price of that moment, they still made +7.2% ± 1.9. One bet for each player and night made +6.1% ± 2.5. They won
54.5% of the time, exactly as often as we said. An independent check of the code found no use of later information, and its own version for points + rebounds + assists gave +9.7% ± 2.7.

**What speaks against:**

- An older test gave +0.6% ± 2.1 for middle lines, with the 2% rule. Repeating it at the moments used here gave +5.5%, so part of the gap may be luck.
- At six other moments the result was +6.2% ± 2.0. Middle lines fell to +2.4% ± 2.7 there.
- It is uneven: BetRivers +21.8% and Hard Rock +9.4%, but DraftKings +4.5% and BET99 +1.4% ± 3.9. The four apps with known Ontario prices together made +5.1% ± 2.7, by night.
- These are the same games on which the rules were made. The injury, minutes and 12 point rules and our own 20% are not in the test.
- Steals and blocks had -0.9% and -8.7% in the test before this one. So their high numbers here say nothing yet.

**Decision:** no new picks yet. Combined stats come first at the review of December 31, with the results of the new nights, on which the app already follows them. The prices of
steals + blocks, double-doubles and triple-doubles of all 208 games are saved too, before the 30 days run out.

### The first full night of rules 11 (2026-12-28)

Four games: Pelicans at Raptors, Cavaliers at Celtics, Warriors at Suns, Timberwolves at Nuggets.

| What | Result |
| --- | --- |
| Our own forecast, over or under | 474 of 808 right, 59%. It expected 61% |
| Closer to the truth than the sportsbooks' chance? | A little, 0.6 hundredths. One night of four games proves nothing. Both nights together: 0.9 ± 0.6 behind |
| Picks in the record of the app | 39 of 79 won, 43 expected. $10 on each lost $46 |
| Every line that was a pick at any time under rules 10 and 11 | 131 bets, -4.7% ± 10.3 |
| Every sportsbook's version of the picks of rules 11 | 134 bets, 73 won, +6.3% ± 10.5 |
| Combined stats, followed but not picked, their first real night | 142 bets, 63 won, -9.8% ± 16.7 |
| Threes, steals, blocks | 17, 3 and 4 bets. Too few to say anything |

**Why the 79 lost.** Rebounds 19 of 29 (+$74), assists 7 of 18 (-$46), points 13 of 32 (-$74). BetMGM 1 of 10 (-$83), though its picks returned
+6.1% ± 2.6 on past games. Luck alone moves such a night by about $87, and if every chance were right, 31% of such nights would lose. That the
sign changes with the way of counting, see above, says the same. What may be more than luck: over both days 191 wins were expected from 329
picks and 178 came. On past prices, last 6 hours, 4% or more: rebounds +7.6% ± 2.1 (1,364), points +1.6% ± 1.8 (1,681), assists -0.3% ± 2.7 (964).
Those games helped to make the rules.

**Exam on ten games no rule has seen** (December 27's last six and these four), with past prices: rules 10 -5.0% ± 6.3 on 279 bets, rules 9
-0.5% ± 5.2 on 551. Rules 10 minus rules 9 is -4.5 ± 3.7 on them, and +0.9 ± 2.0 together with the 191 older games. The bets did beat the last
price by 5.5% ± 0.5, but the results have not followed.

**Does the app judge like the test?** Yes. On 131 saved picks of rules 11 the typical difference was 1.6 points, 8 differed by more than 5.

### The three nights the app missed, with their real past prices (2027-01-01)

The PC was off from 4:21 AM on December 29, so the app saved no picks for December 29, 30 and 31. Their 24 games were replayed with PropLine's price history and
the real results. All rules were fixed before. What a replay leaves out: our own 20%, the injury and minutes rules. It also takes the best sportsbook at the first moment a bet passes.

| Way of picking | 24 games | 34 games no rule had seen, with December 27 and 28 |
| --- | --- | --- |
| **Rules 11, as in the app** | 531 bets, 298 won, 293 expected, **+10.1% ± 4.3** | 782 bets, 422 won, 431 expected, **+5.7% ± 4.0** |
| Rebounds first: 4%, 6%, 8% | 330 bets, +7.5% ± 6.2 | -0.2 ± 3.3 compared with today's rules |
| Our chances lowered by 1.5 points | 218 bets, +6.2% ± 6.0 | -5.6 ± 4.5 compared with today's rules |
| Combined stats, 4%, followed only | 657 bets, -5.3% ± 3.8 | |

- **The picks held up.** Against the last price they were worth +5.9% ± 0.4 (rules 10, 591 bets), as on past games. +5.7% ± 4.0 is 1.4 margins above zero, so still no proof.
- **Both ideas failed.** Rebounds first gained +2.4 ± 1.1 on the old games and nothing on the new ones. Assists, which it cut, were the best of the three here
  (+15.6% ± 11.4 on 88). Lower chances made it worse: on the 34 games 54.0% won where 55.1% was expected, so the app is hardly too sure.
- **Rules 10 minus rules 9:** +2.2 ± 3.5 on the 24 games, +2.7 ± 1.9 with the 191 older ones. By the rule fixed on December 29, rules 11 stay.
- **Combined stats** do not become picks. Their past +7.8% did not come back.
- **By sportsbook, 34 games, looked at afterwards, so only a hint:** FanDuel, DraftKings and theScore Bet +13.0% ± 6.0 on 215, BET99 -9.2% ± 6.3 on 281.
  On the 191 older games it pointed the same way: +7.7% ± 2.9 on 1,180 and +1.7% ± 3.0 on 1,047. Followed on, no rule.

**Both sides on the same 24 games.** Points, rebounds and assists, middle lines, seen twice, the second bet 5 minutes later:

| Sportsbooks | Pairs | Seen | Paid out |
| --- | --- | --- | --- |
| FanDuel, DraftKings, theScore Bet, BET99 | 137, of which 135 with BET99 | 2.0% | **+2.1% ± 0.4**, 2% of them lost a little |
| The same, pairs of 2% or more | 82 | 2.8% | +2.5% ± 0.2 |
| Without BET99 | 3 | 3.5% | Too few to say |

This is what the older games said (+1.9% ± 0.3). It rests on BET99's prices in the feed being the ones in its app, and on it accepting the bets.

**Two older questions, asked again on the 34 unseen games:**

| Question | Old games | The 34 new games |
| --- | --- | --- |
| Exchanges with 80% of the say, or a plain average? | Exchanges | Exchanges +5.7% ± 4.0 on 782, plain average -0.7% ± 3.5 on 660. A difference of 6.4 ± 3.2 |
| Top 5 of a game by return, against all picks (one for each player and stat) | +0.2 ± 3.0 | -5.8 ± 8.0 |
| The same by chance | +3.8 ± 2.7 | -9.4 ± 6.0 |
| The same by return for the risk | +5.0 ± 2.8 | -6.6 ± 6.6 |
| The same by number of sources | -0.3 ± 2.6 | -11.2 ± 5.5 |
| The same, lowest return first | -2.0 ± 2.8 | +6.0 ± 5.0 |
| Picks that promise 15% and more | +14.7% ± 9.0 on 188 | -22.4% ± 12.6 on 34 |
| Rebound overs against what the last prices say | -0.9 points ± 1.0 on 2,475 | -4.2 points ± 1.8 on 448 |

- **Giving exchanges the most say looked better** by two margins. One night later that was gone, see below. It stays, but these games do not prove it.
- **No order wins on both,** so the order of the list stays too. The top of the list has not been better than the rest, and a promise of 15% or more is no reason to trust a bet more.
- **Rebound overs** won too seldom again. The size differs a lot between the two groups, so it is followed on, not used.

Programs: `ideas.py`, `pairs.py`, `his.py`, `order.py`, `say.py` and `lean.py`, kept with the exam in the project files.

### January 1 took most of it back (2027-01-02)

The app was closed again, so its 6 games were replayed the same way, with the same rules.

| Way of picking | January 1, 6 games | All 40 games no rule had seen |
| --- | --- | --- |
| **Rules 11, as in the app** | 160 bets, 68 won, 88 expected, **-18.2% ± 5.4** | 942 bets, 490 won, 519 expected, **+1.6% ± 3.9** |
| Rules 9: from 2%, also above 70% | 338 bets, -1.6% ± 5.0 | 1,998 bets, +3.8% ± 2.3 |
| Rules 11 minus rules 9 | -16.7 ± 1.7 | -2.1 ± 2.3. With the 191 older games +0.4 ± 1.6 |
| Exchanges 80% minus plain average | | +2.7 ± 3.3. It was 6.4 ± 3.2 a night earlier |
| Rebounds first, compared with today's rules | | +0.3 ± 3.0 |
| Chances lowered by 1.5 points, the same | | -4.0 ± 4.1 |
| Both sides at the four, points, rebounds, assists | 33 pairs, +2.2% ± 0.1, all with BET99 | 225 pairs, **+2.2% ± 0.2** |

- **The picks are about even on 40 games.** One night moved the result from +5.7% to +1.6%. Neither number proves anything. A margin measured on 6 games is itself far too small to trust.
- **Rules 11 or 9 is open again.** The rule fixed on December 29 asks for more than zero on all games together. +0.4 ± 1.6 still is, but only just.
- **The app may be a little too sure after all:** it won 3.1 points ± 1.9 less often than it said, 1.6 margins. Lowering all chances did not help, so that is not the cure.
- **The last price still agrees with the picks:** +5.5% ± 0.7 on January 1 (rules 10). It did on every night, also on the lost ones.
- The hint about sportsbooks turned on the same night: FanDuel, DraftKings and theScore Bet lost 46% on 44 bets, and stand at +3.0% ± 7.7. So it was luck. BET99 stands at -7.7% ± 6.0.

**Threes, steals and blocks on the same 40 games,** counted as before, last 6 hours, still there 5 minutes later:

| Kind | From 2% | From 4% | From 2% on the 191 older games |
| --- | --- | --- | --- |
| Threes | +1.0% ± 4.3 (321) | -2.8% ± 6.8 (167) | +2.8% ± 2.1 (1,328) |
| Steals | -2.3% ± 4.8 (228) | -3.4% ± 6.3 (153) | +4.8% ± 3.2 (836) |
| Blocks | -7.2% ± 6.2 (161) | -9.3% ± 7.5 (131) | -2.2% ± 3.4 (589) |

None of them earns a place among the picks. They are followed on. Programs: `single.py`, `singles.py`.

## How sportsbooks do it (2026-12-28)

Their models are not public. What suppliers and interviews say:

- [Huddle](https://huddle.tech/wp-content/uploads/2024/03/NBA-Player-Proposition-Micro-Markets-From-Creation-to-Resulting.pdf),
  a supplier, forecasts every player and plays each game more than 100,000 times. Traders follow injuries and rotations.
- FanDuel sets its own player lines. DraftKings, Caesars and BetMGM are said to share a source.
- Player bets lean more on models and less on traders than game lines, and the trade itself calls them more fragile.

**What we take from it.** Their method is much like ours. Their lead is faster news about who plays and how long, which
fits what we measured in "Where the sportsbooks beat us".

## Updating right after the last game (2026-12-28)

3,634 player games on 42 past days, each forecast three times. Only shot locations and plus-minus of the last night
were missing from the early stats.

| Forecast made with | Compared with the full stats of the morning |
| --- | --- |
| The early stats, minutes after the last game | 0.000% ± 0.002 |
| Nothing of the last night | -0.05% ± 0.03 |
| Nothing of the last night, for players who played in it | -0.39% ± 0.27 |

**Built in version 2.13.** Nothing is lost by not waiting until 7:30 AM. The gain is mostly speed: picks for the next
day are there at about 1 AM.

## What other projects do

Checked on 2026-12-27, starting from the "sports-betting" topic on GitHub. The code was read,
never run. Ideas were only kept if they made our own unseen forecasts better.

| Project | What it does | What we took |
| --- | --- | --- |
| kyleskom/NBA-Machine-Learning-Sports-Betting | XGBoost on team stats, game lines only | Nothing new. We already model games, and no blend beat the real spread |
| NBA-Betting/NBA_AI | Deep learning and a mix of models for game results | The mix of different models. Its own notes say no model beats the closing line |
| DevanshDaxini/Sports-EV-Bot | XGBoost and LightGBM for each stat, last 5, 10 and 20 games | Combined stats such as points + rebounds + assists. Some of its inputs leak the result |
| aurelpow | LightGBM on stats per 36 minutes and per possession | Tested per-possession stats. They did not help |
| SidSub1041 | Grades every prop it sees and keeps past prices | Its lesson: almost no usual signal beats the price. We used its price record for a private test only, because it has no licence |
| dilligak2362 | A model for minutes first | We already do this. Theirs uses minutes from the game itself, which is a leak |
| klane/databall, georgedouzas/sports-betting, martineastwood/penaltyblog | Testing in time order, odds maths | Confirmed our way of testing and removing the sportsbook's margin |
| parlayparlor | Parlay builder | Nothing. It treats legs from one game as unrelated |

Checked on 2026-12-28, projects and papers that compare themselves with real prices:

| Source | What it found | What it means for us |
| --- | --- | --- |
| [ashur-ad/nba-props-model](https://github.com/ashur-ad/nba-props-model) | 120,500 lines at 9 books. The last price beats its model clearly (Brier score 0.247 against 0.256), and the model deserves a weight of 7% next to it | Our best weight at the last price was 36% ± 11, but nothing for assists. That is more than these projects report for theirs, on other lines and dates. We are still not ahead of the last price |
| [Syrreall/nba-model](https://github.com/Syrreall/nba-model) | The model adds nothing to the last price of game winners. Betting its edges lost 0.6% | Game lines stay out of the picks |
| [justintosu/linelab](https://github.com/justintosu/linelab) | Teammates take 20% of an absent player's minutes, which made minutes 2% better | We already learn this from the data |
| [chmoses98/nba-edge-finder](https://github.com/chmoses98/nba-edge-finder/pull/4) | An apparent edge was moved lines of one bet, counted as many | We count each player once a night |
| [Prices of tennis matches](https://arxiv.org/pdf/2612.08019) | Most disagreement with the market was the model's own error. The first prices were the weakest | Look for our error first, and bet early |
| [Who fills the gap](https://arxiv.org/html/2611.34688v1) | 2,441 absences: minutes go to teammates with a similar role, 1.1 extra minutes for a full match. It did not improve forecasts there | A cheap factor to try once |
| [TabPFN-3.5](https://arxiv.org/html/2609.17895v2) | Best on many tables, but its licence forbids real use and it was tested on a large graphics card | Not possible here |

### What became better

1. Three differently built sets of trees, averaged with a simple model, instead of one.
2. The player's share of the team's shots, rebounds and assists while the available teammates
   are on the floor.
3. The middle result of recent games next to the average, which one huge night cannot move.
4. Combined stats, moved lines and "20 or more" bets, which most players bet on.
5. Expected returns cut to the share that held up against real prices.

### What we tested and left out

Stats per possession, competitive minutes only, game-strength factors, bigger or smaller trees
alone, and four other shapes for the spread of results. None helped on unseen games.

### Places to look next

Use the `research-scout` agent. Good questions are: a free source of past prices with a clear
licence, a permitted source for tonight's referees, and better minutes forecasts.
