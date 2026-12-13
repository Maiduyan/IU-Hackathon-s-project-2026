// schema_adapter.js — TV4: Lớp Adapter / Normalizer chuẩn hóa JSON Schema phía Frontend.
// Tách biệt hoàn toàn SVG UI (visualizer.js) khỏi mọi thay đổi tên trường JSON từ TV1–TV3.
// Hỗ trợ đầy đủ cả Schema BTC thật (`L`, `W`, `quantity`, `(set_id, piece_id)`, `vertices`,
// circle `{set_id, piece_id, center}` tự tra ngược `radius`) lẫn schema nền.

export const DEFAULT_SHEET = Object.freeze({
  width: 6000,
  height: 1500,
  spacing: 1.0,
  inflateDelta: 0.505,
});

const PAIR_ERROR_RE = /^\s*(?:-\s*)?([A-Za-z0-9_.\-:#]+)\s*&\s*([A-Za-z0-9_.\-:#]+)\s*:\s*(.+)$/;
const SINGLE_ERROR_RE = /^\s*(?:-\s*)?([A-Za-z0-9_.\-:#]+)\s*:\s*(.+)$/;
const QUOTED_ID_RE = /["']([^"']+)["']/g;

function firstPresent(obj, keys, fallback = undefined) {
  if (!obj || typeof obj !== "object") return fallback;
  for (const key of keys) {
    if (obj[key] !== undefined && obj[key] !== null) {
      return obj[key];
    }
  }
  return fallback;
}

export function makePlacementId(setId, pieceId, occurrence = 0) {
  const base = `${setId}:${pieceId}`;
  return occurrence <= 0 ? base : `${base}#${occurrence}`;
}

export function normalizePoint(raw) {
  if (Array.isArray(raw) && raw.length >= 2) {
    return [Number(raw[0]) || 0, Number(raw[1]) || 0];
  }
  if (raw && typeof raw === "object") {
    const x = Number(firstPresent(raw, ["x", "X"], 0)) || 0;
    const y = Number(firstPresent(raw, ["y", "Y"], 0)) || 0;
    return [x, y];
  }
  return [0, 0];
}

export function normalizeSheet(rawInput = {}) {
  const sheetObj = firstPresent(rawInput, ["sheet", "board", "fabric", "canvas"], {});
  const src = sheetObj && typeof sheetObj === "object" ? sheetObj : {};

  const width = Number(
    firstPresent(
      src,
      ["width", "L", "w", "sheet_width"],
      firstPresent(rawInput, ["L", "sheet_width", "width"], DEFAULT_SHEET.width),
    ),
  ) || DEFAULT_SHEET.width;

  const height = Number(
    firstPresent(
      src,
      ["height", "W", "h", "sheet_height"],
      firstPresent(rawInput, ["W", "sheet_height", "height"], DEFAULT_SHEET.height),
    ),
  ) || DEFAULT_SHEET.height;

  const spacingRaw = firstPresent(
    src,
    ["spacing", "min_distance", "gap", "margin"],
    firstPresent(rawInput, ["spacing", "min_distance", "gap"], DEFAULT_SHEET.spacing),
  );
  const spacing = Number.isFinite(Number(spacingRaw)) ? Number(spacingRaw) : DEFAULT_SHEET.spacing;

  return { width, height, spacing };
}

function detectShape(rawItem) {
  const declared = String(firstPresent(rawItem, ["shape", "type", "geometry_type"], "")).trim().toLowerCase();
  if (declared === "circle" || declared === "disk" || declared === "round") return "circle";
  if (declared === "polygon" || declared === "poly") return "polygon";
  if (
    rawItem?.circle !== undefined
    || rawItem?.radius !== undefined
    || rawItem?.r !== undefined
    || rawItem?.center !== undefined
  ) {
    return "circle";
  }
  return "polygon";
}

function extractCircle(rawItem) {
  const circleObj = rawItem?.circle && typeof rawItem.circle === "object" ? rawItem.circle : rawItem;
  const rawCenter = firstPresent(circleObj, ["center", "origin", "pos", "position"]);
  const center = rawCenter !== undefined
    ? normalizePoint(rawCenter)
    : [
        Number(firstPresent(circleObj, ["cx", "x"], 0)) || 0,
        Number(firstPresent(circleObj, ["cy", "y"], 0)) || 0,
      ];
  const radius = Number(firstPresent(circleObj, ["radius", "r"], 0)) || 0;
  return { center, radius };
}

function extractPolygon(rawItem) {
  const rawPts = firstPresent(rawItem, ["vertices", "polygon", "points", "contour"], []);
  return Array.isArray(rawPts) ? rawPts.map(normalizePoint) : [];
}

export function normalizePiece(rawPiece = {}, index = 0) {
  const rawId = firstPresent(rawPiece, ["id", "piece_id", "name"], `piece_${index}`);
  const id = String(rawId);
  const set_id = firstPresent(rawPiece, ["set_id", "set", "group_id", "bundle_id"], "default");
  const quantity = Math.max(1, Number.parseInt(firstPresent(rawPiece, ["quantity", "qty", "count"], 1), 10) || 1);
  const shape = detectShape(rawPiece);

  const piece = {
    id,
    piece_id: rawId,
    set_id,
    quantity,
    shape,
    can_rotate: Boolean(firstPresent(rawPiece, ["can_rotate", "rotatable"], true)),
    can_mirror: Boolean(firstPresent(rawPiece, ["can_mirror", "mirrorable", "allow_flip"], false)),
  };

  const allowedRot = firstPresent(rawPiece, ["allowed_rotations", "grain_angles", "rotations"]);
  if (Array.isArray(allowedRot)) {
    piece.allowed_rotations = allowedRot.map(Number);
  }

  if (shape === "circle") {
    const { center, radius } = extractCircle(rawPiece);
    piece.center = center;
    piece.radius = radius;
    piece.polygon = [];
  } else {
    piece.polygon = extractPolygon(rawPiece);
    piece.center = null;
    piece.radius = null;
  }

  return piece;
}

export function normalizeInput(rawInput = {}) {
  const sheet = normalizeSheet(rawInput);
  const rawPieces = firstPresent(rawInput, ["pieces", "shapes", "items", "parts"], []);
  const pieces = Array.isArray(rawPieces) ? rawPieces.map((p, idx) => normalizePiece(p, idx)) : [];
  const rawDefects = firstPresent(rawInput, ["defects", "defect_zones", "forbidden_zones"], []);
  return {
    sheet,
    pieces,
    defects: Array.isArray(rawDefects) ? rawDefects : [],
  };
}

export function normalizePlacement(rawItem = {}, index = 0, pieceLookup = new Map(), pairCounts = new Map()) {
  const rawPieceId = firstPresent(rawItem, ["piece_id", "id", "name"], `piece_${index}`);
  const pieceIdStr = String(rawPieceId);
  const sourcePiece = pieceLookup.get(pieceIdStr) ?? {};

  const set_id = firstPresent(
    rawItem,
    ["set_id", "set", "group_id", "bundle_id"],
    sourcePiece.set_id ?? "default",
  );

  let id;
  if (rawItem.piece_id !== undefined && rawItem.id === undefined) {
    const pairKey = `${set_id}|${pieceIdStr}`;
    const occ = pairCounts.get(pairKey) ?? 0;
    pairCounts.set(pairKey, occ + 1);
    id = makePlacementId(set_id, rawPieceId, occ);
  } else {
    id = String(firstPresent(rawItem, ["id"], makePlacementId(set_id, rawPieceId)));
  }

  const hasShapeHint = [
    "shape", "type", "geometry_type", "circle", "radius", "r", "center", "vertices", "polygon", "points",
  ].some((k) => rawItem[k] !== undefined);
  const shape = hasShapeHint ? detectShape(rawItem) : (sourcePiece.shape ?? "polygon");

  const placement = {
    id,
    set_id,
    piece_id: rawPieceId,
    shape,
    mirrored: Boolean(firstPresent(rawItem, ["mirrored", "flipped", "is_mirrored"], false)),
    rotation_deg: Number(firstPresent(rawItem, ["rotation_deg", "rotation", "angle_deg", "angle"], 0)) || 0,
  };

  if (shape === "circle") {
    const { center, radius } = extractCircle(rawItem);
    placement.center = center;
    placement.radius = radius > 0 ? radius : (sourcePiece.radius ?? 0);
    placement.polygon = [];
  } else {
    placement.polygon = extractPolygon(rawItem);
    placement.center = null;
    placement.radius = null;
  }

  return placement;
}

export function normalizeOutput(rawOutput = {}, normalizedInput = null) {
  const pieceLookup = new Map();
  for (const piece of normalizedInput?.pieces ?? []) {
    pieceLookup.set(String(piece.id), piece);
  }
  const rawPlacements = firstPresent(rawOutput, ["placements", "solution", "placed", "items"], []);
  const pairCounts = new Map();
  const placements = Array.isArray(rawPlacements)
    ? rawPlacements.map((item, idx) => normalizePlacement(item, idx, pieceLookup, pairCounts))
    : [];
  return { placements };
}

export function computePieceArea(item) {
  if (!item) return 0;
  if (item.shape === "circle") {
    const r = Number(item.radius) || 0;
    return Math.PI * r * r;
  }
  const points = item.polygon ?? [];
  if (points.length < 3) return 0;
  let sum = 0;
  for (let i = 0; i < points.length; i += 1) {
    const [x1, y1] = points[i];
    const [x2, y2] = points[(i + 1) % points.length];
    sum += x1 * y2 - x2 * y1;
  }
  return Math.abs(sum) / 2;
}

export function normalizeErrors(rawErrors = [], checkLog = "", knownIds = null) {
  const result = [];
  const seen = new Set();

  const add = (id, reason = "", pair = null) => {
    if (!id) return;
    if (knownIds && !knownIds.has(id)) return;
    const key = `${id}|${reason}`;
    if (seen.has(key)) return;
    seen.add(key);
    const entry = { id, reason };
    if (pair) entry.pair = pair;
    result.push(entry);
  };

  if (Array.isArray(rawErrors)) {
    for (const err of rawErrors) {
      if (typeof err === "string") {
        add(err);
      } else if (err && typeof err === "object") {
        const errId = err.id !== undefined
          ? String(err.id)
          : (err.set_id !== undefined && err.piece_id !== undefined
            ? makePlacementId(err.set_id, err.piece_id, err.occurrence ?? 0)
            : "");
        if (errId) {
          add(errId, String(err.reason ?? ""), Array.isArray(err.pair) ? err.pair : null);
        }
      }
    }
  }

  if (typeof checkLog === "string" && checkLog.trim()) {
    for (const rawLine of checkLog.split(/\r?\n/)) {
      const line = rawLine.trim();
      if (!line || line.toUpperCase().startsWith("PASS") || line.toUpperCase() === "WA:") {
        continue;
      }
      const pairMatch = line.match(PAIR_ERROR_RE);
      if (pairMatch) {
        const [, idA, idB, reason] = pairMatch;
        const pair = [idA, idB];
        add(idA, reason.trim(), pair);
        add(idB, reason.trim(), pair);
        continue;
      }
      const singleMatch = line.match(SINGLE_ERROR_RE);
      if (singleMatch) {
        const [, pid, reason] = singleMatch;
        if (!knownIds || knownIds.has(pid)) {
          add(pid, reason.trim());
          continue;
        }
      }
      for (const m of line.matchAll(QUOTED_ID_RE)) {
        add(m[1], line);
      }
    }
  }

  return result;
}

export function buildCleanOutputJson(normalizedOutput, precision = 9, schemaMode = "btc") {
  const digits = Math.max(9, Number(precision) || 9);
  const roundCoord = (v) => Number((Number(v) || 0).toFixed(digits));

  const placements = (normalizedOutput?.placements ?? []).map((p) => {
    if (schemaMode === "btc") {
      const base = {
        set_id: p.set_id ?? 1,
        piece_id: p.piece_id ?? p.id,
      };
      if (p.shape === "circle") {
        const [cx, cy] = p.center ?? [0, 0];
        return {
          ...base,
          center: [roundCoord(cx), roundCoord(cy)],
        };
      }
      return {
        ...base,
        vertices: (p.polygon ?? []).map(([x, y]) => [roundCoord(x), roundCoord(y)]),
      };
    }

    const base = {
      id: p.id,
      mirrored: Boolean(p.mirrored),
      rotation_deg: roundCoord(p.rotation_deg ?? 0),
    };
    if (p.shape === "circle") {
      const [cx, cy] = p.center ?? [0, 0];
      return {
        ...base,
        shape: "circle",
        center: [roundCoord(cx), roundCoord(cy)],
        radius: roundCoord(p.radius ?? 0),
      };
    }
    return {
      ...base,
      polygon: (p.polygon ?? []).map(([x, y]) => [roundCoord(x), roundCoord(y)]),
    };
  });

  return JSON.stringify({ placements }, null, 2);
}
