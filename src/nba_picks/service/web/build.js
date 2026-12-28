// Build a bet or parlay and see it rated at every sportsbook the user chose.
import { factorList, parts, reasons, stakes } from "./details.js";
import { parts as switcher, writeDown } from "./diary.js";
import { explorer, loadPlayer } from "./explorer.js";
import { help } from "./help.js";
import { LINES, STATS, api, button, capital, chips, dot, fill, grade, h, icon, matchup, notice, odds, percent, redraw, saveSettings, say, segments, settings, short, signed, statBet, whyNot } from "./ui.js";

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
  // Our chances are for the whole game, so a game that has started cannot be rated any more.
  const started = (id) => new Date(games.find((game) => game.game_id === id).starts_at) <= Date.now();
  const waiting = games.filter((game) => !started(game.game_id));
  const players = waiting.flatMap((game) => game.players.map((player) => ({ ...player, game })));

  function drawForm() {
    redraw(builder,
      h("h2", {}, "Add a bet"),
      segments("Kind of bet", [{ key: "player", name: "Player" }, { key: "game", name: "Game" }], form.kind, (key) => { form.kind = key; drawForm(); }),
      !waiting.length ? h("p", { class: "quiet" }, "Every game of the day has started. The next day's bets appear after the last tip-off.")
        : form.kind === "player" ? playerForm() : gameForm());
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
    const game = waiting.find((each) => each.game_id === form.game_id) || waiting[0];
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
        waiting.map((each) => h("option", { value: each.game_id, selected: each.game_id === game.game_id }, matchup(each))))),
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

  const answer = (result) => (slip.length > 1 ? result.parlay : result.legs[0]);
  const ratingOf = (result) => (slip.length > 1 ? result.parlay : result.legs[0]?.rating) || null;

  // One row for each app: its price, which can be typed over, and what the bet returns there.
  function appRow([book, result], chosen, same_game) {
    const mine = (typed[book] ||= { legs: [], parlay: null });
    const isParlay = slip.length > 1;
    const own = isParlay ? mine.parlay : mine.legs[0];
    const rating = ratingOf(result);
    const feed = !own && rating ? odds(answer(result).price) : "";
    const input = h("input", { value: own || feed, placeholder: "Type price", maxlength: "10", "aria-label": `Price at ${names[book]}`, "data-id": `${book} price`, inputmode: settings.odds === "decimal" ? "decimal" : "text",
      onfocus: () => input.select(),
      oninput: () => {
        const text = input.value.trim().replace("\u2212", "-");
        const next = !text || input.value === feed ? null : text;
        if (isParlay) mine.parlay = next; else mine.legs[0] = next;
      }, onchange: () => { form.book = book; rate(); } });
    return h("li", { class: "app-row", "aria-current": String(book === chosen) },
      h("button", { type: "button", class: "app-name", "aria-pressed": String(book === chosen), onclick: () => { form.book = book; rate(); } }, names[book],
        h("span", { class: "quiet" }, same_game && !own ? "" : result.problem ? `${capital(result.problem)}.` : own ? "Your price" : rating ? "" : "No price here")),
      input,
      h("b", { class: rating?.realistic > 0 ? "up" : "" }, rating ? (rating.realistic === null ? "Unknown" : `${signed(rating.realistic)}%`) : "\u2013"));
  }

  // The answer first: bet or skip, where, and the one reason that matters most.
  function verdict(book, result, own, best) {
    const rating = result && ratingOf(result);
    if (!rating) {
      return h("article", { class: "card verdict-card" }, h("h3", {}, "Type a price to rate it"),
        h("p", { class: "quiet" }, result?.problem ? `${capital(result.problem)}.` : `By our own numbers it wins ${percent(own)} of the time. Type what ${book ? names[book] : "your app"} pays below to see if that is worth it.`),
        !result?.problem && slip.length === 1 && STATS[slip[0].market] && h("p", { class: "quiet" }, "None of these apps has this exact line in our prices. Open “Recent games and other lines” to see the lines they do have."));
    }
    const { price } = answer(result);
    const { chance } = rating;
    const checked = rating.realistic !== null;
    const needed = 1 / price;
    const good = rating.recommended;
    const title = good ? `Good bet at ${names[book]}` : rating.realistic > 0 ? "Close, but not a pick" : "Skip this one";
    const enough = checked && price >= rating.worth_from;
    return h("article", { class: `card verdict-card ${good ? "good" : ""}` },
      h("div", { class: "row" }, h("h3", {}, title), h("span", {}, grade(rating), good && help("score"))),
      h("p", {}, `${checked ? "The other sportsbooks and our own numbers together say" : "By our own numbers"} it wins ${percent(chance)} of the time. ${names[book]} pays ${odds(price)}, which has to win ${percent(needed)} to break even.`),
      h("div", { class: "gauge", role: "img", "aria-label": `Chance ${percent(chance)}, needed ${percent(needed)}` },
        h("span", { class: "track big-track" }, h("i", { style: { width: percent(chance, 1) } }), h("em", { style: { left: percent(needed, 1) } })),
        h("p", { class: "ends" }, h("span", {}, `Chance ${percent(chance)}`), h("span", {}, `The line marks ${percent(needed)}, break even`))),
      checked && h("p", {}, h("strong", {}, `Worth it from ${odds(rating.worth_from)}`), enough ? " and up, so this price is high enough." : ", and this price is lower than that.", help("worth")),
      !good && best && h("p", {}, h("strong", {}, `It is a good bet at ${names[best[0]]}, `), `which pays ${odds(answer(best[1]).price)}.`),
      !good && h("div", {}, h("p", {}, h("strong", {}, "Why it is not a pick"), help("rules")), whyNot(rating)));
  }

  // What we expect tonight, and how often this bet would have won lately.
  function outlook(leg, judgment) {
    const game = games.find((each) => each.game_id === leg.game_id);
    if (!STATS[leg.market]) {
      const margin = game.expected_margin;
      return h("p", { class: "quiet" }, ["h2h", "spreads"].includes(leg.market)
        ? `We expect the ${short(margin >= 0 ? game.home_name : game.away_name)} to win by ${Math.abs(margin).toFixed(1)}.` : `We expect ${judgment.expected.toFixed(1)} points.`);
    }
    const { key, yesNo, name } = STATS[leg.market];
    const text = h("p", { class: "quiet" }, yesNo ? "" : `We expect ${judgment.expected.toFixed(1)} ${name.toLowerCase()}.`);
    const player = players.find((each) => each.player_id === leg.player_id);
    if (player) loadPlayer(leg.game_id, leg.player_id, player.expected_pts).then(({ games: last }) => {
      if (!last.length) return;
      const wins = last.filter((each) => (leg.side === "over" ? each[key] > leg.line : each[key] < leg.line)).length;
      const average = last.reduce((total, each) => total + each[key], 0) / last.length;
      text.append(` It would have won ${wins} of the last ${last.length} games${yesNo ? "" : `, with ${average.toFixed(1)} on average`}.`);
    }).catch(() => {});
    return text;
  }

  // Try another line for a player and put it in place of the old one.
  function otherLines(leg, at) {
    const area = h("div", {});
    let next;
    return h("details", { "data-id": `lines ${JSON.stringify(leg)}`, ontoggle: async (event) => {
      if (!event.target.open || area.children.length) return;
      fill(area, h("div", { class: "loading" }));
      try {
        const player = players.find((each) => each.player_id === leg.player_id);
        const data = await loadPlayer(leg.game_id, leg.player_id, player?.expected_pts);
        fill(area, explorer(data, leg, (now) => { next = now; }), button("tonal wide", "Use this line instead", () => {
          const changedLeg = { ...leg, market: next.market, side: next.side, line: next.line, label: `${data.name} ${statBet(next)}` };
          if (slip.some((each) => same(each, changedLeg))) return say("That bet is already in your list.");
          slip[at] = changedLeg;
          changed();
          rate();
        }));
      } catch (error) { fill(area, notice("bad", "warning", error.message)); }
    } }, h("summary", {}, "Recent games and other lines"), area);
  }

  function together({ judged, chance }) {
    const share = (each) => percent(each, each < 0.1 ? 1 : 0);
    const apart = judged.reduce((total, leg) => total * leg.chance, 1);
    return h("div", { class: "together" },
      h("p", {}, h("strong", {}, share(chance)), " chance that all of them win, by our own numbers. ",
        `At that chance the price has to pay more than ${odds(1 / chance)}.`),
      h("p", { class: "quiet" }, `Results in one game affect each other. If they didn't, the chance would be ${share(apart)}.`),
      h("p", { class: "quiet" }, "Sportsbooks keep more of a parlay on one game: about 19% of two bets when we checked 323 prices, against about 12% when the bets are on different games."));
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
    // Picks first, then what returns most, then the apps without a price.
    const worth = (result) => { const rating = ratingOf(result); return rating ? (rating.realistic ?? rating.value - 10) + (rating.recommended ? 100 : 0) : -Infinity; };
    const order = Object.entries(reply.books).sort(([, a], [, b]) => worth(b) - worth(a) || 0);
    const [book, result] = order.find(([key]) => key === form.book) || order[0] || [];
    const chance = reply.chance;
    const rating = result && ratingOf(result);
    const late = slip.filter((leg) => started(leg.game_id)).length;
    // In a parlay, the leg that costs the most at this app.
    const costs = slip.length > 1 && result ? result.legs.map((leg) => leg?.rating.realistic ?? 0) : [];
    const weakest = Math.min(0, ...costs);
    redraw(results,
      h("div", { class: "row" }, heading, h("button", { type: "button", class: "button text", onclick: () => { slip.length = 0; changed(); dispatchEvent(new Event("slip")); } }, "Clear")),
      h("ul", { class: "slip" }, slip.map((leg, at) => {
        const judgment = reply.judged[at];
        return h("li", {}, h("div", { class: "row" },
          h("div", { class: "leg" }, dot(STATS[leg.market]?.color), h("div", {}, h("strong", {}, judgment?.label || leg.label || "Bet"),
            judgment && h("p", { class: "quiet" }, started(leg.game_id) ? "This game has started" : `Wins ${percent(result?.legs[at]?.chance ?? judgment.chance)} of the time`, rating && weakest < 0 && costs[at] === weakest && ". The weakest leg: it lowers the return"))),
          h("button", { type: "button", class: "icon-button", "aria-label": `Remove ${judgment?.label || "bet"}`,
            onclick: () => { slip.splice(at, 1); changed(); dispatchEvent(new Event("slip")); } }, icon("delete"))));
      })),
      problem && notice("bad", "warning", capital(problem)),
      late > 0 && h("article", { class: "card verdict-card" }, h("h3", {}, "Too late for this one"),
        h("p", {}, late < slip.length ? "At least one of these games has started. Remove it to rate the rest." : "The game has started, and our chances only count before tip-off. Follow it on Games."),
        late < slip.length && button("tonal", "Remove started games", () => { slip.splice(0, slip.length, ...slip.filter((leg) => !started(leg.game_id))); changed(); dispatchEvent(new Event("slip")); }, "delete")),
      late === 0 && reply.judged.length > 0 && verdict(book, result, chance, order.find(([, each]) => ratingOf(each)?.recommended)),
      late === 0 && reply.same_game && together(reply),
      late === 0 && reply.judged.length > 0 && h("section", { class: "card" },
        h("div", { class: "app-row app-head" }, h("h3", {}, "Your apps"), h("span", { class: "quiet" }, "Price", help("prices")), h("span", { class: "quiet" }, "Return", help("realistic"))),
        h("ul", {}, order.map((each) => appRow(each, book, reply.same_game)))),
      h("details", { "data-id": "apps", open: !books.length }, h("summary", {}, "Choose which apps to compare"), apps),
      reply.judged.map((judgment, at) => h("section", { class: "card" },
        h("h3", {}, slip.length > 1 ? judgment.label : `What moves our own ${percent(judgment.chance)}`, help("factors")), outlook(slip[at], judgment),
        slip.length > 1 ? h("details", { "data-id": `reasons ${JSON.stringify(slip[at])}` }, h("summary", {}, `What moves our own ${percent(judgment.chance)}`), reasons(judgment.factors)) : reasons(judgment.factors),
        STATS[slip[at].market] && !STATS[slip[at].market].yesNo && otherLines(slip[at], at),
        h("details", { "data-id": `why ${JSON.stringify(slip[at])}` }, h("summary", {}, "Every factor"), factorList(judgment.factors)))),
      late === 0 && rating && h("section", { class: "card" }, h("h3", {}, "What you could win"), stakes(answer(result).price, rating),
        slip.length === 1 && button("tonal", "I placed this", () => writeDown([{ ...slip[0], label: reply.judged[0].label, book, price: answer(result).price, stake: settings.stake || 10 }], status.books), "check")),
      late === 0 && rating?.recommended && h("details", { "data-id": "score" }, h("summary", {}, "How the score was made"), parts(rating)));
  }

  if (!players.some((player) => player.player_id === form.player_id)) form.player_id = null;
  // Once another game has started, its players go from the form too.
  const begun = games.length - waiting.length;
  buildScreen.refresh = () => (games.filter((game) => started(game.game_id)).length === begun ? rate() : dispatchEvent(new Event("redraw")));
  drawForm();
  await rate();
  return { title: "My bet", subtitle: "Build any bet or parlay. It is rated by the same rules as today's bets.", content: h("div", { class: "stack" }, switcher("build"), h("div", { class: "two-pane even" }, builder, results)) };
}
