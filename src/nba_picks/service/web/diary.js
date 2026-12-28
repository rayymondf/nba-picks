// The bets a person really placed. The app settles them and says when one can be covered.
import { help } from "./help.js";
import { STATS, api, button, dayName, dot, fill, h, icon, money, notice, odds, openDialog, percent, say, segments, settings } from "./ui.js";

// Both parts of My bet stand side by side at its top.
export const parts = (current) => segments("My bet", [{ key: "build", name: "Rate a bet" }, { key: "placed", name: "Bets I placed" }], current, (key) => { location.hash = key; });

const ENDINGS = {
  won: { name: "Won", icon: "check" },
  lost: { name: "Lost", icon: "close" },
  tie: { name: "Tie", icon: "info" },
  void: { name: "Cancelled", icon: "info" },
};
// "12,50" is twelve and a half, "1,250" is more than a thousand.
const amount = (text) => {
  const plain = text.replace(/[$\s]/g, "");
  return Number(/^\d{1,3}(,\d{3})+(\.\d*)?$/.test(plain) ? plain.replaceAll(",", "") : plain.replace(",", "."));
};
const signedMoney = (amount) => (amount > 0 ? `+${money(amount)}` : amount < 0 ? `\u2212${money(-amount)}` : money(0));

// Write down one bet, or both sides of a pair, at the price and stake that the app really took.
export function writeDown(bets, books) {
  const names = Object.fromEntries(books.map((book) => [book.key, book.name]));
  const problem = h("div", {});
  const rows = bets.map((bet) => {
    const price = h("input", { value: odds(bet.price), maxlength: "10", inputmode: settings.odds === "decimal" ? "decimal" : "text" });
    const stake = h("input", { value: bet.stake.toFixed(2), maxlength: "9", inputmode: "decimal" });
    return { bet, price, stake };
  });
  let saving = false; // a double click must not write it down twice
  async function save() {
    if (saving) return;
    const list = rows.map(({ bet, price, stake }) => ({ game_id: bet.game_id, market: bet.market, side: bet.side, line: bet.line, player_id: bet.player_id ?? null, book: bet.book, label: bet.label,
      // What is shown is rounded, so an untouched price is sent as it was.
      price: price.value === odds(bet.price) ? bet.price.toFixed(5) : price.value.trim().replace("\u2212", "-"), stake: amount(stake.value) }));
    if (list.some((each) => !(each.stake > 0 && each.stake <= 100000))) return fill(problem, notice("bad", "warning", "Type how much you bet, such as 10 or 12.50."));
    saving = true;
    try {
      await api("diary", { bets: list });
    } catch (error) {
      saving = false;
      return fill(problem, notice("bad", "warning", error.message));
    }
    document.getElementById("dialog").close();
    say(list.length > 1 ? "Both bets are written down." : "Your bet is written down.");
    if (location.hash === "#placed") dispatchEvent(new Event("redraw"));
    else location.hash = "placed";
  }
  openDialog(bets.length > 1 ? "I placed these bets" : "I placed this bet", h("div", { class: "stack" },
    h("p", {}, "This only writes it down here. It places nothing at a sportsbook. Type the price and the stake that your app accepted."),
    rows.map(({ bet, price, stake }) => h("section", { class: "stack tight" }, h("h3", {}, bet.label), h("p", { class: "quiet" }, `At ${names[bet.book]}`),
      h("div", { class: "two-fields" }, h("label", { class: "field" }, h("span", {}, "Price"), price), h("label", { class: "field" }, h("span", {}, "Stake in dollars"), stake)))),
    problem, button("filled wide", "Save", save, "check")));
}

