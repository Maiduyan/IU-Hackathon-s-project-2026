"""Sinh fixture C++ từ dataset để test parity đặc trưng Python <-> C++.

Fixture chứa:
  - toạ độ đỉnh (mảng phẳng),
  - metadata từng mảnh (quantity, circle/radius, vị trí đỉnh),
  - vector đặc trưng kỳ vọng do bản Python tính.

Nhờ vậy driver C++ không cần thư viện JSON.
"""

from __future__ import annotations

import argparse
import random
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from features import FEATURE_NAMES, extract_features, is_circle  # noqa: E402


def _fmt(value: float) -> str:
    if value == 0.0:
        return "0.0"
    return f"{value:.17g}"


def load_docs(paths: list[Path]) -> list[tuple[str, dict]]:
    import json

    docs: list[tuple[str, dict]] = []
    for path in paths:
        with path.open(encoding="utf-8") as fh:
            docs.append((path.name, json.load(fh)))
    return docs


def synthetic_circle_doc() -> dict:
    """File tổng hợp để kiểm tra nhánh radius (dataset thật không có hình tròn)."""
    return {
        "L": 6000,
        "W": 1500,
        "pieces": [
            {"id": "sq", "quantity": 1, "vertices": [[0, 0], [100, 0], [100, 60], [0, 60]]},
            {"id": "tri", "quantity": 2, "vertices": [[0, 0], [120, 0], [30, 90]]},
            {"id": "circle", "quantity": 3, "radius": 50},
        ],
    }


def build_fixture(docs: list[tuple[str, dict]]) -> str:
    vertices: list[tuple[float, float]] = []
    pieces: list[dict] = []
    files: list[dict] = []
    expected: list[list[float]] = []

    for name, doc in docs:
        feat, _ids = extract_features(doc)
        piece_begin = len(pieces)
        for piece in doc.get("pieces", []):
            circle = is_circle(piece)
            vbegin = len(vertices)
            vcount = 0
            if not circle:
                for x, y in piece.get("vertices", []):
                    vertices.append((float(x), float(y)))
                    vcount += 1
            pieces.append(
                {
                    "quantity": int(piece.get("quantity", 1)),
                    "is_circle": 1 if circle else 0,
                    "radius": float(piece.get("radius", 0.0)),
                    "vbegin": vbegin,
                    "vcount": vcount,
                }
            )
        files.append(
            {
                "name": name,
                "piece_begin": piece_begin,
                "piece_count": len(doc.get("pieces", [])),
            }
        )
        expected.extend(feat.tolist())

    max_vertices = max((p["vcount"] for p in pieces), default=1)

    lines: list[str] = []
    lines.append("// Sinh tự động bởi tests/fixture_gen.py — KHÔNG sửa tay.")
    lines.append("#pragma once")
    lines.append("")
    lines.append("namespace fixture {")
    lines.append("")
    lines.append(f"constexpr int kMaxVertices = {max_vertices};")
    lines.append(f"constexpr int kFeatureCount = {len(FEATURE_NAMES)};")
    lines.append(f"constexpr int kFileCount = {len(files)};")
    lines.append(f"constexpr int kPieceCount = {len(pieces)};")
    lines.append("")
    lines.append("struct RawPiece {")
    lines.append("    int quantity;")
    lines.append("    int is_circle;")
    lines.append("    double radius;")
    lines.append("    int vbegin;")
    lines.append("    int vcount;")
    lines.append("};")
    lines.append("")
    lines.append("struct RawFile {")
    lines.append("    const char* name;")
    lines.append("    int piece_begin;")
    lines.append("    int piece_count;")
    lines.append("};")
    lines.append("")
    lines.append("inline constexpr double kVertices[][2] = {")
    for x, y in vertices:
        lines.append(f"    {{{_fmt(x)}, {_fmt(y)}}},")
    lines.append("};")
    lines.append("")
    lines.append("inline constexpr RawPiece kPieces[] = {")
    for p in pieces:
        lines.append(
            "    {"
            f"{p['quantity']}, {p['is_circle']}, {_fmt(p['radius'])}, "
            f"{p['vbegin']}, {p['vcount']}"
            "},"
        )
    lines.append("};")
    lines.append("")
    lines.append("inline constexpr RawFile kFiles[] = {")
    for f in files:
        lines.append(
            f'    {{"{f["name"]}", {f["piece_begin"]}, {f["piece_count"]}}},'
        )
    lines.append("};")
    lines.append("")
    lines.append("inline constexpr double kExpected[][kFeatureCount] = {")
    for row in expected:
        cells = ", ".join(_fmt(v) for v in row)
        lines.append(f"    {{{cells}}},")
    lines.append("};")
    lines.append("")
    lines.append("}  // namespace fixture")
    lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Sinh fixture parity đặc trưng")
    parser.add_argument(
        "--train-dir",
        type=Path,
        default=Path(r"D:\Train Model\ITHackathon\train"),
    )
    parser.add_argument("--first-file", default="set_000000.json")
    parser.add_argument("--sample", type=int, default=50)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path(__file__).with_name("fixture.hpp"),
    )
    args = parser.parse_args(argv)

    all_files = sorted(args.train_dir.glob("set_*.json"))
    if not all_files:
        print(f"Không thấy dữ liệu trong {args.train_dir}", file=sys.stderr)
        return 2

    chosen: list[Path] = []
    first = args.train_dir / args.first_file
    if first.exists():
        chosen.append(first)
    rng = random.Random(args.seed)
    pool = [p for p in all_files if p != first]
    chosen.extend(rng.sample(pool, min(args.sample, len(pool))))

    docs = load_docs(chosen)
    docs.append(("synthetic_circles.json", synthetic_circle_doc()))

    text = build_fixture(docs)
    args.output.write_text(text, encoding="utf-8")
    print(
        f"Đã ghi {args.output} — {len(docs)} file, "
        f"{sum(len(doc['pieces']) for _n, doc in docs)} loại mảnh"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
