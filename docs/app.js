"use strict";
/* Views of the site: one per research question, plus the data explorer. The questions,
   their charts and their findings come from analysis/research_questions.py. */
const D = window.MTG, EXP = D.expansions, S = D.summary, PTS = D.points;
const DICT = {};
D.dictionary.forEach(r => { DICT[r.column] = DICT[r.column] || r.description; });
const label = c => c.replace(/_/g, " ");
const leaf = path => path.split(" > ").pop();
const stemOf = r => `${String(r.expansion_order).padStart(4, "0")}-${r.expansion_code}`;
const year = r => {
  const d = r.release_date || "";
  if (/^\d{4}-\d{2}/.test(d)) return +d.slice(0, 4) + (+d.slice(5, 7) - 1) / 12;
  return r.release_year ? +r.release_year + 0.5 : NaN;
};
const byOrder = Object.fromEntries(EXP.map(r => [r.expansion_order, r]));

/* ---------- controls shared by the charts with one point per expansion ---------- */
const settings = { x: "date", min: 0 };
const time = () => settings.x === "date" ? { dates: true, xlabel: "Release date" } : { xlabel: "Expansion (chronological order)" };
const timeX = r => settings.x === "date" ? year(r) : +r.expansion_order;
const perSet = () => EXP.filter(r => +r.cards_in_expansion >= settings.min);
const cumulative = rows => rows.filter(r => r.cumulative_model_space_log10);
const column = key => r => num(r[key]);
const realized = r => Math.log10(+r.cumulative_distinct_configurations);
const overTime = (host, id, series, options) => plot(host, id, { ...time(), ...options, series: series.map(([name, rows, y]) => ({ label: name, rows, x: timeX, y })) });
let runningCards = 0;
EXP.forEach(r => { runningCards += +r.new_card_names; r._cards = runningCards; });

