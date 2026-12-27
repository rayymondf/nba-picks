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
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  };
  let reply;
  try {
    reply = await fetch(`/api/${path}`, options || {});
  } catch {
    throw new Error("The app has stopped. Start it again with Start NBA Picks.bat.");
  }
  const data = await reply.json();
  if (reply.ok) return data;
  throw new Error(typeof data.detail === "string" ? data.detail : "That bet could not be read.");
}

const defaults = { books: ["fanduel", "thescorebet", "bet365"], odds: "decimal", theme: "", bankroll: "" };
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
export function clock(hour) {
  const time = new Date(2000, 0, 1, Math.floor(hour), Math.round((hour % 1) * 60));
  return time.toLocaleTimeString("en-CA", { hour: "numeric", minute: "2-digit" });
}
export const dayName = (day) =>
  new Date(`${day}T12:00`).toLocaleDateString("en-CA", { weekday: "long", month: "long", day: "numeric" });
const short = (team) => (team.endsWith("Trail Blazers") ? "Trail Blazers" : team.split(" ").pop());
export const matchup = (game) => `${short(game.away_name)} at ${short(game.home_name)}, ${clock(game.tip_hour)}`;
export const capital = (text) => text[0].toUpperCase() + text.slice(1);

export function chips(label, options, isOn, choose, kind = "radio") {
  return h(
    "div",
    { class: "chips", role: kind === "radio" ? "radiogroup" : "group", "aria-label": label },
    options.map(({ key, name, note }) => {
      const on = isOn(key);
      const state = kind === "radio" ? { role: "radio", "aria-checked": String(on) } : { "aria-pressed": String(on) };
      return h(
        "button",
        { type: "button", class: "chip", "data-id": `${label} ${key}`, ...state, onclick: () => choose(key) },
        on && icon("check"), name, note && h("span", { class: "chip-note" }, note),
      );
    }),
  );
}

// Our chance against the chance the price needs just to break even.
export function chanceBar(chance, price) {
  const needed = 1 / price;
  const text = `Our chance ${percent(chance)}. This price needs ${percent(needed)} to break even.`;
  return h(
    "div",
    { class: `chance ${chance > needed ? "above" : "below"}`, role: "img", "aria-label": text },
    h("div", { class: "track" },
      h("div", { class: "fill", style: { width: percent(chance, 1) } }),
      h("div", { class: "needed", style: { left: percent(needed, 1) } })),
    h("div", { class: "ends" },
      h("span", {}, h("strong", {}, percent(chance)), " our chance"),
      h("span", {}, `needs ${percent(needed)} to break even`)),
  );
}

export function score(rating) {
  return h("div", { class: `score grade-${rating.grade}`, role: "img",
    "aria-label": `Score ${rating.score} out of 100, grade ${rating.grade}` },
  h("span", { class: "number" }, rating.score), h("span", { class: "letter" }, rating.grade));
}

export const notice = (kind, name, ...content) =>
  h("div", { class: `notice ${kind}` }, icon(name), h("div", {}, ...content));

export function openDialog(title, content, wide = false) {
  const dialog = document.getElementById("dialog");
  dialog.className = wide ? "full" : "";
  dialog.replaceChildren(
    h("header", {},
      h("button", { type: "button", class: "icon-button", "aria-label": "Close", onclick: () => dialog.close() }, icon("close")),
      h("h2", {}, title)),
    h("div", { class: "dialog-body" }, content),
  );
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
