"""dxf_exporter.py — TV4: Bộ xuất bản vẽ CAD chuẩn ASCII DXF (AC1009, đơn vị mm).

Không phụ thuộc thư viện ngoài; xuất trực tiếp từ dữ liệu đã chuẩn hóa bởi schema_adapter:
  - Layer SHEET_BOUNDARY : khung biên tấm vải L x W (gốc (0, 0) dưới-trái).
  - Layer DEFECT_ZONES   : các vùng vải lỗi (nếu có).
  - Layer SET_<set_id>   : từng bộ sản phẩm phân lớp & màu ACI riêng.
  - Hình học             : POLYLINE khép kín cho đa giác, CIRCLE cho hình tròn, TEXT cho nhãn.
"""

from __future__ import annotations

import re
from typing import Any

# AutoCAD Color Index (ACI): blue, cyan, green, magenta, yellow, orange, violet
_SET_ACI_COLORS = (5, 4, 3, 6, 2, 30, 200, 140)


def _sanitize_layer(name: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_\-]", "_", str(name).strip())
    return cleaned[:48] or "DEFAULT"


def _fmt(value: float) -> str:
    return f"{float(value):.6f}"


def _dxf_pair(code: int, value: Any) -> list[str]:
    return [f"{code:3d}", str(value)]


def _polyline_entity(layer: str, points: list[list[float]], closed: bool = True) -> list[str]:
    if len(points) < 2:
        return []
    out: list[str] = []
    out += _dxf_pair(0, "POLYLINE")
    out += _dxf_pair(8, layer)
    out += _dxf_pair(66, 1)  # vertices follow
    out += _dxf_pair(10, "0.0")
    out += _dxf_pair(20, "0.0")
    out += _dxf_pair(30, "0.0")
    out += _dxf_pair(70, 1 if closed else 0)
    for pt in points:
        out += _dxf_pair(0, "VERTEX")
        out += _dxf_pair(8, layer)
        out += _dxf_pair(10, _fmt(pt[0]))
        out += _dxf_pair(20, _fmt(pt[1]))
        out += _dxf_pair(30, "0.0")
    out += _dxf_pair(0, "SEQEND")
    out += _dxf_pair(8, layer)
    return out


def _circle_entity(layer: str, cx: float, cy: float, radius: float) -> list[str]:
    out: list[str] = []
    out += _dxf_pair(0, "CIRCLE")
    out += _dxf_pair(8, layer)
    out += _dxf_pair(10, _fmt(cx))
    out += _dxf_pair(20, _fmt(cy))
    out += _dxf_pair(30, "0.0")
    out += _dxf_pair(40, _fmt(radius))
    return out


def _text_entity(layer: str, cx: float, cy: float, text: str, height: float = 24.0) -> list[str]:
    out: list[str] = []
    out += _dxf_pair(0, "TEXT")
    out += _dxf_pair(8, layer)
    out += _dxf_pair(10, _fmt(cx))
    out += _dxf_pair(20, _fmt(cy))
    out += _dxf_pair(30, "0.0")
    out += _dxf_pair(40, _fmt(height))
    out += _dxf_pair(1, str(text))
    return out


def _layer_record(name: str, aci_color: int) -> list[str]:
    out: list[str] = []
    out += _dxf_pair(0, "LAYER")
    out += _dxf_pair(2, name)
    out += _dxf_pair(70, 0)
    out += _dxf_pair(62, aci_color)
    out += _dxf_pair(6, "CONTINUOUS")
    return out


