// The day's bets at one sportsbook. Sliders filter them, and each opens its full reasoning.
import { ways } from "./both.js";
import { add } from "./build.js";
import { ring } from "./charts.js";
import { pickDetails } from "./details.js";
import { help } from "./help.js";
import { KINDS, STATS, ago, api, button, capital, chips, dayName, dot, fill, grade, h, icon, kindOf, marketName, matchup, notice, odds, openDialog, percent, reason, saveSettings, segments, settings, signed, slider, statBet, time, toggle } from "./ui.js";

const wide = matchMedia("(min-width: 1100px)");
const LOWEST = -0.1;
const LIKELIEST = 0.7; // the rule MAX_CHANCE in rating/score.py
let everything = false; // also bets that break a rule, until the app is opened again
let everyLine = false; // not only the best line of each player and stat
const AT_ONCE = 60;
const WITHIN = 6 * 3600 * 1000; // the rule PICK_WITHIN in rating/score.py
const keyOf = (pick) => [pick.game_id, pick.market, pick.player_id, ...(everyLine ? [pick.side, pick.line] : [])].join("|");
// What a bet returns at the chance that the other sportsbooks and ours give together.
const realistic = (pick) => pick.rating.realistic ?? -1;
const SORTS = {
  score: { name: "Best score", by: (pick) => pick.rating.score + (pick.rating.recommended ? 100 : 0) },
  chance: { name: "Most likely", by: (pick) => pick.chance },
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
  const page = await api(`board/${book.key}${everyLine ? "?every=true" : ""}`);
  const matchups = new Map(games.map((game) => [game.game_id, matchup(game)]));
  const pane = h("aside", { class: "pane", "aria-label": "Selected bet" });
  const list = h("div", { class: "cards" });
  const heading = h("div", { class: "row wrap" });
  const passing = page.bets.filter((pick) => pick.rating.recommended).length;
  const soonest = Math.min(...games.map((game) => new Date(game.starts_at)).filter((start) => start > Date.now()));
  const tooEarly = () => Number.isFinite(soonest) && soonest - Date.now() > WITHIN;
  const startsAt = () => {
    const start = new Date(soonest - WITHIN);
    return `${start.toDateString() === new Date().toDateString() ? "" : `${start.toLocaleDateString("en-CA", { weekday: "long" })} at `}${time(start)}`;
  };
  const parlays = h("section", { class: "stack" });
  let cards = [];
  let waiting;
  let latest;

  // `group` has every pick on one player, and its card shows the one that is open.
  function select(pick, card, asked = true) {
    const { group } = card;
    const choose = (other) => {
      const next = drawCard(group, other);
      card.replaceWith(next);
      cards[cards.indexOf(card)] = next;
      select(other, next);
    };
    const details = () => pickDetails(pick, matchups.get(pick.game_id), add, status.books, group.filter((other) => other !== pick), choose);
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

  function drawCard(group, pick = group[0]) {
    const broken = pick.rating.broken.filter((rule) => !rule.startsWith("last night"));
    const node = h("button", { type: "button", class: "card pick", onclick: () => select(pick, node) },
      h("span", { class: "pick-top" }, h("span", { class: "tag" }, dot(STATS[pick.market]?.color), marketName(pick.market)), grade(pick.rating)),
      h("span", { class: "pick-main" },
        h("span", { class: "pick-text" }, h("span", { class: "who" }, whoOf(pick)), h("span", { class: "bet" }, betName(pick)),
          h("span", { class: "quiet" }, matchups.get(pick.game_id)),
          group.length > 1 && h("span", { class: "quiet" }, `And ${group.length - 1} other ${group.length === 2 ? "pick" : "picks"} on him`),
          pick.found_at && h("span", { class: "quiet" }, "Found ", h("span", { "data-stamp": pick.found_at }, ago(pick.found_at)))),
        ring(pick.chance, 1 / pick.price, pick.rating.recommended)),
      lately(pick),
      h("span", { class: "pick-foot" }, h("span", { class: "odds" }, odds(pick.price)),
        h("span", { class: realistic(pick) > 0 && pick.rating.recommended ? "return up" : "return" }, pick.rating.realistic === null ? "Nobody else prices this" : `${signed(realistic(pick))}% ${pick.rating.recommended ? "realistic return" : "if the chance is right"}`)),
      !pick.rating.recommended && broken.length > 0 && h("span", { class: "why-not" }, icon("warning"),
        h("span", {}, reason(broken[0]).title, broken.length > 1 && `, and ${broken.length - 1} more ${broken.length === 2 ? "reason" : "reasons"}`)));
    node.group = group;
    return node;
  }

  // Built from the bets on screen and nothing else, so the filters above count here too.
  async function showParlays(picks) {
    const usable = picks.filter((pick) => pick.rating.recommended);
    const possible = new Set(usable.map((pick) => pick.game_id)).size > 1;
    latest = picks;
    let found = [];
    if (possible) {
      const bets = usable.slice(0, 60).map(({ game_id, market, side, line, player_id }) => ({ game_id, market, side, line, player_id }));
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
    if (!everything && tooEarly()) {
      return why(`The first picks can come from ${startsAt()}`, "On past prices, bets chosen more than 6 hours before a game did not pay. So the app follows the prices, but waits with its picks.",
        button("tonal", "Look at all bets already", () => showEverything(true)));
    }
    if (passing || everything) return why("Nothing matches these settings", "Move the sliders left, or choose more kinds of bet.");
    return why("No picks right now", status.stats_days_behind
      ? "The app waits for last night's stats, so that it doesn't judge players on old numbers. Picks come back by themselves."
      : `None of the ${page.rated.toLocaleString("en-CA")} prices at ${book.name} passes every rule. They are checked again with every new price.`,
    button("tonal", "Show bets that break a rule", () => showEverything(true)));
  }

  // The slider ends where there is nothing left to show: no pick is more likely than the rule allows.
  const likeliest = () => (everything ? 0.9 : LIKELIEST - 0.05);
  const leastChance = h("div", {});
  const drawChance = () => fill(leastChance, slider({ label: "Chance of winning, at least", about: help("likely"), min: 0, max: likeliest(), step: 0.05,
    value: Math.min(settings.minChance, likeliest()), show: (value) => percent(value), change: change("minChance") }));

  function show(count = AT_ONCE) {
    const wanted = page.bets.filter((pick) =>
      pick.chance >= Math.min(settings.minChance, likeliest()) && (pick.rating.realistic === null ? settings.minReturn <= LOWEST : realistic(pick) >= settings.minReturn)
      && (!settings.stats.length || settings.stats.includes(kindOf(pick.market)))
      && (everything || pick.rating.recommended))
      .sort((a, b) => SORTS[settings.sort].by(b) - SORTS[settings.sort].by(a));
    // Picks on one player share a card: those on the same stat often win or lose together. The best comes first.
    const players = new Map();
    for (const pick of wanted) {
      const player = everything || everyLine || !pick.player_id ? pick : pick.player_id;
      players.set(player, [...(players.get(player) || []), pick]);
    }
    const groups = [...players.values()];
    const visible = groups.slice(0, count);
    cards = visible.map((group) => drawCard(group));
    clearTimeout(waiting);
    waiting = setTimeout(() => showParlays(visible.flat()), 200); // once a slider stops moving
    const hidden = passing - wanted.length;
    fill(heading, h("h2", {}, `${wanted.length.toLocaleString("en-CA")} ${everything ? "bet" : "pick"}${wanted.length === 1 ? "" : "s"}${groups.length < wanted.length ? ` on ${groups.length} player${groups.length === 1 ? "" : "s"}` : ""}`, help("rules")),
      h("p", { class: "quiet" }, h("span", { class: "counted" }, `Out of ${page.rated.toLocaleString("en-CA")} prices at ${book.name}`, help("checked")),
        !everything && hidden > 0 && h("span", { class: "counted" }, `Your filters hide ${hidden} more`), everything && h("span", { class: "counted" }, `${passing} of them ${passing === 1 ? "is a pick" : "are picks"}`)),
      cards.length > 0 && h("p", { class: "quiet" }, "The ring is our chance that the bet wins. The mark on it is how often it must win to break even at this price. ", everything ? "A blue ring is a pick. Grey means that we advise against the bet." : "Every pick is filled past its mark.", help("chances")),
      cards.length > 0 && everything && tooEarly() && notice("plain", "info", h("strong", {}, `The first picks can come from ${startsAt()}`), h("p", {}, "That is 6 hours before the first game. On past prices, bets chosen earlier did not pay, so until then every bet here says \"Not a pick\".")),
      cards.length > 0 && everything && !tooEarly() && notice("plain", "info", h("strong", {}, "Most of these are not picks"),
        h("p", {}, "Look at the reason on each card first. A likely bet with a high return is rare, and often a price that is old or wrong: on 191 past games, bets above 70% that promised 10% or more won 65 times in 100 instead of 77.")));
    fill(list, cards.length ? cards : nothing());
    fill(more, groups.length > count && button("tonal", `Show ${Math.min(AT_ONCE, groups.length - count)} more`, () => show(count + AT_ONCE)));
    const asked = visible.flat().find((pick) => keyOf(pick) === settings.open);
    const at = asked ? visible.findIndex((group) => group.includes(asked)) : 0;
    if (asked && asked !== visible[at][0]) {
      const next = drawCard(visible[at], asked);
      cards[at].replaceWith(next);
      cards[at] = next;
    }
    if (cards.length) select(asked || visible[0][0], cards[at], false);
    else fill(pane, h("p", { class: "quiet" }, "Choose a bet to see why it is rated the way it is."));
  }
  const only = h("div", { class: "stack tight" });
  const more = h("div", { class: "row" });
  function showEverything(on) {
    everything = on;
    drawChance();
    fill(only, toggle("Only our picks", !everything, (value) => showEverything(!value), "Bets that pass every rule. Turn it off to see the others, and why we advise against them.", help("rules")),
      toggle("Show every line", everyLine, (value) => { everyLine = value; dispatchEvent(new Event("redraw")); }, "Off: one card for each player and stat, with the best line. On: a card for every line, such as over 19.5, 20.5 and 21.5."));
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
    h("details", { class: "more-filters", "data-id": "filters" }, h("summary", {}, "Filters and sorting"), h("div", {},
      h("div", { class: "filter-grid" },
      leastChance,
      slider({ label: "Realistic return, at least", about: help("returns"), min: LOWEST, max: 0.1, step: 0.01, value: settings.minReturn, show: (value) => `${signed(value, 0)}%`, change: change("minReturn") })),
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
  return { title: "Today's bets", subtitle: `${dayName(page.day)}. Our picks are bets whose price pays more than their chance of winning asks for.`, content: h("div", { class: "two-pane" },
    h("div", { class: "stack" }, ways("picks"), filters,
      !book.ontario_price && notice("plain", "info", `${book.name}'s prices here may come from outside Ontario. Check the price in your app before you use it.`),
      heading, list, more, parlays),
    pane) };
}
