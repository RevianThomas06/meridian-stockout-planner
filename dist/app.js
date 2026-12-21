"use strict";
const data = window.PLANNER,
  $ = (id) => document.getElementById(id),
  fmt = (n) => Number(n).toLocaleString("en-IN", { maximumFractionDigits: 1 });
const base = "0:0:2",
  ranks = { Urgent: 0, Watch: 1, Stable: 2 };
const mLabel = {
  seasonal_naive: "Seasonal naive",
  adaptive: "Adaptive",
  selected: "Selected by SKU/store",
};
const controls = ["delay", "promo", "buffer", "store", "risk"];
const key = (r) => r.store_id + "/" + r.sku_id;
let selected = null,
  displayed = [];
const current = () =>
  ["delay", "promo", "buffer"].map((k) => $(k).value).join(":");
const esc = (s) =>
  String(s).replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
const showDay = (n) => (n === null ? "None in outlook" : "Day " + n);
$("date").textContent = data.as_of;
for (const store of new Set(data.rows.map((r) => r.store)))
  $("store").add(new Option(store, store));
function card(title, value, note) {
  return `<div class="card"><span>${title}</span><b>${value}</b><em>${note}</em></div>`;
}
function changed(r, s) {
  const a = r.scenarios[s],
    b = r.scenarios[base];
  return (
    a.order !== b.order ||
    a.risk !== b.risk ||
    a.first !== b.first ||
    a.short !== b.short
  );
}
$("changed").onchange = render;
function render() {
  const s = current();
  const storeRows = data.rows.filter(
    (r) => !$("store").value || r.store === $("store").value,
  );
  const touched = storeRows.filter((r) => changed(r, s)).length;
  const net = storeRows.reduce(
    (sum, r) => sum + r.scenarios[s].order - r.scenarios[base].order,
    0,
  );
  const newlyUrgent = storeRows.filter(
    (r) =>
      r.scenarios[s].risk === "Urgent" && r.scenarios[base].risk !== "Urgent",
  ).length;
  $("sensitivity").textContent =
    s === base
      ? "Baseline · No supplier delay, no promotion and two days of safety stock."
      : touched +
        " of " +
        storeRows.length +
        " positions changed  ·  " +
        (net > 0 ? "+" : "") +
        fmt(net) +
        " suggested units  ·  " +
        newlyUrgent +
        " newly urgent vs baseline";
  displayed = storeRows
    .filter((r) => !$("changed").checked || changed(r, s))
    .filter((r) => !$("risk").value || r.scenarios[s].risk === $("risk").value)
    .sort(
      (a, b) =>
        ranks[a.scenarios[s].risk] - ranks[b.scenarios[s].risk] ||
        b.scenarios[s].short - a.scenarios[s].short ||
        key(a).localeCompare(key(b)),
    );
  if (!displayed.some((r) => key(r) === selected))
    selected = displayed[0] ? key(displayed[0]) : null;
  const summaries = storeRows.map((r) => r.scenarios[s]);
  $("cards").innerHTML =
    card(
      "Urgent decisions",
      summaries.filter((a) => a.risk === "Urgent").length,
      "Short before a new order can arrive",
    ) +
    card(
      "Watch list",
      summaries.filter((a) => a.risk === "Watch").length,
      "Review or stress-case risk",
    ) +
    card(
      "Suggested units",
      fmt(summaries.reduce((n, a) => n + a.order, 0)),
      "Rounded to supplier pack sizes",
    ) +
    card("Portfolio coverage", storeRows.length, "SKU / store combinations");
  $("count").textContent =
    `${displayed.length} of ${storeRows.length} combinations · ranked by risk, then shortfall`;
  $("export").disabled = !displayed.length;
  $("rows").innerHTML =
    displayed
      .map((r) => {
        const a = r.scenarios[s];
        return `<tr class="${selected === key(r) ? "selected" : ""}"><td><button class="pick" data-item="${key(r)}" aria-pressed="${selected === key(r)}">${esc(r.sku)}<small>${esc(r.store)} · ${r.sku_id}</small></button></td><td><span class="pill ${a.risk}">${a.risk}</span></td><td>${fmt(a.short)}</td><td>${fmt(a.order)}</td></tr>`;
      })
      .join("") ||
    '<tr><td colspan="4">No items match. Check the risk and changes filters.</td></tr>';
  detail(
    displayed.find((r) => key(r) === selected),
    s,
  );
}
function chart(r, s) {
  const promotion = Number(s.split(":")[1]) / 100;
  const scale = (a) =>
    a.map((v, i) => v * (i >= 2 && i <= 6 ? 1 + promotion : 1));
  const mid = scale(r.mid),
    high = scale(r.high),
    low = scale(r.low);
  const max = Math.max(1, ...high),
    W = 472,
    H = 116;
  const x = (i) => 35 + i * 20.7,
    y = (v) => H - 19 - (v * 74) / max;
  const poly = (vals) => vals.map((v, i) => x(i) + "," + y(v)).join(" ");
  const band =
    poly(high) +
    " " +
    low
      .map((v, i) => x(i) + "," + y(v))
      .reverse()
      .join(" ");
  const grid = [0, 0.5, 1]
    .map(
      (f) =>
        `<path d="M35 ${y(f * max)}H451" stroke="#324441"/><text fill="#a6b9af" font-size="9" x="2" y="${y(f * max) + 3}">${fmt(f * max)}</text>`,
    )
    .join("");
  const dates = [0, 6, 13, 20]
    .map(
      (i) =>
        `<text fill="#a6b9af" font-size="9" x="${x(i)}" y="112" text-anchor="middle">D${i + 1}</text>`,
    )
    .join("");
  return `<div class="chart"><div class="chartTitle"><b>Projected daily demand</b><span>Units · shaded residual range</span></div><svg role="img" aria-label="21-day expected demand and development residual range" viewBox="0 0 ${W} ${H}">${grid}<polygon points="${band}" fill="#8bd189" opacity=".23"/><polyline points="${poly(mid)}" fill="none" stroke="#d9f396" stroke-width="2.4"/>${dates}</svg></div>`;
}
function detail(r, s) {
  if (!r) {
    $("detail").innerHTML = "<p>No item selected.</p>";
    return;
  }
  const a = r.scenarios[s],
    b = r.scenarios[base],
    delta = a.order - b.order;
  const action =
    a.risk === "Urgent"
      ? "Expedite or transfer stock"
      : a.risk === "Watch"
        ? "Review the risk and proposed order"
        : "Continue standard replenishment";
  const explanation =
    a.risk === "Urgent"
      ? `Projected shortfall starts on day ${a.first}; a new order can arrive on day ${a.lead + 1} at the earliest.`
      : a.risk === "Watch"
        ? `Expected shortfall: ${showDay(a.first)}. Higher-demand case: ${showDay(a.stress)}.`
        : `Neither a central shortfall within the review window nor an early high-demand shortfall was flagged.`;
  $("detail").innerHTML =
    `<div class="sectionHead"><div><div class="eyebrow">03 / EXPLAIN</div><h2>${esc(r.sku)}</h2><p>${esc(r.store)} · ${esc(r.supplier)} · pack of ${r.pack}</p></div><span class="pill ${a.risk}">${a.risk}</span></div>
    <div class="stats"><div><small>On hand</small><b>${r.on_hand} u</b></div><div><small>Confirmed inbound</small><b>${r.inbound ? r.inbound + " u · D" + r.eta_days : "None"}</b></div><div><small>New order lead</small><b>${a.lead} days</b></div></div>
    ${chart(r, s)}
    <div class="explain"><strong>${action}</strong><p>${explanation} Suggested: <b>${a.order} units</b> (target ${fmt(a.target)} − position ${fmt(a.position)}, rounded up to packs).</p></div>
    <div class="explain"><strong>Baseline vs scenario</strong><p>${b.risk} → ${a.risk} · Order: ${b.order} → ${a.order} u (${delta > 0 ? "+" : ""}${delta}) · Shortfall: ${fmt(b.short)} → ${fmt(a.short)} u over 21 days before any new order.</p></div>
    <p class="detailsNote">${mLabel[r.model]}${r.sparse ? " · sparse series" : ""} · ${r.missing} missing days · ${r.censored} capped sales days. Simulated losses are unmet demand, not backorders.</p>`;
}
const pct = (n) => (n === null ? "n/a" : n + "%");
const sign = (n) => (n === null ? "n/a" : (n > 0 ? "+" : "") + n + "%");
const quality = data.rows.reduce(
  (s, r) => [s[0] + r.missing, s[1] + r.censored],
  [0, 0],
);
$("validation").innerHTML =
  `<div class="validationGrid"><section class="surface validationCard">
<div class="eyebrow">MODEL VALIDATION / LATER HOLDOUT</div><h2>Seasonal baseline vs. adaptive model</h2>
<div class="tablewrap"><table><thead><tr><th>Model</th><th>MAE</th><th>WAPE</th><th>Bias</th><th>Days scored</th></tr></thead><tbody>${Object.entries(
    data.metrics,
  )
    .map(
      ([k, v]) =>
        `<tr><td>${mLabel[k]}</td><td>${v.mae}</td><td class="vKey">${pct(v.wape)}</td><td>${sign(v.bias)}</td><td>${v.n}</td></tr>`,
    )
    .join("")}</tbody></table></div>
<p class="digest">Negative bias means underforecasting. WAPE divides total absolute error by total units sold on scored days. These are synthetic results, not expected business performance.</p></section>
<section class="surface validationCard"><div class="eyebrow">DATA QUALITY / LEAKAGE CONTROLS</div><h2>What was (and wasn’t) scored</h2><p>${data.history_days} days per SKU/store · ${quality[0]} missing · ${quality[1]} capped. Capped days were excluded from training and scoring; their sales are a lower bound for demand.</p><p class="digest">Development: ${data.dev_origins.join(", ")}. Later holdout: ${data.test_origins.join(", ")}. Each origin predicts 14 days using only earlier outcomes.</p><p class="digest">The selected model’s empirical residual range covered ${data.coverage.in}/${data.coverage.scored} uncensored holdout days. It’s a diagnostic range, not a probability of stockout.</p></section>
<section class="surface validationCard vFull"><div class="eyebrow">SEGMENT DIAGNOSTICS / ALL ASSORTMENTS</div><h2>Forecast performance by SKU and store</h2><div class="tablewrap"><table><thead><tr><th>Item</th><th>Store</th><th>Selected model</th><th>Baseline WAPE</th><th>Adaptive WAPE</th><th>Selected bias</th><th>Scored</th></tr></thead><tbody>${data.rows.map((r) => `<tr><td>${esc(r.sku)}${r.sparse ? " · sparse" : ""}</td><td>${esc(r.store)}</td><td>${mLabel[r.model]}</td><td>${pct(r.holdout.seasonal_naive.wape)}</td><td>${pct(r.holdout.adaptive.wape)}</td><td>${sign(r.holdout[r.model].bias)}</td><td>${r.holdout[r.model].n}</td></tr>`).join("")}</tbody></table></div></section></div>`;
for (const id of controls) $(id).addEventListener("change", render);
$("rows").addEventListener("click", (event) => {
  const b = event.target.closest("[data-item]");
  if (b) {
    selected = b.dataset.item;
    render();
    $("rows")
      .querySelector('[data-item="' + selected + '"]')
      .focus({ preventScroll: true });
    if (matchMedia("(max-width: 900px)").matches)
      $("detail").scrollIntoView({ block: "start" });
  }
});
$("reset").addEventListener("click", () => {
  $("delay").value = "0";
  $("promo").value = "0";
  $("buffer").value = "2";
  $("changed").checked = false;
  render();
});
function tab(validation) {
  $("planning").hidden = validation;
  $("validation").hidden = !validation;
  $("planTab").setAttribute("aria-pressed", !validation);
  $("modelTab").setAttribute("aria-pressed", validation);
}
$("planTab").onclick = () => tab(false);
$("modelTab").onclick = () => tab(true);
$("export").onclick = () => {
  const s = current(),
    csv = [
      [
        "sku",
        "store",
        "scenario_delay_days",
        "scenario_promo_lift_pct",
        "safety_stock_days",
        "risk",
        "order_units",
        "shortfall_units_21d",
        "first_shortfall_day",
        "baseline_order",
        "order_delta",
        "baseline_risk",
      ],
    ];
  for (const r of displayed) {
    const a = r.scenarios[s];
    csv.push([
      r.sku,
      r.store,
      ...s.split(":"),
      a.risk,
      a.order,
      a.short,
      a.first ?? "",
      r.scenarios[base].order,
      a.order - r.scenarios[base].order,
      r.scenarios[base].risk,
    ]);
  }
  const line = (vals) =>
    vals.map((v) => '"' + String(v).replaceAll('"', '""') + '"').join(",");
  const a = document.createElement("a");
  const url = URL.createObjectURL(
    new Blob([csv.map(line).join("\r\n") + "\r\n"], { type: "text/csv" }),
  );
  a.href = url;
  a.download = "meridian-reorder-scenario.csv";
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 500);
};
render();
