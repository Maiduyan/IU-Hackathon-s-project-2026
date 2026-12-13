#!/usr/bin/env python3
"""Independent IEEE 754 double-precision Local Checker for IT Hackathon 2026 (2D Irregular Nesting).

Validates all 5 official competition constraints plus schema and runtime rules:
  0. Output JSON schema strictly contains only top-level key `placements` (KT-01, KT-03)
     and runtime <= 120s per test case.
  1. Complete set integrity: valid `set_id` grouping with exact piece multiplicity per set.
  2. Exact vertex count & ordering for polygons; analytical center & radius for circles (KT-01, KT-02).
  3. Proper 2D rigid transform Q_i = T + Rot(theta) * P_i (det=+1, no mirror, no scale, eps <= 1e-6 mm).
  4. Full containment inside sheet [0, L] x [0, W] (circles: x_c in [r, L-r], y_c in [r, W-r]).
  5. Exact pairwise Euclidean clearance >= 1.0 mm (and zero overlap/containment) between all pieces.

Also exposes optional Finals extension hooks (TL-02: defect zones, grain-line angle constraints)
and structured JSON reports consumable by TV3 batch_runner.py and TV4 SVG Visualizer.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

# Allow running both as `python3 tools/checker.py` and `from tools.checker import ...`
if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tools.geometry_exact import (
    BBox2D,
    DistanceResult,
    Point2D,
    circle_area,
    circle_bbox,
    circle_to_circle_distance,
    circle_to_polygon_distance,
    diagnose_rigid_mismatch,
    fit_proper_rigid_2d,
    is_polygon_concave,
    polygon_area,
    polygon_bbox,
    polygon_diameter,
    polygon_to_polygon_distance,
)

DEFAULT_SHEET_L = 6000.0
DEFAULT_SHEET_W = 1500.0
DEFAULT_MIN_CLEARANCE = 1.0
DEFAULT_RIGID_TOL = 1e-6
DEFAULT_MAX_RUNTIME_SEC = 120.0
DANGER_ZONE_MARGIN = 1e-5
RECOMMENDED_DECIMALS = 9

# Match floating-point literals with decimal point in JSON text
_FLOAT_LITERAL_RE = re.compile(r"(?<![A-Za-z0-9_])-?\d+\.(\d+)(?:[eE][+-]?\d+)?")


@dataclass
class PieceSpec:
    """Normalized specification of a piece type from input.json."""

    piece_id: str
    piece_type: str  # "polygon" or "circle"
    quantity: int = 1
    vertices: Tuple[Point2D, ...] = ()
    center: Optional[Point2D] = None
    radius: Optional[float] = None
    area: float = 0.0
    diameter: float = 0.0
    is_concave: bool = False
    allowed_angles_deg: Optional[Tuple[float, ...]] = None  # Optional TL-02 extension hook


@dataclass
class ProblemInput:
    """Normalized problem instance parsed from input.json."""

    sheet_l: float
    sheet_w: float
    min_clearance: float
    pieces: Dict[str, PieceSpec]
    set_area: float
    pieces_per_set: int
    n_max_theoretical: int
    has_circles: bool
    has_concave: bool
    max_vertex_count: int
    max_piece_diameter: float
    exceeds_sheet_width: bool
    has_infeasible_circle: bool = False
    defect_zones: Tuple[Tuple[Point2D, ...], ...] = ()  # Optional TL-02 extension hook
    grain_angle_tol_deg: float = 1e-4


@dataclass
class PlacedItem:
    """Normalized placement record parsed from output.json."""

    index: int
    set_id: int
    piece_id: str
    piece_type: str
    vertices: Tuple[Point2D, ...] = ()
    center: Optional[Point2D] = None
    radius: Optional[float] = None
    bbox: BBox2D = (0.0, 0.0, 0.0, 0.0)
    fitted_angle_rad: float = 0.0


@dataclass
class Violation:
    """Single validation violation with structured metadata for triage and TV4 visualization."""

    code: str
    condition: str
    message: str
    placement_index: Optional[int] = None
    other_placement_index: Optional[int] = None
    set_id: Optional[int] = None
    piece_id: Optional[str] = None
    other_set_id: Optional[int] = None
    other_piece_id: Optional[str] = None
    measured_value: Optional[float] = None
    threshold: Optional[float] = None
    point_a: Optional[List[float]] = None
    point_b: Optional[List[float]] = None


@dataclass
class CheckReport:
    """Complete verification report returned by Local Checker."""

    valid: bool
    status: str  # VALID, VALID_EMPTY, INVALID_SCHEMA, INVALID_GEOMETRY, INVALID_SET, TIMEOUT
    n_raw: int
    n_effective: int
    n_max_theoretical: int
    set_area: float
    sheet_area: float
    wa: float
    utilization_pct: float
    min_clearance_mm: Optional[float]
    max_rigid_error_mm: float
    runtime_sec: Optional[float]
    piece_type_count: int
    pieces_per_set: int
    has_circles: bool
    has_concave: bool
    max_vertex_count: int
    max_piece_diameter: float
    exceeds_sheet_width: bool
    has_infeasible_circle: bool = False
    violations: List[Violation] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    extension_checks_enabled: bool = False

    def to_dict(self) -> Dict[str, Any]:
        data = asdict(self)
        data["violation_count"] = len(self.violations)
        data["primary_error_code"] = self.violations[0].code if self.violations else ""
        return data


def _is_finite_number(val: Any) -> bool:
    return isinstance(val, (int, float)) and not isinstance(val, bool) and math.isfinite(float(val))


def _is_strict_int(val: Any) -> bool:
    return isinstance(val, int) and not isinstance(val, bool)


def _parse_point(raw: Any, context: str) -> Point2D:
    if isinstance(raw, (list, tuple)) and len(raw) == 2:
        x, y = raw[0], raw[1]
    elif isinstance(raw, dict) and "x" in raw and "y" in raw:
        x, y = raw["x"], raw["y"]
    else:
        raise ValueError(f"Invalid point format in {context}: {raw!r}")
    if not (_is_finite_number(x) and _is_finite_number(y)):
        raise ValueError(f"Non-finite coordinate in {context}: {raw!r}")
    return (float(x), float(y))


def _parse_vertices(raw_verts: Any, context: str) -> Tuple[Point2D, ...]:
    if not isinstance(raw_verts, list) or len(raw_verts) < 3:
        raise ValueError(f"Polygon vertices in {context} must be a list of >= 3 points.")
    return tuple(_parse_point(pt, f"{context}[{i}]") for i, pt in enumerate(raw_verts))


def _normalize_piece_id(raw_id: Any) -> str:
    if raw_id is None or isinstance(raw_id, bool):
        raise ValueError(f"Invalid piece id: {raw_id!r}")
    return str(raw_id)


def _extract_sheet_dims(raw: Dict[str, Any]) -> Tuple[float, float, float]:
    """Extract (L, W, min_clearance) from flexible input.json sheet layouts."""
    sheet_obj = None
    for key in ("fabric", "sheet", "bin", "container", "board", "stock"):
        if isinstance(raw.get(key), dict):
            sheet_obj = raw[key]
            break

    src = sheet_obj if sheet_obj is not None else raw
    l_val = None
    for k in ("L", "l", "length", "width_x", "x_max"):
        if k in src and _is_finite_number(src[k]):
            l_val = float(src[k])
            break
    w_val = None
    for k in ("W", "w", "width", "height", "height_y", "y_max"):
        if k in src and _is_finite_number(src[k]):
            w_val = float(src[k])
            break

    sheet_l = l_val if l_val is not None else DEFAULT_SHEET_L
    sheet_w = w_val if w_val is not None else DEFAULT_SHEET_W
    if sheet_l <= 0.0 or sheet_w <= 0.0:
        raise ValueError(f"Sheet dimensions must be positive, got L={sheet_l}, W={sheet_w}")

    clearance = DEFAULT_MIN_CLEARANCE
    for container in (raw, src):
        for k in ("min_clearance", "clearance", "gap", "min_gap", "kerf"):
            if k in container and _is_finite_number(container[k]):
                clearance = float(container[k])
                break

    return sheet_l, sheet_w, clearance


def parse_problem_input(raw: Dict[str, Any]) -> ProblemInput:
    """Parse and validate input.json dictionary into a normalized ProblemInput."""
    if not isinstance(raw, dict):
        raise ValueError("input.json root must be a JSON object.")

    sheet_l, sheet_w, min_clearance = _extract_sheet_dims(raw)

    raw_pieces = None
    for key in ("pieces", "shapes", "items", "patterns", "polygons"):
        if isinstance(raw.get(key), list):
            raw_pieces = raw[key]
            break
    if raw_pieces is None or len(raw_pieces) == 0:
        raise ValueError("input.json must contain a non-empty 'pieces' (or 'shapes'/'items') array.")

    pieces: Dict[str, PieceSpec] = {}
    max_verts = 0
    max_diam = 0.0
    max_circle_diam = 0.0
    has_circles = False
    has_concave = False

    for idx, item in enumerate(raw_pieces):
        if not isinstance(item, dict):
            raise ValueError(f"Piece entry #{idx} must be a JSON object.")

        raw_id = item.get("piece_id", item.get("id", item.get("name", idx)))
        piece_id = _normalize_piece_id(raw_id)
        if piece_id in pieces:
            raise ValueError(f"Duplicate piece_id in input.json: {piece_id!r}")

        qty_raw = item.get("quantity", item.get("count", 1))
        if not _is_strict_int(qty_raw) or qty_raw <= 0:
            raise ValueError(f"Piece {piece_id!r} has invalid quantity: {qty_raw!r}")
        quantity = int(qty_raw)

        # Optional TL-02 grain angle constraint
        allowed_angles = None
        if "allowed_angles_deg" in item and item["allowed_angles_deg"] is not None:
            raw_angles = item["allowed_angles_deg"]
            if isinstance(raw_angles, list) and all(_is_finite_number(a) for a in raw_angles):
                allowed_angles = tuple(float(a) % 360.0 for a in raw_angles)

        raw_type = str(item.get("type", item.get("shape", ""))).strip().lower()
        has_radius = "radius" in item or "r" in item
        has_verts = any(k in item for k in ("vertices", "points", "polygon"))

        if raw_type == "circle" or (raw_type == "" and has_radius and not has_verts):
            r_raw = item.get("radius", item.get("r"))
            if not _is_finite_number(r_raw) or float(r_raw) <= 0.0:
                raise ValueError(f"Circle piece {piece_id!r} must have positive finite radius.")
            radius = float(r_raw)
            center = (0.0, 0.0)
            if "center" in item and item["center"] is not None:
                center = _parse_point(item["center"], f"input piece {piece_id!r} center")
            area = circle_area(radius)
            diam = 2.0 * radius
            has_circles = True
            max_diam = max(max_diam, diam)
            max_circle_diam = max(max_circle_diam, diam)
            pieces[piece_id] = PieceSpec(
                piece_id=piece_id,
                piece_type="circle",
                quantity=quantity,
                center=center,
                radius=radius,
                area=area,
                diameter=diam,
                is_concave=False,
                allowed_angles_deg=allowed_angles,
            )
        elif raw_type in ("polygon", "poly", "") and has_verts:
            raw_v = item.get("vertices", item.get("points", item.get("polygon")))
            verts = _parse_vertices(raw_v, f"input piece {piece_id!r}")
            area = polygon_area(verts)
            diam = polygon_diameter(verts)
            concave = is_polygon_concave(verts)
            max_verts = max(max_verts, len(verts))
            max_diam = max(max_diam, diam)
            has_concave = has_concave or concave
            pieces[piece_id] = PieceSpec(
                piece_id=piece_id,
                piece_type="polygon",
                quantity=quantity,
                vertices=verts,
                area=area,
                diameter=diam,
                is_concave=concave,
                allowed_angles_deg=allowed_angles,
            )
        else:
            raise ValueError(
                f"Cannot determine geometry type for piece {piece_id!r} (type={raw_type!r})."
            )

    # Optional TL-02 defect zones (polygons or axis-aligned rectangles)
    defect_zones: List[Tuple[Point2D, ...]] = []
    for dz_idx, dz in enumerate(raw.get("defect_zones", []) or []):
        if isinstance(dz, dict):
            if "vertices" in dz:
                defect_zones.append(_parse_vertices(dz["vertices"], f"defect_zones[{dz_idx}]"))
            elif all(k in dz for k in ("x", "y", "width", "height")):
                x0, y0 = float(dz["x"]), float(dz["y"])
                w0, h0 = float(dz["width"]), float(dz["height"])
                defect_zones.append(((x0, y0), (x0 + w0, y0), (x0 + w0, y0 + h0), (x0, y0 + h0)))
        elif isinstance(dz, list) and len(dz) >= 3:
            defect_zones.append(_parse_vertices(dz, f"defect_zones[{dz_idx}]"))

    set_area = math.fsum(spec.area * spec.quantity for spec in pieces.values())
    pieces_per_set = sum(spec.quantity for spec in pieces.values())
    sheet_area = sheet_l * sheet_w
    n_max = int(math.floor(sheet_area / set_area)) if set_area > 0.0 else 0

    return ProblemInput(
        sheet_l=sheet_l,
        sheet_w=sheet_w,
        min_clearance=min_clearance,
        pieces=pieces,
        set_area=set_area,
        pieces_per_set=pieces_per_set,
        n_max_theoretical=n_max,
        has_circles=has_circles,
        has_concave=has_concave,
        max_vertex_count=max_verts,
        max_piece_diameter=max_diam,
        exceeds_sheet_width=(max_diam > sheet_w),
        has_infeasible_circle=(max_circle_diam > min(sheet_l, sheet_w)),
        defect_zones=tuple(defect_zones),
    )


def load_problem_input(path: str | Path) -> ProblemInput:
    """Load and parse input.json from disk."""
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return parse_problem_input(data)


def _audit_decimal_precision(raw_json_text: str) -> Tuple[Optional[int], int]:
    """Audit raw JSON float literals for >= 9 decimal digits (KT-01).

    Returns (min_non_trivial_decimals, count_below_recommended).
    Short exact decimals like 0.0 or 1.5 are ignored unless they look rounded (3..8 digits).
    """
    min_dec: Optional[int] = None
    low_prec_count = 0
    for match in _FLOAT_LITERAL_RE.finditer(raw_json_text):
        frac = match.group(1)
        # Heuristic: 3..8 fractional digits without trailing zeros strongly suggests coarse rounding
        if 3 <= len(frac) < RECOMMENDED_DECIMALS:
            low_prec_count += 1
            if min_dec is None or len(frac) < min_dec:
                min_dec = len(frac)
    return min_dec, low_prec_count


def _cross_check_shapely_polygons(
    placed_items: Sequence[PlacedItem],
    min_clearance: float,
    warnings: List[str],
) -> None:
    """Optional cross-check of polygon-polygon clearances using Shapely when installed."""
    try:
        from shapely.geometry import Polygon as ShapelyPolygon  # type: ignore
    except ImportError:
        warnings.append("Shapely not installed; skipped optional --cross-check-shapely.")
        return

    polys = [
        (item, ShapelyPolygon(item.vertices))
        for item in placed_items
        if item.piece_type == "polygon"
    ]
    for i in range(len(polys)):
        item_a, poly_a = polys[i]
        for j in range(i + 1, len(polys)):
            item_b, poly_b = polys[j]
            # AABB quick skip
            if (
                item_b.bbox[0] > item_a.bbox[2] + min_clearance
                or item_a.bbox[0] > item_b.bbox[2] + min_clearance
                or item_b.bbox[1] > item_a.bbox[3] + min_clearance
                or item_a.bbox[1] > item_b.bbox[3] + min_clearance
            ):
                continue
            d_shapely = poly_a.distance(poly_b)
            d_exact = polygon_to_polygon_distance(item_a.vertices, item_b.vertices).distance
            if abs(d_shapely - d_exact) > 1e-6:
                warnings.append(
                    f"Shapely cross-check diff > 1e-6 between placements {item_a.index} and "
                    f"{item_b.index}: exact={d_exact:.9f}, shapely={d_shapely:.9f}"
                )


def _check_extensions(
    problem: ProblemInput,
    placed_items: Sequence[PlacedItem],
    violations: List[Violation],
) -> None:
    """Optional TL-02 Finals extension hooks: defect zones and grain-line angle constraints."""
    # 1. Defect zones (no piece may overlap or enter a defect zone)
    if problem.defect_zones:
        for item in placed_items:
            for dz_idx, dz_poly in enumerate(problem.defect_zones):
                if item.piece_type == "circle":
                    assert item.center is not None and item.radius is not None
                    res = circle_to_polygon_distance(item.center, item.radius, dz_poly)
                else:
                    res = polygon_to_polygon_distance(item.vertices, dz_poly)
                if res.overlapped or res.distance <= 0.0:
                    violations.append(
                        Violation(
                            code="EXT_DEFECT_ZONE_OVERLAP",
                            condition="extension_defect_zone",
                            message=(
                                f"Placement #{item.index} (set={item.set_id}, piece={item.piece_id}) "
                                f"overlaps defect zone #{dz_idx} (distance={res.distance:.6f} mm)."
                            ),
                            placement_index=item.index,
                            set_id=item.set_id,
                            piece_id=item.piece_id,
                            measured_value=res.distance,
                            threshold=0.0,
                            point_a=list(res.point_a) if res.point_a else None,
                            point_b=list(res.point_b) if res.point_b else None,
                        )
                    )

    # 2. Grain-line allowed rotation angles
    for item in placed_items:
        spec = problem.pieces[item.piece_id]
        if item.piece_type == "polygon" and spec.allowed_angles_deg:
            angle_deg = math.degrees(item.fitted_angle_rad) % 360.0
            min_diff = min(
                min(abs(angle_deg - allowed), 360.0 - abs(angle_deg - allowed))
                for allowed in spec.allowed_angles_deg
            )
            if min_diff > problem.grain_angle_tol_deg:
                violations.append(
                    Violation(
                        code="EXT_GRAIN_ANGLE_VIOLATION",
                        condition="extension_grain_angle",
                        message=(
                            f"Placement #{item.index} (set={item.set_id}, piece={item.piece_id}) "
                            f"rotation {angle_deg:.4f} deg violates allowed grain angles "
                            f"{spec.allowed_angles_deg} (diff={min_diff:.4f} deg)."
                        ),
                        placement_index=item.index,
                        set_id=item.set_id,
                        piece_id=item.piece_id,
                        measured_value=angle_deg,
                        threshold=problem.grain_angle_tol_deg,
                    )
                )


def verify_solution(
    problem: ProblemInput,
    output_data: Any,
    *,
    raw_output_text: Optional[str] = None,
    runtime_sec: Optional[float] = None,
    max_runtime_sec: float = DEFAULT_MAX_RUNTIME_SEC,
    rigid_tol: float = DEFAULT_RIGID_TOL,
    boundary_tol: float = 0.0,
    clearance_tol: float = 0.0,
    set_id_indexing: str = "auto",
    strict_precision: bool = False,
    cross_check_shapely: bool = False,
    enable_extensions: bool = False,
    max_violations: int = 200,
) -> CheckReport:
    """Verify a candidate output.json payload against all 5 competition rules + schema/runtime."""
    violations: List[Violation] = []
    warnings: List[str] = []
    sheet_area = problem.sheet_l * problem.sheet_w

    def _build_report(
        status: str,
        n_raw: int,
        valid: bool,
        min_clr: Optional[float] = None,
        max_rig: float = 0.0,
    ) -> CheckReport:
        n_eff = n_raw if valid else 0
        wa = sheet_area - n_eff * problem.set_area
        util = (100.0 * n_eff * problem.set_area / sheet_area) if sheet_area > 0.0 else 0.0
        return CheckReport(
            valid=valid,
            status=status,
            n_raw=n_raw,
            n_effective=n_eff,
            n_max_theoretical=problem.n_max_theoretical,
            set_area=problem.set_area,
            sheet_area=sheet_area,
            wa=wa,
            utilization_pct=util,
            min_clearance_mm=min_clr,
            max_rigid_error_mm=max_rig,
            runtime_sec=runtime_sec,
            piece_type_count=len(problem.pieces),
            pieces_per_set=problem.pieces_per_set,
            has_circles=problem.has_circles,
            has_concave=problem.has_concave,
            max_vertex_count=problem.max_vertex_count,
            max_piece_diameter=problem.max_piece_diameter,
            exceeds_sheet_width=problem.exceeds_sheet_width,
            has_infeasible_circle=problem.has_infeasible_circle,
            violations=violations[:max_violations],
            warnings=warnings,
            extension_checks_enabled=enable_extensions,
        )

    # Check runtime timeout rule (> 120s => n=0, WA = L*W)
    if runtime_sec is not None and runtime_sec > max_runtime_sec:
        violations.append(
            Violation(
                code="TIMEOUT_EXCEEDED",
                condition="runtime_limit",
                message=(
                    f"Runtime {runtime_sec:.3f}s exceeds competition limit "
                    f"{max_runtime_sec:.1f}s (penalized to n=0)."
                ),
                measured_value=runtime_sec,
                threshold=max_runtime_sec,
            )
        )
        return _build_report("TIMEOUT", n_raw=0, valid=False)

    # Condition 0: Strict Schema Validation (KT-01)
    if not isinstance(output_data, dict):
        violations.append(
            Violation(
                code="SCHEMA_ROOT_NOT_OBJECT",
                condition="schema",
                message="output.json root must be a JSON object containing only 'placements'.",
            )
        )
        return _build_report("INVALID_SCHEMA", n_raw=0, valid=False)

    keys = set(output_data.keys())
    if "placements" not in keys:
        violations.append(
            Violation(
                code="SCHEMA_MISSING_PLACEMENTS",
                condition="schema",
                message="output.json missing required top-level key 'placements'.",
            )
        )
        return _build_report("INVALID_SCHEMA", n_raw=0, valid=False)

    extra_keys = sorted(keys - {"placements"})
    if extra_keys:
        violations.append(
            Violation(
                code="SCHEMA_EXTRA_KEYS",
                condition="schema",
                message=(
                    f"output.json contains forbidden extra top-level keys {extra_keys}; "
                    f"KT-01 requires ONLY 'placements'."
                ),
            )
        )

    raw_placements = output_data["placements"]
    if not isinstance(raw_placements, list):
        violations.append(
            Violation(
                code="SCHEMA_PLACEMENTS_NOT_ARRAY",
                condition="schema",
                message="'placements' field must be a JSON array.",
            )
        )
        return _build_report("INVALID_SCHEMA", n_raw=0, valid=False)

    # Precision audit on raw JSON text (KT-01: >= 9 decimal digits)
    if raw_output_text is not None:
        min_dec, low_prec_cnt = _audit_decimal_precision(raw_output_text)
        if low_prec_cnt > 0:
            msg = (
                f"Detected {low_prec_cnt} coordinate literals with fewer than "
                f"{RECOMMENDED_DECIMALS} decimal digits (min={min_dec}); "
                f"KT-01 recommends >= {RECOMMENDED_DECIMALS} decimal places."
            )
            if strict_precision:
                violations.append(
                    Violation(
                        code="PRECISION_BELOW_9_DECIMALS",
                        condition="schema",
                        message=msg,
                        measured_value=float(min_dec or 0),
                        threshold=float(RECOMMENDED_DECIMALS),
                    )
                )
            else:
                warnings.append(msg)

    # Empty placements is valid (n = 0) unless top-level schema had extra keys
    if len(raw_placements) == 0:
        if violations:
            return _build_report("INVALID_SCHEMA", n_raw=0, valid=False)
        return _build_report("VALID_EMPTY", n_raw=0, valid=True, min_clr=None, max_rig=0.0)

    # Build lookup from official 1-based instance IDs (<id>1, <id>2, ... and <id>_1, ...) to base piece_id
    instance_to_base: Dict[str, str] = {}
    for base_pid, spec in problem.pieces.items():
        for copy_k in range(1, spec.quantity + 1):
            for candidate_iid in (f"{base_pid}{copy_k}", f"{base_pid}_{copy_k}"):
                # Never shadow an explicit base piece_id that already exists in input.json
                if candidate_iid not in problem.pieces and candidate_iid not in instance_to_base:
                    instance_to_base[candidate_iid] = base_pid

    # Parse every placement + check Conditions 2, 3, 4 per piece
    placed_items: List[PlacedItem] = []
    sets_piece_counts: Dict[int, Counter] = defaultdict(Counter)
    sets_seen_instance_ids: Dict[int, set] = defaultdict(set)
    max_rigid_err = 0.0

    for idx, entry in enumerate(raw_placements):
        if not isinstance(entry, dict):
            violations.append(
                Violation(
                    code="SCHEMA_PLACEMENT_NOT_OBJECT",
                    condition="schema",
                    message=f"Placement #{idx} must be a JSON object.",
                    placement_index=idx,
                )
            )
            continue

        # Validate set_id
        if "set_id" not in entry or not _is_strict_int(entry["set_id"]):
            violations.append(
                Violation(
                    code="INVALID_SET_ID",
                    condition="set_completeness",
                    message=f"Placement #{idx} has missing or non-integer set_id: {entry.get('set_id')!r}.",
                    placement_index=idx,
                )
            )
            continue
        set_id = int(entry["set_id"])
        if set_id < 0:
            violations.append(
                Violation(
                    code="NEGATIVE_SET_ID",
                    condition="set_completeness",
                    message=f"Placement #{idx} has negative set_id={set_id}.",
                    placement_index=idx,
                    set_id=set_id,
                )
            )
            continue

        # Validate piece_id (accepts base id e.g. "A" OR official BTC instance id e.g. "A1", "A2", "B1")
        raw_pid = entry.get("piece_id", entry.get("id", entry.get("shape_id")))
        try:
            raw_piece_id = _normalize_piece_id(raw_pid)
        except ValueError:
            violations.append(
                Violation(
                    code="MISSING_PIECE_ID",
                    condition="set_completeness",
                    message=f"Placement #{idx} missing valid piece_id.",
                    placement_index=idx,
                    set_id=set_id,
                )
            )
            continue

        if raw_piece_id in problem.pieces:
            piece_id = raw_piece_id
            used_instance_id = False
        elif raw_piece_id in instance_to_base:
            piece_id = instance_to_base[raw_piece_id]
            used_instance_id = True
        else:
            violations.append(
                Violation(
                    code="UNKNOWN_PIECE_ID",
                    condition="set_completeness",
                    message=f"Placement #{idx} references unknown piece_id={raw_piece_id!r}.",
                    placement_index=idx,
                    set_id=set_id,
                    piece_id=raw_piece_id,
                )
            )
            continue

        if used_instance_id:
            if raw_piece_id in sets_seen_instance_ids[set_id]:
                violations.append(
                    Violation(
                        code="DUPLICATE_PIECE_INSTANCE",
                        condition="set_completeness",
                        message=(
                            f"Placement #{idx} duplicates instance piece_id={raw_piece_id!r} "
                            f"inside set_id={set_id}."
                        ),
                        placement_index=idx,
                        set_id=set_id,
                        piece_id=raw_piece_id,
                    )
                )
            sets_seen_instance_ids[set_id].add(raw_piece_id)

        spec = problem.pieces[piece_id]
        sets_piece_counts[set_id][piece_id] += 1

        # Optional declared type consistency
        declared_type = str(entry.get("type", entry.get("shape", ""))).strip().lower()
        if declared_type and declared_type != spec.piece_type:
            violations.append(
                Violation(
                    code="GEOMETRY_TYPE_MISMATCH",
                    condition="vertex_and_type",
                    message=(
                        f"Placement #{idx} (piece={piece_id}) declares type={declared_type!r}, "
                        f"expected {spec.piece_type!r}."
                    ),
                    placement_index=idx,
                    set_id=set_id,
                    piece_id=piece_id,
                )
            )
            continue

        if spec.piece_type == "circle":
            # KT-02: Circle MUST be represented analytically by center (+ optional radius; BTC Rule 7 takes radius from input)
            if "vertices" in entry and "center" not in entry:
                violations.append(
                    Violation(
                        code="CIRCLE_POLYGONIZED",
                        condition="vertex_and_type",
                        message=(
                            f"Placement #{idx} (piece={piece_id}) exported circle as polygon "
                            f"vertices; KT-02 forbids polygon approximation."
                        ),
                        placement_index=idx,
                        set_id=set_id,
                        piece_id=piece_id,
                    )
                )
                continue

            try:
                center = _parse_point(entry.get("center"), f"placement #{idx} center")
            except ValueError as exc:
                violations.append(
                    Violation(
                        code="INVALID_CIRCLE_CENTER",
                        condition="vertex_and_type",
                        message=str(exc),
                        placement_index=idx,
                        set_id=set_id,
                        piece_id=piece_id,
                    )
                )
                continue

            assert spec.radius is not None
            if "radius" in entry or "r" in entry:
                r_raw = entry.get("radius", entry.get("r"))
                if not _is_finite_number(r_raw) or float(r_raw) <= 0.0:
                    violations.append(
                        Violation(
                            code="INVALID_CIRCLE_RADIUS",
                            condition="vertex_and_type",
                            message=f"Placement #{idx} (piece={piece_id}) has invalid radius={r_raw!r}.",
                            placement_index=idx,
                            set_id=set_id,
                            piece_id=piece_id,
                        )
                    )
                    continue
                radius = float(r_raw)
                r_err = abs(radius - spec.radius)
                max_rigid_err = max(max_rigid_err, r_err)
                if r_err > rigid_tol:
                    violations.append(
                        Violation(
                            code="CIRCLE_RADIUS_MISMATCH",
                            condition="rigid_transform",
                            message=(
                                f"Placement #{idx} (set={set_id}, piece={piece_id}) radius mismatch: "
                                f"out={radius:.9f}, expected={spec.radius:.9f}, err={r_err:.3e} > {rigid_tol:.1e}."
                            ),
                            placement_index=idx,
                            set_id=set_id,
                            piece_id=piece_id,
                            measured_value=r_err,
                            threshold=rigid_tol,
                        )
                    )
            else:
                # Official BTC Rule Slide 7: circle placements provide `center`; radius comes from input.json
                radius = spec.radius

            # Condition 4: Circle boundary containment x_c in [r, L - r], y_c in [r, W - r]
            cx, cy = center
            if (
                cx - radius < -boundary_tol
                or cx + radius > problem.sheet_l + boundary_tol
                or cy - radius < -boundary_tol
                or cy + radius > problem.sheet_w + boundary_tol
            ):
                violations.append(
                    Violation(
                        code="OUT_OF_BOUNDS_CIRCLE",
                        condition="boundary",
                        message=(
                            f"Circle placement #{idx} (set={set_id}, piece={piece_id}) "
                            f"center=({cx:.6f}, {cy:.6f}), r={radius:.6f} exceeds "
                            f"[0, {problem.sheet_l}] x [0, {problem.sheet_w}]."
                        ),
                        placement_index=idx,
                        set_id=set_id,
                        piece_id=piece_id,
                        point_a=[cx, cy],
                    )
                )

            placed_items.append(
                PlacedItem(
                    index=idx,
                    set_id=set_id,
                    piece_id=piece_id,
                    piece_type="circle",
                    center=center,
                    radius=radius,
                    bbox=circle_bbox(center, radius),
                )
            )

        else:
            # Polygon piece
            raw_v = entry.get("vertices", entry.get("points", entry.get("polygon")))
            try:
                out_verts = _parse_vertices(raw_v, f"placement #{idx}")
            except ValueError as exc:
                violations.append(
                    Violation(
                        code="INVALID_POLYGON_VERTICES",
                        condition="vertex_and_type",
                        message=str(exc),
                        placement_index=idx,
                        set_id=set_id,
                        piece_id=piece_id,
                    )
                )
                continue

            # Condition 2: Exact vertex count (catches simplified polygons per KT-01)
            if len(out_verts) != len(spec.vertices):
                violations.append(
                    Violation(
                        code="VERTEX_COUNT_MISMATCH",
                        condition="vertex_and_type",
                        message=(
                            f"Placement #{idx} (set={set_id}, piece={piece_id}) has "
                            f"{len(out_verts)} vertices, expected {len(spec.vertices)} "
                            f"(KT-01 forbids simplified/missing vertices)."
                        ),
                        placement_index=idx,
                        set_id=set_id,
                        piece_id=piece_id,
                        measured_value=float(len(out_verts)),
                        threshold=float(len(spec.vertices)),
                    )
                )
                continue

            # Condition 3: Proper rigid transform (det=+1, exact vertex order, err <= 1e-6 mm)
            fit = fit_proper_rigid_2d(spec.vertices, out_verts)
            max_rigid_err = max(max_rigid_err, fit.max_error)
            if fit.max_error > rigid_tol:
                diag_code, diag_msg = diagnose_rigid_mismatch(spec.vertices, out_verts, tol=rigid_tol)
                violations.append(
                    Violation(
                        code=diag_code,
                        condition="rigid_transform",
                        message=(
                            f"Placement #{idx} (set={set_id}, piece={piece_id}) failed rigid transform "
                            f"(max_err={fit.max_error:.3e} mm > {rigid_tol:.1e} mm at vertex "
                            f"#{fit.worst_vertex_index}). {diag_msg}"
                        ),
                        placement_index=idx,
                        set_id=set_id,
                        piece_id=piece_id,
                        measured_value=fit.max_error,
                        threshold=rigid_tol,
                        point_a=list(out_verts[fit.worst_vertex_index]),
                    )
                )

            # Condition 4: Polygon boundary containment [0, L] x [0, W]
            bbox = polygon_bbox(out_verts)
            min_x, min_y, max_x, max_y = bbox
            if (
                min_x < -boundary_tol
                or max_x > problem.sheet_l + boundary_tol
                or min_y < -boundary_tol
                or max_y > problem.sheet_w + boundary_tol
            ):
                worst_pt = None
                for vx, vy in out_verts:
                    if (
                        vx < -boundary_tol
                        or vx > problem.sheet_l + boundary_tol
                        or vy < -boundary_tol
                        or vy > problem.sheet_w + boundary_tol
                    ):
                        worst_pt = [vx, vy]
                        break
                violations.append(
                    Violation(
                        code="OUT_OF_BOUNDS_POLYGON",
                        condition="boundary",
                        message=(
                            f"Polygon placement #{idx} (set={set_id}, piece={piece_id}) "
                            f"bbox=([{min_x:.6f}, {max_x:.6f}] x [{min_y:.6f}, {max_y:.6f}]) "
                            f"exceeds [0, {problem.sheet_l}] x [0, {problem.sheet_w}]."
                        ),
                        placement_index=idx,
                        set_id=set_id,
                        piece_id=piece_id,
                        point_a=worst_pt,
                    )
                )

            placed_items.append(
                PlacedItem(
                    index=idx,
                    set_id=set_id,
                    piece_id=piece_id,
                    piece_type="polygon",
                    vertices=out_verts,
                    bbox=bbox,
                    fitted_angle_rad=fit.angle_rad,
                )
            )

    # Condition 1: Complete set_id integrity check
    sorted_set_ids = sorted(sets_piece_counts.keys())
    n_raw = len(sorted_set_ids)

    if n_raw > 0:
        expected_zero = list(range(0, n_raw))
        expected_one = list(range(1, n_raw + 1))
        if set_id_indexing == "zero" and sorted_set_ids != expected_zero:
            violations.append(
                Violation(
                    code="SET_ID_NON_CONSECUTIVE",
                    condition="set_completeness",
                    message=f"set_id values must be 0..{n_raw - 1}, got {sorted_set_ids[:10]}.",
                )
            )
        elif set_id_indexing == "one" and sorted_set_ids != expected_one:
            violations.append(
                Violation(
                    code="SET_ID_NON_CONSECUTIVE",
                    condition="set_completeness",
                    message=f"set_id values must be 1..{n_raw}, got {sorted_set_ids[:10]}.",
                )
            )
        elif set_id_indexing == "auto" and sorted_set_ids not in (expected_zero, expected_one):
            violations.append(
                Violation(
                    code="SET_ID_NON_CONSECUTIVE",
                    condition="set_completeness",
                    message=(
                        f"set_id values must be consecutive 0..{n_raw - 1} or 1..{n_raw}, "
                        f"got {sorted_set_ids[:10]}."
                    ),
                )
            )

    for sid in sorted_set_ids:
        counts = sets_piece_counts[sid]
        for pid, spec in problem.pieces.items():
            actual = counts.get(pid, 0)
            if actual != spec.quantity:
                violations.append(
                    Violation(
                        code="INCOMPLETE_SET" if actual < spec.quantity else "DUPLICATE_PIECE_IN_SET",
                        condition="set_completeness",
                        message=(
                            f"set_id={sid} has {actual} copy(ies) of piece_id={pid!r}, "
                            f"expected exactly {spec.quantity}."
                        ),
                        set_id=sid,
                        piece_id=pid,
                        measured_value=float(actual),
                        threshold=float(spec.quantity),
                    )
                )

    # Condition 5: Exact Pairwise Clearance >= min_clearance (Sweep-and-Prune on X AABB)
    required_clearance = problem.min_clearance - clearance_tol
    sorted_items = sorted(placed_items, key=lambda it: it.bbox[0])
    min_clearance_seen: Optional[float] = None
    near_margin_pairs = 0

    for i in range(len(sorted_items)):
        item_a = sorted_items[i]
        ax_min, ay_min, ax_max, ay_max = item_a.bbox
        x_cutoff = ax_max + problem.min_clearance + DANGER_ZONE_MARGIN

        for j in range(i + 1, len(sorted_items)):
            item_b = sorted_items[j]
            bx_min, by_min, bx_max, by_max = item_b.bbox
            if bx_min > x_cutoff:
                break
            if by_min > ay_max + problem.min_clearance + DANGER_ZONE_MARGIN:
                continue
            if ay_min > by_max + problem.min_clearance + DANGER_ZONE_MARGIN:
                continue

            res: DistanceResult
            if item_a.piece_type == "circle" and item_b.piece_type == "circle":
                assert item_a.center is not None and item_a.radius is not None
                assert item_b.center is not None and item_b.radius is not None
                res = circle_to_circle_distance(
                    item_a.center, item_a.radius, item_b.center, item_b.radius
                )
            elif item_a.piece_type == "circle" and item_b.piece_type == "polygon":
                assert item_a.center is not None and item_a.radius is not None
                res = circle_to_polygon_distance(item_a.center, item_a.radius, item_b.vertices)
            elif item_a.piece_type == "polygon" and item_b.piece_type == "circle":
                assert item_b.center is not None and item_b.radius is not None
                rev_res = circle_to_polygon_distance(item_b.center, item_b.radius, item_a.vertices)
                res = DistanceResult(
                    distance=rev_res.distance,
                    overlapped=rev_res.overlapped,
                    point_a=rev_res.point_b,
                    point_b=rev_res.point_a,
                )
            else:
                res = polygon_to_polygon_distance(item_a.vertices, item_b.vertices)

            if min_clearance_seen is None or res.distance < min_clearance_seen:
                min_clearance_seen = res.distance

            if res.overlapped or res.distance < required_clearance:
                code = "PAIRWISE_OVERLAP" if res.overlapped or res.distance <= 0.0 else "CLEARANCE_VIOLATION"
                violations.append(
                    Violation(
                        code=code,
                        condition="clearance",
                        message=(
                            f"Placements #{item_a.index} (set={item_a.set_id}, piece={item_a.piece_id}) "
                            f"and #{item_b.index} (set={item_b.set_id}, piece={item_b.piece_id}) "
                            f"have clearance {res.distance:.9f} mm < {problem.min_clearance:.6f} mm."
                        ),
                        placement_index=item_a.index,
                        other_placement_index=item_b.index,
                        set_id=item_a.set_id,
                        piece_id=item_a.piece_id,
                        other_set_id=item_b.set_id,
                        other_piece_id=item_b.piece_id,
                        measured_value=res.distance,
                        threshold=problem.min_clearance,
                        point_a=list(res.point_a) if res.point_a else None,
                        point_b=list(res.point_b) if res.point_b else None,
                    )
                )
            elif res.distance < problem.min_clearance + DANGER_ZONE_MARGIN:
                near_margin_pairs += 1

    if near_margin_pairs > 0:
        warnings.append(
            f"{near_margin_pairs} piece pair(s) lie in the danger zone "
            f"[{problem.min_clearance:.6f}, {problem.min_clearance + DANGER_ZONE_MARGIN:.6f}) mm; "
            f"consider increasing Clipper2 offset delta slightly to avoid rounding boundary failures."
        )

    if cross_check_shapely:
        _cross_check_shapely_polygons(placed_items, problem.min_clearance, warnings)

    if enable_extensions:
        _check_extensions(problem, placed_items, violations)

    if not violations:
        return _build_report(
            "VALID",
            n_raw=n_raw,
            valid=True,
            min_clr=min_clearance_seen,
            max_rig=max_rigid_err,
        )

    # Classify primary failure status
    conds = {v.condition for v in violations}
    if "schema" in conds:
        status = "INVALID_SCHEMA"
    elif "set_completeness" in conds:
        status = "INVALID_SET"
    else:
        status = "INVALID_GEOMETRY"

    return _build_report(
        status,
        n_raw=n_raw,
        valid=False,
        min_clr=min_clearance_seen,
        max_rig=max_rigid_err,
    )


def verify_files(
    input_path: str | Path,
    output_path: str | Path,
    **kwargs: Any,
) -> CheckReport:
    """Load input.json and output.json from disk and verify completely."""
    problem = load_problem_input(input_path)
    sheet_area = problem.sheet_l * problem.sheet_w

    if not os.path.exists(output_path):
        return CheckReport(
            valid=False,
            status="INVALID_SCHEMA",
            n_raw=0,
            n_effective=0,
            n_max_theoretical=problem.n_max_theoretical,
            set_area=problem.set_area,
            sheet_area=sheet_area,
            wa=sheet_area,
            utilization_pct=0.0,
            min_clearance_mm=None,
            max_rigid_error_mm=0.0,
            runtime_sec=kwargs.get("runtime_sec"),
            piece_type_count=len(problem.pieces),
            pieces_per_set=problem.pieces_per_set,
            has_circles=problem.has_circles,
            has_concave=problem.has_concave,
            max_vertex_count=problem.max_vertex_count,
            max_piece_diameter=problem.max_piece_diameter,
            exceeds_sheet_width=problem.exceeds_sheet_width,
            violations=[
                Violation(
                    code="OUTPUT_FILE_MISSING",
                    condition="schema",
                    message=f"Output file does not exist: {output_path}",
                )
            ],
        )

    raw_text = Path(output_path).read_text(encoding="utf-8")
    try:
        output_data = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        return CheckReport(
            valid=False,
            status="INVALID_SCHEMA",
            n_raw=0,
            n_effective=0,
            n_max_theoretical=problem.n_max_theoretical,
            set_area=problem.set_area,
            sheet_area=sheet_area,
            wa=sheet_area,
            utilization_pct=0.0,
            min_clearance_mm=None,
            max_rigid_error_mm=0.0,
            runtime_sec=kwargs.get("runtime_sec"),
            piece_type_count=len(problem.pieces),
            pieces_per_set=problem.pieces_per_set,
            has_circles=problem.has_circles,
            has_concave=problem.has_concave,
            max_vertex_count=problem.max_vertex_count,
            max_piece_diameter=problem.max_piece_diameter,
            exceeds_sheet_width=problem.exceeds_sheet_width,
            violations=[
                Violation(
                    code="INVALID_JSON_SYNTAX",
                    condition="schema",
                    message=(
                        f"Failed to parse output.json (KT-03: ensure no debug logs in JSON): {exc}"
                    ),
                )
            ],
        )

    return verify_solution(problem, output_data, raw_output_text=raw_text, **kwargs)


def check(problem_raw: Dict[str, Any] | ProblemInput, output_data: Any, **kwargs: Any) -> int:
    """Compatibility helper for TV1/TV2 mutation tests (tools/test_validator.py).

    Returns n_effective if valid; raises ValueError with the primary violation if invalid.
    """
    problem = problem_raw if isinstance(problem_raw, ProblemInput) else parse_problem_input(problem_raw)
    report = verify_solution(problem, output_data, **kwargs)
    if not report.valid:
        detail = report.violations[0].message if report.violations else report.status
        raise ValueError(detail)
    return report.n_effective


def _build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="IT Hackathon 2026 Independent Local Checker (IEEE 754 double, 5 official rules)."
    )
    parser.add_argument("--input", "-i", dest="input_path", help="Path to input.json")
    parser.add_argument("--output", "-o", dest="output_path", help="Path to output.json")
    parser.add_argument("pos_input", nargs="?", help="Optional positional input.json")
    parser.add_argument("pos_output", nargs="?", help="Optional positional output.json")
    parser.add_argument("--json-out", help="Write full JSON report to this file")
    parser.add_argument("--runtime-sec", type=float, default=None, help="Measured solver runtime in seconds")
    parser.add_argument("--max-runtime", type=float, default=DEFAULT_MAX_RUNTIME_SEC, help="Timeout limit (default 120s)")
    parser.add_argument("--rigid-tol", type=float, default=DEFAULT_RIGID_TOL, help="Rigid transform error tol (mm)")
    parser.add_argument("--boundary-tol", type=float, default=0.0, help="Boundary containment tolerance (mm)")
    parser.add_argument("--clearance-tol", type=float, default=0.0, help="Clearance tolerance (mm)")
    parser.add_argument(
        "--set-id-indexing",
        choices=("auto", "zero", "one"),
        default="auto",
        help="Accepted set_id numbering convention (default: auto = 0..n-1 or 1..n)",
    )
    parser.add_argument("--strict-precision", action="store_true", help="Fail if floats have < 9 decimal digits")
    parser.add_argument("--cross-check-shapely", action="store_true", help="Cross-check polygon distances with Shapely")
    parser.add_argument("--enable-extensions", action="store_true", help="Enable TL-02 Finals extension validators")
    parser.add_argument("--json", action="store_true", dest="print_json", help="Print JSON report to stdout")
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = _build_arg_parser()
    args = parser.parse_args(argv)

    input_path = args.input_path or args.pos_input
    output_path = args.output_path or args.pos_output
    if not input_path or not output_path:
        parser.error("Both --input and --output (or two positional paths) are required.")

    report = verify_files(
        input_path,
        output_path,
        runtime_sec=args.runtime_sec,
        max_runtime_sec=args.max_runtime,
        rigid_tol=args.rigid_tol,
        boundary_tol=args.boundary_tol,
        clearance_tol=args.clearance_tol,
        set_id_indexing=args.set_id_indexing,
        strict_precision=args.strict_precision,
        cross_check_shapely=args.cross_check_shapely,
        enable_extensions=args.enable_extensions,
    )

    payload = report.to_dict()
    if args.json_out:
        Path(args.json_out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.json_out).write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

    if args.print_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
    else:
        clr_str = f"{report.min_clearance_mm:.6f} mm" if report.min_clearance_mm is not None else "N/A"
        print(
            f"[{report.status}] valid={report.valid} | n={report.n_effective}/{report.n_max_theoretical} "
            f"(raw={report.n_raw}) | WA={report.wa:.4f} mm^2 | util={report.utilization_pct:.2f}% | "
            f"min_clearance={clr_str} | max_rigid_err={report.max_rigid_error_mm:.3e} mm"
        )
        for warn in report.warnings:
            print(f"  WARN: {warn}")
        for viol in report.violations[:20]:
            print(f"  FAIL [{viol.code}] ({viol.condition}): {viol.message}")
        if len(report.violations) > 20:
            print(f"  ... and {len(report.violations) - 20} more violation(s).")

    return 0 if report.valid else 1


if __name__ == "__main__":
    raise SystemExit(main())