/* ---------- one function per chart ---------- */
const CHARTS = {
  // RQ1
  top_level_space: (host, rows = D.derived.spaceByPoint, title) => bars(host, "top_level_space", { title, scale: "power", xlabel: "Configurations", series: [""], rows: rows.map(([p, v]) => ({ label: p, values: [v] })) }),
  nested_point_space: host => bars(host, "nested_point_space", { scale: "power", xlabel: "Configurations", series: [""], rows: PTS.filter(r => r.depth === "2").sort((a, b) => b.model_space_log10 - a.model_space_log10).map(r => ({ label: r.variation_point, values: [+r.model_space_log10] })) }),
  features_by_point: host => bars(host, "features_by_point", { stacked: true, xlabel: "Features", series: ["Boolean", "Integer", "Abstract"], rows: [...D.featuresByPoint].sort((a, b) => b.features - a.features).map(r => ({ label: r.variation_point, values: [+r.boolean_features, +r.integer_features, +r.abstract_features] })) }),
  model_size_vs_space: host => plot(host, "model_size_vs_space", { scatter: true, yscale: "power", xlabel: "Features of the model", ylabel: "Configurations", series: [{ label: "", rows: perSet(), x: column("model_features"), y: column("model_space_log10") }] }),
  // RQ2
  point_space: host => bars(host, "point_space", { scale: "power", tree: true, xlabel: "Configurations", series: ["Modeled", "Realized"], rows: PTS.map(r => ({ label: leaf(r.variation_point), tip: r.variation_point, indent: +r.depth - 1, values: [+r.model_space_log10, Math.log10(Math.max(1, +r.observed_distinct_configurations))], note: `Realized: ${bigText(r.observed_pct_of_model_space)}` })) }),
  configuration_frequency: host => columns(host, "configuration_frequency", { xlabel: "Different cards with the same configuration", ylabel: "Configurations", rows: D.configurationFrequency.map(r => ({ label: r.cards_sharing_configuration, value: +r.configurations })) }),
  configuration_size: host => columns(host, "configuration_size", { xlabel: "Features selected", ylabel: "Configurations", rows: D.configurationSize.map(r => ({ label: r.features_selected, value: +r.distinct_configurations })) }),
  feature_usage: host => columns(host, "feature_usage", { xlabel: "Cards that use the feature", ylabel: "Features", rows: D.derived.usage.map(([bin, value]) => ({ label: bin, value })) }),
  variant_distribution: host => variantChart(host),
  duplicates: host => overTime(host, "duplicates", [["", perSet(), column("indistinguishable_cards_pct")]], { scatter: true, ylabel: "Cards (%)" }),
  // RQ3
  space_vs_observed: host => overTime(host, "space_vs_observed", [["Modeled", cumulative(EXP), column("cumulative_model_space_log10")], ["Realized", cumulative(EXP), realized]], { yscale: "power", ylabel: "Configurations" }),
  coverage: host => overTime(host, "coverage", [["", cumulative(EXP), r => realized(r) - r.cumulative_model_space_log10 + 2]], { yscale: "power", ylabel: "Realized share of the modeled space (%)" }),
  model_growth: host => overTime(host, "model_growth", [["", EXP, column("cumulative_model_features")]], { ylabel: "Features" }),
  cumulative_configurations: host => overTime(host, "cumulative_configurations", [["Different cards", EXP, r => r._cards], ["Different configurations", EXP, column("cumulative_distinct_configurations")]], { ylabel: "Total" }),
  new_configurations: host => overTime(host, "new_configurations", [["", perSet(), column("new_configurations_pct")]], { scatter: true, ylabel: "New configurations (%)" }),
  card_complexity: host => overTime(host, "card_complexity", [["Features, 90th percentile", perSet(), column("p90_features_per_card")], ["Features, mean", perSet(), column("mean_features_per_card")], ["Abilities, mean", perSet(), column("mean_abilities_per_card")]], { ylabel: "Per card" }),
  point_evolution: (host, names = D.derived.evolutionPoints) => overTime(host, "point_evolution", names.map(name => [leaf(name), D.pointEvolution.filter(r => r.variation_point === name).map(r => ({ ...byOrder[r.expansion_order], ...r })), column("cumulative_observed_distinct")]), { ylabel: "Different configurations" }),
  // RQ4
  analysis_times: host => dots(host, "analysis_times", { series: ["Median set", "Slowest set", "Global model"], rows: D.derived.analysisTimes.map(([name, ...values]) => ({ label: name, values })) }),
  analysis_scaling: host => plot(host, "analysis_scaling", { scatter: true, yscale: "log", yformat: seconds, xlabel: "Features of the model", ylabel: "Time", series: [["Core and dead features", "core_dead_seconds"], ["Satisfiability", "satisfiable_seconds"], ["Translate to Z3", "translate_seconds"]].map(([name, key]) => ({ label: name, rows: D.analyzability, x: column("model_features"), y: r => Math.log10(num(r[key])) })) }),
  enumeration_scaling: host => plot(host, "enumeration_scaling", { scatter: true, xscale: "log", yscale: "log", yformat: seconds, xlabel: "Configurations", ylabel: "Time", series: [{ label: "", rows: D.enumeration, x: r => Math.log10(+r.configurations), y: r => Math.log10(+r.seconds) }] }),
  // RQ5
  scope_space: host => { const main = Object.fromEntries(D.derived.spaceByPoint); bars(host, "scope_space", { scale: "power", xlabel: "Configurations", series: ["Core and expansion sets", "Complete catalog"], rows: D.comparison.spaceByPoint.map(([p, v]) => ({ label: p, values: [main[p] || 0, v] })) }); },
  scope_growth: host => overTime(host, "scope_growth", [["Core and expansion sets", cumulative(EXP), column("cumulative_model_space_log10")], ["Complete catalog", cumulative(D.comparison.expansions), column("cumulative_model_space_log10")]], { yscale: "power", ylabel: "Configurations" }),
  set_type_complexity: host => bars(host, "set_type_complexity", { item: "type of set", xlabel: "Mean features per card", series: [""], rows: D.comparison.setTypes.map(r => ({ label: label(r.set_type), values: [r.mean_features_per_card], muted: !S.set_types.includes(r.set_type), note: `${fmt(r.sets)} sets, ${fmt(r.cards)} cards` })) }),
};

