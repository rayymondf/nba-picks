# NBA Picks

Rates NBA player bets and parlays by risk and reward at Ontario sportsbooks, and keeps a
record of how its picks do. It never places bets. The screens are still to come; see
`docs/PLAN.md`.

## Set up on Windows

1. Install [uv](https://docs.astral.sh/uv/getting-started/installation/). In PowerShell:

   ```powershell
   winget install --id=astral-sh.uv -e
   ```

2. Double-click `Start NBA Picks.bat`. The first time, it opens a settings file. Paste your
   free [PropLine](https://prop-line.com/) key after `PROPLINE_API_KEY=`, save, and close
   it. Never share this file.

The first start downloads the app's parts and five seasons of stats, so it takes a few
minutes. Keep the window open while you want prices collected; close it to stop.

## Use

Run these in PowerShell in this folder.

| Command | What it does |
| --- | --- |
| `uv run nba-picks start` | Runs the app: same as the `.bat` file |
| `uv run nba-picks picks --book fanduel` | Shows today's top picks and parlays at a sportsbook |
| `uv run nba-picks rate "Rudy Gobert" over 1.5 assists --book bet365 --price 1.59` | Rates your own bet |
| `uv run nba-picks track-record` | Shows how the logged picks have done |
| `uv run nba-picks stats` | Downloads new games and checks them |
| `uv run nba-picks poll` | Collects odds, injuries and lineups once |
| `uv run nba-picks predict` | Shows what the model expects from today's games |
| `uv run nba-picks price-sheet` | Writes a list of bets to look up, in the `price-checks` folder |
| `uv run nba-picks price-score` | Compares the prices you typed in with the feed's |

For the price check, open the new file right after making it, since prices move. Make a new
one each day for a week; `price-score` reads them all. For each bet, type the line and
price your app shows into `app_line` and `app_price`. American (-110) and decimal (1.91) prices both work. Leave a row blank if you cannot find the bet.
