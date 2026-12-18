"""Shadow packer: mo phong constructive one_run_guided cua engine
khong can build C++.

Giong engine solver.cpp:
  1. Trich 12 dac trung moi loai mienh (features.py).
  2. Forward MLP (numpy tu neural_weights.npz) -> priority + 16 logit goc.
  3. Sap xep loai mienh theo priority giam dan.
  4. Gia tri khoang boi GAP=1.06 (engine/include/geometry.h).
  5. Ung vien vi tri = 3 goc AABB cua cac mienh da dat, sap xep theo y/x.
  6. Kiem tra khoang cach Euclidean chinh xac (geometry_exact) chi voi cac
     mienh lien gan trong lưới khong gian (cell=80).
  7. Tra so luong set toi da, su dung vai, max_x.

Duoc dung de chao MLP tren cac file held-out (khong can engine build).
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from pathlib import Path
from typing import Optional

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
for _cand in [ROOT.parent / "it-hackathon-2026" / "tools",
              Path(r"D:\it-hackathon-2026\tools"),
              Path(r"D:\Train Model\it-hackathon-2026\tools")]:
    if _cand.is_dir():
        sys.path.insert(0, str(_cand))
        break

from features import extract_features  # noqa: E402
from geometry_exact import (  # noqa: E402
    circle_to_circle_distance,
    circle_to_polygon_distance,
    polygon_to_polygon_distance,
)

GAP = 1.06
CLEARANCE = GAP - 1e-6
PI = math.acos(-1.0)
CELL = 80.0
FALLBACK_DEG = [0, 180, 90, 270, 30, -30, 60, -60]


class MLP:
    def __init__(self, npz_path: Path) -> None:
        d = np.load(npz_path, allow_pickle=False)
        self.W1 = d["W1"].astype(np.float64)
        self.b1 = d["b1"].astype(np.float64)
        self.W2 = d["W2"].astype(np.float64)
        self.b2 = d["b2"].astype(np.float64)
        self.W3 = d["W3"].astype(np.float64)
        self.b3 = d["b3"].astype(np.float64)

    def forward(self, x: np.ndarray) -> np.ndarray:
        z1 = x @ self.W1.T + self.b1
        a1 = np.maximum(z1, 0.0)
        z2 = a1 @ self.W2.T + self.b2
        a2 = np.maximum(z2, 0.0)
        return a2 @ self.W3.T + self.b3


def _polygon_area(points: np.ndarray) -> float:
    total = 0.0
    n = len(points)
    for i in range(n):
        x1, y1 = points[i]
        x2, y2 = points[(i + 1) % n]
        total += x1 * y2 - x2 * y1
    return abs(total) * 0.5


def _bounds(points: np.ndarray):
    return (
        float(points[:, 0].min()),
        float(points[:, 1].min()),
        float(points[:, 0].max()),
        float(points[:, 1].max()),
    )


def _piece_polygon(piece: dict, theta: float) -> np.ndarray:
    if piece.get("radius") is not None:
        r = float(piece["radius"])
        return np.array(
            [[r * math.cos(2 * PI * k / 64), r * math.sin(2 * PI * k / 64)] for k in range(64)],
            dtype=np.float64,
        )
    pts = np.asarray(piece["vertices"], dtype=np.float64).reshape(-1, 2)
    c = math.cos(theta)
    s = math.sin(theta)
    return np.column_stack((pts[:, 0] * c - pts[:, 1] * s, pts[:, 0] * s + pts[:, 1] * c))


def _dist_between(a_verts, a_circle, b_verts, b_circle) -> float:
    if a_circle and b_circle:
        ra = math.hypot(a_verts[1, 0] - a_verts[0, 0], a_verts[1, 1] - a_verts[0, 1]) / 2.0
        rb = math.hypot(b_verts[1, 0] - b_verts[0, 0], b_verts[1, 1] - b_verts[0, 1]) / 2.0
        ca = a_verts.mean(axis=0)
        cb = b_verts.mean(axis=0)
        return float(circle_to_circle_distance(tuple(ca), ra, tuple(cb), rb).distance)
    if a_circle:
        ca = a_verts.mean(axis=0)
        ra = math.hypot(a_verts[1, 0] - a_verts[0, 0], a_verts[1, 1] - a_verts[0, 1]) / 2.0
        return float(circle_to_polygon_distance(tuple(ca), ra,
                                                [tuple(p) for p in b_verts]).distance)
    if b_circle:
        cb = b_verts.mean(axis=0)
        rb = math.hypot(b_verts[1, 0] - b_verts[0, 0], b_verts[1, 1] - b_verts[0, 1]) / 2.0
        return float(circle_to_polygon_distance(tuple(cb), rb,
                                                [tuple(p) for p in a_verts]).distance)
    return float(polygon_to_polygon_distance(
        [tuple(p) for p in a_verts], [tuple(p) for p in b_verts]
    ).distance)


class Grid:
    def __init__(self, cell: float = CELL) -> None:
        self.cell = cell
        self.cells: dict[int, list[int]] = {}
        self.seen: list[int] = []
        self.gen = 1

    def _key(self, gx: int, gy: int) -> int:
        return (gx << 20) ^ gy

    def insert(self, pid: int, box) -> None:
        bx0, by0, bx1, by1 = box
        gx0 = int(math.floor(bx0 / self.cell))
        gx1 = int(math.floor(bx1 / self.cell))
        gy0 = int(math.floor(by0 / self.cell))
        gy1 = int(math.floor(by1 / self.cell))
        if pid >= len(self.seen):
            self.seen.extend([0] * (pid + 1 - len(self.seen)))
        for gx in range(gx0, gx1 + 1):
            for gy in range(gy0, gy1 + 1):
                k = self._key(gx, gy)
                self.cells.setdefault(k, []).append(pid)

    def query(self, box, out: list[int]) -> None:
        out.clear()
        self.gen += 1
        bx0, by0, bx1, by1 = box
        gx0 = int(math.floor(bx0 / self.cell))
        gx1 = int(math.floor(bx1 / self.cell))
        gy0 = int(math.floor(by0 / self.cell))
        gy1 = int(math.floor(by1 / self.cell))
        for gx in range(gx0, gx1 + 1):
            for gy in range(gy0, gy1 + 1):
                for pid in self.cells.get(self._key(gx, gy), ()):
                    if self.seen[pid] != self.gen:
                        self.seen[pid] = self.gen
                        out.append(pid)


class ShadowPacker:
    def __init__(self, problem: dict, mlp: MLP) -> None:
        self.L = float(problem["L"])
        self.W = float(problem["W"])
        self.types = problem["pieces"]
        self.mlp = mlp

    def warm_start(self):
        feats, _ids = extract_features(
            {"L": self.L, "W": self.W, "pieces": self.types}, strip_width=self.W
        )
        out = self.mlp.forward(feats)
        priority = out[:, 0]
        logits = out[:, 1:]
        order = np.argsort(-priority, kind="mergesort")
        top1 = np.argmax(logits, axis=1)
        top3 = np.argsort(-logits, axis=1)[:, :3]
        return order, priority, top1, top3, feats

    def candidate_angles(self, type_idx: int, top1: np.ndarray, top3: np.ndarray,
                         use_top3: bool) -> list[float]:
        piece = self.types[type_idx]
        if piece.get("radius") is not None:
            return [0.0]
        rad_per_bin = 2.0 * PI / 16.0
        cands = []
        if use_top3:
            for j in range(3):
                cands.append(float(top3[type_idx, j]) * rad_per_bin)
        else:
            cands.append(float(top1[type_idx]) * rad_per_bin)
        for deg in FALLBACK_DEG:
            cands.append(math.radians(deg))
        out = []
        for a in cands:
            an = a % (2 * PI)
            if not any(abs(an - e) < 1e-3 or abs(abs(an - e) - 2 * PI) < 1e-3 for e in out):
                out.append(an)
        return out

    def _feasible(self, verts, box, used, grid: Grid) -> bool:
        bx0, by0, bx1, by1 = box
        if bx0 < -1e-7 or by0 < -1e-7 or bx1 > self.L + 1e-7 or by1 > self.W + 1e-7:
            return False
        q = (bx0 - GAP, by0 - GAP, bx1 + GAP, by1 + GAP)
        nearby: list[int] = []
        grid.query(q, nearby)
        for pid in nearby:
            uv, ub = used[pid]
            ux0, uy0, ux1, uy1 = ub
            if not (q[0] <= ux1 + GAP and ux0 <= q[2] + GAP and q[1] <= uy1 + GAP and uy0 <= q[3] + GAP):
                continue
            if _dist_between(verts, False, uv, False) < CLEARANCE:
                return False
        return True

    def run_set(self, order: np.ndarray, top1: np.ndarray, top3: np.ndarray,
                use_top3: bool, prefer_x: bool, max_sets: int):
        used: list[tuple[np.ndarray, tuple]] = []
        grid = Grid()
        corners = [(0.0, 0.0)]
        placed_total = 0
        max_x = 0.0
        set_count = 0
        M = len(order)

        for _ in range(max_sets):
            mark = len(used)
            ok = True
            placed_in_set = 0
            for type_idx in order:
                type_idx = int(type_idx)
                piece = self.types[type_idx]
                qty = int(piece.get("quantity", 1))
                for _rep in range(qty):
                    placed = False
                    cands = sorted(corners, key=lambda c: (c[0], c[1]) if prefer_x else (c[1], c[0]))
                    uniq = []
                    seen = set()
                    for c in cands:
                        k = (round(c[0], 6), round(c[1], 6))
                        if k in seen:
                            continue
                        seen.add(k)
                        uniq.append(c)
                    for cx, cy in uniq:
                        if cy > self.W + 1e-7 or cx > self.L + 1e-7:
                            continue
                        for ang in self.candidate_angles(type_idx, top1, top3, use_top3):
                            verts, box = _place(piece, ang, cx, cy)
                            if self._feasible(verts, box, used, grid):
                                pid = len(used)
                                used.append((verts, box))
                                grid.insert(pid, box)
                                bx0, by0, bx1, by1 = box
                                corners.append((bx1 + GAP, by0))
                                corners.append((bx0, by1 + GAP))
                                corners.append((bx1 + GAP, by1 + GAP))
                                max_x = max(max_x, bx1)
                                placed = True
                                placed_in_set += 1
                                break
                        if placed:
                            break
                    if not placed:
                        ok = False
                        break
                if not ok:
                    break
            if not ok:
                break
            set_count += 1
            placed_total += placed_in_set

        return {
            "sets": set_count,
            "pieces": placed_total,
            "max_x": max_x,
            "utilization": set_count * self._set_area() / (self.L * self.W),
        }

    def _set_area(self) -> float:
        return sum(float(t.get("area", 0.0)) * int(t.get("quantity", 1)) for t in self.types)

    def pack(self, use_top3: bool = False, prefer_x: bool = False, max_sets: int = 200):
        order, _priority, top1, top3, _feats = self.warm_start()
        return self.run_set(order, top1, top3, use_top3, prefer_x, max_sets)


def _place(piece: dict, theta: float, x0: float, y0: float):
    poly = _piece_polygon(piece, theta)
    bx0, by0, bx1, by1 = _bounds(poly)
    dx, dy = x0 - bx0, y0 - by0
    verts = poly + np.array([dx, dy])
    return verts, (x0, y0, bx1 + dx, by1 + dy)


def pack_file(json_path: Path, mlp: MLP, use_top3: bool = False,
              prefer_x: bool = False, max_sets: int = 200) -> dict:
    with json_path.open(encoding="utf-8") as f:
        problem = json.load(f)
    packer = ShadowPacker(problem, mlp)
    res = packer.pack(use_top3=use_top3, prefer_x=prefer_x, max_sets=max_sets)
    res["file"] = json_path.name
    res["n_ub"] = problem.get("n_ub", 0)
    res["area_set"] = packer._set_area()
    res["L"] = problem["L"]
    res["W"] = problem["W"]
    return res


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Shadow packer (giong engine constructive)")
    parser.add_argument("--input-dir", type=Path, required=True)
    parser.add_argument("--model", type=Path, required=True, help="neural_weights.npz")
    parser.add_argument("--limit", type=int, default=50)
    parser.add_argument("--offset", type=int, default=0)
    parser.add_argument("--use-top3", action="store_true")
    parser.add_argument("--prefer-x", action="store_true")
    parser.add_argument("--max-sets", type=int, default=200)
    parser.add_argument("--output", type=Path, default=HERE / "shadow_result.csv")
    args = parser.parse_args(argv)

    mlp = MLP(args.model)
    files = sorted(args.input_dir.glob("set_*.json"))[args.offset : args.offset + args.limit]
    rows = []
    for path in files:
        try:
            r = pack_file(path, mlp, use_top3=args.use_top3,
                          prefer_x=args.prefer_x, max_sets=args.max_sets)
            rows.append(r)
            print(f"{r['file']}: n={r['sets']} n_ub={r['n_ub']} "
                  f"util={r['utilization']*100:.2f}% pieces={r['pieces']}")
        except Exception as exc:  # pragma: no cover
            print(f"{path.name}: ERROR {exc}", file=sys.stderr)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(
            f,
            fieldnames=["file", "sets", "n_ub", "utilization", "pieces", "max_x",
                        "area_set", "L", "W"],
        )
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k) for k in w.fieldnames})

    if rows:
        mean_n = sum(r["sets"] for r in rows) / len(rows)
        mean_util = sum(r["utilization"] for r in rows) / len(rows)
        print(f"\nFiles={len(rows)} mean_n={mean_n:.3f} mean_util={mean_util*100:.2f}%")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
