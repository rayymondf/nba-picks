// Loads the current ratings, draws the chosen screen, and redraws when new ratings arrive.
import { bothScreen } from "./both.js";
import { buildScreen, count } from "./build.js";
import { placedScreen } from "./diary.js";
import { gamesScreen } from "./games.js";
import { modelScreen } from "./model.js";
import { picksScreen } from "./picks.js";
import { resultsScreen } from "./results.js";
import { ago, api, chips, h, icon, notice, odds, openDialog, report, saveSettings, segments, settings, toggle } from "./ui.js";

const SCREENS = {
  picks: { name: "Today", icon: "local_fire_department", draw: picksScreen, live: true },
  games: { name: "Games", icon: "sports_basketball", draw: gamesScreen, live: true },
  build: { name: "My bet", icon: "stylus_note", draw: buildScreen, live: true },
  results: { name: "Results", icon: "leaderboard", draw: resultsScreen },
  model: { name: "Model", draw: modelScreen, under: "settings" }, // opened from Settings and from the time of the prices
  both: { name: "Both sides", draw: bothScreen, live: true, under: "picks" }, // opened from Today
  placed: { name: "Bets I placed", draw: placedScreen, under: "build" }, // opened from My bet
};
const main = document.getElementById("main");
const here = () => (location.hash.slice(1) in SCREENS ? location.hash.slice(1) : "picks");
let status;
let games = [];

function drawNav() {
  document.getElementById("nav").replaceChildren(...Object.entries(SCREENS).filter(([, screen]) => !screen.under).map(([key, screen]) =>
    h("a", { href: `#${key}`, "aria-current": key === (SCREENS[here()].under || here()) ? "page" : undefined },
      h("span", { class: "indicator" }, icon(screen.icon), key === "build" && count() > 0 && h("span", { class: "badge" }, count()),
        key === "games" && status?.games_on > 0 && h("span", { class: "badge live", role: "img", "aria-label": `${status.games_on} live` }, status.games_on)),
      screen.name)));
}

function warnings() {
  const found = [];
  const old = status.updated_at && (Date.now() - new Date(status.updated_at)) / 60000 > 15;
  if (status.problem && status.updated_at) found.push(`The latest update failed: ${status.problem}.`);
  else if (old) found.push("At night prices are only collected once an hour, so these are old.");
  if (status.stats_days_behind) found.push("Last night's games are not in the stats yet, so nothing is recommended. They usually arrive minutes after the last game, or else around 8 AM.");
  if (status.updated_at && !status.injury_report) found.push("There is no injury report yet for these games.");
  return found.length > 0 && notice("plain", "info", found.map((text) => h("p", {}, text)));
}

addEventListener("error", (event) => report(`${event.message} at ${event.filename}:${event.lineno}`));
addEventListener("unhandledrejection", (event) => report(event.reason?.stack || String(event.reason)));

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
      if (error.name !== "Error") report(error.stack); // a fault of the screen, not of the service
      page = { title: screen.name, subtitle: "", content: notice("bad", "warning", error.message) };
    }
  }
  if (turn !== drawing) return;
  const place = scrollY;
  document.title = `${page.title} · NBA picks`;
  main.replaceChildren(
    h("header", { class: "app-bar" },
      h("div", {}, h("h1", {}, page.title), page.subtitle && h("p", { class: "quiet" }, page.subtitle)),
      status.updated_at && h("a", { class: "fresh", href: "#model" }, icon("bolt"), h("span", {}, "Prices ", h("span", { "data-stamp": status.updated_at }, ago(status.updated_at)))),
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
    h("h3", {}, "New picks"),
    tellMe(),
    h("h3", {}, "Odds"),
    segments("Odds", [{ key: "decimal", name: "Decimal (1.91)" }, { key: "american", name: "American (\u2212110)" }], settings.odds, (key) => change({ odds: key })),
    h("h3", {}, "Look"),
    segments("Look", [{ key: "", name: "Automatic" }, { key: "light", name: "Light" }, { key: "dark", name: "Dark" }], settings.theme, (key) => change({ theme: key })),
    h("h3", {}, "Bankroll"),
    h("label", { class: "field" }, h("span", {}, "Money you set aside for betting, in dollars (optional)"),
      h("input", { type: "number", min: "0", inputmode: "decimal", value: settings.bankroll, onchange: (event) => { saveSettings({ bankroll: event.target.value }); draw(true); } })),
    h("p", { class: "quiet" }, "Used only to turn stake limits into dollars. It stays in this browser."),
    phone,
    h("h3", {}, "How the app learns"),
    h("p", { class: "quiet" }, "How fresh the stats, prices and injuries are, what runs next, and which versions of the model were tested."),
    h("a", { class: "button tonal", href: "#model", onclick: () => document.getElementById("dialog").close() }, "Look at the model"),
    h("h3", {}, "Who guarded whom"),
    h("p", { class: "quiet" }, `Whether our forecast uses which defender guarded which player. It is ${status.who_guarded_whom ? "on" : "off"}. To change it, set MATCHUPS=true or MATCHUPS=false in the .env file, then start the app again.`),
    h("p", { class: "quiet" }, `Version ${status.version}`),
  ]);
}