function row(bet, names, books) {
  const started = new Date(bet.commence_time) <= Date.now();
  const end = ENDINGS[bet.result] || (started ? { name: "Game on", icon: "schedule" } : { name: "Waiting", icon: "schedule" });
  const cover = bet.covers.find((each) => settings.books.includes(each.book)); // the best price comes first
  const other = cover && { ...bet, ...cover, label: bet.label.replace(`${bet.side} ${bet.line}`, `${cover.side} ${cover.line}`) };
  return h("li", { class: `ending ${bet.result || "waiting"}` },
    h("span", { class: "outcome" }, icon(end.icon), end.name),
    h("div", {}, h("strong", {}, dot(STATS[bet.market]?.color), bet.label),
      h("p", { class: "quiet" }, `${money(bet.stake)} at ${names[bet.book] || bet.book}, ${odds(bet.price)}. `, bet.actual !== null && STATS[bet.market] && !STATS[bet.market].yesNo ? `Finished with ${bet.actual}.` : bet.result === "void" ? "He did not play." : ""),
      bet.covered > 0 && !bet.result && h("p", { class: "quiet" }, bet.covered === 1 ? "You also hold the other side." : `You hold the other side for ${percent(bet.covered)} of it.`),
      cover && h("div", { class: "stack tight" }, h("p", {}, h("strong", {}, "You can cover it now: "), `bet ${money(cover.stake)} on ${cover.side} ${cover.line} at ${names[cover.book]} (${odds(cover.price)}). Once both bets stand, about `,
        h("strong", {}, `${money(cover.profit)} profit`), " is locked in, whether he goes over or under."),
      h("p", { class: "quiet" }, [cover.far_above ? `${names[cover.book]} pays far more than the others on this, so its price may be old or a mistake.` : "", cover.ontario_price ? "" : `${names[cover.book]}'s price may come from outside Ontario.`, "Check it in the app first."].filter(Boolean).join(" ")),
      button("tonal", "I placed the other side", () => writeDown([other], books)))),
    h("div", { class: "ending-price" }, h("span", { class: bet.profit > 0 ? "up" : "" }, bet.profit === null ? "" : signedMoney(bet.profit)),
      h("span", { class: "quiet" }, bet.profit === null ? `Wins ${money(bet.stake * (bet.price - 1))}` : "")),
    h("button", { type: "button", class: "icon-button", "aria-label": `Remove ${bet.label}`, onclick: () => {
      openDialog("Remove this bet?", h("div", { class: "stack" }, h("p", {}, `${bet.label}, ${money(bet.stake)} at ${names[bet.book] || bet.book}. This only takes it off this list. A bet at the sportsbook stays.`),
        button("filled", "Remove", async () => {
          try { await api(`diary/${bet.id}/remove`, {}); } catch (error) { say(error.message); }
          document.getElementById("dialog").close();
          dispatchEvent(new Event("redraw"));
        }, "delete")));
    } }, icon("delete")));
}

// Results can arrive while no price changes, so an open list looks for them itself.
let shown = "";
const endings = (bets) => bets.map((bet) => `${bet.id}${bet.result}`).join();
placedScreen.tick = async () => {
  if (!shown.includes("null")) return;
  const { bets } = await api("diary");
  if (endings(bets) !== shown && !document.getElementById("dialog").open) dispatchEvent(new Event("redraw"));
};

export async function placedScreen(status) {
  const names = Object.fromEntries(status.books.map((book) => [book.key, book.name]));
  const { bets, settled, staked, profit } = await api("diary");
  shown = endings(bets);
  const days = [...new Set(bets.map((bet) => bet.day))];
  const open = bets.filter((bet) => bet.result === null);
  const content = h("div", { class: "stack" }, parts("placed"),
    !bets.length ? h("div", { class: "empty" }, h("h2", {}, "No bets written down yet"),
      h("p", {}, "When you have placed a bet, open it on Today or Both sides and press “I placed this”. The app then settles it after the game, adds up what you won or lost, and says when you can cover it at another sportsbook."))
      : [h("section", { class: "card hero-card stack tight" }, h("h2", {}, "Your money", help("diary")),
        h("p", { class: "figure" }, h("strong", {}, settled ? signedMoney(profit) : "No result yet"), h("span", {}, settled ? `on ${money(staked)} bet, over ${settled} finished ${settled === 1 ? "bet" : "bets"}` : "A bet is settled soon after its game")),
        open.length > 0 && h("p", { class: "quiet" }, `${open.length} still open, with ${money(open.reduce((total, bet) => total + bet.stake, 0))} on ${open.length === 1 ? "it" : "them"}.`)),
      days.map((day) => h("section", { class: "card stack tight" }, h("h2", {}, dayName(day)),
        h("ul", { class: "endings placed" }, bets.filter((bet) => bet.day === day).map((bet) => row(bet, names, status.books)))))]);
  return { title: "Bets I placed", subtitle: "Your own list. The app never places a bet itself.", content };
}
