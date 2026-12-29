# The model and the rating rules

Model 9 and rules 11, as in version 2.42, checked 2026-12-29. Test results are in `EXPERIMENTS.md`.

## In short

For every player who may play tonight, the model works out the expected minutes, points,
rebounds, assists, threes, steals, blocks and turnovers. It turns those into a chance for any line. It learns from
basketball only and never sees a sportsbook's price. Afterwards the prices of other sportsbooks and our forecast
together decide which bets are picks.

## How a chance is made

1. **History.** Five and a half seasons of box scores, every shot and the schedule.
   Recent games count more. How quickly old games fade was measured, not guessed.
2. **Factors.** 166 numbers for each player and game, using only what was known before it.
3. **Expected minutes.** First, because everything else depends on them.
4. **Expected stats.** The player's usual rate over the minutes expected tonight, then corrected
   by the model for tonight's circumstances.
5. **Spread of results.** How far such players land from their average, including foul trouble
   and blowouts. This turns "24.1 points expected" into "58% to go over 21.5". Two shapes are mixed: one that
   leans to low numbers, as counts of rare things do, and an even bell. Points, and sums with points in them, take
   40% of the bell. The other stats take none.
6. **Combined stats.** Points + rebounds and the like add up the expected values and have
   their own spread, because the parts rise and fall together.
7. **Cautious chance.** Eight smaller models each learn from a random half of the games. The
   more they disagree, the lower the cautious chance. It is saved, but no longer decides anything.

| Group of factors | Examples |
| --- | --- |
| Recent form | Minutes and rates at several speeds, the middle result of recent games |
| Role | Starts, share of the team's shots, rebounds and assists, where shots come from |
| Teammates out | Minutes, shots and rebounds that are free tonight, and who shares the floor |
| Opponents out | The same for the other team |
| Who will guard him | Whether tonight's likely defenders allow fewer threes than usual. Used for threes only |
| Recent deflections | How many passes he got a hand on lately. Used for steals only |
| Opponent's defence | What it allows by shot type and by position, and its shot blockers |
| Past games against this opponent | Pulled towards average, because there are few of them |
| Pace and shooting | Possessions, missed shots that can be rebounded, and how often tonight's teammates score from a pass |
| Rest and workload | Days off, minutes in 4, 7 and 14 days, travel, time zones, altitude |
| Game balance | How strong each team is and how likely a blowout is |
| Home, tip time and stage of season | Home court, national TV, playoffs |

## Who starts

Teams name their starting five about half an hour before the game. Until then the app works with chances.

- **Our estimate.** A small model gives each player's chance to start, from his recent starts and minutes, his
  position, and who is missing.
- **The price feed's expected five** has the same say as our estimate, when it lists one.
- **Both outcomes count.** The forecast is made twice, as a starter and from the bench, and weighed by that chance.
- **Deep reserves are left out** when they were not in uniform for any of the team's last three games. Anyone who
  usually plays 10 minutes or more stays, because he may be back.
- **Once the five is confirmed**, only the real role counts. Until then the bet shows the chance to start.

## Architecture

- **Player model.** For minutes and each stat, four differently built sets of decision trees
  (LightGBM) vote, and a straight-line model has a 30% say. Different models make different
  mistakes, so the average is better than the best one.
- **Neural network.** Four small networks forecast minutes and the four main stats together. Their
  average has a 25% say next to the player model. They look at the same factors in another way.
- **Game model.** Two smaller models give the winning margin and the total points. The total also
  follows league-wide surprises: whether recent games had more points than those teams should score.
- **Small stats.** Steals, blocks and turnovers have their own four sets of trees, and the
  straight-line model has a 50% say. They are mostly luck in one game, so older seasons count more.
- **Three corrections.** Threes are moved by who will probably guard the player. Steals move 30% of
  the way toward what the player's recent deflections usually bring. Players who were
  listed as questionable since the evening before get half a minute less, even if cleared.
- **Links between bets.** Measured links, such as a player's points and threes, are used for
  parlays within one game. Without them a same-game parlay is judged far too low or too high.

The settings are a small "recipe" file, so the nightly training can change them without
touching any code.

## While a game is on

