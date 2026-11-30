"use strict";
const D = window.MTG, EXP = D.expansions, S = D.summary, PTS = D.points;
const $ = (s, r = document) => r.querySelector(s);
const el = (tag, attrs = {}, html = "") => { const e = document.createElement(tag); Object.entries(attrs).forEach(([k, v]) => e.setAttribute(k, v)); e.innerHTML = html; return e; };
const num = v => (v === "" || v == null ? NaN : +v);
const fmt = v => Number.isFinite(v) ? (Math.abs(v) >= 1000 ? v.toLocaleString("en") : +v.toFixed(2)) : "";
const PALETTE = ["#2a6fdb", "#e0701b", "#2e9e5b", "#b4439b", "#7a6ad8", "#c4a000", "#d9453d", "#20a0a0"];
const NS = "http://www.w3.org/2000/svg";
const DICT = {}; D.dictionary.forEach(r => { (DICT[r.column] = DICT[r.column] || r.description); });
const label = c => c.replace(/_/g, " ");
const sup = e => `10<tspan dy="-4" font-size="7">${e}</tspan><tspan dy="4"></tspan>`;       // 10^e
const bigText = s => s.replace(/(\d(?:\.\d+)?) x 10\^(-?\d+)/g, (_, m, e) => `${m} \u00d7 10<sup>${e}</sup>`);

/* ---------- axes ---------- */
const year = r => { const d = r.release_date || ""; if (/^\d{4}-\d{2}/.test(d)) return +d.slice(0, 4) + (+d.slice(5, 7) - 1) / 12; return r.release_year ? +r.release_year + 0.5 : NaN; };
function yearTicks(x0, x1) { const a = Math.floor(x0), b = Math.floor(x1); const t = []; for (let y = a; y <= b; y += 5) t.push(y); if (b - t[t.length - 1] <= 2) t[t.length - 1] = b; else t.push(b); return t; }

/* ---------- chart (SVG, exportable, log/linear switch) ----------
   series: {key, label, log10?:true if the column already holds log10 of the value} */
