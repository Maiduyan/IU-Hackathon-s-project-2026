"""12 đặc trưng hình học bất biến tịnh tiến cho bài toán nesting.

Nguồn dữ liệu: {"L":6000,"W":1500,"pieces":[{"id","quantity","vertices"} |
{"id","quantity","radius"}]}

Quy ước hình tròn: vertex_count = 64, OBB = 2r x 2r.

Toàn bộ thuật toán ở đây được cài đặt song song 1-1 trong
``feature_extractor.hpp`` để bảo đảm parity (sai số < 1e-5).
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

FEATURE_NAMES = [
    "area",
    "perimeter",
    "obb_w",
    "obb_h",
    "rectangularity",
    "convexity",
    "aspect_ratio",
    "compactness",
    "vertex_count",
    "rel_area",
    "quantity",
    "strip_ratio",
]

CIRCLE_VERTEX_COUNT = 64
DEFAULT_STRIP_WIDTH = 1500.0


def signed_area(points: np.ndarray) -> float:
    """Diện tích có dấu (shoelace). Cùng thứ tự cộng với bản C++."""
    if len(points) < 3:
        return 0.0
    total = 0.0
    n = len(points)
    for i in range(n):
        x1 = float(points[i, 0])
        y1 = float(points[i, 1])
        x2 = float(points[(i + 1) % n, 0])
        y2 = float(points[(i + 1) % n, 1])
        total += x1 * y2 - x2 * y1
    return total * 0.5


def polygon_area(points: np.ndarray) -> float:
    return abs(signed_area(points))


def perimeter(points: np.ndarray) -> float:
    if len(points) < 2:
        return 0.0
    total = 0.0
    n = len(points)
    for i in range(n):
        dx = float(points[(i + 1) % n, 0]) - float(points[i, 0])
        dy = float(points[(i + 1) % n, 1]) - float(points[i, 1])
        total += math.hypot(dx, dy)
    return total


def _cross(o: np.ndarray, a: np.ndarray, b: np.ndarray) -> float:
    return float((a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0]))


def convex_hull(points: np.ndarray) -> np.ndarray:
    """Andrew monotone chain; bỏ đỉnh trùng và đỉnh thẳng hàng.

    Kết quả CCW, bắt đầu từ đỉnh nhỏ nhất theo (x, y).
    """
    if len(points) == 0:
        return np.zeros((0, 2), dtype=np.float64)
    pts = sorted({(float(p[0]), float(p[1])) for p in points})
    if len(pts) <= 2:
        return np.asarray(pts, dtype=np.float64).reshape(-1, 2)

    lower: list[tuple[float, float]] = []
    for p in pts:
        while len(lower) >= 2 and _cross(
            np.asarray(lower[-2]), np.asarray(lower[-1]), np.asarray(p)
        ) <= 0.0:
            lower.pop()
        lower.append(p)

    upper: list[tuple[float, float]] = []
    for p in reversed(pts):
        while len(upper) >= 2 and _cross(
            np.asarray(upper[-2]), np.asarray(upper[-1]), np.asarray(p)
        ) <= 0.0:
            upper.pop()
        upper.append(p)

    hull = lower[:-1] + upper[:-1]
    return np.asarray(hull, dtype=np.float64).reshape(-1, 2)


def min_area_obb(hull: np.ndarray) -> tuple[float, float, float]:
    """OBB diện tích nhỏ nhất, duyệt mọi cạnh của hull.

    Trả về (obb_w, obb_h, obb_area). Cùng thứ tự duyệt với bản C++:
    cạnh i -> i+1, giữ ứng viên đầu tiên khi diện tích bằng nhau.
    """
    n = len(hull)
    if n < 3:
        if n == 0:
            return 0.0, 0.0, 0.0
        xs = hull[:, 0]
        ys = hull[:, 1]
        w = float(xs.max() - xs.min())
        h = float(ys.max() - ys.min())
        return w, h, w * h

    best_w = 0.0
    best_h = 0.0
    best_area = math.inf

    for i in range(n):
        x1, y1 = float(hull[i, 0]), float(hull[i, 1])
        x2, y2 = float(hull[(i + 1) % n, 0]), float(hull[(i + 1) % n, 1])
        ex = x2 - x1
        ey = y2 - y1
        length = math.hypot(ex, ey)
        if length <= 1e-12:
            continue
        ux = ex / length
        uy = ey / length
        vx = -uy
        vy = ux

        umin = math.inf
        umax = -math.inf
        vmin = math.inf
        vmax = -math.inf
        for j in range(n):
            px = float(hull[j, 0])
            py = float(hull[j, 1])
            pu = px * ux + py * uy
            pv = px * vx + py * vy
            if pu < umin:
                umin = pu
            if pu > umax:
                umax = pu
            if pv < vmin:
                vmin = pv
            if pv > vmax:
                vmax = pv

        w = umax - umin
        h = vmax - vmin
        area = w * h
        if area < best_area:
            best_area = area
            best_w = w
            best_h = h

    if not math.isfinite(best_area):
        return 0.0, 0.0, 0.0
    return best_w, best_h, best_area


def _as_vertices(piece: dict) -> np.ndarray:
    vertices = piece.get("vertices")
    if vertices is None:
        return np.zeros((0, 2), dtype=np.float64)
    arr = np.asarray(vertices, dtype=np.float64)
    return arr.reshape(-1, 2)


def is_circle(piece: dict) -> bool:
    return piece.get("radius") is not None and piece.get("vertices") is None


def piece_shape_stats(piece: dict) -> tuple[float, float, float, float, float]:
    """Trả về (area, perimeter, obb_w, obb_h, convexity)."""
    if is_circle(piece):
        r = float(piece["radius"])
        area = math.pi * r * r
        per = 2.0 * math.pi * r
        obb_w = 2.0 * r
        obb_h = 2.0 * r
        convexity = 1.0
        return area, per, obb_w, obb_h, convexity

    vertices = _as_vertices(piece)
    area = polygon_area(vertices)
    per = perimeter(vertices)
    hull = convex_hull(vertices)
    hull_area = polygon_area(hull)
    obb_w, obb_h, _ = min_area_obb(hull)
    convexity = (area / hull_area) if hull_area > 0.0 else 0.0
    return area, per, obb_w, obb_h, convexity


def extract_features(
    doc: dict,
    strip_width: float = DEFAULT_STRIP_WIDTH,
) -> tuple[np.ndarray, list[str]]:
    """Trả về ma trận (num_types, 12) và danh sách id theo đúng thứ tự input."""
    pieces = doc.get("pieces", [])
    stats = [piece_shape_stats(piece) for piece in pieces]

    total_set_area = 0.0
    for piece, (area, _per, _w, _h, _cvx) in zip(pieces, stats):
        total_set_area += area * float(piece.get("quantity", 1))

    features = np.zeros((len(pieces), len(FEATURE_NAMES)), dtype=np.float64)
    ids: list[str] = []

    for idx, (piece, stat) in enumerate(zip(pieces, stats)):
        area, per, obb_w, obb_h, convexity = stat
        quantity = float(piece.get("quantity", 1))
        ids.append(str(piece.get("id", f"piece{idx}")))

        obb_area = obb_w * obb_h
        rectangularity = (area / obb_area) if obb_area > 0.0 else 0.0
        smallest = min(obb_w, obb_h)
        aspect_ratio = (max(obb_w, obb_h) / smallest) if smallest > 0.0 else 0.0
        compactness = (4.0 * math.pi * area / (per * per)) if per > 0.0 else 0.0
        rel_area = (area / total_set_area) if total_set_area > 0.0 else 0.0
        strip_ratio = max(obb_w, obb_h) / strip_width

        vertex_count = float(CIRCLE_VERTEX_COUNT) if is_circle(piece) else float(
            len(_as_vertices(piece))
        )

        features[idx] = [
            area,
            per,
            obb_w,
            obb_h,
            rectangularity,
            convexity,
            aspect_ratio,
            compactness,
            vertex_count,
            rel_area,
            quantity,
            strip_ratio,
        ]

    return features, ids


def load_problem(path: str | Path) -> dict:
    with Path(path).open(encoding="utf-8") as fh:
        return json.load(fh)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Trích xuất 12 đặc trưng hình học")
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--strip-width", type=float, default=DEFAULT_STRIP_WIDTH)
    parser.add_argument("--pretty", action="store_true")
    args = parser.parse_args(argv)

    doc = load_problem(args.input)
    features, ids = extract_features(doc, args.strip_width)

    for name in FEATURE_NAMES:
        print(f"{name:>16s}", end="")
    print()
    for pid, row in zip(ids, features):
        print(f"{pid:>16s}", end="")
        for value in row:
            print(f" {value:16.8f}", end="")
        print()

    if args.pretty:
        payload = {
            "ids": ids,
            "feature_names": FEATURE_NAMES,
            "features": features.tolist(),
        }
        print(json.dumps(payload, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
