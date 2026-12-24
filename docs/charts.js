"use strict";
/* Small SVG charts without dependencies: lines and scatter (plot), horizontal bars
   (bars), columns (columns) and dots on a logarithmic axis (dots). Every chart has a
   tooltip, a table with its data and an SVG/PDF export. */
const NS = "http://www.w3.org/2000/svg";
const $ = (selector, root = document) => root.querySelector(selector);
const el = (tag, attrs = {}, html = "") => {
  const e = document.createElement(tag);
  Object.entries(attrs).forEach(([k, v]) => e.setAttribute(k, v));
  e.innerHTML = html;
  return e;
};
const esc = s => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/"/g, "&quot;");
const num = v => (v === "" || v == null ? NaN : +v);
const fmt = v => Number.isFinite(v) ? v.toLocaleString("en", { maximumFractionDigits: Math.abs(v) < 0.1 ? 4 : 2 }) : "";
const color = i => `var(--s${i + 1})`;
const power = e => `10^${+(+e).toFixed(1)}`;
/* "2.1 x 10^126" and "10^126" with a real exponent, in HTML and inside SVG text */
const bigText = s => esc(s).replace(/ x 10\^/g, " \u00d7 10^").replace(/10\^(-?\d+(?:\.\d+)?)/g, "10<sup>$1</sup>");
const svgText = s => esc(s).replace(/10\^(-?\d+(?:\.\d+)?)/g, '10<tspan dy="-4" font-size="8">$1</tspan>');
const seconds = v => v < 0.001 ? `${fmt(v * 1e6)} \u00b5s` : v < 1 ? `${fmt(+(v * 1000).toPrecision(3))} ms` : `${fmt(+v.toPrecision(3))} s`;

/* ---------- frame shared by all charts ---------- */
const tooltip = el("div", { id: "tooltip", hidden: "" });
document.body.append(tooltip);
function showTip(event, html) {
  tooltip.innerHTML = html;
  tooltip.hidden = false;
  const { offsetWidth: w, offsetHeight: h } = tooltip;
  tooltip.style.left = Math.max(4, Math.min(event.clientX + 14, innerWidth - w - 8)) + "px";
  tooltip.style.top = (event.clientY + h + 22 > innerHeight ? event.clientY - h - 10 : event.clientY + 14) + "px";
}
const hideTip = () => { tooltip.hidden = true; };

/* table: {head: [...], rows: [[...]]}; title replaces the usual title of the chart */
function frame(host, id, { title, legend = [], table }) {
  const { description, title: usual } = window.MTG.charts[id], info = { title: esc(title || usual), description };
  const box = el("figure", { class: "chart", id: "chart-" + id }, `
    <div class="bar"><h3>${info.title}</h3><span class="tools"><button class="btn" data-a="table" aria-pressed="false">Table</button>
      <button class="btn" data-a="svg">SVG</button> <button class="btn" data-a="pdf">PDF</button></span></div>
    ${legend.length > 1 ? `<div class="legend">${legend.map((l, i) => `<span><i style="background:${color(i)}"></i>${l}</span>`).join("")}</div>` : ""}
    <div class="plot"></div><div class="data tablewrap" hidden></div><figcaption>${info.description}</figcaption>`);
  host.append(box);
  $("[data-a=table]", box).onclick = event => {
    const data = $(".data", box);
    if (!data.innerHTML) data.innerHTML = tableHtml(table.head, table.rows);
    data.hidden = !data.hidden;
    $(".plot", box).hidden = !data.hidden;
    event.target.textContent = data.hidden ? "Table" : "Chart";
    event.target.setAttribute("aria-pressed", String(!data.hidden));
  };
  $("[data-a=svg]", box).onclick = () => {
    const a = el("a", { href: URL.createObjectURL(new Blob([exportSvg(box, legend)], { type: "image/svg+xml" })), download: id + ".svg" });
    a.click();
  };
  $("[data-a=pdf]", box).onclick = () => {
    const w = open("", "_blank");
    w.document.write(`<title>${info.title}</title><body style="margin:20px;font-family:sans-serif"><h3>${info.title}</h3>${exportSvg(box, legend)}<p>${info.description}</p></body>`);
    w.document.close();
    w.print();
  };
  return { box, plot: $(".plot", box) };
}
const tableHtml = (head, rows) => `<table><thead><tr>${head.map(h => `<th>${h}</th>`).join("")}</tr></thead><tbody>${rows.map(r =>
  `<tr>${r.map(c => `<td>${typeof c === "number" ? fmt(c) : bigText(c ?? "")}</td>`).join("")}</tr>`).join("")}</tbody></table>`;