/* ---------- variants of a point: cards against models ---------- */
/* Load data/<folder>/<stem>.js once; it adds window[store][stem] */
function loadData(folder, store, stem, done, failed) {
  if (window[store] && window[store][stem]) { done(window[store][stem]); return; }
  const s = el("script", { src: `data/${folder}/${stem}.js` });
  s.onload = () => done(window[store][stem]);
  s.onerror = failed;
  document.head.append(s);
}
const setOptions = () => EXP.map(r => `<option value="${stemOf(r)}">${stemOf(r)} ${esc(r.expansion_name)}</option>`).join("");
/* A tiny share is not 0, and an almost complete one is not 100 */
const share = v => v !== 0 && v < 0.1 ? `${+v.toPrecision(2)}` : v > 99.9 && v < 100 ? `${+(100 - (100 - v).toPrecision(1)).toFixed(10)}` : fmt(v);
const percent = v => `${share(v)}%`;
const MOST_USED = 25;

function variantChart(host) {
  const variants = Object.fromEntries(Object.entries(D.variants).map(([point, rows]) => [point, rows.map(toVariant)]));
  const pointOf = {};
  Object.entries(variants).forEach(([point, rows]) => rows.forEach(v => { pointOf[v.name.toLowerCase()] = [point, v.name]; }));
  const point = el("select", { "aria-label": "Variation point" }, Object.keys(variants).map(p => `<option value="${esc(p)}">${esc(leaf(p))} (${variants[p].length})</option>`).join(""));
  const model = el("select", { "aria-label": "Cards and model" }, `<option value="">All sets</option>` + setOptions());
  const find = el("input", { placeholder: "Find a variant (e.g. Flying)", "aria-label": "Find a variant", list: "variant-names" });
  const all = el("input", { type: "checkbox" }), allLabel = el("label", {}, "");
  const controls = el("p", { class: "controls" }), facts = el("p", { class: "note" }), box = el("div");
  controls.append(point, model, find, el("datalist", { id: "variant-names" }, Object.values(pointOf).map(([, name]) => `<option value="${esc(name)}">`).join("")), allLabel);
  host.append(controls, facts, box);
  point.value = "Text Rules > Keyword Abilities";
  let found = "";

  const draw = own => {
    const set = own && EXP.find(r => stemOf(r) === model.value), everywhere = variants[point.value];
    const rows = own ? (own[point.value] || []).map(toVariant) : everywhere, inGlobal = Object.fromEntries(everywhere.map(v => [v.name, v]));
    const cardsOf = set ? `Cards of ${set.expansion_code}` : "Published cards", modelOf = set && `Model of ${set.expansion_code}`;
    const series = [cardsOf, "Global model", ...(set ? [modelOf] : [])];
    rows.forEach((v, i) => { v.rank = i + 1; });
    const shown = rows.filter(v => all.checked || v.rank <= MOST_USED || v.name === found);
    allLabel.innerHTML = ` Show all ${rows.length}`;
    allLabel.prepend(all);
    allLabel.hidden = rows.length <= MOST_USED;
    const mine = rows.find(v => v.name === found), global = inGlobal[found];
    facts.innerHTML = !found ? "" : !mine ? `No card of ${set.expansion_code} has <b>${esc(found)}</b>, so it is not in the model of that set.`
      : `<b>${esc(found)}</b> is number ${mine.rank} of ${rows.length}. ${fmt(mine.cards)} different cards have it, ${percent(mine.cardsAll)} of ${set ? "the cards of the set" : "all the cards"}. It is in `
        + (set ? `${bigText(mine.configurations)} configurations of the model of the set (${percent(mine.modelAll)}) and in ` : "")
        + `${bigText(global.configurations)} configurations of the global model (${percent(global.modelAll)}).`;
    facts.hidden = !found;
    box.innerHTML = "";
    if (!rows.length) { box.innerHTML = `<p class="note">No card of ${set.expansion_code} uses this variation point.</p>`; return; }
    const shares = v => [v.cardsShare, inGlobal[v.name].modelShare, ...(set ? [v.modelShare] : [])];
    bars(box, "variant_distribution", {
      title: `${leaf(point.value)}: ${set ? set.expansion_name : "all sets"}`, series, unit: "%", annotate: percent, xlabel: `Share of the cards or configurations with ${leaf(point.value)} (%)`,
      rows: shown.map(v => ({
        label: `${v.rank}. ${v.name}`, strong: v.name === found, values: shares(v),
        note: `${fmt(v.cards)} cards<br>Global model: ${bigText(inGlobal[v.name].configurations)} configurations${set ? `<br>${modelOf}: ${bigText(v.configurations)} configurations` : ""}`,
      })),
      table: {
        head: ["variant", "rank", "cards", `${cardsOf} (%)`, "Global model (%)", ...(set ? [`${modelOf} (%)`] : []), "configurations, global", ...(set ? [`configurations, ${set.expansion_code}`] : [])],
        rows: rows.map(v => [v.name, v.rank, v.cards, ...shares(v).map(share), inGlobal[v.name].configurations, ...(set ? [v.configurations] : [])]),
      },
    });
  };
  const update = () => model.value ? loadData("variants", "VARIANTS", model.value, draw, () => { box.innerHTML = "<p class='note'>There are no data of this set.</p>"; }) : draw();
  point.onchange = () => { found = find.value = ""; update(); };
  model.onchange = all.onchange = update;
  find.oninput = () => {
    const match = pointOf[find.value.trim().toLowerCase()];
    if (!match && find.value) return;
    found = match ? match[1] : "";
    if (match) point.value = match[0];
    update();
  };
  update();
}
/* The order of the values is VARIANT_FIELDS of build_site.py */
function toVariant([name, cards, cardsAll, cardsShare, configurations, modelAll, modelShare]) {
  return { name, cards, cardsAll, cardsShare, configurations, modelAll, modelShare };
}

