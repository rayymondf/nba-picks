// Build a bet or parlay and see it rated at every sportsbook the user chose.
import { ring } from "./charts.js";
import { factorList, parts, rules, stakes } from "./details.js";
import { explorer, loadPlayer } from "./explorer.js";
import { LINES, STATS, api, button, capital, chips, dot, fill, grade, h, icon, matchup, notice, odds, percent, redraw, saveSettings, say, segments, settings, short, signed, statBet } from "./ui.js";

const MOST = 6;
const slip = JSON.parse(sessionStorage.getItem("slip") || "[]");
const typed = {}; // book -> { legs: [], parlay }
const form = { kind: "player", market: "h2h", side: "home", line: "", search: "" };
let bet = null; // what the player explorer is set to

const same = (a, b) => ["game_id", "market", "side", "line", "player_id"].every((key) => a[key] === b[key]);
function changed() {
  for (const book of Object.keys(typed)) delete typed[book];
  sessionStorage.setItem("slip", JSON.stringify(slip));
}

export function add({ game_id, market, side, line, player_id, label }) {
  const next = { game_id, market, side, line, player_id: player_id ?? null, label };
  if (slip.some((leg) => same(leg, next))) return say("That bet is already in your list.");
  if (slip.length === MOST) return say(`A parlay can have at most ${MOST} legs here.`);
  slip.push(next);
  changed();
  document.getElementById("dialog").close();
  say("Added to my bet.");
  dispatchEvent(new Event("slip"));
}
export const count = () => slip.length;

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
  const players = games.flatMap((game) => game.players.map((player) => ({ ...player, game })));

  function drawForm() {
    redraw(builder,
      h("h2", {}, "Add a bet"),
      segments("Kind of bet", [{ key: "player", name: "Player" }, { key: "game", name: "Game" }], form.kind, (key) => { form.kind = key; drawForm(); }),
      form.kind === "player" ? playerForm() : gameForm());
  }

  function playerForm() {
    const found = h("ul", { class: "found" });
    const area = h("div", {});
    const search = h("input", { type: "search", value: form.search, placeholder: "Type a name", autocomplete: "off", "data-id": "search",
      oninput: (event) => { form.search = event.target.value; look(); } });

    function look() {
      const words = form.search.toLowerCase().split(/\s+/).filter(Boolean);
      const hits = players.filter((player) => words.every((word) => `${player.player_name} ${player.team}`.toLowerCase().includes(word)))
        .sort((a, b) => b.expected_pts - a.expected_pts).slice(0, 6);
      fill(found, hits.length ? hits.map((player) => h("li", {}, h("button", { type: "button", class: "found-player", "aria-pressed": String(player.player_id === form.player_id), onclick: () => choose(player) },
        h("span", {}, player.player_name), h("span", { class: "quiet" }, `${short(player.team)}, ${player.expected_pts.toFixed(0)} points expected`))))
        : h("li", { class: "quiet" }, "Nobody with that name is expected to play."));
    }
    async function choose(player, keep = false) {
      form.player_id = player.player_id;
      look();
      fill(area, h("div", { class: "loading" }));
      try {
        const data = await loadPlayer(player.game.game_id, player.player_id, player.expected_pts);
        if (form.player_id !== player.player_id) return;
        const start = keep && bet ? bet : { market: "player_points", side: "over" };
        fill(area, h("h3", {}, player.player_name), explorer(data, start, (next) => { bet = next; }),
          button("filled wide", "Add to my bet", () => add({ ...bet, game_id: player.game.game_id, player_id: player.player_id,
            label: `${player.player_name} ${statBet(bet)}` }), "add"));
      } catch (error) { fill(area, notice("bad", "warning", error.message)); }
    }
    look();
    const chosen = players.find((player) => player.player_id === form.player_id);
    if (chosen) choose(chosen, true);
    return [h("label", { class: "field search" }, h("span", {}, "Find a player"), icon("search"), search), found, area];
  }

  function gameForm() {
    const game = games.find((each) => each.game_id === form.game_id) || games[0];
    form.game_id = game.game_id;
    const total = form.market.endsWith("total") || form.market === "totals";
    const away = (game.expected_total - game.expected_margin) / 2;
    const expected = { home_total: game.expected_total - away, away_total: away }[form.market] ?? game.expected_total;
    const names = { home_total: `${short(game.home_name)} points`, away_total: `${short(game.away_name)} points` };
    const sides = total ? [{ key: "over", name: "Over" }, { key: "under", name: "Under" }]
      : [{ key: "away", name: short(game.away_name) }, { key: "home", name: short(game.home_name) }];
    if (!sides.some((side) => side.key === form.side)) form.side = sides[0].key;
    return [
      h("label", { class: "field" }, h("span", {}, "Game"), h("select", { "data-id": "game", onchange: (event) => { form.game_id = Number(event.target.value); drawForm(); } },
        games.map((each) => h("option", { value: each.game_id, selected: each.game_id === game.game_id }, matchup(each))))),
      chips("Bet on", Object.entries(LINES).map(([key, name]) => ({ key, name: names[key] || name })), (key) => key === form.market, (key) => { form.market = key; form.line = ""; drawForm(); }),
      segments("Side", sides, form.side, (key) => { form.side = key; }),
      form.market !== "h2h" && h("label", { class: "field" }, h("span", {}, "Line shown in your app"),
        h("input", { type: "number", step: "0.5", inputmode: "decimal", value: form.line, "data-id": "line", placeholder: total ? expected.toFixed(0) : "-4.5",
          oninput: (event) => { form.line = event.target.value; } })),
      h("p", { class: "quiet" }, total ? `We expect ${expected.toFixed(0)} points${names[form.market] ? "" : " in all"}.`
        : `We expect ${short(game.expected_margin >= 0 ? game.home_name : game.away_name)} to win by ${Math.abs(game.expected_margin).toFixed(1)}.`),
      button("filled wide", "Add to my bet", () => {
        const line = form.market === "h2h" ? null : form.line === "" ? NaN : Number(form.line);
        if (Number.isNaN(line)) return say("Type a line first.");
        add({ game_id: form.game_id, market: form.market, side: form.side, line });
      }, "add")];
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
      h("div", { class: "pick-top" }, h("h3", {}, names[book]), rating && grade(rating)),
      rating ? h("div", { class: "pick-main" },
        h("div", { class: "pick-text" }, h("span", { class: "bet" }, odds(price)), h("span", { class: rating.realistic > 0 ? "return up" : "return" }, rating.realistic === null ? "No other price to check against" : `${signed(rating.realistic)}% realistic return`)),
        ring(chance, 1 / price)) : h("p", { class: "quiet" }, reason),
      rating && rules(rating),
      h("details", { open: Boolean(open), "data-id": `${book} prices` }, h("summary", {}, "Prices"), h("div", { class: "prices" },
        isParlay && priceField(`${book} parlay`, same_game ? "Whole parlay" : "Whole parlay, if your app differs", mine.parlay, (value) => { mine.parlay = value; }),
        !same_game && judged.map((leg, at) => priceField(`${book} ${at}`,
          result.legs[at] && !mine.legs[at] ? `${leg.label} (feed: ${odds(result.legs[at].price)})` : leg.label,
          mine.legs[at], (value) => { mine.legs[at] = value; })))),
      rating && h("details", { "data-id": `${book} stake` }, h("summary", {}, "Stake and payout"), stakes(price, rating)),
      rating && h("details", { "data-id": `${book} score` }, h("summary", {}, "Score"), parts(rating)));
  }

  function together({ judged, chance }) {
    const share = (each) => percent(each, each < 0.1 ? 1 : 0);
    const apart = judged.reduce((total, leg) => total * leg.chance, 1);
    return h("div", { class: "together" },
      h("p", {}, h("strong", {}, share(chance)), " chance that all of them win. ",
        `The price has to pay more than ${odds(1 / chance)} to be worth it.`),
      h("p", { class: "quiet" }, `Results in one game affect each other. If they didn't, the chance would be ${share(apart)}.`));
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
      const legs = slip.map(({ label, ...leg }) => leg);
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
            h("div", { class: "leg" }, dot(STATS[leg.market]?.color), h("div", {}, h("strong", {}, judgment?.label || leg.label || "Bet"),
              judgment && h("p", { class: "quiet" }, `Our chance ${percent(judgment.chance)}. We expect ${judgment.expected.toFixed(1)}.`))),
            h("button", { type: "button", class: "icon-button", "aria-label": `Remove ${judgment?.label || "bet"}`,
              onclick: () => { slip.splice(at, 1); changed(); dispatchEvent(new Event("slip")); } }, icon("delete"))),
          judgment && h("details", { "data-id": `why ${JSON.stringify(leg)}` }, h("summary", {}, "Why"), factorList(judgment.factors)));
      })),
      problem && notice("bad", "warning", capital(problem)),
      reply.same_game && together(reply),
      h("p", { class: "label" }, "Rate it at"), apps,
      ...(books.length ? order.map(([book, result]) => bookCard(book, result, reply)) : [h("p", {}, "Choose at least one sportsbook.")]));
  }

  if (!players.some((player) => player.player_id === form.player_id)) form.player_id = null;
  buildScreen.refresh = rate;
  drawForm();
  await rate();
  return { title: "My bet", subtitle: "Build any bet or parlay. It is rated by the same rules as today's bets.", content: h("div", { class: "two-pane even" }, builder, results) };
}
