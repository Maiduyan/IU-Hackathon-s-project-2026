// visualizer.js — TV4: SVG Viewport động (L×W), lật trục Y duy nhất qua toSvgY,
// vẽ đa giác lõm + hình tròn, tô màu theo set_id, viền phình Δ = 0.505 mm, zoom/pan & soi lỗi trực quan.

import {
  DEFAULT_SHEET,
  buildCleanOutputJson,
  computePieceArea,
  normalizeErrors,
  normalizeInput,
  normalizeOutput,
} from "./schema_adapter.js";
import { MOCK_PRESETS } from "./mock_presets.js";

const SVG_NS = "http://www.w3.org/2000/svg";
const INFLATE_DELTA = DEFAULT_SHEET.inflateDelta; // 0.505 mm
const MIN_ZOOM_PCT = 25;
const MAX_ZOOM_PCT = 1800;

const SET_PALETTE = [
  { fill: "#2563eb", stroke: "#60a5fa" }, // electric blue
  { fill: "#0891b2", stroke: "#22d3ee" }, // cyan
  { fill: "#059669", stroke: "#34d399" }, // emerald
  { fill: "#4f46e5", stroke: "#818cf8" }, // indigo
  { fill: "#0284c7", stroke: "#38bdf8" }, // sky
  { fill: "#7c3aed", stroke: "#a78bfa" }, // violet
  { fill: "#0d9488", stroke: "#2dd4bf" }, // teal
  { fill: "#d97706", stroke: "#fbbf24" }, // amber
];

const I18N = {
  vi: {
    brandSub: "Trực quan hóa xếp vải & Soi lỗi hình học",
    runSolver: "▶ Chạy Solver",
    rulesBtn: "Quy tắc",
    controlsBtn: "Thao tác",
    inputTitle: "JSON đầu vào",
    presetLabel: "Chọn bộ dữ liệu mẫu (Mock)",
    openJson: "Mở tệp JSON",
    addFullSet: "＋ Thêm cả bộ",
    inputEditorLabel: "Nội dung JSON đầu vào",
    violationsLabel: "Vi phạm",
    submitBtn: "Nộp",
    clearBtn: "Xóa hết",
    inflateLabel: "Viền phình Δ = 0.505 mm",
    strokeLabel: "Viền mảnh",
    gridLabel: "Lưới & Nhãn",
    canvasHint: "Lăn chuột thu phóng · Kéo nền để dịch · Kéo mảnh để di chuyển",
    hitlMode: "Chỉnh tay",
    hitlNone: "Chưa chọn mảnh",
    mirrorBtn: "⇄ Lật",
    undoBtn: "↶ Hoàn tác",
    resetLayoutBtn: "⟲ Khôi phục",
    manualTag: "Chỉnh tay",
    inspectorTitle: "Chỉ số & Soi lỗi",
    metricPieces: "Số mảnh (n)",
    metricUtil: "Hiệu suất",
    metricArea: "Diện tích dùng",
    metricRuntime: "Runtime",
    legendTitle: "Phân màu theo set_id",
    errorListTitle: "Danh sách vi phạm (bấm để soi)",
    noErrors: "Không có vi phạm",
    checkerLogTitle: "Log checker",
    outputTitle: "JSON đầu ra",
    importOutput: "Nạp bố trí",
    downloadOutput: "Tải JSON",
    exportDxf: "Xuất CAD (.dxf)",
    defectSectionTitle: "Vùng vải lỗi (Defect Zones)",
    drawDefectBtn: "＋ Vẽ vùng lỗi",
    drawingDefectBtn: "✕ Dừng vẽ lỗi",
    clearDefectsBtn: "Xóa vùng lỗi",
    noDefects: "Chưa có vùng vải lỗi",
    grainSectionTitle: "Giới hạn góc xoay canh sợi",
    esgTitle: "Quy đổi ROI & ESG (CO₂)",
    esgPriceLabel: "Giá vải (₫/m²)",
    esgBaselineLabel: "Thủ công (%)",
    esgCo2Label: "CO₂ (kg/m²)",
    esgSheetsLabel: "Tấm / tháng",
    esgGainLabel: "Cải thiện hiệu suất",
    esgSavedAreaLabel: "Vải tiết kiệm / tháng",
    esgRoiLabel: "Tiết kiệm chi phí (ROI)",
    esgCo2SavedLabel: "Giảm phát thải CO₂",
    rulesModalTitle: "Quy tắc bài toán IT Hackathon 2026",
    controlsModalTitle: "Hướng dẫn thao tác & Soi lỗi",
    closeBtn: "Đóng",
    typesSuffix: "loại",
    ready: "Sẵn sàng",
    running: "Đang chạy…",
    emptyPieces: "Chưa có mảnh",
  },
  en: {
    brandSub: "Fabric Nesting Visualizer & Visual Error Inspector",
    runSolver: "▶ Run Solver",
    rulesBtn: "Rules",
    controlsBtn: "Controls",
    inputTitle: "JSON input",
    presetLabel: "Choose mock sample",
    openJson: "Open JSON file",
    addFullSet: "＋ Add full set",
    inputEditorLabel: "Input JSON content",
    violationsLabel: "Violations",
    submitBtn: "Submit",
    clearBtn: "Reset",
    inflateLabel: "Inflate Δ = 0.505 mm",
    strokeLabel: "Piece stroke",
    gridLabel: "Grid & Labels",
    canvasHint: "Scroll to zoom · Drag background to pan · Drag any piece to move",
    hitlMode: "Manual Edit",
    hitlNone: "No piece selected",
    mirrorBtn: "⇄ Flip",
    undoBtn: "↶ Undo",
    resetLayoutBtn: "⟲ Reset edits",
    manualTag: "Manual",
    inspectorTitle: "Metrics & Inspector",
    metricPieces: "Pieces (n)",
    metricUtil: "Utilization",
    metricArea: "Used area",
    metricRuntime: "Runtime",
    legendTitle: "Color by set_id",
    errorListTitle: "Violations (click to inspect)",
    noErrors: "No violations",
    checkerLogTitle: "Checker log",
    outputTitle: "JSON output",
    importOutput: "Import layout",
    downloadOutput: "Download JSON",
    exportDxf: "Export CAD (.dxf)",
    defectSectionTitle: "Defect Zones",
    drawDefectBtn: "＋ Draw defect",
    drawingDefectBtn: "✕ Stop drawing",
    clearDefectsBtn: "Clear defects",
    noDefects: "No defect zones",
    grainSectionTitle: "Grainline Rotation Limits",
    esgTitle: "ROI & ESG (CO₂) Impact",
    esgPriceLabel: "Fabric (₫/m²)",
    esgBaselineLabel: "Manual (%)",
    esgCo2Label: "CO₂ (kg/m²)",
    esgSheetsLabel: "Sheets / mo",
    esgGainLabel: "Utilization gain",
    esgSavedAreaLabel: "Fabric saved / mo",
    esgRoiLabel: "Cost savings (ROI)",
    esgCo2SavedLabel: "CO₂ avoided",
    rulesModalTitle: "IT Hackathon 2026 Problem Rules",
    controlsModalTitle: "Controls & Error Inspection Guide",
    closeBtn: "Close",
    typesSuffix: "types",
    ready: "Ready",
    running: "Running…",
    emptyPieces: "No pieces",
  },
};

const els = {
  file: document.getElementById("file"),
  outputFile: document.getElementById("output-file"),
  run: document.getElementById("run"),
  stroke: document.getElementById("stroke"),
  toggleInflate: document.getElementById("toggle-inflate"),
  toggleGrid: document.getElementById("toggle-grid"),
  status: document.getElementById("status"),
  presetSelect: document.getElementById("preset-select"),
  btnOpenInput: document.getElementById("btn-open-input"),
  btnAddSet: document.getElementById("btn-add-set"),
  inputJson: document.getElementById("input-json"),
  pieceTypeCount: document.getElementById("piece-type-count"),
  btnCenter: document.getElementById("btn-center"),
  btnZoomOut: document.getElementById("btn-zoom-out"),
  btnZoomIn: document.getElementById("btn-zoom-in"),
  zoomSlider: document.getElementById("zoom-slider"),
  zoomReadout: document.getElementById("zoom-readout"),
  sheetL: document.getElementById("sheet-l"),
  sheetW: document.getElementById("sheet-w"),
  btnViolations: document.getElementById("btn-violations"),
  violationCount: document.getElementById("violation-count"),
  btnSubmit: document.getElementById("btn-submit"),
  btnClear: document.getElementById("btn-clear"),
  stage: document.getElementById("viewport-stage"),
  canvas: document.getElementById("canvas"),
  tooltip: document.getElementById("svg-tooltip"),
  cursorCoords: document.getElementById("cursor-coords"),
  sheetMeta: document.getElementById("sheet-meta"),
  n: document.getElementById("m-n"),
  area: document.getElementById("m-area"),
  util: document.getElementById("m-util"),
  runtime: document.getElementById("m-runtime"),
  check: document.getElementById("m-check"),
  setLegend: document.getElementById("set-legend"),
  errorList: document.getElementById("error-list"),
  log: document.getElementById("log"),
  btnImportOutput: document.getElementById("btn-import-output"),
  btnDownloadOutput: document.getElementById("btn-download-output"),
  outputJson: document.getElementById("output-json"),
  btnRules: document.getElementById("btn-rules"),
  btnControls: document.getElementById("btn-controls"),
  langVi: document.getElementById("lang-vi"),
  langEn: document.getElementById("lang-en"),
  hitlSelected: document.getElementById("hitl-selected"),
  rotButtons: Array.from(document.querySelectorAll("[data-rot]")),
  btnMirror: document.getElementById("btn-mirror"),
  btnUndo: document.getElementById("btn-undo"),
  btnResetLayout: document.getElementById("btn-reset-layout"),
  btnDrawDefect: document.getElementById("btn-draw-defect"),
  btnDrawDefectSide: document.getElementById("btn-draw-defect-side"),
  btnClearDefects: document.getElementById("btn-clear-defects"),
  defectCount: document.getElementById("defect-count"),
  defectList: document.getElementById("defect-list"),
  grainlineList: document.getElementById("grainline-list"),
  btnExportDxf: document.getElementById("btn-export-dxf"),
  esgPrice: document.getElementById("esg-price"),
  esgBaseline: document.getElementById("esg-baseline"),
  esgCo2Factor: document.getElementById("esg-co2-factor"),
  esgSheets: document.getElementById("esg-sheets"),
  esgGain: document.getElementById("esg-gain"),
  esgSavedArea: document.getElementById("esg-saved-area"),
  esgRoi: document.getElementById("esg-roi"),
  esgCo2Saved: document.getElementById("esg-co2-saved"),
};

const MAX_UNDO_STEPS = 50;
const GRAIN_RULE_ANGLES = Object.freeze({
  free: null,
  "0_180": [0, 180],
  "0_90_180_270": [0, 90, 180, 270],
  fixed_0: [0],
});

const state = {
  lang: "vi",
  rawInput: null,
  rawOutput: { placements: [] },
  baselineOutput: { placements: [] },
  undoStack: [],
  normalizedInput: null,
  normalizedOutput: { placements: [] },
  errors: [],
  schemaMode: "btc",
  sheetW: DEFAULT_SHEET.width,
  sheetH: DEFAULT_SHEET.height,
  // SVG viewBox camera (in SVG coordinates: x in [0, sheetW], ySvg in [0, sheetH])
  viewBox: { x: -120, y: -120, w: DEFAULT_SHEET.width + 240, h: DEFAULT_SHEET.height + 240 },
  panning: false,
  panMoved: false,
  panStartClient: null,
  panStartViewBox: null,
  selectedId: null,
  pieceAngles: new Map(),
  drag: null,
  rafId: null,
  pendingMoveEvent: null,
  defects: [],
  drawingDefectMode: false,
  defectDraft: null,
  grainRules: new Map(),
  lastUsedArea: 0,
  lastSheetArea: DEFAULT_SHEET.width * DEFAULT_SHEET.height,
  focusedIds: new Set(),
  pieceBounds: new Map(),
};

