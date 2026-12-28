// Everything behind one rating: the chances, why, how it scored, and which rules it breaks.
import { cover } from "./both.js";
import { meter, ring } from "./charts.js";
import { writeDown } from "./diary.js";
import { explorer, loadPlayer } from "./explorer.js";
import { help } from "./help.js";
import { STATS, button, fill, h, icon, money, notice, odds, percent, saveSettings, settings, signed, slider, whyNot } from "./ui.js";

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

export function pickDetails(pick, game, add, books) {
  const { rating } = pick;
  const chart = h("div", { class: "loading" });
  if (STATS[pick.market]) {
    loadPlayer(pick.game_id, pick.player_id, pick.expected)
      .then((data) => fill(chart, explorer(data, pick, undefined, true)))
      .catch((error) => fill(chart, notice("bad", "warning", error.message)))
      .finally(() => chart.classList.remove("loading"));
  }
  return h("article", { class: "details" },
    h("div", { class: "details-head" }, h("div", {}, h("h2", {}, pick.label), h("p", { class: "quiet" }, game)), ring(pick.chance, 1 / pick.price, rating.recommended)),
    rules(rating),
    decisive(pick),
    h("div", { class: "row wrap start-row" }, button("filled", "Add to my bet", () => add(pick), "add"),
      button("tonal", "I placed this", () => writeDown([{ ...pick, stake: settings.stake || 10 }], books), "check")),
    whereToLook(pick),
    covering(pick, books),
    sources(pick),
    startNote(pick),
    h("h3", {}, `What moves our own ${percent(pick.own_chance)}`, help("factors")),
    reasons(pick.factors),
    STATS[pick.market] && [h("h3", {}, STATS[pick.market].yesNo ? "Recent games" : "Recent games and other lines"), chart],
    h("h3", {}, "Stake"), stakes(pick.price, rating),
    h("details", {}, h("summary", {}, "Every factor"), factorList(pick.factors)),
    rating.recommended && h("details", {}, h("summary", {}, "How the score was made"), parts(rating)),
    moreNumbers(pick));
}