// Browsers only allow messages from a page on this computer, not from one opened over Wi-Fi.
const canTell = "Notification" in window && isSecureContext;
function tellMe() {
  if (!canTell) return h("p", { class: "quiet" }, "Only the computer that runs the app can show a message when there is a new pick.");
  const blocked = Notification.permission === "denied";
  return h("div", { class: "stack tight" },
    toggle("Show a message when there is a new pick", settings.tell && Notification.permission === "granted", async (on) => {
      saveSettings({ tell: on && await Notification.requestPermission() === "granted" });
      openSettings();
    }),
    h("p", { class: "quiet" }, blocked ? "Your browser blocks messages from this page. Allow them in its site settings first."
      : "On past prices, half of the good ones were gone after 20 minutes. Keep this page open, also behind other windows. Only for the betting apps chosen above."));
}

const LISTED = 10; // the most picks the app sends for one sportsbook
let told = 0; // the time of the latest pick you were told about
function tell(first) {
  const fresh = status.newest.filter((pick) => new Date(pick.found_at) > told && settings.books.includes(pick.book));
  told = Math.max(told, ...status.newest.map((pick) => new Date(pick.found_at)));
  if (first || !fresh.length || !settings.tell || !canTell || Notification.permission !== "granted") return;
  const name = (key) => status.books.find((book) => book.key === key).name;
  const more = settings.books.some((key) => fresh.filter((pick) => pick.book === key).length >= LISTED) ? "+" : "";
  const lines = fresh.slice(0, 4).map((pick) => `${pick.label}, ${odds(pick.price)} at ${name(pick.book)}`);
  if (fresh.length > 4) lines.push(`and ${fresh.length - 4}${more} more`);
  const message = new Notification(fresh.length === 1 ? "New pick" : `${fresh.length}${more} new picks`, { body: lines.join("\n"), icon: "icon.svg", tag: "picks" });
  message.onclick = () => { focus(); location.hash = "picks"; message.close(); };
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
  if (status && next.version !== status.version) return location.reload(); // the app was updated
  const isNew = first || next.updated_at !== status.updated_at || next.problem !== status.problem;
  const newScores = !first && next.scores_at !== status.scores_at;
  status = next;
  if (isNew) tell(first);
  if (!isNew) {
    if (newScores && here() === "games" && !document.getElementById("dialog").open) draw(true);
    else if (newScores) drawNav();
    return;
  }
  if (status.updated_at) games = await api("games");
  // New prices are rated in place on My bet, so that a half-typed bet is not lost.
  const half = main.querySelector(".builder") && status.updated_at;
  if (half) buildScreen.refresh();
  else draw(!first);
}

addEventListener("hashchange", () => { document.getElementById("dialog").close(); draw(); main.focus({ preventScroll: true }); });
addEventListener("redraw", () => draw(true));
addEventListener("slip", () => { drawNav(); if (here() === "build") buildScreen.refresh?.(); });
matchMedia("(min-width: 1100px)").addEventListener("change", () => status && draw(true));
await refresh(true);
function tick() {
  refresh(!status);
  gamesScreen.tick();
  if (here() === "placed" && !document.hidden) placedScreen.tick().catch(() => {}); // it asks again soon
  for (const node of document.querySelectorAll("[data-stamp]")) node.textContent = ago(node.dataset.stamp);
}
setInterval(tick, 20000);
setInterval(() => { if (!status?.updated_at && !document.hidden) refresh(!status); }, 3000); // still starting up
// Phones stop the clock of a hidden page, so catch up as soon as it is looked at again.
document.addEventListener("visibilitychange", () => { if (!document.hidden) tick(); });
