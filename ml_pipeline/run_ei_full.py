"""Chay Expert Iteration day du tren 1000 file BTC bang engine solver.

Cach dung (khong can quoting phuc tap cua PowerShell):
    python run_ei_full.py [--time-limit 10] [--workers 12] [--solver PATH]

Ket qua:
    .cache/ei_full.npz          dataset nhan moi
    .cache/ei_full.meta.json    metadata + danh sach file loi
    .cache/ei_full_reports/     bao cao doc duoc
    .cache/ei_full.log          log tien do
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_SOLVER = Path(r"D:\it-hackathon-2026\build\solver.exe")
DEFAULT_DATA = Path(r"D:\it-hackathon-2026\tests\btc")


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--solver", type=Path, default=DEFAULT_SOLVER)
    ap.add_argument("--data", type=Path, default=DEFAULT_DATA)
    ap.add_argument("--time-limit", type=float, default=10.0)
    ap.add_argument("--workers", type=int, default=12)
    ap.add_argument("--limit", type=int, default=1000)
    ap.add_argument("--offset", type=int, default=0)
    ap.add_argument("--tag", type=str, default="ei_full")
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args(argv)

    solver = args.solver.resolve()
    if not solver.is_file():
        print(f"Khong thay solver: {solver}", file=sys.stderr)
        return 2

    labeler = (
        f'"{solver.as_posix()}" --input "{{input}}" --output "{{output}}" '
        f"--time-budget {{tl}}"
    )
    out_npz = HERE / ".cache" / f"{args.tag}.npz"
    cmd = [
        sys.executable,
        str(HERE / "generate_dataset.py"),
        "--train-dir",
        args.data.as_posix(),
        "--limit",
        str(args.limit),
        "--offset",
        str(args.offset),
        "--workers",
        str(args.workers),
        "--time-limit",
        str(args.time_limit),
        "--labeler-cmd",
        labeler,
        "--output",
        str(out_npz),
        "--cache-dir",
        str(HERE / ".cache" / f"{args.tag}_cache"),
        "--reports-dir",
        str(HERE / ".cache" / f"{args.tag}_reports"),
        "--seed",
        str(args.seed),
    ]

    log_path = HERE / ".cache" / f"{args.tag}.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    print("LENH:", " ".join(cmd))
    print("LOG :", log_path)
    with log_path.open("w", encoding="utf-8") as log:
        proc = subprocess.Popen(
            cmd,
            cwd=str(HERE),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
        )
        assert proc.stdout is not None
        for line in proc.stdout:
            sys.stdout.write(line)
            log.write(line)
            log.flush()
        rc = proc.wait()

    print(f"EXIT {rc}")
    if rc == 0:
        meta = out_npz.parent / (out_npz.stem + ".meta.json")
        print("META:", meta, "exists" if meta.exists() else "MISSING")
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
