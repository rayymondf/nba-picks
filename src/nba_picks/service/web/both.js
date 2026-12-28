// The over at one sportsbook and the under at another, when the two together pay more than they cost.
import { writeDown } from "./diary.js";
import { help } from "./help.js";
import { STATS, ago, api, button, capital, dayName, dot, fill, h, icon, marketName, matchup, money, notice, odds, saveSettings, segments, settings, signed, slider, statBet, toggle } from "./ui.js";

const CLOSEST = -0.03; // the rule LEAST in rating/both.py
const TOO_GOOD = 0.1;
const AT_ONCE = 24;
const CONFIRMED = 5; // minutes a pair had to stand before it counted in our test

// Both ways to find a bet stand side by side at the top of Today.
export const ways = (current) => segments("Way to bet", [{ key: "picks", name: "Picks" }, { key: "both", name: "Both sides" }], current, (key) => { location.hash = key; });

const minutes = (stamp) => (Date.now() - new Date(stamp)) / 60000;
const standsSince = (pair) => (new Date(pair.over.since) > new Date(pair.under.since) ? pair.over.since : pair.under.since);

// The finishing numbers at which something else happens than one win and one loss.
function between({ over, under }) {
  if (over.line === under.line) return Number.isInteger(over.line) && `If he ends on exactly ${over.line}, both bets are refunded.`;
  const both = [];
  for (let at = Math.floor(over.line) + 1; at < under.line; at += 1) both.push(at);
  return both.length > 0 && `If he ends on ${both.join(" or ")}, both bets win.`;
}

// For the details of a bet: the other side at another of your apps, when both together lock in a profit.
export async function cover(pick, books) {
  const names = Object.fromEntries(books.map((book) => [book.key, book.name]));
  const [mine, other] = pick.side === "over" ? ["over", "under"] : ["under", "over"];
  const found = (await api(`both?player=${pick.player_id}`)).pairs.find((pair) => pair.profit > 0.001 && pair.game_id === pick.game_id && pair.player_id === pick.player_id && pair.market === pick.market
    && pair[mine].book === pick.book && pair[mine].line === pick.line && settings.books.includes(pair[other].book));
  if (!found) return null;
  const here = found[mine];
  const there = found[other];
  const stake = settings.stake || 10;
  const back = stake * here.price;
  const second = Math.round((100 * back) / there.price) / 100;
  return notice("plain", "info", h("strong", {}, "You can take the risk out of this bet"),
    h("p", {}, `For ${money(stake)} on this bet, also bet ${money(second)} on ${other} ${there.line} at ${names[there.book]}, which pays ${odds(there.price)}. You then get back at least ${money(back)}, so about `,
      h("strong", {}, `${money(back - stake - second)} profit, whether it wins or loses`), "."),
    pick.rating.realistic > 0 && h("p", {}, `This bet alone promises ${money(stake * pick.rating.realistic)} on average, but it can lose all ${money(stake)}.`),
    there.far_above || here.far_above ? h("p", {}, `${names[here.far_above ? here.book : there.book]} pays far more than the others on this, so look at the price in the app first.`) : null,
    h("p", {}, "It works only if both sportsbooks accept their bet. Check both prices first, then place both within seconds."));
}

