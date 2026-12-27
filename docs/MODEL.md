# The prediction model

Version 3.1, written 2026-12-27. Test results are in `EXPERIMENTS.md`, and what we took from
other projects is in `RESEARCH.md`.

## In short

For every player who may play tonight, the model works out the expected minutes, points,
rebounds, assists and threes. It turns those into a chance for any line. It learns from
basketball only and never sees a sportsbook's price. The price is used afterwards, to work out
what a bet pays.

## How a chance is made

1. **History.** Five and a half seasons of box scores, every shot and the schedule.
   Recent games count more. How quickly old games fade was measured, not guessed.
2. **Factors.** 162 numbers for each player and game, using only what was known before it.
3. **Expected minutes.** First, because everything else depends on them.
4. **Expected stats.** The player's usual rate over his usual minutes, then corrected by the
   model for tonight's circumstances.
5. **Spread of results.** How far such players land from their average, including foul trouble
   and blowouts. This turns "24.1 points expected" into "58% to go over 21.5".
6. **Combined stats.** Points + rebounds and the like add up the expected values and have
   their own spread, because the parts rise and fall together.
7. **Cautious chance.** Eight smaller models each learn from a random half of the games. The
   more they disagree, the lower the cautious chance, and the fewer points the bet scores.

| Group of factors | Examples |
| --- | --- |
| Recent form | Minutes and rates at several speeds, the middle result of recent games |
| Role | Starts, share of the team's shots, rebounds and assists, where shots come from |
| Teammates out | Minutes, shots and rebounds that are free tonight, and who shares the floor |
| Opponents out | The same for the other team |
| Opponent's defence | What it allows by shot type and by position, and its shot blockers |
| Past games against this opponent | Pulled towards average, because there are few of them |
| Pace and shooting | Possessions, and missed shots that can be rebounded |
| Rest and workload | Days off, minutes in 4, 7 and 14 days, travel, time zones, altitude |
| Game balance | How strong each team is and how likely a blowout is |
| Home, tip time and stage of season | Home court, national TV, playoffs |

## Architecture

- **Player model.** For minutes and each stat, three differently built sets of decision trees
  (LightGBM) vote, and a straight-line model has a 30% say. Different models make different
  mistakes, so the average is better than the best one.
- **Game model.** Two smaller models give the winning margin and the total points.
- **Links between bets.** Measured links, such as a player's points and threes, are used for
  parlays within one game. Without them a same-game parlay is judged far too low or too high.

The settings are a small "recipe" file, so the nightly training can change them without
touching any code.

## How it is trained

- **Every day:** the model learns again as soon as last night's box scores are published. It
  takes about two minutes.
- **Every night, 2 to 7 AM:** the app changes the recipe at random and tests each version on
  games that version never saw. A version replaces the one in use only if it wins twice:
  - on four stretches of the last two full seasons, by at least three times the margin that
    luck could explain;
  - then on the latest 45 days of this season, which played no part in choosing it.
- **If the app is restarted during the night,** training goes on where it stopped.
- **First result:** a 25-minute trial tested 13 versions. One won twice and is in use as 3.1. Its
  mistakes are 0.05% smaller, which is real but tiny.
- **What this cannot do:** most nights nothing will win, and that is correct. Accepting small
  lucky wins would make the model worse. More games help more than more hours do.

## Does it work?

Final test of version 3.0 on 2025-26, which was not used to build it. "Better" means smaller mistakes than the
better of two simple averages.

| Stat | Version 2 | Version 3 |
| --- | --- | --- |
| Points | 5.7% | 5.8% |
| Rebounds | 4.5% | 4.6% |
| Assists | 5.5% | 5.6% |
| Threes | 3.0% | 3.0% |
| Points + rebounds + assists | | 6.7% |
| Points + assists | | 6.5% |
| Points + rebounds | | 6.1% |
| Rebounds + assists | | 6.0% |

Added in app version 2.2, tested the same way: turnovers 4.3%, steals 2.3%, blocks 1.9%, steals +
blocks 2.4%, double-doubles 5.9%, triple-doubles 5.5%, team points 4.3% to 4.6%.

When it said 55%, it happened 55% of the time. The largest gap in any band was 0.9 points over
388,044 chances (2.3 points in version 2).

### Against real sportsbook prices

6,669 player lines from 33 days (Nov 12 to Dec 25, 2026), predicted without those games.

| | Opening prices | Closing prices |
| --- | --- | --- |
| Whose chances were more accurate? | Even | Sportsbooks, slightly |
| How much of our disagreement was right | 52% ± 9 | 36% ± 10 |
| Is a mix of both better than the sportsbooks alone? | Yes, clearly | Yes, slightly |

So the model knows something the prices do not, but less than it believes. That is why the app
shows two returns:

- **Our estimate** uses our own chance. The score and ranking of a bet come from it.
- **Realistic return** keeps only 39% of our disagreement with the sportsbooks. It holds weak
  bets back and sets the stake. It never changes our chance.

| Bets that passed both, by sportsbook | Bets | Return at closing prices |
| --- | --- | --- |
| BetRivers | 766 | +6.5% ± 3.4 |
| FanDuel | 820 | +5.8% ± 3.4 |
| Caesars | 492 | +5.2% ± 4.7 |
| DraftKings | 910 | +4.6% ± 3.0 |
| BetMGM | 751 | +4.1% ± 3.6 |
| BetOnline | 609 | +2.9% ± 4.3 |
| Fanatics | 229 | -0.3% ± 6.6 |

These are mostly the same bets at different books, so they are not seven separate proofs.
Together they returned +4.7% ± 2.5 at closing prices and +2.5% ± 2.0 at opening prices. That is
promising and **not proof of profit**. Real proof needs at least 300 picks logged live.

### Should each sportsbook have its own model?

No. We tested it on weeks left out of the tuning. A setting for each sportsbook did no better
than one shared setting (+3.6% against +4.7% closing, +2.4% against +2.5% opening). A player's
chance of scoring 25 does not depend on the app you bet in. What differs is the price, so each
bet is rated again at each sportsbook's own price.

## Known weak spots

- **Game lines** (winner, spread, total) do not beat sportsbooks. They are rated, never
  recommended.
- **Assists** are where sportsbooks were clearly better at closing.
- **Late news.** If a player is ruled out minutes before tip-off, prices react first.
- **Steals and blocks** are mostly luck in a single game. The model beats simple averages by about
  2%, against 6% for points.
- **After a long absence** (17 days or more) players did worse than forecast, so bets on their
  first game back are held.
- **Not modelled:** who guards whom, zone defence, set plays, rumours, quarters, first basket. The
  first two were tested as far as free data allows and did not help (`docs/EXPERIMENTS.md`).
- **Real prices cover 33 days** and only points, rebounds and assists. Threes, combined stats,
  steals, blocks, double-doubles and moved lines have not been tested against real prices yet.
