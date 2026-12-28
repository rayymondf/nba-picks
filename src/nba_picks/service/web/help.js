// The small "?" beside a term. Point at it, tap it, or move to it with Tab to read what it means.
import { h } from "./ui.js";

// The numbers in here are checked against the real rules by tests/test_help.py.
const TEXTS = {
  rules: ["Passes every rule", [
    "The injury report is fresh, and the player is not listed as questionable.",
    "The player has at least 15 games this season, and we expect at least 15 minutes tonight. It is not his first game back after 17 days or more.",
    "At least 2 basketball factors help the bet, and none is strongly against it.",
    "The price is under 5 minutes old, and another sportsbook has the same bet.",
    "We expect to get back at least 3% more than you put in, and it still doesn't lose money when we are more careful.",
    "Its realistic return is at least 2%. That is our edge cut to the share that has held up against real prices.",
    "It wins at least 40% of the time.",
    "Our chance is within 12 points of the sportsbooks' chance. A bigger gap usually means there is news we missed.",
    "Our chance for who wins his game is within 20 points of the sportsbooks' chance. If not, a key player may be out.",
    "It is not a game line, because we have not shown we can beat those yet.",
  ], "Passing makes it a pick. It does not make it a sure win."],
  trial: ["Testing the rules", ["Each row is a rule. It counts the bets that passed every other rule and failed only this one.", "Compare its return with the return of our picks. One night says little: a rule is changed only after enough games show the same thing."]],
  checked: ["Prices checked", ["Every price this sportsbook has for these games: each player, stat, line, over and under. All of them go through the same rules each time prices are fetched. The list shows the best line for each player and stat."]],
  chance: ["Chance of winning", ["How often we think this bet wins, from basketball stats and injury news only. Prices are never used."]],
  realistic: ["Realistic return", ["What you would get back on average for each dollar, after cutting our edge to the share that has held up against real prices so far.", "+3% means about 3 cents of profit for each dollar bet, over many bets."]],
  factors: ["For and against", ["Each number is what that fact adds to or takes off the chance of winning, compared with an ordinary night. +3% means the chance is 53% instead of 50%, for example."]],
  prices: ["Price in your app", ["The odds your app shows next to the bet, such as 1.91 or -110. We fill in the latest price we have, so you can usually leave it.", "Type over it if your app shows something else. bet365 has no free price feed, so there you always type it."]],
  worth: ["Worth it from", ["The lowest price at which this bet pays enough for its risk. If your app pays less than this, skip it."]],
  needs: ["Needs to win", ["How often a bet at this price must win to break even. If our chance is higher, the price is in your favour."]],
  score: ["Score and grade", ["Out of 100: up to 35 points for the return, 25 for the chance of winning, 15 for basketball factors, 15 for how sure we are and 10 for the price against other sportsbooks.", "A is 70 or more, B is 55, C is 40."]],
  parlays: ["Parlays", ["Every leg must win. We only join bets that pass every rule, from different games, with 3 legs at most. Together they must return at least 5% and win at least 40% of the time."]],
  every: ["Every pick", ["Each bet that passed every rule that night, saved before tip-off at the first price that passed. The same bet at several sportsbooks is listed once, at the best price of that moment.", "Several bets on one player usually win or lose together, so one night says little."]],
  closer: ["Us against the sportsbooks", ["We compare our chance with the sportsbooks' chance for every finished line, and see whose was nearer to what happened.", "Left of the tie line means the sportsbooks were nearer, right means we were. The shaded band shows how far luck alone could move the dot, and appears after 5 games."]],
  honest: ["Are the chances honest?", ["When we say 60%, it should happen about 60 times in 100. Each dot is a group of forecasts, and a bigger dot holds more of them. Dots on the line are right, dots above it happened more often than we said."]],
  trust: ["When we disagree", ["When our chance and the sportsbooks' chance differ, the truth is usually somewhere between. This is how far towards ours it has been. It is used to hold back weak picks, never to change our chance."]],
  close: ["The closing price", ["The last price before the game starts. It is the hardest one to beat, so getting a better price than it is the best early sign that picks are good."]],
};

export function help(term) {
  const [title, lines, end] = TEXTS[term];
  const tip = h("div", { class: "tip", popover: "auto", role: "tooltip" }, h("strong", {}, title),
    lines.length > 2 ? h("ul", {}, lines.map((line) => h("li", {}, line))) : lines.map((line) => h("p", {}, line)), end && h("p", {}, end));
  const show = () => {
    if (tip.matches(":popover-open")) return;
    tip.showPopover();
    const at = mark.getBoundingClientRect(), box = tip.getBoundingClientRect();
    const below = at.bottom + box.height + 8 < innerHeight || at.top < box.height + 8;
    tip.style.left = `${Math.max(8, Math.min(innerWidth - box.width - 8, at.left + at.width / 2 - box.width / 2))}px`;
    tip.style.top = `${Math.max(8, Math.min(innerHeight - box.height - 8, below ? at.bottom : at.top - box.height))}px`;
  };
  const hide = () => tip.isConnected && tip.matches(":popover-open") && tip.hidePopover();
  const mark = h("button", { type: "button", class: "help", "aria-label": `What does “${title}” mean?`,
    onclick: (event) => { event.preventDefault(); show(); }, onfocus: () => mark.matches(":focus-visible") && show(), onblur: hide }, "?");
  return h("span", { class: "help-spot",
    onpointerenter: (event) => event.pointerType === "mouse" && show(), onpointerleave: (event) => event.pointerType === "mouse" && hide() }, mark, tip);
}
