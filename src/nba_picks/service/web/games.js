// Tonight's games: live, still to come, and over, with everyone who plays in them.
import { add } from "./build.js";
import { explorer, loadPlayer } from "./explorer.js";
import { help } from "./help.js";
import { STATS, ago, api, button, chips, dayName, fill, h, icon, notice, openDialog, percent, short, statBet, time } from "./ui.js";

const SECTIONS = [["live", "Live now"], ["upcoming", "Coming up"], ["final", "Final"], ["postponed", "Postponed"]];
const AFTER = { 1: "the 1st quarter", 2: "the 1st half", 3: "the 3rd quarter", 4: "the 4th quarter" };
let stat = "player_points";
let open; // the games whose players are shown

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


// How long until a game starts, in words.
function until(stamp) {
  const minutes = Math.ceil((new Date(stamp) - Date.now()) / 60000);
  if (minutes <= 0) return "Waiting for the first score";
  if (minutes < 60) return `Starts in ${minutes} min`;
  if (minutes < 12 * 60) return `Starts in ${Math.floor(minutes / 60)} h ${minutes % 60} min`;
  return "";
}

const byStat = (rows, value) => [...rows].sort((a, b) => value(b) - value(a)).slice(0, 9);
const teams = (game, list) => h("div", { class: "teams" }, [false, true].map((home) =>
  h("div", {}, h("h4", {}, short(home ? game.home_name : game.away_name)), h("ul", { class: "players" }, list(home)))));

// Before the game: what we expect of everyone. Each opens to try any line.
function expected(game, rated) {
  const { key, color, yesNo } = STATS[stat];
  const value = (player) => player[`expected_${key}`];
  const most = Math.max(...rated.players.map(value));
  return teams(game, (home) => byStat(rated.players.filter((player) => player.is_home === home), value).map((player) =>
    h("li", {}, h("button", { type: "button", class: "player", onclick: () => openPlayer(rated, player) },
      h("span", { class: "name" }, player.player_name), h("span", { class: "track" }, h("i", { style: { width: percent(value(player) / most, 1), background: color } })),
      h("b", {}, yesNo ? percent(value(player)) : value(player).toFixed(1))))));
}

// Once it has started: the numbers so far, and where we expect them to end.
function numbers(game) {
  const { key, color, yesNo, name } = STATS[stat];
  if (yesNo) return h("p", { class: "quiet" }, `The chance of a ${name.toLowerCase()} is only predicted before a game.`);
  if (!game.quarters_read) {
    return [h("p", { class: "quiet" }, "What we expected before the game. This is updated after each quarter."),
      teams(game, (home) => people(game, home, (player) => player.expected[key], () => 0, (player) => player.expected[key].toFixed(1), color))];
  }
  const over = game.status === "final" && game.quarters_read > 4;
  const now = (player) => player.now[key] || 0;
  const end = (player) => (player.final ? player.final[key] : now(player));
  const played = (player) => !over || Object.keys(player.now).length > 0;
  return [h("p", { class: "quiet" }, over ? "The final number, and in brackets what we expected before the game." : `After ${AFTER[game.quarters_read]}: the number so far, and the final number we expect. The pale part of each bar is still to come.`),
    teams(game, (home) => people(game, home, end, now,
      (player) => (over ? [played(player) ? now(player) : "Did not play", h("span", { class: "quiet" }, ` (${player.expected[key].toFixed(1)})`)] : [h("span", { class: "quiet" }, `${now(player)} so far, about `), end(player).toFixed(1)]), color))];
}

function people(game, home, value, solid, text, color) {
  const most = Math.max(0.1, ...game.players.map(value));
  return byStat(game.players.filter((player) => player.is_home === home), value).map((player) =>
    h("li", { class: "player started" }, h("span", { class: "name" }, player.player_name),
      h("span", { class: "track" }, h("i", { style: { width: percent(solid(player) / most, 1), background: color } }),
        h("i", { class: "to-come", style: { width: percent(Math.max(0, value(player) - solid(player)) / most, 1), background: color } })),
      h("b", {}, text(player))));
}

const score = (game, points) => `${short(game.away_name)} ${points.away.toFixed(0)}, ${short(game.home_name)} ${points.home.toFixed(0)}`;

