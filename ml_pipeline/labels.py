"""Trích nhãn huấn luyện từ lời giải canonical.

Nhãn cho từng loại mảnh trong 1 bộ:
  - ``y_rank`` ∈ [0, 1]: 1.0 = đặt sớm nhất (trái/dưới nhất), 0.0 = muộn nhất.
    Thứ tự theo ``x + 0.1 * y`` của tâm mảnh trong từng bộ, rồi lấy trung bình
    trên mọi bản sao đã đặt của loại mảnh đó.
  - ``y_angle`` ∈ {0..15}: góc xoay quy về 16 bin đều trên [0, 2π).
    Hình tròn luôn bằng 0.

Góc được khôi phục bằng Procrustes 2D (chỉ quay + tịnh tiến, không lật) từ
đa giác gốc sang đa giác đã đặt, nên hoạt động với mọi solver.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from canonical import Placement, Problem, load_problem, load_solution
from features import extract_features

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

ANGLE_BINS = 16
BIN_DEGREES = 360.0 / ANGLE_BINS


@dataclass
class TypeLabel:
    piece_id: str
    y_rank: float
    y_angle: int
    coverage: float
    angle_confidence: float
    rank_std: float


def _as_array(points) -> np.ndarray:
    return np.asarray(points, dtype=np.float64).reshape(-1, 2)


def estimate_rotation_deg(
    source: np.ndarray, placed: np.ndarray
) -> tuple[float, float]:
    """Procrustes 2D: trả về (góc độ trong [0,360), residual RMS).

    Chỉ dùng tâm và phương sai; giả định cùng số đỉnh, cùng thứ tự, không lật.
    """
    src = source - source.mean(axis=0, keepdims=True)
    dst = placed - placed.mean(axis=0, keepdims=True)
    dot = float(np.sum(src[:, 0] * dst[:, 0] + src[:, 1] * dst[:, 1]))
    cross = float(np.sum(src[:, 0] * dst[:, 1] - src[:, 1] * dst[:, 0]))
    angle = math.degrees(math.atan2(cross, dot))
    angle %= 360.0

    rad = math.radians(angle)
    c = math.cos(rad)
    s = math.sin(rad)
    rotated = np.column_stack(
        (src[:, 0] * c - src[:, 1] * s, src[:, 0] * s + src[:, 1] * c)
    )
    residual = float(np.sqrt(np.mean(np.sum((rotated - dst) ** 2, axis=1))))
    return angle, residual


def angle_to_bin(angle_deg: float) -> int:
    return int(round(angle_deg / BIN_DEGREES)) % ANGLE_BINS


def _angle_from_metadata(rotation_deg: float | None) -> int | None:
    if rotation_deg is None:
        return None
    return angle_to_bin(float(rotation_deg) % 360.0)


def collect_instances(
    problem: Problem, placements: list[Placement]
) -> dict[str, list[tuple[int, float, int, float]]]:
    """Trả về {piece_id: [(set_id, rank_key, angle_bin, angle_conf), ...]}."""
    by_id = {piece.id: piece for piece in problem.pieces}
    grouped: dict[str, list[tuple[int, float, int, float]]] = {}

    sets: dict[int, list[Placement]] = {}
    for placement in placements:
        sets.setdefault(int(placement.set_id), []).append(placement)

    for set_id, items in sets.items():
        keyed: list[tuple[float, Placement]] = []
        for placement in items:
            cx, cy = placement.centroid()
            keyed.append((cx + 0.1 * cy, placement))
        keyed.sort(key=lambda pair: pair[0])

        k = len(keyed)
        for rank_index, (_key, placement) in enumerate(keyed):
            piece = by_id.get(placement.piece_id)
            if piece is None:
                continue
            score = 1.0 if k <= 1 else 1.0 - rank_index / (k - 1)

            if piece.is_circle:
                angle_bin = 0
                confidence = 1.0
            else:
                angle_bin = -1
                confidence = 0.0
                source = _as_array(piece.vertices)
                if placement.vertices and len(placement.vertices) == len(source):
                    angle_deg, residual = estimate_rotation_deg(
                        source, _as_array(placement.vertices)
                    )
                    angle_bin = angle_to_bin(angle_deg)
                    scale = max(1.0, float(np.ptp(source, axis=0).max()))
                    confidence = max(0.0, 1.0 - residual / (0.02 * scale))
                else:
                    meta_bin = _angle_from_metadata(placement.rotation_deg)
                    if meta_bin is None:
                        continue
                    angle_bin = meta_bin
                    confidence = 0.5

            grouped.setdefault(piece.id, []).append(
                (set_id, score, angle_bin, confidence)
            )
    return grouped


def _majority_angle(
    entries: list[tuple[int, float, int, float]]
) -> tuple[int, float]:
    counts = np.zeros(ANGLE_BINS, dtype=np.float64)
    for _set_id, _score, angle_bin, confidence in entries:
        if 0 <= angle_bin < ANGLE_BINS:
            counts[angle_bin] += 1.0 + confidence
    total = counts.sum()
    if total <= 0.0:
        return 0, 0.0
    best = int(np.argmax(counts))
    return best, float(counts[best] / total)


def extract_labels(
    problem: Problem, placements: list[Placement]
) -> list[TypeLabel]:
    grouped = collect_instances(problem, placements)
    labels: list[TypeLabel] = []

    for piece in problem.pieces:
        entries = grouped.get(piece.id, [])
        expected = piece.quantity * max(
            1, max((p.set_id for p in placements), default=0) + 1
        )
        coverage = (len(entries) / expected) if expected > 0 else 0.0

        if not entries:
            labels.append(
                TypeLabel(
                    piece_id=piece.id,
                    y_rank=0.0,
                    y_angle=0,
                    coverage=0.0,
                    angle_confidence=0.0,
                    rank_std=0.0,
                )
            )
            continue

        scores = np.asarray([entry[1] for entry in entries], dtype=np.float64)
        angle_bin, confidence = _majority_angle(entries)
        labels.append(
            TypeLabel(
                piece_id=piece.id,
                y_rank=float(scores.mean()),
                y_angle=angle_bin,
                coverage=float(min(1.0, coverage)),
                angle_confidence=confidence,
                rank_std=float(scores.std()),
            )
        )
    return labels


def build_rows(
    problem: Problem, placements: list[Placement]
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Trả về (X, y_rank, y_angle, weight, angle_conf)."""
    X, _ids = extract_features({"L": problem.L, "W": problem.W, "pieces": [
        {
            "id": piece.id,
            "quantity": piece.quantity,
            "vertices": piece.vertices if not piece.is_circle else None,
            "radius": piece.radius,
        }
        for piece in problem.pieces
    ]})
    labels = extract_labels(problem, placements)

    y_rank = np.asarray([label.y_rank for label in labels], dtype=np.float32)
    y_angle = np.asarray([label.y_angle for label in labels], dtype=np.int64)
    angle_conf = np.asarray(
        [label.angle_confidence for label in labels], dtype=np.float32
    )
    weight = np.asarray(
        [1.0 if label.coverage > 0.0 else 0.0 for label in labels],
        dtype=np.float32,
    )
    return X, y_rank, y_angle, weight, angle_conf


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Trích nhãn từ 1 file lời giải")
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)

    problem = load_problem(args.input)
    placements = load_solution(args.output, problem)
    X, y_rank, y_angle, weight, conf = build_rows(problem, placements)

    print(f"{'piece_id':>12s} {'y_rank':>8s} {'y_angle':>8s} "
          f"{'weight':>7s} {'conf':>6s}")
    for idx, piece in enumerate(problem.pieces):
        print(
            f"{piece.id:>12s} {y_rank[idx]:8.3f} {y_angle[idx]:8d} "
            f"{weight[idx]:7.0f} {conf[idx]:6.2f}"
        )
    print(f"X shape: {X.shape}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