/** Lật trục Y: toạ độ (0,0) nằm ở góc dưới-trái của tấm. Điểm lật trục DUY NHẤT. */
export function toSvgY(y, sheetHeight) {
  return sheetHeight - y;
}

function getSetColor(setId, colorMap) {
  const key = String(setId ?? "default");
  if (!colorMap.has(key)) {
    const idx = colorMap.size % SET_PALETTE.length;
    colorMap.set(key, SET_PALETTE[idx]);
  }
  return colorMap.get(key);
}

function signedPolygonArea(points) {
  let sum = 0;
  for (let i = 0; i < points.length; i += 1) {
    const [x1, y1] = points[i];
    const [x2, y2] = points[(i + 1) % points.length];
    sum += x1 * y2 - x2 * y1;
  }
  return sum / 2;
}

/**
 * Tính đa giác phình ra ngoài một khoảng `delta` mm (hỗ trợ đa giác lõm, giới hạn miter tránh nhọn).
 * Hoạt động trong hệ tọa độ toán học gốc dưới-trái (chưa lật trục Y).
 */
function offsetPolygonOutward(points, delta) {
  const n = points.length;
  if (n < 3 || delta <= 0) return points;

  const isCCW = signedPolygonArea(points) >= 0;
  const normals = [];
  for (let i = 0; i < n; i += 1) {
    const [x1, y1] = points[i];
    const [x2, y2] = points[(i + 1) % n];
    const dx = x2 - x1;
    const dy = y2 - y1;
    const len = Math.hypot(dx, dy) || 1;
    // Outward normal: right-hand for CCW, left-hand for CW
    normals.push(isCCW ? [dy / len, -dx / len] : [-dy / len, dx / len]);
  }

  const out = [];
  for (let i = 0; i < n; i += 1) {
    const [px, py] = points[i];
    const n1 = normals[(i - 1 + n) % n];
    const n2 = normals[i];
    const bx = n1[0] + n2[0];
    const by = n1[1] + n2[1];
    const denom = 1 + n1[0] * n2[0] + n1[1] * n2[1];

    if (denom > 0.25) {
      const scale = delta / denom;
      out.push([px + bx * scale, py + by * scale]);
    } else {
      // Bevel fallback for sharp corners
      out.push([px + n1[0] * delta, py + n1[1] * delta]);
      out.push([px + n2[0] * delta, py + n2[1] * delta]);
    }
  }
  return out;
}

function getPlacementBounds(p) {
  if (p.shape === "circle") {
    const [cx, cy] = p.center ?? [0, 0];
    const r = Number(p.radius) || 0;
    return { minX: cx - r, maxX: cx + r, minY: cy - r, maxY: cy + r, cx, cy };
  }
  const pts = p.polygon ?? [];
  if (!pts.length) return { minX: 0, maxX: 0, minY: 0, maxY: 0, cx: 0, cy: 0 };
  let minX = Infinity;
  let maxX = -Infinity;
  let minY = Infinity;
  let maxY = -Infinity;
  let sx = 0;
  let sy = 0;
  for (const [x, y] of pts) {
    if (x < minX) minX = x;
    if (x > maxX) maxX = x;
    if (y < minY) minY = y;
    if (y > maxY) maxY = y;
    sx += x;
    sy += y;
  }
  return { minX, maxX, minY, maxY, cx: sx / pts.length, cy: sy / pts.length };
}

/* ── Lightweight Client-Side Validator (for local Inspect / Submit without solver) ── */
function pointToSegmentDist(px, py, ax, ay, bx, by) {
  const dx = bx - ax;
  const dy = by - ay;
  const lenSq = dx * dx + dy * dy;
  if (lenSq === 0) return Math.hypot(px - ax, py - ay);
  const t = Math.max(0, Math.min(1, ((px - ax) * dx + (py - ay) * dy) / lenSq));
  return Math.hypot(px - (ax + t * dx), py - (ay + t * dy));
}

function segmentsIntersect(a, b, c, d) {
  const ccw = (p1, p2, p3) => (p3[1] - p1[1]) * (p2[0] - p1[0]) - (p2[1] - p1[1]) * (p3[0] - p1[0]);
  const d1 = ccw(a, b, c);
  const d2 = ccw(a, b, d);
  const d3 = ccw(c, d, a);
  const d4 = ccw(c, d, b);
  return ((d1 > 0 && d2 < 0) || (d1 < 0 && d2 > 0)) && ((d3 > 0 && d4 < 0) || (d3 < 0 && d4 > 0));
}

function pointInPolygon(px, py, poly) {
  let inside = false;
  for (let i = 0, j = poly.length - 1; i < poly.length; j = i, i += 1) {
    const [xi, yi] = poly[i];
    const [xj, yj] = poly[j];
    const intersect = ((yi > py) !== (yj > py)) && (px < ((xj - xi) * (py - yi)) / (yj - yi + 1e-12) + xi);
    if (intersect) inside = !inside;
  }
  return inside;
}

function minDistanceBetweenPlacements(a, b) {
  if (a.shape === "circle" && b.shape === "circle") {
    const [ax, ay] = a.center ?? [0, 0];
    const [bx, by] = b.center ?? [0, 0];
    return Math.hypot(ax - bx, ay - by) - ((a.radius ?? 0) + (b.radius ?? 0));
  }
  if (a.shape === "circle" && b.shape === "polygon") {
    return minDistanceBetweenPlacements(b, a);
  }
  if (a.shape === "polygon" && b.shape === "circle") {
    const [cx, cy] = b.center ?? [0, 0];
    const r = b.radius ?? 0;
    const pts = a.polygon ?? [];
    if (pts.length < 3) return Infinity;
    if (pointInPolygon(cx, cy, pts)) return -r;
    let minD = Infinity;
    for (let i = 0; i < pts.length; i += 1) {
      const p1 = pts[i];
      const p2 = pts[(i + 1) % pts.length];
      minD = Math.min(minD, pointToSegmentDist(cx, cy, p1[0], p1[1], p2[0], p2[1]));
    }
    return minD - r;
  }
  const pa = a.polygon ?? [];
  const pb = b.polygon ?? [];
  if (pa.length < 3 || pb.length < 3) return Infinity;
  for (let i = 0; i < pa.length; i += 1) {
    const a1 = pa[i];
    const a2 = pa[(i + 1) % pa.length];
    for (let j = 0; j < pb.length; j += 1) {
      const b1 = pb[j];
      const b2 = pb[(j + 1) % pb.length];
      if (segmentsIntersect(a1, a2, b1, b2)) return -1;
    }
  }
  if (pointInPolygon(pa[0][0], pa[0][1], pb) || pointInPolygon(pb[0][0], pb[0][1], pa)) {
    return -1;
  }
  let minD = Infinity;
  for (let i = 0; i < pa.length; i += 1) {
    for (let j = 0; j < pb.length; j += 1) {
      const b1 = pb[j];
      const b2 = pb[(j + 1) % pb.length];
      minD = Math.min(minD, pointToSegmentDist(pa[i][0], pa[i][1], b1[0], b1[1], b2[0], b2[1]));
    }
  }
  for (let j = 0; j < pb.length; j += 1) {
    for (let i = 0; i < pa.length; i += 1) {
      const a1 = pa[i];
      const a2 = pa[(i + 1) % pa.length];
      minD = Math.min(minD, pointToSegmentDist(pb[j][0], pb[j][1], a1[0], a1[1], a2[0], a2[1]));
    }
  }
  return minD;
}

function quickValidate(normIn, normOut) {
  const { width, height, spacing } = normIn.sheet;
  const placements = normOut.placements ?? [];
  const errors = [];
  const lines = [];
  const eps = 1e-6;

  for (const p of placements) {
    const b = getPlacementBounds(p);
    if (b.minX < -eps || b.minY < -eps || b.maxX > width + eps || b.maxY > height + eps) {
      const reason = `out of bounds ([${b.minX.toFixed(1)}, ${b.maxX.toFixed(1)}] × [${b.minY.toFixed(1)}, ${b.maxY.toFixed(1)}] outside ${width}×${height})`;
      errors.push({ id: p.id, reason });
      lines.push(`- ${p.id}: ${reason}`);
    }
  }

  for (let i = 0; i < placements.length; i += 1) {
    const ba = getPlacementBounds(placements[i]);
    for (let j = i + 1; j < placements.length; j += 1) {
      const bb = getPlacementBounds(placements[j]);
      if (
        ba.maxX + spacing < bb.minX
        || bb.maxX + spacing < ba.minX
        || ba.maxY + spacing < bb.minY
        || bb.maxY + spacing < ba.minY
      ) {
        continue;
      }
      const gap = minDistanceBetweenPlacements(placements[i], placements[j]);
      if (gap < spacing - eps) {
        const reason = gap < 0
          ? `overlap detected (gap < 0, min ${spacing} mm)`
          : `clearance too small (${gap.toFixed(2)} mm < ${spacing} mm)`;
        const pair = [placements[i].id, placements[j].id];
        errors.push({ id: placements[i].id, reason, pair });
        errors.push({ id: placements[j].id, reason, pair });
        lines.push(`- ${placements[i].id} & ${placements[j].id}: ${reason}`);
      }
    }
  }

  // Check active defect zones (keep-out regions)
  const activeDefects = state.defects.filter((d) => d.enabled !== false && d.width > 0 && d.height > 0);
  for (const defect of activeDefects) {
    const dPoly = {
      shape: "polygon",
      polygon: [
        [defect.x, defect.y],
        [defect.x + defect.width, defect.y],
        [defect.x + defect.width, defect.y + defect.height],
        [defect.x, defect.y + defect.height],
      ],
    };
    const db = getPlacementBounds(dPoly);
    for (const p of placements) {
      const pb = getPlacementBounds(p);
      if (
        pb.maxX + spacing < db.minX
        || db.maxX + spacing < pb.minX
        || pb.maxY + spacing < db.minY
        || db.maxY + spacing < pb.minY
      ) {
        continue;
      }
      const gap = minDistanceBetweenPlacements(p, dPoly);
      if (gap < spacing - eps) {
        const reason = gap < 0
          ? `overlaps defect zone ${defect.id}`
          : `too close to defect ${defect.id} (${gap.toFixed(2)} mm < ${spacing} mm)`;
        errors.push({ id: p.id, reason });
        lines.push(`- ${p.id}: ${reason}`);
      }
    }
  }

  // Check grainline rotation constraints per piece_id
  for (const p of placements) {
    if (p.shape === "circle") continue;
    const ruleKey = state.grainRules.get(String(p.piece_id ?? p.id)) ?? "free";
    const allowed = GRAIN_RULE_ANGLES[ruleKey];
    if (!allowed) continue;
    const curAngle = normalizeAngleDeg(state.pieceAngles.get(p.id) ?? p.rotation_deg ?? 0);
    const minAngDiff = Math.min(
      ...allowed.map((target) => {
        const diff = Math.abs(curAngle - target) % 360;
        return Math.min(diff, 360 - diff);
      }),
    );
    if (minAngDiff > 0.5) {
      const reason = `grainline violation (${curAngle.toFixed(1)}° not in [${allowed.join("°, ")}°])`;
      errors.push({ id: p.id, reason });
      lines.push(`- ${p.id}: ${reason}`);
    }
  }

  if (errors.length === 0) {
    return {
      status: "OK",
      log: `PASS (client check): ${placements.length} placements valid on ${width}×${height} mm (spacing ≥ ${spacing} mm)`,
      errors: [],
    };
  }
  return {
    status: "WA",
    log: `WA (client check):\n${lines.join("\n")}`,
    errors,
  };
}

