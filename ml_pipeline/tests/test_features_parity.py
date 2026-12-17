"""Test parity đặc trưng Python <-> C++ (ngưỡng 1e-5)."""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def run(cmd: list[str], cwd: Path) -> subprocess.CompletedProcess:
    print("+", " ".join(cmd))
    return subprocess.run(
        cmd,
        cwd=cwd,
        text=True,
        encoding="utf-8",
        errors="replace",
        capture_output=True,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Parity đặc trưng Python/C++")
    parser.add_argument("--sample", type=int, default=50)
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args(argv)

    compiler = shutil.which("g++")
    if compiler is None:
        print("Không tìm thấy g++. Cài MinGW-W64 hoặc thêm vào PATH.")
        return 2

    fixture = HERE / "fixture.hpp"
    gen = run(
        [
            sys.executable,
            str(HERE / "fixture_gen.py"),
            "--sample",
            str(args.sample),
            "--seed",
            str(args.seed),
            "--output",
            str(fixture),
        ],
        cwd=ROOT,
    )
    if gen.returncode != 0:
        print(gen.stdout)
        print(gen.stderr)
        return gen.returncode

    exe = HERE / "parity_features.exe"
    build = run(
        [
            compiler,
            "-std=c++17",
            "-O2",
            "-Wall",
            "-Wextra",
            "-o",
            str(exe),
            str(HERE / "parity_features.cpp"),
        ],
        cwd=HERE,
    )
    if build.returncode != 0:
        print(build.stdout)
        print(build.stderr)
        return build.returncode

    result = run([str(exe)], cwd=HERE)
    print(result.stdout.strip())
    if result.stderr.strip():
        print(result.stderr.strip(), file=sys.stderr)

    if result.returncode != 0:
        return 1

    # Ngưỡng cứng theo Prompt.md
    line = [ln for ln in result.stdout.splitlines() if "max_abs_err" in ln]
    if not line:
        print("Không đọc được thống kê sai số.")
        return 1
    max_abs = float(line[0].split("max_abs_err=")[1].split()[0])
    if max_abs >= 1e-5:
        print(f"max_abs_err={max_abs:.3e} vượt ngưỡng 1e-5")
        return 1

    print(f"OK — max_abs_err={max_abs:.3e} < 1e-5")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
