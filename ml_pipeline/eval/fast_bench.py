"""Benchmark nhanh bang engine (khong qua tools/checker.py cua Python).

Engine tu validate bang validator.cpp va in thong so ra stderr:
    n=20 n_ub=35 WA=3981433.783 util=0.557618 ms=1038 valid=1

Script nay chay song song nhieu file, parse thong so do, va tong hop.
Dung de A/B model tren 1000 file ma khong ton ~25s/file cho exact geometry
cua tools/checker.py. Van nen spot-check bang checker.py truoc khi chot.

Vi du:
    python eval/fast_bench.py --solver D:/it-hackathon-2026/build_m0/solver.exe \
        --data-dir D:/it-hackathon-2026/tests/btc --limit 1000 --time-budget 1 \
        --workers 12 --csv results/fast_new_1s.csv
"""

from __future__ import annotations

import argparse
import csv
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

PATTERN = re.compile(
    r"n=(\d+)\s+n_ub=(\d+)\s+WA=([0-9.eE+-]+)\s+util=([0-9.eE+-]+)\s+ms=(\d+)\s+valid=(\d+)"
)


def run_one(args: tuple[Path, Path, float, Path]) -> dict:
    path, out_path, budget, solver = args
    cmd = [
        str(solver),
        "--input",
        str(path),
        "--output",
        str(out_path),
        "--time-budget",
        str(budget),
    ]
    try:
        proc = subprocess.run(
            cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=budget + 60.0,
        )
        text = (proc.stdout or "") + "\n" + (proc.stderr or "")
        match = PATTERN.search(text)
        row = {"file": path.name, "rc": proc.returncode}
        if match:
            row.update(
                {
                    "n": int(match.group(1)),
                    "n_ub": int(match.group(2)),
                    "wa": float(match.group(3)),
                    "util": float(match.group(4)),
                    "ms": int(match.group(5)),
                    "valid": int(match.group(6)),
                }
            )
        else:
            row.update({"n": 0, "n_ub": 0, "wa": 0.0, "util": 0.0, "ms": 0, "valid": 0})
            row["error"] = text.strip()[-200:]
        return row
    except subprocess.TimeoutExpired:
        return {"file": path.name, "rc": -1, "n": 0, "n_ub": 0, "wa": 0.0,
                "util": 0.0, "ms": 0, "valid": 0, "error": "timeout"}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--solver", type=Path, required=True)
    ap.add_argument("--data-dir", type=Path, required=True)
    ap.add_argument("--limit", type=int, default=1000)
    ap.add_argument("--offset", type=int, default=0)
    ap.add_argument("--time-budget", type=float, default=1.0)
    ap.add_argument("--workers", type=int, default=12)
    ap.add_argument("--csv", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, default=None)
    args = ap.parse_args(argv)

    files = sorted(args.data_dir.glob("set_*.json"))[args.offset : args.offset + args.limit]
    if not files:
        print("Khong co file.", file=sys.stderr)
        return 2
    out_dir = args.out_dir or (args.csv.parent / (args.csv.stem + "_out"))
    out_dir.mkdir(parents=True, exist_ok=True)

    jobs = [(f, out_dir / (f.stem + ".json"), args.time_budget, args.solver) for f in files]
    rows: list[dict] = []
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        for i, row in enumerate(pool.map(run_one, jobs), start=1):
            rows.append(row)
            if i % 50 == 0 or i == len(jobs):
                print(f"[{i}/{len(jobs)}]", flush=True)

    args.csv.parent.mkdir(parents=True, exist_ok=True)
    fields = ["file", "n", "n_ub", "wa", "util", "ms", "valid", "rc"]
    with args.csv.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k) for k in fields})

    n_mean = sum(r["n"] for r in rows) / len(rows)
    u_mean = sum(r["util"] for r in rows) / len(rows) * 100.0
    valid = sum(1 for r in rows if r["valid"] == 1)
    ratio = sum(r["n"] / max(1, r["n_ub"]) for r in rows) / len(rows)
    print(
        f"Files={len(rows)} mean_n={n_mean:.3f} mean_util={u_mean:.3f}% "
        f"valid={valid}/{len(rows)} n/n_ub={ratio:.4f} budget={args.time_budget}s"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
