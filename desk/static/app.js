// channel-weekly-desk dashboard. Plain JavaScript, no build step; charts by vendored Apache ECharts.
"use strict";

// Categorical colours in a fixed order, one per channel (colour follows the channel, never its rank).
const CHANNEL_COLORS = {
  google_paid_search: "#257de0", google_shopping: "#f47230", google_pmax: "#00b894",
  google_display: "#f2a600", google_video: "#ee7fac", meta_facebook: "#008a17",
  meta_instagram: "#6a4ce2", meta_other: "#ec4647", tiktok: "#8a8a8a",
};
const BUDGET_GRAY = "#c9c9c4";
const TEXT2 = "#666666";

const state = { account: "", channel: "", week: "", method: "straight_line", band: "fixed", compare: "previous_week", campaigns: [], defs: null, data: null, currency: "" };
const $ = (id) => document.getElementById(id);
const charts = {};

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}
const num = (x, d = 0) => (x == null ? "" : Number(x).toLocaleString("en-US", { minimumFractionDigits: d, maximumFractionDigits: d }));
const money = (x) => (x == null ? "" : `${num(x, 2)} ${state.currency}`);
const pct = (x, d = 2) => (x == null ? "" : `${(x * 100).toFixed(d)}%`);

async function api(path, opts) {
  const r = await fetch(path, opts);
  const body = r.headers.get("content-type")?.includes("json") ? await r.json() : await r.text();
  if (!r.ok) throw new Error(body.error || r.statusText);
  return body;
}

function chart(id) {
  if (!charts[id]) charts[id] = echarts.init($(id), null, { renderer: "svg" });
  return charts[id];
}
window.addEventListener("resize", () => Object.values(charts).forEach((c) => c.resize()));

// The table under a chart: one row per category, one column per series, same numbers as the chart.
// The table under a chart. With `pick`, each row label is a button doing what clicking the chart does,
// so the filter works from the keyboard too.
// Header row; scope="col" lets a screen reader announce the column name with each cell.
function headRow(heads, cls = "text") {
  return `<tr>${heads.map((h) => `<th scope="col" class="${cls}">${esc(h)}</th>`).join("")}</tr>`;
}

function chartTable(id, firstHead, labels, cols, pick) {
  const label = (l) => (pick ? `<button type="button" class="link pick" title="Filter to ${esc(l)}">${esc(l)}</button>` : esc(l));
  const table = $(`${id}-table`);
  table.innerHTML = headRow([firstHead, ...cols.map((c) => c.head)], "") +
    labels.map((l, i) => `<tr><th scope="row" class="text">${label(l)}</th>${cols.map((c) => `<td>${esc(c.values[i] ?? c.missing ?? "")}</td>`).join("")}</tr>`).join("");
  if (pick) table.querySelectorAll("button.pick").forEach((b, i) => (b.onclick = () => pick(labels[i])));
}

const AXIS = {
  axisLine: { lineStyle: { color: "#d0d0cc" } },
  axisLabel: { color: TEXT2 },
  splitLine: { lineStyle: { color: "#ecece8" } },
};

// Weekly x axis: two years of ISO week names do not fit, so a week is labelled only when it is the
// first week starting in a new month (every third month past a year of weeks), as "Mar", with the
// year on January ("Jan 2023").
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

function isoWeekMonday(week) {
  const [year, w] = week.split("-W").map(Number);
  const jan4 = new Date(Date.UTC(year, 0, 4));  // 4 January is always in week 1
  return new Date(jan4.getTime() + ((w - 1) * 7 - ((jan4.getUTCDay() + 6) % 7)) * 86400000);
}

function weekAxis(weeks) {
  const step = weeks.length > 53 ? 3 : 1;
  const label = weeks.map((w, i) => {
    const m = isoWeekMonday(w), prev = i ? isoWeekMonday(weeks[i - 1]) : null;
    if ((prev && prev.getUTCMonth() === m.getUTCMonth()) || m.getUTCMonth() % step) return "";
    return m.getUTCMonth() === 0 ? `${MONTHS[0]} ${m.getUTCFullYear()}` : MONTHS[m.getUTCMonth()];
  });
  const first = label.findIndex((l) => l);  // no January in view: give the first label its year
  if (first >= 0 && !label.some((l) => l.startsWith("Jan"))) label[first] += ` ${isoWeekMonday(weeks[first]).getUTCFullYear()}`;
  return { type: "category", data: weeks, ...AXIS,
    axisTick: { alignWithLabel: true, interval: (i) => label[i] !== "" },
    axisLabel: { color: TEXT2, interval: (i) => label[i] !== "", formatter: (_, i) => label[i] } };
}

// ------------------------------------------------------------------ setup
// The filters live in the address bar, so a view can be bookmarked or sent as a link.
const URL_KEYS = ["account", "channel", "week", "method", "band", "compare"];

