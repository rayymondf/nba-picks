// Everything behind one rating: the chances, why, how it scored, and which rules it breaks.
import { cover } from "./both.js";
import { lineup, meter, ring } from "./charts.js";
import { writeDown } from "./diary.js";
import { explorer, loadPlayer } from "./explorer.js";
import { help } from "./help.js";
import { STATS, api, button, capital, dot, fill, h, icon, money, notice, odds, percent, saveSettings, settings, signed, slider, statBet, whyNot } from "./ui.js";

const FULL = { "Return": 70, "Chance of winning": 30 };

export const likely = (start) => (start > 0.97 ? "We are almost sure that he starts"
  : start < 0.03 ? "We are almost sure that he comes off the bench"
    : `We give him a ${percent(start)} chance to start`);

// Slide a stake to see what it could win, and what the bet earns or costs on average.
export function stakes(price, rating) {
  const limit = rating.stake;
  const bankroll = Number(settings.bankroll);
  const out = h("dl", { class: "facts" });
  const paint = (stake) => fill(out,
    fact("If it wins", money(stake * (price - 1))), fact("If it loses", money(-stake)),
    rating.realistic !== null && fact("Realistic average", money(stake * rating.realistic)));
  const start = settings.stake || 10;
  paint(start);
  return h("div", { class: "stakes" },
    slider({ label: "Try a stake", min: 1, max: 100, step: 1, value: start, show: (value) => money(value).replace(".00", ""), change: (value) => { saveSettings({ stake: value }); paint(value); } }), out,
    !rating.recommended && h("p", { class: "quiet" }, "This is not a pick, so our advice is to bet nothing on it."),
    limit > 0 && h("p", { class: "quiet" }, `Our stake limit is ${percent(limit, 1)} of your bankroll${bankroll > 0 ? `, which is ${money(bankroll * limit)}` : ""}.`));
}

// What each factor looks at, in a few words. tests/test_help.py checks that none is missing.
const MEANING = {
  "Recent form": "How the last games compare with the season",
  "Teammates out": "Who is missing, and who gets their minutes and shots",
  "Opponents out": "Who the other team is missing",
  "Past games against this opponent": "What happened when they met before",
  "Who will guard him": "Who usually defends this position for them",
  "Opponent's defence": "What this team gives up to players of this kind",
  "Pace and shooting": "How many shots both teams usually take",
  "Rest and workload": "Days off, travel and minutes played lately",
  "Home or away": "Where the game is played",
  "Game balance": "Whether it looks close or one-sided. Starters sit in blowouts",
  "Tip time and stage": "The hour, and how far into the season it is",
  "Team strength": "How good both teams have been",
  "Pace": "How fast both teams play",
  "Available players": "How good the players are who can play tonight",
  "Lineup changes": "Who is missing or back compared with recent games",
  "Rest and travel": "Days off, distance and altitude",
  "League scoring lately": "Whether games have been high or low lately",
};

export const parts = (rating) => h("ul", { class: "meters" }, Object.entries(rating.parts).map(([name, points]) =>
  meter(name, points / FULL[name], `${Math.round(points)} of ${FULL[name]}`)));

export const fact = (name, value) => h("div", {}, h("dt", {}, name), h("dd", {}, value));

function whereToLook({ market, side, line, both_sides }) {
  const stat = STATS[market];
  if (!stat || stat.yesNo) return null;
  const number = side === "over" ? Math.floor(line) + 1 : Math.ceil(line) - 1;
  return h("p", { class: "quiet" }, `It wins with ${number} or ${side === "over" ? "more" : "fewer"}. `, both_sides
    ? "In your betting app, open the game, then the player props, and look for the list with both over and under, often called \u201cO/U\u201d."
    : `This line is not in the usual over and under list. In your betting app, open the game, then the player props, and look for ${side === "over" ? `\u201c${number}+ ${stat.name.toLowerCase()}\u201d or ` : ""}\u201calternate\u201d lines.`);
}

// How to take the risk out of the bet, when another sportsbook pays enough on the other side.
function covering(pick, books) {
  const area = h("div", { class: "covered" });
  if (STATS[pick.market] && !STATS[pick.market].yesNo) cover(pick, books).then((found) => found && fill(area, found)).catch(() => {}); // only an extra
  return area;
}

const startNote = ({ start }) => start !== null && start !== undefined
  && h("p", { class: "quiet start" }, icon("info"), h("span", {}, `His team has not named its starting five yet. ${likely(start)}, and our forecast counts with that.`));

