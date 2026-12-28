// The day's bets at one sportsbook. Sliders filter them, and each opens its full reasoning.
import { add } from "./build.js";
import { ring } from "./charts.js";
import { pickDetails } from "./details.js";
import { help } from "./help.js";
import { KINDS, STATS, api, button, capital, chips, dayName, dot, fill, grade, h, icon, kindOf, marketName, matchup, notice, odds, openDialog, percent, saveSettings, segments, settings, signed, slider, statBet, toggle } from "./ui.js";

const wide = matchMedia("(min-width: 1100px)");
const roomy = matchMedia("(min-width: 840px)");
const LOWEST = -0.1;
let everything = false; // also bets that break a rule, until the app is opened again
const keyOf = (pick) => [pick.game_id, pick.market, pick.player_id].join("|");
// What a bet has really been worth: our edge, cut to the share that proved right before.
const realistic = (pick) => pick.rating.realistic ?? -1;
const SORTS = {
  score: { name: "Best score", by: (pick) => pick.rating.score },
  chance: { name: "Safest", by: (pick) => pick.chance },
  value: { name: "Biggest return", by: realistic },
};

export const betName = (bet) => {
  if (STATS[bet.market]) return capital(statBet(bet));
  return bet.label;
};
export const whoOf = (bet) => (STATS[bet.market] ? bet.label.split(/ (?:over|under|not to get|to get) /)[0] : marketName(bet.market));