function readUrl(accounts) {
  const p = new URLSearchParams(location.search);
  const allowed = { account: accounts.map((a) => a.key), channel: state.defs.channels, method: state.defs.pacing_methods,
    band: state.defs.band_rules, compare: state.defs.comparisons };
  const ignored = [];
  for (const k of URL_KEYS) {
    const v = p.get(k);
    if (!v) continue;
    if (k === "week" ? /^\d{4}-W\d{2}$/.test(v) : allowed[k].includes(v)) state[k] = v;
    else ignored.push(`${k}=${v}`);
  }
  return ignored;
}

function writeUrl() {
  const p = new URLSearchParams();
  for (const k of URL_KEYS) if (state[k]) p.set(k, state[k]);
  history.replaceState(null, "", `?${p}`);
}

async function init() {
  state.defs = await api("/api/definitions");
  const accounts = await api("/api/accounts");
  $("account").innerHTML = accounts.map((a) => `<option value="${esc(a.key)}">${esc(a.label)}</option>`).join("");
  state.account = accounts.find((a) => a.key === "brand-ac9965a4")?.key || accounts[0].key;
  const ignored = readUrl(accounts);
  for (const k of ["account", "method", "band", "compare"]) $(k).value = state[k];
  const chOpts = state.defs.channels.map((c) => `<option value="${c}">${c}</option>`).join("");
  $("channel").innerHTML += chOpts;
  $("campaign-channel").innerHTML = chOpts;
  $("import-channel").innerHTML += chOpts;
  $("import-date-format").innerHTML = state.defs.date_formats.map((f) => `<option>${f}</option>`).join("");

  $("account").onchange = () => { state.account = $("account").value; state.channel = ""; state.week = ""; refresh(); };
  $("channel").onchange = () => { state.channel = $("channel").value; refresh(); };
  $("week").onchange = () => { state.week = $("week").value; refresh(); };
  $("method").onchange = () => { state.method = $("method").value; refresh(); };
  $("band").onchange = () => { state.band = $("band").value; refresh(); };
  $("compare").onchange = () => { state.compare = $("compare").value; refresh(); };
  $("campaign-form").onsubmit = addCampaign;
  $("edit-form").onsubmit = saveEdit;
  $("edit-campaign").onchange = () => fillEdit(Number($("edit-campaign").value));
  $("import-form").onsubmit = (ev) => { ev.preventDefault(); importFile(false); };
  $("import-preview").onclick = () => importFile(true);
  $("utm-form").onsubmit = buildUtm;
  $("utm-check").onsubmit = checkUtm;
  await refresh();
  if (ignored.length) $("status").innerHTML = `<span class="error">Link settings not recognised and ignored: ${esc(ignored.join(", "))}.</span>`;
}

async function refresh() {
  $("status").textContent = "loading...";
  const acc = new URLSearchParams({ account: state.account, method: state.method, band: state.band });
  const q = new URLSearchParams(acc);
  if (state.channel) q.set("channel", state.channel);
  if (state.week) q.set("week", state.week);
  const rq = new URLSearchParams(acc);
  rq.set("compare", state.compare);
  if (state.week) rq.set("week", state.week);
  try {
    const [data, campaigns, report, methods, imports] = await Promise.all([
      api(`/api/dashboard?${q}`),
      api(`/api/campaigns?${acc}`),
      api(`/api/report?${rq}`),
      api(`/api/pacing-methods?account=${encodeURIComponent(state.account)}`),
      api("/api/imports"),
    ]);
    state.data = data;
    state.currency = data.account.currency;
    $("week").innerHTML = `<option value="">All weeks</option>` +
      data.weeks.map((w) => `<option ${w === state.week ? "selected" : ""}>${w}</option>`).join("");
    $("channel").value = state.channel;
    renderTiles(data);
    renderBudget(data);
    renderWeeklyBudget(data);
    renderLines("chart-ctr", data, "ctr", (v) => pct(v), (v) => `${(v * 100).toFixed(1)}%`);
    renderLines("chart-cpm", data, "cpm", (v) => money(v), (v) => num(v, 0));
    renderFunnel(data);
    renderRoas(data);
    renderChannelTable(data);
    renderCampaigns(campaigns);
    renderReport(report);
    renderMethods(methods);
    renderImports(imports);
    $("status").textContent = "";
    writeUrl();
  } catch (e) {
    if (state.week) {  // e.g. a linked week this account has no data for: show all weeks and say why
      state.week = "";
      await refresh();
    }
    $("status").innerHTML = `<span class="error">${esc(e.message)}</span>`;
  }
}

