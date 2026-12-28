// Everything behind one rating: the chances, why, how it scored, and which rules it breaks.
import { cover } from "./both.js";
import { lineup, meter, ring } from "./charts.js";
import { writeDown } from "./diary.js";
import { explorer, loadPlayer } from "./explorer.js";
import { help } from "./help.js";
import { STATS, api, button, fill, h, icon, money, notice, odds, percent, saveSettings, settings, signed, slider, whyNot } from "./ui.js";

const FULL = { "Return": 70, "Chance of winning": 30 };

export const likely = (start) => (start > 0.97 ? "We are almost sure that he starts"
  : start < 0.03 ? "We are almost sure that he comes off the bench"
    : `We give him a ${percent(start)} chance to start`);

function rules(rating) {
  if (rating.recommended) return notice("good", "check", h("strong", {}, "Our pick"), help("rules"), h("p", {}, "It passes every rule. That is no promise that it wins."));
  return notice("plain", "warning", h("strong", {}, "Not a pick: we advise against this bet"), help("rules"), whyNot(rating));
}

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

export function factorList(factors) {
  const largest = Math.max(0.03, ...factors.map((factor) => Math.abs(factor.effect)));
  return h("ul", { class: "factors" },
    factors.filter((factor) => Math.abs(factor.effect) >= 0.0005).sort((a, b) => Math.abs(b.effect) - Math.abs(a.effect)).map((factor) =>
      h("li", {}, h("span", {}, factor.name),
        h("span", { class: "effect" }, h("i", { class: factor.effect >= 0 ? "for" : "against", style: { width: percent(Math.abs(factor.effect) / largest / 2, 1) } })),
        h("b", {}, signed(factor.effect)))));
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

// The strongest reasons on each side, then everything for who wants to know.
export function reasons(factors) {
  const strong = factors.filter((factor) => Math.abs(factor.effect) >= 0.005).sort((a, b) => Math.abs(b.effect) - Math.abs(a.effect));
  const side = (title, sign) => {
    const found = strong.filter((factor) => factor.effect * sign > 0).slice(0, 3);
    return h("div", {}, h("h4", {}, title), found.length ? h("ul", { class: "reasons" }, found.map((factor) => h("li", { class: sign > 0 ? "helps" : "hurts" },
      h("div", {}, h("strong", {}, factor.name), h("p", { class: "quiet" }, MEANING[factor.name])), h("b", {}, `${signed(factor.effect)}%`))))
      : h("p", { class: "quiet" }, "Nothing that matters."));
  };
  // "Points" would be read as points scored, so the effect on the chance is written as a percentage.
  return h("div", { class: "stack tight" }, h("p", { class: "quiet" }, "How much each fact about tonight adds to our own number or takes off it, compared with an ordinary night."),
    h("div", { class: "sides" }, side("For this bet", 1), side("Against it", -1)));
}

export const parts = (rating) => h("ul", { class: "meters" }, Object.entries(rating.parts).map(([name, points]) =>
  meter(name, points / FULL[name], `${Math.round(points)} of ${FULL[name]}`)));

export const fact = (name, value) => h("div", {}, h("dt", {}, name), h("dd", {}, value));

// These parts are the same on Today and on My bet, so that a bet is explained once and in one way.

export function decisive({ price, chance, rating }, one = "bets") {
  const needed = 1 / price;
  const checked = rating.realistic !== null;
  return [
    h("dl", { class: "facts hero" }, fact("Price", odds(price)), fact(["Needs to win", help("needs")], percent(needed)),
      fact([rating.recommended ? "Realistic return" : "Return, if the chance is right", help("realistic")], checked ? `${signed(rating.realistic)}%` : "Unknown"), rating.recommended && fact(["Score", help("score")], `${rating.score} (${rating.grade})`)),
    h("p", {}, `Of 100 ${one} like this, ${checked ? "we expect" : "our own numbers expect"} about ${Math.round(100 * chance)} to win. At this price ${Math.ceil(100 * needed)} must win, or you lose money over time.`)];
}

export function whereToLook({ market, side, line, both_sides }) {
  const stat = STATS[market];
  if (!stat || stat.yesNo) return null;
  const number = side === "over" ? Math.floor(line) + 1 : Math.ceil(line) - 1;
  return h("p", { class: "quiet" }, `It wins with ${number} or ${side === "over" ? "more" : "fewer"}. `, both_sides
    ? "In your betting app, open the game, then the player props, and look for the list with both over and under, often called \u201cO/U\u201d."
    : `This line is not in the usual over and under list. In your betting app, open the game, then the player props, and look for ${side === "over" ? `\u201c${number}+ ${stat.name.toLowerCase()}\u201d or ` : ""}\u201calternate\u201d lines.`);
}

// How to take the risk out of the bet, when another sportsbook pays enough on the other side.
export function covering(pick, books) {
  const area = h("div", { class: "covered" });
  if (STATS[pick.market] && !STATS[pick.market].yesNo) cover(pick, books).then((found) => found && fill(area, found)).catch(() => {}); // only an extra
  return area;
}

export function sources(pick) {
  const { rating } = pick;
  const needed = 1 / pick.price;
  const checked = pick.others_chance !== null;
  return h("section", { class: "stack tight" }, h("h3", {}, "Where the chance comes from", help("chance")),
    h("ul", { class: "meters" },
      checked && meter(pick.others === 1 ? pick.judges[0] : `${pick.others} other sources`, pick.others_chance, percent(pick.others_chance, 1)),
      meter("Our own numbers", pick.own_chance, percent(pick.own_chance, 1), undefined, checked ? undefined : needed),
      checked && meter("Together", pick.chance, percent(pick.chance, 1), undefined, needed)),
    checked ? h("p", { class: "quiet" }, `Together, the others count for 80% and our own numbers for 20%. The mark is ${percent(needed, 1)}, what this price needs to break even.`)
      : h("p", { class: "quiet" }, "Nobody else has a price close to this bet right now, so nothing confirms our own numbers."),
    checked && pick.others > 1 && h("p", { class: "quiet" }, `The other sources: ${pick.judges.join(", ")}.`),
    checked && rating.realistic > 0 && rating.value < 0 && h("p", {}, `Our own numbers alone say this bet loses ${Math.abs(100 * rating.value).toFixed(1)}%. The profit depends on the others being right.`));
}

export const startNote = ({ start }) => start !== null && start !== undefined
  && h("p", { class: "quiet start" }, icon("info"), h("span", {}, `His team has not named its starting five yet. ${likely(start)}, and that is in our numbers.`));

export function moreNumbers(pick) {
  const unit = { h2h: "Expected margin", spreads: "Expected margin", totals: "Expected total", home_total: "Expected points", away_total: "Expected points" }[pick.market] || "We expect";
  const age = pick.price_age_minutes;
  return h("details", { "data-id": "more numbers" }, h("summary", {}, "More numbers"), h("dl", { class: "facts" },
    fact("Return at our own chance alone", `${signed(pick.rating.value)}%`),
    !STATS[pick.market]?.yesNo && fact(unit, pick.expected.toFixed(1)), fact("Best price anywhere", pick.best_price ? odds(pick.best_price) : "Unknown"),
    fact("Price seen", age === null ? "Typed by you" : age < 1 ? "Just now" : `${Math.round(age)} min ago`)));
}

// The reason for the bet: this price against what everybody else thinks.
export function compared(pick, name) {
  const needed = 1 / pick.price;
  const area = h("div", { class: "loading" });
  const question = new URLSearchParams({ game: pick.game_id, market: pick.market, side: pick.side, player: pick.player_id, line: pick.line });
  api(`opinions/${pick.book}?${question}`).then((others) => {
    const rows = others.map((each) => ({ name: each.name, chance: each.chance, note: each.line === pick.line ? odds(each.price) : `has ${each.line}`,
      text: each.line === pick.line ? `${each.name} pays ${odds(each.price)}. Without its cut, that means ${percent(each.chance, 1)}.`
        : `${each.name} pays ${odds(each.price)} for ${pick.side} ${each.line}. For ${pick.line} that means ${percent(each.chance, 1)}.` }));
    fill(area, lineup([...rows,
      { name: "Our forecast", chance: pick.own_chance, kind: "own", text: `Our forecast from basketball stats and news, without prices: ${percent(pick.own_chance, 1)}.` },
      { name: "Our chance", chance: pick.chance, kind: "total", text: `${percent(pick.chance, 1)}: 80% what the others think, 20% our forecast.` }],
    needed, `${name} needs ${percent(needed, 1)}`));
  }).catch((error) => fill(area, notice("bad", "warning", error.message))).finally(() => area.classList.remove("loading"));
  return area;
}

function because(pick, name) {
  const { rating } = pick;
  const needed = 1 / pick.price;
  const price = `At ${odds(pick.price)} this bet must win ${percent(needed, 1)} of the time to break even. We give it ${percent(pick.chance, 1)}.`;
  if (rating.recommended) return notice("good", "check", h("strong", {}, `Our pick: ${name} pays more than this bet is worth`), help("rules"), h("p", {}, `${price} So about ${100 - Math.round(100 * pick.chance)} of 100 bets like this still lose.`));
  return notice("plain", "warning", h("strong", {}, "Not a pick: we advise against this bet"), help("rules"), h("p", {}, price), whyNot(rating));
}

export function pickDetails(pick, game, add, books) {
  const { rating } = pick;
  const name = books.find((book) => book.key === pick.book)?.name || pick.book;
  const stat = STATS[pick.market];
  const chart = h("div", { class: "loading" });
  if (stat) {
    loadPlayer(pick.game_id, pick.player_id, pick.expected)
      .then((data) => fill(chart, explorer(data, pick)))
      .catch((error) => fill(chart, notice("bad", "warning", error.message)))
      .finally(() => chart.classList.remove("loading"));
  }
  const checked = pick.others_chance !== null;
  return h("article", { class: "details" },
    h("div", { class: "details-head" }, h("div", {}, h("h2", {}, pick.label), h("p", { class: "quiet" }, game)), ring(pick.chance, 1 / pick.price, rating.recommended)),
    because(pick, name),
    h("dl", { class: "facts hero three" }, fact(`Price at ${name}`, odds(pick.price)),
      fact([checked ? "Realistic return" : "Return, if we are right", help("realistic")], `${signed(rating.realistic ?? rating.value)}%`),
      rating.recommended && fact(["Score", help("score")], `${rating.score} (${rating.grade})`)),
    h("div", { class: "row wrap start-row" }, button("filled", "Add to my bet", () => add(pick), "add"),
      button("tonal", "I placed this", () => writeDown([{ ...pick, stake: settings.stake || 10 }], books), "check")),
    pick.player_id && checked && h("section", { class: "stack tight" }, h("h3", {}, "What everybody else thinks", help("chance")),
      h("p", { class: "quiet" }, "The chance that this bet wins, by each source. Right of the line is in your favour."), compared(pick, name)),
    stat && [h("h3", {}, "How he has played, and other lines"), chart],
    h("h3", {}, "What our forecast looked at", help("factors")),
    h("p", { class: "quiet" }, `Our forecast alone gives this bet ${percent(pick.own_chance)}. It counts for ${checked ? "20%" : "everything"} of our chance.`),
    startNote(pick),
    factorChart(pick.factors),
    h("h3", {}, "Before you bet"),
    whereToLook(pick),
    covering(pick, books),
    h("details", {}, h("summary", {}, "What you could win"), stakes(pick.price, rating)),
    rating.recommended && h("details", {}, h("summary", {}, "How the score was made"), parts(rating)),
    moreNumbers(pick));
}

// The strongest facts as bars around the middle. Point at one to read what it means.
export function factorChart(factors) {
  const found = factors.filter((factor) => Math.abs(factor.effect) >= 0.0005).sort((a, b) => Math.abs(b.effect) - Math.abs(a.effect));
  if (!found.length) return h("p", { class: "quiet" }, "Nothing out of the ordinary tonight.");
  const largest = Math.max(0.03, Math.abs(found[0].effect));
  const rest = "Green helps this bet, red is against it. Point at a row to read what it means.";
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