function chart(host, id, spec) {
  const info = D.charts[id] || { title: id, description: "" }, W = 780, H = 320, m = { l: 64, r: 16, t: 14, b: 40 };
  let scale = spec.scale || "linear";
  const box = el("div", { class: "chart" }, `<div class="bar"><h3>${info.title}</h3><span><button class="btn" data-a="scale"></button> <button class="btn" data-a="svg">SVG</button> <button class="btn" data-a="pdf">PDF</button></span></div><div class="plot"></div><div class="note legend"></div><p class="desc">${info.description}</p>`);
  host.append(box);
  const draw = () => {
    const warn = []; const pts = spec.series.map(s => spec.rows.map(r => {
      const x = spec.x(r), raw = num(r[s.key]); if (!Number.isFinite(x) || !Number.isFinite(raw)) return null;
      let y; if (scale === "log") { y = s.log10 ? raw : (raw > 0 ? Math.log10(raw) : NaN); } else { y = s.log10 ? Math.pow(10, raw) : raw; if (!Number.isFinite(y) || y > 1e300) { warn.push(1); return null; } }
      return Number.isFinite(y) ? [x, y, raw, r] : null; }).filter(Boolean));
    const all = pts.flat(); const plot = $(".plot", box); $("[data-a=scale]", box).textContent = scale === "log" ? "axis: log10 \u21c4 linear" : "axis: linear \u21c4 log10";
    if (!all.length) { plot.innerHTML = "<p class='note'>No data for this scale.</p>"; return; }
    let x0 = Math.min(...all.map(p => p[0])), x1 = Math.max(...all.map(p => p[0])), y0 = (scale === "linear" || spec.type === "bar") ? Math.min(0, ...all.map(p => p[1])) : Math.min(...all.map(p => p[1])), y1 = Math.max(...all.map(p => p[1]));
    if (x0 === x1) x1 = x0 + 1; if (y0 === y1) y1 = y0 + 1; const padY = (y1 - y0) * 0.05; y1 += padY; if (scale === "log") y0 = Math.floor(y0);
    const X = v => m.l + (v - x0) / (x1 - x0) * (W - m.l - m.r), Y = v => H - m.b - (v - y0) / (y1 - y0) * (H - m.t - m.b);
    const lin = (a, b, n) => Array.from({ length: n + 1 }, (_, i) => a + (b - a) * i / n);
    let ylab = t => scale === "log" ? sup(Math.round(t)) : fmt(t);
    let g = lin(y0, y1, 5).map(t => `<line class="grid" x1="${m.l}" x2="${W - m.r}" y1="${Y(t)}" y2="${Y(t)}"/><text x="${m.l - 6}" y="${Y(t) + 3}" text-anchor="end">${ylab(t)}</text>`).join("");
    const xt = spec.xmode === "year" ? yearTicks(x0, x1) : lin(x0, x1, 6).map(Math.round);
    g += xt.map(t => `<line class="grid" x1="${X(t)}" x2="${X(t)}" y1="${H - m.b}" y2="${H - m.b + 4}"/><text x="${X(t)}" y="${H - m.b + 15}" text-anchor="middle">${t}</text>`).join("");
    g += `<text x="${(W + m.l) / 2}" y="${H - 4}" text-anchor="middle">${spec.xlabel}</text><text transform="translate(12 ${H / 2}) rotate(-90)" text-anchor="middle">${spec.ylabel}${scale === "log" ? " (powers of ten)" : ""}</text>`;
    pts.forEach((p, i) => { const c = PALETTE[i % PALETTE.length], s = spec.series[i], tip = q => `${s.label}: ${s.log10 ? "10^" + fmt(q[2]) : fmt(q[2])}${q[3].expansion_code ? " \u2014 " + q[3].expansion_code : ""} (${spec.xmode === "year" ? Math.floor(q[0]) : q[0]})`;
      if (spec.type === "bar") { const w = Math.max(1.5, (W - m.l - m.r) / Math.max(p.length, 1) * 0.8); g += p.map(q => `<rect x="${X(q[0]) - w / 2}" y="${Y(q[1])}" width="${w}" height="${Math.max(0, Y(Math.max(y0, 0)) - Y(q[1]))}" fill="${c}"><title>${tip(q)}</title></rect>`).join(""); return; }
      if (spec.type !== "scatter") g += `<polyline fill="none" stroke="${c}" stroke-width="1.6" points="${p.map(q => X(q[0]) + "," + Y(q[1])).join(" ")}"/>`;
      g += p.map(q => `<circle cx="${X(q[0])}" cy="${Y(q[1])}" r="2.3" fill="${c}"><title>${tip(q)}</title></circle>`).join(""); });
    plot.innerHTML = `<svg xmlns="${NS}" viewBox="0 0 ${W} ${H}" width="100%" font-family="sans-serif">${g}</svg>`;
    $(".legend", box).innerHTML = spec.series.map((s, i) => `<span style="color:${PALETTE[i % PALETTE.length]}">&#9632;</span> ${s.label}`).join(" &nbsp; ") + (warn.length ? " &nbsp; <i>(values above 10<sup>300</sup> are not drawn on a linear axis)</i>" : "");
  };
  $("[data-a=scale]", box).onclick = () => { scale = scale === "log" ? "linear" : "log"; draw(); };
  $("[data-a=svg]", box).onclick = () => download(info.title, svgText($("svg", box), info));
  $("[data-a=pdf]", box).onclick = () => { const w = open("", "_blank"); w.document.write(`<title>${info.title}</title><body style="margin:20px;font-family:sans-serif"><h3>${info.title}</h3>${svgText($("svg", box), info)}<p style="max-width:800px">${info.description}</p></body>`); w.document.close(); w.print(); };
  draw(); return box;
}
function svgText(svg) { const c = svg.cloneNode(true); c.setAttribute("xmlns", NS); c.querySelectorAll("text").forEach(t => { t.setAttribute("fill", "#000"); t.setAttribute("font-size", "10"); }); c.querySelectorAll(".grid").forEach(l => l.setAttribute("stroke", "#ccc")); return new XMLSerializer().serializeToString(c); }
function download(name, text) { const a = el("a", { href: URL.createObjectURL(new Blob([text], { type: "image/svg+xml" })), download: name.replace(/\W+/g, "_") + ".svg" }); a.click(); }

