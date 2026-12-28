// Every forecast against what happened, then the picks that passed every rule.
import { calibration, columns, meter, versus } from "./charts.js";
import { fact } from "./details.js";
import { help } from "./help.js";
import { betName, whoOf } from "./picks.js";
import { STATS, api, button, capital, dayName, dot, fill, grade, h, icon, notice, odds, percent, segments, shortDay, signed } from "./ui.js";

const NEEDED = 300;
const NIGHTS = 14;
const AT_ONCE = 12; // picks shown before asking for more
const ENDINGS = {
  won: { name: "Won", icon: "check" },
  lost: { name: "Lost", icon: "close" },
  tie: { name: "Tie", icon: "info" },
  void: { name: "Cancelled", icon: "info" },
  waiting: { name: "Waiting", icon: "schedule" },
};
// The rules are saved by a short name. Here they say what was wrong with the bet.
const BROKEN = {
  "Last 6 hours": "Chosen more than 6 hours before the game",
  "Realistic return": "Returns less than 4%",
  "40% chance": "Wins less than 40% of the time",
  "70% chance": "Wins more than 70% of the time, which was mostly a trap",
  "Two other sportsbooks": "Only one other price source",
  "Within 12 points": "More than 12 points from the others' chance",
  "Same view of the game": "We see the whole game very differently",
  "15 minutes": "Under 15 minutes expected",
  "15 games": "Under 15 games this season",
  "Not his first game back": "First game back after a long absence",
  "Not questionable": "Listed as questionable",
};
const ending = (pick) => pick.result || "waiting";
const range = (value, error) => (value === null ? "Not yet" : `${signed(value)}%${error ? ` \u00b1 ${(error * 200).toFixed(1)}` : ""}`);

function against(accuracy) {
  if (accuracy.gain === null) return "There were no sportsbook prices to compare with.";
  if (!accuracy.gain_error) return `${accuracy.gain > 0 ? "Our" : "The sportsbooks'"} chances have been closer so far, but this is too few games to judge.`;
  if (Math.abs(accuracy.gain) < 2 * accuracy.gain_error) return "Too close to call against the sportsbooks so far.";
  return accuracy.gain > 0 ? "Our chances have been closer to what happened than the sportsbooks'." : "The sportsbooks' chances have been closer to what happened than ours.";
}

function surprise({ market, expected, line, actual }) {
  const name = STATS[market].name.toLowerCase();
  if (STATS[market].yesNo) return `We gave a ${name} a ${percent(expected)} chance. It ${actual ? "happened" : "didn't happen"}.`;
  return `We expected ${expected.toFixed(1)} ${name} against a line of ${line}. The result was ${actual}.`;
}

function night(day, accuracy) {
  const expected = accuracy.expected_right / accuracy.lines;
  const share = accuracy.right / accuracy.lines;
  return [h("p", { class: "figure" }, h("strong", {}, `${accuracy.right} of ${accuracy.lines}`), h("span", {}, "players' lines ended on the side we thought more likely")),
    h("p", { class: "quiet" }, `That is ${percent(share)}. Our chances said to expect ${percent(expected)}. Our forecast was off by ${accuracy.miss.toFixed(1)} on average, and the sportsbooks' line by ${accuracy.line_miss.toFixed(1)}.`)];
}

