// The small "?" beside a term. Point at it, tap it, or move to it with Tab to read what it means.
import { h } from "./ui.js";

// The numbers in here are checked against the real rules by tests/test_help.py.
const TEXTS = {
  rules: ["Passes every rule", [
    "The game starts within 6 hours. Bets chosen earlier did not pay on past prices.",
    "The injury report is fresh, and the player is not listed as questionable.",
    "The player has at least 15 games this season, and we expect at least 15 minutes tonight, for overs and unders alike, because our forecast is weakest for players who play little. It is not his first game back after 17 days or more.",
    "It is a bet on points, rebounds or assists, each on its own, at any line. We test and rate the other kinds too, such as threes, steals and points + rebounds. Combined stats did well in our newest test, and for the rest we have too few bets to know. All of them must do well on new nights before they can be picks.",
    "The price was under 5 minutes old when we checked it. It can still change until the sportsbook accepts your bet. Besides, at least 2 other sportsbooks have a line close to this one.",
    "Its realistic return is at least 4%, at the chance that the other sources and our forecast give together.",
    "It wins at least 40% of the time, and at most 70%. On past prices, a good price on a more likely bet was mostly a sign that the sportsbook knew something.",
    "Our forecast is within 12 points of what the other sources think. A bigger gap usually means there is news we missed.",
    "Our forecast of who wins his game is within 20 points of the sportsbooks' chance. If not, a key player may be out.",
  ], "The realistic return is the rule that made the difference on past prices. The others are mostly caution, and we could not prove that they help. Passing makes it a pick, not a sure win."],
  likely: ["Chance of winning, at least", ["Shows only bets that win at least this often. What the chance is made of is explained under each bet.", "A higher chance means that you win more often, not that you earn more, because likely bets pay less. On 191 past games, bets picked blindly lost about 4% to 6% whether they were likely or not."]],
  returns: ["Realistic return, at least", ["Shows only bets that should earn at least this much for each dollar, on average over many bets. +5% is 5 cents for each dollar. Below 0 you lose.", "On 191 past games this number did sort good bets from bad ones: bets below 0 lost about 5%, and those that passed every rule earned about 6%, give or take 2. The rules were made on those same games, so expect less from new ones."]],
  trial: ["Testing the rules", ["Each row is a rule. It counts the bets that passed every other rule and failed only this one.", "Compare its return with the return of our picks. One night says little: a rule is changed only after enough games show the same thing."]],
  checked: ["Prices checked", ["Every price this sportsbook has for these games: each player, stat, line, over and under. All of them go through the same rules each time prices are fetched. The list shows the best line for each player and stat. Turn on \"Show every line\" for the others, except those that return less than -10%."]],
  chances: ["The chances you see", [
    "Our chance is the ring, and the number our picks use. It is 80% what the other sources think and 20% our forecast.",
    "Other sources are the other sportsbooks and betting exchanges. We work out their chance from their prices, without their cut.",
    "Our forecast comes from basketball stats and injury news alone. It never sees a price. If nobody else has a price we can compare, our chance is only this forecast.",
    "The mark on the ring is how often the bet must win to break even at its price. A ring filled past its mark means that the price is good.",
    "\"Won 7 of last 10\" only counts his last games. It is not a chance for tonight.",
  ]],
  chance: ["Chance of winning", ["How often this bet should win. We take what the other sportsbooks and betting exchanges think, without their cut, and move it 20% of the way to our forecast. In the last 6 hours before a game the exchanges count most, because on past prices they were right more often then.", "A line up to 2 away counts too: if they have 24.5 and this bet is 25.5, we work out what theirs means at 25.5.", "We leave out prices that say nothing. When the over and the under together cost far too much, nobody is really betting there.", "Our forecast comes from basketball stats and injury news only. It never sees a price. On past prices the two together did better than either alone."]],
  realistic: ["Realistic return", ["What you would win or lose on average for each dollar, at our chance, which is what the other sources and our forecast give together.", "+3% means about 3 cents of profit for each dollar bet, over many bets."]],
  factors: ["What our forecast looked at", ["This is only about our forecast, which counts for 20% of our chance. For most picks the reason is the price, which the chart above it shows.", "Each bar is what that fact adds to or takes off the chance of winning, compared with an ordinary night. +3% means the chance is 53% instead of 50%, for example."]],
  both: ["Both sides at two sportsbooks", [
    "Sportsbooks sometimes disagree about a player. If one pays enough on the over and another pays enough on the under, you can bet on both. When one loses the other wins, and it pays back more than the two cost together. If both have the same whole number and he ends on it, both are refunded.",
    "The profit is small, and with the slider below 0 it is a loss. But it does not depend on who wins or on our forecast. The risk is in placing the bets: if the second price changes after you placed the first, you hold an ordinary bet.",
    "Only prices seen in the last 10 minutes are used, or 15 when the game is more than 6 hours away, because prices move less then.",
    "We search the main lines of points, rebounds, assists and the other stats. With BET99 on one side also overs from lists such as \"20+ points\", which is the same as over 19.5. Between the other sportsbooks those did not pay in our test.",
    "Left out are other extra lines, which we have not tested, bets on the winner or the score, which had almost no pairs in our test, and live bets, because their prices change too fast to place two of them.",
  ]],
  boost: ["Profit boost", [
    "Sportsbooks sometimes give you a boost, for example 30% more profit on one bet. You find it in the app, often under promotions. At 1.90 you then win $11.70 instead of $9 on a $10 bet, so it pays 2.17.",
    "Bet the boosted side there and the other side at another sportsbook. The boost makes up for what the two sportsbooks keep, and what is left is yours whoever wins. Only prices of 1.50 or more are used, because many boosts ask for something like that.",
  ]],
  bonus: ["Bonus bet", [
    "A bonus bet, also called a free bet, is placed with the sportsbook's money. If it wins you keep what it wins, but not the amount of the bet itself. A $50 bonus bet at 3.00 pays $100, not $150.",
    "Bet it on one side and real money on the other side at another sportsbook. The amount is chosen so that both endings leave the same. That is why a high price is best here: at 3.00 more of the bonus is left than at 1.50.",
    "Here the winner of a game and every \"20+\" list count too, because high prices are found there.",
  ]],
  pairs: ["Both sides on real nights", [
    "The app saves each pair of at least 1% when it first sees it, and looks at both prices again about 5 minutes later. After the game it works out what both bets came to.",
    "The first bet counts at the price it was found. The second counts at the price of 5 minutes later, because nobody can place two bets at the same moment. If that bet was gone, only the first one stands, and it can lose.",
    "Of each player and stat only one pair a night counts, the first that came up between your betting apps. Pairs that nobody could look at again, because the app was closed or prices came late, do not count.",
    "Nobody placed these bets. The bets you did place are under My bet.",
  ]],
  apart: ["Two kinds of profit", ["Our picks are single bets that can lose, and they earn only if our chances are right. Both sides is two bets at once, and earns only if the two prices are good enough together. So each has its own profit, and they are never added up.", "Both are counted with $10: $10 on each pick, and $10 on the two bets of a pair together. The bets you really placed are under My bet."]],
  games: ["The score we expect", ["Our own forecast from basketball stats and injury news, without any sportsbook prices. The bar shows how likely each team is to win.", "It is an average, not a promise. In past seasons the winning margin was off by 11 points on average, and we do not pick bets on game results, because our forecast was not better than the sportsbooks'."]],
  prices: ["Price in your app", ["The odds your app shows next to the bet, such as 1.91 or -110. We fill in the latest price we have, so you can usually leave it.", "Type over it if your app shows something else. bet365 has no free price feed, so there you always type it."]],
  worth: ["Worth it from", ["The lowest price at which this bet returns at least 4%, or 5% for a parlay. If your app pays less than this, skip it."]],
  needs: ["Needs to win", ["How often a bet at this price must win to break even. If the chance is higher, the price is in your favour."]],
  score: ["Score and grade", ["Out of 100: up to 70 points for the realistic return, all of them from 10%, and up to 30 for the chance of winning. On past prices, a higher chance alone did not earn more. Whether the bets with the highest scores are really the best ones is still being tested.", "A is 70 or more, B is 55, C is 35."]],
  parlays: ["Parlays", ["Every leg must win. We only join bets that pass every rule, from different games, with 3 legs at most. Together they must return at least 5% and win at least 25% of the time."]],
  diary: ["Your money", ["What your finished bets won or lost, at the prices and stakes you typed. A cancelled bet or a tie gives the stake back, so it counts as $0.", "Bets are settled right after the game by the numbers in the box score. A sportsbook can decide otherwise in rare cases, so your account there is what counts."]],
  days: ["Every day", ["Each square is one day. Green days made money and red days lost money, if you had placed the same amount on every pick.", "Point at a square for its numbers, or press it to list its picks below. Press it again to hide them.", "Choose a year or a month to add up that whole time.", "Only picks that were saved before the games are here. Nothing is added afterwards."]],
  money: ["Money, $10 on each", ["What you would have won or lost with $10 on every pick, at the price of the moment it was saved.", "It is only a way to compare days. Nobody placed these bets, and prices may have moved before you could have. The bets you did place are under My bet."]],
  every: ["Every pick", ["Each bet that passed every rule that night, saved before tip-off at the first price that passed. The same bet at several sportsbooks is listed once, at the best price of that moment.", "Bets on one player and stat often win or lose together, so one night says little."]],
  closer: ["Us against the sportsbooks", ["We compare our forecast with the sportsbooks' chance for every finished line, and see whose was nearer to what happened.", "Left of the tie line means the sportsbooks were nearer, right means we were. The shaded band shows how far luck alone could move the dot, and appears after 5 games."]],
  honest: ["Are the chances honest?", ["When we say 60%, it should happen about 60 times in 100. Each dot is a group of forecasts, and a bigger dot holds more of them. Dots on the line are right, dots above it happened more often than we said."]],
  trust: ["When we disagree", ["When our forecast and the sportsbooks' chance differ, the truth is usually somewhere between. This is how far towards ours it has been. Our picks count on 20%, which did best on past prices."]],
  old: ["The old way to pick", ["Until December 28 the app chose from our forecast alone, and used prices only to hold bets back. It still writes down what it would have chosen that way, so that both ways are tested on the same nights."]],
  last: ["Return the last price predicts", ["The last price before tip-off is the best guess anyone has of the real chance. This is what our picks would earn if that guess is right.", "It says more than wins and losses while there are few games, because luck plays no part in it."]],
  close: ["The last price before tip-off", ["How often our price paid more than the same bet did at tip-off. Beating that last price is hard, so doing it often is the best early sign that picks are good."]],
};