/* Exported files always use the light colors, whatever the theme of the page. */
const LIGHT = { "--s1": "#257de0", "--s2": "#f47230", "--s3": "#00b894", "--s4": "#f2a600", "--s5": "#ee7fac", "--s6": "#008a17", "--muted-mark": "#b9bfc7", "--line": "#e3e6ea", "--fg": "#191919", "--muted": "#5f6670", "--bg": "#ffffff" };
function exportSvg(box, legend) {
  const svg = $(".plot svg", box).cloneNode(true);
  svg.querySelectorAll(".hit, .cross").forEach(e => e.remove());
  if (legend.length > 1) {
    const [, , w, h] = svg.getAttribute("viewBox").split(" ").map(Number);
    svg.setAttribute("viewBox", `0 -22 ${w} ${h + 22}`);
    let x = 10, items = "";
    legend.forEach((l, i) => { items += `<rect x="${x}" y="-16" width="10" height="10" fill="${color(i)}"/><text x="${x + 14}" y="-7">${esc(l)}</text>`; x += 34 + l.length * 6; });
    svg.insertAdjacentHTML("beforeend", items);
  }
  return new XMLSerializer().serializeToString(svg).replace(/var\((--[\w-]+)\)/g, (_, name) => LIGHT[name] || "#191919");
}
const svg = (w, h, content) => `<svg xmlns="${NS}" viewBox="0 0 ${w} ${h}" width="100%" font-family="system-ui, sans-serif" font-size="11" fill="var(--fg)">${content}</svg>`;
const line = (x1, y1, x2, y2) => `<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" stroke="var(--line)"/>`;

/* ---------- axes ---------- */
function ticks(a, b, n = 6) {
  const raw = (b - a) / n || 1, mag = Math.pow(10, Math.floor(Math.log10(raw)));
  const step = [1, 2, 5, 10].map(k => k * mag).find(s => s >= raw);
  const out = [];
  for (let t = Math.ceil(a / step) * step; t <= b + step / 1e6; t += step) out.push(+t.toPrecision(12));
  return out;
}
const wholeTicks = (a, b) => { const out = [], step = [1, 2, 3, 5, 10, 15, 20, 30, 50].find(s => (b - a) / s <= 9) || 100; for (let t = Math.ceil(a / step) * step; t <= b; t += step) out.push(t); return out; };

/* ---------- lines and scatter ----------
   series: [{label, rows, x(row), y(row)}]; x and y return log10 when xscale/yscale is
   "log". yscale: "linear" | "power" (labels 10^n) | "log" (labels are plain numbers) */