function forecasts(results) {
  const { total } = results;
  if (!total) {
    return h("section", { class: "card hero-card" }, h("h2", {}, "No results yet"),
      h("p", {}, `${results.waiting} forecasts are saved and waiting for their games to finish. They are checked here within minutes of the final whistle.`));
  }
  const days = Object.entries(results.days);
  const [lastDay, last] = days[days.length - 1];
  const body = h("div", { class: "stack tight" });
  const lately = shortDay(lastDay);
  const show = (which) => fill(body, which === "last" ? night(lastDay, last) : night("", total));
  show("last");
  return [
    h("section", { class: "card hero-card" }, h("div", { class: "row wrap" }, h("h2", {}, dayName(lastDay)),
      segments("Period", [{ key: "last", name: lately }, { key: "all", name: "All so far" }], "last", show)), body,
      h("p", {}, against(total), help("closer")),
      total.gain !== null && versus(total.gain, total.gain_error, 0.1)),
    h("section", { class: "card" }, h("h2", {}, "Each night"),
      columns(days.map(([day, each]) => ({ value: each.right / each.lines, on: each.right >= each.expected_right, label: days.length < 9 ? shortDay(day) : "",
        text: `${shortDay(day)}: ${each.right} of ${each.lines} right, ${percent(each.expected_right / each.lines)} expected` })),
      { most: 0.8, line: 0.5, lineText: "coin toss", name: "Share of lines we had right each night", rest: "Blue nights did at least as well as our chances said." })),
    h("section", { class: "card" }, h("h2", {}, "Are the chances honest?", help("honest")), calibration(results.bands)),
    h("section", { class: "card" }, h("h2", {}, "By stat"), h("ul", { class: "meters" }, Object.entries(results.markets).map(([market, each]) =>
      meter([dot(STATS[market].color), STATS[market].name], each.right / each.lines, `${percent(each.right / each.lines)} of ${each.lines}`, STATS[market].color, each.expected_right / each.lines))),
      h("p", { class: "quiet" }, "The mark on each bar is what our chances said to expect.")),
    h("section", { class: "card" }, h("h2", {}, "When we disagree with the sportsbooks", help("trust")),
      h("p", {}, `When our chance differs from theirs, the truth has been about ${percent(results.trust.all.share)} of the way from theirs to ours. Our picks go 20% of the way, which did best on past prices. This shows if that still fits.`),
      h("ul", { class: "meters" }, Object.entries(results.trust).filter(([market]) => market !== "all").map(([market, each]) =>
        meter([dot(STATS[market].color), STATS[market].name], each.share, `${percent(each.share)} ± ${percent(each.error)}`, STATS[market].color, results.trust.all.share))),
      h("p", { class: "quiet" }, "The first value, 39%, came from 6,881 past lines. Each night moves it a little, so one lucky night cannot change much. The mark is all stats together.")),
    results.surprises.length > 0 && h("section", { class: "card" }, h("h2", {}, `Biggest surprises, ${lately}`),
      h("ul", { class: "surprises" }, results.surprises.map((each) => h("li", {}, dot(STATS[each.market].color),
        h("div", {}, h("strong", {}, each.player), h("p", { class: "quiet" }, surprise(each))))))),
  ];
}

function result(pick) {
  if (pick.actual === null) return pick.result === "void" ? "Did not play" : "No result yet";
  if (STATS[pick.market]?.yesNo) return pick.actual ? "It happened" : "It didn't happen";
  return `Finished with ${pick.actual}`;
}

function finished(pick, books) {
  const { name, icon: symbol } = ENDINGS[ending(pick)];
  return h("li", { class: `ending ${ending(pick)}` },
    h("span", { class: "outcome" }, icon(symbol), name),
    h("div", {}, h("strong", {}, whoOf(pick)), h("p", {}, dot(STATS[pick.market]?.color), betName(pick)),
      h("p", { class: "quiet" }, `${result(pick)}. We gave it ${percent(pick.chance)}.`)),
    h("div", { class: "ending-price" }, h("span", {}, odds(pick.price)), h("span", { class: "quiet" }, books[pick.book] || pick.book)),
    grade({ ...pick, recommended: true }));
}

// Every pick of one night, so that the totals above can be checked by hand.
function everyPick(first, books) {
  const list = h("ul", { class: "endings" });
  const words = h("p", { class: "quiet" });
  const filter = h("div", {});
  const more = h("div", {});
  let page = first;
  let which = "all";
  let shown = AT_ONCE;

  function show() {
    const count = (key) => page.picks.filter((pick) => ending(pick) === key).length;
    const wanted = page.picks.filter((pick) => which === "all" || ending(pick) === which);
    const settled = page.picks.filter((pick) => ["won", "lost"].includes(pick.result));
    const profit = settled.reduce((total, pick) => total + (pick.result === "won" ? pick.price - 1 : -1), 0);
    fill(words, settled.length
      ? `${count("won")} of ${settled.length} won. With $10 on each, that is ${profit < 0 ? "a loss" : "a profit"} of $${Math.abs(profit * 10).toFixed(0)} on $${settled.length * 10}.`
      : "These games have not finished yet.");
    fill(filter, segments("Result", [{ key: "all", name: `All ${page.picks.length}` },
      ...Object.entries(ENDINGS).filter(([key]) => count(key)).map(([key, { name }]) => ({ key, name: `${name} ${count(key)}` }))], which,
    (key) => { which = key; shown = AT_ONCE; show(); }));
    fill(list, wanted.slice(0, shown).map((pick) => finished(pick, books)));
    fill(more, wanted.length > shown && button("tonal", `Show ${Math.min(AT_ONCE * 2, wanted.length - shown)} more`, () => { shown += AT_ONCE * 2; show(); }));
  }

  async function open(day) {
    try {
      page = await api(`night?day=${day}`);
    } catch (error) {
      return fill(words, error.message);
    }
    which = "all";
    shown = AT_ONCE;
    show();
  }

  show();
  return h("section", { class: "card wide stack tight" },
    h("div", { class: "row wrap" }, h("h2", {}, "Every pick", help("every")),
      h("label", { class: "field night" }, h("span", {}, "Night"),
        h("select", { "data-id": "Night", onchange: (event) => open(event.target.value) },
          [...page.days].reverse().map((day) => h("option", { value: day, selected: day === page.day }, dayName(day)))))),
    words, filter, list, more);
}