// ------------------------------------------------------------------ tiles
function renderTiles(d) {
  const b = d.blended_total;
  const scope = state.week || "all weeks";
  const tile = (label, value, note) =>
    `<div class="tile"><div class="label">${esc(label)}</div><div class="value">${esc(value)}</div><div class="note">${esc(note)}</div></div>`;
  const orReason = (v, r, f) => (v == null ? "not computable" : f(v));
  $("tiles").innerHTML = [
    tile("Paid spend", money(b.spend), scope),
    tile("Paid clicks", num(b.clicks), `CTR ${pct(b.impressions ? b.clicks / b.impressions : null)}`),
    tile("Purchases (business-wide)", num(b.purchases), "all purchases, any source"),
    tile("Blended CPA", orReason(b.blended_cpa, b.blended_cpa_reason, money), "all paid spend / all purchases"),
    tile("Blended ROAS", orReason(b.blended_roas, b.blended_roas_reason, (v) => v.toFixed(2)), "all revenue / all paid spend"),
    tile("Channel CPA / ROAS", `${d.withheld.cpa.share_pct}% withheld`,
      Object.keys(d.withheld.cpa.reasons)[0] ? "purchases are not split by channel" : ""),
  ].join("");
}

// ------------------------------------------------------------------ charts
function renderBudget(d) {
  const rows = d.channel_budget.filter((r) => !state.channel || r.channel === state.channel);
  const names = rows.map((r) => r.channel);
  chart("chart-budget").setOption({
    animation: false,
    color: [BUDGET_GRAY, "#257de0"],
    legend: { top: 0, textStyle: { color: TEXT2 } },
    tooltip: { trigger: "axis", axisPointer: { type: "shadow" },
      formatter: (p) => { const r = rows[p[0].dataIndex];
        return `<b>${esc(r.channel)}</b><br>Budget to date ${money(r.expected_to_date)}<br>Spend ${money(r.spend)}<br>` +
          `Pace ${r.pace_pct == null ? "n/a" : r.pace_pct + "%"}<br>Total budget ${money(r.budget)} (${r.campaigns} campaigns)`; } },
    grid: { left: 130, right: 30, top: 30, bottom: 25 },
    xAxis: { type: "value", ...AXIS, axisLabel: { color: TEXT2, formatter: (v) => num(v) } },
    yAxis: { type: "category", data: names, ...AXIS, inverse: true },
    series: [
      { name: "Budget to date (illustrative)", type: "bar", data: rows.map((r) => r.expected_to_date), barGap: "10%", itemStyle: { borderRadius: [0, 4, 4, 0] } },
      { name: "Spend", type: "bar", data: rows.map((r) => r.spend), itemStyle: { borderRadius: [0, 4, 4, 0] } },
    ],
  }, true);
  chartTable("chart-budget", "Channel", names, [
    { head: "Budget to date (illustrative)", values: rows.map((r) => money(r.expected_to_date)) },
    { head: "Spend", values: rows.map((r) => money(r.spend)) },
    { head: "Pace", values: rows.map((r) => (r.pace_pct == null ? null : `${r.pace_pct}%`)), missing: "no budget to date" },
    { head: "Flag", values: rows.map((r) => r.flag) }], pickChannel);
  chart("chart-budget").off("click");
  chart("chart-budget").on("click", (p) => pickChannel(names[p.dataIndex]));
  const flagged = (flag) => rows.filter((r) => r.flag === flag)
    .map((r) => `${r.channel} (${r.pace_pct}%, band +-${r.band_pct}%)`);
  const [over, under, overBudget] = [flagged("ahead of plan"), flagged("behind plan"), flagged("over budget")];
  $("explain-budget").textContent = (rows.length ? "Live (active or paused) campaigns only; completed months " +
    "would pull every channel towards 100%. " + SPREAD_TEXT[state.method] +
    `Pace = spend / budget to date; on pace within the ${state.band === "fixed" ? "fixed" : "tapered"} band. ` +
    (over.length ? `Ahead of plan: ${over.join(", ")}. ` : "") +
    (under.length ? `Behind plan: ${under.join(", ")}. ` : "") +
    (overBudget.length ? `Over the whole budget: ${overBudget.join(", ")}. ` : "") +
    "Missing data days count as no spend, so check the campaign table flags. Click a bar, or a channel in the " +
    "table below, to filter by channel."
    : "No live campaigns on this account, so there is no budget to date to compare with.");
}

const SPREAD_TEXT = {
  straight_line: "Budget to date = each campaign's budget x days elapsed / days in the campaign (straight line). ",
  weekday: "Budget to date = each campaign's budget x weight of the days elapsed / weight of all campaign days, " +
    "where a weekday's weight is its share of the channel's spend in the 8 weeks before the campaign (x 7). ",
  last_year: "Budget to date = each campaign's budget x the channel's spend on the same days 52 weeks earlier " +
    "(53 when that lines up Black Friday) / its spend over the whole campaign period then, so the budget follows last year's shape (straight line where a year " +
    "earlier has no data). ",
  seasonal: "Budget to date follows the channel's spend on the same days last year for campaigns with any day in " +
    "November or December, and the straight line (budget x days elapsed / days in the campaign) for all others. ",
};