export function help(term) {
  const [title, lines, end] = TEXTS[term];
  const tip = h("div", { class: "tip", popover: "auto", role: "tooltip" }, h("strong", {}, title),
    lines.length > 2 ? h("ul", {}, lines.map((line) => h("li", {}, line))) : lines.map((line) => h("p", {}, line)), end && h("p", {}, end));
  const show = () => {
    if (tip.matches(":popover-open")) return;
    tip.classList.remove("wide");
    tip.showPopover();
    const at = mark.getBoundingClientRect(), room = Math.max(at.top, innerHeight - at.bottom) - 8;
    const size = () => tip.getBoundingClientRect();
    if (size().height > room) tip.classList.add("wide"); // too tall to stand above or below the "?"
    let left = at.left + at.width / 2 - size().width / 2, top = at.bottom + size().height + 8 < innerHeight ? at.bottom : at.top - size().height;
    if (size().height > room) { // still too tall, so it stands beside the "?", or over it on a phone
      tip.classList.remove("wide");
      left = at.right + size().width + 8 < innerWidth ? at.right : at.left - size().width;
      top = at.top - size().height / 2;
    }
    tip.style.left = `${Math.max(8, Math.min(innerWidth - size().width - 8, left))}px`;
    tip.style.top = `${Math.max(8, Math.min(innerHeight - size().height - 8, top))}px`;
  };
  const hide = () => tip.isConnected && tip.matches(":popover-open") && tip.hidePopover();
  const mark = h("button", { type: "button", class: "help", "aria-label": `What does “${title}” mean?`,
    onclick: (event) => { event.preventDefault(); show(); }, onfocus: () => mark.matches(":focus-visible") && show(), onblur: hide }, "?");
  return h("span", { class: "help-spot",
    onpointerenter: (event) => event.pointerType === "mouse" && show(), onpointerleave: (event) => event.pointerType === "mouse" && hide() }, mark, tip);
}