export async function bothScreen(status, games) {
  const boostAt = settings.books.includes(settings.boostAt) ? settings.boostAt : "";
  const page = await api(boostAt ? `both?at=${boostAt}&boost=${settings.boost}` : "both");
  const names = Object.fromEntries(status.books.map((book) => [book.key, book.name]));
  const matchups = new Map(games.map((game) => [game.game_id, matchup(game)]));
  const mine = settings.books.filter((key) => names[key] && !status.books.find((book) => book.key === key).typed_only);
  const heading = h("div", { class: "row wrap" });
  const list = h("div", { class: "cards" });
  const more = h("div", { class: "row" });

  function card(pair, others) {
    const { over, under, profit } = pair;
    // Split so that both pay back the same, and rounded to cents that add up.
    const share = under.price / (over.price + under.price); // of the money on the over
    const stake = !boostAt ? settings.pairStake
      : Math.round((100 * settings.boostStake) / (over.book === boostAt ? share : 1 - share)) / 100;
    const first = Math.round(100 * stake * share) / 100;
    const back = Math.round(100 * Math.min(first * over.price, (stake - first) * under.price)) / 100;
    const gain = Math.round(100 * (back - stake)) / 100;
    const side = (each, name, bet) => h("li", {},
      h("div", {}, h("strong", {}, `${name} ${each.line}`), h("span", {}, `${names[each.book]} pays `, h("b", {}, odds(each.price)), each.book === boostAt && ` with your boost, ${odds(each.price_without_boost)} without`),
        h("span", { class: "quiet" }, `Price seen ${each.price_age_minutes < 1 ? "just now" : `${Math.round(each.price_age_minutes)} min ago`}`)),
      h("div", { class: "stake" }, h("span", { class: "quiet" }, "Bet"), h("b", {}, money(bet))));
    const elsewhere = [over, under].filter((each) => !each.ontario_price).map((each) => names[each.book]);
    const far = [over, under].filter((each) => each.far_above).map((each) => names[each.book]);
    const doubts = [
      profit > (boostAt ? settings.boost / 2 : 0) + TOO_GOOD && "This is unusually good, so one of the prices is probably a mistake or old.",
      !boostAt && minutes(standsSince(pair)) < CONFIRMED && `One of these prices is less than ${CONFIRMED} minutes old. In our test, only pairs that were still there after ${CONFIRMED} minutes counted.`,
      far.length > 0 && `${far.join(" and ")} ${far.length === 1 ? "pays" : "pay"} far more than the other sportsbooks on this, so ${far.length === 1 ? "that price" : "one of them"} may be old or a mistake.`,
      elsewhere.length > 0 && `The ${elsewhere.length === 1 ? "price" : "prices"} of ${elsewhere.join(" and ")} may come from outside Ontario.`,
    ].filter(Boolean);
    return h("article", { class: "card pair" },
      h("div", { class: "pick-top" }, h("span", { class: "tag" }, dot(STATS[pair.market].color), marketName(pair.market)),
        h("span", { class: profit > 0 ? "return up" : "return" }, `${signed(profit)}%`)),
      h("div", { class: "pick-text" }, h("span", { class: "who" }, pair.player_name), h("span", { class: "quiet" }, matchups.get(pair.game_id)),
        h("span", { class: "quiet" }, "The newer price appeared ", h("span", { "data-stamp": standsSince(pair) }, ago(standsSince(pair))))),
      h("ul", { class: "halves" }, side(over, "Over", first), side(under, "Under", stake - first)),
      h("p", {}, "You get back ", h("strong", {}, money(back)), ` for ${money(stake)}, whichever one wins: `,
        h("strong", {}, gain >= 0 ? `${money(gain)} profit` : `${money(-gain)} loss`), "."),
      between(pair) && h("p", { class: "quiet" }, between(pair)),
      doubts.map((text) => h("p", { class: "why-not" }, icon("warning"), h("span", {}, text))),
      !boostAt && gain > 0 && h("details", {}, h("summary", {}, "If a price drops after your first bet"),
        h("ul", { class: "bullets" }, [[over, first, under], [under, stake - first, over]].map(([placed, bet, open]) => {
          const paid = bet * placed.price;
          const even = Math.ceil((100 * paid) / (paid - bet) - 1e-6) / 100;
          return h("li", {}, `${names[placed.book]} accepted first: ${names[open.book]} still ends without a loss at ${odds(even)} or better. At ${odds(even)}, bet ${money(paid / even)} there.`);
        })),
        h("p", { class: "quiet" }, "Below that you choose: a small sure loss with both bets, or one ordinary bet that can lose everything you put on it.")),
      h("div", {}, button("tonal", "I placed both", () => writeDown([["over", over, first], ["under", under, stake - first]].map(([way, each, bet]) => ({
        game_id: pair.game_id, market: pair.market, player_id: pair.player_id, side: way, line: each.line, book: each.book, price: each.price, stake: bet,
        label: `${pair.player_name} ${statBet({ market: pair.market, side: way, line: each.line })}` })), status.books), "check")),
      others.length > 0 && h("details", {}, h("summary", {}, `${others.length} other ${others.length === 1 ? "way" : "ways"} to do it`),
        h("ul", { class: "bullets" }, others.map((each) => h("li", {}, `${signed(each.profit)}%: over ${each.over.line} at ${names[each.over.book]} (${odds(each.over.price)}), under ${each.under.line} at ${names[each.under.book]} (${odds(each.under.price)})`)))));
  }

  function nothing(possible) {
    const nearest = possible[0];
    const words = nearest && `${nearest.player_name}, ${statBet({ market: nearest.market, side: "over", line: nearest.over.line })} at ${names[nearest.over.book]} and under ${nearest.under.line} at ${names[nearest.under.book]}`;
    return h("div", { class: "empty" }, h("h3", {}, "No pair right now"),
      h("p", {}, nearest ? `The closest one is ${words}. It would ${nearest.profit >= 0 ? "earn" : "lose"} ${Math.abs(nearest.profit * 100).toFixed(1)}%.`
        : "No two of these sportsbooks come close to it."),
      !settings.anyBook && !boostAt && h("p", {}, "That is normal. At FanDuel, DraftKings and theScore Bet together, a good pair came up about once in three games."),
      !settings.anyBook && button("tonal", "Look at every sportsbook we follow", () => { saveSettings({ anyBook: true }); dispatchEvent(new Event("redraw")); }));
  }

  function show(count = AT_ONCE) {
    const possible = page.pairs.filter((pair) => settings.anyBook || (mine.includes(pair.over.book) && mine.includes(pair.under.book)));
    const wanted = possible.filter((pair) => pair.profit >= settings.minProfit);
    // One card for each player and stat, with the other sportsbooks for it inside.
    const groups = new Map();
    for (const pair of wanted) {
      const key = `${pair.game_id}|${pair.market}|${pair.player_id}`;
      groups.set(key, [...(groups.get(key) || []), pair]);
    }
    fill(heading, h("h2", {}, `${groups.size} ${groups.size === 1 ? "pair" : "pairs"}`, help("both")),
      h("p", { class: "quiet" }, settings.anyBook ? "At every sportsbook we follow. You need an account at both."
        : mine.length > 1 ? `At ${mine.map((key) => names[key]).join(", ")}. Change this under Settings.` : "Choose at least two betting apps under Settings."));
    fill(list, groups.size ? [...groups.values()].slice(0, count).map(([best, ...others]) => card(best, others)) : nothing(possible));
    fill(more, groups.size > count && button("tonal", `Show ${Math.min(AT_ONCE, groups.size - count)} more`, () => show(count + AT_ONCE)));
  }
  const change = (key) => (value) => { saveSettings({ [key]: value }); show(); };
  show();

  // A profit boost makes up for the sportsbooks' cut, so nearly every night has a pair that pays.
  const redrawNow = () => dispatchEvent(new Event("redraw"));
  let waiting;
  const boosts = h("div", { class: "stack tight" }, h("div", {}, h("h3", {}, "Do you have a profit boost?", help("boost"))),
    segments("Boost at", [{ key: "", name: "No boost" }, ...mine.map((key) => ({ key, name: names[key] }))], boostAt, (key) => { saveSettings({ boostAt: key }); redrawNow(); }),
    boostAt && h("div", { class: "filter-grid" },
      slider({ label: "Size of the boost", min: 0.05, max: 1, step: 0.05, value: settings.boost, show: (value) => `${Math.round(value * 100)}%`,
        change: (value) => { saveSettings({ boost: value }); clearTimeout(waiting); waiting = setTimeout(redrawNow, 400); } }),
      slider({ label: `The most you may bet with it at ${names[boostAt]}`, min: 5, max: 200, step: 5, value: settings.boostStake, show: (value) => money(value).replace(".00", ""), change: change("boostStake") })));

  const tested = boostAt ? notice("plain", "info", h("strong", {}, "What the boost did on past prices"),
    h("p", {}, "With a 30% boost at FanDuel, DraftKings or theScore Bet and the other side at another of the three, the best pair of a normal night locked in about 6% of both bets together (28 nights). The fifth best locked in 4% to 5%, a typical line only about 1%."),
    h("p", {}, "It counts only if both bets are placed at once. About half of the best pairs had a price far above the other sportsbooks, so look at both in the apps first."),
    h("p", {}, "It is small money, because a boost has a highest stake. Read its rules first: which bets count, the lowest price allowed, and how much you may bet. A boost for parlays only does not work here."))
    : notice("plain", "info", h("strong", {}, "A small profit, whoever wins, if both sportsbooks accept their bet"),
      h("ul", {}, h("li", {}, "The risk is the second bet. In our test of 191 past games, 1 pair in 14 lost money, because the second price had changed 5 minutes later. At only FanDuel, DraftKings and theScore Bet it was 1 in 4."),
        h("li", {}, "At eight sportsbooks together the pairs earned about 2%."),
        h("li", {}, "At only those three it is not proven. There were 62 pairs, and without five lucky games they lost a little.")));

  return { title: "Both sides", subtitle: `${dayName(page.day)}. Bet the over at one sportsbook and the under at another, so that one of them wins.`,
    content: h("div", { class: "stack" }, ways("both"),
      tested,
      h("section", { class: "filters", "aria-label": "Filters" },
        h("div", { class: "filter-grid" },
          !boostAt && slider({ label: "Money for both bets together", min: 10, max: 500, step: 10, value: settings.pairStake, show: (value) => money(value).replace(".00", ""), change: change("pairStake") }),
          slider({ label: "Profit, at least", min: CLOSEST, max: 0.05, step: 0.005, value: settings.minProfit, show: (value) => `${signed(value)}%`, change: change("minProfit") })),
        boosts,
        toggle("Only my betting apps", !settings.anyBook, (on) => { saveSettings({ anyBook: !on }); show(); })),
      h("details", {}, h("summary", {}, "How to do it, and what can go wrong"), h("div", { class: "stack tight" },
        h("ol", { class: "steps" }, [
          "Open the game in both apps and go to the player props. Look for the list with both over and under, often called “O/U”. At BET99, for example: Player Props, Rebounds, then “Rebounds (O/U)”.",
          "Put each bet in its bet slip with the amount shown here.",
          "Look at both prices again. If one is lower than here, or an amount is not accepted, place neither.",
          "Place both, one right after the other.",
        ].map((text) => h("li", {}, text))),
        h("h3", {}, "What can go wrong"),
        h("ul", { class: "bullets" }, [
          "The price of the second bet changes before you place it. An accepted bet keeps its price, but usually cannot be taken back, so you may hold one ordinary bet that can lose.",
          "A sportsbook accepts only a small amount, or later cancels a bet because its price was a mistake. The other bet stays.",
          "Do not count on “cash out” to undo a bet. It is not always offered, and it usually pays back less than you bet.",
          "The rules for a player who does not play can differ. Check them in both apps.",
          "Sportsbooks may limit an account that does this often.",
        ].map((text) => h("li", {}, capital(text)))))),
      heading, list, more) };
}