function renderWeeklyBudget(d) {
  const byWeek = {};
  for (const r of d.weekly_budget) {
    const w = (byWeek[r.week] ||= { spend: 0, budget: 0, partial: false, notes: [], dataDays: 0 });
    w.spend += r.spend; w.budget += r.budget; w.partial ||= r.partial; w.dataDays += r.data_days;
    if (r.notes) w.notes.push(`${r.channel}: ${r.notes}`);
  }
  const weeks = Object.keys(byWeek).sort();
  chart("chart-weekly-budget").setOption({
    animation: false,
    color: [BUDGET_GRAY, "#257de0"],
    legend: { top: 0, textStyle: { color: TEXT2 } },
    tooltip: { trigger: "axis", formatter: (p) => { const w = byWeek[weeks[p[0].dataIndex]];
      return `<b>${weeks[p[0].dataIndex]}</b><br>Budget ${money(w.budget)}<br>Spend ${money(w.spend)}` +
        (w.notes.length ? `<br><i>${w.notes.slice(0, 4).map(esc).join("<br>")}</i>` : ""); } },
    grid: { left: 70, right: 20, top: 30, bottom: 30 },
    xAxis: weekAxis(weeks),
    yAxis: { type: "value", ...AXIS, axisLabel: { color: TEXT2, formatter: (v) => num(v) } },
    series: [
      { name: "Weekly budget (illustrative)", type: "bar", data: weeks.map((w) => +byWeek[w].budget.toFixed(2)), itemStyle: { borderRadius: [4, 4, 0, 0] } },
      { name: "Spend", type: "line", data: weeks.map((w) => ({ value: byWeek[w].dataDays ? +byWeek[w].spend.toFixed(2) : null, // no data is not 0 spend
          symbol: byWeek[w].partial ? "emptyCircle" : "circle" })), symbolSize: 8, lineStyle: { width: 2 } },
    ],
  }, true);
  chartTable("chart-weekly-budget", "Week", weeks, [
    { head: "Weekly budget (illustrative)", values: weeks.map((w) => money(byWeek[w].budget)) },
    { head: "Spend", values: weeks.map((w) => (byWeek[w].dataDays ? money(byWeek[w].spend) : null)), missing: "no data" },
    { head: "Notes", values: weeks.map((w) => byWeek[w].notes.join("; ")) }], (w) => pickWeek(d, w));
  $("explain-weekly-budget").textContent = `Weekly budget = the part of each campaign's budget expected in that week. ` +
    SPREAD_TEXT[state.method] + "Hollow points are partial weeks (missing data days or a campaign covering part of the week). Click a week, " +
    "or a week in the table below, to filter.";
  chart("chart-weekly-budget").off("click");
  chart("chart-weekly-budget").on("click", (p) => pickWeek(d, weeks[p.dataIndex]));
}

function pickChannel(channel) {
  state.channel = channel;
  refresh();
}

function pickWeek(d, week) {
  if (!d.weeks.includes(week)) return;  // a planned week with no data yet
  state.week = week;
  refresh();
}

function renderLines(id, d, metric, fmtTip, fmtAxis) {
  const channels = [...new Set(d.channel_week.map((r) => r.channel))];
  const weeks = d.weeks;
  const series = channels.map((ch) => {
    const byWeek = Object.fromEntries(d.channel_week.filter((r) => r.channel === ch).map((r) => [r.week, r[metric]]));
    return { name: ch, type: "line", data: weeks.map((w) => byWeek[w] ?? null), showSymbol: false,
      lineStyle: { width: 2 }, itemStyle: { color: CHANNEL_COLORS[ch] },
      markLine: state.week ? { silent: true, symbol: "none", lineStyle: { color: "#999", type: "dashed" }, data: [{ xAxis: state.week }] } : undefined };
  });
  chart(id).setOption({
    animation: false,
    legend: { type: "scroll", top: 0, textStyle: { color: TEXT2 } },
    tooltip: { trigger: "axis", valueFormatter: (v) => (v == null ? "not computable" : fmtTip(v)) },
    grid: { left: 60, right: 20, top: 30, bottom: 30 },
    xAxis: weekAxis(weeks),
    yAxis: { type: "value", ...AXIS, axisLabel: { color: TEXT2, formatter: fmtAxis } },
    series,
  }, true);
  chartTable(id, "Week", weeks, series.map((s) => ({ head: s.name, values: s.data.map((v) => (v == null ? null : fmtTip(v))),
    missing: "not computable" })));
}

