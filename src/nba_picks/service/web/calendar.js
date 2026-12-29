// A square for every day, colored by the money its picks or pairs made. Choosing a year or a month also
// adds that time up, and pressing a day lists its picks below.
import { help } from "./help.js";
import { capital, dayName, h, percent, redraw, signed } from "./ui.js";

const STAKE = 10; // dollars on each pick or pair, only to show results as money
const MONTHS = Array.from({ length: 12 }, (_, at) => new Date(2024, at, 1).toLocaleDateString("en-CA", { month: "long" }));
const WEEKDAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
const two = (number) => String(number).padStart(2, "0");
const date = (year, month, day) => `${year}-${two(month + 1)}-${two(day)}`;
const lengthOf = (year, month) => new Date(year, month + 1, 0).getDate();
const weekday = (year, month, day) => new Date(year, month, day).getDay();

export const dollars = (units, digits = 0) => {
  const amount = Number((units * STAKE).toFixed(digits));
  return `${amount < 0 ? "\u2212" : amount > 0 ? "+" : ""}$${Math.abs(amount).toLocaleString("en-CA", { minimumFractionDigits: digits, maximumFractionDigits: digits })}`;
};
export const added = (days) => days.reduce((total, day) => {
  for (const key of ["picks", "won", "lost", "waiting", "profit", "expected_wins", "at_once"]) total[key] += day[key] || 0;
  return total;
}, { picks: 0, won: 0, lost: 0, waiting: 0, profit: 0, expected_wins: 0, at_once: 0 });

const row = (name, value, extra, about) => h("div", {}, h("dt", {}, name, about && help(about)), h("dd", {}, value, extra && h("span", { class: "quiet" }, extra)));

// The same five numbers for a day, a month and a year.
function totals(sum) {
  const settled = sum.won + sum.lost;
  const cancelled = sum.picks - settled - sum.waiting;
  const rest = [sum.waiting && `${sum.waiting} waiting`, cancelled && `${cancelled} tied or cancelled`].filter(Boolean).join(", ");
  return h("dl", { class: "totals" },
    row("Picks", sum.picks.toLocaleString("en-CA"), rest),
    row("Won and lost", settled ? `${sum.won} \u2013 ${sum.lost}` : "Not yet"),
    row(`Money, $${STAKE} on each`, settled ? dollars(sum.profit) : "Not yet", settled > 0 && `on $${(settled * STAKE).toLocaleString("en-CA")} of bets`, "money"),
    row("Our average chance", settled ? percent(sum.expected_wins / settled) : "Not yet"),
    row("How many really won", settled ? percent(sum.won / settled) : "Not yet"));
}

function pairTotals(sum) {
  const settled = sum.won + sum.lost;
  const left = sum.picks - settled - sum.waiting;
  const rest = [sum.waiting && `${sum.waiting} waiting`, left && `${left} cancelled or not looked at again`].filter(Boolean).join(", ");
  return h("dl", { class: "totals" },
    row("Pairs", sum.picks.toLocaleString("en-CA"), rest),
    row("Made or lost money", settled ? `${sum.won} \u2013 ${sum.lost}` : "Not yet"),
    row(`Money, $${STAKE} on each pair`, settled ? dollars(sum.profit, 2) : "Not yet", settled > 0 && `on $${(settled * STAKE).toLocaleString("en-CA")} of bets`, "pairs"),
    row("Average of a pair", settled ? `${signed(sum.profit / settled)}%` : "Not yet"),
    row("If both were placed at once", settled ? dollars(sum.at_once, 2) : "Not yet"));
}

function spokenPick(day) {
  const settled = day.won + day.lost;
  if (!settled) return `${dayName(day.day)}: ${day.picks} picks, waiting for results`;
  return `${dayName(day.day)}: ${day.picks} picks, ${day.won} won, ${day.lost} lost, ${dollars(day.profit)} with $${STAKE} on each. Our average chance was ${percent(day.expected_wins / settled)}, and ${percent(day.won / settled)} won`;
}

function spokenPair(day) {
  if (!(day.won + day.lost)) return `${dayName(day.day)}: ${day.picks} pairs, no result yet`;
  return `${dayName(day.day)}: ${day.picks} pairs, ${day.won} made money, ${day.lost} lost money, ${dollars(day.profit, 2)} with $${STAKE} on each`;
}

/* What a calendar counts. `shades` are dollars won or lost, from the faintest square to the strongest.
   `money` is how the money of a day is written. */
