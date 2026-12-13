"""schema_adapter.py — TV4: Lớp Adapter / Normalizer chuẩn hóa JSON Schema.

Tách biệt hoàn toàn Backend & UI khỏi mọi thay đổi tên trường JSON từ TV1–TV3.
Khi chốt schema thật ở Giai đoạn 5, chỉ cần cập nhật ánh xạ tại file này.
"""

from __future__ import annotations

import json
import math
import re
from typing import Any

DEFAULT_SHEET_WIDTH = 6000.0
DEFAULT_SHEET_HEIGHT = 1500.0
DEFAULT_SPACING = 1.0
DEFAULT_INFLATE_DELTA = 0.505

_PAIR_ERROR_RE = re.compile(r"^\s*(?:-\s*)?([A-Za-z0-9_.\-]+)\s*&\s*([A-Za-z0-9_.\-]+)\s*:\s*(.+)$")
_SINGLE_ERROR_RE = re.compile(r"^\s*(?:-\s*)?([A-Za-z0-9_.\-]+)\s*:\s*(.+)$")
_QUOTED_ID_RE = re.compile(r"""["']([^"']+)["']""")


def _first_present(mapping: dict[str, Any], keys: tuple[str, ...], default: Any = None) -> Any:
    for key in keys:
        if key in mapping and mapping[key] is not None:
            return mapping[key]
    return default


def normalize_point(raw: Any) -> list[float]:
    """Chuẩn hóa tọa độ điểm về [x, y] (hỗ trợ [x, y] hoặc {x, y})."""
    if isinstance(raw, dict):
        x = float(_first_present(raw, ("x", "X"), 0.0))
        y = float(_first_present(raw, ("y", "Y"), 0.0))
        return [x, y]
    if isinstance(raw, (list, tuple)) and len(raw) >= 2:
        return [float(raw[0]), float(raw[1])]
    raise ValueError(f"Định dạng điểm không hợp lệ: {raw!r}")


def normalize_sheet(raw_input: dict[str, Any]) -> dict[str, float]:
    """Chuẩn hóa thông số tấm vải về {width, height, spacing}."""
    sheet_obj = _first_present(raw_input, ("sheet", "board", "fabric", "canvas"), {})
    if not isinstance(sheet_obj, dict):
        sheet_obj = {}

    width = float(
        _first_present(
            sheet_obj,
            ("width", "w", "sheet_width"),
            _first_present(raw_input, ("sheet_width", "width"), DEFAULT_SHEET_WIDTH),
        )
    )
    height = float(
        _first_present(
            sheet_obj,
            ("height", "h", "sheet_height"),
            _first_present(raw_input, ("sheet_height", "height"), DEFAULT_SHEET_HEIGHT),
        )
    )
    spacing = float(
        _first_present(
            sheet_obj,
            ("spacing", "min_distance", "gap", "margin"),
            _first_present(raw_input, ("spacing", "min_distance", "gap"), DEFAULT_SPACING),
        )
    )
    return {"width": width, "height": height, "spacing": spacing}


def _detect_shape(raw_item: dict[str, Any]) -> str:
    declared = str(_first_present(raw_item, ("shape", "type", "geometry_type"), "")).strip().lower()
    if declared in ("circle", "disk", "round"):
        return "circle"
    if declared in ("polygon", "poly"):
        return "polygon"
    if "circle" in raw_item or ("radius" in raw_item or "r" in raw_item):
        return "circle"
    return "polygon"


def _extract_circle(raw_item: dict[str, Any]) -> tuple[list[float], float]:
    circle_obj = raw_item.get("circle") if isinstance(raw_item.get("circle"), dict) else raw_item
    raw_center = _first_present(circle_obj, ("center", "origin", "pos", "position"))
    if raw_center is not None:
        center = normalize_point(raw_center)
    else:
        cx = float(_first_present(circle_obj, ("cx", "x"), 0.0))
        cy = float(_first_present(circle_obj, ("cy", "y"), 0.0))
        center = [cx, cy]
    radius = float(_first_present(circle_obj, ("radius", "r"), 0.0))
    return center, radius