function plot(host, id, spec) {
  const W = 780, H = 330, m = { l: 66, r: 18, t: 12, b: 42 };
  const xscale = spec.xscale || "linear", yscale = spec.yscale || "linear";
  const show = (v, scale, f = fmt) => scale === "power" ? power(v) : scale === "log" ? f(Math.pow(10, v)) : f(v);
  const points = spec.series.map(s => s.rows.map(r => ({ x: s.x(r), y: s.y(r), r })).filter(p => Number.isFinite(p.x) && Number.isFinite(p.y)));
  const all = points.flat();
  const name = r => r.expansion_code || r.variation_point || "";
  const xName = spec.dates ? "date" : spec.xlabel;
  const ui = frame(host, id, {
    legend: spec.series.map(s => s.label),
    table: {
      head: ["series", "item", xName, spec.ylabel],
      rows: points.flatMap((ps, i) => ps.map(p => [spec.series[i].label || spec.ylabel, name(p.r), spec.dates ? p.r.release_date || String(Math.floor(p.x)) : show(p.x, xscale), show(p.y, yscale, spec.yformat)])),
    },
  });
  if (!all.length) { ui.plot.innerHTML = "<p class='note'>No data.</p>"; return; }
  let x0 = Math.min(...all.map(p => p.x)), x1 = Math.max(...all.map(p => p.x));
  let y0 = Math.min(...all.map(p => p.y)), y1 = Math.max(...all.map(p => p.y));
  if (yscale === "linear") y0 = Math.min(0, y0); else { y0 = Math.floor(y0); y1 = Math.ceil(y1); }
  if (xscale === "log") { x0 = Math.floor(x0); x1 = Math.ceil(x1); }
  if (x0 === x1) x1 = x0 + 1;
  if (y0 === y1) y1 = y0 + 1;
  if (yscale === "linear") y1 += (y1 - y0) * 0.05;
  const X = v => m.l + (v - x0) / (x1 - x0) * (W - m.l - m.r), Y = v => H - m.b - (v - y0) / (y1 - y0) * (H - m.t - m.b);
  let g = (yscale === "linear" ? ticks(y0, y1) : wholeTicks(y0, y1)).map(t => line(m.l, Y(t), W - m.r, Y(t)) + `<text x="${m.l - 7}" y="${Y(t) + 4}" text-anchor="end">${svgText(show(t, yscale, spec.yformat))}</text>`).join("");
  const xt = xscale === "log" ? wholeTicks(x0, x1) : ticks(x0, x1, 7);
  g += xt.map(t => `<text x="${X(t)}" y="${H - m.b + 17}" text-anchor="middle">${spec.dates ? t : svgText(show(t, xscale))}</text>`).join("");
  g += `<text x="${(W + m.l) / 2}" y="${H - 5}" text-anchor="middle">${spec.xlabel}</text><text transform="translate(13 ${(H - m.b) / 2}) rotate(-90)" text-anchor="middle">${spec.ylabel}</text>`;
  g += `<line class="cross" x1="0" x2="0" y1="${m.t}" y2="${H - m.b}" stroke="var(--muted)" visibility="hidden"/>`;
  points.forEach((ps, i) => {
    if (spec.scatter) g += ps.map(p => `<circle cx="${X(p.x)}" cy="${Y(p.y)}" r="4" fill="${color(i)}" stroke="var(--bg)" stroke-width="1"/>`).join("");
    else g += `<polyline fill="none" stroke="${color(i)}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" points="${ps.map(p => X(p.x).toFixed(1) + "," + Y(p.y).toFixed(1)).join(" ")}"/>`;
  });
  ui.plot.innerHTML = svg(W, H, g + `<rect class="hit" x="${m.l}" y="${m.t}" width="${W - m.l - m.r}" height="${H - m.t - m.b}" fill="transparent"/>`);
  const root = $("svg", ui.plot), cross = $(".cross", root);
  const entry = (p, i) => `<div><i style="background:${color(i)}"></i>${spec.series[i].label || spec.ylabel}: <b>${bigText(show(p.y, yscale, spec.yformat))}</b></div>`;
  const heading = p => `<div class="head">${esc(p.r.expansion_name || name(p.r))}${spec.dates ? ` (${p.r.release_date ? p.r.release_date.slice(0, 7) : Math.floor(p.x)})` : `, ${spec.xlabel.toLowerCase()}: ${show(p.x, xscale)}`}</div>`;
  $(".hit", root).onmousemove = event => {
    const area = root.getBoundingClientRect(), k = W / area.width;
    const mx = (event.clientX - area.left) * k, my = (event.clientY - area.top) * k;
    const nearest = (ps, distance) => ps.reduce((best, p) => { const d = distance(p); return d < best.d ? { d, p } : best; }, { d: Infinity }).p;
    if (spec.scatter) {
      const close = points.map((ps, i) => ({ i, p: nearest(ps, p => Math.hypot(X(p.x) - mx, Y(p.y) - my)) })).filter(c => c.p);
      const best = close.sort((a, b) => Math.hypot(X(a.p.x) - mx, Y(a.p.y) - my) - Math.hypot(X(b.p.x) - mx, Y(b.p.y) - my))[0];
      if (Math.hypot(X(best.p.x) - mx, Y(best.p.y) - my) > 30) { hideTip(); return; }
      showTip(event, heading(best.p) + entry(best.p, best.i));
      return;
    }
    const found = points.map(ps => nearest(ps, p => Math.abs(X(p.x) - mx)));
    const lead = nearest(found.filter(Boolean), p => Math.abs(X(p.x) - mx));
    cross.setAttribute("x1", X(lead.x)); cross.setAttribute("x2", X(lead.x)); cross.setAttribute("visibility", "visible");
    showTip(event, heading(lead) + found.map((p, i) => p ? entry(p, i) : "").join(""));
  };
  $(".hit", root).onmouseleave = () => { hideTip(); cross.setAttribute("visibility", "hidden"); };
}

