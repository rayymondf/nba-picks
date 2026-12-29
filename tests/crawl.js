// What tests/crawl.py checks on the page after every step. Each returns a list of problems.

// Things no screen should ever show.
window.look = () => {
  const found = [];
  const seen = (node) => node.checkVisibility({ checkOpacity: true, checkVisibilityCSS: true });
  const say = (node) => (node.getAttribute("aria-label") || node.textContent || node.className || node.tagName).trim().slice(0, 50);
  const odd = document.body.innerText.match(/.{0,30}(undefined|NaN|\bnull\b|\[object|Infinity).{0,30}/);
  if (odd) found.push(`strange text: ${odd[0]}`);
  const wide = document.documentElement.scrollWidth - innerWidth;
  if (wide > 1) found.push(`the page is ${wide} pixels too wide`);
  const modal = document.querySelector("dialog[open]");
  for (const node of (modal || document).querySelectorAll("button, a, input, select, summary")) {
    if (!seen(node)) continue;
    const box = node.getBoundingClientRect();
    const label = node.closest("label")?.textContent || "";
    if (!(node.getAttribute("aria-label") || node.textContent || label).trim()) found.push(`no name: ${node.outerHTML.slice(0, 80)}`);
    if (!node.matches(".column, .point, .year .day, input[type=checkbox]") && (box.width < 24 || box.height < 24)) found.push(`hard to press, ${Math.round(box.width)} by ${Math.round(box.height)}: ${say(node)}`);
  }
  for (const node of (modal || document).querySelectorAll("h1, h2, h3, h4, p, span, strong, b, button, a, dd, dt, li, label, summary")) {
    if (!seen(node) || !node.textContent.trim() || node.children.length) continue;
    const box = node.getBoundingClientRect();
    const scrolls = node.closest(".segments, .chips, .columns, .axis, .chart, .scroller");
    if (!scrolls && box.width && (box.right > innerWidth + 1 || box.left < -1)) found.push(`off screen: ${say(node)}`);
    if (getComputedStyle(node).overflow === "hidden" && node.scrollWidth > node.clientWidth + 1 && getComputedStyle(node).textOverflow !== "ellipsis") found.push(`cut off: ${say(node)}`);
  }
  // The words themselves, which can be wider than the box they are in.
  const words = (node) => { const range = document.createRange(); range.selectNodeContents(node); return range.getBoundingClientRect(); };
  for (const card of (modal || document).querySelectorAll(".card, .pane")) {
    const edge = card.getBoundingClientRect();
    for (const node of card.querySelectorAll("h3, h4, p, span, strong, em, b, small, dd, dt, li")) {
      if (node.children.length || !node.textContent.trim() || !seen(node) || node.closest(".scroller, .segments, .chips, .columns, .axis, [popover]")) continue;
      if (getComputedStyle(node).overflow === "hidden") continue;
      const text = words(node);
      if (text.width && (text.right > edge.right + 1 || text.left < edge.left - 1)) found.push(`sticks out of its card: ${say(node)}`);
    }
  }
  for (const side of document.querySelectorAll(".games .side")) {
    const [one, two] = [...side.children].map(words);
    if (seen(side) && two && one.right > two.left && two.right > one.left && one.bottom > two.top + 4 && two.bottom > one.top + 4) found.push(`the score touches the name: ${say(side)}`);
    else if (seen(side) && two && Math.abs(one.top - two.top) < 8) found.push(`the score stands beside the name: ${say(side)}`);
  }
  const ids = [...document.querySelectorAll("[id]")].map((node) => node.id);
  for (const id of new Set(ids.filter((id, at) => ids.indexOf(id) !== at))) found.push(`two things are called #${id}`);
  return found;
};

// Whether the numbers and lists on Today agree with each other.
window.agree = () => {
  const found = [];
  const settings = JSON.parse(localStorage.getItem("settings") || "{}");
  const cards = [...document.querySelectorAll(".card.pick")];
  const number = (text) => Number(text.replace("−", "-").replace(/[^-+.\d]/g, ""));
  for (const pair of document.querySelectorAll(".card.pair")) {
    const stakes = [...pair.querySelectorAll(".stake b")].map((each) => number(each.textContent));
    const right = settings.offer === "bonus" ? Math.abs(Math.min(...stakes.slice(0, 1)) - (settings.bonus ?? 50)) < 0.011
      : settings.offer === "boost" ? stakes.some((stake) => Math.abs(stake - (settings.boostStake ?? 25)) < 0.011)
      : Math.abs(stakes[0] + stakes[1] - (settings.pairStake ?? 100)) < 0.011;
    if (!right) found.push(`the two bets cost ${stakes.join(" and ")}`);
    if (number(pair.querySelector(".return").textContent) / 100 < (settings.minProfit ?? 0.01) - 0.0006) found.push("a pair pays less than the slider asks for");
  }
  if (!cards.length) return found;
  const chance = (node) => number(node.querySelector(".ring b").textContent) / 100;
  const least = settings.minChance ?? 0.4;
  for (const card of cards) if (chance(card) < least - 0.006) found.push(`a ${chance(card)} bet is shown with the slider at ${least}`);
  const total = number(document.querySelector(".two-pane h2").textContent.split(" ")[0]);
  // Picks on one player share a card, which says how many others there are.
  const held = cards.reduce((sum, card) => sum + 1 + number(/And (\d+) other/.exec(card.textContent)?.[1] ?? "0"), 0);
  if (cards.length < 60 ? held !== total : total < held) found.push(`${total} bets announced, ${held} shown`);
  if (settings.sort === "chance" && cards.some((card, at) => at && chance(card) > chance(cards[at - 1]) + 0.011)) found.push("Most likely is not in order");
  const names = new Set(cards.map((card) => `${card.querySelector(".who").textContent} ${card.querySelector(".bet").textContent}`.toLowerCase()));
  for (const leg of document.querySelectorAll(".parlay .legs li")) if (!names.has(leg.textContent.toLowerCase())) found.push(`a parlay uses a bet that is not shown: ${leg.textContent}`);
  const open = document.querySelector('.card.pick[aria-current="true"]');
  const pane = document.querySelector(".pane .details");
  if (open && pane && chance(open) !== chance(pane)) found.push("the card and its details show different chances");
  const big = pane?.querySelector(".explorer .big strong");
  // The number above the slider is the same chance as the ring, until somebody moves the slider.
  if (open && big && !window.moved && Math.abs(number(big.textContent) / 100 - chance(pane)) > 0.011) found.push(`the slider says ${big.textContent}, the ring ${chance(pane)}`);
  return found;
};