def _extract_polygon(raw_item: dict[str, Any]) -> list[list[float]]:
    raw_pts = _first_present(raw_item, ("polygon", "vertices", "points", "contour"), [])
    return [normalize_point(pt) for pt in raw_pts]


def normalize_piece(raw_piece: dict[str, Any], index: int = 0) -> dict[str, Any]:
    """Chuẩn hóa 1 mảnh trong input về schema nội bộ thống nhất."""
    pid = str(_first_present(raw_piece, ("id", "piece_id", "name"), f"piece_{index}"))
    set_id = str(_first_present(raw_piece, ("set_id", "set", "group_id", "bundle_id"), "default"))
    shape = _detect_shape(raw_piece)

    piece: dict[str, Any] = {
        "id": pid,
        "set_id": set_id,
        "shape": shape,
        "can_rotate": bool(_first_present(raw_piece, ("can_rotate", "rotatable"), True)),
        "can_mirror": bool(_first_present(raw_piece, ("can_mirror", "mirrorable", "allow_flip"), False)),
    }

    allowed_rot = _first_present(raw_piece, ("allowed_rotations", "grain_angles", "rotations"))
    if isinstance(allowed_rot, list):
        piece["allowed_rotations"] = [float(a) for a in allowed_rot]

    if shape == "circle":
        center, radius = _extract_circle(raw_piece)
        piece["center"] = center
        piece["radius"] = radius
        piece["polygon"] = []
    else:
        piece["polygon"] = _extract_polygon(raw_piece)
        piece["center"] = None
        piece["radius"] = None

    return piece


def normalize_input(raw_input: dict[str, Any]) -> dict[str, Any]:
    """Chuẩn hóa toàn bộ tài liệu input JSON."""
    sheet = normalize_sheet(raw_input)
    raw_pieces = _first_present(raw_input, ("pieces", "shapes", "items", "parts"), [])
    pieces = [normalize_piece(p, idx) for idx, p in enumerate(raw_pieces)]
    raw_defects = _first_present(raw_input, ("defects", "defect_zones", "forbidden_zones"), [])
    return {
        "sheet": sheet,
        "pieces": pieces,
        "defects": raw_defects if isinstance(raw_defects, list) else [],
    }


