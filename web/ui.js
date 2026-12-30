const el = (id) => document.getElementById(id);
const examples = [
  "Monthly revenue",
  "Top 5 products by revenue",
  "Orders by region",
  "Units sold by category",
];
let sources,
  result,
  historyList = [],
  activeChart = false,
  busy = false,
  ticket = 0;
function button(text, fn) {
  let b = document.createElement("button");
  b.textContent = text;
  b.onclick = fn;
  return b;
}
function status(msg, error = false) {
  el("status").textContent = msg;
  el("status").className = error ? "error" : "";
}
async function request(url, payload) {
  const response = await fetch(
    "/api/" + url,
    payload
      ? {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        }
      : {},
  );
  const data = await response.json();
  if (!response.ok)
    throw Error(
      typeof data.detail === "string" ? data.detail : "Check your input.",
    );
  return data;
}
function clearResults() {
  el("results").hidden = true;
  result = null;
}
function invalidate() {
  ticket++;
  clearResults();
  status("Ready to review");
}
function showHistory() {
  const node = el("history");
  node.replaceChildren();
  if (!historyList.length) node.textContent = "No queries in this session.";
  for (const h of historyList)
    node.append(
      button(h.sql.slice(0, 85), () => {
        el("source").value = h.source;
        changeSource();
        el("sql").value = h.sql;
        status("Restored SQL · Run to refresh");
      }),
    );
}
function changeSource() {
  invalidate();
  const name = el("source").value,
    demo = name === "Retail demo";
  el("engine").value = demo ? "" : "ollama";
  el("model").hidden = demo;
  el("engine").options[0].disabled = !demo;
  el("suggestions").hidden = !demo;
  el("schema").replaceChildren();
  for (const [table, fields] of Object.entries(sources[name])) {
    const block = document.createElement("details"),
      summary = document.createElement("summary");
    block.open = demo || Object.keys(sources[name]).length < 4;
    summary.textContent = table;
    block.append(summary);
    for (const c of fields) {
      const line = document.createElement("div"),
        type = document.createElement("small");
      line.className = "column";
      line.textContent = c.name;
      type.textContent = (c.pk ? "PK · " : "") + c.type;
      line.append(type);
      block.append(line);
    }
    el("schema").append(block);
  }
  el("question").value = demo ? "Show monthly revenue" : "";
  el("sql").value = "";
  status(
    demo
      ? "Offline mode supports retail metrics and groupings."
      : "Use local Ollama or type SQL in the editor.",
  );
}
async function perform(action) {
  if (busy) return;
  const id = ++ticket;
  const payload = {
    source: el("source").value,
    question: el("question").value,
    sql: el("sql").value,
    model: el("engine").value ? el("model").value.trim() : "",
    limit: Number(el("limit").value),
  };
  if (action === "generate" && el("engine").value && !payload.model)
    return status("Enter the local model name.", true);
  busy = true;
  const controls = [
    "generate",
    "run",
    "explain",
    "source",
    "engine",
    "question",
    "sql",
    "model",
  ];
  controls.forEach((k) => (el(k).disabled = true));
  clearResults();
  status(action === "generate" ? "Preparing SQL…" : "Reading database…");
  try {
    const data = await request(action, payload);
    if (id !== ticket) return;
    if (action === "generate") {
      el("sql").value = data.sql;
      status(
        (data.repaired ? "Corrected · " : "") +
          "SQL ready · Check filters and groupings before running",
      );
    } else {
      result = data;
      if (action === "run") {
        historyList.unshift({ source: payload.source, sql: payload.sql });
        historyList.length = Math.min(20, historyList.length);
        showHistory();
      }
      el("title").textContent = action === "run" ? "Results" : "Query plan";
      el("results").hidden = false;
      el("count").textContent =
        data.rows.length +
        " rows · " +
        data.ms +
        " ms" +
        (data.truncated ? " · Limited preview" : "");
      status(
        data.truncated ? "Export includes displayed rows only." : "Completed",
      );
      const nums = data.columns
        .map((_, i) => i)
        .filter((i) => data.rows.some((r) => typeof r[i] === "number"));
      for (const key of ["x", "y"]) {
        el(key).replaceChildren();
        data.columns.forEach((c, i) => {
          if (key === "x" || nums.includes(i)) el(key).add(new Option(c, i));
        });
      }
      el("y").value = nums.at(-1);
      el("kind").value = /month|date/i.test(data.columns[0]) ? "Line" : "Bar";
      el("chart").disabled = !nums.length || data.columns.length < 2;
      display(
        action === "run" &&
          !el("chart").disabled &&
          data.rows.length > 1 &&
          data.rows.length <= 40,
      );
    }
  } catch (e) {
    status(e.message, true);
  } finally {
    busy = false;
    controls.forEach((k) => (el(k).disabled = false));
  }
}
function display(chart) {
  activeChart = chart;
  el("grid").hidden = chart;
  el("plot").hidden = el("tools").hidden = !chart;
  for (const key of ["table", "chart"])
    el(key).classList.toggle("selected", chart === (key === "chart"));
  if (chart) return draw();
  const table = document.createElement("table"),
    head = table.createTHead().insertRow(),
    body = table.createTBody();
  function fill() {
    body.replaceChildren();
    for (const row of result.rows) {
      const tr = body.insertRow();
      for (const cell of row) tr.insertCell().textContent = cell ?? "NULL";
    }
  }
  result.columns.forEach((name, i) => {
    const th = document.createElement("th");
    th.textContent = name + " ↕";
    let dir = 1;
    th.onclick = () => {
      result.rows.sort(
        (a, b) =>
          dir *
          String(a[i]).localeCompare(String(b[i]), undefined, {
            numeric: true,
          }),
      );
      dir = -dir;
      fill();
    };
    head.append(th);
  });
  fill();
  el("grid").replaceChildren(table);
}
function draw() {
  if (!activeChart || !result) return;
  const canvas = document.createElement("canvas");
  el("plot").replaceChildren(canvas);
  const w = canvas.clientWidth,
    h = 245,
    scale = window.devicePixelRatio || 1;
  canvas.width = w * scale;
  canvas.height = h * scale;
  const ctx = canvas.getContext("2d");
  ctx.scale(scale, scale);
  const ix = +el("x").value,
    iy = +el("y").value;
  const valid = result.rows.filter((r) => typeof r[iy] === "number"),
    rows = valid.slice(0, 60);
  el("note").textContent =
    rows.length < result.rows.length
      ? "Showing " + rows.length + " numeric rows"
      : "";
  const vals = rows.map((r) => r[iy]),
    min = Math.min(0, ...vals),
    max = Math.max(0, ...vals),
    span = max - min || 1;
  const y = (v) => 206 - (184 * (v - min)) / span,
    step = (w - 80) / rows.length,
    x = (i) => 60 + step * (i + 0.5);
  const fmt = new Intl.NumberFormat("en", {
    notation: "compact",
    maximumFractionDigits: 1,
  });
  ctx.font = "12px system-ui";
  ctx.textAlign = "right";
  ctx.fillStyle = "#72758d";
  for (let i = 0; i <= 4; i++) {
    const v = min + (i * span) / 4;
    ctx.fillText(fmt.format(v), 52, y(v) + 4);
    ctx.fillStyle = "#ececf4";
    ctx.fillRect(60, y(v), w - 70, 1);
    ctx.fillStyle = "#72758d";
  }
  ctx.textAlign = "center";
  const line = el("kind").value === "Line";
  if (line) {
    ctx.beginPath();
    vals.forEach((v, i) => ctx.lineTo(x(i), y(v)));
    ctx.strokeStyle = "#6c4dec";
    ctx.lineWidth = 3;
    ctx.stroke();
    ctx.lineTo(x(vals.length - 1), y(0));
    ctx.lineTo(x(0), y(0));
    ctx.closePath();
    const gradient = ctx.createLinearGradient(0, 10, 0, 206);
    gradient.addColorStop(0, "#8360ff55");
    gradient.addColorStop(1, "#8360ff04");
    ctx.fillStyle = gradient;
    ctx.fill();
  }
  rows.forEach((r, i) => {
    ctx.fillStyle = "#7050ee";
    if (line) {
      ctx.beginPath();
      ctx.arc(x(i), y(vals[i]), 4, 0, Math.PI * 2);
      ctx.fill();
    } else
      ctx.fillRect(
        x(i) - step * 0.32,
        y(vals[i]),
        step * 0.64,
        y(0) - y(vals[i]),
      );
    if (i % Math.max(1, Math.ceil(75 / step)) === 0) {
      ctx.fillStyle = "#65657b";
      ctx.fillText(
        String(r[ix]).slice(0, 16),
        Math.min(x(i), w - 38),
        230,
        Math.min(115, Math.max(step - 4, 68)),
      );
    }
  });
  canvas.onmousemove = (e) => {
    let r = rows[Math.floor((e.offsetX - 60) / step)];
    canvas.title = r ? r[ix] + " · " + r[iy] : "";
  };
}
function download(csv) {
  const cell = (v) =>
    '"' +
    String(v ?? "")
      .replace(/^[\s]*[=+@-]/, (s) => (typeof v === "string" ? "'" + s : s))
      .replaceAll('"', '""') +
    '"';
  const data = csv
    ? [result.columns, ...result.rows]
        .map((r) => r.map(cell).join(","))
        .join("\r\n")
    : JSON.stringify(result, null, 2);
  const a = document.createElement("a");
  a.href = URL.createObjectURL(
    new Blob([data], { type: csv ? "text/csv" : "application/json" }),
  );
  a.download = "querypilot." + (csv ? "csv" : "json");
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 2000);
}
for (const action of ["run", "generate", "explain"])
  el(action).onclick = () => perform(action === "explain" ? "plan" : action);