/* ---------- horizontal bars ----------
   rows: [{label, indent, values: [..], muted, tip}] with one value per series;
   scale "power": values are exponents (10^n); annotate(value): text beside each bar */
function bars(host, id, spec) {
  const show = v => spec.scale === "power" ? power(v) : fmt(v) + (spec.unit || "");
  const n = spec.series.length, grouped = n > 1 && !spec.stacked;
  const thick = grouped ? 9 : 14, rh = grouped ? n * (thick + 2) + 8 : 24;
  const longest = Math.max(...spec.rows.map(r => r.label.length + (r.indent || 0) * 3));
  const W = 780, m = { l: Math.min(330, 24 + longest * 6.1), r: 64, t: 6, b: 40 }, H = m.t + m.b + spec.rows.length * rh;
  const ui = frame(host, id, {
    title: spec.title, legend: spec.series,
    table: spec.table || { head: [spec.item || "variation point", ...spec.series.map(s => s || spec.xlabel)], rows: spec.rows.map(r => [r.label, ...r.values.map(v => spec.scale === "power" ? power(v) : v)]) },
  });
  const max = Math.max(...spec.rows.map(r => spec.stacked ? r.values.reduce((a, b) => a + b, 0) : Math.max(...r.values))) || 1;
  const X = v => m.l + v / max * (W - m.l - m.r);
  let g = (spec.scale === "power" ? wholeTicks(0, max) : ticks(0, max)).map(t => line(X(t), m.t, X(t), H - m.b) + `<text x="${X(t)}" y="${H - m.b + 16}" text-anchor="middle">${svgText(show(t))}</text>`).join("");
  g += `<text x="${(W + m.l - m.r) / 2}" y="${H - 5}" text-anchor="middle">${spec.xlabel}</text>`;
  spec.rows.forEach((r, i) => {
    const y = m.t + i * rh;
    let left = 0;
    g += `<text x="${spec.tree ? 8 + (r.indent || 0) * 16 : m.l - 8}" y="${y + rh / 2 + 4}" ${spec.tree ? "" : 'text-anchor="end"'}${r.strong ? ' font-weight="700"' : ""}>${esc(r.label)}</text>`;
    r.values.forEach((v, k) => {
      const top = grouped ? y + 4 + k * (thick + 2) : y + (rh - thick) / 2, from = X(left), width = Math.max(0, X(left + v) - from - (spec.stacked && v ? 2 : 0));
      if (width > 0) g += bar(from, top, width, thick, r.muted ? "var(--muted-mark)" : color(k), !spec.stacked);
      if (spec.stacked) left += v;
      if (spec.annotate) g += `<text x="${from + width + 5}" y="${top + thick - 1}" font-size="9.5" fill="var(--muted)">${spec.annotate(v)}</text>`;
      if (n === 1) g += `<text x="${X(v) + 6}" y="${y + rh / 2 + 4}">${svgText(show(v))}</text>`;
    });
    g += `<rect class="hit" data-i="${i}" x="0" y="${y}" width="${W}" height="${rh}" fill="transparent"/>`;
  });
  ui.plot.innerHTML = svg(W, H, g);
  tips(ui.plot, i => { const r = spec.rows[i]; return `<div class="head">${esc(r.tip || r.label)}</div>` + r.values.map((v, k) => `<div>${n > 1 ? `<i style="background:${color(k)}"></i>${spec.series[k]}: ` : ""}<b>${bigText(show(v))}</b></div>`).join("") + (r.note ? `<div>${r.note}</div>` : ""); });
}
/* bar from the baseline with a rounded end */
function bar(x, y, w, h, fill, rounded = true) {
  const r = rounded ? Math.min(4, w, h / 2) : 0;
  return `<path d="M${x},${y}h${w - r}q${r},0 ${r},${r}v${h - 2 * r}q0,${r} ${-r},${r}h${-(w - r)}z" fill="${fill}"/>`;
}
function tips(plotBox, html) {
  plotBox.querySelectorAll(".hit").forEach(h => { h.onmousemove = e => showTip(e, html(+h.dataset.i)); h.onmouseleave = hideTip; });
}

