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


def _build_labeler_cmd(template: str, input_path: str, output_path: str, tl: float) -> list[str]:
    """Thay {input}, {output}, {tl} vào mẫu lệnh rồi tách thành argv.

    Chuẩn hóa '\\' -> '/' tránh shlex hỏng backslash tren Windows.
    """
    import shlex

    filled = template.replace("{input}", input_path).replace(
        "{output}", output_path
    ).replace("{tl}", str(tl)).replace("\\", "/")
    return shlex.split(filled)


def process_file(job: dict) -> dict:
    input_path = Path(job["input"])
    output_path = Path(job["output"])
    labeler_cmd = job.get("labeler_cmd")
    teacher = job.get("teacher")

    started = time.perf_counter()
    record: dict = {
        "file": input_path.name,
        "ok": False,
        "error": "",
        "placed": 0,
        "valid": False,
        "runtime_s": 0.0,
        "rows": 0,
        "n_sets": 0.0,
        "n_ub": 0,
        "util": 0.0,
    }

    try:
        if not (job["reuse"] and output_path.exists()):
            output_path.parent.mkdir(parents=True, exist_ok=True)
            if labeler_cmd:
                cmd = _build_labeler_cmd(
                    labeler_cmd, str(input_path), str(output_path), job["time_limit"]
                )
                timeout = float(job["time_limit"]) + 30.0
                error_prefix = "labeler rc="
            else:
                if teacher is None:
                    record["error"] = "job thiếu cả labeler_cmd và teacher"
                    return record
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
                timeout = float(job["time_limit"]) + 20.0
                error_prefix = "teacher rc="

            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
            )
            if proc.returncode != 0:
                record["error"] = (
                    f"{error_prefix}{proc.returncode}: "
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

        # Thong so chat luong nghiem de train quality-weighted loss.
        set_area = problem.total_set_area()
        pieces_per_set = sum(piece.quantity for piece in problem.pieces)
        sheet_area = problem.L * problem.W
        n_sets = len(placements) / max(1, pieces_per_set)
        util = (n_sets * set_area / sheet_area) if sheet_area > 0 else 0.0
        n_ub = int(sheet_area / set_area) if set_area > 0 else 0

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
                "n_sets": float(n_sets),
                "n_ub": n_ub,
                "util": float(util),
            }
        )
    except subprocess.TimeoutExpired:
        record["error"] = "labeler timeout"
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
    parser.add_argument(
        "--labeler-cmd",
        type=str,
        default=None,
        help="Mẫu lệnh gọi packer bên ngoài (dùng cho Expert Iteration). "
        "Các chỗ trống {input}, {output}, {tl} được thay thế. Ví dụ: "
        '"D:/it-hackathon-2026/build/solver.exe --input {input} --output {output} --time-budget {tl}"',
    )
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

    teacher = None
    if args.labeler_cmd is None:
        teacher = find_teacher(args.teacher)
    labeler = args.labeler_cmd if args.labeler_cmd else str(teacher)
    files = sorted(args.train_dir.glob("set_*.json"))
    if not files:
        print(f"Không thấy file trong {args.train_dir}", file=sys.stderr)
        return 2
    files = files[args.offset : args.offset + args.limit]
    print(
        f"Labeler: {labeler}\n"
        f"File: {len(files)} (offset={args.offset}) | workers={args.workers} "
        f"| time_limit={args.time_limit}s | fill_ratio={args.fill_ratio} "
        f"| angle_diversity={args.angle_diversity}"
    )

    jobs = [
        {
            "input": str(path),
            "output": str(args.cache_dir / (path.stem + ".json")),
            "teacher": teacher,
            "labeler_cmd": args.labeler_cmd,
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
    file_util = []
    file_n = []
    file_n_ub = []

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
        file_util.append(record["util"])
        file_n.append(record["n_sets"])
        file_n_ub.append(record["n_ub"])

    X = np.concatenate(X_parts, axis=0).astype(np.float64)
    y_rank = np.concatenate(y_rank_parts).astype(np.float32)
    y_angle = np.concatenate(y_angle_parts).astype(np.int64)
    weight = np.concatenate(weight_parts).astype(np.float32)
    angle_conf = np.concatenate(conf_parts).astype(np.float32)
    file_id = np.concatenate(file_ids)
    type_index = np.concatenate(type_indices)

    # Nhan rong theo tung dong de train_and_export dung duoc quality weight.
    file_util_arr = np.asarray(file_util, dtype=np.float32)
    file_n_arr = np.asarray(file_n, dtype=np.float32)
    file_n_ub_arr = np.asarray(file_n_ub, dtype=np.int32)
    row_util = np.repeat(file_util_arr, file_rows).astype(np.float32)
    row_n = np.repeat(file_n_arr, file_rows).astype(np.float32)
    row_n_ub = np.repeat(file_n_ub_arr, file_rows).astype(np.int32)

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
        file_util=file_util_arr,
        file_n=file_n_arr,
        file_n_ub=file_n_ub_arr,
        row_util=row_util,
        row_n=row_n,
        row_n_ub=row_n_ub,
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
        "labeler": labeler,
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
        "util_mean": float(file_util_arr.mean()),
        "util_median": float(np.median(file_util_arr)),
        "util_p10": float(np.percentile(file_util_arr, 10)),
        "n_mean": float(file_n_arr.mean()),
        "n_ub_mean": float(file_n_ub_arr.mean()),
        "n_over_ub": float(np.mean(file_n_arr / np.maximum(1, file_n_ub_arr))),
        "file_util": [float(v) for v in file_util_arr],
        "file_n": [float(v) for v in file_n_arr],
        "file_n_ub": [int(v) for v in file_n_ub_arr],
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
        f"util mean/median/p10: {meta['util_mean']*100:.2f}% / {meta['util_median']*100:.2f}% / {meta['util_p10']*100:.2f}%",
        f"n mean / n_ub mean: {meta['n_mean']:.2f} / {meta['n_ub_mean']:.2f} (n/n_ub={meta['n_over_ub']:.3f})",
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
