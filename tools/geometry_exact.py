"""Exact IEEE 754 double-precision 2D computational geometry primitives for TV3 Local Checker.

All calculations use Python's IEEE 754 binary64 floats (`double`) with compensated
summation (`math.fsum`) where appropriate. Circles are handled analytically without
polygon approximation (KT-02), and concave polygons are handled without convex
decomposition assumptions.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple

Point2D = Tuple[float, float]
BBox2D = Tuple[float, float, float, float]


@dataclass(frozen=True)
class RigidFitResult:
    """Result of fitting a proper 2D rigid transformation Q_i = T + Rot(theta) * P_i."""

    angle_rad: float
    tx: float
    ty: float
    max_error: float
    rms_error: float
    worst_vertex_index: int


@dataclass(frozen=True)
class DistanceResult:
    """Exact pairwise distance result between two placed pieces."""

    distance: float
    overlapped: bool
    point_a: Optional[Point2D] = None
    point_b: Optional[Point2D] = None


def polygon_signed_area(verts: Sequence[Point2D]) -> float:
    """Compute exact signed area of a simple polygon using compensated Shoelace summation."""
    n = len(verts)
    if n < 3:
        return 0.0
    terms = []
    for i in range(n):
        x1, y1 = verts[i]
        x2, y2 = verts[(i + 1) % n]
        terms.append(x1 * y2 - x2 * y1)
    return 0.5 * math.fsum(terms)


def polygon_area(verts: Sequence[Point2D]) -> float:
    """Compute positive area of a simple polygon."""
    return abs(polygon_signed_area(verts))


def circle_area(radius: float) -> float:
    """Compute analytical area of a circle."""
    return math.pi * radius * radius


def polygon_bbox(verts: Sequence[Point2D]) -> BBox2D:
    """Return exact axis-aligned bounding box (min_x, min_y, max_x, max_y)."""
    xs = [p[0] for p in verts]
    ys = [p[1] for p in verts]
    return (min(xs), min(ys), max(xs), max(ys))


def circle_bbox(center: Point2D, radius: float) -> BBox2D:
    """Return exact axis-aligned bounding box of a circle."""
    cx, cy = center
    return (cx - radius, cy - radius, cx + radius, cy + radius)


def polygon_diameter(verts: Sequence[Point2D]) -> float:
    """Compute exact maximum pairwise Euclidean distance between vertices."""
    n = len(verts)
    max_d2 = 0.0
    for i in range(n):
        xi, yi = verts[i]
        for j in range(i + 1, n):
            dx = xi - verts[j][0]
            dy = yi - verts[j][1]
            d2 = dx * dx + dy * dy
            if d2 > max_d2:
                max_d2 = d2
    return math.sqrt(max_d2)


def is_polygon_concave(verts: Sequence[Point2D], eps: float = 1e-9) -> bool:
    """Return True if a simple polygon has at least one reflex (concave) vertex."""
    n = len(verts)
    if n < 4:
        return False
    sign = 0
    for i in range(n):
        x0, y0 = verts[i]
        x1, y1 = verts[(i + 1) % n]
        x2, y2 = verts[(i + 2) % n]
        cross = (x1 - x0) * (y2 - y1) - (y1 - y0) * (x2 - x1)
        if abs(cross) <= eps:
            continue
        cur = 1 if cross > 0.0 else -1
        if sign == 0:
            sign = cur
        elif cur != sign:
            return True
    return False


def transform_vertices(verts: Sequence[Point2D], angle_rad: float, tx: float, ty: float) -> List[Point2D]:
    """Apply proper rigid transform Q_i = T + Rot(angle_rad) * P_i."""
    c = math.cos(angle_rad)
    s = math.sin(angle_rad)
    return [(tx + c * x - s * y, ty + s * x + c * y) for x, y in verts]


def fit_proper_rigid_2d(src_verts: Sequence[Point2D], dst_verts: Sequence[Point2D]) -> RigidFitResult:
    """Solve exact optimal proper 2D rigid transformation (det(R) = +1, no mirror, no scale).

    Minimizes sum_i ||T + Rot(theta) * P_i - Q_i||_2^2 in closed form and returns
    the exact maximum vertex-wise Euclidean residual error.
    """
    n = len(src_verts)
    if n == 0 or len(dst_verts) != n:
        raise ValueError("Source and destination vertex lists must be non-empty and of equal length.")

    inv_n = 1.0 / n
    px_mean = math.fsum(p[0] for p in src_verts) * inv_n
    py_mean = math.fsum(p[1] for p in src_verts) * inv_n
    qx_mean = math.fsum(q[0] for q in dst_verts) * inv_n
    qy_mean = math.fsum(q[1] for q in dst_verts) * inv_n

    a_terms = []
    b_terms = []
    for (px, py), (qx, qy) in zip(src_verts, dst_verts):
        pcx = px - px_mean
        pcy = py - py_mean
        qcx = qx - qx_mean
        qcy = qy - qy_mean
        a_terms.append(pcx * qcx + pcy * qcy)
        b_terms.append(pcx * qcy - pcy * qcx)

    a_sum = math.fsum(a_terms)
    b_sum = math.fsum(b_terms)
    theta = math.atan2(b_sum, a_sum) if (a_sum != 0.0 or b_sum != 0.0) else 0.0

    c = math.cos(theta)
    s = math.sin(theta)
    tx = qx_mean - (c * px_mean - s * py_mean)
    ty = qy_mean - (s * px_mean + c * py_mean)

    max_err = 0.0
    worst_idx = 0
    sq_errs = []
    for idx, ((px, py), (qx, qy)) in enumerate(zip(src_verts, dst_verts)):
        pred_x = tx + c * px - s * py
        pred_y = ty + s * px + c * py
        err = math.hypot(pred_x - qx, pred_y - qy)
        sq_errs.append(err * err)
        if err > max_err:
            max_err = err
            worst_idx = idx

    rms_err = math.sqrt(math.fsum(sq_errs) * inv_n)
    return RigidFitResult(
        angle_rad=theta,
        tx=tx,
        ty=ty,
        max_error=max_err,
        rms_error=rms_err,
        worst_vertex_index=worst_idx,
    )


def diagnose_rigid_mismatch(
    src_verts: Sequence[Point2D],
    dst_verts: Sequence[Point2D],
    tol: float = 1e-6,
) -> Tuple[str, str]:
    """Identify the likely root cause of a rigid transform violation for TV1/TV2 debugging."""
    # 1. Check mirror/reflection: reflect src across Y-axis (-x, y)
    mirrored_src = [(-x, y) for x, y in src_verts]
    mirror_fit = fit_proper_rigid_2d(mirrored_src, dst_verts)
    if mirror_fit.max_error <= tol:
        return (
            "RIGID_TRANSFORM_MIRRORED",
            f"Polygon appears mirrored/reflected (mirror fit error={mirror_fit.max_error:.3e} mm).",
        )

    # 2. Check reversed vertex ordering (winding flipped without mirroring or reversed list)
    rev_fit = fit_proper_rigid_2d(src_verts, list(reversed(dst_verts)))
    if rev_fit.max_error <= tol:
        return (
            "VERTEX_ORDER_REVERSED",
            f"Vertex order is reversed relative to input (reversed fit error={rev_fit.max_error:.3e} mm).",
        )

    # 3. Check cyclic shift of vertices (starting vertex rotated)
    n = len(src_verts)
    if n <= 256:
        for shift in range(1, n):
            shifted_dst = list(dst_verts[shift:]) + list(dst_verts[:shift])
            shift_fit = fit_proper_rigid_2d(src_verts, shifted_dst)
            if shift_fit.max_error <= tol:
                return (
                    "VERTEX_ORDER_SHIFTED",
                    f"Vertex order is cyclically shifted by {shift} positions "
                    f"(shifted fit error={shift_fit.max_error:.3e} mm).",
                )

    # 4. Check uniform scaling distortion
    src_area = polygon_area(src_verts)
    dst_area = polygon_area(dst_verts)
    if src_area > 1e-12 and dst_area > 1e-12:
        scale_est = math.sqrt(dst_area / src_area)
        if abs(scale_est - 1.0) > 1e-6:
            scaled_src = [(x * scale_est, y * scale_est) for x, y in src_verts]
            scale_fit = fit_proper_rigid_2d(scaled_src, dst_verts)
            if scale_fit.max_error <= max(tol, 1e-5):
                return (
                    "RIGID_TRANSFORM_SCALED",
                    f"Polygon appears uniformly scaled by factor {scale_est:.9f} "
                    f"(residual={scale_fit.max_error:.3e} mm).",
                )

    return (
        "RIGID_TRANSFORM_ERROR",
        "Vertices violate rigid transformation beyond tolerance (non-rigid distortion or low precision).",
    )


def point_to_segment_closest(
    px: float,
    py: float,
    ax: float,
    ay: float,
    bx: float,
    by: float,
) -> Tuple[float, Point2D]:
    """Return exact Euclidean distance and closest point on segment AB to point P."""
    abx = bx - ax
    aby = by - ay
    denom = abx * abx + aby * aby
    if denom <= 0.0:
        return (math.hypot(px - ax, py - ay), (ax, ay))
    t = ((px - ax) * abx + (py - ay) * aby) / denom
    if t <= 0.0:
        cx, cy = ax, ay
    elif t >= 1.0:
        cx, cy = bx, by
    else:
        cx = ax + t * abx
        cy = ay + t * aby
    return (math.hypot(px - cx, py - cy), (cx, cy))


def point_to_segment_dist(px: float, py: float, ax: float, ay: float, bx: float, by: float) -> float:
    """Return exact Euclidean distance from point P to closed segment AB."""
    dist, _ = point_to_segment_closest(px, py, ax, ay, bx, by)
    return dist


def point_in_polygon(
    px: float,
    py: float,
    verts: Sequence[Point2D],
    boundary_eps: float = 1e-12,
) -> bool:
    """Return True if point (px, py) lies inside or on the boundary of a simple polygon."""
    n = len(verts)
    if n < 3:
        return False

    inside = False
    for i in range(n):
        ax, ay = verts[i]
        bx, by = verts[(i + 1) % n]

        # Boundary check first
        if point_to_segment_dist(px, py, ax, ay, bx, by) <= boundary_eps:
            return True

        # Standard half-open ray casting (+X direction)
        if (ay > py) != (by > py):
            x_intersect = ax + (py - ay) * (bx - ax) / (by - ay)
            if px < x_intersect:
                inside = not inside

    return inside


def _orient2d(ax: float, ay: float, bx: float, by: float, cx: float, cy: float) -> float:
    return (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)


def segments_intersect(
    ax: float,
    ay: float,
    bx: float,
    by: float,
    cx: float,
    cy: float,
    dx: float,
    dy: float,
    eps: float = 1e-12,
) -> bool:
    """Return True if closed segments AB and CD intersect (including touching/collinear overlap)."""
    # Fast AABB rejection
    if max(ax, bx) + eps < min(cx, dx) or max(cx, dx) + eps < min(ax, bx):
        return False
    if max(ay, by) + eps < min(cy, dy) or max(cy, dy) + eps < min(ay, by):
        return False

    o1 = _orient2d(ax, ay, bx, by, cx, cy)
    o2 = _orient2d(ax, ay, bx, by, dx, dy)
    o3 = _orient2d(cx, cy, dx, dy, ax, ay)
    o4 = _orient2d(cx, cy, dx, dy, bx, by)

    # Proper straddling intersection
    if ((o1 > 0.0 and o2 < 0.0) or (o1 < 0.0 and o2 > 0.0)) and (
        (o3 > 0.0 and o4 < 0.0) or (o3 < 0.0 and o4 > 0.0)
    ):
        return True

    # Endpoint / collinear touching checks via exact Euclidean distance
    if point_to_segment_dist(cx, cy, ax, ay, bx, by) <= eps:
        return True
    if point_to_segment_dist(dx, dy, ax, ay, bx, by) <= eps:
        return True
    if point_to_segment_dist(ax, ay, cx, cy, dx, dy) <= eps:
        return True
    if point_to_segment_dist(bx, by, cx, cy, dx, dy) <= eps:
        return True
    return False


def segment_to_segment_closest(
    ax: float,
    ay: float,
    bx: float,
    by: float,
    cx: float,
    cy: float,
    dx: float,
    dy: float,
) -> Tuple[float, Point2D, Point2D]:
    """Return exact Euclidean distance and closest point pair between closed segments AB and CD."""
    if segments_intersect(ax, ay, bx, by, cx, cy, dx, dy):
        # Compute approximate intersection witness point for visualization
        denom = (bx - ax) * (dy - cy) - (by - ay) * (dx - cx)
        if abs(denom) > 1e-15:
            t = ((cx - ax) * (dy - cy) - (cy - ay) * (dx - cx)) / denom
            t = max(0.0, min(1.0, t))
            pt = (ax + t * (bx - ax), ay + t * (by - ay))
        else:
            pt = (ax, ay)
        return (0.0, pt, pt)

    best_d, best_p2 = point_to_segment_closest(ax, ay, cx, cy, dx, dy)
    best_p1: Point2D = (ax, ay)

    d, p2 = point_to_segment_closest(bx, by, cx, cy, dx, dy)
    if d < best_d:
        best_d, best_p1, best_p2 = d, (bx, by), p2

    d, p1 = point_to_segment_closest(cx, cy, ax, ay, bx, by)
    if d < best_d:
        best_d, best_p1, best_p2 = d, p1, (cx, cy)

    d, p1 = point_to_segment_closest(dx, dy, ax, ay, bx, by)
    if d < best_d:
        best_d, best_p1, best_p2 = d, p1, (dx, dy)

    return (best_d, best_p1, best_p2)


def circle_to_circle_distance(
    c1: Point2D,
    r1: float,
    c2: Point2D,
    r2: float,
) -> DistanceResult:
    """Compute exact analytical clearance between two circles (KT-02)."""
    dx = c2[0] - c1[0]
    dy = c2[1] - c1[1]
    dc = math.hypot(dx, dy)
    clearance = dc - (r1 + r2)

    if dc > 1e-15:
        ux, uy = dx / dc, dy / dc
        p1 = (c1[0] + ux * r1, c1[1] + uy * r1)
        p2 = (c2[0] - ux * r2, c2[1] - uy * r2)
    else:
        p1 = c1
        p2 = c2

    return DistanceResult(
        distance=clearance,
        overlapped=(clearance <= 0.0),
        point_a=p1,
        point_b=p2,
    )


def circle_to_polygon_distance(
    center: Point2D,
    radius: float,
    poly_verts: Sequence[Point2D],
) -> DistanceResult:
    """Compute exact analytical clearance between a circle and an arbitrary simple polygon (KT-02).

    Covers:
    - Circle center inside or on polygon boundary -> overlapped (distance <= 0)
    - Circle overlapping polygon boundary or containing polygon -> d_edge - radius <= 0
    - Disjoint circle and polygon -> exact d_edge - radius > 0
    """
    cx, cy = center
    n = len(poly_verts)
    best_edge_d = math.inf
    best_poly_pt: Point2D = poly_verts[0]

    for i in range(n):
        ax, ay = poly_verts[i]
        bx, by = poly_verts[(i + 1) % n]
        d, pt = point_to_segment_closest(cx, cy, ax, ay, bx, by)
        if d < best_edge_d:
            best_edge_d = d
            best_poly_pt = pt

    if point_in_polygon(cx, cy, poly_verts):
        # Circle center lies inside or on polygon: penetration depth is -(radius + best_edge_d)
        return DistanceResult(
            distance=-(radius + best_edge_d),
            overlapped=True,
            point_a=center,
            point_b=best_poly_pt,
        )

    clearance = best_edge_d - radius
    if best_edge_d > 1e-15:
        ux = (best_poly_pt[0] - cx) / best_edge_d
        uy = (best_poly_pt[1] - cy) / best_edge_d
        circle_pt = (cx + ux * radius, cy + uy * radius)
    else:
        circle_pt = center

    return DistanceResult(
        distance=clearance,
        overlapped=(clearance <= 0.0),
        point_a=circle_pt,
        point_b=best_poly_pt,
    )


def polygon_to_polygon_distance(
    poly1: Sequence[Point2D],
    poly2: Sequence[Point2D],
) -> DistanceResult:
    """Compute exact Euclidean clearance between two arbitrary simple (possibly concave) polygons.

    Uses exact edge-edge intersection, vertex containment checks, and per-edge AABB
    pruning for exact minimum segment-to-segment distance.
    """
    n1 = len(poly1)
    n2 = len(poly2)

    edges1 = []
    for i in range(n1):
        ax, ay = poly1[i]
        bx, by = poly1[(i + 1) % n1]
        edges1.append((ax, ay, bx, by, min(ax, bx), min(ay, by), max(ax, bx), max(ay, by)))

    edges2 = []
    for j in range(n2):
        cx, cy = poly2[j]
        dx, dy = poly2[(j + 1) % n2]
        edges2.append((cx, cy, dx, dy, min(cx, dx), min(cy, dy), max(cx, dx), max(cy, dy)))

    # 1. Exact edge-edge intersection check + pruned minimum distance
    best_d = math.inf
    best_p1: Optional[Point2D] = None
    best_p2: Optional[Point2D] = None

    for ax, ay, bx, by, min_x1, min_y1, max_x1, max_y1 in edges1:
        for cx, cy, dx, dy, min_x2, min_y2, max_x2, max_y2 in edges2:
            # Lower bound on distance between edge AABBs
            gap_x = max(0.0, min_x2 - max_x1, min_x1 - max_x2)
            gap_y = max(0.0, min_y2 - max_y1, min_y1 - max_y2)
            if gap_x * gap_x + gap_y * gap_y >= best_d * best_d:
                continue

            d, p1, p2 = segment_to_segment_closest(ax, ay, bx, by, cx, cy, dx, dy)
            if d < best_d:
                best_d = d
                best_p1 = p1
                best_p2 = p2
                if best_d == 0.0:
                    return DistanceResult(distance=0.0, overlapped=True, point_a=p1, point_b=p2)

    # 2. Containment check (no edges intersect, so one polygon is inside the other iff
    # any single vertex of one lies inside the other)
    if point_in_polygon(poly1[0][0], poly1[0][1], poly2):
        return DistanceResult(distance=0.0, overlapped=True, point_a=poly1[0], point_b=poly1[0])
    if point_in_polygon(poly2[0][0], poly2[0][1], poly1):
        return DistanceResult(distance=0.0, overlapped=True, point_a=poly2[0], point_b=poly2[0])

    return DistanceResult(distance=best_d, overlapped=False, point_a=best_p1, point_b=best_p2)


def has_self_intersection(verts: Sequence[Point2D]) -> bool:
    """Check whether a polygon has any self-intersecting non-adjacent edges (input QA guard)."""
    n = len(verts)
    if n < 4:
        return False
    for i in range(n):
        ax, ay = verts[i]
        bx, by = verts[(i + 1) % n]
        for j in range(i + 2, n):
            if i == 0 and j == n - 1:
                continue
            cx, cy = verts[j]
            dx, dy = verts[(j + 1) % n]
            if segments_intersect(ax, ay, bx, by, cx, cy, dx, dy):
                return True
    return False
