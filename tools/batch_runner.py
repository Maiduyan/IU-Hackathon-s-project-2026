#!/usr/bin/env python3
"""Multi-process batch benchmark runner for IT Hackathon 2026 (up to 1,000+ test cases).

Executes a CLI solver (`./solver --input <in> --output <out>`) with strict 120s timeout
enforcement, verifies every output independently via `tools/checker.py`, logs full metrics
to CSV, filters n=0 and low-utilization cases for TV1/TV2 debugging, and emits summary JSON.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import os
import shlex
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tools.checker import (
    DEFAULT_MAX_RUNTIME_SEC,
    CheckReport,
    load_problem_input,
    verify_files,
)

try:
    from tqdm import tqdm as _tqdm  # type: ignore
except ImportError:
    _tqdm = None

CSV_COLUMNS = [
    "test_id",
    "file_name",
    "status",
    "valid",
    "n_raw",
    "n_effective",
    "n_max_theoretical",
    "gap_to_nmax",
    "set_area",
    "sheet_area",
    "wa",
    "utilization_pct",
    "runtime_sec",
    "min_clearance_mm",
    "max_rigid_error_mm",
    "piece_type_count",
    "pieces_per_set",
    "has_circles",
    "has_concave",
    "max_vertex_count",
    "max_piece_diameter",
    "exceeds_sheet_width",
    "has_infeasible_circle",
    "exit_code",
    "primary_error_code",
    "violation_count",
    "warning_count",
    "error_summary",
]


def _progress_iter(iterable: Iterable[Any], total: int, desc: str, enabled: bool) -> Iterable[Any]:
    if not enabled:
        return iterable
    if _tqdm is not None:
        return _tqdm(iterable, total=total, desc=desc, unit="test")
    return iterable


def _strip_outer_quotes(token: str) -> str:
    if len(token) >= 2 and token[0] == token[-1] and token[0] in ('"', "'"):
        return token[1:-1]
    return token


def _build_solver_argv(
    solver_cmd_template: str | Sequence[str],
    input_path: str,
    output_path: str,
    *,
    is_windows: Optional[bool] = None,
) -> List[str]:
    """Expand solver command template safely into an argv list (Windows & POSIX safe)."""
    if isinstance(solver_cmd_template, str):
        win = (os.name == "nt") if is_windows is None else is_windows
        raw_tokens = shlex.split(solver_cmd_template, posix=(not win))
        tokens = [_strip_outer_quotes(t) for t in raw_tokens] if win else raw_tokens
    else:
        tokens = [str(t) for t in solver_cmd_template]

    has_placeholders = any(("{input}" in t or "{output}" in t) for t in tokens)
    if has_placeholders:
        return [t.format(input=input_path, output=output_path) for t in tokens]
    return tokens + ["--input", input_path, "--output", output_path]


def _evaluate_single_case(task: Dict[str, Any]) -> Dict[str, Any]:
    """Worker function: run solver subprocess with hard timeout, then run independent checker."""
    input_path = Path(task["input_path"])
    test_id = input_path.stem
    solver_cmd = task["solver_cmd"]
    timeout_sec = float(task["timeout_sec"])
    out_dir = Path(task["outputs_dir"])
    save_all_outputs = bool(task["save_all_outputs"])
    keep_failed_outputs = bool(task["keep_failed_outputs"])
    strict_precision = bool(task["strict_precision"])
    enable_extensions = bool(task["enable_extensions"])

    # Pre-parse input metadata so even solver crashes/timeouts record exact WA = L*W and metadata
    problem = load_problem_input(input_path)
    sheet_area = problem.sheet_l * problem.sheet_w

    tmp_dir = Path(tempfile.mkdtemp(prefix=f"hack_{test_id}_"))
    tmp_out = tmp_dir / f"{test_id}_output.json"

    exit_code: Optional[int] = None
    stderr_snippet = ""
    timed_out = False
    runtime_sec = 0.0

    try:
        argv = _build_solver_argv(solver_cmd, str(input_path), str(tmp_out))
        t0 = time.perf_counter()
        try:
            proc = subprocess.run(
                argv,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=timeout_sec,
                check=False,
                text=True,
            )
            runtime_sec = time.perf_counter() - t0
            exit_code = proc.returncode
            stderr_snippet = (proc.stderr or "").strip().splitlines()[-1] if proc.stderr else ""
        except subprocess.TimeoutExpired:
            runtime_sec = time.perf_counter() - t0
            timed_out = True
            exit_code = -9

        if timed_out:
            row = {
                "test_id": test_id,
                "file_name": input_path.name,
                "status": "TIMEOUT",
                "valid": False,
                "n_raw": 0,
                "n_effective": 0,
                "n_max_theoretical": problem.n_max_theoretical,
                "gap_to_nmax": problem.n_max_theoretical,
                "set_area": round(problem.set_area, 6),
                "sheet_area": round(sheet_area, 6),
                "wa": round(sheet_area, 6),
                "utilization_pct": 0.0,
                "runtime_sec": round(runtime_sec, 6),
                "min_clearance_mm": "",
                "max_rigid_error_mm": 0.0,
                "piece_type_count": len(problem.pieces),
                "pieces_per_set": problem.pieces_per_set,
                "has_circles": problem.has_circles,
                "has_concave": problem.has_concave,
                "max_vertex_count": problem.max_vertex_count,
                "max_piece_diameter": round(problem.max_piece_diameter, 6),
                "exceeds_sheet_width": problem.exceeds_sheet_width,
                "has_infeasible_circle": problem.has_infeasible_circle,
                "exit_code": exit_code,
                "primary_error_code": "TIMEOUT_EXCEEDED",
                "violation_count": 1,
                "warning_count": 0,
                "error_summary": f"Solver timed out after {timeout_sec:.1f}s (penalized n=0).",
            }
            return row

        if exit_code != 0:
            row = {
                "test_id": test_id,
                "file_name": input_path.name,
                "status": "SOLVER_CRASH",
                "valid": False,
                "n_raw": 0,
                "n_effective": 0,
                "n_max_theoretical": problem.n_max_theoretical,
                "gap_to_nmax": problem.n_max_theoretical,
                "set_area": round(problem.set_area, 6),
                "sheet_area": round(sheet_area, 6),
                "wa": round(sheet_area, 6),
                "utilization_pct": 0.0,
                "runtime_sec": round(runtime_sec, 6),
                "min_clearance_mm": "",
                "max_rigid_error_mm": 0.0,
                "piece_type_count": len(problem.pieces),
                "pieces_per_set": problem.pieces_per_set,
                "has_circles": problem.has_circles,
                "has_concave": problem.has_concave,
                "max_vertex_count": problem.max_vertex_count,
                "max_piece_diameter": round(problem.max_piece_diameter, 6),
                "exceeds_sheet_width": problem.exceeds_sheet_width,
                "has_infeasible_circle": problem.has_infeasible_circle,
                "exit_code": exit_code,
                "primary_error_code": "SOLVER_NONZERO_EXIT",
                "violation_count": 1,
                "warning_count": 0,
                "error_summary": f"Solver exited with code {exit_code}. {stderr_snippet[:200]}",
            }
            return row

        report: CheckReport = verify_files(
            input_path,
            tmp_out,
            runtime_sec=runtime_sec,
            max_runtime_sec=timeout_sec,
            strict_precision=strict_precision,
            enable_extensions=enable_extensions,
        )

        # Persist output.json & checker report if requested or on failure for debugging
        should_persist = save_all_outputs or (keep_failed_outputs and (not report.valid or report.n_effective == 0))
        if should_persist and tmp_out.exists():
            out_dir.mkdir(parents=True, exist_ok=True)
            shutil.copy2(tmp_out, out_dir / f"{test_id}_output.json")
            if not report.valid:
                (out_dir / f"{test_id}_checker_report.json").write_text(
                    json.dumps(report.to_dict(), indent=2, ensure_ascii=False),
                    encoding="utf-8",
                )

        first_err = report.violations[0].message if report.violations else ""
        row = {
            "test_id": test_id,
            "file_name": input_path.name,
            "status": report.status,
            "valid": report.valid,
            "n_raw": report.n_raw,
            "n_effective": report.n_effective,
            "n_max_theoretical": report.n_max_theoretical,
            "gap_to_nmax": max(0, report.n_max_theoretical - report.n_effective),
            "set_area": round(report.set_area, 6),
            "sheet_area": round(report.sheet_area, 6),
            "wa": round(report.wa, 6),
            "utilization_pct": round(report.utilization_pct, 4),
            "runtime_sec": round(runtime_sec, 6),
            "min_clearance_mm": (
                round(report.min_clearance_mm, 9) if report.min_clearance_mm is not None else ""
            ),
            "max_rigid_error_mm": f"{report.max_rigid_error_mm:.3e}",
            "piece_type_count": report.piece_type_count,
            "pieces_per_set": report.pieces_per_set,
            "has_circles": report.has_circles,
            "has_concave": report.has_concave,
            "max_vertex_count": report.max_vertex_count,
            "max_piece_diameter": round(report.max_piece_diameter, 6),
            "exceeds_sheet_width": report.exceeds_sheet_width,
            "has_infeasible_circle": report.has_infeasible_circle,
            "exit_code": exit_code,
            "primary_error_code": report.violations[0].code if report.violations else "",
            "violation_count": len(report.violations),
            "warning_count": len(report.warnings),
            "error_summary": first_err[:300],
        }
        return row
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def _percentile(values: Sequence[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    k = (len(ordered) - 1) * (pct / 100.0)
    lo = int(math.floor(k))
    hi = int(math.ceil(k))
    if lo == hi:
        return ordered[lo]
    return ordered[lo] + (ordered[hi] - ordered[lo]) * (k - lo)


def compute_summary(rows: Sequence[Dict[str, Any]], label: str) -> Dict[str, Any]:
    """Compute aggregate competition & QA metrics across all benchmarked test cases."""
    total = len(rows)
    if total == 0:
        return {"label": label, "total_tests": 0}

    valid_rows = [r for r in rows if r["valid"]]
    nonzero_rows = [r for r in rows if int(r["n_effective"]) > 0]
    zero_valid_rows = [r for r in rows if r["valid"] and int(r["n_effective"]) == 0]
    invalid_rows = [r for r in rows if not r["valid"]]

    ns = [int(r["n_effective"]) for r in rows]
    nmaxs = [int(r["n_max_theoretical"]) for r in rows]
    was = [float(r["wa"]) for r in rows]
    utils = [float(r["utilization_pct"]) for r in rows]
    runtimes = [float(r["runtime_sec"]) for r in rows]

    status_counts: Dict[str, int] = {}
    error_counts: Dict[str, int] = {}
    for r in rows:
        st = str(r["status"])
        status_counts[st] = status_counts.get(st, 0) + 1
        ec = str(r["primary_error_code"])
        if ec:
            error_counts[ec] = error_counts.get(ec, 0) + 1

    return {
        "label": label,
        "total_tests": total,
        "valid_count": len(valid_rows),
        "valid_rate_pct": round(100.0 * len(valid_rows) / total, 2),
        "nonzero_n_count": len(nonzero_rows),
        "valid_empty_n0_count": len(zero_valid_rows),
        "invalid_penalized_n0_count": len(invalid_rows),
        "total_n": sum(ns),
        "mean_n": round(statistics.mean(ns), 4),
        "mean_n_max": round(statistics.mean(nmaxs), 4),
        "total_wa_mm2": round(math.fsum(was), 4),
        "mean_wa_mm2": round(statistics.mean(was), 4),
        "mean_utilization_pct": round(statistics.mean(utils), 2),
        "median_utilization_pct": round(statistics.median(utils), 2),
        "p10_utilization_pct": round(_percentile(utils, 10.0), 2),
        "total_runtime_sec": round(math.fsum(runtimes), 4),
        "mean_runtime_sec": round(statistics.mean(runtimes), 4),
        "p95_runtime_sec": round(_percentile(runtimes, 95.0), 4),
        "max_runtime_sec": round(max(runtimes), 4),
        "status_breakdown": status_counts,
        "error_code_breakdown": error_counts,
    }


def _write_csv(path: Path, rows: Sequence[Dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in CSV_COLUMNS})


def run_batch(
    *,
    dataset_dir: str | Path,
    solver_cmd: str,
    out_dir: str | Path,
    label: str = "solver",
    pattern: str = "set_*.json",
    workers: int = 0,
    timeout_sec: float = DEFAULT_MAX_RUNTIME_SEC,
    limit: Optional[int] = None,
    low_util_threshold: float = 55.0,
    save_all_outputs: bool = False,
    keep_failed_outputs: bool = True,
    strict_precision: bool = False,
    enable_extensions: bool = False,
    show_progress: bool = True,
    sample_evenly: bool = False,
    csv_out: Optional[str | Path] = None,
) -> Dict[str, Any]:
    """Execute solver across all matching test cases in parallel and write CSV + triage artifacts."""
    ds_path = Path(dataset_dir)
    files = sorted(ds_path.glob(pattern))
    if not files and pattern == "set_*.json":
        files = sorted(ds_path.glob("*.json"))
    if not files:
        raise FileNotFoundError(f"No test files matching {pattern!r} found in {ds_path}")
    if limit is not None and limit > 0 and limit < len(files):
        if sample_evenly and limit > 1:
            step = (len(files) - 1) / (limit - 1)
            files = [files[int(round(i * step))] for i in range(limit)]
        else:
            files = files[:limit]

    run_dir = Path(out_dir)
    run_dir.mkdir(parents=True, exist_ok=True)
    outputs_dir = run_dir / "outputs"

    num_workers = workers if workers > 0 else max(1, (os.cpu_count() or 2))
    tasks = [
        {
            "input_path": str(fp),
            "solver_cmd": solver_cmd,
            "timeout_sec": timeout_sec,
            "outputs_dir": str(outputs_dir),
            "save_all_outputs": save_all_outputs,
            "keep_failed_outputs": keep_failed_outputs,
            "strict_precision": strict_precision,
            "enable_extensions": enable_extensions,
        }
        for fp in files
    ]

    rows: List[Dict[str, Any]] = []
    if num_workers == 1 or len(tasks) == 1:
        iterator = _progress_iter(tasks, total=len(tasks), desc=f"Benchmark [{label}]", enabled=show_progress)
        for t in iterator:
            rows.append(_evaluate_single_case(t))
    else:
        with ProcessPoolExecutor(max_workers=num_workers) as pool:
            futures = [pool.submit(_evaluate_single_case, t) for t in tasks]
            completed_iter = _progress_iter(
                as_completed(futures), total=len(futures), desc=f"Benchmark [{label}]", enabled=show_progress
            )
            for fut in completed_iter:
                rows.append(fut.result())

    # Keep deterministic test_id ordering in CSV
    rows.sort(key=lambda r: str(r["test_id"]))

    # Write primary benchmark CSV
    csv_path = Path(csv_out) if csv_out else (run_dir / "benchmark.csv")
    _write_csv(csv_path, rows)
    if csv_out and csv_path.resolve() != (run_dir / "benchmark.csv").resolve():
        _write_csv(run_dir / "benchmark.csv", rows)

    # Filter failed / n=0 cases for TV1 & TV2
    zero_or_failed = [r for r in rows if (not r["valid"]) or int(r["n_effective"]) == 0]
    _write_csv(run_dir / "failed_or_zero_cases.csv", zero_or_failed)

    # Filter valid but low-utilization cases for TV2 optimization
    low_util = [
        r
        for r in rows
        if r["valid"]
        and int(r["n_effective"]) > 0
        and (float(r["utilization_pct"]) < low_util_threshold or int(r["gap_to_nmax"]) >= 2)
    ]
    low_util.sort(key=lambda r: (float(r["utilization_pct"]), -int(r["gap_to_nmax"])))
    _write_csv(run_dir / "low_utilization_cases.csv", low_util)

    summary = compute_summary(rows, label=label)
    summary["dataset_dir"] = str(ds_path)
    summary["solver_cmd"] = solver_cmd
    summary["timeout_sec"] = timeout_sec
    summary["workers"] = num_workers
    summary["low_util_threshold_pct"] = low_util_threshold
    summary["low_util_count"] = len(low_util)
    summary["failed_or_zero_count"] = len(zero_or_failed)

    (run_dir / "summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return summary


def _default_solver_binary() -> str:
    root = Path(__file__).resolve().parent.parent
    candidates = [
        root / "build" / ("solver.exe" if os.name == "nt" else "solver"),
        root / "build" / "Release" / ("solver.exe" if os.name == "nt" else "solver"),
    ]
    for cand in candidates:
        if cand.exists():
            return str(cand)
    return str(candidates[0])


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="IT Hackathon 2026 Multi-Process Batch Benchmark Runner (TV3)."
    )
    parser.add_argument(
        "--dataset-dir",
        "--train",
        dest="dataset_dir",
        default="tests/btc",
        help="Directory containing test JSON files (default: tests/btc)",
    )
    parser.add_argument(
        "--solver-cmd",
        default=None,
        help="Full solver CLI command template, e.g. './build/solver --input {input} --output {output}'",
    )
    parser.add_argument(
        "--solver",
        default=None,
        help="Path to compiled solver binary (compatibility flag from HUONG_DAN_TEST.md)",
    )
    parser.add_argument(
        "--time-budget",
        type=float,
        default=None,
        help="Optional --time-budget <sec> forwarded to C++ solver when using --solver/default binary",
    )
    parser.add_argument(
        "--out-dir",
        default=None,
        help="Output directory for benchmark CSV, filtered cases, and summary.json",
    )
    parser.add_argument(
        "--csv",
        dest="csv_out",
        default=None,
        help="Optional direct CSV output path (compatibility flag from HUONG_DAN_TEST.md)",
    )
    parser.add_argument("--label", default="solver", help="Human-readable label (e.g. 'Baseline BLF')")
    parser.add_argument("--pattern", default="set_*.json", help="Glob pattern for test files (falls back to *.json)")
    parser.add_argument("--workers", type=int, default=0, help="Worker processes (0 = auto CPU count)")
    parser.add_argument("--timeout", type=float, default=DEFAULT_MAX_RUNTIME_SEC, help="Per-test timeout (s)")
    parser.add_argument("--limit", type=int, default=None, help="Optional max number of tests to run")
    parser.add_argument("--sample", action="store_true", help="Sample evenly across dataset when --limit is set")
    parser.add_argument(
        "--low-util-threshold",
        type=float,
        default=55.0,
        help="Flag valid cases below this fabric utilization percentage for TV2",
    )
    parser.add_argument("--save-all-outputs", action="store_true", help="Keep output.json for all cases")
    parser.add_argument("--no-keep-failed", action="store_true", help="Do not keep output.json on failed cases")
    parser.add_argument("--strict-precision", action="store_true", help="Require >= 9 decimals in checker")
    parser.add_argument("--enable-extensions", action="store_true", help="Enable TL-02 Finals extension checks")
    parser.add_argument("--quiet", action="store_true", help="Disable progress bar")

    args = parser.parse_args(argv)

    solver_cmd = args.solver_cmd
    if solver_cmd is None:
        solver_bin = args.solver or _default_solver_binary()
        solver_cmd = f'"{solver_bin}" --input {{input}} --output {{output}}'
        if args.time_budget is not None:
            solver_cmd += f" --time-budget {args.time_budget}"

    out_dir = args.out_dir
    if out_dir is None:
        out_dir = str(Path(args.csv_out).parent / Path(args.csv_out).stem) if args.csv_out else "results/run"

    summary = run_batch(
        dataset_dir=args.dataset_dir,
        solver_cmd=solver_cmd,
        out_dir=out_dir,
        label=args.label,
        pattern=args.pattern,
        workers=args.workers,
        timeout_sec=args.timeout,
        limit=args.limit,
        low_util_threshold=args.low_util_threshold,
        save_all_outputs=args.save_all_outputs,
        keep_failed_outputs=not args.no_keep_failed,
        strict_precision=args.strict_precision,
        enable_extensions=args.enable_extensions,
        show_progress=not args.quiet,
        sample_evenly=args.sample,
        csv_out=args.csv_out,
    )

    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