def build_dxf(
    normalized_input: dict[str, Any],
    normalized_output: dict[str, Any],
    defects: list[dict[str, Any]] | None = None,
) -> str:
    """Sinh nội dung ASCII DXF hoàn chỉnh từ input/output đã chuẩn hóa."""
    sheet = normalized_input.get("sheet", {})
    width = float(sheet.get("width", 6000.0))
    height = float(sheet.get("height", 1500.0))
    placements = normalized_output.get("placements", [])
    active_defects = [
        d for d in (defects if defects is not None else normalized_input.get("defects", []))
        if isinstance(d, dict) and d.get("enabled", True) is not False
    ]

    # Collect set layers
    set_layers: dict[str, tuple[str, int]] = {}
    for p in placements:
        set_key = str(p.get("set_id", "default"))
        if set_key not in set_layers:
            layer_name = _sanitize_layer(f"SET_{set_key}")
            color = _SET_ACI_COLORS[len(set_layers) % len(_SET_ACI_COLORS)]
            set_layers[set_key] = (layer_name, color)

    lines: list[str] = []

    # 1. HEADER section (AC1009, mm units, extents)
    lines += _dxf_pair(0, "SECTION")
    lines += _dxf_pair(2, "HEADER")
    lines += _dxf_pair(9, "$ACADVER")
    lines += _dxf_pair(1, "AC1009")
    lines += _dxf_pair(9, "$INSUNITS")
    lines += _dxf_pair(70, 4)  # 4 = Millimeters
    lines += _dxf_pair(9, "$EXTMIN")
    lines += _dxf_pair(10, "0.0")
    lines += _dxf_pair(20, "0.0")
    lines += _dxf_pair(30, "0.0")
    lines += _dxf_pair(9, "$EXTMAX")
    lines += _dxf_pair(10, _fmt(width))
    lines += _dxf_pair(20, _fmt(height))
    lines += _dxf_pair(30, "0.0")
    lines += _dxf_pair(0, "ENDSEC")

    # 2. TABLES section (LAYER definitions)
    total_layers = 2 + len(set_layers)
    lines += _dxf_pair(0, "SECTION")
    lines += _dxf_pair(2, "TABLES")
    lines += _dxf_pair(0, "TABLE")
    lines += _dxf_pair(2, "LAYER")
    lines += _dxf_pair(70, total_layers)
    lines += _layer_record("SHEET_BOUNDARY", 7)  # white
    lines += _layer_record("DEFECT_ZONES", 1)    # red
    for layer_name, aci_color in set_layers.values():
        lines += _layer_record(layer_name, aci_color)
    lines += _dxf_pair(0, "ENDTAB")
    lines += _dxf_pair(0, "ENDSEC")

    # 3. ENTITIES section
    lines += _dxf_pair(0, "SECTION")
    lines += _dxf_pair(2, "ENTITIES")

    # 3a. Sheet boundary rectangle [0, width] x [0, height]
    sheet_rect = [[0.0, 0.0], [width, 0.0], [width, height], [0.0, height]]
    lines += _polyline_entity("SHEET_BOUNDARY", sheet_rect, closed=True)

    # 3b. Defect zones (if any)
    text_h = max(14.0, min(36.0, height * 0.018))
    for idx, defect in enumerate(active_defects, start=1):
        d_type = str(defect.get("type", "rect")).lower()
        label = str(defect.get("id") or f"DEFECT_{idx}")
        if d_type == "circle" or ("radius" in defect and "center" in defect):
            center = defect.get("center", [0.0, 0.0])
            r = float(defect.get("radius", 0.0))
            if r > 0:
                lines += _circle_entity("DEFECT_ZONES", float(center[0]), float(center[1]), r)
                lines += _text_entity("DEFECT_ZONES", float(center[0]), float(center[1]), label, text_h * 0.8)
        else:
            x = float(defect.get("x", 0.0))
            y = float(defect.get("y", 0.0))
            w = float(defect.get("width", defect.get("w", 0.0)))
            h = float(defect.get("height", defect.get("h", 0.0)))
            if w > 0 and h > 0:
                rect = [[x, y], [x + w, y], [x + w, y + h], [x, y + h]]
                lines += _polyline_entity("DEFECT_ZONES", rect, closed=True)
                lines += _text_entity("DEFECT_ZONES", x + w * 0.5, y + h * 0.5, label, text_h * 0.8)

    # 3c. Placements (polygons & circles)
    for p in placements:
        set_key = str(p.get("set_id", "default"))
        layer_name, _ = set_layers.get(set_key, ("SET_default", 5))
        pid = str(p.get("id", ""))
        if p.get("shape") == "circle":
            center = p.get("center") or [0.0, 0.0]
            r = float(p.get("radius") or 0.0)
            if r > 0:
                lines += _circle_entity(layer_name, float(center[0]), float(center[1]), r)
                if pid:
                    lines += _text_entity(layer_name, float(center[0]), float(center[1]), pid, text_h)
        else:
            pts = p.get("polygon") or []
            if len(pts) >= 3:
                lines += _polyline_entity(layer_name, pts, closed=True)
                if pid:
                    cx = sum(float(pt[0]) for pt in pts) / len(pts)
                    cy = sum(float(pt[1]) for pt in pts) / len(pts)
                    lines += _text_entity(layer_name, cx, cy, pid, text_h)

    lines += _dxf_pair(0, "ENDSEC")
    lines += _dxf_pair(0, "EOF")
    return "\n".join(lines) + "\n"