/* ── Camera / Zoom / Pan ────────────────────────────────────────────── */
function getBaseViewSize() {
  const padX = Math.max(80, state.sheetW * 0.03);
  const padY = Math.max(80, state.sheetH * 0.08);
  return {
    padX,
    padY,
    baseW: state.sheetW + padX * 2,
    baseH: state.sheetH + padY * 2,
  };
}

function getCurrentZoomPercent() {
  const { baseW } = getBaseViewSize();
  return (baseW / state.viewBox.w) * 100;
}

function applyViewBox() {
  const { x, y, w, h } = state.viewBox;
  els.canvas.setAttribute("viewBox", `${x} ${y} ${w} ${h}`);
  const zoomPct = Math.round(getCurrentZoomPercent());
  const clamped = Math.max(MIN_ZOOM_PCT, Math.min(MAX_ZOOM_PCT, zoomPct));
  els.zoomSlider.value = String(clamped);
  els.zoomReadout.textContent = `${clamped} %`;
}

function resetCamera() {
  const { padX, padY, baseW, baseH } = getBaseViewSize();
  state.viewBox = {
    x: -padX,
    y: -padY,
    w: baseW,
    h: baseH,
  };
  applyViewBox();
}

function zoomToPercent(pct, anchorSvgX = null, anchorSvgY = null) {
  const targetPct = Math.max(MIN_ZOOM_PCT, Math.min(MAX_ZOOM_PCT, pct));
  const { baseW, baseH } = getBaseViewSize();
  const newW = (baseW * 100) / targetPct;
  const newH = (baseH * 100) / targetPct;

  const ax = anchorSvgX ?? state.viewBox.x + state.viewBox.w / 2;
  const ay = anchorSvgY ?? state.viewBox.y + state.viewBox.h / 2;
  const rx = (ax - state.viewBox.x) / state.viewBox.w;
  const ry = (ay - state.viewBox.y) / state.viewBox.h;

  state.viewBox = {
    x: ax - rx * newW,
    y: ay - ry * newH,
    w: newW,
    h: newH,
  };
  applyViewBox();
}

function focusOnPieceIds(ids) {
  state.focusedIds = new Set(ids);
  let minX = Infinity;
  let maxX = -Infinity;
  let minY = Infinity;
  let maxY = -Infinity;

  for (const id of ids) {
    const b = state.pieceBounds.get(id);
    if (!b) continue;
    minX = Math.min(minX, b.minX);
    maxX = Math.max(maxX, b.maxX);
    minY = Math.min(minY, b.minY);
    maxY = Math.max(maxY, b.maxY);
  }
  if (!Number.isFinite(minX)) return;

  const spanX = Math.max(120, maxX - minX);
  const spanY = Math.max(120, maxY - minY);
  const pad = Math.max(spanX, spanY) * 0.35;

  // Convert bottom-left Y bounds to SVG Y via toSvgY
  const svgTop = toSvgY(maxY + pad, state.sheetH);
  const svgBottom = toSvgY(minY - pad, state.sheetH);

  const targetW = spanX + pad * 2;
  const targetH = Math.abs(svgBottom - svgTop);
  const aspect = (state.sheetW + 160) / (state.sheetH + 160);
  let w = targetW;
  let h = targetH;
  if (w / h < aspect) {
    w = h * aspect;
  } else {
    h = w / aspect;
  }

  const cx = (minX + maxX) / 2;
  const cySvg = (svgTop + svgBottom) / 2;
  state.viewBox = { x: cx - w / 2, y: cySvg - h / 2, w, h };
  applyViewBox();

  for (const node of els.canvas.querySelectorAll(".piece")) {
    node.classList.toggle("focused", state.focusedIds.has(node.dataset.id));
  }
}

function clientToSvgPoint(clientX, clientY) {
  const rect = els.canvas.getBoundingClientRect();
  if (!rect.width || !rect.height) return { x: 0, ySvg: 0 };
  const vb = state.viewBox;
  const scale = Math.min(rect.width / vb.w, rect.height / vb.h);
  const renderedW = vb.w * scale;
  const renderedH = vb.h * scale;
  const offsetX = (rect.width - renderedW) / 2;
  const offsetY = (rect.height - renderedH) / 2;
  const x = vb.x + (clientX - rect.left - offsetX) / scale;
  const ySvg = vb.y + (clientY - rect.top - offsetY) / scale;
  return { x, ySvg };
}

function clientToFabricPoint(clientX, clientY) {
  const pt = clientToSvgPoint(clientX, clientY);
  return { x: pt.x, y: toSvgY(pt.ySvg, state.sheetH) };
}

/* ── Human-in-the-loop Geometry, History & Sync ─────────────────────── */
function resetEditHistory(rawOutput) {
  state.baselineOutput = structuredClone(rawOutput ?? { placements: [] });
  state.undoStack = [];
  state.pieceAngles.clear();
  state.selectedId = null;
  state.drag = null;
  updateHitlBar();
}

function pushUndoSnapshot(rawOutputSnapshot, anglesSnapshot = null) {
  if (!rawOutputSnapshot) return;
  state.undoStack.push({
    rawOutput: structuredClone(rawOutputSnapshot),
    pieceAngles: new Map(anglesSnapshot ?? state.pieceAngles),
  });
  if (state.undoStack.length > MAX_UNDO_STEPS) {
    state.undoStack.shift();
  }
  updateHitlBar();
}

function findPlacementIndexById(pieceId) {
  if (!pieceId) return -1;
  const list = state.normalizedOutput?.placements ?? [];
  return list.findIndex((p) => p.id === pieceId);
}

function snapshotPlacementGeometry(p) {
  return {
    shape: p.shape,
    center: p.center ? [p.center[0], p.center[1]] : null,
    radius: p.radius,
    polygon: (p.polygon ?? []).map(([x, y]) => [x, y]),
    rotation_deg: Number(state.pieceAngles.get(p.id) ?? p.rotation_deg) || 0,
    mirrored: Boolean(p.mirrored),
  };
}

function syncRawPlacement(idx, normPlacement) {
  if (!state.rawOutput || !Array.isArray(state.rawOutput.placements)) return;
  const rawItem = state.rawOutput.placements[idx];
  if (!rawItem) return;

  if (normPlacement.shape === "circle") {
    const [cx, cy] = normPlacement.center ?? [0, 0];
    if (rawItem.circle && typeof rawItem.circle === "object") {
      rawItem.circle.center = [cx, cy];
    } else {
      rawItem.center = [cx, cy];
    }
  } else {
    const pts = (normPlacement.polygon ?? []).map(([x, y]) => [x, y]);
    if (rawItem.vertices !== undefined) {
      rawItem.vertices = pts;
    } else if (rawItem.polygon !== undefined) {
      rawItem.polygon = pts;
    } else if (rawItem.points !== undefined) {
      rawItem.points = pts;
    } else if (state.schemaMode === "btc") {
      rawItem.vertices = pts;
    } else {
      rawItem.polygon = pts;
    }
  }

  if (rawItem.rotation_deg !== undefined || state.schemaMode === "legacy") {
    rawItem.rotation_deg = Number(normPlacement.rotation_deg) || 0;
  }
  if (rawItem.mirrored !== undefined || state.schemaMode === "legacy") {
    rawItem.mirrored = Boolean(normPlacement.mirrored);
  }
}

function normalizeAngleDeg(deg) {
  let a = ((Number(deg) || 0) % 360 + 360) % 360;
  if (Math.abs(a) < 1e-9 || Math.abs(a - 360) < 1e-9) a = 0;
  return a;
}

function applyTranslationToPlacement(idx, startSnap, dx, dy) {
  const target = state.normalizedOutput?.placements?.[idx];
  if (!target) return;
  if (startSnap.shape === "circle" && startSnap.center) {
    target.center = [startSnap.center[0] + dx, startSnap.center[1] + dy];
  } else {
    target.polygon = startSnap.polygon.map(([x, y]) => [x + dx, y + dy]);
  }
  syncRawPlacement(idx, target);
}

function applyRotationToPlacement(idx, startSnap, deltaDeg, cx, cy) {
  const target = state.normalizedOutput?.placements?.[idx];
  if (!target) return;
  // Góc dương quay cùng chiều kim đồng hồ (trục Y gốc dưới-trái hướng lên => góc lượng giác âm)
  const rad = (-deltaDeg * Math.PI) / 180;
  const cos = Math.cos(rad);
  const sin = Math.sin(rad);
  if (startSnap.shape === "circle" && startSnap.center) {
    const rx = startSnap.center[0] - cx;
    const ry = startSnap.center[1] - cy;
    target.center = [cx + rx * cos - ry * sin, cy + rx * sin + ry * cos];
  } else {
    target.polygon = startSnap.polygon.map(([x, y]) => {
      const rx = x - cx;
      const ry = y - cy;
      return [cx + rx * cos - ry * sin, cy + rx * sin + ry * cos];
    });
  }
  const nextDeg = normalizeAngleDeg((startSnap.rotation_deg ?? 0) + deltaDeg);
  target.rotation_deg = nextDeg;
  state.pieceAngles.set(target.id, nextDeg);
  syncRawPlacement(idx, target);
}

function applyMirrorToPlacement(idx, startSnap, cx) {
  const target = state.normalizedOutput?.placements?.[idx];
  if (!target) return;
  if (startSnap.shape !== "circle") {
    target.polygon = startSnap.polygon.map(([x, y]) => [2 * cx - x, y]);
  }
  target.mirrored = !startSnap.mirrored;
  syncRawPlacement(idx, target);
}

function runRealtimeValidationAndRender() {
  if (!state.normalizedInput || !state.normalizedOutput) return;
  const res = quickValidate(state.normalizedInput, state.normalizedOutput);
  render(state.rawInput, state.rawOutput, res.errors);
  setCheckResult(res.status, res.log, 0, I18N[state.lang].manualTag);
}

function updateHitlBar() {
  const idx = findPlacementIndexById(state.selectedId);
  const selected = idx >= 0 ? state.normalizedOutput.placements[idx] : null;
  const hasSelection = Boolean(selected);
  const isPolygon = selected?.shape !== "circle";

  if (selected) {
    const angle = normalizeAngleDeg(state.pieceAngles.get(selected.id) ?? selected.rotation_deg ?? 0).toFixed(1);
    els.hitlSelected.textContent = `${selected.id} (${angle}°)`;
    els.hitlSelected.classList.add("active");
  } else {
    els.hitlSelected.textContent = I18N[state.lang].hitlNone;
    els.hitlSelected.classList.remove("active");
  }

  for (const btn of els.rotButtons) {
    btn.disabled = !hasSelection || !isPolygon;
  }
  els.btnMirror.disabled = !hasSelection || !isPolygon;
  els.btnUndo.disabled = state.undoStack.length === 0;
  els.btnResetLayout.disabled = state.undoStack.length === 0;
}

function rotateSelectedBy(deltaDeg) {
  const idx = findPlacementIndexById(state.selectedId);
  if (idx < 0) return;
  const p = state.normalizedOutput.placements[idx];
  if (p.shape === "circle") return;
  pushUndoSnapshot(state.rawOutput);
  const b = getPlacementBounds(p);
  applyRotationToPlacement(idx, snapshotPlacementGeometry(p), deltaDeg, b.cx, b.cy);
  runRealtimeValidationAndRender();
}

function nudgeSelectedBy(dx, dy) {
  const idx = findPlacementIndexById(state.selectedId);
  if (idx < 0) return;
  const p = state.normalizedOutput.placements[idx];
  pushUndoSnapshot(state.rawOutput);
  applyTranslationToPlacement(idx, snapshotPlacementGeometry(p), dx, dy);
  runRealtimeValidationAndRender();
}

function mirrorSelected() {
  const idx = findPlacementIndexById(state.selectedId);
  if (idx < 0) return;
  const p = state.normalizedOutput.placements[idx];
  if (p.shape === "circle") return;
  pushUndoSnapshot(state.rawOutput);
  const b = getPlacementBounds(p);
  applyMirrorToPlacement(idx, snapshotPlacementGeometry(p), b.cx);
  runRealtimeValidationAndRender();
}