function renderFunnel(d) {
  const f = d.funnel;
  const stages = f.stages;
  chart("chart-funnel").setOption({
    animation: false,
    tooltip: { trigger: "item", formatter: (p) => { const s = stages[p.dataIndex];
      return `<b>${esc(s.stage)}</b><br>${num(s.value)}<br>` +
        (s.rate_from_previous != null ? `${pct(s.rate_from_previous)} of previous stage<br>` : "") + `level: ${s.level}`; } },
    grid: { left: 210, right: 150, top: 10, bottom: 20 },
    xAxis: { type: "log", ...AXIS, axisLabel: { color: TEXT2, formatter: (v) => Intl.NumberFormat("en-US", { notation: "compact" }).format(v) } },
    yAxis: { type: "category", inverse: true, data: stages.map((s) => s.stage), ...AXIS },
    series: [{ type: "bar", data: stages.map((s) => ({ value: s.value,
        itemStyle: { color: s.level === "business" ? "#6a4ce2" : "#257de0", borderRadius: [0, 4, 4, 0] } })),
      label: { show: true, position: "right", color: TEXT2,
        formatter: (p) => { const s = stages[p.dataIndex];
          return s.rate_from_previous != null ? `${num(s.value)} (${pct(s.rate_from_previous)})` : num(s.value); } } }],
  }, true);
  chartTable("chart-funnel", "Stage", stages.map((s) => s.stage), [
    { head: "Count", values: stages.map((s) => num(s.value)) },
    { head: "Share of previous stage", values: stages.map((s) => (s.rate_from_previous == null ? null : pct(s.rate_from_previous))) },
    { head: "Level", values: stages.map((s) => s.level) }]);
  $("explain-funnel").textContent = (f.withheld ? `Purchase stage withheld: ${f.withheld}. ` : "") +
    "Blue stages are per channel (platforms report them); purple stages are business-wide (paid clicks plus non-paid visits, and all purchases). " +
    "Percentages are the share carried from the stage before (purchases are a share of all visits). Log scale, because impressions are hundreds of times larger than purchases.";
}

function renderRoas(d) {
  const rows = d.blended_by_week;
  chart("chart-roas").setOption({
    animation: false,
    tooltip: { trigger: "axis", formatter: (p) => { const r = rows[p[0].dataIndex];
      return `<b>${r.week}</b><br>Blended ROAS ${r.blended_roas == null ? "not computable" : r.blended_roas.toFixed(2)}` +
        `<br>Revenue ${money(r.revenue)}<br>Paid spend ${money(r.spend)}<br>Blended CPA ${r.blended_cpa == null ? "n/a" : money(r.blended_cpa)}`; } },
    grid: { left: 50, right: 20, top: 20, bottom: 30 },
    xAxis: weekAxis(rows.map((r) => r.week)),
    yAxis: { type: "value", ...AXIS },
    series: [{ name: "Blended ROAS", type: "line", data: rows.map((r) => r.blended_roas), symbolSize: 6,
      lineStyle: { width: 2 }, itemStyle: { color: "#6a4ce2" } }],
  }, true);
  chartTable("chart-roas", "Week", rows.map((r) => r.week), [
    { head: "Paid spend", values: rows.map((r) => money(r.spend)) },
    { head: "Revenue", values: rows.map((r) => money(r.revenue)) },
    { head: "Blended ROAS", values: rows.map((r) => (r.blended_roas == null ? null : r.blended_roas.toFixed(2))), missing: "not computable" },
    { head: "Blended CPA", values: rows.map((r) => (r.blended_cpa == null ? null : money(r.blended_cpa))), missing: "not computable" }]);
}

// ------------------------------------------------------------------ tables
function metricCell(r, m, fmt) {
  return r[m] == null ? `<td class="withheld" title="${esc(r[m + "_reason"])}">not computable: ${esc(r[m + "_reason"])}</td>`
    : `<td>${fmt(r[m])}</td>`;
}

function renderChannelTable(d) {
  $("channel-period").textContent = state.week ? `(${state.week})` : "(all weeks)";
  const rows = d.channel_table.filter((r) => !state.channel || r.channel === state.channel);
  const head = ["Channel", "Spend", "Impressions", "Clicks", "CTR", "CPC", "CPM", "Conv. rate", "CPA", "ROAS"];
  let cpaShown = false;
  $("channel-table").innerHTML = headRow(head, "") + rows.map((r) => {
    // Repeat the long reason only once; later rows say "not computable" with the reason on hover.
    const reasonCell = (m) => {
      if (r[m] != null) return `<td>${m === "roas" ? r[m].toFixed(2) : m === "conversion_rate" ? pct(r[m]) : money(r[m])}</td>`;
      const text = cpaShown ? "not computable" : `not computable: ${r[m + "_reason"]}`;
      return `<td class="withheld" title="${esc(r[m + "_reason"])}">${esc(text)}</td>`;
    };
    const cells = `<td class="text"><span style="color:${CHANNEL_COLORS[r.channel]}">&#9632;</span> ${esc(r.channel)}</td>` +
      `<td>${money(r.spend)}</td><td>${num(r.impressions)}</td><td>${num(r.clicks)}</td>` +
      metricCell(r, "ctr", (v) => pct(v)) + metricCell(r, "cpc", money) + metricCell(r, "cpm", money) +
      reasonCell("conversion_rate") + reasonCell("cpa") + reasonCell("roas");
    cpaShown = true;
    return `<tr>${cells}</tr>`;
  }).join("");
}

