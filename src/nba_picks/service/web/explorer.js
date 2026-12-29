// Drag a line and watch our chance move, next to what the player did in recent games.
import { columns } from "./charts.js";
import { STATS, api, capital, fill, h, odds, percent, segments, short, shortDay, slider, statBet } from "./ui.js";

const cache = new Map();
export async function loadPlayer(game, player, made) {
  const key = `${game}/${player}/${made}`;
  if (!cache.has(key)) {
    if (cache.size > 60) cache.clear();
    cache.set(key, api(`player/${game}/${player}`));
  }
  try { return await cache.get(key); } catch (error) { cache.delete(key); throw error; }
}

const logOdds = (chance) => Math.log(chance / (1 - chance));

// The lines around the usual one. The slider reaches the others.
const near = ({ lines, main }) => [...lines].sort((a, b) => Math.abs(a - main) - Math.abs(b - main)).slice(0, 5).sort((a, b) => a - b);

/* `start` is { market, line, side }, and for a rated bet also `chance` and `own_chance`. `changed`
   hears about every move. The others move our chance as much at a nearby line as at the bet's own,
   which on 8,581 pairs of real lines was right within 0.4 points on average for one line further. */
export function explorer(data, start, changed = () => {}) {
  const now = { market: start.market, line: start.line, side: start.side };
  const together = start.others_chance > 0 && start.chance > 0;
  const moved = together ? logOdds(start.chance) - logOdds(start.own_chance) : 0;
  const node = h("section", { class: "explorer", "aria-label": `${data.name}'s chances` });
  const clamp = (line, stat) => Math.min(data.chances[stat].length - 0.5, Math.max(0.5, line));

  function draw() {
    const { key, name, color, yesNo } = STATS[now.market];
    const word = name.toLowerCase();
    const over = data.chances[key];
    const offered = data.offered[key];
    now.line = yesNo ? 0.5 : Math.floor(clamp(now.line ?? offered.main ?? Math.floor(data.expected[key]) + 0.5, key)) + 0.5;
    const shift = now.market === start.market ? moved : 0;
    const chanceOf = () => {
      const own = Math.min(0.999, Math.max(0.001, now.side === "over" ? over[now.line - 0.5] : 1 - over[now.line - 0.5]));
      return 1 / (1 + Math.exp(-logOdds(own) - (now.side === start.side ? shift : -shift)));
    };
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
      fair.textContent = `Breaks even at ${odds(1 / Math.min(0.99, Math.max(0.01, chance)))}`;
      outcomes.update((bar) => wins(bar.at), undefined, undefined, `Our forecast expects ${data.expected[key].toFixed(1)}. Colored bars win the bet.`);
      past.update((bar) => wins(bar.value), now.line, yesNo ? "" : now.line, `Would have won ${hits} of the last ${data.games.length} games.`);
      changed({ ...now, chance });
    }
    const line = slider({ label: "Drag the line", min: 0.5, max: over.length - 0.5, step: 1, value: now.line, show: (each) => `${each}`, change: (each) => { now.line = each; paint(); } });
    const stats = h("select", { "aria-label": "Stat", "data-id": "Stat", onchange: (event) => { now.market = event.target.value; now.line = undefined; draw(); } },
      Object.entries(STATS).map(([market, stat]) => h("option", { value: market, selected: market === now.market }, stat.name)));
    fill(node,
      h("div", { class: "explorer-pick" }, stats, segments("Side", [{ key: "over", name: yesNo ? "Yes" : "Over" }, { key: "under", name: yesNo ? "No" : "Under" }], now.side, (side) => { now.side = side; paint(); })),
      h("div", { class: "explorer-head" }, h("div", {}, title, fair), h("div", { class: "big" }, big, h("span", { class: "quiet" }, together && now.market === start.market ? "our chance" : "by our forecast"))),
      data.games.length > 0 && h("div", { class: "stack tight past" }, h("h4", {}, `Last ${data.games.length} games`), past),
      !yesNo && line,
      !yesNo && offered.lines.length > 0 && h("div", { class: "row start wrap lines" }, h("span", { class: "quiet" }, "Lines at sportsbooks"),
        near(offered).map((each) => h("button", { type: "button", class: "chip small", onclick: () => { now.line = each; line.set(each); paint(); } }, `${each}`))),
      !yesNo && h("div", { class: "stack tight outcomes" }, h("h4", {}, "What could happen tonight"), outcomes));
    paint();
  }
  draw();
  return node;
}
