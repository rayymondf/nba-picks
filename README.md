# NBA Picks

Collects NBA stats and betting odds, and will rate bets by risk and reward. Phase 1
(data) is built. It does not make picks yet. See `docs/PLAN.md` for the phases.

## Set up on Windows

1. Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and
   [Docker Desktop](https://www.docker.com/products/docker-desktop/).
2. In this folder, open PowerShell and run:

   ```powershell
   uv sync
   docker compose up -d
   Copy-Item .env.example .env
   notepad .env
   ```

3. In the file that opens, paste your free [PropLine](https://prop-line.com/) key after
   `PROPLINE_API_KEY=` and save. Never share this file.
4. Create the database and download the stats:

   ```powershell
   uv run nba-picks init-db
   uv run nba-picks stats
   ```

## Use

| Command | What it does |
| --- | --- |
| `uv run nba-picks stats` | Downloads new games and checks them |
| `uv run nba-picks poll` | Collects odds, injuries and lineups once |
| `uv run nba-picks run` | Collects all day on a timetable; Ctrl+C stops it |
| `uv run nba-picks picks --book fanduel` | Shows today's top picks and parlays at a sportsbook |
| `uv run nba-picks rate "Rudy Gobert" over 1.5 assists --book bet365 --price 1.59` | Rates your own bet |
| `uv run nba-picks predict` | Shows what the model expects from today's games |
| `uv run nba-picks price-sheet` | Writes a list of bets to look up, in the `price-checks` folder |
| `uv run nba-picks price-score` | Compares the prices you typed in with the feed's |

For the price check, open the new file right after making it, since prices move. Make a new
one each day for a week; `price-score` reads them all. For each bet, type the line and price your app shows into `app_line` and `app_price`. American
(-110) and decimal (1.91) prices both work. Leave a row blank if you cannot find the bet.