`model/live.py` updates the prediction made before the game. It uses the score, the clock, and
after each quarter the players' minutes, numbers and fouls.

- **Score.** The points so far count in full. The rest of the game goes about as we expected
  before it, and big leads shrink a little on average.
- **Players.** A hot start says almost nothing about the rest of a game, so what is still to come
  is our usual expectation for the minutes left. Those minutes fall with foul trouble, and for
  starters in a blowout.

It is not used for picks. The tests are in `EXPERIMENTS.md`.

## How it is trained

- **Every night:** the model learns again minutes after the last game, and once more in the morning when the
  full box scores are published. It takes about five minutes.
- **Search for better settings, only on request:** the app changes the recipe at random and tests each version on
  games that version never saw. It ran every night until December 28, 2026, but over 500 versions gained about
  0.05%. "Train now" on the Model screen runs it for an hour. Three searches run side by side, and none can change what
  another one tests: points, rebounds, assists and threes; steals, blocks and turnovers; and
  team totals, winners and spreads. A version replaces the one in use only if it wins twice:
  - on four stretches of the last two full seasons, by at least three times the margin that
    luck could explain;
  - then on the latest 45 days of this season, which played no part in choosing it.
- **Team totals have a stricter second test.** There are few games, so luck wins more often.
  They must also hold up on the 2023-24 season, by three times the margin again.
- **If the app is restarted during a search,** it goes on where it stopped.
- **What this cannot do:** most searches find nothing, and that is correct. Accepting small
  lucky wins would make the model worse. More games help more than more hours do.

## Does it work?

| Question | Answer |
| --- | --- |
| Better than simple averages? | Yes, by 5.9% for points, 4.6% for rebounds, 5.6% for assists and 3.1% for threes on 2025-26 |
| Are its chances honest? | Yes. When it says 55%, it happens about 55% of the time. The largest gap is 1.0 point |
| Better than sportsbooks? | Not yet. Even with their opening prices when we already know who plays, and slightly worse than their closing prices |
| Does it make money? | **Not proven.** On 191 past games this way of choosing returned about +4% ± 1.2, on ten games no rule had seen it lost 5.0% ± 6.3. The two real nights are in `EXPERIMENTS.md`, "Real nights" |

It knows something the prices do not, but less than it believes. So a pick is not chosen from our forecast alone.
The average of the other sportsbooks counts for 80% and ours for 20%. On past prices the two together did
better than either alone, and last prices moved about 16% of the way towards our number.

There is one model for all sportsbooks. A player's chance of scoring 25 does not depend on the
app you bet in, and settings for each sportsbook did no better on unseen weeks. What differs is
the price, so each bet is rated again at each sportsbook's own price.

## Rating rules

Rules 11, used by `src/nba_picks/rating`. Raymond chose on December 28, 2026, that prices of other sportsbooks may help to
choose picks. Our forecast still never sees a price.

1. **Judge.** The model gives its own chance without seeing any price. The app calls it our forecast.
2. **Ask the others.** Every other sportsbook with a line up to 2 away gives its chance, without its margin. A
   different line is moved to ours: how far apart we are at 24.5 is taken over at 25.5. The sportsbook you bet at never judges its own price.
   **In the last six hours before a game, when we pick, the betting exchanges Novig, ProphetX and Kalshi together count for 80% of this step**, if at
   least two of them have a price. There people bet against each other, and the results sided with them. This is for single
   stats only. For combined stats and earlier in the day every sportsbook and exchange counts the same. Polymarket does not count.
   A price says something only when both sides of the bet are there and do not cost far too much together: less than 1.09 at an exchange and 1.25
   at a sportsbook, for a bet that pays 1. Above that, one side is a leftover that nobody trades. See "Leftover prices at exchanges" in `EXPERIMENTS.md`.
3. **Mix.** 80% what the others say, 20% ours. This is the chance on the card, which the app calls our chance.
4. **Price.** That chance and the payout give the realistic return.

