# NBA Picks

Rates NBA player bets and parlays by risk and reward at Ontario sportsbooks, and keeps a
record of how its picks do. It never places bets.

## Set up on Windows

1. Install [uv](https://docs.astral.sh/uv/getting-started/installation/). In PowerShell:

   ```powershell
   powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
   ```

2. Double-click `Start NBA Picks.bat`. The first time, it opens a settings file. Paste your
   free [PropLine](https://prop-line.com/) key after `PROPLINE_API_KEY=`, save, and close
   it. Never share this file. The app then opens in your browser at http://127.0.0.1:8321.

The first start downloads the app's parts and five seasons of stats, so it takes a few
minutes. Keep the black window open while you want prices collected; close it to stop.
Picks are saved and graded only while it is running. It keeps the computer awake while open,
starts again by itself after a crash, and writes what it does to `data/app.log`.

**To stop the app, close the black window.** You can do that or switch the PC off at any moment:
nothing is damaged, and the app catches up at the next start.

Changing the text in `control.txt` restarts the app without touching the window: `run 2` starts
it again, for example after an update, and `stop 3` pauses it. Any new text works, as long as it
begins with `run` or `stop`.

To use it on your phone, open Settings in the app and scan the code there with your phone's
camera. Both must be on the same Wi-Fi. If Windows asks whether to allow access, allow it on
private networks only.

## The screens

| Screen | What it is for |
| --- | --- |
| **Today** | The day's best bets and parlays at the sportsbook you choose |
| **Games** | Every game and player, with our expected stats |
| **My bet** | Build your own bet or parlay and see it rated at each of your sportsbooks |
| **Results** | How our forecasts and picks compare with what really happened, and every pick with won or lost |
| **Model**, under Settings | How fresh everything is, what runs next, and how the search for better settings went |

### Today

1. Pick a sportsbook at the top. Half of the good prices are gone after about 20 minutes. In Settings you can let the app show a message when
   there is a new pick, as long as its page is open on this computer.
2. Read the cards from the top down, best first. Only bets that pass every rule are shown.
3. Open "Filters and sorting" to ask for a higher return or chance, or for one kind of bet.
4. Open a card. First comes the answer: what the price needs and what we give the bet. Then a chart with what each sportsbook and exchange
   thinks, his last games, a slider for any other line, and what our forecast looked at. Stake, score and smaller facts are folded below.
5. Several picks on one player share a card. Bets on the same stat often win or lose together, so choose one for each stat.

Picks start 6 hours before a game, because bets chosen earlier did not pay on past prices. If no bet passes, the app says so. The switch "Only our picks" shows the others when you turn it off, each with
the rules it breaks. A day without a pick is a normal day. Do not force one.
In the night and the morning there are no picks yet. They start around 1 PM when the first game is at 7 PM.

**Both sides**, at the top of Today, is another way to bet, and still a test. It shows players where one sportsbook pays enough on
the over and another enough on the under that you can bet both, with the amount for each. Whatever he does, at least one wins or both are refunded. The profit is small,
and the risk is that a price changes before both bets are placed. If a sportsbook gave you a profit boost, choose it there, and the
page finds the best line to use it on. If it gave you a bonus bet, the page shows how to turn most of it into cash. Prices for the next day's
games appear about 20 hours ahead, and the page then shows both days.

### My bet

Search for a player, choose the stat and the line, and press Add. The answer comes first: a pick or
not, why, and at which app. Below it are your apps with their prices, the best
first. The prices are filled in for you. Type over one only if your app shows something else, or
for bet365, which has no free feed. Then the bet is explained in the same way as on Today.

Add more bets to make a parlay. For a parlay from one game, always type the price of the whole
parlay. Bets on a game that has started are not rated, because our chances are for a whole game.

**Bets I placed**, at the top of My bet, is your own list. After you placed a bet, open it on Today or Both sides and press "I placed
this", with the price and stake your sportsbook accepted. The app settles it right after the game, adds up what you won or lost, and
says when another sportsbook lets you cover it with a locked profit. It never places a bet. Parlays cannot be written down yet.

### Games

- **Live now:** the score and clock, the chance to win now and the final score we expect. Players'
  numbers and where they should end are updated after each quarter.
- **Coming up:** time until tip-off and our prediction. Choose a player to try any line.
- **Final:** the score next to what we predicted before the game.

Scores can be up to two minutes old. Live predictions are for following a game, not for live bets.

### Results

At the top stands the profit so far. It keeps the profit of the picks and of Both sides apart, because they earn money in different ways. Every pick and every pair
is saved before its game and settled after it. Those are tests with $10 each. The bets you really placed are under My bet.

**Our picks** starts with a calendar with one square for each day. Green days made money and red days lost it, counted as if $10 was on every pick.
Point at a square for its picks, wins, losses, money and chances. Press it to list every pick of that day below, and press it again to hide them.
Choose a year or a month beside it to jump there and to see its totals. Only picks saved before the games are in it.

**Both sides** has the same calendar for pairs, counted with $10 on the two bets of each pair together, and a table of which pairs did well.

**Our forecasts** is the last part. Minutes after a game ends the app compares every forecast it made with the result: how often it was right,
how far off it was, and whether we or the sportsbooks were closer. Good and bad nights are both
shown. Overs and unders are counted apart, and so are picks made before and after the starting fives are known.
The record of recommended picks says "too early" until they cover 300 players on 14 nights.
Several bets on one player on one night count once, because bets on the same stat often win or lose together.

## How to read a card

The small "?" beside a term explains it. Point at it, or tap it on a phone.

| On the card | Meaning |
| --- | --- |
| Chance | How often the bet should win: what the other sportsbooks and betting exchanges think, moved 20% towards our forecast |
| Needs to win | How often it must win for the price to break even |
| Realistic return | Average profit per dollar at that chance |
| Score and grade | 0 to 100. A is 70 or more, B is 55, C is 35 |
| Our forecast | What we think from basketball only, without seeing a price |
| Stake | A quarter of the Kelly formula, at most 1% of your bankroll |
| Price age | How old the price is. Always check it in your app before betting |

## What makes a bet recommended

The full list is in `docs/MODEL.md`. In short: a game that starts within 6 hours, a bet on points, rebounds or assists, a realistic
return of at least 4%, a chance of 40% to 70%, a fresh price that two other sportsbooks can confirm, and a player who is
healthy and plays enough.

## Sportsbooks

| Sportsbook | Game lines | Player bets | Price is for Ontario? |
| --- | --- | --- | --- |
| FanDuel | Yes | Yes | Yes |
| theScore Bet | Yes | Yes | Yes |
| DraftKings | Yes | Yes | Yes, checked against an Ontario account |
| BET99 | Yes | Yes | Yes, 12 prices compared on December 28 |
| BetRivers | Yes | Yes | Not stated by the feed |
| Hard Rock Bet, Bally Bet, TonyBet | Yes | Yes | Not stated by the feed |
| BetMGM | Yes | Yes | No, New Jersey |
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

Not covered: quarters and halves (first-quarter bets did not pay on past prices), first basket, player against
player, and races to a number of points. The last three are mostly long shots at poor prices.

## Commands

The same things from PowerShell, in this folder:

| Command | What it does |
| --- | --- |
| `uv run nba-picks start` | Runs the app: same as the `.bat` file |
| `uv run nba-picks picks --book fanduel` | Shows today's top picks and parlays at a sportsbook |
| `uv run nba-picks rate "Rudy Gobert" over 1.5 assists --book bet365 --price 1.59` | Rates your own bet |
| `uv run nba-picks track-record` | Shows how the logged picks have done |
| `uv run nba-picks stats` | Downloads new games and checks them |
| `uv run nba-picks poll` | Collects odds, injuries and lineups once |
| `uv run nba-picks train --hours 1` | Looks for a better version of the model |
| `uv run nba-picks predict` | Shows what the model expects from today's games |
| `uv run nba-picks price-sheet` | Writes a list of bets to look up, in the `price-checks` folder |
| `uv run nba-picks price-score` | Compares the prices you typed in with the feed's |

For the price check, open the new file right after making it, since prices move. Make a new
one each day for a week; `price-score` reads them all. For each bet, type the line and
price your app shows into `app_line` and `app_price`. American (-110) and decimal (1.91) prices
both work. Leave a row blank if you cannot find the bet.

To check the whole app after a change, `uv run --group crawl python tests/crawl.py` presses
everything on every screen at three sizes, in the Chrome or Edge you already have. It uses made-up
games, so your picks are not touched. Add `--pictures crawl` to also save a picture of each screen.

## History

Every version of the code is kept with Git in the hidden `.git` folder. In PowerShell, in the app's
folder, `git log --oneline` lists the versions and `git show` shows what the newest one changed.
Your key, `data/` and `updates/` are never part of it. The same history is on GitHub, in
the private repository `nba-picks`, as a backup.

## What it will not do

It never places a bet, never logs in to a sportsbook and never sends your data anywhere. It does
not promise a profit. Bet only what you can afford to lose. In Ontario, ConnexOntario offers
free help at 1-866-531-2600.

## More

| Read | For |
| --- | --- |
| `docs/TODAY.md` | The jobs of today, in order, and their state |
| `docs/PLAN.md` | Where the project stands, what needs work, later ideas, open problems, and a log of every change |
| `docs/MODEL.md` | How a chance is made and trained, and the exact rating rules |
| `docs/EXPERIMENTS.md` | Every test and training result, including the failures |
| `docs/ARCHITECTURE.md` | The parts, data sources, software, database and safety |