function renderCampaigns(rows) {
  const head = ["Campaign", "Channel", "Owner", "Status", "Dates", "Budget", "Spend", "Budget to date", "Pace", "Flag", "Change status"];
  $("campaign-table").innerHTML = headRow(head) + rows
    .filter((r) => !state.channel || r.channel === state.channel)
    .map((r) => {
      const next = state.defs.transitions[r.status];
      const select = next.length ? `<select data-id="${r.campaign_id}" class="status-change" aria-label="Change status of ${esc(r.name)}"><option value="">move to...</option>` +
        next.map((s) => `<option>${s}</option>`).join("") + "</select>" : "";
      const cls = /over|ahead|behind|missing/.test(r.flag || "") ? "flag-bad" : "flag-good";
      const edit = state.defs.editable[r.status].length ? ` <button type="button" class="link edit" data-id="${r.campaign_id}" aria-label="Edit ${esc(r.name)}">edit</button>` : "";
      return `<tr><td class="text" title="${esc(r.note)}">${esc(r.name)}${edit}${r.note.includes("illustrative") ? " <span class=muted>(illustrative)</span>" : ""}</td>` +
        `<td class="text">${esc(r.channel)}</td><td class="text">${esc(r.owner)}</td><td class="text">${esc(r.status)}</td>` +
        `<td class="text">${r.start_date} to ${r.end_date}</td><td>${money(r.budget)}</td><td>${money(r.spend)}</td>` +
        `<td>${money(r.expected_to_date)}</td><td>${r.pace_pct == null ? "" : `${r.pace_pct}% <span class="muted">(band +-${r.band_pct}%)</span>`}</td>` +
        `<td class="text ${cls}">${esc(r.flag)}</td><td>${select}</td></tr>`;
    }).join("");
  document.querySelectorAll(".status-change").forEach((s) => (s.onchange = async () => {
    try {
      await api(`/api/campaigns/${s.dataset.id}/status`, { method: "POST", headers: { "content-type": "application/json" },
        body: JSON.stringify({ status: s.value, changed_by: $("edit-form").changed_by.value }) });
      $("campaign-msg").textContent = "Status changed.";
      refresh();
    } catch (e) { $("campaign-msg").innerHTML = `<span class="error">${esc(e.message)}</span>`; }
  }));
  state.campaigns = rows;
  $("edit-campaign").innerHTML = rows.filter((r) => state.defs.editable[r.status].length)
    .map((r) => `<option value="${r.campaign_id}">${esc(r.name)} (${esc(r.status)})</option>`).join("");
  document.querySelectorAll("button.edit").forEach((b) => (b.onclick = () => {
    $("edit-box").open = true;
    $("edit-campaign").value = b.dataset.id;
    fillEdit(Number(b.dataset.id));
    $("edit-box").scrollIntoView({ block: "nearest" });
  }));
  $("utm-campaign").innerHTML = rows.filter((r) => r.status !== "cancelled")
    .map((r) => `<option value="${esc(r.utm_campaign)}">${esc(r.name)}</option>`).join("");
}

function renderMethods(m) {
  const label = { straight_line: "Straight line", weekday: "Weekday-weighted", last_year: "Same days last year",
    seasonal: "Seasonal (last year in Nov-Dec)" };
  $("explain-methods").textContent =
    `Back-test on this account's completed campaigns: each budget is set to what the campaign really spent, so a ` +
    `perfect spread would never flag it. From day ${m.first_judged_day} on, a day counts as a false alarm when the pace ` +
    `falls outside +-${m.band_pct}% of the expected spend to date. Error = gap between expected and actual share of the ` +
    `total spent to date, in percentage points. Another method is recommended over the straight line only when it cuts ` +
    `false alarms by at least ${m.min_gain_pp} points; smaller gains are noise, and the straight line is easier to ` +
    `explain. A campaign without the history a method needs is spread by the straight line under that method too.`;
  const head = ["Channel", "Method", "Campaigns", "Days judged", "Mean error (pp)", "False-alarm days", "Recommended"];
  $("method-table").innerHTML = headRow(head) +
    (m.rows.length ? m.rows.map((r) => {
      const fb = r.fell_back_to_straight_line ? ` <span class="muted">(${r.fell_back_to_straight_line} fell back: no history)</span>` : "";
      return `<tr><td class="text">${esc(r.channel)}</td><td class="text">${label[r.method]}${fb}</td><td>${r.campaigns}</td>` +
        `<td>${r.days_judged}</td><td>${r.mean_error_pp ?? ""}</td><td>${r.false_alarm_days} (${r.false_alarm_pct ?? ""}%)</td>` +
        `<td class="text">${m.recommended[r.channel] === r.method ? "yes" : ""}</td></tr>`;
    }).join("") : `<tr><td class="text" colspan="7">No completed campaigns yet, so there is nothing to back-test.</td></tr>`);
  renderFlagRates(m, label);
}