function undoLastEdit() {
  if (state.undoStack.length === 0) return;
  const entry = state.undoStack.pop();
  state.rawOutput = entry.rawOutput;
  state.pieceAngles = entry.pieceAngles;
  const normIn = state.normalizedInput ?? normalizeInput(state.rawInput ?? {});
  const normOut = normalizeOutput(state.rawOutput, normIn);
  const res = quickValidate(normIn, normOut);
  render(state.rawInput, state.rawOutput, res.errors);
  setCheckResult(res.status, res.log, 0, I18N[state.lang].manualTag);
}

function resetManualEdits() {
  if (!state.baselineOutput) return;
  state.rawOutput = structuredClone(state.baselineOutput);
  state.undoStack = [];
  state.pieceAngles.clear();
  const normIn = state.normalizedInput ?? normalizeInput(state.rawInput ?? {});
  const normOut = normalizeOutput(state.rawOutput, normIn);
  const res = quickValidate(normIn, normOut);
  render(state.rawInput, state.rawOutput, res.errors);
  setCheckResult(res.status, res.log, 0, I18N[state.lang].ready);
}

/* ── Main Render Contract: render(input, output, errors = []) ───────── */
export function render(input, output, errors = []) {
  const normIn = normalizeInput(input ?? {});
  const normOut = normalizeOutput(output ?? {}, normIn);
  const sheetW = normIn.sheet.width;
  const sheetH = normIn.sheet.height;
  const prevSheetChanged = sheetW !== state.sheetW || sheetH !== state.sheetH;

  state.normalizedInput = normIn;
  state.normalizedOutput = normOut;
  state.sheetW = sheetW;
  state.sheetH = sheetH;
  els.sheetL.value = String(sheetW);
  els.sheetW.value = String(sheetH);
  els.sheetMeta.textContent = `Tấm: ${sheetW} × ${sheetH} mm · spacing ≥ ${normIn.sheet.spacing} mm · Δ = ${INFLATE_DELTA} mm`;

  const knownIds = new Set(normOut.placements.map((p) => p.id));
  const normErrors = normalizeErrors(errors, "", knownIds);
  state.errors = normErrors;

  const errorMap = new Map();
  for (const e of normErrors) {
    if (!errorMap.has(e.id)) errorMap.set(e.id, []);
    errorMap.get(e.id).push(e);
  }

  els.canvas.replaceChildren();
  state.pieceBounds.clear();

  // 0. SVG pattern definitions (diagonal hatch for defect zones)
  const defs = document.createElementNS(SVG_NS, "defs");
  const hatch = document.createElementNS(SVG_NS, "pattern");
  hatch.setAttribute("id", "defect-hatch");
  hatch.setAttribute("width", "36");
  hatch.setAttribute("height", "36");
  hatch.setAttribute("patternUnits", "userSpaceOnUse");
  hatch.setAttribute("patternTransform", "rotate(45)");
  const hatchLine = document.createElementNS(SVG_NS, "line");
  hatchLine.setAttribute("x1", "0");
  hatchLine.setAttribute("y1", "0");
  hatchLine.setAttribute("x2", "0");
  hatchLine.setAttribute("y2", "36");
  hatchLine.setAttribute("stroke", "rgba(248, 113, 113, 0.55)");
  hatchLine.setAttribute("stroke-width", "6");
  hatch.appendChild(hatchLine);
  defs.appendChild(hatch);
  els.canvas.appendChild(defs);

  // 1. Sheet rectangle
  const sheetRect = document.createElementNS(SVG_NS, "rect");
  sheetRect.setAttribute("x", "0");
  sheetRect.setAttribute("y", String(toSvgY(sheetH, sheetH)));
  sheetRect.setAttribute("width", String(sheetW));
  sheetRect.setAttribute("height", String(sheetH));
  sheetRect.setAttribute("class", "sheet-bg");
  els.canvas.appendChild(sheetRect);

  // 2. Grid & axis labels (toggleable)
  const gridGroup = document.createElementNS(SVG_NS, "g");
  gridGroup.setAttribute("id", "layer-grid");
  if (els.toggleGrid.checked) {
    const step = sheetW >= 3000 ? 500 : 200;
    const minorStep = step / 5;
    const labelSize = Math.max(24, Math.min(54, sheetH * 0.028));

    for (let x = minorStep; x < sheetW; x += minorStep) {
      const line = document.createElementNS(SVG_NS, "line");
      line.setAttribute("x1", String(x));
      line.setAttribute("y1", String(toSvgY(0, sheetH)));
      line.setAttribute("x2", String(x));
      line.setAttribute("y2", String(toSvgY(sheetH, sheetH)));
      line.setAttribute("class", x % step === 0 ? "grid-line-major" : "grid-line");
      gridGroup.appendChild(line);

      if (x % step === 0) {
        const lbl = document.createElementNS(SVG_NS, "text");
        lbl.setAttribute("x", String(x));
        lbl.setAttribute("y", String(toSvgY(-labelSize * 0.9, sheetH)));
        lbl.setAttribute("font-size", String(labelSize));
        lbl.setAttribute("text-anchor", "middle");
        lbl.setAttribute("class", "axis-label");
        lbl.textContent = `${x}`;
        gridGroup.appendChild(lbl);
      }
    }

    for (let y = minorStep; y < sheetH; y += minorStep) {
      const ySvg = toSvgY(y, sheetH);
      const line = document.createElementNS(SVG_NS, "line");
      line.setAttribute("x1", "0");
      line.setAttribute("y1", String(ySvg));
      line.setAttribute("x2", String(sheetW));
      line.setAttribute("y2", String(ySvg));
      line.setAttribute("class", y % step === 0 ? "grid-line-major" : "grid-line");
      gridGroup.appendChild(line);

      if (y % step === 0) {
        const lbl = document.createElementNS(SVG_NS, "text");
        lbl.setAttribute("x", String(-labelSize * 0.35));
        lbl.setAttribute("y", String(ySvg));
        lbl.setAttribute("font-size", String(labelSize));
        lbl.setAttribute("text-anchor", "end");
        lbl.setAttribute("dominant-baseline", "central");
        lbl.setAttribute("class", "axis-label");
        lbl.textContent = `${y}`;
        gridGroup.appendChild(lbl);
      }
    }

    // Origin marker (0, 0) at bottom-left
    const originLbl = document.createElementNS(SVG_NS, "text");
    originLbl.setAttribute("x", String(-labelSize * 0.3));
    originLbl.setAttribute("y", String(toSvgY(-labelSize * 0.9, sheetH)));
    originLbl.setAttribute("font-size", String(labelSize));
    originLbl.setAttribute("text-anchor", "end");
    originLbl.setAttribute("class", "axis-label");
    originLbl.textContent = "(0,0)";
    gridGroup.appendChild(originLbl);
  }
  els.canvas.appendChild(gridGroup);

  // 3. Layers for defects, inflation (Δ = 0.505 mm), pieces, error connectors, labels, and handles
  const defectLayer = document.createElementNS(SVG_NS, "g");
  defectLayer.setAttribute("id", "layer-defects");
  const defectFontSize = Math.max(18, Math.min(36, sheetH * 0.018));

  for (const d of state.defects) {
    if (d.width <= 0 || d.height <= 0) continue;
    const rect = document.createElementNS(SVG_NS, "rect");
    rect.setAttribute("x", String(d.x));
    rect.setAttribute("y", String(toSvgY(d.y + d.height, sheetH)));
    rect.setAttribute("width", String(d.width));
    rect.setAttribute("height", String(d.height));
    rect.setAttribute("class", d.enabled === false ? "defect-zone disabled" : "defect-zone");
    if (d.enabled !== false) {
      rect.style.fill = "url(#defect-hatch)";
    }
    defectLayer.appendChild(rect);

    const lbl = document.createElementNS(SVG_NS, "text");
    lbl.setAttribute("x", String(d.x + d.width / 2));
    lbl.setAttribute("y", String(toSvgY(d.y + d.height / 2, sheetH)));
    lbl.setAttribute("font-size", String(defectFontSize));
    lbl.setAttribute("class", "defect-label");
    lbl.textContent = d.id;
    defectLayer.appendChild(lbl);
  }

  if (state.defectDraft) {
    const x1 = Math.min(state.defectDraft.startFabric.x, state.defectDraft.curFabric.x);
    const y1 = Math.min(state.defectDraft.startFabric.y, state.defectDraft.curFabric.y);
    const w = Math.abs(state.defectDraft.curFabric.x - state.defectDraft.startFabric.x);
    const h = Math.abs(state.defectDraft.curFabric.y - state.defectDraft.startFabric.y);
    if (w > 1 && h > 1) {
      const preview = document.createElementNS(SVG_NS, "rect");
      preview.setAttribute("x", String(x1));
      preview.setAttribute("y", String(toSvgY(y1 + h, sheetH)));
      preview.setAttribute("width", String(w));
      preview.setAttribute("height", String(h));
      preview.setAttribute("class", "defect-zone-preview");
      defectLayer.appendChild(preview);
    }
  }

  const inflateLayer = document.createElementNS(SVG_NS, "g");
  inflateLayer.setAttribute("id", "layer-inflate");
  const piecesLayer = document.createElementNS(SVG_NS, "g");
  piecesLayer.setAttribute("id", "layer-pieces");
  const connectorLayer = document.createElementNS(SVG_NS, "g");
  connectorLayer.setAttribute("id", "layer-connectors");
  const labelLayer = document.createElementNS(SVG_NS, "g");
  labelLayer.setAttribute("id", "layer-labels");
  const handleLayer = document.createElementNS(SVG_NS, "g");
  handleLayer.setAttribute("id", "layer-handles");

  const setColorMap = new Map();
  const setCounts = new Map();
  let usedArea = 0;
  const labelFontSize = Math.max(20, Math.min(44, sheetH * 0.022));

  if (state.selectedId && !knownIds.has(state.selectedId)) {
    state.selectedId = null;
  }

  for (let pIdx = 0; pIdx < normOut.placements.length; pIdx += 1) {
    const placement = normOut.placements[pIdx];
    const color = getSetColor(placement.set_id, setColorMap);
    const setKey = String(placement.set_id ?? "default");
    setCounts.set(setKey, (setCounts.get(setKey) ?? 0) + 1);

    const isError = errorMap.has(placement.id);
    const bounds = getPlacementBounds(placement);
    state.pieceBounds.set(placement.id, bounds);
    const area = computePieceArea(placement);
    usedArea += area;

    // 3a. Inflation layer (Δ = 0.505 mm)
    if (els.toggleInflate.checked) {
      if (placement.shape === "circle") {
        const [cx, cy] = placement.center ?? [0, 0];
        const rInf = (Number(placement.radius) || 0) + INFLATE_DELTA;
        if (rInf > 0) {
          const infCircle = document.createElementNS(SVG_NS, "circle");
          infCircle.setAttribute("cx", String(cx));
          infCircle.setAttribute("cy", String(toSvgY(cy, sheetH)));
          infCircle.setAttribute("r", String(rInf));
          infCircle.setAttribute("class", isError ? "inflate-ring error" : "inflate-ring");
          inflateLayer.appendChild(infCircle);
        }
      } else if ((placement.polygon ?? []).length >= 3) {
        const infPts = offsetPolygonOutward(placement.polygon, INFLATE_DELTA);
        const infPoly = document.createElementNS(SVG_NS, "polygon");
        infPoly.setAttribute(
          "points",
          infPts.map(([x, y]) => `${x},${toSvgY(y, sheetH)}`).join(" "),
        );
        infPoly.setAttribute("class", isError ? "inflate-ring error" : "inflate-ring");
        inflateLayer.appendChild(infPoly);
      }
    }

    // 3b. Piece shape (polygon or circle)
    let node = null;
    if (placement.shape === "circle") {
      const [cx, cy] = placement.center ?? [0, 0];
      const r = Number(placement.radius) || 0;
      if (r > 0) {
        node = document.createElementNS(SVG_NS, "circle");
        node.setAttribute("cx", String(cx));
        node.setAttribute("cy", String(toSvgY(cy, sheetH)));
        node.setAttribute("r", String(r));
      }
    } else {
      const pts = placement.polygon ?? [];
      if (pts.length >= 3) {
        node = document.createElementNS(SVG_NS, "polygon");
        node.setAttribute(
          "points",
          pts.map(([x, y]) => `${x},${toSvgY(y, sheetH)}`).join(" "),
        );
      }
    }

    if (!node) continue;

    const classes = ["piece"];
    if (isError) classes.push("error");
    if (!els.stroke.checked) classes.push("no-stroke");
    if (state.focusedIds.has(placement.id)) classes.push("focused");
    if (state.selectedId === placement.id) classes.push("selected");
    node.setAttribute("class", classes.join(" "));
    node.style.fill = color.fill;
    node.style.stroke = color.stroke;
    node.dataset.id = placement.id;
    node.dataset.index = String(pIdx);

    node.addEventListener("mouseenter", (evt) => {
      if (!state.drag) showTooltip(evt, placement, area, errorMap.get(placement.id));
    });
    node.addEventListener("mousemove", (evt) => {
      if (!state.drag) moveTooltip(evt);
    });
    node.addEventListener("mouseleave", hideTooltip);
    node.addEventListener("mousedown", (evt) => {
      if (evt.button !== 0 || state.drawingDefectMode) return;
      evt.stopPropagation();
      hideTooltip();
      const prevSelected = state.selectedId;
      state.selectedId = placement.id;
      state.focusedIds.clear();
      const startFabric = clientToFabricPoint(evt.clientX, evt.clientY);
      state.drag = {
        mode: "move",
        pieceId: placement.id,
        index: pIdx,
        startFabric,
        startSnapshot: snapshotPlacementGeometry(placement),
        preDragRawOutput: structuredClone(state.rawOutput),
        preDragAngles: new Map(state.pieceAngles),
        moved: false,
      };
      els.stage.classList.add("dragging-piece");
      if (prevSelected !== placement.id) {
        render(state.rawInput, state.rawOutput, state.errors);
      } else {
        updateHitlBar();
      }
    });

    piecesLayer.appendChild(node);

    // 3c. Piece label & grainline indicator
    if (els.toggleGrid.checked) {
      const txt = document.createElementNS(SVG_NS, "text");
      txt.setAttribute("x", String(bounds.cx));
      txt.setAttribute("y", String(toSvgY(bounds.cy, sheetH)));
      txt.setAttribute("font-size", String(labelFontSize));
      txt.setAttribute("class", isError ? "piece-label error" : "piece-label");
      txt.textContent = placement.id;
      labelLayer.appendChild(txt);
    }

    if (placement.shape !== "circle") {
      const ruleKey = state.grainRules.get(String(placement.piece_id ?? placement.id)) ?? "free";
      if (ruleKey !== "free") {
        const angDeg = normalizeAngleDeg(state.pieceAngles.get(placement.id) ?? placement.rotation_deg ?? 0);
        const rad = (-angDeg * Math.PI) / 180;
        const halfLen = Math.max(18, Math.min(bounds.maxX - bounds.minX, bounds.maxY - bounds.minY) * 0.24);
        const gx1 = bounds.cx - Math.cos(rad) * halfLen;
        const gy1 = bounds.cy - Math.sin(rad) * halfLen;
        const gx2 = bounds.cx + Math.cos(rad) * halfLen;
        const gy2 = bounds.cy + Math.sin(rad) * halfLen;
        const gLine = document.createElementNS(SVG_NS, "line");
        gLine.setAttribute("x1", String(gx1));
        gLine.setAttribute("y1", String(toSvgY(gy1, sheetH)));
        gLine.setAttribute("x2", String(gx2));
        gLine.setAttribute("y2", String(toSvgY(gy2, sheetH)));
        gLine.setAttribute("class", isError ? "grain-arrow error" : "grain-arrow");
        labelLayer.appendChild(gLine);
      }
    }

    // 3d. Rotation handle for selected polygon
    if (state.selectedId === placement.id && placement.shape !== "circle") {
      const handleUnit = Math.max(10, Math.min(72, state.viewBox.w * 0.011));
      const stemTopY = bounds.maxY + handleUnit * 2.2;
      const stem = document.createElementNS(SVG_NS, "line");
      stem.setAttribute("x1", String(bounds.cx));
      stem.setAttribute("y1", String(toSvgY(bounds.maxY, sheetH)));
      stem.setAttribute("x2", String(bounds.cx));
      stem.setAttribute("y2", String(toSvgY(stemTopY, sheetH)));
      stem.setAttribute("class", "rotate-stem");
      handleLayer.appendChild(stem);

      const pivotDot = document.createElementNS(SVG_NS, "circle");
      pivotDot.setAttribute("cx", String(bounds.cx));
      pivotDot.setAttribute("cy", String(toSvgY(bounds.cy, sheetH)));
      pivotDot.setAttribute("r", String(handleUnit * 0.35));
      pivotDot.setAttribute("class", "rotate-pivot");
      handleLayer.appendChild(pivotDot);

      const knob = document.createElementNS(SVG_NS, "circle");
      knob.setAttribute("cx", String(bounds.cx));
      knob.setAttribute("cy", String(toSvgY(stemTopY, sheetH)));
      knob.setAttribute("r", String(handleUnit * 0.68));
      knob.setAttribute("class", "rotate-handle");
      knob.addEventListener("mousedown", (evt) => {
        if (evt.button !== 0) return;
        evt.stopPropagation();
        hideTooltip();
        const startFabric = clientToFabricPoint(evt.clientX, evt.clientY);
        const startAngleDeg = (Math.atan2(startFabric.y - bounds.cy, startFabric.x - bounds.cx) * 180) / Math.PI;
        state.drag = {
          mode: "rotate",
          pieceId: placement.id,
          index: pIdx,
          pivot: { x: bounds.cx, y: bounds.cy },
          startAngleDeg,
          startSnapshot: snapshotPlacementGeometry(placement),
          preDragRawOutput: structuredClone(state.rawOutput),
          preDragAngles: new Map(state.pieceAngles),
          moved: false,
        };
        els.stage.classList.add("rotating-piece");
      });
      handleLayer.appendChild(knob);
    }
  }

  // 4. Error pair connectors
  const drawnPairs = new Set();
  for (const err of normErrors) {
    if (!Array.isArray(err.pair) || err.pair.length < 2) continue;
    const key = [...err.pair].sort().join("|");
    if (drawnPairs.has(key)) continue;
    drawnPairs.add(key);

    const b1 = state.pieceBounds.get(err.pair[0]);
    const b2 = state.pieceBounds.get(err.pair[1]);
    if (!b1 || !b2) continue;

    const conn = document.createElementNS(SVG_NS, "line");
    conn.setAttribute("x1", String(b1.cx));
    conn.setAttribute("y1", String(toSvgY(b1.cy, sheetH)));
    conn.setAttribute("x2", String(b2.cx));
    conn.setAttribute("y2", String(toSvgY(b2.cy, sheetH)));
    conn.setAttribute("class", "error-connector");
    connectorLayer.appendChild(conn);
  }

  els.canvas.appendChild(defectLayer);
  els.canvas.appendChild(inflateLayer);
  els.canvas.appendChild(piecesLayer);
  els.canvas.appendChild(connectorLayer);
  els.canvas.appendChild(labelLayer);
  els.canvas.appendChild(handleLayer);

  if (prevSheetChanged) {
    resetCamera();
  } else {
    applyViewBox();
  }

  state.lastUsedArea = usedArea;
  state.lastSheetArea = sheetW * sheetH;
  updateMetrics(normIn, normOut, usedArea, sheetW * sheetH);
  updateEsgPanel(usedArea, sheetW * sheetH);
  renderLegend(setColorMap, setCounts);
  renderErrorList(normErrors);
  renderDefectList();
  renderGrainlineList(normIn);
  updateOutputPreview();
  updateHitlBar();
}