/* ---------- views ---------- */
const tiles = items => el("div", { class: "cards" }, items.map(([name, value]) => `<div class="card"><span>${name}</span><b>${bigText(typeof value === "number" ? fmt(value) : value)}</b></div>`).join(""));
const answer = q => `<ul class="answer">${q.findings.map(f => `<li>${bigText(f)}</li>`).join("")}</ul>`;
const missing = q => `<p class="missing">There are no data for this question yet. Run <code>${q.missing}</code> and build the site again.</p>`;

/* Cards and models on which the answers are based */
function corpusTable({ head, groups, note }) {
  const rows = groups.map(g => `<tr><th colspan="${head.length}" scope="colgroup">${g.title}</th></tr>`
    + g.rows.map(r => `<tr>${r.map(c => `<td>${bigText(c)}</td>`).join("")}</tr>`).join("")).join("");
  return el("section", {}, `<h3>Cards and models studied</h3><div class="tablewrap corpus"><table><thead><tr>${head.map(h => `<th>${h}</th>`).join("")}</tr></thead><tbody>${rows}</tbody></table></div><p class="note">${note}</p>`);
}

function questionView(q) {
  return root => {
    root.append(el("header", { class: "question" }, `<p class="kicker">${q.id}. ${q.title}</p><h2>${q.question}</h2>${q.available ? `<h3>In brief</h3>${answer(q)}` : missing(q)}`));
    if (!q.available) return;
    const table = D.comparison && q.id === "RQ5" ? D.comparison.table : null;
    if (table) root.append(el("div", { class: "tablewrap scope" }, tableHtml(["measure", "core and expansion sets", "complete catalog"], table.map(r => [r.measure, r.main, r.all]))));
    if (q.id === "RQ1") root.append(corpusTable(D.corpus));
    const host = el("div");
    const draw = () => { host.innerHTML = ""; q.charts.forEach(id => CHARTS[id](host)); };
    if (q.id === "RQ3") {
      const x = el("select", { "aria-label": "Horizontal axis" }, `<option value="date">By release date</option><option value="order">By expansion order</option>`);
      const min = el("input", { type: "number", min: 0, value: settings.min, "aria-label": "Minimum number of cards" });
      const controls = el("p", { class: "controls" });
      controls.append(x, el("label", {}, "Only expansions with at least"), min, el("label", {}, "cards (novelty and card complexity)"));
      x.onchange = min.onchange = () => { settings.x = x.value; settings.min = +min.value; draw(); settings.x = "date"; settings.min = 0; };
      root.append(controls);
    }
    root.append(host);
    draw();
  };
}

