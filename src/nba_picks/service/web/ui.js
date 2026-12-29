// Small helpers shared by every screen. Text is always set as text, never as HTML.
import { ICONS } from "./icons.js";

export function h(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(props)) {
    if (value === undefined || value === null || value === false) continue;
    if (name.startsWith("on")) node.addEventListener(name.slice(2), value);
    else if (name === "style") for (const [k, v] of Object.entries(value)) node.style.setProperty(k, v);
    else if (name === "value") node.value = value;
    else node.setAttribute(name, value === true ? "" : value);
  }
  return fill(node, ...children);
}

// Lists are flattened, and anything left out with `condition && ...` is skipped.
export function fill(node, ...children) {
  node.replaceChildren(...children.flat(Infinity).filter((child) => child || child === 0));
  return node;
}

export function icon(name) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 -960 960 960");
  svg.setAttribute("aria-hidden", "true");
  svg.classList.add("icon");
  const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
  path.setAttribute("d", ICONS[name]);
  svg.append(path);
  return svg;
}

export async function api(path, body) {
  const options = body && {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-App": "1" },
    body: JSON.stringify(body),
  };
  let reply;
  try {
    reply = await fetch(`/api/${path}`, options || {});
  } catch {
    throw new Error("The app has stopped. Start it again with Start NBA Picks.bat.");
  }
  const data = await reply.json().catch(() => ({}));
  if (reply.ok) return data;
  if (typeof data.detail === "string") throw new Error(data.detail);
  report(`${path} answered ${reply.status}: ${JSON.stringify(data.detail)}`);
  throw new Error(reply.status === 422 ? "That bet could not be read." : "Something went wrong. The app wrote it down in data/app.log.");
}

// Failures on a screen go to data/app.log on this computer, so that they can be fixed.
let reports = 0;
export function report(text) {
  if (++reports > 20) return;
  const body = JSON.stringify({ text: `${location.hash || "#picks"} ${text}`.slice(0, 500) });
  fetch("/api/problem", { method: "POST", headers: { "Content-Type": "application/json", "X-App": "1" }, body }).catch(() => {});
}

const defaults = {
  books: ["fanduel", "draftkings", "thescorebet", "betrivers", "bet365"], odds: "decimal", theme: "", bankroll: "",
  minChance: 0.4, minReturn: 0, sort: "score", stats: [], tell: false, minProfit: 0.01, pairStake: 100, anyBook: false,
  offer: "", boostAt: "", boost: 0.3, boostStake: 25, bonus: 50,
};
export const settings = { ...defaults, ...JSON.parse(localStorage.getItem("settings") || "{}") };
export function saveSettings(changes) {
  Object.assign(settings, changes);
  localStorage.setItem("settings", JSON.stringify(settings));
}

export const percent = (share, digits = 0) => `${(share * 100).toFixed(digits)}%`;
const minus = (text) => text.replace("-", "\u2212");
export const signed = (share, digits = 1) =>
  minus(`${share >= 0 ? "+" : ""}${(share * 100).toFixed(digits)}`).replace(/^[+\u2212](0(\.0+)?)$/, "$1");
export function odds(price) {
  if (settings.odds === "decimal") return price.toFixed(2);
  const american = price >= 2 ? (price - 1) * 100 : -100 / (price - 1);
  return minus(`${american > 0 ? "+" : ""}${Math.round(american)}`);
}
export const money = (amount) =>
  amount.toLocaleString("en-CA", { style: "currency", currency: "CAD" });
export const time = (stamp) => new Date(stamp).toLocaleTimeString("en-CA", { hour: "numeric", minute: "2-digit" });

export function clock(hour) {
  const time = new Date(2000, 0, 1, Math.floor(hour), Math.round((hour % 1) * 60));
  return time.toLocaleTimeString("en-CA", { hour: "numeric", minute: "2-digit" });
}
export const dayName = (day) =>
  new Date(`${day}T12:00`).toLocaleDateString("en-CA", { weekday: "long", month: "long", day: "numeric" });
export const short = (team) => (team.endsWith("Trail Blazers") ? "Trail Blazers" : team.split(" ").pop());
export const matchup = (game) => `${short(game.away_name)} at ${short(game.home_name)}, ${clock(game.tip_hour)}`;
export const capital = (text) => text[0].toUpperCase() + text.slice(1);