function showTooltip(evt, placement, area, errEntries) {
  const errHtml = errEntries?.length
    ? `<div class="tt-error">⚠ ${errEntries.map((e) => e.reason || "Vi phạm").join("; ")}</div>`
    : "";
  const dimInfo = placement.shape === "circle"
    ? `r = ${Number(placement.radius).toFixed(2)} mm`
    : `${(placement.polygon ?? []).length} đỉnh`;

  els.tooltip.innerHTML = `
    <div class="tt-title">${placement.id}</div>
    <div>set_id: <b>${placement.set_id}</b> · piece_id: <b>${placement.piece_id ?? placement.id}</b></div>
    <div>Hình: ${placement.shape} (${dimInfo})</div>
    <div>Diện tích: ${area.toFixed(2)} mm²</div>
    <div>Xoay: ${normalizeAngleDeg(state.pieceAngles.get(placement.id) ?? placement.rotation_deg ?? 0).toFixed(1)}° · Lật: ${placement.mirrored ? "Có" : "Không"}</div>
    ${errHtml}
  `;
  els.tooltip.classList.add("visible");
  moveTooltip(evt);
}

function moveTooltip(evt) {
  const rect = els.stage.getBoundingClientRect();
  const x = Math.min(rect.width - 240, Math.max(8, evt.clientX - rect.left + 14));
  const y = Math.min(rect.height - 130, Math.max(8, evt.clientY - rect.top + 14));
  els.tooltip.style.left = `${x}px`;
  els.tooltip.style.top = `${y}px`;
}

function hideTooltip() {
  els.tooltip.classList.remove("visible");
}

function updateMetrics(normIn, normOut, usedArea, sheetArea) {
  const count = normOut.placements.length;
  els.n.textContent = String(count);
  els.area.textContent = `${usedArea.toLocaleString("en-US", { maximumFractionDigits: 2 })} mm²`;
  els.util.textContent = sheetArea > 0 ? `${((usedArea / sheetArea) * 100).toFixed(2)} %` : "–";

  const pieceTypes = normIn.pieces.length;
  const suffix = I18N[state.lang].typesSuffix;
  els.pieceTypeCount.textContent = `${pieceTypes} ${suffix}`;
  els.btnClear.disabled = count === 0;
}

function renderLegend(setColorMap, setCounts) {
  els.setLegend.replaceChildren();
  if (setColorMap.size === 0) {
    const empty = document.createElement("span");
    empty.className = "empty-note";
    empty.textContent = I18N[state.lang].emptyPieces;
    els.setLegend.appendChild(empty);
    return;
  }
  for (const [setId, color] of setColorMap.entries()) {
    const chip = document.createElement("span");
    chip.className = "legend-chip";
    const swatch = document.createElement("span");
    swatch.className = "legend-swatch";
    swatch.style.background = color.fill;
    swatch.style.borderColor = color.stroke;
    const text = document.createElement("span");
    text.textContent = `${setId} (${setCounts.get(setId) ?? 0})`;
    chip.append(swatch, text);
    els.setLegend.appendChild(chip);
  }
}