function renderFlagRates(m, label) {
  const rows = m.flag_rates;
  const band = { fixed: "Fixed +-10%", tapered: "Tapered" };
  $("explain-flag-rates").textContent = rows.length ?
    "The same replay, all channels together, split by how far into the campaign the check is made. Pace compares " +
    "totals to date, so early on one uneven day moves it a lot. False alarms: share of days flagged although the " +
    `campaign ended on budget. Caught: share of days flagged in a replay where the campaign ended ${m.miss_pct}% over ` +
    "(or under) budget. A wider early band raises fewer false alarms and catches fewer real misses." : "";
  const head = ["Days into the campaign", "Spread", "Band", "Days judged", "False alarms", "Overspend caught", "Underspend caught"];
  $("flag-rates-table").innerHTML = rows.length ? headRow(head) +
    rows.map((r) => `<tr><td class="text">${r.days}</td><td class="text">${label[r.method]}</td>` +
      `<td class="text">${band[r.band_rule]}</td><td>${r.days_judged}</td><td>${r.false_alarm_pct}%</td>` +
      `<td>${r.overspend_caught_pct}%</td><td>${r.underspend_caught_pct}%</td></tr>`).join("") : "";
}

function renderReport(r) {
  $("report-week").textContent = `${r.week} (${r.week_start} to ${r.week_end}), compared with ${r.comparison_label}, ` +
    `budget spread: ${r.pacing_method}, pace band: ${r.band_rule}`;
  const q = new URLSearchParams({ account: state.account, week: r.week, method: state.method, band: state.band,
    compare: state.compare });
  $("dl-csv").href = `/api/report.csv?${q}`;
  $("dl-xlsx").href = `/api/report.xlsx?${q}`;
  $("dl-print").href = `/report/print?${q}`;
  $("report-lines").innerHTML = r.explanations.map((l) => `<li>${esc(l)}</li>`).join("");
}

// ------------------------------------------------------------------ forms
async function addCampaign(ev) {
  ev.preventDefault();
  const body = Object.fromEntries(new FormData(ev.target));
  body.account = state.account;
  body.budget = Number(body.budget);
  try {
    const c = await api("/api/campaigns", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body) });
    $("campaign-msg").textContent = `Added '${c.name}' as ${c.status} (utm_campaign=${c.utm_campaign}).`;
    ev.target.reset();
    refresh();
  } catch (e) { $("campaign-msg").innerHTML = `<span class="error">${esc(e.message)}</span>`; }
}

const EDIT_FIELDS = ["name", "budget", "start_date", "end_date", "owner", "utm_campaign", "note"];

async function fillEdit(id) {
  const c = state.campaigns.find((r) => r.campaign_id === id);
  if (!c) return;
  const f = $("edit-form");
  const allowed = state.defs.editable[c.status];
  for (const k of EDIT_FIELDS) { f[k].value = c[k] ?? ""; f[k].disabled = !allowed.includes(k); }
  $("edit-rule").textContent = `This campaign is ${c.status}; it can change: ${allowed.join(", ")}.` +
    (["active", "paused"].includes(c.status) ? " Its budget cannot go below what it has spent, and its end date cannot move before its last day with spend." : "");
  const log = await api(`/api/campaigns/${id}/changes`);
  $("change-log").innerHTML = log.length
    ? headRow(["When", "Who", "Field", "Old", "New", "Reason"]) +
      log.map((l) => `<tr>${[l.changed_at, l.changed_by, l.field, l.old_value, l.new_value, l.reason].map((v) => `<td class="text">${esc(v)}</td>`).join("")}</tr>`).join("")
    : `<tr><td class="text">No changes recorded for this campaign.</td></tr>`;
}

async function saveEdit(ev) {
  ev.preventDefault();
  const f = ev.target;
  const id = Number(f.campaign.value);
  const c = state.campaigns.find((r) => r.campaign_id === id);
  const changes = {};
  for (const k of EDIT_FIELDS) {
    if (f[k].disabled) continue;
    const v = k === "budget" ? Number(f[k].value) : f[k].value;
    if (v !== c[k]) changes[k] = v;
  }
  if (!Object.keys(changes).length) { $("campaign-msg").innerHTML = `<span class="error">Nothing was changed.</span>`; return; }
  try {
    await api(`/api/campaigns/${id}`, { method: "PATCH", headers: { "content-type": "application/json" },
      body: JSON.stringify({ changes, changed_by: f.changed_by.value, reason: f.reason.value }) });
    $("campaign-msg").textContent = `Saved: ${Object.keys(changes).join(", ")}.`;
    await refresh();
    $("edit-campaign").value = id;
    fillEdit(id);
  } catch (e) { $("campaign-msg").innerHTML = `<span class="error">${esc(e.message)}</span>`; }
}

