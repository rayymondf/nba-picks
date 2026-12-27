// Every game tonight, and everyone expected to play in it.
import { add } from "./build.js";
import { explorer, loadPlayer } from "./explorer.js";
import { STATS, button, chips, clock, dayName, fill, h, notice, openDialog, percent, short, statBet } from "./ui.js";

let stat = "player_points";

function openPlayer(game, player) {
  const body = h("div", { class: "loading" });
  let bet;
  openDialog(player.player_name, [h("p", { class: "quiet" }, `${short(game.away_name)} at ${short(game.home_name)}, ${player.expected_minutes.toFixed(0)} minutes expected`), body,
    button("filled", "Add to my bet", () => bet && add({ game_id: game.game_id, player_id: player.player_id, market: bet.market, side: bet.side, line: bet.line,
      label: `${player.player_name} ${statBet(bet)}` }), "add")], true);
  loadPlayer(game.game_id, player.player_id, player.expected_pts)
    .then((data) => fill(body, explorer(data, { market: stat, side: "over" }, (next) => { bet = next; })))
    .catch((error) => fill(body, notice("bad", "warning", error.message)))
    .finally(() => body.classList.remove("loading"));
}

export async function gamesScreen(status, games) {
  const list = h("div", { class: "games" });
  const tabs = h("div", {});
  const open = new Set(games.length ? [games[0].game_id] : []);

  function table(game) {
    const { key, color, yesNo } = STATS[stat];
    const most = Math.max(...game.players.map((player) => player[`expected_${key}`]));
    const team = (name, home) => h("div", {}, h("h4", {}, short(name)), h("ul", { class: "players" },
      game.players.filter((player) => player.is_home === home).sort((a, b) => b[`expected_${key}`] - a[`expected_${key}`]).slice(0, 9).map((player) =>
        h("li", {}, h("button", { type: "button", class: "player", onclick: () => openPlayer(game, player) },
          h("span", { class: "name" }, player.player_name), h("span", { class: "track" }, h("i", { style: { width: percent(player[`expected_${key}`] / most, 1), background: color } })),
          h("b", {}, yesNo ? percent(player[`expected_${key}`]) : player[`expected_${key}`].toFixed(1)))))));
    return h("div", { class: "teams" }, team(game.away_name, false), team(game.home_name, true));
  }

  const started = (game) => Date.now() > new Date(`${status.day}T00:00`).getTime() + game.tip_hour * 3600000;

  function card(game) {
    const home = (game.expected_total + game.expected_margin) / 2;
    const detail = h("details", { open: open.has(game.game_id), ontoggle: (event) => {
      if (event.target.open) { open.add(game.game_id); if (!detail.lastChild.children.length) fill(detail.lastChild, table(game)); } else open.delete(game.game_id);
    } }, h("summary", {}, "Players"), h("div", {}, open.has(game.game_id) && table(game)));
    const side = (name, points, wins) => h("div", { class: "side" }, h("span", { class: "who" }, short(name)), h("span", { class: "points" }, points.toFixed(0)), h("span", { class: "quiet" }, `${percent(wins)} to win`));
    return h("article", { class: "card game" },
      h("p", { class: "quiet" }, `Predicted score. ${started(game) ? "Started" : "Starts"} at ${clock(game.tip_hour)}`),
      h("div", { class: "row" }, side(game.away_name, game.expected_total - home, 1 - game.home_wins), side(game.home_name, home, game.home_wins)),
      h("div", { class: "split", role: "img", "aria-label": `${short(game.away_name)} ${percent(1 - game.home_wins)}, ${short(game.home_name)} ${percent(game.home_wins)}` },
        h("i", { style: { width: percent(1 - game.home_wins, 1) } }), h("i", { class: "home" })),
      detail);
  }

  function draw() {
    fill(tabs, chips("Stat", Object.entries(STATS).filter(([, each]) => !each.combined).map(([key, each]) => ({ key, name: each.name, color: each.color })), (key) => key === stat, (key) => { stat = key; draw(); }));
    fill(list, games.map(card));
  }
  draw();
  return { title: "Games", subtitle: `${dayName(status.day)}. Scores are our predictions, not live scores. Choose a player to try any line.`, content: h("div", { class: "stack" }, tabs, list) };
}