function renderErrorList(normErrors) {
  els.errorList.replaceChildren();

  // Deduplicate pair entries for cleaner list
  const items = [];
  const seenPairs = new Set();
  for (const err of normErrors) {
    if (Array.isArray(err.pair) && err.pair.length >= 2) {
      const key = `${[...err.pair].sort().join("|")}|${err.reason}`;
      if (seenPairs.has(key)) continue;
      seenPairs.add(key);
      items.push({ ids: err.pair, title: `${err.pair[0]} ↔ ${err.pair[1]}`, reason: err.reason });
    } else {
      items.push({ ids: [err.id], title: err.id, reason: err.reason });
    }
  }

  els.violationCount.textContent = String(items.length);
  els.violationCount.className = items.length > 0 ? "badge wa" : "badge ok";
  els.btnViolations.classList.toggle("has-errors", items.length > 0);

  if (items.length === 0) {
    const empty = document.createElement("span");
    empty.className = "empty-note";
    empty.textContent = I18N[state.lang].noErrors;
    els.errorList.appendChild(empty);
    return;
  }

  for (const item of items) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "error-item";
    const idEl = document.createElement("span");
    idEl.className = "error-item-id";
    idEl.textContent = item.title;
    const reasonEl = document.createElement("span");
    reasonEl.className = "error-item-reason";
    reasonEl.textContent = item.reason || "Vi phạm ràng buộc";
    btn.append(idEl, reasonEl);
    btn.addEventListener("click", () => focusOnPieceIds(item.ids));
    els.errorList.appendChild(btn);
  }
}

function updateOutputPreview() {
  if (!state.normalizedOutput?.placements?.length) {
    els.outputJson.textContent = '{ "placements": [] }';
    return;
  }
  els.outputJson.textContent = buildCleanOutputJson(state.normalizedOutput, 9, state.schemaMode);
}

/* ── Defect Zones, Grainline, ESG/ROI & Client DXF Fallback ────────── */
function setDrawingDefectMode(enabled) {
  state.drawingDefectMode = Boolean(enabled);
  state.defectDraft = null;
  els.stage.classList.toggle("drawing-defect", state.drawingDefectMode);
  const label = state.drawingDefectMode ? I18N[state.lang].drawingDefectBtn : I18N[state.lang].drawDefectBtn;
  els.btnDrawDefect.textContent = label;
  els.btnDrawDefectSide.textContent = label;
  els.btnDrawDefect.classList.toggle("active-tool", state.drawingDefectMode);
  els.btnDrawDefectSide.classList.toggle("active-tool", state.drawingDefectMode);
}

function renderDefectList() {
  els.defectCount.textContent = String(state.defects.length);
  els.btnClearDefects.disabled = state.defects.length === 0;
  els.defectList.replaceChildren();

  if (state.defects.length === 0) {
    const empty = document.createElement("span");
    empty.className = "empty-note";
    empty.textContent = I18N[state.lang].noDefects;
    els.defectList.appendChild(empty);
    return;
  }

  state.defects.forEach((d, idx) => {
    const row = document.createElement("div");
    row.className = "constraint-row";

    const lbl = document.createElement("label");
    const cb = document.createElement("input");
    cb.type = "checkbox";
    cb.checked = d.enabled !== false;
    cb.addEventListener("change", () => {
      d.enabled = cb.checked;
      runRealtimeValidationAndRender();
    });
    const info = document.createElement("span");
    info.innerHTML = `<span class="constraint-name">${d.id}</span> <span class="constraint-meta">${Math.round(d.width)}×${Math.round(d.height)}</span>`;
    lbl.append(cb, info);

    const delBtn = document.createElement("button");
    delBtn.type = "button";
    delBtn.className = "btn btn-xs btn-danger-soft";
    delBtn.textContent = "×";
    delBtn.title = "Xóa vùng lỗi";
    delBtn.addEventListener("click", () => {
      state.defects.splice(idx, 1);
      runRealtimeValidationAndRender();
    });

    row.append(lbl, delBtn);
    els.defectList.appendChild(row);
  });
}

function renderGrainlineList(normIn) {
  els.grainlineList.replaceChildren();
  const polyPieces = (normIn?.pieces ?? []).filter((p) => p.shape !== "circle");
  if (polyPieces.length === 0) {
    const empty = document.createElement("span");
    empty.className = "empty-note";
    empty.textContent = I18N[state.lang].emptyPieces;
    els.grainlineList.appendChild(empty);
    return;
  }

  const options = state.lang === "vi"
    ? [
        ["free", "Tự do (0–360°)"],
        ["0_180", "Chỉ 0° / 180°"],
        ["0_90_180_270", "Chỉ 0/90/180/270°"],
        ["fixed_0", "Khóa 0°"],
      ]
    : [
        ["free", "Free (0–360°)"],
        ["0_180", "0° / 180° only"],
        ["0_90_180_270", "90° steps only"],
        ["fixed_0", "Lock 0°"],
      ];

  for (const piece of polyPieces) {
    const pid = String(piece.piece_id ?? piece.id);
    const row = document.createElement("div");
    row.className = "constraint-row";

    const name = document.createElement("span");
    name.className = "constraint-name";
    name.textContent = pid;

    const sel = document.createElement("select");
    sel.className = "select-input grain-select";
    for (const [val, text] of options) {
      const opt = document.createElement("option");
      opt.value = val;
      opt.textContent = text;
      sel.appendChild(opt);
    }
    sel.value = state.grainRules.get(pid) ?? "free";
    sel.addEventListener("change", () => {
      state.grainRules.set(pid, sel.value);
      runRealtimeValidationAndRender();
    });

    row.append(name, sel);
    els.grainlineList.appendChild(row);
  }
}

function formatVnd(amount) {
  if (amount >= 1e9) return `${(amount / 1e9).toFixed(2)} tỷ ₫`;
  if (amount >= 1e6) return `${(amount / 1e6).toFixed(2)} tr ₫`;
  return `${Math.round(amount).toLocaleString("en-US")} ₫`;
}

function updateEsgPanel(usedAreaMm2, sheetAreaMm2) {
  const sheetAreaM2 = Math.max(0, sheetAreaMm2) / 1e6;
  const usedAreaM2 = Math.max(0, usedAreaMm2) / 1e6;
  const actualUtilPct = sheetAreaM2 > 0 ? (usedAreaM2 / sheetAreaM2) * 100 : 0;

  const pricePerM2 = Math.max(0, Number(els.esgPrice?.value) || 0);
  const baselinePct = Math.max(1, Math.min(99, Number(els.esgBaseline?.value) || 65));
  const co2Factor = Math.max(0, Number(els.esgCo2Factor?.value) || 0);
  const sheetsPerMonth = Math.max(1, Number(els.esgSheets?.value) || 1);

  const gainPct = actualUtilPct - baselinePct;
  const savedPerSheetM2 = actualUtilPct > baselinePct
    ? Math.max(0, usedAreaM2 / (baselinePct / 100) - sheetAreaM2)
    : 0;
  const savedMonthM2 = savedPerSheetM2 * sheetsPerMonth;
  const roiVnd = savedMonthM2 * pricePerM2;
  const co2SavedKg = savedMonthM2 * co2Factor;

  els.esgGain.textContent = `${gainPct >= 0 ? "+" : ""}${gainPct.toFixed(2)} %`;
  els.esgGain.className = gainPct >= 0 ? "esg-val ok" : "esg-val warn";
  els.esgSavedArea.textContent = `${savedMonthM2.toFixed(1)} m²`;
  els.esgRoi.textContent = formatVnd(roiVnd);
  els.esgCo2Saved.textContent = `${co2SavedKg.toFixed(1)} kg`;
}

function buildClientDxf(normIn, normOut, defects) {
  const w = normIn?.sheet?.width ?? DEFAULT_SHEET.width;
  const h = normIn?.sheet?.height ?? DEFAULT_SHEET.height;
  const out = [];
  const pair = (c, v) => { out.push(String(c).padStart(3, " "), String(v)); };
  const poly = (layer, pts) => {
    if (!pts || pts.length < 2) return;
    pair(0, "POLYLINE"); pair(8, layer); pair(66, 1); pair(10, "0.0"); pair(20, "0.0"); pair(30, "0.0"); pair(70, 1);
    for (const [x, y] of pts) {
      pair(0, "VERTEX"); pair(8, layer); pair(10, Number(x).toFixed(6)); pair(20, Number(y).toFixed(6)); pair(30, "0.0");
    }
    pair(0, "SEQEND"); pair(8, layer);
  };
  pair(0, "SECTION"); pair(2, "HEADER"); pair(9, "$ACADVER"); pair(1, "AC1009"); pair(9, "$INSUNITS"); pair(70, 4); pair(0, "ENDSEC");
  pair(0, "SECTION"); pair(2, "ENTITIES");
  poly("SHEET_BOUNDARY", [[0, 0], [w, 0], [w, h], [0, h]]);
  for (const d of defects ?? []) {
    if (d.enabled === false || d.width <= 0 || d.height <= 0) continue;
    poly("DEFECT_ZONES", [[d.x, d.y], [d.x + d.width, d.y], [d.x + d.width, d.y + d.height], [d.x, d.y + d.height]]);
  }
  for (const p of normOut?.placements ?? []) {
    const layer = `SET_${String(p.set_id ?? "default").replace(/[^A-Za-z0-9_-]/g, "_")}`;
    if (p.shape === "circle") {
      const [cx, cy] = p.center ?? [0, 0];
      const r = Number(p.radius) || 0;
      if (r > 0) {
        pair(0, "CIRCLE"); pair(8, layer); pair(10, cx.toFixed(6)); pair(20, cy.toFixed(6)); pair(30, "0.0"); pair(40, r.toFixed(6));
      }
    } else {
      poly(layer, p.polygon);
    }
  }
  pair(0, "ENDSEC"); pair(0, "EOF");
  return `${out.join("\n")}\n`;
}

function setStatus(kind, text) {
  els.status.textContent = text;
  els.status.className = kind ? `status-pill ${kind}` : "status-pill";
}

function setCheckResult(status, logText, runtimeS = null, modeTag = "") {
  els.check.textContent = status || "–";
  els.check.className = status === "OK" ? "metric-value ok" : status === "WA" ? "metric-value wa" : "metric-value";
  els.log.textContent = logText || "–";
  if (runtimeS !== null && runtimeS !== undefined) {
    els.runtime.textContent = `${Number(runtimeS).toFixed(4).replace(/\.?0+$/, (m) => (m.startsWith(".") ? ".00" : ""))} s`;
    if (Number(runtimeS) >= 0.01 || Number(runtimeS) === 0) {
      els.runtime.textContent = `${Number(runtimeS).toFixed(2)} s`;
    } else {
      els.runtime.textContent = `${(Number(runtimeS) * 1000).toFixed(1)} ms`;
    }
  }
  const baseLabel = status || I18N[state.lang].ready;
  const pillText = modeTag ? `${baseLabel} · ${modeTag}` : baseLabel;
  setStatus(status === "OK" ? "ok" : status === "WA" ? "wa" : "", pillText);
}

function applyBackendResponse(data, fallbackInput, fallbackElapsedS) {
  const rawIn = data.input ?? fallbackInput ?? {};
  const rawOut = data.output ?? { placements: [] };
  const normIn = normalizeInput(rawIn);
  const normOut = normalizeOutput(rawOut, normIn);
  const knownIds = new Set(normOut.placements.map((p) => p.id));
  const errors = data.check_status === "OK"
    ? []
    : normalizeErrors(data.errors ?? [], data.check_log ?? "", knownIds);

  state.rawInput = rawIn;
  state.rawOutput = rawOut;
  resetEditHistory(state.rawOutput);
  const elapsed = data.runtime_s ?? fallbackElapsedS;
  const modeMap = { solver: "Solver", mock: "Mock", inspect: "Inspect" };
  const modeTag = modeMap[data.mode] ?? "";

  render(state.rawInput, state.rawOutput, errors);
  setCheckResult(data.check_status, data.check_log, elapsed, modeTag);
}