function moreNumbers(pick) {
  const unit = { h2h: "Expected margin", spreads: "Expected margin", totals: "Expected total", home_total: "Expected points", away_total: "Expected points" }[pick.market] || "We expect";
  const age = pick.price_age_minutes;
  return h("details", { "data-id": "more numbers" }, h("summary", {}, "More numbers"), h("dl", { class: "facts" },
    fact("Return if only our forecast is right", `${signed(pick.rating.value)}%`),
    !STATS[pick.market]?.yesNo && fact(unit, pick.expected.toFixed(1)), fact("Best price anywhere", pick.best_price ? odds(pick.best_price) : "Unknown"),
    fact("Price seen", age === null ? "Typed by you" : age < 1 ? "Just now" : `${Math.round(age)} min ago`)));
}

// Others that sell the same bet, so that nobody thinks they were overlooked.
function notCounted(others) {
  if (!others.length) return null;
  const reasons = Map.groupBy(others, (each) => each.why);
  return h("div", { class: "not-counted" }, h("h4", {}, "Same bet elsewhere, not counted"),
    [...reasons].map(([why, group]) => h("p", { class: "quiet" }, h("strong", {}, group.map((each) => `${each.name} ${odds(each.price)}`).join(", ")), `: ${group.length > 1 ? why.replace(/\bits /g, "their ").replace(/^it prices /, "they price ") : why}.`)));
}

// This price against what everybody else thinks, which is the reason for most picks.
function compared(pick) {
  const needed = 1 / pick.price;
  const area = h("div", { class: "loading" });
  const asked = { game: pick.game_id, market: pick.market, side: pick.side, player: pick.player_id, line: pick.line, price: pick.price };
  const question = new URLSearchParams(Object.entries(asked).filter(([, value]) => value !== null && value !== undefined)); // a bet on the winner has no line
  api(`opinions/${pick.book}?${question}`).then(({ counted, uncounted }) => fill(area, counted.length > 0 && lineup([
    ...counted.map((each) => ({ name: each.name, chance: each.chance, note: each.line === pick.line ? odds(each.price) : `line ${each.line}`,
      text: each.line === pick.line ? `${each.name} pays ${odds(each.price)}. Without its cut that means ${percent(each.chance, 1)}.`
        : `${each.name} pays ${odds(each.price)} for ${pick.side} ${each.line}. For ${pick.line} that means ${percent(each.chance, 1)}.` })),
    { name: "Our forecast", chance: pick.own_chance, text: `From basketball stats and news, without any price: ${percent(pick.own_chance, 1)}.` },
    { name: "Our chance", chance: pick.chance, kind: "total", text: `${percent(pick.chance, 1)}. The other sources together count for 80%, our forecast for 20%.` }],
  needed, `This price needs ${percent(needed, 1)}`), notCounted(uncounted)))
    .catch((error) => fill(area, notice("bad", "warning", error.message))).finally(() => area.classList.remove("loading"));
  return area;
}

/* A bet is explained once and in one way, on Today and on My bet: first the answer, then who agrees,
   his games, our forecast, and what to know before betting. `one` is "bets" or "parlays". */
export function verdict({ price, chance, rating }, name, one = "bets") {
  const needed = 1 / price;
  const checked = rating.realistic !== null;
  const text = h("p", {}, `At ${odds(price)} it must win ${percent(needed, 1)} of the time to break even. ${checked ? "We give it" : "Our forecast gives it"} ${percent(chance, 1)}, so about ${Math.round(100 * (1 - chance))} of 100 ${one} like this lose.`);
  return [
    rating.recommended ? notice("good", "check", h("strong", {}, `Our pick: ${name} pays more than this ${one.slice(0, -1)} is worth`), help("rules"), text)
      : notice("plain", "warning", h("strong", {}, `Not a pick: we advise against this ${one.slice(0, -1)}`), help("rules"), text, whyNot(rating)),
    h("dl", { class: "facts hero three" }, fact(`Price at ${name}`, odds(price)),
      fact([checked ? "Realistic return" : "Return, if we are right", help("realistic")], `${signed(rating.realistic ?? rating.value)}%`),
      rating.recommended && fact(["Score", help("score")], `${rating.score} (${rating.grade})`))];
}

export function others(pick) {
  return h("section", { class: "stack tight" }, h("h3", {}, "What each source thinks", help("chance")),
    pick.others ? [h("p", { class: "quiet" }, "How likely this bet is to win, by each source. A dot right of the line means that the price is good."), compared(pick)]
      : [h("p", { class: "quiet" }, "Nobody else has a price close to this bet that we can compare, so nothing confirms our forecast."), compared(pick)]);
}

