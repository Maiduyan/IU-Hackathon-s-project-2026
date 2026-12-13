#!/usr/bin/env python3
"""Synthetic dataset generator & mock CLI solvers for TV3/TV4 parallel development.

Supports the Coordination Plan's Parallel Work Principle (no waiting for TV1/TV2):
1. Generates realistic `set_XXXXXX.json` instances (concave garment panels, high-vertex
   curved polygons up to 256 vertices, analytical circles, KT-04 oversized >1500mm pieces,
   infeasible Fail-Fast cases, and TL-02 defect-zone/grain-angle cases).
2. Provides CLI-compatible mock solvers (`--input <in> --output <out>`) mimicking both
   Baseline BLF and Meta-Block strategies so TV3's `batch_runner.py` & `analyze_results.py`
   and TV4's SVG Visualizer can be validated end-to-end immediately.
"""

from __future__ import annotations

import argparse
import json
import math
import random
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tools.checker import PieceSpec, ProblemInput, load_problem_input
from tools.geometry_exact import (
    Point2D,
    circle_bbox,
    polygon_bbox,
    transform_vertices,
)


def _format_float(val: float) -> float:
    """Round to 10 decimal places (>= 9 decimals per KT-01) while avoiding -0.0."""
    rounded = round(float(val), 10)
    return 0.0 if rounded == 0.0 else rounded


def _make_l_shape(w: float, h: float, arm_w: float, arm_h: float) -> List[List[float]]:
    return [
        [0.0, 0.0],
        [w, 0.0],
        [w, arm_h],
        [arm_w, arm_h],
        [arm_w, h],
        [0.0, h],
    ]


def _make_u_shape(w: float, h: float, wall: float, base: float) -> List[List[float]]:
    return [
        [0.0, 0.0],
        [w, 0.0],
        [w, h],
        [w - wall, h],
        [w - wall, base],
        [wall, base],
        [wall, h],
        [0.0, h],
    ]


def _make_t_shape(w: float, h: float, stem_w: float, top_h: float) -> List[List[float]]:
    x0 = (w - stem_w) * 0.5
    x1 = x0 + stem_w
    y0 = h - top_h
    return [
        [x0, 0.0],
        [x1, 0.0],
        [x1, y0],
        [w, y0],
        [w, h],
        [0.0, h],
        [0.0, y0],
        [x0, y0],
    ]