/* horizontal bars: model space vs observed per variation point */
function pointBars(host) {
  const info = D.charts.point_space; let scale = "log";
  const box = el("div", { class: "chart" }, `<div class="bar"><h3>${info.title}</h3><span><button class="btn" data-a="scale"></button> <button class="btn" data-a="svg">SVG</button></span></div><div class="plot"></div><div class="note legend"><span style="color:${PALETTE[0]}">&#9632;</span> model space &nbsp; <span style="color:${PALETTE[1]}">&#9632;</span> observed distinct configurations</div><p class="desc">${info.description}</p>`); host.append(box);
  const draw = () => {
    const rows = PTS, rh = 22, m = { l: 300, r: 20, t: 8, b: 30 }, W = 780, H = m.t + m.b + rows.length * rh;
    const val = (r, k) => scale === "log" ? (k === "m" ? +r.model_space_log10 : Math.log10(Math.max(1, +r.observed_distinct_configurations))) : (k === "m" ? Math.pow(10, +r.model_space_log10) : +r.observed_distinct_configurations);
    const finite = rows.flatMap(r => [val(r, "m"), val(r, "o")]).filter(v => Number.isFinite(v) && v < 1e300), max = Math.max(...finite) || 1, X = v => m.l + Math.min(v, max) / max * (W - m.l - m.r);
    let g = rows.map((r, i) => { const y = m.t + i * rh, a = val(r, "m"), b = val(r, "o"); return `<text x="${m.l - 6}" y="${y + 13}" text-anchor="end">${"\u00a0".repeat((+r.depth - 1) * 2)}${r.variation_point.split(" > ").pop()}</text>
      <rect x="${m.l}" y="${y + 2}" width="${Number.isFinite(a) && a < 1e300 ? X(a) - m.l : 0}" height="8" fill="${PALETTE[0]}"><title>${r.variation_point}: ${r.model_space_sci}</title></rect>
      <rect x="${m.l}" y="${y + 11}" width="${X(b) - m.l}" height="8" fill="${PALETTE[1]}"><title>${r.variation_point}: ${r.observed_distinct_configurations} observed (${r.observed_pct_of_model_space})</title></rect>`; }).join("");
    const ticks = Array.from({ length: 6 }, (_, i) => max * i / 5); g += ticks.map(t => `<line class="grid" x1="${X(t)}" x2="${X(t)}" y1="${m.t}" y2="${H - m.b}"/><text x="${X(t)}" y="${H - 12}" text-anchor="middle">${scale === "log" ? sup(Math.round(t)) : fmt(t)}</text>`).join("");
    $(".plot", box).innerHTML = `<svg xmlns="${NS}" viewBox="0 0 ${W} ${H}" width="100%" font-family="sans-serif">${g}</svg>`;
    $("[data-a=scale]", box).textContent = scale === "log" ? "axis: log10 \u21c4 linear" : "axis: linear \u21c4 log10";
  };
  $("[data-a=scale]", box).onclick = () => { scale = scale === "log" ? "linear" : "log"; draw(); };
  $("[data-a=svg]", box).onclick = () => download(info.title, svgText($("svg", box)));
  draw();
}

