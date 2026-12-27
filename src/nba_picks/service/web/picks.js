// The day's best bets at one sportsbook, with the full reasoning beside or over the list.
import { add } from "./build.js";
import { pickDetails } from "./details.js";
import { api, capital, chanceBar, chips, dayName, h, icon, matchup, notice, odds, openDialog, percent, saveSettings, score, settings, signed } from "./ui.js";

const wide = matchMedia("(min-width: 1100px)");
const keyOf = (pick) => [pick.game_id, pick.market, pick.side, pick.line, pick.player_id].join("|");

export async function picksScreen(status, games) {
  const free = status.books.filter((book) => !book.typed_only);
  const mine = free.filter((book) => settings.books.includes(book.key));
  const shown = mine.length ? mine : free;
  const book = shown.find((each) => each.key === settings.book) || shown[0];
  const page = await api(`picks/${book.key}`);
  const matchups = new Map(games.map((game) => [game.game_id, matchup(game)]));
  const pane = h("aside", { class: "pane", "aria-label": "Selected pick" });
  const cards = [];

  function select(pick, card, asked = true) {
    const details = () => pickDetails(pick, matchups.get(pick.game_id), add);
    if (wide.matches) {
      cards.forEach((other) => other.setAttribute("aria-current", String(other === card)));
      pane.replaceChildren(details());
      pane.scrollTop = 0;
    } else if (asked) openDialog("Pick details", details(), true);
    if (asked) settings.open = keyOf(pick);
  }

  function whyNot(broken) {
    // The bar at the top already covers a problem that every pick has.
    const own = broken.filter((rule) => !rule.startsWith("last night"));
    const [first, ...rest] = own.length ? own : broken;
    return h("span", { class: "why-not" }, icon("warning"),
      h("span", {}, capital(first), rest.length > 0 && `, and ${rest.length} more`));
  }

  function pickCard(pick) {
    const card = h("button", { type: "button", class: "card", onclick: () => select(pick, card) },
      score(pick.rating),
      h("span", { class: "card-text" },
        h("span", { class: "title" }, pick.label),
        h("span", { class: "quiet" }, matchups.get(pick.game_id))),
      h("span", { class: "price" }, odds(pick.price),
        h("span", { class: "quiet" }, `${signed(pick.rating.value)}% return`)),
      chanceBar(pick.chance, pick.price),
      !pick.rating.recommended && whyNot(pick.rating.broken));
    card.pick = pick;
    cards.push(card);
    return card;
  }

  const parlayCard = (parlay) => h("div", { class: "card parlay" }, score(parlay.rating),
    h("ul", { class: "card-text legs" }, parlay.legs.map((leg) => h("li", {}, leg.label, " ", h("span", { class: "quiet" }, odds(leg.price))))),
    h("span", { class: "price" }, odds(parlay.legs.reduce((total, leg) => total * leg.price, 1)),
      h("span", { class: "quiet" }, `${signed(parlay.rating.value)}% return`)),
    chanceBar(parlay.legs.reduce((total, leg) => total * leg.chance, 1),
      parlay.legs.reduce((total, leg) => total * leg.price, 1)));

  const list = h("div", { class: "list" },
    chips("Sportsbook", shown, (key) => key === book.key, (key) => {
      saveSettings({ book: key });
      dispatchEvent(new Event("redraw"));
    }),
    !book.ontario_price && notice("plain", "info",
      `${book.name}'s prices here may come from outside Ontario. Check the price in your app before you use it.`),
    page.picks.length
      ? [h("h2", {}, "Top picks"), page.picks.map(pickCard)]
      : h("div", { class: "empty" }, h("h2", {}, "No picks pass every rule right now"),
        h("p", {}, page.rated
          ? `${page.rated} bets at ${book.name} were checked. The closest are below, with what holds each one back.`
          : `${book.name} has no prices up for these games yet. They usually appear on game day.`)),
    page.parlays.length > 0 && [h("h2", {}, "Top parlays"), page.parlays.map(parlayCard)],
    page.closest.length > 0 && [h("h2", {}, page.picks.length ? "Other high scores" : "Closest"), page.closest.map(pickCard)]);

  const open = cards.find((card) => keyOf(card.pick) === settings.open) || cards[0];
  if (open) select(open.pick, open, false);
  return { title: "Top picks", subtitle: dayName(page.day), content: h("div", { class: "two-pane" }, list, cards.length > 0 && pane) };
}
