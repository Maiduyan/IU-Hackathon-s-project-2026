"""batch_runner.py — TV3: chạy đa luồng 1.000 file test, xuất báo cáo CSV.

Cách dùng:
    python tools/batch_runner.py --dataset dataset --solver build/solver.exe \
        --results results --jobs 8

Mỗi file test là một thư mục con chứa input.json (dataset/<case>/input.json).
Kết quả mỗi case: results/<case>/output.json + một dòng trong results/report.csv.
"""

from __future__ import annotations

import argparse
import csv
import json
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path


def run_case(case_dir: Path, solver: Path, results_root: Path) -> dict:
    input_path = case_dir / "input.json"
    out_dir = results_root / case_dir.name
    out_dir.mkdir(parents=True, exist_ok=True)
    output_path = out_dir / "output.json"

    row = {"case": case_dir.name, "runtime_s": "", "status": "", "detail": ""}

    start = time.perf_counter()
    try:
        proc = subprocess.run(
            [str(solver), "--input", str(input_path), "--output", str(output_path)],
            capture_output=True,
            text=True,
            timeout=120,
        )
    except subprocess.TimeoutExpired:
        row.update(status="TIMEOUT", detail="quá 120s")
        return row

    row["runtime_s"] = f"{time.perf_counter() - start:.3f}"

    if proc.returncode != 0:
        row.update(status="CRASH", detail=(proc.stderr or "").strip()[:300])
        return row

    checker = Path(__file__).with_name("checker.py")
    check = subprocess.run(
        [sys.executable, str(checker), "--input", str(input_path), "--output", str(output_path)],
        capture_output=True,
        text=True,
    )
    row["status"] = "OK" if check.returncode == 0 else "WA"
    row["detail"] = (check.stdout or check.stderr).strip()[:300]
    return row


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Chạy benchmark song song")
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--solver", type=Path, required=True)
    parser.add_argument("--results", type=Path, default=Path("results"))
    parser.add_argument("--jobs", type=int, default=8)
    args = parser.parse_args(argv)

    cases = sorted(p for p in args.dataset.iterdir() if (p / "input.json").is_file())
    if not cases:
        print(f"Không tìm thấy case nào trong {args.dataset}", file=sys.stderr)
        return 2

    print(f"Chạy {len(cases)} case với {args.jobs} luồng...")
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        rows = list(pool.map(lambda c: run_case(c, args.solver, args.results), cases))

    args.results.mkdir(parents=True, exist_ok=True)
    report = args.results / "report.csv"
    with report.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=["case", "runtime_s", "status", "detail"])
        writer.writeheader()
        writer.writerows(rows)

    ok = sum(1 for r in rows if r["status"] == "OK")
    print(json.dumps({"total": len(rows), "ok": ok, "failed": len(rows) - ok}, indent=2))
    print(f"Báo cáo: {report}")
    return 0 if ok == len(rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())
