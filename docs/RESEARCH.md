# What we learned from other projects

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

## What became better

1. Three differently built sets of trees, averaged with a simple model, instead of one.
2. The player's share of the team's shots, rebounds and assists while the available teammates
   are on the floor.
3. The middle result of recent games next to the average, which one huge night cannot move.
4. Combined stats, moved lines and "20 or more" bets, which most players bet on.
5. Expected returns cut to the share that held up against real prices.

## What we tested and left out

Stats per possession, competitive minutes only, game-strength factors, bigger or smaller trees
alone, and four other shapes for the spread of results. None helped on unseen games.

## Matchups, schemes and news (2026-12-27)

- Free files with player matchups and defence types exist, but they come from NBA.com. Its terms
  (https://www.nba.com/termsofuse) forbid use in connection with any gambling activity, legal or
  not. Do not use them.
- Who was on court can be worked out from the ESPN play files the app already uses. Defender and
  teammate effects built from it did not help (`docs/EXPERIMENTS.md`).
- No free, dated archive of news since 2021 was found, so its effect cannot be tested.

## Places to look next

Use the `research-scout` agent. Good questions are: a free source of past prices with a clear
licence, a permitted source for tonight's referees, and better minutes forecasts.