// One line on how the prediction compares with what happened, or with what we think now.
function comparison(game) {
  if (game.status === "live") {
    return [game.now && h("p", {}, "We now expect ", h("strong", {}, score(game, game.now))),
      h("p", { class: "quiet" }, `Before the game we expected ${score(game, game.before)}.`)];
  }
  if (game.status !== "final") return null;
  const favourite = game.before.home_wins >= 0.5;
  const right = favourite === game.home_score > game.away_score;
  return h("p", { class: "verdict" }, icon(right ? "check" : "close"),
    h("span", {}, `${right ? "We had the right winner" : "We had the wrong winner"}: the ${short(favourite ? game.home_name : game.away_name)}, with a ${percent(favourite ? game.before.home_wins : 1 - game.before.home_wins)} chance. We expected ${score(game, game.before)}.`));
}

function card(game, rated) {
  const started = game.status === "live" || game.status === "final";
  const points = started ? { away: game.away_score, home: game.home_score } : game.before;
  const chance = game.status === "live" ? game.now?.home_wins : game.status === "upcoming" ? game.before.home_wins : undefined;
  const top = {
    live: () => [h("span", { class: "pill live" }, "Live"), h("span", {}, game.clock || "In progress")],
    upcoming: () => [h("span", { class: "pill" }, time(game.starts_at)), h("span", { "data-until": game.starts_at }, until(game.starts_at))],
    final: () => [h("span", { class: "pill" }, "Final")],
    postponed: () => [h("span", { class: "pill" }, "Postponed")],
  }[game.status]();
  const table = () => (!started && rated ? expected(game, rated) : numbers(game));
  const inside = h("div", { class: "inside" }, open.has(game.game_id) && table());
  const side = (name, value, wins) => h("div", { class: "side" }, h("span", { class: "who" }, short(name)), h("span", { class: started ? "points" : "points predicted" }, value.toFixed(0)),
    chance !== undefined && h("span", { class: "quiet" }, `${percent(wins)} to win`));
  return h("article", { class: `card game ${game.status}` },
    h("p", { class: "state" }, top),
    !started && h("p", { class: "quiet" }, "The score we expect", help("games")),
    h("div", { class: "row" }, side(game.away_name, points.away, 1 - chance), side(game.home_name, points.home, chance)),
    chance !== undefined && h("div", { class: "split", role: "img", "aria-label": `${short(game.away_name)} ${percent(1 - chance)}, ${short(game.home_name)} ${percent(chance)}` },
      h("i", { style: { width: percent(1 - chance, 1) } }), h("i", { class: "home" })),
    comparison(game),
    game.status !== "postponed" && h("details", { open: open.has(game.game_id), ontoggle: (event) => {
      if (!event.target.open) open.delete(game.game_id);
      else if (!open.has(game.game_id)) { open.add(game.game_id); fill(inside, table()); }
    } }, h("summary", {}, "Players"), inside));
}

export async function gamesScreen(status, games) {
  const board = await api("scoreboard");
  const rated = new Map(games.map((game) => [game.game_id, game]));
  const tabs = h("div", {});
  const list = h("div", { class: "stack" });
  if (!open) {
    const first = board.find((game) => game.status === "live") || board.find((game) => game.status === "upcoming");
    open = new Set(first ? [first.game_id] : []);
  }

  function draw() {
    fill(tabs, chips("Stat", Object.entries(STATS).filter(([, each]) => !each.combined).map(([key, each]) => ({ key, name: each.name, color: each.color })), (key) => key === stat, (key) => { stat = key; draw(); }));
    // Late at night tonight's games and tomorrow's are both here.
    const days = [...new Set(board.map((game) => game.day))];
    fill(list, SECTIONS.flatMap(([key, name]) => days.map((day) => {
      const found = board.filter((game) => game.status === key && game.day === day);
      return found.length > 0 && h("section", {}, h("h2", { class: "section" }, days.length > 1 && key === "upcoming" ? `${name}, ${dayName(day)}` : name, h("span", { class: "quiet" }, ` ${found.length}`)),
        h("div", { class: "games" }, found.map((game) => card(game, rated.get(game.game_id)))));
    })));
  }
  draw();
  const live = board.some((game) => game.status === "live");
  return {
    title: "Games",
    subtitle: live && status.scores_at
      ? ["Scores ", h("span", { "data-stamp": status.scores_at }, ago(status.scores_at)), ". Predictions follow the score, and players' numbers after each quarter."]
      : `${dayName(status.day)}. ${board.some((game) => game.status === "upcoming") ? "Choose a player to try any line." : "All games have finished. The next ones are listed when their prices come in."}`,
    content: h("div", { class: "stack" }, tabs, list),
  };
}

gamesScreen.tick = () => {
  for (const node of document.querySelectorAll("[data-until]")) node.textContent = until(node.dataset.until);
};