| Rule | Requirement |
| --- | --- |
| Realistic return | At least +4%, parlays +5%. On past prices those did about 4 points better than bets of 2% to 4% |
| Time | The game starts within 6 hours. On past prices, bets chosen earlier lost a little, whoever judged them |
| Kind of bet | Points, rebounds and assists. Other stats and game lines are rated and followed, not picked |
| Others | At least two other sportsbooks with a line close by, seen at about the same time |
| Price | Under 5 minutes old |
| Chance of winning | 40% to 70%, parlays at least 25%. A good price on a more likely bet was mostly a trap |
| Player | Not questionable, doubtful or out; 15+ games; 15+ projected minutes; not the first game after 17 or more days out |
| Missed news | Our forecast is within 12 percentage points of the other sources |
| Different game | Within 20 percentage points of the market on who wins the game, or held until the lineups are known |
| Price mistake | Pays at most 25% more than the other sportsbooks think fair. Not for prices you type, which may be a boost |
| Fresh stats | Last night's games are included |
| Allowed bet | Not one the NBA told sportsbooks to drop in October 2026 |

| Score part | Points | Full marks | Zero |
| --- | --- | --- | --- |
| Realistic return | 70 | +10% | -2% |
| Chance of winning | 30 | 70% | 35% |

Grades: A 70+, B 55-69, C 35-54. Until rules 9 a return of +6% already gave full marks. Then the order of the best
picks came from their chance alone, and the first five of a night did no better than five picked at random. See "Do the best picks stand first?" in `EXPERIMENTS.md`. Parlays have at most three legs. The
app only suggests parlays with one leg per game. Your own parlay can use one game: legs are
combined with measured links and rated at the whole price your app shows. Stakes are a quarter
of Kelly on the realistic chance, at most 1% of the bankroll.

**Which rules are proven?** Only the realistic return, and only against the last price. Profit is not proven. The other rules
are careful habits, and with today's rules that is still so. Rules that asked for basketball reasons, a careful chance or a return by our chance alone did
not help, so they are gone. The numbers are in `EXPERIMENTS.md`, "The race of prototypes" and "Is each pass rule
right?".

The app follows two more groups every night, and Results shows them: bets that a single rule held back, and what
the old way to pick (rules 6, in `rating/before.py`) would have chosen. The rules stay locked while picks are tracked, so the
record means something.

## Both sides at two sportsbooks

`rating/both.py` looks for an over at one sportsbook and an under at another that together pay more than they cost. It needs no
forecast and changes no pick, so there is nothing to train: the profit is arithmetic. The rules:

- Player stats only, on today's games and the next day's, which have no forecast yet.
- Prices seen within 10 minutes, or 15 when the game is more than 6 hours away.
- Main lines. With BET99 on one side also overs that a sportsbook sells without an under, such as "20 or more". Between the others
  those only broke even.
- The stakes are split so that either result pays back the same.
- With a bonus bet, one side is that bet, which pays only what it wins. The other side is real money, just enough that both endings
  leave the same. Winners of games and all "20 or more" lists count there too.

`tracking/pairs.py` follows it on real nights. It saves each pair from 1% to 15% when first seen, at least 10 minutes before the game,
and reads both prices again at the first look 5 to 30 minutes later. After the game the first bet counts at the price of the first look, the
second at the price of the second look, or not at all if it was gone. BET99 is second, otherwise the under. Of each player and stat only
the first pair between a person's sportsbooks counts. Pairs that were not looked at again do not count. How it did is in `EXPERIMENTS.md`.

## Known weak spots

- **Game lines** (winner, spread, total) do not beat sportsbooks. They are rated, never
  recommended.
- **Assists** are where sportsbooks were clearly better at closing.
- **Late news.** If a player is ruled out minutes before tip-off, prices react first.
- **Steals and blocks** are mostly luck in a single game. The model beats simple averages by about
  2%, against 6% for points.
- **After a long absence** (17 days or more) players did worse than forecast, so bets on their
  first game back are held.
- **Who guards whom** is a guess before the game. It picks the main defender right 4 times in 10.
- **Not modelled:** zone defence (about 2.5% of possessions), set plays, rumours, quarters, first basket.
- **Tested on past prices, without enough proof:** threes, steals, blocks and first-quarter bets. Turnovers, double-doubles
  and team totals have not been tested against real prices yet.
