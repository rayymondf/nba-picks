// How fresh the data is, what runs next, and what the nightly training found.
import { columns } from "./charts.js";
import { ago, api, button, capital, h, icon, notice, percent, say, shortDay, signed } from "./ui.js";

const STAT_NAMES = { minutes: ["Minutes", "var(--on-surface-variant)"], pts: ["Points", "var(--points)"], reb: ["Rebounds", "var(--rebounds)"], ast: ["Assists", "var(--assists)"], fg3m: ["Threes", "var(--threes)"], stl: ["Steals", "var(--primary)"], blk: ["Blocks", "var(--primary)"], tov: ["Turnovers", "var(--primary)"] };
const when = (stamp) => new Date(stamp).toLocaleString("en-CA", { weekday: "short", hour: "numeric", minute: "2-digit" });

const source = (symbol, name, value, every, stale) => h("li", { class: stale ? "source stale" : "source" }, icon(symbol),
  h("div", {}, h("strong", {}, name), h("p", { class: "quiet" }, every)), h("b", {}, value));

async function start(job, text) {
  try { await api(`run/${job}`, {}); say(text); setTimeout(() => dispatchEvent(new Event("redraw")), 1500); } catch (error) { say(capital(error.message)); }
}

// A version can be ten changes away from the one in use. The newest ones say enough.
function short(changes) {
  const all = changes.split(", "), earlier = all.length - 2;
  return earlier > 1 ? `${all.slice(-2).join(", ")}, and ${earlier} earlier changes` : changes;
}

const second = (test) => test && ` The best one was then tried on other games and ${test.passed ? "won again, so it is in use" : "did not win again, so it was not used"} (${signed(test.gain, 2)}%).`;

function versions(training, shown = 8) {
  const tried = (training.tried || []).slice(0, shown);
  if (!tried.length) return h("p", { class: "quiet" }, "No other versions have been tested yet. \"Train now\" tests some for an hour.");
  const most = Math.max(0.002, ...tried.map((each) => Math.abs(each.gain) + 2 * each.error));
  const at = (value) => percent(0.5 + value / most / 2, 1);
  return h("ul", { class: "tried" }, tried.map((each) => h("li", { class: each.kept ? "kept" : "" },
    h("div", {}, h("strong", {}, each.name), h("p", { class: "quiet" }, short(each.changes))),
    h("span", { class: "interval", role: "img", "aria-label": `${signed(each.gain, 2)}%, give or take ${(each.error * 200).toFixed(2)}` },
      h("i", { style: { left: at(each.gain - 2 * each.error), right: `calc(100% - ${at(each.gain + 2 * each.error)})` } }), h("em", { style: { left: at(each.gain) } })),
    h("b", {}, `${signed(each.gain, 2)}%`))));
}

const tested = (training, shown) => h("div", { class: "area" }, h("h3", {}, training.title || "Points, rebounds, assists and threes"), versions(training, shown), training.tested > 0 && h("p", { class: "quiet" }, `${training.tested} tested in all, ${training.kept || 0} put to use. Last training ${ago(training.finished_at)}.`, second(training.second)));

const better = (season, stats, rest) => columns(stats.filter((stat) => season.better_by[stat] !== undefined).map((stat) => {
  const value = season.better_by[stat], name = STAT_NAMES[stat][0];
  return { value: Math.max(0, value), on: true, label: `${name} ${percent(value, 1)}`, text: `${name}: ${percent(value, 1)} fewer mistakes than the player's average` };
}), { name: "Improvement on the player's average, by stat", most: Math.max(0.01, ...Object.keys(STAT_NAMES).map((stat) => season.better_by[stat] || 0)) * 1.1, rest });

export async function modelScreen() {
  const model = await api("model");
  const { training, polls, stats } = model;
  const poll = (job) => (polls[job] ? ago(polls[job].at) : "Not yet");
  const next = [...model.jobs].sort((a, b) => new Date(a.at) - new Date(b.at));
  const season = training.season;
  const content = h("div", { class: "dashboard" },
    h("section", { class: "card hero-card" }, h("h2", {}, training.name ? capital(training.name) : "The model"),
      h("p", {}, training.summary || "It is trained again on every new day of results. \"Train now\" tests changed versions of it for an hour, and switches only when one is clearly better on games it has not seen."),
      h("div", { class: "row start wrap" },
        button("filled", model.running ? "Training now" : "Train now", () => start("train", "Training started. It runs quietly in the background."), "model_training"),
        button("tonal", "Check for new results", () => start("stats", "Checking for new results."), "refresh"))),
    h("section", { class: "card" }, h("h2", {}, "How up to date it is"), h("ul", { class: "sources" },
      source("sports_basketball", "Game results", stats.newest_game ? `Through ${shortDay(stats.newest_game)}` : "Not yet", "Your picks are checked minutes after each game. Once the last game of the night is over, the model trains on all of them and rates the next day. The full box scores confirm it around 7:30 AM."),
      source("payments", "Prices", poll("odds"), "From 9 AM every 5 minutes, every 2 in the last six hours before a game, and every minute in the last hour. Every 10 minutes at night, or every hour if few requests are left"),
      source("medical_services", "Injuries", poll("injuries"), "From 9 AM, as often as the prices"),
      source("sports_basketball", "Live scores", model.scores_at ? ago(model.scores_at) : "Not yet", "Every minute while games are on. Players' numbers after each quarter."),
      source("receipt_long", "Starting lineups", poll("lineups"), "Every 20 minutes, 10 AM to midnight"),
      source("neurology", "Model", training.trained_through ? `Through ${shortDay(training.trained_through)}` : "Trained daily", "Trained again after every new day of results"))),
    season && h("section", { class: "card" }, h("h2", {}, "This season so far"),
      h("p", { class: "quiet" }, `How much closer it gets than a player's own average, over ${season.games.toLocaleString("en-CA")} player games it had not seen.`),
      better(season, ["pts", "reb", "ast", "fg3m"], "Longer is better. Zero would mean it is no better than an average."),
      better(season, ["stl", "blk", "tov"], "Steals, blocks and turnovers depend more on luck.")),
    next.length > 0 && h("section", { class: "card" }, h("h2", {}, "Next up"), h("ul", { class: "sources" }, next.slice(0, 6).map((job) => h("li", { class: "source" }, icon("schedule"), h("div", {}, h("strong", {}, capital(job.name))), h("b", {}, when(job.at)))))),
    h("section", { class: "card wide" }, h("h2", {}, "Versions tested against the one in use"),
      h("p", { class: "quiet" }, "Right of the centre line means fewer mistakes on games the version had not seen. The bar shows how far luck could move it, so only a version whose whole bar is clearly to the right goes on to a second test, on other games."),
      tested(training), training.others.map((each) => tested(each, 3))),
    notice("plain", "info", "Training never looks at sportsbook prices. It learns only from games."));
  return { title: "Model", subtitle: "How fresh its data is, and how it learns", content };
}
