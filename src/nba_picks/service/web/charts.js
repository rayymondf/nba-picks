// Charts made of plain elements. Pointing at a mark, or reaching it by keyboard, reads it out.
import { h, percent } from "./ui.js";

// A ring filled to the chance, with a tick at the chance the price needs to break even. It is
// grey for a bet that is not in your favour, or that we do not trust.
export function ring(chance, needed, trusted = true) {
  const good = trusted && (needed === undefined || chance > needed);
  return h("span", { class: `ring ${good ? "above" : "below"}`, role: "img",
    style: { "--share": percent(chance, 1), "--needed": `${(needed ?? 0) * 360}deg` },
    "aria-label": `Chance ${percent(chance)}${needed ? `, the price needs ${percent(needed)}` : ""}` },
  needed && h("i", {}), h("b", {}, percent(chance)));
}

/* Columns with one line of text that follows the pointer. Each bar is { value, text, on, label }.
   `line` draws a mark across all of them. */
export function columns(bars, { most, line, lineText, rest, name, color }) {
  const top = most || Math.max(1, line || 0, ...bars.map((bar) => bar.value)) * 1.08;
  const readout = h("p", { class: "readout", "aria-live": "polite" }, rest);
  const plot = h("div", { class: "columns", role: "group", "aria-label": name, style: { "--color": color || "var(--accent)" },
    onpointerleave: () => { readout.textContent = plot.rest; } },
  bars.map((bar) => h("button", { type: "button", tabindex: -1, class: bar.on ? "column on" : "column", "aria-label": bar.text,
    onpointerenter: () => { readout.textContent = bar.text; }, onfocus: () => { readout.textContent = bar.text; }, onclick: () => { readout.textContent = bar.text; } },
  h("i", { style: { height: percent(bar.value / top, 2) } }))),
  line !== undefined && h("span", { class: "mark", style: { bottom: percent(line / top, 2) } }, h("em", {}, lineText)));
  plot.rest = rest;
  plot.addEventListener("keydown", (event) => {
    const step = { ArrowRight: 1, ArrowLeft: -1 }[event.key];
    if (!step) return;
    const all = [...plot.querySelectorAll(".column")];
    all[Math.min(all.length - 1, Math.max(0, all.indexOf(document.activeElement) + step))]?.focus();
    event.preventDefault();
  });
  if (plot.firstElementChild) plot.firstElementChild.tabIndex = 0;
  const node = h("figure", { class: "chart" }, plot,
    h("div", { class: "axis" }, bars.map((bar) => h("span", {}, bar.label))), readout);
  // Move the mark and recolor the bars without drawing them again, so sliding stays smooth.
  node.update = (isOn, next, words, nextRest) => {
    plot.querySelectorAll(".column").forEach((column, at) => column.classList.toggle("on", isOn(bars[at])));
    const mark = plot.querySelector(".mark");
    if (mark && next !== undefined) { mark.style.bottom = percent(next / top, 2); mark.firstChild.textContent = words; }
    if (nextRest) { plot.rest = nextRest; readout.textContent = nextRest; }
  };
  return node;
}

// A row with a name, a bar and a number. `share` runs from 0 to 1.
export const meter = (name, share, text, color, tick) => h("li", { class: "meter" },
  h("span", {}, name),
  h("span", { class: "track" }, h("i", { style: { width: percent(Math.max(0, Math.min(1, share)), 1), background: color } }),
    tick !== undefined && h("em", { style: { left: percent(tick, 1) } })),
  h("b", {}, text));

// Who has been nearer to what happened: the sportsbooks on the left, us on the right.
export function versus(value, error, most) {
  const place = (each) => Math.max(0.02, Math.min(0.98, 0.5 + each / most / 2));
  const at = (each) => percent(place(each), 1);
  const words = value < 0 ? "Sportsbooks are ahead" : value > 0 ? "We are ahead" : "Even";
  return h("div", { class: "versus", role: "img", "aria-label": words },
    h("div", { class: "here" }, h("span", { style: { left: percent(Math.max(0.22, Math.min(0.78, place(value))), 1) } }, words)),
    h("div", { class: "scale" }, error && h("i", { style: { left: at(value - 2 * error), right: `calc(100% - ${at(value + 2 * error)})` } }), h("em", { style: { left: at(value) } })),
    h("p", { class: "ends" }, h("span", {}, "Sportsbooks more accurate"), h("span", {}, "Tie"), h("span", {}, "We are more accurate")));
}

/* Predicted against actual. Points on the diagonal mean the chances were honest. */
export function calibration(bands) {
  const at = (share) => `${((share - 0.45) / 0.55) * 100}%`;
  const largest = Math.max(...bands.map((band) => band.lines));
  const rest = "Each dot is a group of forecasts. Point at one for its numbers.";
  const readout = h("p", { class: "readout" }, rest);
  return h("figure", { class: "chart" },
    h("div", { class: "scatter", role: "group", "aria-label": "Forecast chance against how often it happened", onpointerleave: () => { readout.textContent = rest; } },
      [0.5, 0.6, 0.7, 0.8, 0.9, 1].map((share) => [
        h("span", { class: "tick x", style: { left: at(share) } }, percent(share)),
        h("span", { class: "tick y", style: { bottom: at(share) } }, percent(share))]),
      bands.map((band) => {
        const text = `Forecast ${percent(band.predicted)}, happened ${percent(band.happened)}, ${band.lines} lines`;
        const tell = () => { readout.textContent = text; };
        const size = `${10 + 16 * Math.sqrt(band.lines / largest)}px`; // see .point for the room to press it
        return h("button", { type: "button", class: "point", "aria-label": text, onpointerenter: tell, onfocus: tell, onclick: tell,
          style: { left: at(band.predicted), bottom: at(Math.max(0.45, band.happened)), width: size, height: size } });
      })),
    readout);
}

/* Who thinks what: one row for each source, with a dot at its chance. The line across all rows is
   what the price needs, so dots right of it are for the bet. Each row is { name, chance, note, text, kind }. */
export function lineup(rows, needed, needs) {
  const all = [needed, ...rows.map((row) => row.chance)];
  const low = Math.max(0, Math.min(...all) - 0.02), high = Math.min(1, Math.max(...all) + 0.02);
  const at = (chance) => percent((chance - low) / (high - low), 1);
  const rest = "Point at a row, or tap it, for its price.";
  const readout = h("p", { class: "readout", "aria-live": "polite" }, rest);
  return h("figure", { class: "chart lineup", style: { "--needs": at(needed) }, onpointerleave: () => { readout.textContent = rest; } },
    h("div", { class: "lineup-row needs" }, h("span", {}), h("span", { class: "lane" }, h("em", { class: needed - low > (high - low) / 2 ? "left" : "" }, needs)), h("b", {})),
    rows.map((row) => {
      const tell = () => { readout.textContent = row.text; };
      return h("button", { type: "button", class: `lineup-row ${row.kind || ""} ${row.chance > needed ? "above" : "below"}`, "aria-label": row.text, onpointerenter: tell, onfocus: tell, onclick: tell },
        h("span", {}, row.name, row.note && h("small", {}, row.note)), h("span", { class: "lane" }, h("i", { style: { left: at(row.chance) } })), h("b", {}, percent(row.chance)));
    }), readout);
}
