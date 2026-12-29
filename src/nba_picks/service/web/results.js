// Every forecast against what happened, then the picks that passed every rule.
import { PAIRS, PICKS, added, calendar, dollars, opening } from "./calendar.js";
import { calibration, columns, meter, versus } from "./charts.js";
import { fact } from "./details.js";
import { help } from "./help.js";
import { betName, whoOf } from "./picks.js";
import { STATS, api, button, capital, dayName, dot, fill, grade, h, icon, marketName, notice, odds, percent, redraw, segments, settings, shortDay, signed, time } from "./ui.js";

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
// How the two bets of a pair ended together.
const PAIR_ENDINGS = {
  made: { name: "Made money", icon: "check", look: "won" },
  lost: { name: "Lost money", icon: "close", look: "lost" },
  waiting: { name: "Waiting", icon: "schedule" },
  void: { name: "Cancelled", icon: "info" },
  unknown: { name: "Not counted", icon: "info" },
};
// The rules are saved by a short name. Here they say what was wrong with the bet.
const BROKEN = {
  "Last 6 hours": "Chosen more than 6 hours before the game",
  "Realistic return": "Returns less than 4%",
  "40% chance": "Wins less than 40% of the time",
  "70% chance": "Wins more than 70% of the time, which was mostly a trap",
  "Two other sportsbooks": "Only one other price source",
  "Within 12 points": "Our forecast is more than 12 points from the other sources",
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
  if (!accuracy.gain_error) return `${accuracy.gain > 0 ? "Our forecasts" : "The sportsbooks' chances"} have been closer so far, but this is too few games to judge.`;
  if (Math.abs(accuracy.gain) < 2 * accuracy.gain_error) return "Too close to call against the sportsbooks so far.";
  return accuracy.gain > 0 ? "Our forecasts have been closer to what happened than the sportsbooks' chances." : "The sportsbooks' chances have been closer to what happened than our forecasts.";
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
    h("p", { class: "quiet" }, `That is ${percent(share)}. Our forecast said to expect ${percent(expected)}. Our forecast was off by ${accuracy.miss.toFixed(1)} on average, and the sportsbooks' line by ${accuracy.line_miss.toFixed(1)}.`)];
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
  ];
}

// Two cards side by side. Their titles, texts, charts and notes line up.
const chartCard = (title, about, text, chart, note) => h("section", { class: "card quarter" }, h("h2", {}, title, about && help(about)), h("p", {}, text), chart, h("p", { class: "quiet" }, note));

