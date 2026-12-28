// Drag a line and watch our chance move, next to what the player did in recent games.
import { columns } from "./charts.js";
import { STATS, api, capital, chips, fill, h, odds, percent, segments, short, shortDay, slider, statBet } from "./ui.js";

const cache = new Map();
export async function loadPlayer(game, player, made) {
  const key = `${game}/${player}/${made}`;
  if (!cache.has(key)) {
    if (cache.size > 60) cache.clear();
    cache.set(key, api(`player/${game}/${player}`));
  }
  try { return await cache.get(key); } catch (error) { cache.delete(key); throw error; }
}

/* `start` is { market, line, side }. `changed` hears about every move. `folded` puts the other
   stats away until they are asked for. */
export function explorer(data, start, changed = () => {}, folded = false) {
  const now = { ...start };
  const node = h("section", { class: "explorer", "aria-label": `${data.name}'s chances` });
  const clamp = (line, stat) => Math.min(data.chances[stat].length - 0.5, Math.max(0.5, line));

  function draw() {
    const { key, name, color, yesNo } = STATS[now.market];
    const word = name.toLowerCase();
    const over = data.chances[key];
    const offered = data.offered[key];
    now.line = yesNo ? 0.5 : Math.floor(clamp(now.line ?? offered.main ?? Math.floor(data.expected[key]) + 0.5, key)) + 0.5;
    const chanceOf = () => (now.side === "over" ? over[now.line - 0.5] : 1 - over[now.line - 0.5]);
    const wins = (value) => (now.side === "over" ? value > now.line : value < now.line);
    const big = h("strong", {});
    const fair = h("span", { class: "quiet" });
    const title = h("h3", {});
    // The chance of finishing on each exact number.
    const exact = over.map((chance, at) => (at ? over[at - 1] : 1) - chance);
    const every = Math.ceil(exact.length / 10);
    const outcomes = columns(exact.map((value, at) => ({ value, at, on: wins(at), text: `${at} ${word}: ${percent(value, 1)} chance`, label: at % every ? "" : at })),
      { color, most: Math.max(...exact) * 1.08, name: `Chance of each number of ${word} tonight`, rest: "" });
    const games = data.games.map((game) => ({ value: game[key], on: wins(game[key]),
      text: `${shortDay(game.game_date)} ${game.is_home ? "vs" : "at"} ${short(game.opponent)}: ${yesNo ? (game[key] ? word : `no ${word}`) : `${game[key]} ${word}`} in ${Math.round(game.minutes)} min`, label: "" }));
    const past = columns(games, { line: now.line, lineText: yesNo ? "" : now.line, color, name: `Last ${games.length} games`, rest: "",
      most: Math.max(now.line * 1.15, ...games.map((game) => game.value * 1.08), data.expected[key] * 1.6) });

    function paint() {
      const chance = chanceOf();
      const hits = data.games.filter((game) => wins(game[key])).length;
      title.textContent = capital(statBet(now));
      big.textContent = percent(chance);
      fair.textContent = `Fair price by our own numbers alone: ${odds(1 / Math.min(0.99, Math.max(0.01, chance)))}`;
      outcomes.update((bar) => wins(bar.at), undefined, undefined, `We expect ${data.expected[key].toFixed(1)}. Colored bars win the bet.`);
      past.update((bar) => wins(bar.value), now.line, yesNo ? "" : now.line, `Would have won ${hits} of the last ${data.games.length} games.`);
      changed({ ...now, chance });
    }
    const line = slider({ label: "Drag the line", min: 0.5, max: over.length - 0.5, step: 1, value: now.line, show: (each) => `${each}`, change: (each) => { now.line = each; paint(); } });
    const stats = chips("Stat", Object.entries(STATS).map(([market, stat]) => ({ key: market, name: stat.name, color: stat.color })),
        (market) => market === now.market, (market) => { now.market = market; now.line = undefined; draw(); });
    fill(node,
      folded ? h("details", {}, h("summary", {}, "Look at another stat"), stats) : stats,
      h("div", { class: "explorer-head" }, h("div", {}, title, fair), h("div", { class: "big" }, big, h("span", { class: "quiet" }, "by our own numbers only"))),
      segments("Side", [{ key: "over", name: yesNo ? "Yes" : "Over" }, { key: "under", name: yesNo ? "No" : "Under" }], now.side, (side) => { now.side = side; paint(); }),
      !yesNo && line,
      !yesNo && offered.lines.length > 0 && h("div", { class: "row start wrap" }, h("span", { class: "quiet" }, "Lines at sportsbooks"),
        offered.lines.map((each) => h("button", { type: "button", class: "chip small", onclick: () => { now.line = each; line.set(each); paint(); } }, `${each}`))),
      !yesNo && [h("h4", {}, "What could happen tonight"), outcomes],
      data.games.length > 0 && [h("h4", {}, `Last ${data.games.length} games`), past]);
    paint();
  }
  draw();
  return node;
}
