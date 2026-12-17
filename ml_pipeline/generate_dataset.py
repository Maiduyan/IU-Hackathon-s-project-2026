"""Sinh dataset nhãn từ teacher packer.

Chạy song song nhiều file, mỗi file:
  1. gọi teacher (C++/Clipper2) lấy lời giải canonical,
  2. kiểm tra nhanh lời giải,
  3. trích 12 đặc trưng + nhãn y_rank / y_angle.

Kết quả: ``dataset.npz`` + ``dataset_meta.json`` + báo cáo trong ``reports/``.
"""

from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from canonical import (  # noqa: E402
    load_problem,
    load_solution,
    validate_solution,
)
from features import FEATURE_NAMES  # noqa: E402
from labels import ANGLE_BINS, build_rows  # noqa: E402


def find_teacher(explicit: Path | None) -> Path:
    candidates = []
    if explicit is not None:
        candidates.append(explicit)
    candidates.extend(
        [
            HERE / "teacher" / "build" / "teacher.exe",
            HERE / "teacher" / "build" / "Release" / "teacher.exe",
            HERE / "teacher" / "build" / "teacher",
        ]
    )
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    raise FileNotFoundError(
        "Không thấy teacher. Build trước:\n"
        f"  cmake -S {HERE / 'teacher'} -B {HERE / 'teacher' / 'build'} "
        "-DCMAKE_BUILD_TYPE=Release\n"
        f"  cmake --build {HERE / 'teacher' / 'build'} --config Release"
    )


