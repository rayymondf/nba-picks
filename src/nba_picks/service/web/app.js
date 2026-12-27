// Loads the current ratings, draws the chosen screen, and redraws when new ratings arrive.
import { buildScreen, count } from "./build.js";
import { picksScreen } from "./picks.js";
import { recordScreen } from "./record.js";
import { api, chips, h, icon, notice, openDialog, saveSettings, settings } from "./ui.js";

const SCREENS = {
  picks: { name: "Picks", icon: "local_fire_department", draw: picksScreen, live: true },
  build: { name: "My bet", icon: "stylus_note", draw: buildScreen, live: true },
  record: { name: "Record", icon: "leaderboard", draw: recordScreen },
};
const main = document.getElementById("main");
const here = () => (location.hash.slice(1) in SCREENS ? location.hash.slice(1) : "picks");
let status;
let games = [];

function drawNav() {
  document.getElementById("nav").replaceChildren(...Object.entries(SCREENS).map(([key, screen]) =>
    h("a", { href: `#${key}`, "aria-current": key === here() ? "page" : undefined },
      h("span", { class: "indicator" }, icon(screen.icon), key === "build" && count() > 0 && h("span", { class: "badge" }, count())),
      screen.name)));
}

function updated() {
  if (!status.updated_at) return "";
  const time = new Date(status.updated_at).toLocaleTimeString("en-CA", { hour: "numeric", minute: "2-digit" });
  return `Prices from ${time}`;
}

function warnings() {
  const found = [];
  const old = status.updated_at && (Date.now() - new Date(status.updated_at)) / 60000 > 15;
  if (status.problem && status.updated_at) found.push(`The latest update failed: ${status.problem}.`);
  else if (old) found.push("Prices are collected from 10 AM to midnight, so these are old.");
  if (status.stats_days_behind) found.push("Last night's games are not in the stats yet, so nothing is recommended. They usually arrive around 8 AM.");
  if (status.updated_at && !status.injury_report) found.push("There is no injury report yet for these games.");
  return found.length > 0 && notice("plain", "info", found.map((text) => h("p", {}, text)));
}

let drawing = 0;
async function draw(keepPlace = false) {
  const turn = ++drawing;
  drawNav();
  const screen = SCREENS[here()];
  let page;
  if (screen.live && !status.updated_at) {
    page = { title: screen.name, subtitle: "", content: h("div", { class: "empty" },
      h("h2", {}, status.problem === "getting ready" ? "Getting ready" : "No ratings yet"),
      h("p", {}, status.problem === "getting ready"
        ? "Downloading stats and training the model. The first start takes a few minutes."
        : `${status.problem}.`)) };
  } else {
    try {
      page = await screen.draw(status, games);
    } catch (error) {
      page = { title: screen.name, subtitle: "", content: notice("bad", "warning", error.message) };
    }
  }
  if (turn !== drawing) return;
  const place = scrollY;
  document.title = `${page.title} · NBA picks`;
  main.replaceChildren(
    h("header", { class: "app-bar" },
      h("div", {}, h("h1", {}, page.title), h("p", { class: "quiet" }, [page.subtitle, screen.live && updated()].filter(Boolean).join(" · "))),
      h("button", { type: "button", class: "icon-button", "aria-label": "Settings", onclick: openSettings }, icon("settings"))),
    ...[screen.live && warnings(), page.content].filter(Boolean));
  scrollTo(0, keepPlace ? place : 0);
}

async function phoneCode(section) {
  const invite = await api("phone").catch(() => null);
  if (!invite) return;
  section.append(
    h("h3", {}, "Open on my phone"),
    h("div", { class: "phone" },
      h("img", { src: invite.code, alt: "Code to scan with your phone", width: 180, height: 180 }),
      h("p", { class: "quiet" }, "Connect your phone to the same Wi-Fi as this computer, then point its camera at the code. It works while the app is running here. Don't share the code, since it lets a phone in.")));
}

function openSettings() {
  const phone = h("section", {});
  phoneCode(phone);
  const change = (changes) => { saveSettings(changes); applyTheme(); draw(true); openSettings(); };
  openDialog("Settings", [
    h("h3", {}, "My betting apps"),
    chips("My betting apps", status.books, (key) => settings.books.includes(key), (key) =>
      change({ books: settings.books.includes(key) ? settings.books.filter((book) => book !== key) : [...settings.books, key] }), "check"),
    h("p", { class: "quiet" }, "bet365 has no free price feed, so you type its prices in on My bet."),
    h("h3", {}, "Odds"),
    chips("Odds", [{ key: "decimal", name: "Decimal (1.91)" }, { key: "american", name: "American (\u2212110)" }], (key) => key === settings.odds, (key) => change({ odds: key })),
    h("h3", {}, "Look"),
    chips("Look", [{ key: "", name: "Same as my computer" }, { key: "light", name: "Light" }, { key: "dark", name: "Dark" }], (key) => key === settings.theme, (key) => change({ theme: key })),
    h("h3", {}, "Bankroll"),
    h("label", { class: "field" }, h("span", {}, "Money set aside for betting, in dollars (optional)"),
      h("input", { type: "number", min: "0", inputmode: "decimal", value: settings.bankroll, onchange: (event) => { saveSettings({ bankroll: event.target.value }); draw(true); } })),
    h("p", { class: "quiet" }, "Used only to turn stake limits into dollars. It stays in this browser."),
    phone,
    h("p", { class: "quiet" }, `Version ${status.version}`),
  ]);
}

const prefersDark = matchMedia("(prefers-color-scheme: dark)");
function applyTheme() {
  document.documentElement.dataset.theme = settings.theme || (prefersDark.matches ? "dark" : "light");
}
prefersDark.addEventListener("change", applyTheme);

async function refresh(first = false) {
  let next;
  try {
    next = await api("status");
  } catch (error) {
    if (first) main.replaceChildren(notice("bad", "warning", error.message));
    return;
  }
  const isNew = first || next.updated_at !== status.updated_at || next.problem !== status.problem;
  status = next;
  if (!isNew) return;
  if (status.updated_at) games = await api("games");
  // New prices are rated in place on My bet, so that a half-typed bet is not lost.
  const half = !first && here() === "build" && games.length > 0 && buildScreen.refresh;
  if (half) buildScreen.refresh();
  else draw(!first);
}

addEventListener("hashchange", () => { document.getElementById("dialog").close(); draw(); main.focus({ preventScroll: true }); });
addEventListener("redraw", () => draw(true));
addEventListener("slip", () => { drawNav(); if (here() === "build") buildScreen.refresh?.(); });
matchMedia("(min-width: 1100px)").addEventListener("change", () => status && draw(true));
await refresh(true);
setInterval(refresh, 20000);
