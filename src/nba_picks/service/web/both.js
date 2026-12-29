// The over at one sportsbook and the under at another, when the two together pay more than they cost.
import { writeDown } from "./diary.js";
import { help } from "./help.js";
import { showPart } from "./results.js";
import { STATS, ago, api, button, capital, dot, fill, h, icon, marketName, matchup, money, notice, odds, percent, saveSettings, segments, settings, shortDay, signed, slider, statBet, toggle } from "./ui.js";

const CLOSEST = -0.03; // the rule LEAST in rating/both.py
const TOO_GOOD = 0.1;
const AT_ONCE = 24;
let day = ""; // the day to show, or all. Kept while the app is open
const CONFIRMED = 5; // minutes a pair had to stand before it counted in our test
const SECOND = "bet99"; // placing this one second did best in our test, otherwise the under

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

// Which bet to place first.
const firstOf = ({ over, under }) => (over.book === SECOND ? under : over);

// Some overs stand in a list of their own, such as "20+ points", without an under beside them.
const inList = (pair, half) => !half.main && half.side === "over" && STATS[pair.market] && `Look for \u201c${Math.floor(half.line) + 1}+ ${STATS[pair.market].name.toLowerCase()}\u201d, which is the same bet.`;
const nameOf = (pair, half) => (half.side === "home" ? `${pair.home_name} to win` : half.side === "away" ? `${pair.away_name} to win` : `${capital(half.side)} ${half.line}`);

const cents = (amount) => Math.round(100 * amount) / 100;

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

