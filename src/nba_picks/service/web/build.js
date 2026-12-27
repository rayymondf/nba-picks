// Build a bet or parlay and see it rated at every sportsbook the user chose.
import { factorList, parts, rules, stake } from "./details.js";
import { api, capital, chanceBar, chips, h, icon, matchup, notice, odds, percent, redraw, saveSettings, say, score, settings, signed } from "./ui.js";

const STATS = { player_points: "Points", player_rebounds: "Rebounds", player_assists: "Assists", player_threes: "Threes" };
const LINES = { h2h: "To win", spreads: "Spread", totals: "Total points" };
const MOST = 6;
const slip = JSON.parse(sessionStorage.getItem("slip") || "[]");
const typed = {}; // book -> { legs: [], parlay }
const form = { kind: "player", market: "player_points", side: "over", line: "" };

const same = (a, b) => ["game_id", "market", "side", "line", "player_id"].every((key) => a[key] === b[key]);
function changed() {
  for (const book of Object.keys(typed)) delete typed[book];
  sessionStorage.setItem("slip", JSON.stringify(slip));
}

export function add({ game_id, market, side, line, player_id, label }) {
  const bet = { game_id, market, side, line, player_id, label };
  if (slip.some((leg) => same(leg, bet))) return say("That bet is already in your list.");
  if (slip.length === MOST) return say(`A parlay can have at most ${MOST} legs here.`);
  slip.push(bet);
  changed();
  document.getElementById("dialog").close();
  say("Added to my bet.");
  dispatchEvent(new Event("slip"));
}
export const count = () => slip.length;

const select = (label, value, options, change) => h("label", { class: "field" }, h("span", {}, label),
  h("select", { onchange: (event) => change(event.target.value) }, options.map((option) =>
    option.group
      ? h("optgroup", { label: option.group }, option.items.map((item) => h("option", { value: item.key, selected: String(item.key) === String(value) }, item.name)))
      : h("option", { value: option.key, selected: String(option.key) === String(value) }, option.name))));