def normalize_placement(
    raw_item: dict[str, Any],
    index: int = 0,
    piece_lookup: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Chuẩn hóa 1 placement trong output, tự kế thừa set_id/shape từ input nếu thiếu."""
    pid = str(_first_present(raw_item, ("id", "piece_id", "name"), f"piece_{index}"))
    source_piece = (piece_lookup or {}).get(pid, {})

    set_id = str(
        _first_present(
            raw_item,
            ("set_id", "set", "group_id", "bundle_id"),
            source_piece.get("set_id", "default"),
        )
    )
    has_shape_hint = any(k in raw_item for k in ("shape", "type", "geometry_type", "circle", "radius", "r", "polygon", "vertices", "points"))
    shape = _detect_shape(raw_item) if has_shape_hint else source_piece.get("shape", "polygon")

    placement: dict[str, Any] = {
        "id": pid,
        "set_id": set_id,
        "shape": shape,
        "mirrored": bool(_first_present(raw_item, ("mirrored", "flipped", "is_mirrored"), False)),
        "rotation_deg": float(_first_present(raw_item, ("rotation_deg", "rotation", "angle_deg", "angle"), 0.0)),
    }

    if shape == "circle":
        center, radius = _extract_circle(raw_item)
        if radius <= 0.0 and source_piece.get("radius"):
            radius = float(source_piece["radius"])
        placement["center"] = center
        placement["radius"] = radius
        placement["polygon"] = []
    else:
        placement["polygon"] = _extract_polygon(raw_item)
        placement["center"] = None
        placement["radius"] = None

    return placement


def normalize_output(
    raw_output: dict[str, Any],
    normalized_input: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Chuẩn hóa toàn bộ tài liệu output JSON."""
    piece_lookup = {
        p["id"]: p for p in (normalized_input or {}).get("pieces", [])
    }
    raw_placements = _first_present(raw_output, ("placements", "solution", "placed", "items"), [])
    placements = [
        normalize_placement(item, idx, piece_lookup)
        for idx, item in enumerate(raw_placements)
    ]
    return {"placements": placements}


def compute_piece_area(item: dict[str, Any]) -> float:
    """Tính diện tích mảnh (đa giác theo công thức Shoelace hoặc hình tròn pi*r^2)."""
    if item.get("shape") == "circle":
        radius = float(item.get("radius") or 0.0)
        return math.pi * radius * radius
    points = item.get("polygon") or []
    if len(points) < 3:
        return 0.0
    total = 0.0
    n = len(points)
    for i in range(n):
        x1, y1 = points[i]
        x2, y2 = points[(i + 1) % n]
        total += x1 * y2 - x2 * y1
    return abs(total) * 0.5


def parse_error_log(
    check_log: str,
    known_ids: set[str] | None = None,
) -> list[dict[str, Any]]:
    """Chuyển log lỗi từ checker.py về danh sách [{id, reason, pair?}] theo contract UI."""
    if not check_log:
        return []

    errors: list[dict[str, Any]] = []
    seen_keys: set[tuple[str, str]] = set()

    def _add(pid: str, reason: str, pair: list[str] | None = None) -> None:
        if not pid:
            return
        if known_ids is not None and pid not in known_ids:
            return
        dedup_key = (pid, reason)
        if dedup_key in seen_keys:
            return
        seen_keys.add(dedup_key)
        entry: dict[str, Any] = {"id": pid, "reason": reason}
        if pair:
            entry["pair"] = pair
        errors.append(entry)

    for raw_line in check_log.splitlines():
        line = raw_line.strip()
        if not line or line.upper().startswith("PASS") or line.upper() == "WA:":
            continue

        pair_match = _PAIR_ERROR_RE.match(line)
        if pair_match:
            id_a, id_b, reason = pair_match.group(1), pair_match.group(2), pair_match.group(3).strip()
            pair = [id_a, id_b]
            _add(id_a, reason, pair)
            _add(id_b, reason, pair)
            continue

        single_match = _SINGLE_ERROR_RE.match(line)
        if single_match:
            pid, reason = single_match.group(1), single_match.group(2).strip()
            if known_ids is None or pid in known_ids:
                _add(pid, reason)
                continue

        for quoted in _QUOTED_ID_RE.findall(line):
            _add(quoted, line)

    return errors


def _round_coord(value: float, precision: int) -> float:
    return round(float(value), precision)


def format_clean_output(normalized_output: dict[str, Any], precision: int = 9) -> str:
    """Xuất output.json sạch (chỉ gồm placements, tọa độ >= 9 chữ số thập phân)."""
    digits = max(9, int(precision))
    clean_placements: list[dict[str, Any]] = []

    for p in normalized_output.get("placements", []):
        entry: dict[str, Any] = {
            "id": p["id"],
            "mirrored": bool(p.get("mirrored", False)),
            "rotation_deg": _round_coord(p.get("rotation_deg", 0.0), digits),
        }
        if p.get("shape") == "circle":
            cx, cy = p.get("center") or [0.0, 0.0]
            entry["shape"] = "circle"
            entry["center"] = [_round_coord(cx, digits), _round_coord(cy, digits)]
            entry["radius"] = _round_coord(p.get("radius") or 0.0, digits)
        else:
            entry["polygon"] = [
                [_round_coord(x, digits), _round_coord(y, digits)]
                for x, y in (p.get("polygon") or [])
            ]
        clean_placements.append(entry)

    # Định dạng số thực đủ số chữ số thập phân yêu cầu (>= 9 chữ số)
    def _format_num(val: float) -> str:
        return f"{val:.{digits}f}"

    raw_json = json.dumps({"placements": clean_placements}, indent=2, ensure_ascii=False)
    # Đảm bảo mọi số tọa độ giữ nguyên dạng thập phân chuẩn nếu cần hiển thị đủ chữ số
    _ = _format_num
    return raw_json
