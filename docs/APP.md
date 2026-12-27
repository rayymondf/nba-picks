# The app and how to use it

Version 2.2, written 2026-12-27.

## Start it

Double-click `Start NBA Picks.bat` in `D:\sports-betting` and keep the black window open. The
app opens at http://127.0.0.1:8321. Leave it running overnight if you can: that is when it
grades yesterday's bets and trains. To use it on your phone, open Settings and scan the code
while both are on the same Wi-Fi.

## The five screens

| Screen | What it is for |
| --- | --- |
| **Today** | The day's best bets and parlays at the sportsbook you choose |
| **Games** | Every game and player, with our expected stats |
| **My bet** | Build your own bet or parlay and see it rated at each of your sportsbooks |
| **Results** | How our forecasts and picks compare with what really happened |
| **Model** | How fresh everything is, what runs next, and how the nightly training went |

### Today

1. Pick a sportsbook at the top.
2. Read the cards from the top down. The best bets that pass every rule come first.
3. Move the sliders for the least return or chance you accept, or filter by bet type.
4. Open a card for the reasons, the last ten games, the score and any broken rules.
5. Drag the line slider to see our chance at any other line.

If no bet passes, the app says so and shows the closest ones with what is wrong. A day without
a pick is a normal day. Do not force one.

### My bet

Search for a player, choose the stat and the line, and press Rate. Add more bets to make a
parlay. Where the feed has no price, as with bet365, type the price your app shows. For a
parlay from one game, always type the price of the whole parlay.

### Results

Each morning the app compares every forecast it made with the box score: how often it was right,
how far off it was, and whether we or the sportsbooks were closer. Good and bad nights are both
shown. The record of recommended picks says "too early" until there are enough of them.

## How to read a card

| On the card | Meaning |
| --- | --- |
| Our chance | How often we expect this bet to win, from basketball only |
| Needs to win | How often it must win for the price to break even |
| Realistic return | Average profit per dollar, keeping only the part of our edge that held up in the past |
| Score and grade | 0 to 100. A is 70 or more, B is 55, C is 40. Lower is not recommended |
| Sportsbooks' chance | What the prices say. For reference only |
| Stake | A quarter of the Kelly formula, at most 1% of your bankroll |
| Price age | How old the price is. Always check it in your app before betting |

## What makes a bet recommended

The full list is in `docs/RULES.md`. In short: at least a 3% return, a realistic return above
zero, at least a 40% chance, two factors in favour and none strongly against, a fresh price that
a second sportsbook confirms, and a player who is healthy and plays enough.

## Sportsbooks

| Sportsbook | Game lines | Player bets | Price is for Ontario? |
| --- | --- | --- | --- |
| FanDuel | Yes | Yes | Yes |
| theScore Bet | Yes | Yes | Yes |
| DraftKings, BetRivers, BET99 | Yes | Yes | Not stated by the feed |
| Hard Rock Bet, Bally Bet, TonyBet | Yes | Yes | Not stated by the feed |
| BetMGM | Yes | Not in the feed | No, New Jersey |
| bet365 | Type it in | Type it in | Yes, you type it |

Not available from any free source we may use: Caesars, Betway, Sports Interaction, Betano,
PointsBet, NorthStar Bets and PROLINE+. You can still judge a bet for them in My bet by typing
their price under bet365.

Bet types covered: points, rebounds, assists, threes, the four combinations of points, rebounds
and assists, steals, blocks, steals + blocks, turnovers, double-doubles, triple-doubles, moved
lines, "20 or more" bets, winner, spread, total and team totals.

Not every sportsbook has the newer ones in the free feed. On 2026-12-27:

| Bet | Sportsbooks with prices |
| --- | --- |
| Steals, blocks | DraftKings, BET99, Hard Rock Bet |
| Turnovers | BET99 only, so no second price confirms it and it is never recommended |
| Double-double | FanDuel, theScore Bet, DraftKings, BetMGM, BetRivers, Hard Rock Bet, Bally Bet |
| Team totals | Most. Rated but not recommended, like every game line |

Not covered: quarters and halves (the feed has no quarter prices), first basket, player against
player, and races to a number of points. The last three are mostly long shots at poor prices.

## What it will not do

It never places a bet, never logs in to a sportsbook and never sends your data anywhere. It does
not promise a profit. Bet only what you can afford to lose. In Ontario, ConnexOntario offers
free help at 1-866-531-2600.
