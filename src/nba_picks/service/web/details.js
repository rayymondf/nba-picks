// Everything behind one rating: why, how it scored, and which rules it breaks.
import { capital, chanceBar, h, money, notice, odds, percent, score, settings, signed } from "./ui.js";

const FULL = { "Reward": 35, "Risk": 25, "Basketball factors": 15, "Confidence": 15, "Payout against other books": 10 };

export function rules(rating) {
  if (rating.recommended) return notice("good", "check", "Passes every rule.");
  return notice("plain", "warning", h("strong", {}, "Not recommended"),
    h("ul", {}, rating.broken.map((rule) => h("li", {}, capital(rule)))));
}

export function stake(rating) {
  if (!rating.stake) return null;
  const bankroll = Number(settings.bankroll);
  const amount = bankroll > 0 ? ` (${money(bankroll * rating.stake)})` : "";
  return h("p", {}, `Stake limit: ${percent(rating.stake, 1)} of your bankroll${amount}.`);
}

export function factorList(factors) {
  const largest = Math.max(0.03, ...factors.map((factor) => Math.abs(factor.effect)));
  return h("ul", { class: "factors" },
    [...factors].sort((a, b) => Math.abs(b.effect) - Math.abs(a.effect)).map((factor) =>
      h("li", {},
        h("span", {}, factor.name),
        h("span", { class: "effect" },
          h("span", { class: factor.effect >= 0 ? "for" : "against",
            style: { width: percent(Math.abs(factor.effect) / largest / 2, 1) } })),
        h("span", { class: "points" }, signed(factor.effect)))));
}

export function parts(rating) {
  return h("ul", { class: "parts" },
    Object.entries(rating.parts).map(([name, points]) =>
      h("li", {},
        h("span", {}, name),
        h("span", { class: "track" }, h("span", { class: "fill", style: { width: percent(points / FULL[name], 1) } })),
        h("span", { class: "points" }, `${Math.round(points)} of ${FULL[name]}`))));
}

const fact = (name, value) => h("div", {}, h("dt", {}, name), h("dd", {}, value));

export function pickDetails(pick, game, add) {
  const { rating } = pick;
  const unit = { h2h: "Expected margin", spreads: "Expected margin", totals: "Expected total" }[pick.market] || "Expected";
  const age = pick.price_age_minutes;
  return h("article", { class: "details" },
    h("div", { class: "details-head" }, score(rating),
      h("div", {}, h("h2", {}, pick.label), h("p", { class: "quiet" }, game))),
    chanceBar(pick.chance, pick.price),
    rules(rating),
    stake(rating),
    h("button", { type: "button", class: "button tonal", onclick: () => add(pick) }, "Add to my bet"),
    h("h3", {}, "Why"),
    h("p", { class: "quiet" }, "Points each factor adds to or takes off this bet's chance, compared with an average night."),
    factorList(pick.factors),
    h("h3", {}, "Score"),
    parts(rating),
    h("h3", {}, "Numbers"),
    h("dl", { class: "facts" },
      fact("Price", odds(pick.price)),
      fact("Expected return", `${signed(rating.value)}%`),
      fact("Our chance", percent(pick.chance, 1)),
      fact("Cautious chance", percent(pick.cautious, 1)),
      fact(unit, pick.expected.toFixed(1)),
      fact("Best price anywhere", pick.best_price ? odds(pick.best_price) : "Unknown"),
      fact("Price seen", age === null ? "Typed by you" : age < 1 ? "Just now" : `${Math.round(age)} min ago`)),
    pick.market_chance !== null && h("p", { class: "quiet" },
      `For reference only: sportsbooks' prices put this at ${percent(pick.market_chance)}. It is never used to work out our chance or the score.`));
}