// The same picks in parts, side by side, so that a weak part stands out.
function groups(caption, kind, records, names) {
  return h("table", { class: "groups" }, h("caption", {}, caption),
    h("thead", {}, h("tr", {}, [kind, "Won", "Expected", "Return"].map((title) => h("th", { scope: "col" }, title)))),
    h("tbody", {}, records.map(([name, each]) => h("tr", {}, h("th", { scope: "row" }, names[name] || name),
      each.settled ? [h("td", {}, `${each.won} of ${each.settled}`), h("td", {}, each.expected_wins.toFixed(1)), h("td", {}, range(each.roi, each.roi_error))]
        : h("td", { colspan: 3, class: "quiet" }, each.waiting ? `${each.waiting} waiting for a result` : "None yet")))));
}

export async function resultsScreen(status) {
  const names = Object.fromEntries(status.books.map((book) => [book.key, book.name]));
  const [results, record, latest, trial] = await Promise.all([api("results"), api("record"), api("night"), api("rules")]);
  const records = Object.entries(record);
  const [, all] = records[0];
  const content = h("div", { class: "dashboard" }, forecasts(results),
    latest.picks.length > 0 && everyPick(latest, names),
    h("section", { class: "card wide" }, h("h2", {}, !all.enough ? "Picks are still being tested" : capital(all.verdict), help("rules")),
      h("p", {}, !all.enough
        ? `This needs ${NEEDED} players over ${NIGHTS} nights, and has ${all.tests} over ${all.nights}. Several bets on one player on one night count once, because they win or lose together. Until then nobody knows if our picks beat the sportsbooks, so don't bet real money on them.`
        : "Compared with the last price before tip-off, which is the hardest price to beat."),
      h("span", { class: "track big-track" }, h("i", { style: { width: percent(Math.min(1, all.tests / NEEDED, all.nights / NIGHTS), 1) } })),
      all.picks === 0 ? h("p", { class: "quiet" }, "No picks saved yet.") : [
        h("dl", { class: "facts" }, fact("Saved", all.picks), fact("Waiting for a result", all.waiting), fact("Won", `${all.won} of ${all.settled}`), fact("Wins we expected", all.expected_wins.toFixed(1)),
          fact("Return, same stake on each", range(all.roi, all.roi_error)), fact(["Return the last price predicts", help("last")], range(all.closing_value, all.closing_value_error)),
          fact(["Better than the last price", help("close")], all.beat_close === null ? "Not yet" : percent(all.beat_close)), fact("Ties and cancelled", all.ties_and_voids)),
        h("p", { class: "quiet" }, "“The old way to pick” is how the app chose until December 28. It is followed to compare.", help("old"), " “Held back” means bets we follow but do not pick, because past prices do not show that they pay. The number after ± is how far luck alone could move a return."),
        groups("The same picks by group", "Picks", records.slice(1), names)]),
    Object.keys(trial).length > 0 && h("section", { class: "card wide" }, h("h2", {}, "Is each rule worth having?", help("trial")),
      h("p", {}, "These bets are not picks, because one rule held them back. We follow them to test that rule: if they keep doing as well as our picks, it is not helping."),
      groups("Bets held back by one rule", "Why it is not a pick", Object.entries(trial), BROKEN)),
    notice("plain", "info", "Forecasts and picks are saved only while the app is running. Keep it open on game days until the last tip-off."));
  return { title: "Results", subtitle: "Saved before tip-off, checked when the game ends", content };
}