def process_file(job: dict) -> dict:
    input_path = Path(job["input"])
    output_path = Path(job["output"])
    teacher = Path(job["teacher"])

    started = time.perf_counter()
    record: dict = {
        "file": input_path.name,
        "ok": False,
        "error": "",
        "placed": 0,
        "valid": False,
        "runtime_s": 0.0,
        "rows": 0,
    }

    try:
        if not (job["reuse"] and output_path.exists()):
            output_path.parent.mkdir(parents=True, exist_ok=True)
            cmd = [
                str(teacher),
                "--input",
                str(input_path),
                "--output",
                str(output_path),
                "--time-limit",
                str(job["time_limit"]),
                "--fill-ratio",
                str(job["fill_ratio"]),
                "--max-instances",
                str(job["max_instances"]),
                "--angle-diversity",
                str(job["angle_diversity"]),
                "--seed",
                str(job["seed"]),
                "--quiet",
            ]
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=job["time_limit"] + 20.0,
            )
            if proc.returncode != 0:
                record["error"] = (
                    f"teacher rc={proc.returncode}: "
                    f"{(proc.stderr or proc.stdout).strip()[:300]}"
                )
                return record

        problem = load_problem(input_path)
        placements = load_solution(output_path, problem)
        record["placed"] = len(placements)

        errors = validate_solution(problem, placements)
        record["valid"] = not errors and len(placements) > 0
        if errors:
            record["error"] = "; ".join(errors[:3])

        X, y_rank, y_angle, weight, angle_conf = build_rows(problem, placements)
        record.update(
            {
                "ok": True,
                "rows": int(X.shape[0]),
                "X": X,
                "y_rank": y_rank,
                "y_angle": y_angle,
                "weight": weight,
                "angle_conf": angle_conf,
                "piece_ids": [piece.id for piece in problem.pieces],
            }
        )
    except subprocess.TimeoutExpired:
        record["error"] = "teacher timeout"
    except Exception as exc:  # pragma: no cover - lỗi dữ liệu hiếm
        record["error"] = f"{type(exc).__name__}: {exc}"
    finally:
        record["runtime_s"] = time.perf_counter() - started
    return record


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Sinh dataset nhãn từ teacher")
    parser.add_argument(
        "--train-dir",
        type=Path,
        default=Path(r"D:\Train Model\ITHackathon\train"),
    )
    parser.add_argument("--teacher", type=Path, default=None)
    parser.add_argument("--limit", type=int, default=500)
    parser.add_argument("--offset", type=int, default=0)
    parser.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 4) // 2))
    parser.add_argument("--time-limit", type=float, default=3.0)
    parser.add_argument("--fill-ratio", type=float, default=0.10)
    parser.add_argument("--max-instances", type=int, default=120)
    parser.add_argument(
        "--angle-diversity",
        type=int,
        default=6,
        help="xáo k góc thấp nhất để nhãn góc đa dạng (0 = tắt)",
    )
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--reuse", action="store_true")
    parser.add_argument(
        "--output", type=Path, default=HERE / "dataset.npz"
    )
    parser.add_argument(
        "--reports-dir", type=Path, default=HERE / "reports"
    )
    parser.add_argument(
        "--cache-dir", type=Path, default=HERE / ".cache" / "teacher_out"
    )
    args = parser.parse_args(argv)

    teacher = find_teacher(args.teacher)
    files = sorted(args.train_dir.glob("set_*.json"))
    if not files:
        print(f"Không thấy file trong {args.train_dir}", file=sys.stderr)
        return 2
    files = files[args.offset : args.offset + args.limit]
    print(
        f"Teacher: {teacher}\n"
        f"File: {len(files)} (offset={args.offset}) | workers={args.workers} "
        f"| time_limit={args.time_limit}s | fill_ratio={args.fill_ratio} "
        f"| angle_diversity={args.angle_diversity}"
    )

    jobs = [
        {
            "input": str(path),
            "output": str(args.cache_dir / (path.stem + ".json")),
            "teacher": str(teacher),
            "time_limit": args.time_limit,
            "fill_ratio": args.fill_ratio,
            "max_instances": args.max_instances,
            "angle_diversity": args.angle_diversity,
            "seed": args.seed,
            "reuse": args.reuse,
        }
        for path in files
    ]

    records: list[dict] = []
    started = time.perf_counter()
    with mp.Pool(processes=max(1, args.workers)) as pool:
        for index, record in enumerate(pool.imap_unordered(process_file, jobs), 1):
            records.append(record)
            status = "OK" if record["ok"] and record["valid"] else "FAIL"
            if index % 10 == 0 or status != "OK":
                print(
                    f"[{index}/{len(jobs)}] {record['file']} {status} "
                    f"placed={record['placed']} "
                    f"t={record['runtime_s']:.2f}s {record['error'][:120]}"
                )
    wall = time.perf_counter() - started

    good = [record for record in records if record["ok"] and record["valid"]]
    if not good:
        print("Không có file hợp lệ — kiểm tra teacher.", file=sys.stderr)
        return 1

    X_parts = []
    y_rank_parts = []
    y_angle_parts = []
    weight_parts = []
    conf_parts = []
    file_ids = []
    type_indices = []
    file_rows = []
    file_names = []
    piece_ids_per_file = []

    for file_id, record in enumerate(sorted(good, key=lambda r: r["file"])):
        X_parts.append(record["X"])
        y_rank_parts.append(record["y_rank"])
        y_angle_parts.append(record["y_angle"])
        weight_parts.append(record["weight"])
        conf_parts.append(record["angle_conf"])
        file_ids.append(np.full(record["rows"], file_id, dtype=np.int32))
        type_indices.append(np.arange(record["rows"], dtype=np.int16))
        file_rows.append(record["rows"])
        file_names.append(record["file"])
        piece_ids_per_file.append(record["piece_ids"])

    X = np.concatenate(X_parts, axis=0).astype(np.float64)
    y_rank = np.concatenate(y_rank_parts).astype(np.float32)
    y_angle = np.concatenate(y_angle_parts).astype(np.int64)
    weight = np.concatenate(weight_parts).astype(np.float32)
    angle_conf = np.concatenate(conf_parts).astype(np.float32)
    file_id = np.concatenate(file_ids)
    type_index = np.concatenate(type_indices)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        args.output,
        X=X,
        y_rank=y_rank,
        y_angle=y_angle,
        weight=weight,
        angle_conf=angle_conf,
        file_id=file_id,
        type_index=type_index,
        feature_names=np.asarray(FEATURE_NAMES),
        file_names=np.asarray(file_names),
    )

    angle_hist = np.bincount(y_angle, minlength=ANGLE_BINS).tolist()
    meta = {
        "feature_names": FEATURE_NAMES,
        "rows": int(X.shape[0]),
        "files_used": len(file_names),
        "files_requested": len(jobs),
        "files_failed": len(records) - len(good),
        "files": file_names,
        "file_rows": file_rows,
        "piece_ids_per_file": piece_ids_per_file,
        "teacher": str(teacher),
        "time_limit": args.time_limit,
        "fill_ratio": args.fill_ratio,
        "max_instances": args.max_instances,
        "angle_diversity": args.angle_diversity,
        "seed": args.seed,
        "wall_seconds": wall,
        "avg_file_seconds": float(
            np.mean([record["runtime_s"] for record in good])
        ),
        "placed_total": int(sum(record["placed"] for record in good)),
        "angle_hist": angle_hist,
        "rank_mean": float(y_rank[weight > 0].mean()),
        "rank_std": float(y_rank[weight > 0].std()),
        "weight_coverage": float((weight > 0).mean()),
        "failures": [
            {"file": record["file"], "error": record["error"]}
            for record in records
            if not (record["ok"] and record["valid"])
        ][:50],
    }
    meta_path = args.output.with_suffix(".meta.json")
    meta_path.write_text(
        json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    args.reports_dir.mkdir(parents=True, exist_ok=True)
    report_path = args.reports_dir / "dataset_report.txt"
    lines = [
        "DATASET REPORT",
        f"rows: {X.shape[0]}",
        f"files: {len(file_names)}/{len(jobs)} tốt",
        f"wall: {wall:.1f}s, avg/file: {meta['avg_file_seconds']:.2f}s",
        f"placed_total: {meta['placed_total']}",
        f"weight coverage: {meta['weight_coverage']:.3f}",
        f"y_rank mean/std: {meta['rank_mean']:.3f} / {meta['rank_std']:.3f}",
        f"angle hist: {angle_hist}",
        "",
        "Failures (tối đa 50):",
    ]
    lines.extend(
        f"  {item['file']}: {item['error']}" for item in meta["failures"]
    )
    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(
        f"\nĐã ghi {args.output} — rows={X.shape[0]}, files={len(file_names)}, "
        f"wall={wall:.1f}s\nBáo cáo: {report_path}"
    )
    print(f"angle_hist={angle_hist}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
