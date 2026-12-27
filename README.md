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

Changing the text in `control.txt` restarts the app without touching the window: `run 2` starts
it again, for example after an update, and `stop 3` pauses it. Any new text works, as long as it
begins with `run` or `stop`.

To use it on your phone, open Settings in the app and scan the code there with your phone's
camera. Both must be on the same Wi-Fi. If Windows asks whether to allow access, allow it on
private networks only.

| Screen | What it does |
| --- | --- |
| Today | The day's best bets and parlays at the sportsbook you choose |
| Games | Every game and player, with our expected stats |
| My bet | Rates your own bet or parlay at each of your apps. Type a price where the feed has none, as with bet365 |
| Results | Compares our forecasts and picks with what happened |
| Model | How fresh everything is, what runs next, and the nightly training |

`docs/APP.md` explains the screens, `docs/MODEL.md` the model, `docs/ARCHITECTURE.md` how it is
built and `docs/PLAN.md` what comes next.

## Use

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
price your app shows into `app_line` and `app_price`. American (-110) and decimal (1.91) prices both work. Leave a row blank if you cannot find the bet.
