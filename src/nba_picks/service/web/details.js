// Everything behind one rating: the chances, why, how it scored, and which rules it breaks.
import { meter, ring } from "./charts.js";
import { explorer, loadPlayer } from "./explorer.js";
import { help } from "./help.js";
import { STATS, button, capital, fill, h, money, notice, odds, percent, saveSettings, settings, signed, slider } from "./ui.js";

const FULL = { "Reward": 35, "Risk": 25, "Basketball factors": 15, "Confidence": 15, "Payout against other books": 10 };

export function rules(rating) {
  if (rating.recommended) return notice("good", "check", "Passes every rule", help("rules"));
  return notice("plain", "warning", h("strong", {}, "Not recommended"), help("rules"),
    h("ul", {}, rating.broken.map((rule) => h("li", {}, capital(rule)))));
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

export const parts = (rating) => h("ul", { class: "meters" }, Object.entries(rating.parts).map(([name, points]) =>
  meter(name, points / FULL[name], `${Math.round(points)} of ${FULL[name]}`)));

export const fact = (name, value) => h("div", {}, h("dt", {}, name), h("dd", {}, value));

export function pickDetails(pick, game, add) {
  const { rating } = pick;
  const unit = { h2h: "Expected margin", spreads: "Expected margin", totals: "Expected total", home_total: "Expected points", away_total: "Expected points" }[pick.market] || "We expect";
  const age = pick.price_age_minutes;
  const chart = h("div", { class: "loading" });
  if (STATS[pick.market]) {
    loadPlayer(pick.game_id, pick.player_id, pick.expected)
      .then((data) => fill(chart, explorer(data, pick)))
      .catch((error) => fill(chart, notice("bad", "warning", error.message)))
      .finally(() => chart.classList.remove("loading"));
  }
  return h("article", { class: "details" },
    h("div", { class: "details-head" }, h("div", {}, h("h2", {}, pick.label), h("p", { class: "quiet" }, game)), ring(pick.chance, 1 / pick.price)),
    h("dl", { class: "facts hero" }, fact("Price", odds(pick.price)), fact(["Needs to win", help("needs")], percent(1 / pick.price)), fact(["Realistic return", help("realistic")], rating.realistic === null ? "Unknown" : `${signed(rating.realistic)}%`), fact(["Score", help("score")], `${rating.score} (${rating.grade})`)),
    button("filled", "Add to my bet", () => add(pick), "add"),
    rules(rating),
    h("p", { class: "quiet" }, `By our chance alone this bet returns ${signed(rating.value)}%. ${rating.realistic > rating.value
      ? "The other sportsbooks give it an even better chance than we do, so the realistic return is higher."
      : "Against real prices only about 40% of our edge has held up, so the realistic return is what we go by."}`),
    h("h3", {}, "Why"),
    h("p", { class: "quiet" }, "Points each factor adds to or takes off this bet's chance, compared with an average night."),
    factorList(pick.factors),
    STATS[pick.market] && [h("h3", {}, STATS[pick.market].yesNo ? "Recent games" : "Try other lines"), chart],
    h("h3", {}, "Stake"), stakes(pick.price, rating),
    h("details", {}, h("summary", {}, "How the score was made"), parts(rating)),
    h("details", {}, h("summary", {}, "More numbers"), h("dl", { class: "facts" },
      fact("Our chance", percent(pick.chance, 1)), fact("Cautious chance", percent(pick.cautious, 1)),
      !STATS[pick.market]?.yesNo && fact(unit, pick.expected.toFixed(1)), fact("Best price anywhere", pick.best_price ? odds(pick.best_price) : "Unknown"),
      fact("Price seen", age === null ? "Typed by you" : age < 1 ? "Just now" : `${Math.round(age)} min ago`),
      pick.market_chance !== null && fact("Sportsbooks' chance, for reference only", percent(pick.market_chance)))));
}