async function importFile(preview) {
  const form = $("import-form");
  if (!form.file.files.length) { $("import-result").innerHTML = `<p class="error">Choose a CSV or .xlsx file first.</p>`; return; }
  const fd = new FormData(form);
  fd.set("account", state.account);
  fd.set("preview", preview ? "true" : "false");
  try {
    const r = await api("/api/import", { method: "POST", body: fd });
    const reasons = Object.entries(r.reasons).map(([k, v]) => `<tr><td class="text">${esc(k)}</td><td>${v}</td></tr>`).join("");
    const cols = r.preview.length ? Object.keys(r.preview[0]) : [];
    const sample = cols.length
      ? `<p>First ${r.preview.length} accepted row(s) as they ${preview ? "would be" : "were"} loaded:</p><div class="table-wrap"><table aria-label="First accepted rows">` +
        headRow(cols, "") +
        r.preview.map((row) => `<tr>${cols.map((c) => `<td>${esc(row[c] ?? "")}</td>`).join("")}</tr>`).join("") + "</table></div>"
      : "";
    $("import-result").innerHTML =
      `<p><b>${preview ? "Preview only: nothing was loaded." : `Loaded as import #${r.import_id}.`}</b></p>` +
      `<table aria-label="Import reconciliation">${headRow(["Rows read", "Accepted", "Rejected", "Duplicates"], "")}` +
      `<tr><td>${r.rows_read}</td><td>${r.accepted}</td><td>${r.rejected}</td><td>${r.duplicates}</td></tr></table>` +
      `<p>Money in file ${num(r.source_money, 2)} = ${preview ? "would load" : "loaded"} ${num(r.loaded_money, 2)} + rejected ${num(r.rejected_money, 2)}` +
      ` + duplicate ${num(r.duplicate_money, 2)}: <b>${r.reconciles ? "reconciles" : "does NOT reconcile"}</b>` +
      (r.unparsed_money ? ` (${r.unparsed_money} money cell(s) could not be read)` : "") + `.</p>` +
      (reasons ? `<table aria-label="Rejected rows by reason">${headRow(["Rejected because", "Rows"])}${reasons}</table>` : "") +
      (r.rejected && !preview ? `<p><a href="/api/imports/${r.import_id}/rejected.csv">Download rejected rows with reasons</a></p>` : "") +
      `<p class="muted">Columns used: ${esc(Object.entries(r.columns).map(([k, v]) => `${k} = "${v}"`).join(", "))}</p>` + sample;
    if (!preview) refresh();
  } catch (e) { $("import-result").innerHTML = `<p class="error">${esc(e.message)}</p>`; }
}

function renderImports(rows) {
  const head = ["#", "File", "Kind", "When", "Read", "Accepted", "Rejected", "Duplicates", "Loaded money", "Undo"];
  $("import-history").innerHTML = headRow(head) +
    rows.slice().reverse().map((r) =>
      `<tr><td>${r.id}</td><td class="text">${esc(r.filename)}</td><td class="text">${esc(r.kind)}</td>` +
      `<td class="text">${esc(r.created_at)}</td><td>${r.rows_read}</td><td>${r.accepted}</td><td>${r.rejected}` +
      (r.rejected ? ` <a href="/api/imports/${r.id}/rejected.csv">rows</a>` : "") + `</td><td>${r.duplicates}</td>` +
      `<td>${num(r.loaded_money, 2)}</td><td><button type="button" class="link undo" data-id="${r.id}" data-n="${r.accepted}" aria-label="Undo import ${r.id}, ${esc(r.filename)}">undo</button></td></tr>`).join("");
  document.querySelectorAll("button.undo").forEach((b) => (b.onclick = async () => {
    if (!confirm(`Remove the ${b.dataset.n} row(s) loaded by import #${b.dataset.id}?`)) return;
    try {
      const r = await api(`/api/imports/${b.dataset.id}`, { method: "DELETE" });
      $("import-result").innerHTML = `<p>Import #${b.dataset.id} undone: ${r.removed_rows} row(s) removed.</p>`;
      refresh();
    } catch (e) { $("import-result").innerHTML = `<p class="error">${esc(e.message)}</p>`; }
  }));
}

async function buildUtm(ev) {
  ev.preventDefault();
  const body = Object.fromEntries(new FormData(ev.target));
  body.account = state.account;
  if (!body.content) delete body.content;
  try {
    const r = await api("/api/utm/build", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body) });
    $("utm-result").innerHTML = r.url
      ? `<p class="url">${esc(r.url)}</p>${r.warnings.map((w) => `<p class="muted">${esc(w)}</p>`).join("")}`
      : `<ul class="error">${r.errors.map((e) => `<li>${esc(e)}</li>`).join("")}</ul>`;
  } catch (e) { $("utm-result").innerHTML = `<p class="error">${esc(e.message)}</p>`; }
}

async function checkUtm(ev) {
  ev.preventDefault();
  const url = new FormData(ev.target).get("url");
  try {
    const r = await api("/api/utm/check", { method: "POST", headers: { "content-type": "application/json" },
      body: JSON.stringify({ account: state.account, url }) });
    $("utm-check-result").innerHTML = r.errors.length
      ? `<ul class="error">${r.errors.map((e) => `<li>${esc(e)}</li>`).join("")}</ul>` : `<p>No naming-rule problems found.</p>`;
  } catch (e) { $("utm-check-result").innerHTML = `<p class="error">${esc(e.message)}</p>`; }
}

init();
