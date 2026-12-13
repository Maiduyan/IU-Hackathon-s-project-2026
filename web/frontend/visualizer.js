// visualizer.js — TV4: vẽ SVG 6000x1500 (lật trục Y), bật/tắt viền mảnh, tô đỏ lỗi.

const SVG_NS = "http://www.w3.org/2000/svg";
const CANVAS_W = 6000;
const CANVAS_H = 1500;

const els = {
  file: document.getElementById("file"),
  run: document.getElementById("run"),
  stroke: document.getElementById("stroke"),
  status: document.getElementById("status"),
  canvas: document.getElementById("canvas"),
  n: document.getElementById("m-n"),
  area: document.getElementById("m-area"),
  util: document.getElementById("m-util"),
  runtime: document.getElementById("m-runtime"),
  check: document.getElementById("m-check"),
  log: document.getElementById("log"),
};

function polygonArea(points) {
  let sum = 0;
  for (let i = 0; i < points.length; i += 1) {
    const [x1, y1] = points[i];
    const [x2, y2] = points[(i + 1) % points.length];
    sum += x1 * y2 - x2 * y1;
  }
  return Math.abs(sum) / 2;
}

/** Lật trục Y: toạ độ (0,0) nằm ở góc dưới-trái của tấm. */
function toSvgY(y, sheetHeight) {
  return sheetHeight - y;
}

export function render(input, output, errors = []) {
  const sheet = input.sheet ?? { width: CANVAS_W, height: CANVAS_H };
  const sheetW = Number(sheet.width) || CANVAS_W;
  const sheetH = Number(sheet.height) || CANVAS_H;

  els.canvas.setAttribute("viewBox", `0 0 ${sheetW} ${sheetH}`);
  els.canvas.replaceChildren();

  const sheetRect = document.createElementNS(SVG_NS, "rect");
  sheetRect.setAttribute("x", "0");
  sheetRect.setAttribute("y", "0");
  sheetRect.setAttribute("width", String(sheetW));
  sheetRect.setAttribute("height", String(sheetH));
  sheetRect.setAttribute("fill", "#fbfbfc");
  sheetRect.setAttribute("stroke", "#98a2b3");
  sheetRect.setAttribute("stroke-width", "1");
  els.canvas.appendChild(sheetRect);

  const errorIds = new Set(errors.map((e) => e.id));
  let usedArea = 0;

  for (const placement of output.placements ?? []) {
    const points = placement.polygon ?? [];
    if (points.length < 3) continue;

    const poly = document.createElementNS(SVG_NS, "polygon");
    poly.setAttribute(
      "points",
      points.map(([x, y]) => `${x},${toSvgY(y, sheetH)}`).join(" "),
    );
    poly.setAttribute("class", errorIds.has(placement.id) ? "piece error" : "piece");
    els.canvas.appendChild(poly);
    usedArea += polygonArea(points);
  }

  applyStroke();
  updateMetrics(input, output, usedArea, sheetW * sheetH);
}

function applyStroke() {
  for (const node of els.canvas.querySelectorAll(".piece")) {
    node.style.strokeWidth = els.stroke.checked ? "1" : "0";
  }
}

function updateMetrics(input, output, usedArea, sheetArea) {
  els.n.textContent = String((output.placements ?? []).length);
  els.area.textContent = `${usedArea.toFixed(2)} mm²`;
  els.util.textContent = sheetArea > 0 ? `${((usedArea / sheetArea) * 100).toFixed(2)} %` : "–";
}

function setStatus(kind, text) {
  els.status.textContent = text;
  els.status.className = kind;
}

els.stroke.addEventListener("change", applyStroke);

els.run.addEventListener("click", async () => {
  const file = els.file.files?.[0];
  if (!file) {
    setStatus("wa", "Chưa chọn file JSON");
    return;
  }

  els.run.disabled = true;
  setStatus("", "Đang chạy…");
  const started = performance.now();

  try {
    const body = new FormData();
    body.append("input_file", file);
    const res = await fetch("/api/run", { method: "POST", body });
    if (!res.ok) throw new Error(`${res.status} ${await res.text()}`);

    const data = await res.json();
    const errors = data.check_status === "OK"
      ? []
      : (data.check_log.match(/"([^"]+)"/g) ?? []).map((s) => ({ id: s.replaceAll('"', "") }));

    els.runtime.textContent = `${((performance.now() - started) / 1000).toFixed(2)} s`;
    els.check.textContent = data.check_status;
    els.check.className = data.check_status === "OK" ? "ok" : "wa";
    els.log.textContent = data.check_log || "–";
    render(data.input, data.output, errors);
    setStatus(data.check_status === "OK" ? "ok" : "wa", data.check_status);
  } catch (err) {
    setStatus("wa", "Lỗi");
    els.log.textContent = String(err);
  } finally {
    els.run.disabled = false;
  }
});