/* ---------- views ---------- */
const views = {
  overview(root) {
    const lastCum = [...EXP].reverse().find(r => r.cumulative_model_space_log10) || {};
    const cards = [["Expansions", S.expansions], ["Printed cards", S.cards], ["Distinct card names", S.distinct_card_names], ["Distinct configurations observed", S.distinct_configurations_observed],
      ["Cards sharing a configuration (%)", S.indistinguishable_cards_pct], ["Model space (all expansions)", bigText(S.global_model_space_sci), true], ["Observed % of the model space", bigText(S.observed_pct_of_global_model_space), true], ["Features / constraints of the global model", `${S.global_model_features} / ${S.global_model_constraints}`, true], ["Variation points analysed", S.variation_points], ["Points whose Z3 count equals the structural count", `${S.z3_verified_points} (mismatches: ${S.z3_mismatched_points})`, true]];
    const ok = EXP.filter(r => r.cards_accepted_by_model_pct !== ""); if (ok.length) cards.push(["Validated cards accepted by their model (%)", +(ok.reduce((a, r) => a + +r.cards_accepted_by_model_pct, 0) / ok.length).toFixed(2)]);
    root.append(el("div", { class: "cards" }, cards.map(([k, v, raw]) => `<div class="card"><b>${raw ? v : fmt(+v)}</b><span>${k}</span></div>`).join("")));
    root.append(el("p", { class: "note" }, `<b>How to read the numbers.</b> The <i>model space</i> is the exact number of configurations (an integer with ${S.global_model_space_sci.split("^")[1] ? (+S.global_model_space_sci.split("^")[1] + 1) : ""} digits) allowed by the feature model's tree structure and numeric domains. It is an upper bound: ${S.model_space_note.split(";")[1] || ""} <i>Observed</i> configurations merge cards that the model cannot tell apart (every basic Plains is one configuration). Charts draw huge numbers as powers of ten; use the axis button to switch between log10 and linear where the numbers fit.`));
    const host = el("div"); root.append(host); evolution(host, true);
  },
  evolution(root) { evolution(root, false); },
  expansions(root) {
    const cols = ["expansion_order", "expansion_code", "expansion_name", "release_year", "cards_in_expansion", "distinct_configurations_observed", "new_configurations", "indistinguishable_cards_pct", "mean_features_per_card", "model_features", "model_space_sci", "observed_pct_of_model_space", "cards_accepted_by_model_pct"];
    const filter = el("input", { placeholder: "filter by code or name" }), wrap = el("div", { class: "tablewrap" }); let sort = "expansion_order", dir = 1;
    const cmp = (a, b) => { const x = num(a[sort]), y = num(b[sort]); return (Number.isNaN(x) || Number.isNaN(y) ? (a[sort] > b[sort] ? 1 : -1) : x - y) * dir; };
    const draw = () => { const q = filter.value.toLowerCase(); const rows = EXP.filter(r => !q || (r.expansion_code + r.expansion_name).toLowerCase().includes(q)).sort(cmp);
      wrap.innerHTML = `<table><thead><tr>${cols.map(c => `<th data-c="${c}" title="${(DICT[c] || "").replace(/"/g, "&quot;")}">${label(c)}</th>`).join("")}</tr></thead><tbody>${rows.map(r => `<tr data-s="${String(r.expansion_order).padStart(4, "0")}-${r.expansion_code}">${cols.map(c => `<td>${c.endsWith("_sci") || c.includes("pct_of_model") ? bigText(r[c]) : (isNaN(num(r[c])) ? r[c] : fmt(num(r[c])))}</td>`).join("")}</tr>`).join("")}</tbody></table>`;
      wrap.querySelectorAll("th").forEach(th => th.onclick = () => { dir = sort === th.dataset.c ? -dir : 1; sort = th.dataset.c; draw(); });
      wrap.querySelectorAll("tbody tr").forEach(tr => tr.onclick = () => { show("model"); loadModel(tr.dataset.s); }); };
    filter.oninput = draw; root.append(filter, el("p", { class: "note" }, "Hover a column name for its meaning (see also the Glossary tab). Click a header to sort, a row to open its feature model."), wrap); draw();
  },
  points(root) {
    pointBars(root);
    const rows = PTS, wrap = el("div", { class: "tablewrap" }), cols = ["variation_point", "group_kind", "concrete_features", "model_space_sci", "model_space_with_constraints_z3", "z3_matches_structural", "observed_distinct_configurations", "observed_pct_of_model_space", "cards_using_point_pct", "mean_features_when_used"];
    wrap.innerHTML = `<table><thead><tr>${cols.map(c => `<th title="${(DICT[c] || "").replace(/"/g, "&quot;")}">${label(c)}</th>`).join("")}</tr></thead><tbody>${rows.map(r => `<tr data-p="${r.variation_point}">${cols.map(c => `<td>${c.endsWith("_sci") || c.includes("pct_of_model") ? bigText(r[c]) : (c === "variation_point" ? r[c] : (isNaN(num(r[c])) ? r[c] : fmt(num(r[c]))))}</td>`).join("")}</tr>`).join("")}</tbody></table>`;
    root.append(el("h2", {}, "Complexity of each variation point"), el("p", { class: "note" }, "Click a row to see how that point evolved. The Z3 count (flamapy z3 plugin) enumerates configurations, so it is only available for small points; where present it equals the structural count, which verifies the counter."), wrap);
    const host = el("div"); root.append(host);
    const showPoint = name => { host.innerHTML = ""; const series = D.pointEvolution.filter(r => r.variation_point === name).map(r => ({ ...r, release_date: "" }));
      chart(host, "point_evolution", { rows: series, x: year, xmode: "year", xlabel: "Release year", ylabel: "distinct configurations of " + name, series: [{ key: "cumulative_observed_distinct", label: "cumulative distinct configurations" }, { key: "observed_distinct_in_expansion", label: "distinct in the expansion" }, { key: "cards_using_point", label: "cards using the point" }], scale: "log" }); };
    wrap.querySelectorAll("tbody tr").forEach(tr => tr.onclick = () => showPoint(tr.dataset.p)); showPoint("Text Rules > Triggered Abilities");
  },
  model(root) {
    const sel = el("select", {}, `<option value="ALL_EXPANSIONS">ALL_EXPANSIONS (global)</option>` + EXP.map(r => `<option value="${String(r.expansion_order).padStart(4, "0")}-${r.expansion_code}">${String(r.expansion_order).padStart(4, "0")} ${r.expansion_code} - ${r.expansion_name}</option>`).join(""));
    const search = el("input", { placeholder: "search feature" }), docs = el("input", { type: "checkbox" }), game = el("input", { type: "checkbox" });
    root.append(sel, " ", search, " ", docs, " show docs ", game, " gameplay only", el("div", { id: "mbody" }));
    sel.onchange = () => loadModel(sel.value); search.oninput = docs.onchange = game.onchange = () => renderTree();
    window.__ui = { sel, search, docs, game }; loadModel(sel.value);
  },
  glossary(root) {
    root.append(el("p", { class: "note" }, "Every column of the CSV files written by Phase 4 (data/analysis/) and what it means."));
    root.append(el("div", { class: "tablewrap" }, `<table><thead><tr><th>file</th><th>column</th><th>meaning</th></tr></thead><tbody>${D.dictionary.map(r => `<tr><td>${r.file}</td><td>${r.column}</td><td style="text-align:left;white-space:normal">${r.description}</td></tr>`).join("")}</tbody></table>`));
  },
};

