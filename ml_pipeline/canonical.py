"""Chuẩn hoá dữ liệu theo schema của Prompt.md.

Schema bài toán:
    {"L": 6000, "W": 1500,
     "pieces": [{"id": "R1", "quantity": 2, "vertices": [[...]]},
                {"id": "C1", "quantity": 1, "radius": 50}]}

Schema lời giải chuẩn nội bộ:
    {"placements": [{"set_id": 0, "piece_id": "R1",
                     "vertices": [[...]], "rotation_deg": 0.0},
                    {"set_id": 0, "piece_id": "C1", "center": [x, y]}]}

Module này cũng chuyển đổi sang/from schema của engine C++ hiện tại
(``sheet`` / ``polygon`` / ``id``) để tái sử dụng solver của nhóm sau này.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

from features import polygon_area, signed_area


@dataclass
class PieceType:
    index: int
    id: str
    quantity: int
    vertices: list[tuple[float, float]] = field(default_factory=list)
    radius: float | None = None

    @property
    def is_circle(self) -> bool:
        return self.radius is not None and not self.vertices

    def area(self) -> float:
        if self.is_circle:
            return math.pi * float(self.radius) ** 2
        return polygon_area(_np_vertices(self.vertices))


@dataclass
class Problem:
    L: float
    W: float
    pieces: list[PieceType]

    def total_set_area(self) -> float:
        return sum(piece.area() * piece.quantity for piece in self.pieces)


@dataclass
class Placement:
    piece_id: str
    set_id: int
    vertices: list[tuple[float, float]] | None = None
    center: tuple[float, float] | None = None
    rotation_deg: float | None = None

    @property
    def is_circle(self) -> bool:
        return self.center is not None

    def centroid(self) -> tuple[float, float]:
        if self.center is not None:
            return self.center
        pts = self.vertices or []
        if not pts:
            return (0.0, 0.0)
        sx = sum(p[0] for p in pts)
        sy = sum(p[1] for p in pts)
        return (sx / len(pts), sy / len(pts))


def _np_vertices(vertices: Iterable[Iterable[float]]):
    # Import cục bộ để tránh phụ thuộc numpy khi chỉ cần đọc metadata.
    import numpy as np

    return np.asarray(list(vertices), dtype=np.float64).reshape(-1, 2)


def circle_polygon(radius: float, count: int = 64) -> list[tuple[float, float]]:
    """Xấp xỉ hình tròn tâm (0,0), CCW, dùng cho packer/engine."""
    return [
        (
            float(radius) * math.cos(2.0 * math.pi * i / count),
            float(radius) * math.sin(2.0 * math.pi * i / count),
        )
        for i in range(count)
    ]


def load_problem(path: str | Path) -> Problem:
    with Path(path).open(encoding="utf-8") as fh:
        doc = json.load(fh)

    L = float(doc["L"])
    W = float(doc["W"])
    pieces: list[PieceType] = []
    for idx, raw in enumerate(doc.get("pieces", [])):
        piece_id = str(raw.get("id", f"piece{idx}"))
        quantity = int(raw.get("quantity", 1))
        radius = raw.get("radius")
        vertices = raw.get("vertices")
        if radius is not None and vertices is None:
            pieces.append(
                PieceType(
                    index=idx,
                    id=piece_id,
                    quantity=quantity,
                    radius=float(radius),
                )
            )
        else:
            if not vertices:
                raise ValueError(f"{piece_id}: thiếu vertices/radius")
            pieces.append(
                PieceType(
                    index=idx,
                    id=piece_id,
                    quantity=quantity,
                    vertices=[(float(x), float(y)) for x, y in vertices],
                )
            )
    return Problem(L=L, W=W, pieces=pieces)


def expand_instances(problem: Problem, reps: int | None = None) -> list[dict]:
    """Mở rộng quantity (và số bộ lặp) thành danh sách instance.

    ``reps=None`` -> 1 bộ. Mỗi instance có id duy nhất dạng ``piece@set``.
    """
    if reps is None:
        reps = 1
    instances: list[dict] = []
    for set_id in range(max(1, reps)):
        for piece in problem.pieces:
            for copy in range(piece.quantity):
                instances.append(
                    {
                        "set_id": set_id,
                        "piece_id": piece.id,
                        "type_index": piece.index,
                        "copy": copy,
                        "unique_id": f"{piece.id}@{set_id}#{copy}",
                        "is_circle": piece.is_circle,
                        "radius": piece.radius,
                        "vertices": piece.vertices,
                    }
                )
    return instances


def to_engine_input(
    problem: Problem, spacing: float = 1.0, reps: int = 1
) -> dict:
    pieces = []
    for inst in expand_instances(problem, reps=reps):
        if inst["is_circle"]:
            polygon = circle_polygon(float(inst["radius"]))
        else:
            polygon = [[float(x), float(y)] for x, y in inst["vertices"]]
        pieces.append(
            {
                "id": inst["unique_id"],
                "polygon": polygon,
                "can_rotate": True,
                "can_mirror": False,
            }
        )
    return {
        "sheet": {
            "width": problem.L,
            "height": problem.W,
            "spacing": spacing,
        },
        "pieces": pieces,
    }


def _normalise_piece_id(raw: str) -> tuple[str, int | None]:
    """Tách hậu tố ``@set`` do bộ chuyển đổi thêm vào (nếu có)."""
    if "@" in raw:
        piece_id, suffix = raw.rsplit("@", 1)
        suffix = suffix.split("#", 1)[0]
        try:
            return piece_id, int(suffix)
        except ValueError:
            return raw, None
    return raw, None


def parse_solution(doc: dict, problem: Problem | None = None) -> list[Placement]:
    """Đọc output canonical hoặc output engine hiện tại."""
    placements: list[Placement] = []
    for item in doc.get("placements", []):
        raw_id = str(item.get("piece_id", item.get("id", "")))
        piece_id, suffix_set = _normalise_piece_id(raw_id)
        set_id = item.get("set_id", suffix_set)
        if set_id is None:
            set_id = 0

        if "center" in item and item["center"] is not None:
            center = (float(item["center"][0]), float(item["center"][1]))
            placements.append(
                Placement(
                    piece_id=piece_id,
                    set_id=int(set_id),
                    center=center,
                    rotation_deg=item.get("rotation_deg"),
                )
            )
            continue

        vertices = item.get("vertices", item.get("polygon"))
        if not vertices:
            raise ValueError(f"placement {raw_id}: thiếu vertices/polygon")
        placements.append(
            Placement(
                piece_id=piece_id,
                set_id=int(set_id),
                vertices=[(float(x), float(y)) for x, y in vertices],
                rotation_deg=item.get("rotation_deg"),
            )
        )

    if problem is not None and all(
        p.set_id == 0 and ("@" not in str(item.get("id", "")))
        for p, item in zip(placements, doc.get("placements", []))
    ):
        placements = _derive_set_ids(placements, problem)
    return placements


def _derive_set_ids(
    placements: list[Placement], problem: Problem
) -> list[Placement]:
    """Suy set_id cho output engine (không có set_id).

    Duyệt placement theo thứ tự; một bộ hoàn tất khi đủ quantity từng loại.
    """
    remaining = {piece.id: piece.quantity for piece in problem.pieces}
    set_id = 0
    out: list[Placement] = []
    for placement in placements:
        pid = placement.piece_id
        if pid not in remaining:
            out.append(placement)
            continue
        remaining[pid] -= 1
        out.append(
            Placement(
                piece_id=placement.piece_id,
                set_id=set_id,
                vertices=placement.vertices,
                center=placement.center,
                rotation_deg=placement.rotation_deg,
            )
        )
        if all(value <= 0 for value in remaining.values()):
            set_id += 1
            remaining = {piece.id: piece.quantity for piece in problem.pieces}
    return out


def load_solution(path: str | Path, problem: Problem | None = None) -> list[Placement]:
    with Path(path).open(encoding="utf-8") as fh:
        return parse_solution(json.load(fh), problem)


def solution_to_doc(placements: list[Placement], meta: dict | None = None) -> dict:
    out: list[dict] = []
    for placement in placements:
        item: dict = {
            "set_id": int(placement.set_id),
            "piece_id": placement.piece_id,
        }
        if placement.center is not None:
            item["center"] = [placement.center[0], placement.center[1]]
        else:
            item["vertices"] = [[x, y] for x, y in (placement.vertices or [])]
        if placement.rotation_deg is not None:
            item["rotation_deg"] = float(placement.rotation_deg)
        out.append(item)
    doc: dict = {"placements": out}
    if meta:
        doc["meta"] = meta
    return doc


def save_solution(
    path: str | Path, placements: list[Placement], meta: dict | None = None
) -> None:
    Path(path).write_text(
        json.dumps(solution_to_doc(placements, meta), ensure_ascii=False),
        encoding="utf-8",
    )


def validate_solution(
    problem: Problem,
    placements: list[Placement],
    tolerance: float = 1e-6,
) -> list[str]:
    """Kiểm tra nhẹ: biên, diện tích, số lượng mỗi bộ. Trả về danh sách lỗi."""
    errors: list[str] = []
    by_id = {piece.id: piece for piece in problem.pieces}

    for placement in placements:
        piece = by_id.get(placement.piece_id)
        if piece is None:
            errors.append(f"id lạ: {placement.piece_id}")
            continue

        if placement.center is not None:
            x, y = placement.center
            r = float(piece.radius or 0.0)
            if x - r < -tolerance or y - r < -tolerance:
                errors.append(f"{placement.piece_id}: vượt biên trái/dưới")
            if x + r > problem.L + tolerance or y + r > problem.W + tolerance:
                errors.append(f"{placement.piece_id}: vượt biên phải/trên")
            continue

        pts = placement.vertices or []
        if len(pts) < 3:
            errors.append(f"{placement.piece_id}: placement suy biến")
            continue
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        if min(xs) < -tolerance or min(ys) < -tolerance:
            errors.append(f"{placement.piece_id}: vượt biên trái/dưới")
        if max(xs) > problem.L + tolerance or max(ys) > problem.W + tolerance:
            errors.append(f"{placement.piece_id}: vượt biên phải/trên")

        placed_area = polygon_area(_np_vertices(pts))
        if piece.area() > 0 and abs(placed_area - piece.area()) / piece.area() > 1e-5:
            errors.append(
                f"{placement.piece_id}: diện tích lệch "
                f"{placed_area:.6f} vs {piece.area():.6f}"
            )

    counts: dict[tuple[int, str], int] = {}
    for placement in placements:
        key = (placement.set_id, placement.piece_id)
        counts[key] = counts.get(key, 0) + 1
    for (set_id, piece_id), count in counts.items():
        piece = by_id.get(piece_id)
        if piece is not None and count > piece.quantity:
            errors.append(
                f"set {set_id}: {piece_id} có {count} > quantity {piece.quantity}"
            )
    return errors


def signed_polygon_area(placement: Placement) -> float:
    if placement.vertices:
        return signed_area(_np_vertices(placement.vertices))
    return 0.0