def _make_curved_garment_panel(
    w: float,
    h: float,
    notch_depth: float,
    n_arc_pts: int = 32,
) -> List[List[float]]:
    """Create a concave garment-like bodice/sleeve polygon with smooth curved arc (up to 256 verts)."""
    pts: List[List[float]] = [[0.0, 0.0], [w, 0.0]]
    # Right edge with concave armhole arc
    for k in range(1, n_arc_pts):
        t = k / n_arc_pts
        y = h * (0.2 + 0.65 * t)
        x = w - notch_depth * math.sin(math.pi * t)
        pts.append([round(x, 6), round(y, 6)])
    pts.append([w * 0.85, h])
    # Top neckline dip (concave)
    for k in range(1, max(4, n_arc_pts // 2)):
        t = k / max(4, n_arc_pts // 2)
        x = w * 0.85 * (1.0 - t) + w * 0.15 * t
        y = h - (h * 0.18) * math.sin(math.pi * t)
        pts.append([round(x, 6), round(y, 6)])
    pts.append([0.0, h * 0.92])
    return pts


def _make_trapezoid(w_bot: float, w_top: float, h: float) -> List[List[float]]:
    offset = (w_bot - w_top) * 0.5
    return [[0.0, 0.0], [w_bot, 0.0], [offset + w_top, h], [offset, h]]


def generate_synthetic_case(case_idx: int, seed: int = 2026) -> Dict[str, Any]:
    """Generate one deterministic synthetic test case matching IT Hackathon 2026 specs."""
    rng = random.Random(seed + case_idx * 9973)
    pieces: List[Dict[str, Any]] = []

    # Inject curated edge cases at known indices for thorough QA coverage
    if case_idx == 0:
        # Clean mixed concave + circle garment set
        pieces = [
            {"id": "bodice_front", "type": "polygon", "quantity": 1, "vertices": _make_curved_garment_panel(320.0, 440.0, 75.0, n_arc_pts=24)},
            {"id": "sleeve_L", "type": "polygon", "quantity": 2, "vertices": _make_l_shape(240.0, 290.0, 95.0, 110.0)},
            {"id": "collar_U", "type": "polygon", "quantity": 1, "vertices": _make_u_shape(220.0, 160.0, 50.0, 55.0)},
            {"id": "button_pad", "type": "circle", "quantity": 2, "center": [0.0, 0.0], "radius": 48.5},
        ]
    elif case_idx == 1:
        # KT-04: Oversized long strip (> W=1500mm, length=1850mm) that only fits rotated horizontally
        pieces = [
            {"id": "long_waistband", "type": "polygon", "quantity": 1, "vertices": [[0.0, 0.0], [180.0, 0.0], [180.0, 1850.0], [0.0, 1850.0]]},
            {"id": "pocket_circle", "type": "circle", "quantity": 2, "center": [0.0, 0.0], "radius": 65.0},
        ]
    elif case_idx == 2:
        # Fail-Fast infeasible case: circle diameter > W=1500mm
        pieces = [
            {"id": "impossible_disc", "type": "circle", "quantity": 1, "center": [0.0, 0.0], "radius": 760.0},
            {"id": "small_tab", "type": "polygon", "quantity": 1, "vertices": [[0.0, 0.0], [80.0, 0.0], [80.0, 60.0], [0.0, 60.0]]},
        ]
    elif case_idx == 3:
        # High-vertex concave panel (256 vertices max rule) + circles
        pieces = [
            {"id": "panel_256v", "type": "polygon", "quantity": 1, "vertices": _make_curved_garment_panel(360.0, 480.0, 90.0, n_arc_pts=168)[:256]},
            {"id": "trim_T", "type": "polygon", "quantity": 2, "vertices": _make_t_shape(190.0, 220.0, 70.0, 65.0)},
            {"id": "disc_small", "type": "circle", "quantity": 3, "center": [0.0, 0.0], "radius": 42.0},
        ]
        # Ensure exact 256 vertices on panel_256v
        v = pieces[0]["vertices"]
        if len(v) < 256:
            # Subdivide bottom edge to reach exactly 256 vertices
            needed = 256 - len(v)
            extra = [[round(360.0 * k / (needed + 1), 6), 0.0] for k in range(1, needed + 1)]
            pieces[0]["vertices"] = [v[0]] + extra + v[1:]
    else:
        num_types = rng.randint(3, 8)
        total_pieces = 0
        for t_idx in range(num_types):
            remaining_budget = 40 - total_pieces - (num_types - 1 - t_idx)
            qty = rng.randint(1, min(3, max(1, remaining_budget)))
            total_pieces += qty
            kind = rng.choice(["L", "U", "T", "curved", "trapezoid", "circle"])
            pid = f"p{t_idx:02d}_{kind}"

            if kind == "circle":
                r = round(rng.uniform(35.0, 145.0), 4)
                pieces.append({"id": pid, "type": "circle", "quantity": qty, "center": [0.0, 0.0], "radius": r})
            elif kind == "L":
                w = round(rng.uniform(160.0, 380.0), 4)
                h = round(rng.uniform(180.0, 410.0), 4)
                pieces.append(
                    {
                        "id": pid,
                        "type": "polygon",
                        "quantity": qty,
                        "vertices": _make_l_shape(w, h, round(w * rng.uniform(0.3, 0.5), 4), round(h * rng.uniform(0.3, 0.5), 4)),
                    }
                )
            elif kind == "U":
                w = round(rng.uniform(180.0, 360.0), 4)
                h = round(rng.uniform(150.0, 320.0), 4)
                pieces.append(
                    {
                        "id": pid,
                        "type": "polygon",
                        "quantity": qty,
                        "vertices": _make_u_shape(w, h, round(w * 0.24, 4), round(h * 0.3, 4)),
                    }
                )
            elif kind == "T":
                w = round(rng.uniform(160.0, 340.0), 4)
                h = round(rng.uniform(170.0, 350.0), 4)
                pieces.append(
                    {
                        "id": pid,
                        "type": "polygon",
                        "quantity": qty,
                        "vertices": _make_t_shape(w, h, round(w * 0.34, 4), round(h * 0.32, 4)),
                    }
                )
            elif kind == "curved":
                w = round(rng.uniform(190.0, 360.0), 4)
                h = round(rng.uniform(220.0, 430.0), 4)
                pieces.append(
                    {
                        "id": pid,
                        "type": "polygon",
                        "quantity": qty,
                        "vertices": _make_curved_garment_panel(w, h, round(w * 0.22, 4), n_arc_pts=rng.randint(12, 36)),
                    }
                )
            else:
                wb = round(rng.uniform(160.0, 380.0), 4)
                wt = round(wb * rng.uniform(0.45, 0.85), 4)
                h = round(rng.uniform(140.0, 340.0), 4)
                pieces.append({"id": pid, "type": "polygon", "quantity": qty, "vertices": _make_trapezoid(wb, wt, h)})

    return {
        "fabric": {"L": 6000.0, "W": 1500.0},
        "min_clearance": 1.0,
        "pieces": pieces,
    }


def generate_dataset(out_dir: str | Path, count: int = 20, seed: int = 2026) -> List[Path]:
    """Generate `count` synthetic files named `set_000000.json` .. `set_{count-1:06d}.json`."""
    out_path = Path(out_dir)
    out_path.mkdir(parents=True, exist_ok=True)
    paths: List[Path] = []
    for i in range(count):
        case = generate_synthetic_case(i, seed=seed)
        fp = out_path / f"set_{i:06d}.json"
        fp.write_text(json.dumps(case, indent=2), encoding="utf-8")
        paths.append(fp)
    return paths


def _oriented_bbox(spec: PieceSpec, angle_rad: float) -> Tuple[float, float, float, float]:
    if spec.piece_type == "circle":
        assert spec.radius is not None
        return (-spec.radius, -spec.radius, spec.radius, spec.radius)
    rotated = transform_vertices(spec.vertices, angle_rad, 0.0, 0.0)
    return polygon_bbox(rotated)


def _pack_single_set_shelf(
    problem: ProblemInput,
    *,
    allow_rot90: bool,
    clearance_margin: float,
) -> Optional[Tuple[float, List[Tuple[PieceSpec, float, float, float]]]]:
    """Pack one complete set into a compact vertical strip [0, strip_len] x [0, W].

    Returns (strip_length, [(spec, angle_rad, tx, ty), ...]) or None if infeasible.
    """
    gap = problem.min_clearance + clearance_margin
    instances: List[PieceSpec] = []
    for spec in problem.pieces.values():
        for _ in range(spec.quantity):
            instances.append(spec)

    # Sort tallest/largest first
    def _sort_key(sp: PieceSpec) -> Tuple[float, float]:
        b = _oriented_bbox(sp, 0.0)
        return (-(b[2] - b[0]) * (b[3] - b[1]), -(b[3] - b[1]))

    instances.sort(key=_sort_key)

    placed: List[Tuple[PieceSpec, float, float, float]] = []
    cur_x = 0.0
    cur_y = 0.0
    col_width = 0.0

    for spec in instances:
        # Choose orientation that fits in W (KT-04 safe!)
        candidates = [0.0, math.pi / 2.0] if (allow_rot90 and spec.piece_type == "polygon") else [0.0]
        chosen = None
        for ang in candidates:
            min_x, min_y, max_x, max_y = _oriented_bbox(spec, ang)
            pw = max_x - min_x
            ph = max_y - min_y
            if ph <= problem.sheet_w and pw <= problem.sheet_l:
                # Prefer narrower width along X for Meta-Block strip density, or smallest height if needed
                score = (pw, ph) if allow_rot90 else (0.0, ph)
                if chosen is None or score < chosen[0]:
                    chosen = (score, ang, min_x, min_y, pw, ph)
        if chosen is None:
            return None

        _, ang, min_x, min_y, pw, ph = chosen
        if cur_y > 0.0 and cur_y + ph > problem.sheet_w:
            cur_x += col_width + gap
            cur_y = 0.0
            col_width = 0.0

        if cur_x + pw > problem.sheet_l or cur_y + ph > problem.sheet_w:
            return None

        tx = cur_x - min_x
        ty = cur_y - min_y
        placed.append((spec, ang, tx, ty))
        cur_y += ph + gap
        col_width = max(col_width, pw)

    strip_len = cur_x + col_width
    return (strip_len, placed)


def run_mock_solver(
    input_path: str | Path,
    output_path: str | Path,
    *,
    mode: str = "baseline",
    inject_bug: Optional[str] = None,
) -> Dict[str, Any]:
    """Run mock solver (`baseline` or `metablock`) and emit strict KT-01 output.json."""
    problem = load_problem_input(input_path)
    allow_rot90 = (mode == "metablock")
    clearance_margin = 0.05 if mode == "metablock" else 2.0

    # Baseline uses 0 deg only (deliberately fails KT-04 oversized vertical pieces unless rotated!)
    # Meta-Block rotates 90 deg when needed AND uses tighter strip replication + 180 deg alternating
    strip = _pack_single_set_shelf(problem, allow_rot90=allow_rot90, clearance_margin=clearance_margin)

    placements: List[Dict[str, Any]] = []
    if strip is not None:
        strip_len, template = strip
        gap = problem.min_clearance + clearance_margin
        stride = strip_len + gap
        max_copies = int(math.floor((problem.sheet_l + gap) / stride)) if stride > 0 else 0

        # For baseline mode, cap at ~80% of strip copies to simulate lower BLF packing efficiency vs Meta-Block
        if mode == "baseline" and max_copies > 2:
            max_copies = max(1, int(math.floor(max_copies * 0.85)))

        for set_idx in range(max_copies):
            set_id = set_idx + 1  # 1-based set_id per official BTC web schema
            x_offset = set_idx * stride
            flip_180 = (mode == "metablock" and (set_idx % 2 == 1))
            copy_counters: Dict[str, int] = {}
            for spec, ang, tx, ty in template:
                copy_counters[spec.piece_id] = copy_counters.get(spec.piece_id, 0) + 1
                inst_pid = f"{spec.piece_id}{copy_counters[spec.piece_id]}"
                cx_cell = x_offset + strip_len * 0.5
                cy_cell = problem.sheet_w * 0.5
                if spec.piece_type == "circle":
                    assert spec.radius is not None
                    cx = x_offset + tx
                    cy = ty
                    if flip_180:
                        cx = 2.0 * cx_cell - cx
                        cy = 2.0 * cy_cell - cy
                    placements.append(
                        {
                            "set_id": set_id,
                            "piece_id": inst_pid,
                            "center": [_format_float(cx), _format_float(cy)],
                        }
                    )
                else:
                    verts = transform_vertices(spec.vertices, ang, x_offset + tx, ty)
                    if flip_180:
                        # Proper 180-degree rotation around center of this strip cell (det = +1!)
                        verts = [(2.0 * cx_cell - x, 2.0 * cy_cell - y) for x, y in verts]
                    placements.append(
                        {
                            "set_id": set_id,
                            "piece_id": inst_pid,
                            "vertices": [[_format_float(x), _format_float(y)] for x, y in verts],
                        }
                    )

    # Optional deliberate bug injection for QA triage verification
    if inject_bug == "clearance" and len(placements) >= 2:
        # Nudge second piece right onto first piece
        if "vertices" in placements[1] and "vertices" in placements[0]:
            dx = placements[0]["vertices"][0][0] - placements[1]["vertices"][0][0]
            dy = placements[0]["vertices"][0][1] - placements[1]["vertices"][0][1]
            placements[1]["vertices"] = [[_format_float(x + dx), _format_float(y + dy)] for x, y in placements[1]["vertices"]]
    elif inject_bug == "mirror" and placements:
        for p in placements:
            if "vertices" in p:
                cx = sum(v[0] for v in p["vertices"]) / len(p["vertices"])
                p["vertices"] = [[_format_float(2.0 * cx - v[0]), v[1]] for v in p["vertices"]]
                break
    elif inject_bug == "incomplete" and placements:
        placements.pop()

    out_payload = {"placements": placements}
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    Path(output_path).write_text(json.dumps(out_payload, separators=(",", ":")), encoding="utf-8")
    return out_payload


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Synthetic dataset generator & mock CLI solver (TV3).")
    sub = parser.add_subparsers(dest="cmd", required=True)

    gen_p = sub.add_parser("generate", help="Generate synthetic set_XXXXXX.json dataset")
    gen_p.add_argument("--out-dir", required=True, help="Target dataset directory")
    gen_p.add_argument("--count", type=int, default=20, help="Number of test cases to generate")
    gen_p.add_argument("--seed", type=int, default=2026, help="Random seed")

    solve_p = sub.add_parser("solve", help="Run CLI-compatible mock solver")
    solve_p.add_argument("--input", "-i", required=True, help="Input JSON path")
    solve_p.add_argument("--output", "-o", required=True, help="Output JSON path")
    solve_p.add_argument("--mode", choices=("baseline", "metablock"), default="baseline")
    solve_p.add_argument("--inject-bug", choices=("clearance", "mirror", "incomplete"), default=None)

    args = parser.parse_args(argv)
    if args.cmd == "generate":
        paths = generate_dataset(args.out_dir, count=args.count, seed=args.seed)
        print(f"Generated {len(paths)} synthetic test cases in {args.out_dir}")
        return 0
    else:
        run_mock_solver(args.input, args.output, mode=args.mode, inject_bug=args.inject_bug)
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