el("source").onchange = changeSource;
el("engine").onchange = () => (el("model").hidden = !el("engine").value);
el("sql").oninput = invalidate;
el("sql").onkeydown = (e) => {
  if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) perform("run");
};
el("question").onkeydown = (e) => {
  if (e.key === "Enter") perform("generate");
};
el("copy").onclick = async () => {
  try {
    await navigator.clipboard.writeText(el("sql").value);
    status("Copied SQL");
  } catch {
    el("sql").select();
    status("Press Ctrl+C to copy");
  }
};
for (const key of ["table", "chart"])
  el(key).onclick = () => display(key === "chart");
for (const key of ["kind", "x", "y"]) el(key).onchange = draw;
for (const key of ["csv", "json"])
  el(key).onclick = () => download(key === "csv");
for (const key of ["schema", "history"])
  el(key + "Tab").onclick = () => {
    for (const k of ["schema", "history"]) {
      el(k).hidden = k !== key;
      el(k + "Tab").classList.toggle("selected", k === key);
    }
  };
window.addEventListener("resize", draw);
async function init() {
  sources = await request("sources");
  Object.keys(sources).forEach((name) =>
    el("source").add(new Option(name, name)),
  );
  for (const example of examples)
    el("suggestions").append(
      button(example, () => {
        if (!busy) {
          el("question").value = example;
          perform("generate");
        }
      }),
    );
  changeSource();
  showHistory();
  el("sql").value =
    "SELECT substr(order_date, 1, 7) AS month, SUM(revenue) AS revenue\nFROM orders\nGROUP BY month\nORDER BY month";
  await perform("run");
}
init().catch((e) => status(e.message, true));