function charts(results) {
  if (!results.total) return [];
  const days = Object.entries(results.days);
  const lately = shortDay(days[days.length - 1][0]);
  return [
    chartCard("Each night", "", "The share of players' lines that ended on the side we thought more likely.",
      columns(days.map(([day, each]) => ({ value: each.right / each.lines, on: each.right >= each.expected_right, label: days.length < 9 ? shortDay(day) : "",
        text: `${shortDay(day)}: ${each.right} of ${each.lines} right, ${percent(each.expected_right / each.lines)} expected` })),
      { most: 0.8, line: 0.5, lineText: "coin toss", name: "Share of lines we had right each night", rest: "Point at a bar for its numbers." }),
      "Blue nights did at least as well as our forecast said."),
    chartCard("Are the chances honest?", "honest", "What we said would happen, against how often it did.", calibration(results.bands),
      "On the line means the chances were honest. A bigger dot is more forecasts."),
    chartCard("By stat", "", "How often the side we thought more likely was right.",
      h("ul", { class: "meters" }, Object.entries(results.markets).map(([market, each]) =>
        meter([dot(STATS[market].color), STATS[market].name], each.right / each.lines, `${percent(each.right / each.lines)} of ${each.lines}`, STATS[market].color, each.expected_right / each.lines))),
      "The mark on each bar is what our forecast said to expect."),
    chartCard("When we disagree with the sportsbooks", "trust",
      `The truth has been about ${percent(results.trust.all.share)} of the way from their chance to our forecast. Our picks go 20% of the way.`,
      h("ul", { class: "meters" }, Object.entries(results.trust).filter(([market]) => market !== "all").map(([market, each]) =>
        meter([dot(STATS[market].color), STATS[market].name], each.share, `${percent(each.share)} \u00b1 ${percent(each.error)}`, STATS[market].color, results.trust.all.share))),
      "The mark is all stats together. It moves slowly, so that one lucky night cannot change much."),
    results.surprises.length > 0 && h("section", { class: "card wide" }, h("h2", {}, `Biggest surprises, ${lately}`),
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

const views = { picks: {}, pairs: {} }; // the year, month and day last looked at, while the app is open

// The calendar, and under it every pick or pair of the day chosen there.
function everyDay(days, books, kind) {
  if (!days.length) return [];
  const view = views[kind.many];
  const title = `Every ${kind.one}`;
  const about = kind === PICKS ? "every" : "pairs";
  const latest = opening(days);
  if (view.latest !== latest.day) Object.assign(view, latest, { latest: latest.day }); // at first, and after a new day
  const card = h("section", { class: "card wide stack tight" });
  let turn = 0;

  async function open() {
    const now = ++turn;
    if (!view.day) return redraw(card, h("h2", {}, title, help(about)), h("p", { class: "quiet" }, `Press a day in the calendar to see all its ${kind.many}.`));
    try {
      const found = await api(kind === PICKS ? `day?day=${view.day}` : `pairs/day?day=${view.day}&books=${settings.books}`);
      if (now === turn) (kind === PICKS ? list : listPairs)(card, found, view.day, books, () => document.querySelector(`button.day[data-day="${view.day}"]`)?.click());
    } catch (error) {
      if (now === turn) redraw(card, h("h2", {}, title), h("p", {}, error.message));
    }
  }

  const squares = calendar(days, view, open, kind);
  open();
  return [squares, card];
}

// One pair of a night: both bets, what happened to the prices, and what was left.
function finishedPair(pair, books) {
  const { name, icon: symbol, look } = PAIR_ENDINGS[pair.state];
  const checked = pair.checked_at && [pair.over_later, pair.under_later].map((price) => (price ? odds(price) : "gone")).join(" and ");
  return h("li", { class: `ending ${look || ""}` },
    h("span", { class: "outcome" }, icon(symbol), name),
    h("div", {}, h("strong", {}, pair.player), h("p", {}, dot(STATS[pair.market].color), marketName(pair.market)),
      h("p", {}, `Over ${pair.over_line} at ${books[pair.over_book]} (${odds(pair.over_price)}), under ${pair.under_line} at ${books[pair.under_book]} (${odds(pair.under_price)})`),
      h("p", { class: "quiet" }, `${checked ? `Found at ${time(pair.found_at)}, and at ${time(pair.checked_at)} the prices were ${checked}.` : pair.state === "waiting" && Date.now() - new Date(pair.found_at) < 1800000 ? "Just found. The prices are looked at again in a few minutes." : "The prices were not looked at again in time, so this one does not count."} ${pair.actual === null ? "" : `He finished with ${pair.actual}.`}`)),
    h("div", { class: "ending-price" }, h("span", {}, pair.earned === null ? `${signed(pair.profit)}%` : dollars(pair.earned, 2)), h("span", { class: "quiet" }, pair.earned === null ? "when found" : `${signed(pair.profit)}% found`)));
}

const listPairs = (card, pairs, day, books, close) => {
  const settled = pairs.filter((pair) => ["made", "lost"].includes(pair.state));
  listing(card, pairs, day, close, { kind: PAIRS, about: "pairs", endings: PAIR_ENDINGS, state: (pair) => pair.state, line: (pair) => finishedPair(pair, books),
    text: settled.length ? `${settled.filter((pair) => pair.state === "made").length} of ${settled.length} made money. With $10 on each: ${dollars(settled.reduce((total, pair) => total + pair.earned, 0), 2)}.` : "None of these has a result yet." });
};

const list = (card, picks, day, books, close) => {
  const settled = picks.filter((pick) => ["won", "lost"].includes(pick.result));
  const profit = settled.reduce((total, pick) => total + (pick.result === "won" ? pick.price - 1 : -1), 0);
  listing(card, picks, day, close, { kind: PICKS, about: "every", endings: ENDINGS, state: ending, line: (pick) => finished(pick, books),
    text: settled.length ? `${settled.filter((pick) => pick.result === "won").length} of ${settled.length} won. With $10 on each: ${dollars(profit)}.` : "These games have not finished yet." });
};

function listing(card, all, day, close, { kind, about, endings, state, line, text }) {
  const rows = h("ul", { class: "endings" });
  const filter = h("div", {});
  const more = h("div", {});
  const count = (key) => all.filter((each) => state(each) === key).length;
  let which = "all";
  let shown = AT_ONCE;

  function show() {
    const wanted = all.filter((each) => which === "all" || state(each) === which);
    fill(rows, wanted.slice(0, shown).map(line));
    fill(more, wanted.length > shown && button("tonal", `Show ${Math.min(AT_ONCE * 2, wanted.length - shown)} more`, () => { shown += AT_ONCE * 2; show(); }));
  }

  fill(filter, segments("Result", [{ key: "all", name: `All ${all.length}` },
    ...Object.entries(endings).filter(([key]) => count(key)).map(([key, { name }]) => ({ key, name: `${name} ${count(key)}` }))], which,
  (key) => { which = key; shown = AT_ONCE; show(); }));
  show();
  redraw(card, h("div", { class: "row wrap" }, h("h2", {}, `Every ${kind.one}, ${dayName(day)}`, help(about)), button("text", `Hide ${kind.many}`, close, "close")),
    h("p", { class: "quiet" }, text),
    filter, rows, more);
}

// The same picks in parts, side by side, so that a weak part stands out.
function groups(caption, kind, records, names) {
  if (!records.some(([, each]) => each.settled)) return h("p", { class: "quiet" }, `${caption}: the first finished games fill this table.`);
  return h("table", { class: "groups" }, h("caption", {}, caption),
    h("thead", {}, h("tr", {}, [kind, "Won", "Expected", "Return"].map((title) => h("th", { scope: "col" }, title)))),
    h("tbody", {}, records.filter(([, each]) => each.settled).map(([name, each]) => h("tr", {}, h("th", { scope: "row" }, names[name] || name),
      h("td", {}, `${each.won} of ${each.settled}`), h("td", {}, each.expected_wins.toFixed(1)), h("td", {}, range(each.roi, each.roi_error))))));
}

// What both sides came to, all pairs first and then in parts.
function pairsTested(record) {
  const { "All pairs": all, ...rest } = record;
  if (!all) return null;
  const share = (value) => (value === null ? "Not yet" : percent(value));
  return h("section", { class: "card wide" }, h("h2", {}, all.average_error && all.average > 2 * all.average_error ? "Both sides made money so far" : all.average_error && all.average < -2 * all.average_error ? "Both sides lost money so far" : "Does Both sides make money? Not known yet", help("pairs")),
    h("p", {}, "In our test on past games, pairs with BET99 earned about 2% to 3%. This is how pairs between your betting apps do on real nights, with the second bet about 5 minutes after the first."),
    h("table", { class: "groups" }, h("caption", {}, "Average profit on both bets together"),
      h("thead", {}, h("tr", {}, ["Pairs", "Finished", "Still paid 5 min later", "Profit"].map((title) => h("th", { scope: "col" }, title)))),
      h("tbody", {}, [["All pairs", all], ...Object.entries(rest)].map(([name, each]) => h("tr", {}, h("th", { scope: "row" }, name),
        h("td", {}, `${each.settled} of ${each.pairs}`), h("td", {}, share(each.stood)), h("td", {}, range(each.average, each.average_error)))))),
    h("p", { class: "quiet" }, "The number after \u00b1 is how far luck alone could move the profit, and appears after 5 games. The same pair is in several rows."));
}

// Two kinds of money that are never added up.
function profits(days, pairs) {
  const tile = (name, sum, digits, one) => {
    const settled = sum.won + sum.lost;
    return h("div", {}, h("dt", {}, name), h("dd", {}, settled ? dollars(sum.profit, digits) : "Not yet"),
      h("dd", { class: "quiet" }, settled ? `$10 on each of ${settled.toLocaleString("en-CA")} ${one}, ${signed(sum.profit / settled)}% of the money` : sum.picks ? `${sum.picks} saved, waiting for results` : "Nothing saved yet"));
  };
  return h("section", { class: "card stack tight" }, h("h2", {}, "Profit so far", help("apart")),
    h("dl", { class: "profits" }, tile("Our picks", added(days), 0, "picks"), tile("Both sides", added(pairs), 2, "pairs")));
}

// For links from other screens.
export function showPart(which) {
  part = which;
}

export async function resultsScreen(status) {
  const names = Object.fromEntries(status.books.map((book) => [book.key, book.name]));
  const [results, record, days, trial, pairs] = await Promise.all([api("results"), api("record"), api("days"), api("rules"), api(`pairs?books=${settings.books}`)]);
  const picks = () => [everyDay(days, names, PICKS), !days.length && h("section", { class: "card wide" }, h("h2", {}, "No picks yet"), h("p", {}, "Every pick is saved before its game and shown here day by day.")), tested(record, trial, names)];
  const both = () => [everyDay(pairs.days, names, PAIRS),
    !pairs.days.length && h("section", { class: "card wide" }, h("h2", {}, "No pairs yet"), h("p", {}, "Every pair of at least 1% between your betting apps is saved when it comes up, and settled after its game. Choose at least two apps under Settings.")),
    pairsTested(pairs.record)];
  const content = h("div", { class: "dashboard paired" });
  const parts = { picks, pairs: both, forecasts: () => [forecasts(results), charts(results)] };
  const show = (which) => { part = which; fill(content, parts[which](),
    notice("plain", "info", "Forecasts, picks and pairs are saved only while the app is running. Keep it open on game days until the last tip-off.")); };
  show(part);
  return { title: "Results", subtitle: "Saved before tip-off, checked when the game ends", content: h("div", { class: "stack" }, profits(days, pairs.days),
    segments("Part", [{ key: "picks", name: "Our picks" }, { key: "pairs", name: "Both sides" }, { key: "forecasts", name: "Our forecasts" }], part, show), content) };
}

let part = "picks"; // kept while the app is open

// Do the picks make money? Told only as far as finished games allow.
function tested(record, trial, names) {
  const records = Object.entries(record);
  const [, all] = records[0];
  return [
    h("section", { class: "card wide" }, h("h2", {}, !all.enough ? "Do the picks make money? Not known yet" : capital(all.verdict), help("rules")),
      h("p", {}, !all.enough
        ? `This needs ${NEEDED} players over ${NIGHTS} nights, and has ${all.tests} over ${all.nights}. Several bets on one player on one night count once, because bets on the same stat often win or lose together. Until then nobody knows if our picks beat the sportsbooks, so don't bet real money on them.`
        : "Compared with the last price before tip-off, which is the hardest price to beat."),
      h("span", { class: "track big-track" }, h("i", { style: { width: percent(Math.min(1, all.tests / NEEDED, all.nights / NIGHTS), 1) } })),
      all.settled === 0 ? h("p", { class: "quiet" }, all.picks ? `${all.picks} picks by the current rules are saved and wait for their games.` : "No picks saved yet.") : [
        h("dl", { class: "facts" }, fact("Saved", all.picks), fact("Waiting for a result", all.waiting), fact("Won", `${all.won} of ${all.settled}`), fact("Wins we expected", all.expected_wins.toFixed(1)),
          fact("Return, same stake on each", range(all.roi, all.roi_error)), fact(["Return the last price predicts", help("last")], range(all.closing_value, all.closing_value_error)),
          fact(["Better than the last price", help("close")], all.beat_close === null ? "Not yet" : percent(all.beat_close)), fact("Ties and cancelled", all.ties_and_voids)),
        h("p", { class: "quiet" }, "“The old way to pick” is how the app chose until December 28. It is followed to compare.", help("old"), " “Held back” means bets we follow but do not pick, because past prices do not show that they pay. The number after ± is how far luck alone could move a return."),
        h("details", {}, h("summary", {}, "The same picks by group"), groups("The same picks by group", "Picks", records.slice(1), names))]),
    Object.values(trial).some((each) => each.settled) && h("section", { class: "card wide" }, h("h2", {}, "Is each rule worth having?", help("trial")),
      h("p", {}, "These bets are not picks, because one rule held them back. We follow them to test that rule: if they keep doing as well as our picks, it is not helping."),
      groups("Bets held back by one rule", "Why it is not a pick", Object.entries(trial), BROKEN)),
  ];
}
