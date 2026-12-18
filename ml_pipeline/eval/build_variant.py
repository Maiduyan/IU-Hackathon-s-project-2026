"""Build solver.exe voi mot header neural_weights.hpp cu the, khong sua engine/include.

Cach lam: copy toan bo engine/include sang build_variants/<ten>/include, thay
neural_weights.hpp, roi compile voi -I thu muc staging do (dung truoc).
Nho vay co the A/B nhieu model khac nhau ma khong dong vao repo engine.

Dung:
    python eval/build_variant.py --header tests/neural_weights_v2.hpp \
        --out D:/it-hackathon-2026/build_v2/solver.exe
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(r"D:\it-hackathon-2026")
SOURCES = [
    "third_party/clipper2/src/clipper.engine.cpp",
    "third_party/clipper2/src/clipper.offset.cpp",
    "third_party/clipper2/src/clipper.rectclip.cpp",
    "third_party/clipper2/src/clipper.triangulation.cpp",
    "engine/src/geometry.cpp",
    "engine/src/io_json.cpp",
    "engine/src/spatial.cpp",
    "engine/src/validator.cpp",
    "engine/src/solver.cpp",
    "engine/src/periodic.cpp",
    "engine/src/main.cpp",
]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--header", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--repo", type=Path, default=REPO)
    args = ap.parse_args(argv)

    header = args.header.resolve()
    if not header.is_file():
        print(f"Khong thay header: {header}", file=sys.stderr)
        return 2
    staging = args.repo / "build_variants" / args.out.parent.name / "include"
    if staging.exists():
        shutil.rmtree(staging)
    shutil.copytree(args.repo / "engine" / "include", staging)
    shutil.copy2(header, staging / "neural_weights.hpp")

    args.out.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "g++",
        "-O3",
        "-std=c++17",
        "-fno-math-errno",
        f"-I{staging.as_posix()}",
        f"-I{args.repo.as_posix()}/third_party/json/include",
        f"-I{args.repo.as_posix()}/third_party/clipper2/include",
        *[str(args.repo / s) for s in SOURCES],
        "-o",
        str(args.out),
    ]
    started = time.perf_counter()
    proc = subprocess.run(cmd, cwd=str(args.repo))
    if proc.returncode != 0:
        print("BUILD FAIL", file=sys.stderr)
        return proc.returncode
    print(f"BUILD OK ({time.perf_counter()-started:.1f}s) -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