export async function picksScreen(status, games) {
  const free = status.books.filter((book) => !book.typed_only);
  const mine = free.filter((book) => settings.books.includes(book.key));
  const shown = mine.length ? mine : free;
  const book = shown.find((each) => each.key === settings.book) || shown[0];
  const page = await api(`board/${book.key}`);
  const matchups = new Map(games.map((game) => [game.game_id, matchup(game)]));
  const pane = h("aside", { class: "pane", "aria-label": "Selected bet" });
  const list = h("div", { class: "cards" });
  const heading = h("div", { class: "row wrap" });
  const passing = page.bets.filter((pick) => pick.rating.recommended).length;
  const parlays = h("section", { class: "stack" });
  let cards = [];
  let waiting;
  let latest;

  function select(pick, card, asked = true) {
    const details = () => pickDetails(pick, matchups.get(pick.game_id), add);
    if (wide.matches) {
      cards.forEach((other) => other.setAttribute("aria-current", String(other === card)));
      fill(pane, details());
      pane.scrollTop = 0;
    } else if (asked) openDialog("Bet details", details(), true);
    if (asked) settings.open = keyOf(pick);
  }

  function lately(pick) {
    if (!pick.recent?.length) return null;
    const wins = (value) => (pick.side === "over" ? value > pick.line : value < pick.line);
    const most = Math.max(pick.line, ...pick.recent) * 1.05;
    return h("span", { class: "lately" },
      h("span", { class: "spark", style: { "--color": STATS[pick.market].color, "--line": percent(pick.line / most, 1) }, "aria-hidden": "true" },
        pick.recent.map((value) => h("i", { class: wins(value) ? "on" : "", style: { height: percent(Math.max(0.04, value / most), 1) } }))),
      h("span", { class: "quiet" }, `Won ${pick.recent.filter(wins).length} of last ${pick.recent.length}`));
  }

  function card(pick) {
    const broken = pick.rating.broken.filter((rule) => !rule.startsWith("last night"));
    const node = h("button", { type: "button", class: "card pick", onclick: () => select(pick, node) },
      h("span", { class: "pick-top" }, h("span", { class: "tag" }, dot(STATS[pick.market]?.color), marketName(pick.market)), grade(pick.rating)),
      h("span", { class: "pick-main" },
        h("span", { class: "pick-text" }, h("span", { class: "who" }, whoOf(pick)), h("span", { class: "bet" }, betName(pick)),
          h("span", { class: "quiet" }, matchups.get(pick.game_id))),
        ring(pick.chance, 1 / pick.price)),
      lately(pick),
      h("span", { class: "pick-foot" }, h("span", { class: "odds" }, odds(pick.price)),
        h("span", { class: realistic(pick) > 0 && pick.rating.recommended ? "return up" : "return" }, pick.rating.realistic === null ? "Price can't be checked" : `${signed(realistic(pick))}% realistic return`)),
      !pick.rating.recommended && broken.length > 0 && h("span", { class: "why-not" }, icon("warning"),
        h("span", {}, capital(broken[0]), broken.length > 1 && `, and ${broken.length - 1} more`)));
    node.pick = pick;
    return node;
  }

  // Built from the bets on screen and nothing else, so the filters above count here too.
  async function showParlays(picks) {
    const usable = picks.filter((pick) => pick.rating.recommended);
    const possible = new Set(usable.map((pick) => pick.game_id)).size > 1;
    latest = picks;
    let found = [];
    if (possible) {
      const bets = usable.map(({ game_id, market, side, line, player_id }) => ({ game_id, market, side, line, player_id }));
      try {
        found = await api(`parlays/${book.key}`, { bets });
      } catch (error) {
        return fill(parlays, notice("bad", "warning", error.message));
      }
      if (latest !== picks) return; // the filters changed in the meantime
    }
    fill(parlays, picks.length > 0 && [h("h2", {}, "Parlays built from these bets", help("parlays")),
      found.length ? h("div", { class: "cards" }, found.map(parlay)) : h("p", { class: "quiet" }, possible
        ? "No parlay of the bets above passes every rule."
        : "A parlay needs at least two bets above that pass every rule, from different games.")]);
  }

  function nothing() {
    const why = (title, text, ...more) => h("div", { class: "empty" }, h("h3", {}, title), h("p", {}, text), ...more);
    if (!page.rated) return why("No prices yet", `${book.name} usually puts player lines up on game day.`);
    if (passing || everything) return why("Nothing matches these settings", "Move the sliders left, or choose more kinds of bet.");
    return why("No picks right now", status.stats_days_behind
      ? "The app waits for last night's stats, so that it doesn't judge players on old numbers. Picks come back by themselves."
      : `None of the ${page.rated.toLocaleString("en-CA")} prices at ${book.name} passes every rule. They are checked again with every new price.`,
    button("tonal", "Show bets that break a rule", () => showEverything(true)));
  }

  function show() {
    const wanted = page.bets.filter((pick) =>
      pick.chance >= settings.minChance && (pick.rating.realistic === null ? settings.minReturn <= LOWEST : realistic(pick) >= settings.minReturn)
      && (!settings.stats.length || settings.stats.includes(kindOf(pick.market)))
      && (everything || pick.rating.recommended))
      .sort((a, b) => SORTS[settings.sort].by(b) - SORTS[settings.sort].by(a));
    const visible = wanted.slice(0, 60);
    cards = visible.map(card);
    clearTimeout(waiting);
    waiting = setTimeout(() => showParlays(visible), 200); // once a slider stops moving
    fill(heading, h("h2", {}, `${wanted.length} ${wanted.length === 1 ? "bet" : "bets"}`),
      h("p", { class: "quiet" }, h("span", { class: "counted" }, `${page.rated.toLocaleString("en-CA")} prices checked at ${book.name}`, help("checked")), h("span", { class: "counted" }, `${passing} ${passing === 1 ? "bet passes" : "bets pass"} every rule`, help("rules"))));
    fill(list, cards.length ? cards : nothing());
    const open = cards.find((each) => keyOf(each.pick) === settings.open) || cards[0];
    if (open) select(open.pick, open, false);
    else fill(pane, h("p", { class: "quiet" }, "Choose a bet to see why it is rated the way it is."));
  }
  const only = h("div", {});
  function showEverything(on) {
    everything = on;
    fill(only, toggle("Only bets that pass every rule", !everything, (value) => showEverything(!value)));
    show();
  }
  const change = (key) => (value) => { saveSettings({ [key]: value }); show(); };

  const stats = h("div", {});
  const drawStats = () => fill(stats, chips("Kinds of bet",
    KINDS,
    (key) => settings.stats.includes(key), (key) => {
      saveSettings({ stats: settings.stats.includes(key) ? settings.stats.filter((each) => each !== key) : [...settings.stats, key] });
      drawStats();
      show();
    }, "check"));
  drawStats();

  const filters = h("section", { class: "filters", "aria-label": "Filters" },
    segments("Sportsbook", shown, book.key, (key) => { saveSettings({ book: key }); dispatchEvent(new Event("redraw")); }),
    h("details", { class: "more-filters", open: roomy.matches }, h("summary", {}, "Filters"), h("div", {},
      h("div", { class: "filter-grid" },
      slider({ label: "Chance of winning, at least", about: help("chance"), min: 0, max: 0.9, step: 0.05, value: settings.minChance, show: (value) => percent(value), change: change("minChance") }),
      slider({ label: "Realistic return, at least", about: help("realistic"), min: LOWEST, max: 0.1, step: 0.01, value: settings.minReturn, show: (value) => `${signed(value, 0)}%`, change: change("minReturn") })),
    stats,
    h("div", { class: "row wrap" },
      segments("Sort by", Object.entries(SORTS).map(([key, sort]) => ({ key, name: sort.name })), settings.sort, change("sort")),
      only))));

  const parlay = (each) => {
    const price = each.legs.reduce((total, leg) => total * leg.price, 1);
    const chance = each.legs.reduce((total, leg) => total * leg.chance, 1);
    return h("article", { class: "card parlay" },
      h("div", { class: "pick-top" }, h("span", { class: "tag" }, `${each.legs.length}-leg parlay`), grade(each.rating)),
      h("div", { class: "pick-main" }, h("ul", { class: "legs" }, each.legs.map((leg) => h("li", {}, dot(STATS[leg.market]?.color), h("span", {}, leg.label)))), ring(chance, 1 / price)),
      h("div", { class: "pick-foot" }, h("span", { class: "odds" }, odds(price)), h("span", { class: "return up" }, each.rating.realistic === null ? "" : `${signed(each.rating.realistic)}% realistic return`),
        button("tonal", "Use it", () => each.legs.forEach(add), "add")));
  };

  showEverything(everything);
  return { title: "Today's bets", subtitle: dayName(page.day), content: h("div", { class: "two-pane" },
    h("div", { class: "stack" }, filters,
      !book.ontario_price && notice("plain", "info", `${book.name}'s prices here may come from outside Ontario. Check the price in your app before you use it.`),
      heading, list, parlays),
    pane) };
}