function evolution(root, compact) {
  const type = el("select", {}, `<option value="year">x axis: release year</option><option value="order">x axis: expansion order</option>`), minc = el("input", { type: "number", value: 0, min: 0, style: "width:80px" });
  const host = el("div"); if (!compact) root.append(type, " min cards ", minc, el("span", { class: "note" }, " (only for per-expansion charts)")); root.append(host);
  const draw = () => {
    host.innerHTML = ""; const byYear = type.value === "year", x = byYear ? year : (r => +r.expansion_order), xmode = byYear ? "year" : "order", xl = byYear ? "Release year" : "Expansion (Phase 1 order)";
    const per = EXP.filter(r => +r.cards_in_expansion >= +minc.value), cum = EXP.filter(r => r.cumulative_model_space_log10);
    cum.forEach(r => { r._obs = Math.log10(+r.cumulative_distinct_configurations); r._pct = r._obs - +r.cumulative_model_space_log10 + 2; });
    const base = { x, xmode, xlabel: xl };
    chart(host, "space_vs_observed", { ...base, rows: cum, ylabel: "configurations", scale: "log", series: [{ key: "cumulative_model_space_log10", label: "model of expansions 1..k (exact count)", log10: true }, { key: "_obs", label: "distinct configurations observed", log10: true }] });
    chart(host, "coverage", { ...base, rows: cum, ylabel: "% of the model space observed", scale: "log", series: [{ key: "_pct", label: "observed / model space (%)", log10: true }] });
    if (compact) return;
    chart(host, "model_growth", { ...base, rows: cum, ylabel: "features", series: [{ key: "cumulative_model_features", label: "cumulative model" }] });
    chart(host, "new_configurations", { ...base, rows: per, ylabel: "new configurations", type: "bar", series: [{ key: "new_configurations", label: "new configurations" }] });
    chart(host, "cumulative_configurations", { ...base, rows: per, ylabel: "configurations", series: [{ key: "cumulative_distinct_configurations", label: "cumulative distinct" }] });
    chart(host, "duplicates", { ...base, rows: per, ylabel: "% of cards", type: "scatter", series: [{ key: "indistinguishable_cards_pct", label: "cards sharing a configuration (%)" }] });
    chart(host, "card_complexity", { ...base, rows: per, ylabel: "per card", series: [{ key: "mean_features_per_card", label: "mean features per card" }, { key: "p90_features_per_card", label: "90th percentile" }, { key: "mean_abilities_per_card", label: "mean abilities per card" }] });
    chart(host, "model_per_expansion", { ...base, rows: per, ylabel: "count", type: "scatter", series: [{ key: "model_features", label: "features" }, { key: "model_constraints", label: "constraints" }] });
  };
  type.onchange = minc.onchange = draw; draw();
}