async function inspectViaBackend(parsedIn, parsedOut, outputFileObj = null) {
  const started = performance.now();
  try {
    let res;
    if (outputFileObj) {
      const body = new FormData();
      const inputBlob = new File([JSON.stringify(parsedIn)], "input.json", { type: "application/json" });
      body.append("input_file", inputBlob);
      body.append("output_file", outputFileObj);
      res = await fetch("/api/inspect", { method: "POST", body });
    } else {
      res = await fetch("/api/inspect-json", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ input: parsedIn, output: parsedOut }),
      });
    }
    if (!res.ok) throw new Error(`${res.status} ${await res.text()}`);
    const data = await res.json();
    applyBackendResponse(data, parsedIn, (performance.now() - started) / 1000);
    return true;
  } catch {
    const normIn = normalizeInput(parsedIn);
    const normOut = normalizeOutput(parsedOut, normIn);
    const res = quickValidate(normIn, normOut);
    state.rawInput = parsedIn;
    state.rawOutput = parsedOut;
    render(parsedIn, parsedOut, res.errors);
    setCheckResult(res.status, res.log, (performance.now() - started) / 1000, "Local");
    return false;
  }
}

/* ── Load Preset / Parse Input ──────────────────────────────────────── */
function populatePresets() {
  els.presetSelect.replaceChildren();
  for (const preset of Object.values(MOCK_PRESETS)) {
    const opt = document.createElement("option");
    opt.value = preset.id;
    opt.textContent = state.lang === "vi" ? preset.labelVi : preset.labelEn;
    els.presetSelect.appendChild(opt);
  }
}

function loadPreset(presetId) {
  const preset = MOCK_PRESETS[presetId];
  if (!preset) return;
  state.rawInput = structuredClone(preset.input);
  state.rawOutput = structuredClone(preset.output);
  state.schemaMode = preset.schemaMode;
  state.focusedIds.clear();
  resetEditHistory(state.rawOutput);

  els.inputJson.value = JSON.stringify(preset.input, null, 2);
  render(state.rawInput, state.rawOutput, preset.errors);
  setCheckResult(preset.check_status, preset.check_log, preset.runtime_s);
  resetCamera();
}

function parseInputEditor() {
  try {
    const parsed = JSON.parse(els.inputJson.value);
    state.rawInput = parsed;
    state.schemaMode = parsed.L !== undefined || parsed.W !== undefined ? "btc" : "legacy";
    return parsed;
  } catch (err) {
    setStatus("wa", "JSON đầu vào lỗi cú pháp");
    els.log.textContent = String(err);
    return null;
  }
}

/** Tạo bố trí xem trước nhanh từ input JSON khi bấm "＋ Thêm cả bộ" */
function addFullSetFromInput() {
  const parsed = parseInputEditor();
  if (!parsed) return;
  const normIn = normalizeInput(parsed);
  const existing = state.normalizedOutput?.placements ?? [];
  const nextSetNum = new Set(existing.map((p) => String(p.set_id))).size + 1;

  // Simple shelf preview offset so user sees pieces immediately on canvas
  let cursorX = 20;
  let cursorY = 20 + (nextSetNum - 1) * 440;
  const added = [];

  for (const piece of normIn.pieces) {
    const qty = piece.quantity ?? 1;
    for (let q = 0; q < qty; q += 1) {
      if (piece.shape === "circle") {
        const r = Number(piece.radius) || 50;
        if (cursorX + 2 * r > normIn.sheet.width - 20) {
          cursorX = 20;
          cursorY += 2 * r + 40;
        }
        added.push({
          set_id: nextSetNum,
          piece_id: piece.piece_id ?? piece.id,
          shape: "circle",
          center: [cursorX + r, cursorY + r],
          radius: r,
        });
        cursorX += 2 * r + 20;
      } else {
        const b = getPlacementBounds(piece);
        const w = Math.max(10, b.maxX - b.minX);
        const h = Math.max(10, b.maxY - b.minY);
        if (cursorX + w > normIn.sheet.width - 20) {
          cursorX = 20;
          cursorY += h + 40;
        }
        const dx = cursorX - b.minX;
        const dy = cursorY - b.minY;
        added.push({
          set_id: nextSetNum,
          piece_id: piece.piece_id ?? piece.id,
          shape: "polygon",
          vertices: piece.polygon.map(([x, y]) => [x + dx, y + dy]),
        });
        cursorX += w + 20;
      }
    }
  }

  pushUndoSnapshot(state.rawOutput);
  const combined = { placements: [...(state.rawOutput?.placements ?? []), ...added] };
  state.rawOutput = combined;
  const normOut = normalizeOutput(combined, normIn);
  const res = quickValidate(normIn, normOut);
  render(parsed, combined, res.errors);
  setCheckResult(res.status, res.log, 0.01);
}

/* ── Language & Modals ──────────────────────────────────────────────── */
function applyLanguage(lang) {
  state.lang = lang;
  els.langVi.classList.toggle("active", lang === "vi");
  els.langEn.classList.toggle("active", lang === "en");

  const dict = I18N[lang];
  for (const node of document.querySelectorAll("[data-i18n]")) {
    const key = node.getAttribute("data-i18n");
    if (dict[key]) node.textContent = dict[key];
  }
  const currentPreset = els.presetSelect.value;
  populatePresets();
  if (currentPreset) els.presetSelect.value = currentPreset;
  if (state.normalizedInput && state.normalizedOutput) {
    updateMetrics(
      state.normalizedInput,
      state.normalizedOutput,
      state.normalizedOutput.placements.reduce((acc, p) => acc + computePieceArea(p), 0),
      state.sheetW * state.sheetH,
    );
    updateEsgPanel(state.lastUsedArea, state.lastSheetArea);
    renderDefectList();
    renderGrainlineList(state.normalizedInput);
    setDrawingDefectMode(state.drawingDefectMode);
    updateHitlBar();
  }
}

function toggleModal(id, open) {
  const modal = document.getElementById(id);
  if (modal) modal.classList.toggle("open", open);
}

/* ── Event Wiring ───────────────────────────────────────────────────── */
els.presetSelect.addEventListener("change", () => loadPreset(els.presetSelect.value));

els.btnOpenInput.addEventListener("click", () => els.file.click());
els.file.addEventListener("change", async () => {
  const f = els.file.files?.[0];
  if (!f) return;
  try {
    const text = await f.text();
    const parsed = JSON.parse(text);
    els.inputJson.value = JSON.stringify(parsed, null, 2);
    state.rawInput = parsed;
    state.schemaMode = parsed.L !== undefined || parsed.W !== undefined ? "btc" : "legacy";
    const normIn = normalizeInput(parsed);
    const normOut = normalizeOutput(state.rawOutput ?? { placements: [] }, normIn);
    const res = quickValidate(normIn, normOut);
    render(parsed, state.rawOutput ?? { placements: [] }, res.errors);
    setCheckResult(res.status, res.log, 0.0);
    resetCamera();
  } catch (err) {
    setStatus("wa", "Lỗi đọc JSON");
    els.log.textContent = String(err);
  }
});

els.btnImportOutput.addEventListener("click", () => els.outputFile.click());
els.outputFile.addEventListener("change", async () => {
  const f = els.outputFile.files?.[0];
  if (!f) return;
  try {
    const parsedOut = JSON.parse(await f.text());
    const parsedIn = parseInputEditor() ?? state.rawInput ?? {};
    await inspectViaBackend(parsedIn, parsedOut, f);
  } catch (err) {
    setStatus("wa", "Lỗi đọc output.json");
    els.log.textContent = String(err);
  } finally {
    els.outputFile.value = "";
  }
});

els.btnDownloadOutput.addEventListener("click", async () => {
  const rawOut = state.rawOutput ?? { placements: [] };
  let blob = null;
  try {
    const res = await fetch("/api/export", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        input: state.rawInput ?? {},
        output: rawOut,
        precision: 9,
        schema_mode: state.schemaMode,
      }),
    });
    if (res.ok) {
      blob = await res.blob();
    }
  } catch {
    blob = null;
  }

  if (!blob) {
    const content = buildCleanOutputJson(state.normalizedOutput ?? { placements: [] }, 9, state.schemaMode);
    blob = new Blob([content], { type: "application/json;charset=utf-8" });
  }

  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = "output.json";
  a.click();
  URL.revokeObjectURL(url);
});

els.btnExportDxf.addEventListener("click", async () => {
  const rawOut = state.rawOutput ?? { placements: [] };
  let blob = null;
  try {
    const res = await fetch("/api/export-dxf", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        input: state.rawInput ?? {},
        output: rawOut,
        defects: state.defects,
      }),
    });
    if (res.ok) {
      blob = await res.blob();
    }
  } catch {
    blob = null;
  }

  if (!blob) {
    const dxfContent = buildClientDxf(state.normalizedInput, state.normalizedOutput, state.defects);
    blob = new Blob([dxfContent], { type: "application/dxf;charset=utf-8" });
  }

  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = "nesting_layout.dxf";
  a.click();
  URL.revokeObjectURL(url);
});

els.btnDrawDefect.addEventListener("click", () => setDrawingDefectMode(!state.drawingDefectMode));
els.btnDrawDefectSide.addEventListener("click", () => setDrawingDefectMode(!state.drawingDefectMode));
els.btnClearDefects.addEventListener("click", () => {
  state.defects = [];
  setDrawingDefectMode(false);
  runRealtimeValidationAndRender();
});

for (const inputEl of [els.esgPrice, els.esgBaseline, els.esgCo2Factor, els.esgSheets]) {
  inputEl.addEventListener("input", () => updateEsgPanel(state.lastUsedArea, state.lastSheetArea));
}

els.btnAddSet.addEventListener("click", addFullSetFromInput);

els.btnClear.addEventListener("click", () => {
  state.rawOutput = { placements: [] };
  state.focusedIds.clear();
  resetEditHistory(state.rawOutput);
  render(state.rawInput ?? {}, state.rawOutput, []);
  setCheckResult("–", "Đã xóa toàn bộ mảnh trên tấm vải.", 0.0);
});

els.btnSubmit.addEventListener("click", async () => {
  const parsedIn = parseInputEditor();
  if (!parsedIn) return;
  await inspectViaBackend(parsedIn, state.rawOutput ?? { placements: [] });
});

els.btnViolations.addEventListener("click", () => {
  if (state.errors.length > 0) {
    const first = state.errors[0];
    focusOnPieceIds(Array.isArray(first.pair) ? first.pair : [first.id]);
    els.errorList.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }
});

// Sheet dimension inputs (L, W)
function updateSheetDimensions() {
  const newL = Math.max(100, Number(els.sheetL.value) || DEFAULT_SHEET.width);
  const newW = Math.max(100, Number(els.sheetW.value) || DEFAULT_SHEET.height);
  if (!state.rawInput) state.rawInput = {};
  if (state.rawInput.L !== undefined || state.rawInput.W !== undefined) {
    state.rawInput.L = newL;
    state.rawInput.W = newW;
  } else {
    state.rawInput.sheet = { ...(state.rawInput.sheet ?? {}), width: newL, height: newW };
  }
  els.inputJson.value = JSON.stringify(state.rawInput, null, 2);
  const normIn = normalizeInput(state.rawInput);
  const normOut = normalizeOutput(state.rawOutput ?? { placements: [] }, normIn);
  const res = quickValidate(normIn, normOut);
  render(state.rawInput, state.rawOutput ?? { placements: [] }, res.errors);
  setCheckResult(res.status, res.log);
}

els.sheetL.addEventListener("change", updateSheetDimensions);
els.sheetW.addEventListener("change", updateSheetDimensions);

// Visual toggles
els.stroke.addEventListener("change", () => render(state.rawInput ?? {}, state.rawOutput ?? {}, state.errors));
els.toggleInflate.addEventListener("change", () => render(state.rawInput ?? {}, state.rawOutput ?? {}, state.errors));
els.toggleGrid.addEventListener("change", () => render(state.rawInput ?? {}, state.rawOutput ?? {}, state.errors));

// Zoom & Pan controls
els.btnCenter.addEventListener("click", resetCamera);
els.btnZoomIn.addEventListener("click", () => {
  zoomToPercent(getCurrentZoomPercent() * 1.25);
});
els.btnZoomOut.addEventListener("click", () => {
  zoomToPercent(getCurrentZoomPercent() / 1.25);
});
els.zoomSlider.addEventListener("input", () => zoomToPercent(Number(els.zoomSlider.value)));