/* ---------- columns ---------- rows: [{label, value}] */
function columns(host, id, spec) {
  const W = 780, H = 300, m = { l: 66, r: 12, t: 20, b: 44 }, n = spec.rows.length, band = (W - m.l - m.r) / n;
  const ui = frame(host, id, { table: { head: [spec.xlabel, spec.ylabel], rows: spec.rows.map(r => [String(r.label), r.value]) } });
  const max = Math.max(...spec.rows.map(r => r.value)) || 1, Y = v => H - m.b - v / max * (H - m.t - m.b), few = n <= 12;
  const w = few ? Math.min(64, band * 0.7) : Math.max(1, band - 2);
  let g = ticks(0, max).map(t => line(m.l, Y(t), W - m.r, Y(t)) + `<text x="${m.l - 7}" y="${Y(t) + 4}" text-anchor="end">${fmt(t)}</text>`).join("");
  spec.rows.forEach((r, i) => {
    const x = m.l + i * band + (band - w) / 2, h = H - m.b - Y(r.value), q = Math.min(few ? 4 : 2, h, w / 2);
    if (h > 0) g += `<path d="M${x},${H - m.b}v${-(h - q)}q0,${-q} ${q},${-q}h${w - 2 * q}q${q},0 ${q},${q}v${h - q}z" fill="${color(0)}"/>`;
    if (few) g += `<text x="${x + w / 2}" y="${Y(r.value) - 6}" text-anchor="middle">${fmt(r.value)}</text>`;
    if (few || +r.label % 5 === 0) g += `<text x="${x + w / 2}" y="${H - m.b + 17}" text-anchor="middle">${esc(r.label)}</text>`;
    g += `<rect class="hit" data-i="${i}" x="${m.l + i * band}" y="${m.t}" width="${band}" height="${H - m.t - m.b}" fill="transparent"/>`;
  });
  g += `<text x="${(W + m.l) / 2}" y="${H - 6}" text-anchor="middle">${spec.xlabel}</text><text transform="translate(13 ${(H - m.b) / 2}) rotate(-90)" text-anchor="middle">${spec.ylabel}</text>`;
  ui.plot.innerHTML = svg(W, H, g);
  tips(ui.plot, i => `<div class="head">${spec.xlabel}: ${esc(spec.rows[i].label)}</div><div>${spec.ylabel}: <b>${fmt(spec.rows[i].value)}</b></div>`);
}

/* ---------- dots on a logarithmic axis ---------- rows: [{label, values}] in seconds */
function dots(host, id, spec) {
  const W = 780, rh = 34, m = { l: 210, r: 24, t: 6, b: 40 }, H = m.t + m.b + spec.rows.length * rh;
  const ui = frame(host, id, { legend: spec.series, table: { head: ["analysis", ...spec.series], rows: spec.rows.map(r => [r.label, ...r.values.map(seconds)]) } });
  const logs = spec.rows.flatMap(r => r.values.map(Math.log10)), x0 = Math.floor(Math.min(...logs)), x1 = Math.ceil(Math.max(...logs));
  const X = v => m.l + (Math.log10(v) - x0) / (x1 - x0) * (W - m.l - m.r);
  let g = wholeTicks(x0, x1).map(t => line(X(10 ** t), m.t, X(10 ** t), H - m.b) + `<text x="${X(10 ** t)}" y="${H - m.b + 16}" text-anchor="middle">${seconds(10 ** t)}</text>`).join("");
  g += `<text x="${(W + m.l) / 2}" y="${H - 5}" text-anchor="middle">Time</text>`;
  spec.rows.forEach((r, i) => {
    const y = m.t + i * rh + rh / 2, xs = r.values.map(X);
    g += `<text x="${m.l - 10}" y="${y + 4}" text-anchor="end">${r.label}</text><line x1="${Math.min(...xs)}" x2="${Math.max(...xs)}" y1="${y}" y2="${y}" stroke="var(--muted-mark)" stroke-width="2"/>`;
    g += xs.map((x, k) => `<circle cx="${x}" cy="${y}" r="6" fill="${color(k)}" stroke="var(--bg)" stroke-width="2"/>`).join("");
    g += `<rect class="hit" data-i="${i}" x="0" y="${y - rh / 2}" width="${W}" height="${rh}" fill="transparent"/>`;
  });
  ui.plot.innerHTML = svg(W, H, g);
  tips(ui.plot, i => `<div class="head">${spec.rows[i].label}</div>` + spec.rows[i].values.map((v, k) => `<div><i style="background:${color(k)}"></i>${spec.series[k]}: <b>${seconds(v)}</b></div>`).join(""));
}
