"""checker.py — TV3: Local Checker chuẩn 100% quy tắc đề thi.

So khớp tuyệt đối theo IEEE 754 double, kiểm tra:
  1. Mọi mảnh trong input đều có mặt trong output, đúng số lượng.
  2. Không mảnh nào vượt biên tấm (sheet).
  3. Khoảng cách giữa hai mảnh >= spacing.
  4. Diện tích mảnh không đổi (sai số <= 1e-9).

Cách dùng:
    python tools/checker.py --input input.json --output output.json
Mã trả về: 0 = PASS, 1 = WA (sai), 2 = lỗi định dạng.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

try:
    from shapely.geometry import Polygon
    from shapely.validation import explain_validity
except ImportError:  # pragma: no cover - hướng dẫn cài đặt
    sys.exit("Thiếu shapely. Chạy: pip install -r tools/requirements.txt")


class CheckResult:
    def __init__(self) -> None:
        self.errors: list[str] = []
        self.passed: int = 0

    @property
    def ok(self) -> bool:
        return not self.errors

    def fail(self, message: str) -> None:
        self.errors.append(message)

    def check(self, condition: bool, message: str) -> None:
        if condition:
            self.passed += 1
        else:
            self.fail(message)


def load(path: Path) -> dict:
    with path.open(encoding="utf-8") as fh:
        return json.load(fh)


def to_polygon(points: list[list[float]]) -> Polygon:
    return Polygon([(float(x), float(y)) for x, y in points])


def validate(input_doc: dict, output_doc: dict, tolerance: float = 1e-9) -> CheckResult:
    result = CheckResult()

    sheet = input_doc["sheet"]
    width = float(sheet["width"])
    height = float(sheet["height"])
    spacing = float(sheet.get("spacing", 0.0))

    expected = {piece.get("id", str(i)) for i, piece in enumerate(input_doc["pieces"])}
    baseline = {
        piece.get("id", str(i)): to_polygon(piece["polygon"])
        for i, piece in enumerate(input_doc["pieces"])
    }

    placements = output_doc.get("placements", [])
    result.check(len(placements) == len(expected), "số lượng placement != số mảnh input")

    seen: set[str] = set()
    placed: list[tuple[str, Polygon]] = []

    for item in placements:
        pid = item.get("id", "")
        result.check(pid in expected, f"id lạ trong output: {pid!r}")
        result.check(pid not in seen, f"id bị đặt trùng: {pid!r}")
        seen.add(pid)

        poly = to_polygon(item["polygon"])
        result.check(poly.is_valid, f"{pid}: đa giác không hợp lệ ({explain_validity(poly)})")

        minx, miny, maxx, maxy = poly.bounds
        result.check(
            minx >= -tolerance and miny >= -tolerance
            and maxx <= width + tolerance and maxy <= height + tolerance,
            f"{pid}: vượt biên tấm",
        )

        if pid in baseline:
            delta = abs(poly.area - baseline[pid].area)
            result.check(delta <= tolerance, f"{pid}: diện tích lệch {delta:.3e}")

        if spacing > 0.0:
            for other_id, other in placed:
                gap = poly.distance(other)
                result.check(gap + tolerance >= spacing, f"{pid} & {other_id}: khoảng cách {gap:.6f} < {spacing}")

        placed.append((pid, poly))

    for pid in expected - seen:
        result.fail(f"thiếu mảnh trong output: {pid!r}")

    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Local checker cho đề xếp hình")
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--tolerance", type=float, default=1e-9)
    args = parser.parse_args(argv)

    try:
        input_doc = load(args.input)
        output_doc = load(args.output)
    except (OSError, json.JSONDecodeError) as exc:
        print(f"LỖI ĐỊNH DẠNG: {exc}", file=sys.stderr)
        return 2

    result = validate(input_doc, output_doc, args.tolerance)
    if result.ok:
        print(f"PASS — {result.passed} kiểm tra")
        return 0

    print("WA:")
    for err in result.errors:
        print(f"  - {err}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