export const shortDay = (day) =>
  new Date(`${day}T12:00`).toLocaleDateString("en-CA", { month: "short", day: "numeric" });

// How long ago, in words.
export function ago(stamp) {
  const minutes = (Date.now() - new Date(stamp)) / 60000;
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${Math.round(minutes)} min ago`;
  if (minutes < 36 * 60) return `${Math.round(minutes / 60)} h ago`;
  return `${Math.round(minutes / 1440)} days ago`;
}

// Each stat keeps its color on every screen.
export const STATS = {
  player_points: { key: "pts", name: "Points", color: "var(--points)" },
  player_rebounds: { key: "reb", name: "Rebounds", color: "var(--rebounds)" },
  player_assists: { key: "ast", name: "Assists", color: "var(--assists)" },
  player_threes: { key: "fg3m", name: "Threes", color: "var(--threes)" },
  player_points_rebounds: { key: "pts_reb", name: "Points + rebounds", color: "var(--combined)", combined: true },
  player_points_assists: { key: "pts_ast", name: "Points + assists", color: "var(--combined)", combined: true },
  player_rebounds_assists: { key: "reb_ast", name: "Rebounds + assists", color: "var(--combined)", combined: true },
  player_points_rebounds_assists: { key: "pts_reb_ast", name: "Points + rebounds + assists", color: "var(--combined)", combined: true },
  player_steals: { key: "stl", name: "Steals", color: "var(--defense)", kind: "small" },
  player_blocks: { key: "blk", name: "Blocks", color: "var(--defense)", kind: "small" },
  player_blocks_steals: { key: "stl_blk", name: "Steals + blocks", color: "var(--defense)", combined: true, kind: "small" },
  player_turnovers: { key: "tov", name: "Turnovers", color: "var(--defense)", kind: "small" },
  // These happen or not, so they have no line to move.
  player_double_double: { key: "dd", name: "Double-double", color: "var(--combined)", yesNo: true, kind: "doubles" },
  player_triple_double: { key: "td", name: "Triple-double", color: "var(--combined)", yesNo: true, kind: "doubles" },
};
// The kinds of bet a person can filter by.
export const KINDS = [
  ...Object.entries(STATS).filter(([, stat]) => !stat.combined && !stat.kind).map(([key, stat]) => ({ key, name: stat.name, color: stat.color })),
  { key: "combined", name: "Combined stats", color: "var(--combined)" },
  { key: "small", name: "Steals, blocks, turnovers", color: "var(--defense)" },
  { key: "doubles", name: "Double-doubles", color: "var(--combined)" },
  { key: "games", name: "Game lines", color: "var(--on-surface-variant)" },
];
export const kindOf = (market) => (!STATS[market] ? "games" : STATS[market].kind || (STATS[market].combined ? "combined" : market));
export const LINES = { h2h: "To win", spreads: "Spread", totals: "Total points", home_total: "Home team points", away_total: "Away team points" };
export const marketName = (market) => STATS[market]?.name || LINES[market];
export const statBet = ({ market, side, line }) => {
  const name = STATS[market].name.toLowerCase();
  if (STATS[market].yesNo) return side === "over" ? `to get a ${name}` : `not to get a ${name}`;
  return `${side} ${line} ${name}`;
};
export const dot = (color) => h("span", { class: "dot", style: { background: color || "var(--on-surface-variant)" } });

export function chips(label, options, isOn, choose, kind = "radio") {
  return h("div", { class: "chips", role: kind === "radio" ? "radiogroup" : "group", "aria-label": label },
    options.map(({ key, name, note, color }) => {
      const on = isOn(key);
      const state = kind === "radio" ? { role: "radio", "aria-checked": String(on) } : { "aria-pressed": String(on) };
      return h("button", { type: "button", class: "chip", "data-id": `${label} ${key}`, ...state, onclick: () => choose(key) },
        color ? dot(color) : on && icon("check"), name, note && h("span", { class: "chip-note" }, note));
    }));
}

// Material 3 connected buttons: a row of choices where one is always on.
export function segments(label, options, value, choose) {
  const group = h("div", { class: "segments", role: "radiogroup", "aria-label": label },
    options.map(({ key, name }) => h("button", { type: "button", role: "radio", "data-id": `${label} ${key}`,
      "aria-checked": String(key === value), onclick: (event) => {
        for (const other of group.children) other.setAttribute("aria-checked", String(other === event.currentTarget));
        choose(key);
      } }, name)));
  return group;
}

// A Material 3 slider with its label and current value above it. `show` puts the value in words.
export function slider({ label, min, max, step, value, show, change, hint, about }) {
  const output = h("output", {}, show(value));
  const paint = (input) => input.style.setProperty("--fill", percent((input.value - min) / (max - min || 1), 1));
  const input = h("input", { type: "range", min, max, step, "aria-label": label, "data-id": label,
    oninput: () => {
      output.textContent = show(Number(input.value));
      input.setAttribute("aria-valuetext", output.textContent);
      paint(input);
      change(Number(input.value));
    } });
  input.value = value;
  input.setAttribute("aria-valuetext", output.textContent);
  paint(input);
  const node = h("div", { class: "slider" },
    h("div", { class: "row" }, h("span", { class: "label" }, label, about), output), input,
    hint && h("p", { class: "quiet" }, hint));
  node.set = (next) => { input.value = next; output.textContent = show(next); paint(input); };
  return node;
}

export const toggle = (label, on, change, hint, mark) => h("label", { class: "toggle" }, h("span", {}, h("span", {}, label, mark), hint && h("span", { class: "quiet" }, hint)),
  h("input", { type: "checkbox", role: "switch", checked: on, "data-id": label, onchange: (event) => change(event.target.checked) }));

// Each reason starts with a few words that can stand alone. The rest explains them.
export function reason(text) {
  const [title, ...rest] = text.split(". ");
  return { title: capital(title), more: rest.join(". ") };
}
export const whyNot = (rating) => h("ul", { class: "whys" }, rating.broken.map(reason).map(({ title, more }) =>
  h("li", {}, h("strong", {}, title), more && h("p", {}, `${more}.`))));

export const button = (kind, text, onclick, symbol) =>
  h("button", { type: "button", class: `button ${kind}`, onclick }, symbol && icon(symbol), text);

export const notice = (kind, name, ...content) =>
  h("div", { class: `notice ${kind}` }, icon(name), h("div", {}, ...content));

// A high score would look like praise on a bet that breaks a rule, so that one gets none.
export function grade(rating) {
  if (!rating.recommended) return h("span", { class: "grade off" }, "Not a pick");
  return h("span", { class: `grade grade-${rating.grade}`, role: "img",
    "aria-label": `Score ${rating.score} out of 100, grade ${rating.grade}` },
  h("b", {}, rating.grade), rating.score);
}

export function openDialog(title, content, wide = false) {
  const dialog = document.getElementById("dialog");
  dialog.className = wide ? "full" : "";
  dialog.replaceChildren(
    h("header", {},
      h("button", { type: "button", class: "icon-button", "aria-label": "Close", onclick: () => dialog.close() }, icon("close")),
      h("h2", {}, title)),
    h("div", { class: "dialog-body" }, content));
  if (!dialog.open) dialog.showModal();
  dialog.scrollTop = 0;
}

// Redraw part of a screen without closing what is open or losing the field being typed in.
export function redraw(node, ...children) {
  const open = new Map([...node.querySelectorAll("details[data-id]")].map((each) => [each.dataset.id, each.open]));
  const focused = node.contains(document.activeElement) && document.activeElement.dataset.id;
  fill(node, ...children);
  for (const each of node.querySelectorAll("details[data-id]")) {
    if (open.has(each.dataset.id)) each.open = open.get(each.dataset.id);
  }
  if (focused) [...node.querySelectorAll("[data-id]")].find((each) => each.dataset.id === focused)?.focus();
}

let hiding;
export function say(text) {
  const bar = document.getElementById("snackbar");
  bar.textContent = text;
  bar.classList.add("show");
  clearTimeout(hiding);
  hiding = setTimeout(() => bar.classList.remove("show"), 4000);
}