export const PICKS = { one: "pick", many: "picks", shades: [25, 75, 150], money: dollars, totals, spoken: spokenPick, about: "days", won: "Won" };
export const PAIRS = { one: "pair", many: "pairs", shades: [1, 5, 20], money: (units) => dollars(units, Math.abs(units * STAKE) < 10 ? 2 : 0), totals: pairTotals, spoken: spokenPair, about: "pairs", won: "Made money" };

/* `view` holds { year, month, day } and outlives this drawing. A month of null is the whole year,
   and a day of null means that no day is chosen. */
export function calendar(days, view, choose, kind = PICKS) {
  const shade = (day) => {
    if (!(day.won + day.lost)) return "day open";
    const amount = day.profit * STAKE;
    return `day ${amount < 0 ? "loss" : "gain"} shade-${kind.shades.filter((step) => Math.abs(amount) >= step).length + 1}`;
  };
  const known = new Map(days.map((day) => [day.day, day]));
  const first = Number(days[0].day.slice(0, 4)), last = Math.max(new Date().getFullYear(), Number(days.at(-1).day.slice(0, 4)));
  const body = h("div", { class: "stack" });
  const tip = h("div", { class: "tip day-tip", popover: "manual", role: "tooltip" });

  function tell(square, day) {
    tip.replaceChildren(h("strong", {}, dayName(day.day)), kind.totals(day), ...[!day.current && h("p", {}, "Picked by an older version of our algorithm.")].filter(Boolean));
    tip.showPopover();
    const at = square.getBoundingClientRect(), size = tip.getBoundingClientRect();
    tip.style.left = `${Math.max(8, Math.min(innerWidth - size.width - 8, at.left + at.width / 2 - size.width / 2))}px`;
    tip.style.top = `${at.top - size.height - 8 > 0 ? at.top - size.height - 8 : at.bottom + 8}px`;
  }
  const hide = () => tip.isConnected && tip.matches(":popover-open") && tip.hidePopover();

  function square(name, words, place) {
    const day = known.get(name);
    if (!day) return h("span", { class: "day none", style: place }, words);
    return h("button", { type: "button", class: shade(day), style: place, "data-id": "day", "data-day": name, tabindex: -1,
      "aria-label": kind.spoken(day), "aria-pressed": String(name === view.day),
      onpointerenter: (event) => event.pointerType === "mouse" && tell(event.currentTarget, day), onpointerleave: hide,
      onfocus: (event) => event.currentTarget.matches(":focus-visible") && tell(event.currentTarget, day), onblur: hide,
      onclick: () => {
        view.day = name === view.day ? null : name;
        for (const each of body.querySelectorAll("button.day")) each.setAttribute("aria-pressed", String(each.dataset.day === view.day));
        choose();
      } },
    words, words && day.won + day.lost > 0 && h("b", {}, kind.money(day.profit)));
  }

  function wholeYear() {
    const before = weekday(view.year, 0, 1);
    let passed = 0;
    const squares = [], names = [];
    for (let month = 0; month < 12; month += 1) {
      const column = Math.floor((before + passed + 6) / 7) + 2; // the first full week of the month
      names.push(h("button", { type: "button", class: "month", "data-id": "month", style: { "grid-column": `${column} / span 4`, "grid-row": "1" },
        "aria-label": `Show ${MONTHS[month]}`, onclick: () => go({ month }) }, MONTHS[month].slice(0, 3)));
      for (let day = 1; day <= lengthOf(view.year, month); day += 1, passed += 1) {
        squares.push(square(date(view.year, month, day), "", { "grid-column": Math.floor((before + passed) / 7) + 2, "grid-row": (before + passed) % 7 + 2 }));
      }
    }
    return h("div", { class: "year", role: "group", "aria-label": `Days of ${view.year}` }, names,
      [1, 3, 5].map((row) => h("span", { class: "weekday", style: { "grid-column": 1, "grid-row": row + 2 } }, WEEKDAYS[row])), squares);
  }

  function oneMonth() {
    const squares = Array.from({ length: lengthOf(view.year, view.month) }, (_, at) =>
      square(date(view.year, view.month, at + 1), String(at + 1), at ? {} : { "grid-column": weekday(view.year, view.month, 1) + 1 }));
    return h("div", { class: "one-month", role: "group", "aria-label": `Days of ${MONTHS[view.month]} ${view.year}` },
      WEEKDAYS.map((name) => h("span", { class: "weekday" }, name)), squares);
  }

  // Only worth a table when there is something to compare.
  function byMonth(shown) {
    const months = MONTHS.map((name, month) => ({ name, month, days: shown.filter((day) => Number(day.day.slice(5, 7)) === month + 1) })).filter((each) => each.days.length);
    if (view.month !== null || months.length < 2) return null;
    return h("table", { class: "groups" }, h("caption", {}, "Month by month"),
      h("thead", {}, h("tr", {}, ["Month", capital(kind.many), kind.won, "Money"].map((title) => h("th", { scope: "col" }, title)))),
      h("tbody", {}, months.map(({ name, month, days: each }) => {
        const sum = added(each), settled = sum.won + sum.lost;
        return h("tr", {}, h("th", { scope: "row" }, h("button", { type: "button", class: "link", "data-id": "open month", onclick: () => go({ month }) }, name)),
          h("td", {}, sum.picks), h("td", {}, settled ? `${sum.won} of ${settled}` : "Not yet"), h("td", {}, settled ? kind.money(sum.profit) : "Not yet"));
      })));
  }

  function draw() {
    const time = view.month === null ? String(view.year) : date(view.year, view.month, 1).slice(0, 7);
    const shown = days.filter((day) => day.day.startsWith(time));
    const grid = view.month === null ? wholeYear() : oneMonth();
    const buttons = [...grid.querySelectorAll("button.day")];
    const start = buttons.find((each) => each.dataset.day === view.day) || buttons.at(-1);
    if (start) start.tabIndex = 0;
    grid.addEventListener("keydown", (event) => {
      const step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[event.key], at = buttons.indexOf(document.activeElement);
      if (!step || at < 0) return;
      buttons[Math.max(0, Math.min(buttons.length - 1, at + step))].focus();
      event.preventDefault();
    });
    const scroller = h("div", { class: "scroller" }, grid);
    hide();
    redraw(body, h("h3", {}, view.month === null ? `All of ${view.year}` : `${MONTHS[view.month]} ${view.year}`),
      shown.length ? kind.totals(added(shown)) : h("p", { class: "quiet" }, `No ${kind.many} were saved in this time.`),
      scroller, byMonth(shown));
    // A whole year is wider than a phone, so start at the day that matters.
    requestAnimationFrame(() => { if (start) scroller.scrollLeft = start.offsetLeft - scroller.clientWidth / 2; });
  }

  const pick = (label, options, value, change) => h("label", { class: "field" }, h("span", {}, label),
    h("select", { "data-id": label, onchange: (event) => change(event.target.value) }, options.map(([key, name]) => h("option", { value: key, selected: String(key) === String(value) }, name))));
  const years = pick("Year", Array.from({ length: last - first + 1 }, (_, at) => [last - at, last - at]), view.year, (value) => go({ year: Number(value) }));
  const months = pick("Month", [["", "Whole year"], ...MONTHS.map((name, at) => [at, name])], view.month ?? "", (value) => go({ month: value === "" ? null : Number(value) }));
  function go(change) {
    Object.assign(view, change);
    months.lastElementChild.value = view.month ?? "";
    draw();
  }

  draw();
  const sample = (kind) => [1, 2, 3, 4].map((step) => h("i", { class: `day ${kind} shade-${step}` }));
  return h("section", { class: "card wide calendar" }, h("h2", {}, "Every day", help(kind.about)),
    h("div", { class: "side" }, years, months), body,
    h("div", { class: "legend" }, h("p", {}, h("span", {}, "Won money"), h("span", {}, sample("gain"))), h("p", {}, h("span", {}, "Lost money"), h("span", {}, sample("loss"))),
        h("p", {}, h("span", {}, "No result yet"), h("span", {}, h("i", { class: "day open" }))),
        h("p", { class: "quiet" }, `A stronger color is more: from $${kind.shades[0]}, $${kind.shades[1]} and $${kind.shades[2]}, with $${STAKE} on each ${kind.one}.`)),
    tip);
}

// Where the calendar opens: on the latest day with results, and on a phone in its month.
export function opening(days) {
  const day = (days.findLast((each) => each.won + each.lost > 0) || days.at(-1)).day;
  return { year: Number(day.slice(0, 4)), month: matchMedia("(min-width: 840px)").matches ? null : Number(day.slice(5, 7)) - 1, day };
}