els.stage.addEventListener("wheel", (evt) => {
  evt.preventDefault();
  const pt = clientToSvgPoint(evt.clientX, evt.clientY);
  const cur = getCurrentZoomPercent();
  // Chuẩn hóa deltaY (pixel vs line) và giảm độ nhạy mượt cho chuột & touchpad
  const rawDelta = evt.deltaMode === 1 ? evt.deltaY * 16 : evt.deltaY;
  const clampedDelta = Math.max(-100, Math.min(100, rawDelta));
  const factor = Math.exp(-clampedDelta * 0.0012);
  zoomToPercent(cur * factor, pt.x, pt.ySvg);
}, { passive: false });

els.stage.addEventListener("mousedown", (evt) => {
  if (evt.button !== 0 || state.drag) return;
  if (state.drawingDefectMode) {
    const startFabric = clientToFabricPoint(evt.clientX, evt.clientY);
    state.defectDraft = { startFabric, curFabric: startFabric };
    return;
  }
  state.panning = true;
  state.panMoved = false;
  state.panStartClient = { x: evt.clientX, y: evt.clientY };
  state.panStartViewBox = { ...state.viewBox };
  els.stage.classList.add("panning");
});

function processDragFrame() {
  state.rafId = null;
  const evt = state.pendingMoveEvent;
  const drag = state.drag;
  if (!evt || !drag) return;

  const curFabric = clientToFabricPoint(evt.clientX, evt.clientY);

  if (drag.mode === "move") {
    let dx = curFabric.x - drag.startFabric.x;
    let dy = curFabric.y - drag.startFabric.y;
    if (evt.shiftKey) {
      dx = Math.round(dx / 5) * 5;
      dy = Math.round(dy / 5) * 5;
    }
    if (Math.hypot(dx, dy) > 0.05) {
      drag.moved = true;
      applyTranslationToPlacement(drag.index, drag.startSnapshot, dx, dy);
      runRealtimeValidationAndRender();
      els.cursorCoords.textContent = `${drag.pieceId} · ΔX: ${dx >= 0 ? "+" : ""}${dx.toFixed(1)} mm | ΔY: ${dy >= 0 ? "+" : ""}${dy.toFixed(1)} mm${evt.shiftKey ? " (snap 5mm)" : ""}`;
    }
  } else if (drag.mode === "rotate") {
    const curAngleDeg = (Math.atan2(curFabric.y - drag.pivot.y, curFabric.x - drag.pivot.x) * 180) / Math.PI;
    // Kéo cùng chiều kim đồng hồ => góc tăng dương [0°, 360°)
    let deltaDeg = drag.startAngleDeg - curAngleDeg;
    if (evt.shiftKey) {
      deltaDeg = Math.round(deltaDeg / 15) * 15;
    }
    if (Math.abs(deltaDeg) > 0.05) {
      drag.moved = true;
      applyRotationToPlacement(drag.index, drag.startSnapshot, deltaDeg, drag.pivot.x, drag.pivot.y);
      runRealtimeValidationAndRender();
      const totalDeg = normalizeAngleDeg((drag.startSnapshot.rotation_deg ?? 0) + deltaDeg);
      els.cursorCoords.textContent = `${drag.pieceId} · Xoay: ${totalDeg.toFixed(1)}°${evt.shiftKey ? " (snap 15°)" : ""}`;
    }
  }
}

window.addEventListener("mousemove", (evt) => {
  if (state.defectDraft) {
    state.defectDraft.curFabric = clientToFabricPoint(evt.clientX, evt.clientY);
    const w = Math.abs(state.defectDraft.curFabric.x - state.defectDraft.startFabric.x);
    const h = Math.abs(state.defectDraft.curFabric.y - state.defectDraft.startFabric.y);
    els.cursorCoords.textContent = `Vùng lỗi: ${w.toFixed(0)} × ${h.toFixed(0)} mm`;
    render(state.rawInput ?? {}, state.rawOutput ?? { placements: [] }, state.errors);
    return;
  }

  if (state.drag) {
    state.pendingMoveEvent = evt;
    if (state.rafId === null) {
      state.rafId = requestAnimationFrame(processDragFrame);
    }
    return;
  }

  const pt = clientToSvgPoint(evt.clientX, evt.clientY);
  // Convert SVG Y back to bottom-left Y using toSvgY (involution: toSvgY(toSvgY(y, H), H) === y)
  const yFabric = toSvgY(pt.ySvg, state.sheetH);
  if (evt.target === els.canvas || els.canvas.contains(evt.target)) {
    els.cursorCoords.textContent = `X: ${pt.x.toFixed(1)} mm | Y: ${yFabric.toFixed(1)} mm (gốc dưới-trái)`;
  }

  if (!state.panning || !state.panStartClient || !state.panStartViewBox) return;
  const rect = els.canvas.getBoundingClientRect();
  if (!rect.width || !rect.height) return;
  if (Math.hypot(evt.clientX - state.panStartClient.x, evt.clientY - state.panStartClient.y) > 3) {
    state.panMoved = true;
  }
  const scale = Math.min(rect.width / state.panStartViewBox.w, rect.height / state.panStartViewBox.h);
  const dx = (evt.clientX - state.panStartClient.x) / scale;
  const dy = (evt.clientY - state.panStartClient.y) / scale;
  state.viewBox.x = state.panStartViewBox.x - dx;
  state.viewBox.y = state.panStartViewBox.y - dy;
  applyViewBox();
});

window.addEventListener("mouseup", () => {
  if (state.defectDraft) {
    const { startFabric, curFabric } = state.defectDraft;
    state.defectDraft = null;
    const x1 = Math.max(0, Math.min(state.sheetW, Math.min(startFabric.x, curFabric.x)));
    const y1 = Math.max(0, Math.min(state.sheetH, Math.min(startFabric.y, curFabric.y)));
    const x2 = Math.max(0, Math.min(state.sheetW, Math.max(startFabric.x, curFabric.x)));
    const y2 = Math.max(0, Math.min(state.sheetH, Math.max(startFabric.y, curFabric.y)));
    const w = x2 - x1;
    const h = y2 - y1;
    if (w >= 10 && h >= 10) {
      const nextNum = state.defects.length + 1;
      state.defects.push({
        id: `DEFECT_${nextNum}`,
        x: Number(x1.toFixed(2)),
        y: Number(y1.toFixed(2)),
        width: Number(w.toFixed(2)),
        height: Number(h.toFixed(2)),
        enabled: true,
      });
      setDrawingDefectMode(false);
      runRealtimeValidationAndRender();
    } else {
      render(state.rawInput ?? {}, state.rawOutput ?? { placements: [] }, state.errors);
    }
    return;
  }

  if (state.drag) {
    if (state.rafId !== null) {
      cancelAnimationFrame(state.rafId);
      processDragFrame();
    }
    const finished = state.drag;
    state.drag = null;
    state.pendingMoveEvent = null;
    els.stage.classList.remove("dragging-piece", "rotating-piece");
    if (finished.moved) {
      pushUndoSnapshot(finished.preDragRawOutput, finished.preDragAngles);
      runRealtimeValidationAndRender();
    }
    return;
  }

  if (!state.panning) return;
  const clickedBackground = !state.panMoved;
  state.panning = false;
  els.stage.classList.remove("panning");
  if (clickedBackground && state.selectedId) {
    state.selectedId = null;
    render(state.rawInput ?? {}, state.rawOutput ?? { placements: [] }, state.errors);
  }
});

// Human-in-the-loop Edit Bar buttons & Keyboard shortcuts
for (const btn of els.rotButtons) {
  btn.addEventListener("click", () => {
    const deg = Number(btn.dataset.rot);
    if (Number.isFinite(deg)) rotateSelectedBy(deg);
  });
}
els.btnMirror.addEventListener("click", mirrorSelected);
els.btnUndo.addEventListener("click", undoLastEdit);
els.btnResetLayout.addEventListener("click", resetManualEdits);

window.addEventListener("keydown", (evt) => {
  const tag = evt.target?.tagName;
  if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return;

  if ((evt.ctrlKey || evt.metaKey) && evt.key.toLowerCase() === "z") {
    if (state.undoStack.length > 0) {
      evt.preventDefault();
      undoLastEdit();
    }
    return;
  }

  if (!state.selectedId) return;

  if (evt.key === "Escape") {
    state.selectedId = null;
    render(state.rawInput ?? {}, state.rawOutput ?? { placements: [] }, state.errors);
    return;
  }

  const step = evt.shiftKey ? 10 : 1;
  if (evt.key === "ArrowLeft") {
    evt.preventDefault();
    nudgeSelectedBy(-step, 0);
  } else if (evt.key === "ArrowRight") {
    evt.preventDefault();
    nudgeSelectedBy(step, 0);
  } else if (evt.key === "ArrowUp") {
    evt.preventDefault();
    nudgeSelectedBy(0, step);
  } else if (evt.key === "ArrowDown") {
    evt.preventDefault();
    nudgeSelectedBy(0, -step);
  } else if (evt.key.toLowerCase() === "q") {
    evt.preventDefault();
    rotateSelectedBy(evt.shiftKey ? -15 : -1);
  } else if (evt.key.toLowerCase() === "e") {
    evt.preventDefault();
    rotateSelectedBy(evt.shiftKey ? 15 : 1);
  } else if (evt.key.toLowerCase() === "r") {
    evt.preventDefault();
    rotateSelectedBy(90);
  }
});

// Backend /api/run integration (Phase 2 Mock Fallback & Phase 5 Solver CLI)
els.run.addEventListener("click", async () => {
  const parsedIn = parseInputEditor();
  if (!parsedIn) return;

  els.run.disabled = true;
  setStatus("", I18N[state.lang].running);
  const started = performance.now();

  try {
    const body = new FormData();
    const activeName = `${els.presetSelect.value || "input"}_input.json`;
    const file = new File([JSON.stringify(parsedIn)], activeName, { type: "application/json" });
    body.append("input_file", file);

    const res = await fetch("/api/run", { method: "POST", body });
    if (!res.ok) throw new Error(`${res.status} ${await res.text()}`);

    const data = await res.json();
    applyBackendResponse(data, parsedIn, (performance.now() - started) / 1000);
  } catch (err) {
    setStatus("wa", "Lỗi kết nối Backend");
    els.log.textContent = `${err}\n\nGợi ý: Kiểm tra server FastAPI đang chạy, hoặc dùng nút "Nộp" / "Nạp bố trí" ở chế độ cục bộ.`;
  } finally {
    els.run.disabled = false;
  }
});

async function checkBackendHealth() {
  try {
    const res = await fetch("/api/health");
    if (!res.ok) return;
    const info = await res.json();
    els.run.title = info.solver_available
      ? `Solver sẵn sàng: ${info.solver_path}`
      : `Chế độ Mock Fallback (chưa có ${info.solver_path})`;
  } catch {
    // Chạy tĩnh không có backend vẫn hoạt động bình thường
  }
}

// Modals & Language
els.btnRules.addEventListener("click", () => toggleModal("modal-rules", true));
els.btnControls.addEventListener("click", () => toggleModal("modal-controls", true));
for (const btn of document.querySelectorAll("[data-close-modal]")) {
  btn.addEventListener("click", () => toggleModal(btn.getAttribute("data-close-modal"), false));
}
for (const backdrop of document.querySelectorAll(".modal-backdrop")) {
  backdrop.addEventListener("click", (evt) => {
    if (evt.target === backdrop) backdrop.classList.remove("open");
  });
}
els.langVi.addEventListener("click", () => applyLanguage("vi"));
els.langEn.addEventListener("click", () => applyLanguage("en"));

// Boot with official BTC mock preset
populatePresets();
els.presetSelect.value = "case_btc_ok";
loadPreset("case_btc_ok");
checkBackendHealth();