export async function buildScreen(status, games) {
  const names = Object.fromEntries(status.books.map((book) => [book.key, book.name]));
  // Legs from an earlier day cannot be rated any more.
  const current = slip.filter((leg) => games.some((game) => game.game_id === leg.game_id));
  if (current.length < slip.length) {
    slip.splice(0, slip.length, ...current);
    changed();
  }
  const builder = h("section", { class: "builder", "aria-label": "Add a bet" });
  const results = h("section", { class: "results", "aria-label": "Ratings" });
  let lines = [];

  async function loadLines() {
    const player = form.kind === "player" ? `?player_id=${form.player_id}` : "";
    try { lines = await api(`lines/${form.game_id}${player}`); } catch { lines = []; }
    form.line = "";
    drawForm();
  }

  function drawForm() {
    const game = games.find((each) => each.game_id === form.game_id);
    const isPlayer = form.kind === "player";
    const markets = isPlayer ? STATS : LINES;
    const teamBet = form.market === "h2h" || form.market === "spreads";
    const sides = teamBet
      ? [{ key: "away", name: game.away_name }, { key: "home", name: game.home_name }]
      : [{ key: "over", name: "Over" }, { key: "under", name: "Under" }];
    if (!sides.some((side) => side.key === form.side)) form.side = sides[0].key;
    const offered = lines.filter((bet) => bet.market === form.market && bet.side === form.side && bet.line !== null);
    const input = h("input", { type: "number", step: "0.5", inputmode: "decimal", value: form.line, required: true,
      oninput: (event) => { form.line = event.target.value; } });
    const teams = [...new Set(game.players.map((player) => player.team))].sort();
    redraw(builder,
      h("h2", {}, "Add a bet"),
      select("Game", form.game_id, games.map((each) => ({ key: each.game_id, name: matchup(each) })), (value) => {
        form.game_id = Number(value);
        form.player_id = games.find((each) => each.game_id === form.game_id).players[0].player_id;
        loadLines();
      }),
      chips("Kind of bet", [{ key: "player", name: "Player" }, { key: "game", name: "Game" }], (key) => key === form.kind, (key) => {
        form.kind = key;
        form.market = key === "player" ? "player_points" : "h2h";
        loadLines();
      }),
      isPlayer && select("Player", form.player_id, teams.map((team) => ({
        group: team,
        items: game.players.filter((player) => player.team === team).map((player) => ({ key: player.player_id, name: player.player_name })),
      })), (value) => { form.player_id = Number(value); loadLines(); }),
      chips("Stat", Object.entries(markets).map(([key, name]) => ({ key, name })), (key) => key === form.market, (key) => { form.market = key; form.line = ""; drawForm(); }),
      chips("Side", sides, (key) => key === form.side, (key) => { form.side = key; form.line = ""; drawForm(); }),
      form.market !== "h2h" && [
        !offered.length && h("p", { class: "quiet" }, "No app has a line up for this yet. You can still type the one you want."),
        offered.length > 0 && [h("p", { class: "label" }, "Lines on offer"),
          chips("Lines on offer", offered.map((bet) => ({ key: bet.line, name: form.market === "spreads" ? signed(bet.line / 100) : String(bet.line),
            note: `${Object.keys(bet.prices).length} app${Object.keys(bet.prices).length > 1 ? "s" : ""}` })),
          (key) => String(key) === String(form.line), (key) => { form.line = String(key); drawForm(); })],
        h("label", { class: "field" }, h("span", {}, offered.length ? "Or type a line" : "Line shown in your app"), input),
      ],
      h("button", { type: "button", class: "button filled", onclick: addForm }, icon("add"), "Add to my bet"),
    );
  }

  function addForm() {
    const line = form.market === "h2h" ? null : form.line === "" ? NaN : Number(form.line);
    if (Number.isNaN(line)) return say("Choose or type a line first.");
    add({ game_id: form.game_id, market: form.market, side: form.side, line, player_id: form.kind === "player" ? form.player_id : null });
  }

  const priceField = (id, label, value, change) => h("label", { class: "field small" }, h("span", {}, label),
    h("input", { value: value || "", placeholder: "1.91 or -110", maxlength: "10", "data-id": id,
      oninput: (event) => change(event.target.value.trim() || null), onchange: rate }));

  function bookCard(book, result, { judged, chance, same_game }) {
    const mine = (typed[book] ||= { legs: [], parlay: null });
    const isParlay = judged.length > 1;
    const complete = result.legs.length > 0 && result.legs.every(Boolean);
    const rating = isParlay ? result.parlay : complete && result.legs[0].rating;
    const price = isParlay ? result.parlay?.price : complete && result.legs[0].price;
    const waiting = result.legs.length ? result.legs.flatMap((leg, at) => (leg ? [] : [at])) : [];
    const reason = same_game && !mine.parlay
      ? "Type the price your app shows for the whole parlay."
      : result.problem
      ? `${capital(result.problem)}.`
      : isParlay
        ? `The feed has no price for ${waiting.length} of ${judged.length} legs. Type what your app shows for the whole parlay, or for each leg.`
        : "The feed has no price for this bet. Type the one in your app.";
    const open = waiting.length > 0 || mine.legs.some(Boolean) || result.problem;
    return h("article", { class: "card book" },
      rating && score(rating),
      h("div", { class: "card-text" }, h("h3", {}, names[book]),
        !rating && h("p", { class: "quiet" }, reason)),
      rating && h("span", { class: "price" }, odds(price), h("span", { class: "quiet" }, `${signed(rating.value)}% return`)),
      rating && chanceBar(chance, price),
      rating && rules(rating), rating && stake(rating),
      h("details", { open: Boolean(open) }, h("summary", {}, "Prices"), h("div", { class: "prices" },
        isParlay && priceField(`${book} parlay`, same_game ? "Whole parlay" : "Whole parlay, if your app differs", mine.parlay, (value) => { mine.parlay = value; }),
        !same_game && judged.map((leg, at) => priceField(`${book} ${at}`,
          result.legs[at] && !mine.legs[at] ? `${leg.label} (feed: ${odds(result.legs[at].price)})` : leg.label,
          mine.legs[at], (value) => { mine.legs[at] = value; })))),
      rating && h("details", { "data-id": `${book} score` }, h("summary", {}, "Score"), parts(rating)));
  }

  function together({ judged, chance }) {
    const apart = judged.reduce((total, leg) => total * leg.chance, 1);
    return h("div", { class: "together" },
      h("p", {}, h("strong", {}, percent(chance)), " chance that all of them win. ",
        `The price has to pay more than ${odds(1 / chance)} to be worth it.`),
      h("p", { class: "quiet" }, `Results in one game affect each other. If they didn't, the chance would be ${percent(apart)}.`));
  }

  let asked = 0;
  async function rate() {
    const turn = ++asked;
    const books = settings.books;
    const heading = h("h2", {}, slip.length > 1 ? `My ${slip.length}-leg parlay` : "My bet");
    const apps = chips("Rate it at", status.books, (key) => books.includes(key), (key) => {
      saveSettings({ books: books.includes(key) ? books.filter((each) => each !== key) : [...books, key] });
      rate();
    }, "check");
    if (!slip.length) {
      return redraw(results, heading, h("div", { class: "empty" }, h("p", {},
        "Add a bet to see its rating. Add more, from the same game or others, to make a parlay.")));
    }
    let reply = { judged: [], books: {} };
    let problem;
    if (books.length) {
      const legs = slip.map(({ label, ...bet }) => bet);
      const request = Object.fromEntries(books.map((book) => [book, typed[book] || {}]));
      try { reply = await api("rate", { legs, books: request }); } catch (error) { problem = error.message; }
    }
    if (turn !== asked) return;
    const order = Object.entries(reply.books).sort(([, a], [, b]) => {
      const value = (result) => (slip.length > 1 ? result.parlay?.value : result.legs[0]?.rating.value) ?? -Infinity;
      return value(b) - value(a) || 0;
    });
    redraw(results, 
      h("div", { class: "row" }, heading, h("button", { type: "button", class: "button text", onclick: () => { slip.length = 0; changed(); dispatchEvent(new Event("slip")); } }, "Clear")),
      h("ul", { class: "slip" }, slip.map((leg, at) => {
        const judgment = reply.judged[at];
        return h("li", {},
          h("div", { class: "row" },
            h("div", {}, h("strong", {}, judgment?.label || leg.label || "Bet"),
              judgment && h("p", { class: "quiet" }, `Our chance ${percent(judgment.chance)}. We expect ${judgment.expected.toFixed(1)}.`)),
            h("button", { type: "button", class: "icon-button", "aria-label": `Remove ${judgment?.label || "bet"}`,
              onclick: () => { slip.splice(at, 1); changed(); dispatchEvent(new Event("slip")); } }, icon("delete"))),
          judgment && h("details", { "data-id": `why ${JSON.stringify(leg)}` }, h("summary", {}, "Why"), factorList(judgment.factors)));
      })),
      problem && notice("bad", "warning", capital(problem)),
      reply.same_game && together(reply),
      h("p", { class: "label" }, "Rate it at"), apps,
      ...(books.length ? order.map(([book, result]) => bookCard(book, result, reply)) : [h("p", {}, "Choose at least one sportsbook.")]));
  }

  if (!games.some((game) => game.game_id === form.game_id)) {
    form.game_id = games[0].game_id;
    form.player_id = games[0].players[0].player_id;
  }
  buildScreen.refresh = rate;
  const line = form.line;
  await Promise.all([loadLines(), rate()]);
  form.line = line;
  drawForm();
  return { title: "My bet", subtitle: "Rated by the same rules as the top picks", content: h("div", { class: "two-pane even" }, builder, results) };
}