export const forecast = (pick) => h("section", { class: "stack tight" }, h("h3", {}, "What our forecast looked at", help("factors")),
  h("p", { class: "quiet" }, `Our forecast alone gives this bet ${percent(pick.own_chance, 1)}. It counts for ${pick.others ? "20%" : "everything"} of our chance.`),
  pick.rating?.realistic > 0 && pick.rating.value < 0 && h("p", {}, "On its own, our forecast says that this bet loses money. The profit depends on the other sources being right."),
  startNote(pick), factorChart(pick.factors));

export const beforeYouBet = (pick, books, ...more) => h("section", { class: "stack tight" }, h("h3", {}, "Before you bet"),
  whereToLook(pick), covering(pick, books),
  h("details", { "data-id": "stake" }, h("summary", {}, "What you could win"), stakes(pick.price, pick.rating)),
  pick.rating.recommended && h("details", { "data-id": "score" }, h("summary", {}, "How the score was made"), parts(pick.rating)),
  moreNumbers(pick), ...more);

/* `also` are the other picks on the same player, and `choose` opens one of them. */
export function pickDetails(pick, game, add, books, also = [], choose) {
  const name = books.find((book) => book.key === pick.book)?.name || pick.book;
  const chart = h("div", { class: "loading" });
  if (STATS[pick.market]) {
    loadPlayer(pick.game_id, pick.player_id, pick.expected)
      .then((data) => fill(chart, explorer(data, pick)))
      .catch((error) => fill(chart, notice("bad", "warning", error.message)))
      .finally(() => chart.classList.remove("loading"));
  }
  return h("article", { class: "details" },
    h("div", { class: "details-head" }, h("div", {}, h("h2", {}, pick.label), h("p", { class: "quiet" }, game)), h("div", { class: "ringed" }, ring(pick.chance, 1 / pick.price, pick.rating.recommended), help("chances"))),
    verdict(pick, name),
    h("div", { class: "row wrap start-row" }, button("filled", "Add to my bet", () => add(pick), "add"),
      button("tonal", "I placed this", () => writeDown([{ ...pick, stake: settings.stake || 10 }], books), "check")),
    also.length > 0 && h("div", { class: "stack tight" }, h("p", { class: "quiet" }, "Also picks on this player. Bets on the same stat often win or lose together, so choose one for each stat."),
      h("div", { class: "chips" }, also.map((other) => h("button", { type: "button", class: "chip", onclick: () => choose(other) }, dot(STATS[other.market].color), `${capital(statBet(other))}, ${signed(other.rating.realistic)}%`)))),
    others(pick),
    STATS[pick.market] ? [h("h3", {}, "His games, and other lines"), chart]
      : h("p", { class: "quiet" }, "This is a bet on the whole game, so there is no chart of one player's past games. We show these bets with everything we know, but they are not picks yet, because our forecast of game results was not better than the sportsbooks'."),
    forecast(pick),
    beforeYouBet(pick, books));
}

// The strongest facts as bars around the middle. Point at one to read what it means.
function factorChart(factors) {
  const found = factors.filter((factor) => Math.abs(factor.effect) >= 0.0005).sort((a, b) => Math.abs(b.effect) - Math.abs(a.effect));
  if (!found.length) return h("p", { class: "quiet" }, "Nothing out of the ordinary tonight.");
  const largest = Math.max(0.03, Math.abs(found[0].effect));
  const rest = "Green helps this bet, red is against it. Point at a row, or tap it, to read what it means.";
  const readout = h("p", { class: "readout", "aria-live": "polite" }, rest);
  const row = (factor) => {
    const tell = () => { readout.textContent = `${factor.name}: ${MEANING[factor.name].toLowerCase()}.`; };
    return h("button", { type: "button", class: "factor", onpointerenter: tell, onfocus: tell, onclick: tell }, h("span", {}, factor.name),
      h("span", { class: "effect" }, h("i", { class: factor.effect >= 0 ? "for" : "against", style: { width: percent(Math.abs(factor.effect) / largest / 2, 1) } })),
      h("b", {}, `${signed(factor.effect)}%`));
  };
  return h("div", { class: "factors" }, found.slice(0, 5).map(row), readout,
    found.length > 5 && h("details", {}, h("summary", {}, `${found.length - 5} smaller ones`), h("div", { class: "factors" }, found.slice(5).map(row))));
}