const views = {
  overview(root) {
    root.append(el("p", { class: "lead" }, "Each Magic: The Gathering card is seen as a configuration of a feature model. This site shows how large and complex that variability is, how much of it the published cards use, and how it changes over time."));
    root.append(tiles([["Expansions", S.expansions], ["Different cards", S.distinct_card_names], ["Features of the global model", S.global_model_features], ["Modeled configurations", S.global_model_space_sci], ["Realized configurations", S.distinct_configurations_observed]]));
    root.append(el("h2", {}, "Research questions"));
    const list = el("div", { class: "questions" });
    D.questions.forEach(q => {
      const card = el("a", { href: "#" + q.id.toLowerCase(), class: "rq" }, `<p class="kicker">${q.id}. ${q.title}</p><p class="q">${q.question}</p>${q.available ? `<p class="a">${bigText(q.findings[1] || q.findings[0])}</p>` : `<p class="a">No data yet.</p>`}`);
      list.append(card);
    });
    root.append(list);
    root.append(el("h2", {}, "How to read the numbers"), el("p", { class: "note" }, `<b>Modeled configurations</b> are those that the feature model allows. The number is exact: it applies the structure of the tree, the limits of the numbers and every constraint between features. <b>Realized configurations</b> are the different ones found in published cards: cards that the model cannot tell apart, such as all the basic Plains, count once. Charts show very large numbers as powers of ten.`));
  },
  expansions(root) {
    const cols = ["expansion_order", "expansion_code", "expansion_name", "set_type", "release_year", "cards_in_expansion", "distinct_configurations_observed", "new_configurations", "indistinguishable_cards_pct", "mean_features_per_card", "model_features", "model_space_sci", "observed_pct_of_model_space", "cards_accepted_by_model_pct"];
    const filter = el("input", { placeholder: "Filter by code or name", "aria-label": "Filter by code or name" }), wrap = el("div", { class: "tablewrap" });
    let sort = "expansion_order", dir = 1;
    const value = (r, c) => c === "model_space_sci" ? num(r.model_space_log10) : num(r[c]);
    const cmp = (a, b) => { const x = value(a, sort), y = value(b, sort); return (Number.isNaN(x) || Number.isNaN(y) ? (a[sort] > b[sort] ? 1 : -1) : x - y) * dir; };
    const cell = (r, c) => c === "release_year" || Number.isNaN(num(r[c])) ? bigText(r[c]) : fmt(num(r[c]));
    const draw = () => {
      const q = filter.value.toLowerCase(), rows = EXP.filter(r => !q || (r.expansion_code + r.expansion_name).toLowerCase().includes(q)).sort(cmp);
      wrap.innerHTML = `<table><thead><tr>${cols.map(c => `<th data-c="${c}" title="${esc(DICT[c] || "")}">${label(c)}</th>`).join("")}</tr></thead><tbody>${rows.map(r => `<tr data-s="${stemOf(r)}">${cols.map(c => `<td>${cell(r, c)}</td>`).join("")}</tr>`).join("")}</tbody></table>`;
      wrap.querySelectorAll("th").forEach(th => { th.onclick = () => { dir = sort === th.dataset.c ? -dir : 1; sort = th.dataset.c; draw(); }; });
      wrap.querySelectorAll("tbody tr").forEach(tr => { tr.onclick = () => { location.hash = "model"; show("model"); loadModel(tr.dataset.s); }; });
    };
    filter.oninput = draw;
    root.append(el("h2", {}, "Expansions"), filter, el("p", { class: "note" }, "Hover over a column name to see its meaning. Click a header to sort, or a row to open its feature model."), wrap);
    draw();
  },
  points(root) {
    const cols = ["variation_point", "group_kind", "concrete_features", "model_space_sci", "model_space_z3", "z3_matches", "observed_distinct_configurations", "observed_pct_of_model_space", "cards_using_point_pct", "mean_features_when_used"];
    const wrap = el("div", { class: "tablewrap" }, `<table><thead><tr>${cols.map(c => `<th title="${esc(DICT[c] || "")}">${label(c)}</th>`).join("")}</tr></thead><tbody>${PTS.map(r => `<tr data-p="${esc(r.variation_point)}">${cols.map(c => `<td>${Number.isNaN(num(r[c])) ? bigText(r[c]) : fmt(num(r[c]))}</td>`).join("")}</tr>`).join("")}</tbody></table>`);
    const host = el("div"), title = el("h2");
    root.append(el("h2", {}, "Variation points of the global model"), el("p", { class: "note" }, "Click a row to see how the realized configurations of that point grow over time. The Z3 count lists the configurations one by one, so it only exists for small points; it is an independent check of our counter."), wrap, title, host);
    const showPoint = name => { host.innerHTML = ""; title.textContent = name; CHARTS.point_evolution(host, [name]); };
    wrap.querySelectorAll("tbody tr").forEach(tr => { tr.onclick = () => showPoint(tr.dataset.p); });
    showPoint("Text Rules > Triggered Abilities");
    if (D.maxima.length) {
      const text = { counts: 1, example_cards: 1, variants_of_first_example: 1, variation_point: 1 };
      const shown = ["variation_point", "counts", "cards_maximum", "cards_at_maximum", "example_cards", "variants_of_first_example"];
      root.append(el("h2", {}, "Cards that reach each maximum"), el("p", { class: "note" }, "The upper bound of a group [a..b] is the largest number of different variants found in one card. Two abilities of a card that deal damage count as one variant; the number of abilities has its own rows. The last two rows are the limits on the whole card."),
        el("div", { class: "tablewrap text maxima" }, tableHtml(shown.map(label), D.maxima.map(r => shown.map(c => c === "variation_point" ? leaf(r[c]) : text[c] ? r[c] : fmt(+r[c]))))));
    }
  },
  model(root) {
    const sel = el("select", { "aria-label": "Feature model" }, `<option value="ALL_EXPANSIONS">Global model (all expansions)</option>` + setOptions());
    const search = el("input", { placeholder: "Search feature", "aria-label": "Search feature" }), docs = el("input", { type: "checkbox" }), game = el("input", { type: "checkbox" });
    const docsLabel = el("label", {}, " Show rules text"), gameLabel = el("label", {}, " Only features that affect gameplay");
    docsLabel.prepend(docs);
    gameLabel.prepend(game);
    const controls = el("p", { class: "controls" });
    controls.append(sel, search, docsLabel, gameLabel);
    root.append(el("h2", {}, "Feature models"), controls, el("div", { id: "mbody" }));
    sel.onchange = () => loadModel(sel.value);
    search.oninput = docs.onchange = game.onchange = () => renderTree();
    window.__ui = { sel, search, docs, game };
    loadModel(sel.value);
  },
  glossary(root) {
    root.append(el("h2", {}, "Glossary"), el("p", { class: "note" }, "Columns of the CSV files written by Phase 4 (<code>data/analysis/</code>)."));
    root.append(el("div", { class: "tablewrap text" }, tableHtml(["file", "column", "meaning"], D.dictionary.map(r => [r.file, r.column, r.description]))));
  },
};
D.questions.forEach(q => { views[q.id.toLowerCase()] = questionView(q); });