/* ---------- feature model explorer ---------- */
let current = null;
function loadModel(stem) {
  if (window.__ui) window.__ui.sel.value = stem;
  const done = () => { current = window.TREES[stem]; renderTree(); };
  if (window.TREES && window.TREES[stem]) return done();
  const s = el("script", { src: `data/trees/${stem}.js` }); s.onload = done; s.onerror = () => { $("#mbody").innerHTML = "<p class='note'>Tree not found (was the site built with --no-trees?)</p>"; }; document.head.append(s);
}
function renderTree() {
  if (!current) return; const { search, docs, game } = window.__ui, q = search.value.toLowerCase(), body = $("#mbody");
  const code = current.stem.replace(/^\d+-/, ""), row = EXP.find(r => r.expansion_code === code), contrib = row ? D.topLevel.filter(r => r.expansion_code === code && r.expansion_order === row.expansion_order) : [];
  let n = 0; const count = t => { n++; (t.c || []).forEach(count); }; count(current.tree);
  const match = t => !q || t.n.toLowerCase().includes(q) || (t.c || []).some(match), gp = t => !game.checked || t.gp !== false;
  const li = t => { if (!match(t) || !gp(t)) return ""; const kids = (t.c || []).map(li).join(""), open = q || t.g === "root" ? " open" : "";
    const name = q ? t.n.replace(new RegExp(q.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"), "ig"), m => `<mark>${m}</mark>`) : t.n;
    const meta = [t.i ? "Integer" : "", t.r ? "rule " + t.r : "", t.v !== undefined ? "value " + t.v : "", t.cr ? "regular range " + t.cr : "", t.oc ? "observed cardinality " + t.oc : ""].filter(Boolean).join(" \u00b7 ");
    return `<li class="${t.gp === false ? "nogame" : ""}">${kids ? `<details${open}><summary>` : ""}<span class="${t.a ? "abs" : ""}">${name}</span> <span class="g">${t.g}</span> <span class="meta">${meta}</span>${kids ? `</summary><ul>${kids}</ul></details>` : ""}${docs.checked && t.d ? `<div class="doc">${t.d}</div>` : ""}</li>`; };
  const facts = row ? `<p class="note">${row.cards_in_expansion} cards \u00b7 ${row.distinct_configurations_observed} distinct configurations \u00b7 model space ${bigText(row.model_space_sci)} \u00b7 observed ${bigText(row.observed_pct_of_model_space)} of it \u00b7 ${row.cards_accepted_by_model_pct === "" ? "validation not run" : row.cards_accepted_by_model_pct + " % of validated cards accepted by the model (Z3)"}</p>` : "";
  body.innerHTML = `<h2>${current.stem}: ${n} features, ${current.constraints.length} cross-tree constraints</h2>${facts}`;
  if (contrib.length) { const host = el("div"); body.append(host); chart(host, "top_level_space", { rows: contrib.map((r, i) => ({ ...r, i })), x: r => r.i, xmode: "order", xlabel: "top-level variation point (" + contrib.map(c => c.variation_point).join(", ") + ")", ylabel: "configurations", scale: "log", type: "bar", series: [{ key: "model_space_log10", label: "configurations of the point", log10: true }] }); }
  body.append(el("div", { class: "tree" }, `<ul>${li(current.tree)}</ul>`), el("h2", {}, "Cross-tree constraints"), el("pre", { class: "note" }, current.constraints.join("\n").replace(/</g, "&lt;")));
}

/* ---------- tabs ---------- */
function show(name) { document.querySelectorAll("nav button").forEach(b => b.classList.toggle("on", b.dataset.tab === name)); document.querySelectorAll("main > section").forEach(s => { s.hidden = s.id !== name; if (s.id === name && !s.dataset.ready) { s.dataset.ready = 1; views[name](s); } }); }
document.querySelectorAll("nav button").forEach(b => b.onclick = () => show(b.dataset.tab));
show("overview");