export async function bothScreen(status) {
  const names = Object.fromEntries(status.books.map((book) => [book.key, book.name]));
  const mine = settings.books.filter((key) => names[key] && !status.books.find((book) => book.key === key).typed_only);
  const offer = mine.length ? settings.offer : "";
  const at = mine.includes(settings.boostAt) ? settings.boostAt : mine[0]; // the sportsbook that made the offer
  const boostAt = offer === "boost" ? at : "";
  const bonusAt = offer === "bonus" ? at : "";
  const page = await api(`both?${new URLSearchParams({ ...(!settings.anyBook && mine.length > 1 && { books: mine }), ...(offer && { at }), ...(boostAt && { boost: settings.boost }), ...(bonusAt && { bonus: true }) })}`);
  if (!page.days.some((each) => each.day === day)) day = "";
  const when = (pair) => `${pair.day === page.day ? "" : `${shortDay(pair.day)}, `}${matchup(pair)}`;
  const heading = h("div", { class: "row wrap" });
  const list = h("div", { class: "cards" });
  const more = h("div", { class: "row" });

  const side = (pair, each, bet, order, what = "Bet") => h("li", {},
    h("div", {}, h("span", { class: "quiet" }, order), h("strong", {}, nameOf(pair, each)),
      h("span", {}, `${names[each.book]} pays `, h("b", {}, odds(each.price)), each.book === boostAt && ` with your boost, ${odds(each.price_without_boost)} without`),
      inList(pair, each) && h("span", {}, inList(pair, each)),
      h("span", { class: "quiet" }, `Price seen ${each.price_age_minutes < 1 ? "just now" : `${Math.round(each.price_age_minutes)} min ago`}`)),
    h("div", { class: "stake" }, h("span", { class: "quiet" }, what), h("b", {}, money(bet))));

  // A bonus bet pays only what it wins. The other bet, with real money, makes both endings equal.
  function bonusCard(pair) {
    const [free, paid] = pair.over.book === bonusAt ? [pair.over, pair.under] : [pair.under, pair.over];
    const wins = settings.bonus * (free.price - 1);
    const hedge = cents(wins / paid.price);
    const far = [free, paid].filter((each) => each.far_above).map((each) => names[each.book]);
    return h("article", { class: "card pair" },
      h("div", { class: "pick-top" }, h("span", { class: "tag" }, dot(STATS[pair.market]?.color), marketName(pair.market)), h("span", { class: "return up" }, `${percent(pair.kept)} kept`)),
      h("div", { class: "pick-text" }, h("span", { class: "who" }, pair.player_name || matchup(pair).split(",")[0]), h("span", { class: "quiet" }, when(pair))),
      h("ul", { class: "halves" }, side(pair, free, settings.bonus, "Bet this first", "Bonus bet"), side(pair, paid, hedge, "Then this", "Your money")),
      h("p", {}, "Either way about ", h("strong", {}, `${money(wins - hedge)} is yours`), `. If the bonus bet wins, it pays ${money(wins)} and you lose the ${money(hedge)}. If the other one wins, it brings back ${money(cents(hedge * paid.price))}, your ${money(hedge)} included.`),
      between(pair) && h("p", { class: "quiet" }, between(pair)),
      [far.length > 0 && `${far.join(" and ")} pays far more than the other sportsbooks on this, so that price may be old or a mistake.`,
        [free, paid].some((each) => !each.ontario_price) && `The prices of ${[free, paid].filter((each) => !each.ontario_price).map((each) => names[each.book]).join(" and ")} may come from outside Ontario.`,
      ].filter(Boolean).map((text) => h("p", { class: "why-not" }, icon("warning"), h("span", {}, text))));
  }

  function card(pair, others) {
    const { over, under, profit } = pair;
    // Split so that both pay back the same, and rounded to cents that add up.
    const share = under.price / (over.price + under.price); // of the money on the over
    const stake = !boostAt ? settings.pairStake
      : Math.round((100 * settings.boostStake) / (over.book === boostAt ? share : 1 - share)) / 100;
    const first = Math.round(100 * stake * share) / 100;
    const back = Math.round(100 * Math.min(first * over.price, (stake - first) * under.price)) / 100;
    const gain = Math.round(100 * (back - stake)) / 100;
    const start = firstOf(pair);
    const elsewhere = [over, under].filter((each) => !each.ontario_price).map((each) => names[each.book]);
    const far = [over, under].filter((each) => each.far_above).map((each) => names[each.book]);
    const doubts = [
      profit > (boostAt ? settings.boost / 2 : 0) + TOO_GOOD && "This is unusually good, so one of the prices is probably a mistake or old.",
      !boostAt && minutes(standsSince(pair)) < CONFIRMED && `One of these prices is less than ${CONFIRMED} minutes old. In our test, only pairs that were still there after ${CONFIRMED} minutes counted.`,
      far.length > 0 && `${far.join(" and ")} ${far.length === 1 ? "pays" : "pay"} far more than the other sportsbooks on this, so ${far.length === 1 ? "that price" : "one of them"} may be old or a mistake.`,
      !boostAt && over.book !== SECOND && under.book !== SECOND && `Pairs without ${names[SECOND]} earned next to nothing in our test, because the second price often moved.`,
      elsewhere.length > 0 && `The ${elsewhere.length === 1 ? "price" : "prices"} of ${elsewhere.join(" and ")} may come from outside Ontario.`,
    ].filter(Boolean);
    return h("article", { class: "card pair" },
      h("div", { class: "pick-top" }, h("span", { class: "tag" }, dot(STATS[pair.market].color), marketName(pair.market)),
        h("span", { class: profit > 0 ? "return up" : "return" }, `${signed(profit)}%`)),
      h("div", { class: "pick-text" }, h("span", { class: "who" }, pair.player_name), h("span", { class: "quiet" }, when(pair)),
        h("span", { class: "quiet" }, "The newer price appeared ", h("span", { "data-stamp": standsSince(pair) }, ago(standsSince(pair))))),
      h("ul", { class: "halves" }, start === over ? [side(pair, over, first, "Bet this first"), side(pair, under, stake - first, "Then this")]
        : [side(pair, under, stake - first, "Bet this first"), side(pair, over, first, "Then this")]),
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
        : page.days.some((day) => day.priced) ? "No two of these sportsbooks come close to it at the moment." : "The sportsbooks have no player prices for the next games yet. They usually appear about 20 hours before a game."),
      !settings.anyBook && !boostAt && h("p", {}, "Pairs come and go within minutes, so look again later. This page updates by itself. With FanDuel, DraftKings, theScore Bet and BET99 there were about 11 a game in our test, and without BET99 about 1."),
      !settings.anyBook && button("tonal", "Look at every sportsbook we follow", () => { saveSettings({ anyBook: true }); dispatchEvent(new Event("redraw")); }));
  }

  const ofDay = () => (settings.anyBook || mine.length > 1 ? page.pairs.filter((pair) => !day || pair.day === day) : []);
  const whose = () => h("p", { class: "quiet" }, settings.anyBook ? "At every sportsbook we follow. You need an account at both."
    : mine.length > 1 ? `At ${mine.map((key) => names[key]).join(", ")}. Change this under Settings.` : "Choose at least two betting apps under Settings.");

  function showBonus(count = AT_ONCE) {
    const found = ofDay();
    fill(heading, h("h2", {}, "Best ways to use your bonus bet", help("bonus")), whose());
    fill(list, found.length ? found.slice(0, count).map(bonusCard) : h("div", { class: "empty" }, h("h3", {}, "Nothing right now"), h("p", {}, `There is no fresh price at ${names[at]} with the other side at another of your apps. Look again in a few minutes.`)));
    fill(more, found.length > count && button("tonal", `Show ${Math.min(AT_ONCE, found.length - count)} more`, () => showBonus(count + AT_ONCE)));
  }

  function show(count = AT_ONCE) {
    if (bonusAt) return showBonus(count);
    const possible = ofDay();
    const wanted = possible.filter((pair) => pair.profit >= settings.minProfit);
    // One card for each player and stat, with the other sportsbooks for it inside.
    const groups = new Map();
    for (const pair of wanted) {
      const key = `${pair.game_id}|${pair.market}|${pair.player_id}`;
      groups.set(key, [...(groups.get(key) || []), pair]);
    }
    fill(heading, h("h2", {}, `${groups.size} ${groups.size === 1 ? "pair" : "pairs"}`, help("both")),
      whose());
    fill(list, groups.size ? [...groups.values()].slice(0, count).map(([best, ...others]) => card(best, others)) : nothing(possible));
    fill(more, groups.size > count && button("tonal", `Show ${Math.min(AT_ONCE, groups.size - count)} more`, () => show(count + AT_ONCE)));
  }
  const change = (key) => (value) => { saveSettings({ [key]: value }); show(); };
  show();

  const redrawNow = () => dispatchEvent(new Event("redraw"));
  let waiting;
  const later = (value) => { saveSettings(value); clearTimeout(waiting); waiting = setTimeout(redrawNow, 400); };
  const plain = (value) => money(value).replace(".00", "");
  // A profit boost or a bonus bet makes up for the sportsbooks' cut, so nearly every night has something.
  const offers = h("div", { class: "stack tight" }, h("div", {}, h("h3", {}, "Did a sportsbook give you something?", help(offer || "boost"))),
    segments("Offer", [{ key: "", name: "No" }, { key: "boost", name: "Profit boost" }, { key: "bonus", name: "Bonus bet" }], offer, (key) => { saveSettings({ offer: key }); redrawNow(); }),
    offer && segments("Offer at", mine.map((key) => ({ key, name: names[key] })), at, (key) => { saveSettings({ boostAt: key }); redrawNow(); }),
    boostAt && h("div", { class: "filter-grid" },
      slider({ label: "Size of the boost", min: 0.05, max: 1, step: 0.05, value: settings.boost, show: (value) => `${Math.round(value * 100)}%`, change: (value) => later({ boost: value }) }),
      slider({ label: `The most you may bet with it at ${names[boostAt]}`, min: 5, max: 200, step: 5, value: settings.boostStake, show: plain, change: change("boostStake") })),
    bonusAt && h("div", { class: "filter-grid" }, slider({ label: "Size of the bonus bet", min: 5, max: 500, step: 5, value: settings.bonus, show: plain, change: change("bonus") })));

  const tested = bonusAt ? notice("plain", "info", h("strong", {}, "Turn a bonus bet into cash"),
    h("p", {}, "A bonus bet pays what it wins, but not its own amount. Put it on one side and real money on the other, and about the same is left whoever wins. High prices keep the most."),
    h("p", {}, "At 12:40 AM on December 29 the best way kept about 60% of the bonus as cash, and a typical line 40%. We looked at one night only."),
    h("p", {}, "Read the rules of the bonus first: which bets count, the lowest price allowed, and until when. If you must bet it several times, this does not work."))
    : boostAt ? notice("plain", "info", h("strong", {}, "What the boost did on past prices"),
      h("p", {}, "With a 30% boost at FanDuel, DraftKings or theScore Bet and the other side at another of the three, the best pair of a normal night locked in about 6% of both bets together (28 nights). The fifth best locked in 4% to 5%, a typical line only about 1%."),
      h("p", {}, "It counts only if both bets are placed at once. About half of the best pairs had a price far above the other sportsbooks, so look at both in the apps first."),
      h("p", {}, "It is small money, because a boost has a highest stake. Read its rules first: which bets count, the lowest price allowed, and how much you may bet. A boost for parlays only does not work here."))
      : notice("plain", "info", h("strong", {}, "A small profit, whoever wins, if both sportsbooks accept their bet"),
        h("ul", {}, h("li", {}, "The risk is the second bet, because its price can change before you place it. So be quick, and look at both apps before the first bet."),
          h("li", {}, "In our test on 202 past games, with the second bet 5 minutes after the first, pairs at FanDuel, DraftKings, theScore Bet and BET99 earned about 2% to 3%. Without BET99 it was 1% at most, which can be luck."),
          h("li", {}, "Bigger pairs kept more: those of 4% or more when found still earned 4% to 10%, and those under 1.5% almost nothing. So start at the top of the list."),
          h("li", {}, "Since December 29 the app also follows every pair on real nights. See ", h("a", { class: "link", href: "#results", onclick: () => showPart("pairs") }, "Both sides under Results"), ".")));

  // Which games have prices, and how fresh they are.
  const looked = page.prices_at && `The newest price was seen ${ago(page.prices_at)}. We look every few minutes, at night every 10.`;
  const days = page.days.length > 1 && page.days[1].priced > 0 && segments("Day", [{ key: "", name: "All games" }, ...page.days.map((each) => ({ key: each.day, name: shortDay(each.day) }))], day, (key) => { day = key; show(); });
  const covered = page.days.map((each) => `${shortDay(each.day)}: ${each.priced === each.games ? `all ${each.games} games have player prices` : `${each.priced} of ${each.games} games have player prices${each.day === page.day ? "" : " so far"}`}.`).join(" ");

  return { title: "Both sides", subtitle: "Bet the over at one sportsbook and the under at another, so that one of them wins.",
    content: h("div", { class: "stack" }, ways("both"),
      tested,
      h("section", { class: "filters", "aria-label": "Filters" },
        !offer && h("div", { class: "filter-grid" },
          slider({ label: "Money for both bets together", min: 10, max: 500, step: 10, value: settings.pairStake, show: plain, change: change("pairStake") }),
          slider({ label: "Profit, at least", min: CLOSEST, max: 0.05, step: 0.005, value: settings.minProfit, show: (value) => `${signed(value)}%`, change: change("minProfit") })),
        boostAt && h("div", { class: "filter-grid" }, slider({ label: "Profit, at least", min: CLOSEST, max: 0.05, step: 0.005, value: settings.minProfit, show: (value) => `${signed(value)}%`, change: change("minProfit") })),
        offers,
        toggle("Only my betting apps", !settings.anyBook, (on) => { saveSettings({ anyBook: !on }); redrawNow(); }), days),
      h("details", {}, h("summary", {}, "How to do it, and what can go wrong"), h("div", { class: "stack tight" },
        h("ol", { class: "steps" }, [
          "Open the game in both apps and go to the player props. Look for the list with both over and under, often called \u201cO/U\u201d. At BET99, for example: Player Props, Rebounds, then \u201cRebounds (O/U)\u201d. If a card says \u201c20+\u201d, look for the list with that name instead.",
          "Put each bet in its bet slip with the amount shown here.",
          "Look at both prices again. If one is lower than here, or an amount is not accepted, place neither.",
          `Place both, one right after the other, in the order on the card. With ${names[SECOND]} it went best when that bet came second, otherwise when the over came first.`,
        ].map((text) => h("li", {}, text))),
        h("h3", {}, "What can go wrong"),
        h("ul", { class: "bullets" }, [
          "The price of the second bet changes before you place it. An accepted bet keeps its price, but usually cannot be taken back, so you may hold one ordinary bet that can lose.",
          "A sportsbook accepts only a small amount, or later cancels a bet because its price was a mistake. The other bet stays.",
          "Do not count on \u201ccash out\u201d to undo a bet. It is not always offered, and it usually pays back less than you bet.",
          "The rules for a player who does not play can differ. Check them in both apps.",
          "Sportsbooks may limit an account that does this often.",
        ].map((text) => h("li", {}, text))))),
      h("p", { class: "quiet" }, [covered, looked].filter(Boolean).join(" ")), heading, list, more) };
}