/* ---------- feature model explorer ---------- */
let current = null;
function loadModel(stem) {
  if (window.__ui) window.__ui.sel.value = stem;
  loadData("trees", "TREES", stem, tree => { current = tree; renderTree(); },
    () => { $("#mbody").innerHTML = "<p class='note'>Tree not found (was the site built with --no-trees?)</p>"; });
}
function renderTree() {
  if (!current) return;
  const { search, docs, game } = window.__ui, q = search.value.toLowerCase(), body = $("#mbody");
  const row = EXP.find(r => stemOf(r) === current.stem);
  let n = 0;
  const count = t => { n++; (t.c || []).forEach(count); };
  count(current.tree);
  const match = t => !q || t.n.toLowerCase().includes(q) || (t.c || []).some(match);
  const li = t => {
    if (!match(t) || (game.checked && t.gp === false)) return "";
    const kids = (t.c || []).map(li).join(""), open = q || t.g === "root" ? " open" : "";
    const name = q ? esc(t.n).replace(new RegExp(q.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"), "ig"), m => `<mark>${m}</mark>`) : esc(t.n);
    const meta = [t.i ? "Integer" : "", t.r ? "rule " + t.r : "", t.v !== undefined ? "value " + t.v : "", t.cr ? "regular range " + t.cr : "", t.oc ? "observed cardinality " + t.oc : ""].filter(Boolean).join(", ");
    return `<li>${kids ? `<details${open}><summary>` : ""}<span class="${t.a ? "abs" : ""}">${name}</span> <span class="g">${t.g}</span> <span class="meta">${esc(meta)}</span>${kids ? `</summary><ul>${kids}</ul></details>` : ""}${docs.checked && t.d ? `<div class="doc">${esc(t.d)}</div>` : ""}</li>`;
  };
  const facts = row ? `<p class="note">${row.cards_in_expansion} cards, ${row.distinct_configurations_observed} different configurations. The model allows ${bigText(row.model_space_sci)} configurations.${row.cards_accepted_by_model_pct === "" ? "" : ` Z3 accepts ${row.cards_accepted_by_model_pct}% of the cards checked.`}</p>` : "";
  body.innerHTML = `<h3>${current.stem}: ${fmt(n)} features, ${current.constraints.length} cross-tree constraints</h3>${facts}<div class="tree"><ul>${li(current.tree)}</ul></div><h3>Cross-tree constraints</h3><pre>${esc(current.constraints.join("\n"))}</pre>`;
  const parts = row ? D.topLevel.filter(r => r.expansion_order === row.expansion_order) : [];
  if (parts.length) CHARTS.top_level_space(body, parts.map(r => [r.variation_point, num(r.model_space_log10)]).filter(p => p[1] > 0).sort((a, b) => b[1] - a[1]), `${row.expansion_name}: modeled space of each characteristic`);
}

/* ---------- navigation: #rq1 ... #rq5 can be linked ---------- */
function show(name) {
  if (!views[name]) name = "overview";
  document.querySelectorAll("nav a").forEach(a => a.classList.toggle("on", a.hash === "#" + name));
  document.querySelectorAll("main > section").forEach(s => {
    s.hidden = s.id !== "view-" + name;
    if (!s.hidden && !s.dataset.ready) { s.dataset.ready = 1; views[name](s); }
  });
}
$("#questions").innerHTML = D.questions.map(q => `<a href="#${q.id.toLowerCase()}">${q.id} ${q.title}</a>`).join("");
Object.keys(views).forEach(name => $("main").append(el("section", { id: "view-" + name, hidden: "" })));
addEventListener("hashchange", () => { show(location.hash.slice(1)); scrollTo(0, 0); });
show(location.hash.slice(1));
