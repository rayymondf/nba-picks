// How the logged picks have done, with no money involved.
import { api, capital, h, notice, percent, signed } from "./ui.js";

const NEEDED = 300;
const range = (value, error) => (value === null ? "Not yet" : `${signed(value)}%${error ? ` \u00b1 ${(error * 200).toFixed(1)}` : ""}`);
const fact = (name, value) => h("div", {}, h("dt", {}, name), h("dd", {}, value));

export async function recordScreen(status) {
  const names = Object.fromEntries(status.books.map((book) => [book.key, book.name]));
  const records = Object.entries(await api("record"));
  const [, all] = records[0];
  const content = h("div", { class: "record" },
    h("section", { class: "card test" },
      h("h2", {}, all.settled < NEEDED ? "Still being tested" : capital(all.verdict)),
      h("p", {}, all.settled < NEEDED
        ? `${all.settled} of ${NEEDED} picks have a result. Until then nobody knows if the picks beat the sportsbooks, so don't bet real money on them.`
        : "Compared with the last price before tip-off, which is the hardest price to beat."),
      h("div", { class: "track", role: "img", "aria-label": `${all.settled} of ${NEEDED} picks settled` },
        h("div", { class: "fill", style: { width: percent(Math.min(1, all.settled / NEEDED), 1) } }))),
    records.map(([name, record]) => h("section", { class: "card" },
      h("h2", {}, names[name] || name),
      h("dl", { class: "facts" },
        fact("Saved", record.picks), fact("Waiting for a result", record.waiting),
        fact("Won", `${record.won} of ${record.settled}`), fact("Wins we expected", record.expected_wins.toFixed(1)),
        fact("Return at equal stakes", range(record.roi, record.roi_error)),
        fact("Return at the closing price", range(record.closing_value, record.closing_value_error)),
        fact("Took a better price than the close", record.beat_close === null ? "Not yet" : percent(record.beat_close)),
        fact("Ties and cancelled", record.ties_and_voids)))),
    notice("plain", "info", "Picks are saved only while the app is running. Keep it open on game days until the last tip-off."));
  return { title: "Track record", subtitle: "Every pick is saved before tip-off and graded after", content };
}
