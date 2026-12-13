#!/usr/bin/env python3
"""QA Bug Triage Router (TV1/TV2) & Proposal S1 (Section B3) Benchmark Table Generator.

Reads one or two `benchmark.csv` files produced by `tools/batch_runner.py`:
1. Classifies every `n=0`, invalid, or low-utilization testcase and routes actionable
   tickets to TV1 (Core Geometry & I/O) or TV2 (Search & Optimization).
2. Generates a ready-to-paste Markdown comparison table (Baseline BLF vs Meta-Block + SA)
   for Proposal Mẫu S1 (Mục B3), including WA reduction, utilization gain, runtime P95/max,
   head-to-head win/tie/loss, and official Tie-breaker (< 0.01 mm^2 WA) assessment.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

TV1_ERROR_CODES = {
    "SCHEMA_ROOT_NOT_OBJECT",
    "SCHEMA_MISSING_PLACEMENTS",
    "SCHEMA_EXTRA_KEYS",
    "SCHEMA_PLACEMENTS_NOT_ARRAY",
    "SCHEMA_PLACEMENT_NOT_OBJECT",
    "OUTPUT_FILE_MISSING",
    "INVALID_JSON_SYNTAX",
    "PRECISION_BELOW_9_DECIMALS",
    "GEOMETRY_TYPE_MISMATCH",
    "CIRCLE_POLYGONIZED",
    "INVALID_CIRCLE_CENTER",
    "INVALID_CIRCLE_RADIUS",
    "CIRCLE_RADIUS_MISMATCH",
    "INVALID_POLYGON_VERTICES",
    "VERTEX_COUNT_MISMATCH",
    "VERTEX_ORDER_REVERSED",
    "VERTEX_ORDER_SHIFTED",
    "RIGID_TRANSFORM_MIRRORED",
    "RIGID_TRANSFORM_SCALED",
    "RIGID_TRANSFORM_ERROR",
    "OUT_OF_BOUNDS_CIRCLE",
    "OUT_OF_BOUNDS_POLYGON",
    "CLEARANCE_VIOLATION",
    "PAIRWISE_OVERLAP",
    "SOLVER_NONZERO_EXIT",
}

TV2_ERROR_CODES = {
    "TIMEOUT_EXCEEDED",
    "INVALID_SET_ID",
    "NEGATIVE_SET_ID",
    "MISSING_PIECE_ID",
    "UNKNOWN_PIECE_ID",
    "SET_ID_NON_CONSECUTIVE",
    "INCOMPLETE_SET",
    "DUPLICATE_PIECE_IN_SET",
    "DUPLICATE_PIECE_INSTANCE",
}

TIE_BREAKER_WA_EPS = 0.01  # mm^2 per competition rules


def _to_bool(val: Any) -> bool:
    if isinstance(val, bool):
        return val
    return str(val).strip().lower() in ("true", "1", "yes")


def load_benchmark_csv(path: str | Path) -> List[Dict[str, Any]]:
    """Load a benchmark.csv file with typed numeric and boolean fields."""
    rows: List[Dict[str, Any]] = []
    with open(path, "r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for raw in reader:
            rows.append(
                {
                    "test_id": raw["test_id"],
                    "file_name": raw["file_name"],
                    "status": raw["status"],
                    "valid": _to_bool(raw["valid"]),
                    "n_raw": int(raw["n_raw"]),
                    "n_effective": int(raw["n_effective"]),
                    "n_max_theoretical": int(raw["n_max_theoretical"]),
                    "gap_to_nmax": int(raw["gap_to_nmax"]),
                    "set_area": float(raw["set_area"]),
                    "sheet_area": float(raw["sheet_area"]),
                    "wa": float(raw["wa"]),
                    "utilization_pct": float(raw["utilization_pct"]),
                    "runtime_sec": float(raw["runtime_sec"]),
                    "min_clearance_mm": (
                        float(raw["min_clearance_mm"]) if raw.get("min_clearance_mm", "") != "" else None
                    ),
                    "piece_type_count": int(raw["piece_type_count"]),
                    "pieces_per_set": int(raw["pieces_per_set"]),
                    "has_circles": _to_bool(raw["has_circles"]),
                    "has_concave": _to_bool(raw["has_concave"]),
                    "max_vertex_count": int(raw["max_vertex_count"]),
                    "max_piece_diameter": float(raw["max_piece_diameter"]),
                    "exceeds_sheet_width": _to_bool(raw["exceeds_sheet_width"]),
                    "has_infeasible_circle": _to_bool(raw.get("has_infeasible_circle", False)),
                    "primary_error_code": raw.get("primary_error_code", ""),
                    "violation_count": int(raw.get("violation_count", 0) or 0),
                    "warning_count": int(raw.get("warning_count", 0) or 0),
                    "error_summary": raw.get("error_summary", ""),
                }
            )
    return rows


def _percentile(values: Sequence[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    k = (len(ordered) - 1) * (pct / 100.0)
    lo = int(math.floor(k))
    hi = int(math.ceil(k))
    return ordered[lo] if lo == hi else ordered[lo] + (ordered[hi] - ordered[lo]) * (k - lo)


def summarize_rows(rows: Sequence[Dict[str, Any]], label: str) -> Dict[str, Any]:
    total = len(rows)
    if total == 0:
        return {"label": label, "total_tests": 0}
    valid_cnt = sum(1 for r in rows if r["valid"])
    invalid_cnt = total - valid_cnt
    valid_empty_cnt = sum(1 for r in rows if r["valid"] and r["n_effective"] == 0)
    zero_total_cnt = sum(1 for r in rows if r["n_effective"] == 0)
    over_110s = sum(1 for r in rows if r["runtime_sec"] > 110.0)
    over_120s = sum(1 for r in rows if r["runtime_sec"] > 120.0)

    ns = [r["n_effective"] for r in rows]
    was = [r["wa"] for r in rows]
    utils = [r["utilization_pct"] for r in rows]
    rts = [r["runtime_sec"] for r in rows]

    return {
        "label": label,
        "total_tests": total,
        "valid_count": valid_cnt,
        "valid_rate_pct": 100.0 * valid_cnt / total,
        "invalid_count": invalid_cnt,
        "valid_empty_n0_count": valid_empty_cnt,
        "total_n0_count": zero_total_cnt,
        "total_n": sum(ns),
        "mean_n": statistics.mean(ns),
        "total_wa": math.fsum(was),
        "mean_wa": statistics.mean(was),
        "mean_util": statistics.mean(utils),
        "median_util": statistics.median(utils),
        "total_runtime": math.fsum(rts),
        "mean_runtime": statistics.mean(rts),
        "p95_runtime": _percentile(rts, 95.0),
        "max_runtime": max(rts),
        "over_110s_count": over_110s,
        "over_120s_count": over_120s,
    }


def triage_cases(
    rows: Sequence[Dict[str, Any]],
    *,
    low_util_threshold: float = 55.0,
) -> Dict[str, Any]:
    """Classify n=0, invalid, and low-utilization cases and assign owners (TV1 vs TV2)."""
    tv1_tickets: List[Dict[str, Any]] = []
    tv2_tickets: List[Dict[str, Any]] = []
    expected_infeasible: List[Dict[str, Any]] = []

    by_category: Dict[str, Counter] = defaultdict(Counter)

    for r in rows:
        code = r["primary_error_code"]
        if not r["valid"]:
            if code in TV1_ERROR_CODES:
                owner = "TV1"
                severity = "P0-CRITICAL"
                action = _recommended_fix(code, r)
                tv1_tickets.append({**r, "owner": owner, "severity": severity, "recommended_action": action})
                by_category["TV1"][code] += 1
            else:
                owner = "TV2"
                severity = "P0-CRITICAL"
                action = _recommended_fix(code or r["status"], r)
                tv2_tickets.append({**r, "owner": owner, "severity": severity, "recommended_action": action})
                by_category["TV2"][code or r["status"]] += 1
        elif r["n_effective"] == 0:
            # Valid empty output: check if physically infeasible vs missed placement
            if r["n_max_theoretical"] == 0 or r["has_infeasible_circle"]:
                expected_infeasible.append(
                    {
                        **r,
                        "owner": "INFO",
                        "severity": "EXPECTED_INFEASIBLE",
                        "recommended_action": (
                            "Confirm Fail-Fast (< 1 ms) triggers cleanly in TV1 io_json.cpp."
                        ),
                    }
                )
                by_category["INFEASIBLE"]["PHYSICALLY_INFEASIBLE"] += 1
            else:
                reason_code = "MISSED_OVERSIZED_ROTATION_KT04" if r["exceeds_sheet_width"] else "MISSED_FEASIBLE_N0"
                tv2_tickets.append(
                    {
                        **r,
                        "owner": "TV2",
                        "severity": "P0-HIGH",
                        "primary_error_code": reason_code,
                        "recommended_action": (
                            "Testcase appears feasible (n_max >= 1) but solver returned n=0. "
                            + (
                                "KT-04: piece diameter > W=1500mm; verify rotated bounding box check before rejecting."
                                if r["exceeds_sheet_width"]
                                else "Inspect BLF/Meta-Block initial placement grid & rotation angles."
                            )
                        ),
                    }
                )
                by_category["TV2"][reason_code] += 1
        elif r["utilization_pct"] < low_util_threshold or r["gap_to_nmax"] >= 2:
            tags = []
            if r["has_concave"]:
                tags.append("concave")
            if r["has_circles"]:
                tags.append("circle")
            if r["max_vertex_count"] >= 100:
                tags.append("high-vertex")
            if r["exceeds_sheet_width"]:
                tags.append("oversized-KT04")
            tag_str = ",".join(tags) if tags else "standard"
            tv2_tickets.append(
                {
                    **r,
                    "owner": "TV2",
                    "severity": "P1-OPTIMIZATION",
                    "primary_error_code": "LOW_UTILIZATION",
                    "recommended_action": (
                        f"Utilization={r['utilization_pct']:.2f}% (n={r['n_effective']}/{r['n_max_theoretical']}, "
                        f"profile={tag_str}). Tune Meta-Block 0°/180° nesting or SA angle set."
                    ),
                }
            )
            by_category["TV2"]["LOW_UTILIZATION"] += 1

    tv1_tickets.sort(key=lambda x: (x["primary_error_code"], x["test_id"]))
    tv2_tickets.sort(key=lambda x: (0 if x["severity"].startswith("P0") else 1, x["utilization_pct"], -x["wa"]))

    return {
        "tv1_count": len(tv1_tickets),
        "tv2_count": len(tv2_tickets),
        "expected_infeasible_count": len(expected_infeasible),
        "counts_by_owner_and_code": {k: dict(v) for k, v in by_category.items()},
        "tv1_tickets": tv1_tickets,
        "tv2_tickets": tv2_tickets,
        "expected_infeasible": expected_infeasible,
    }


def _recommended_fix(code: str, row: Dict[str, Any]) -> str:
    hints = {
        "CLEARANCE_VIOLATION": "Increase Clipper2 offset delta slightly (e.g. 0.505 -> 0.51 mm) & enforce verifyExactSolution() >= 1.000001 mm.",
        "PAIRWISE_OVERLAP": "Verify Clipper2 winding order & analytical circle-polygon check (KT-02) in geometry.cpp.",
        "OUT_OF_BOUNDS_POLYGON": "Clamp/verify transformed raw vertices strictly inside [0, L] x [0, W] in Exact Vector Post-Check.",
        "OUT_OF_BOUNDS_CIRCLE": "Verify x_c in [r, L-r] and y_c in [r, W-r] analytically in geometry.cpp (KT-02).",
        "VERTEX_COUNT_MISMATCH": "KT-01 violation: export transformed RAW vertices, never Clipper2-simplified vertices.",
        "RIGID_TRANSFORM_MIRRORED": "Remove reflection/mirror moves; enforce det(Rot(theta)) = +1.",
        "RIGID_TRANSFORM_ERROR": "Print coordinates with >= 9 decimal places (std::setprecision(10)) in io_json.cpp.",
        "SCHEMA_EXTRA_KEYS": "KT-01: output.json must contain ONLY top-level key 'placements'.",
        "INVALID_JSON_SYNTAX": "KT-03: redirect all debug logs to stderr, never stdout/output file.",
        "TIMEOUT_EXCEEDED": "KT-03: enforce hard Early Stopping cutoff at 110s and flush best_solution cleanly.",
        "INCOMPLETE_SET": "Commit placements to best_solution only after a complete set_id is placed.",
    }
    return hints.get(code, f"Inspect saved output & checker report for {row['test_id']} ({code}).")


def render_triage_markdown(triage: Dict[str, Any], label: str) -> str:
    lines = [
        f"# Báo cáo Phân loại Lỗi QA & Tối ưu (Triage) — {label}",
        "",
        "## 1. Tổng hợp phân công xử lý",
        "",
        f"- **Gửi TV1 (Core Geometry & I/O — C++):** `{triage['tv1_count']}` testcase cần fix.",
        f"- **Gửi TV2 (Search & Optimization — C++):** `{triage['tv2_count']}` testcase (bao gồm `n=0` khả thi, timeout và tận dụng kém).",
        f"- **Testcase bất khả thi vật lý (Fail-Fast hợp lệ):** `{triage['expected_infeasible_count']}` testcase.",
        "",
    ]

    if triage["counts_by_owner_and_code"]:
        lines.extend(["### Phân bố mã lỗi theo thành viên", "", "| Thành viên | Mã phân loại | Số lượng |", "| :--- | :--- | ---: |"])
        for owner, counts in triage["counts_by_owner_and_code"].items():
            for code, cnt in sorted(counts.items(), key=lambda kv: -kv[1]):
                lines.append(f"| {owner} | `{code}` | {cnt} |")
        lines.append("")

    def _append_ticket_table(title: str, tickets: Sequence[Dict[str, Any]], max_rows: int = 25) -> None:
        lines.extend([f"## {title}", ""])
        if not tickets:
            lines.extend(["_Không có testcase nào thuộc nhóm này (0 lỗi)._", ""])
            return
        lines.append("| Test ID | Mức độ | Mã lỗi | n / n_max | Util (%) | Runtime (s) | Khuyến nghị xử lý |")
        lines.append("| :--- | :--- | :--- | ---: | ---: | ---: | :--- |")
        for t in tickets[:max_rows]:
            lines.append(
                f"| `{t['test_id']}` | {t['severity']} | `{t['primary_error_code']}` | "
                f"{t['n_effective']} / {t['n_max_theoretical']} | {t['utilization_pct']:.2f}% | "
                f"{t['runtime_sec']:.3f} | {t['recommended_action']} |"
            )
        if len(tickets) > max_rows:
            lines.append(f"\n_Hiển thị {max_rows}/{len(tickets)} testcase ưu tiên cao nhất._")
        lines.append("")

    _append_ticket_table("2. Danh sách gửi TV1 (Lỗi Hình học / I/O / Schema)", triage["tv1_tickets"])
    _append_ticket_table("3. Danh sách gửi TV2 (Lỗi n=0 khả thi / Timeout / Tận dụng kém)", triage["tv2_tickets"])
    _append_ticket_table("4. Testcase bất khả thi vật lý (Xác nhận Fail-Fast < 1ms)", triage["expected_infeasible"])
    return "\n".join(lines)


def render_proposal_markdown(
    baseline_rows: Sequence[Dict[str, Any]],
    candidate_rows: Optional[Sequence[Dict[str, Any]]],
    *,
    baseline_label: str = "Baseline BLF",
    candidate_label: str = "Meta-Block + SA",
) -> str:
    """Render ready-to-paste Proposal Mẫu S1 (Section B3) experimental benchmark report."""
    b_sum = summarize_rows(baseline_rows, baseline_label)
    lines = [
        "# Bảng Số liệu Thực nghiệm đối chứng — Proposal Mẫu S1 (Mục B3)",
        "",
        "Tất cả kết quả bên dưới được kiểm chứng độc lập bằng **Local Checker IEEE 754 `double`** (`tools/checker.py`) "
        "theo đủ 5 ràng buộc hình học của Ban Tổ chức (khe cắt $\\ge 1.0\\text{ mm}$, sai số biến đổi cứng $\\le 10^{-6}\\text{ mm}$, "
        "giải tích hình tròn, giới hạn thời gian $\\le 120\\text{ s/test}$).",
        "",
    ]

    if candidate_rows is None:
        lines.extend(
            [
                "| Chỉ số đánh giá | " + baseline_label + " |",
                "| :--- | ---: |",
                f"| Số lượng bộ test đánh giá | {b_sum['total_tests']} |",
                f"| Tỷ lệ hợp lệ 100% (0 vi phạm hình học) | {b_sum['valid_rate_pct']:.2f}% ({b_sum['valid_count']}/{b_sum['total_tests']}) |",
                f"| Số test bị phạt `n = 0` do lỗi/timeout | {b_sum['invalid_count']} |",
                f"| Tổng số bộ hoàn chỉnh ($\\sum n$) | {b_sum['total_n']} |",
                f"| Số bộ trung bình mỗi test ($\\bar{{n}}$) | {b_sum['mean_n']:.2f} |",
                f"| Tổng diện tích vải thừa ($\\sum WA$, $\\text{{mm}}^2$) | {b_sum['total_wa']:,.2f} |",
                f"| Tỷ lệ tận dụng vải trung bình / trung vị | {b_sum['mean_util']:.2f}% / {b_sum['median_util']:.2f}% |",
                f"| Thời gian chạy TB / P95 / Max (s) | {b_sum['mean_runtime']:.3f}s / {b_sum['p95_runtime']:.3f}s / {b_sum['max_runtime']:.3f}s |",
                f"| Tổng thời gian chạy (Tie-breaker) | {b_sum['total_runtime']:.3f}s |",
                "",
            ]
        )
        return "\n".join(lines)

    c_sum = summarize_rows(candidate_rows, candidate_label)
    delta_n = c_sum["total_n"] - b_sum["total_n"]
    delta_wa = c_sum["total_wa"] - b_sum["total_wa"]
    wa_reduction_pct = (
        (100.0 * (b_sum["total_wa"] - c_sum["total_wa"]) / b_sum["total_wa"])
        if b_sum["total_wa"] > 0.0
        else 0.0
    )
    delta_util = c_sum["mean_util"] - b_sum["mean_util"]
    delta_rt = c_sum["total_runtime"] - b_sum["total_runtime"]

    lines.extend(
        [
            "## 1. Bảng so sánh tổng thể (Baseline vs. Đề xuất)",
            "",
            f"| Chỉ số đánh giá | {baseline_label} | {candidate_label} | Cải thiện ($\\Delta$) |",
            "| :--- | ---: | ---: | ---: |",
            f"| Số bộ test đánh giá | {b_sum['total_tests']} | {c_sum['total_tests']} | — |",
            f"| Tỷ lệ hợp lệ 100% (0 lỗi hình học) | {b_sum['valid_rate_pct']:.2f}% ({b_sum['valid_count']}/{b_sum['total_tests']}) | {c_sum['valid_rate_pct']:.2f}% ({c_sum['valid_count']}/{c_sum['total_tests']}) | {c_sum['valid_rate_pct'] - b_sum['valid_rate_pct']:+.2f}% |",
            f"| Số test bị phạt `n = 0` (lỗi / quá giờ) | {b_sum['invalid_count']} | {c_sum['invalid_count']} | {c_sum['invalid_count'] - b_sum['invalid_count']:+d} |",
            f"| Tổng số bộ hoàn chỉnh ($\\sum n$) | {b_sum['total_n']} | {c_sum['total_n']} | **{delta_n:+d}** |",
            f"| Số bộ trung bình / test ($\\bar{{n}}$) | {b_sum['mean_n']:.3f} | {c_sum['mean_n']:.3f} | {c_sum['mean_n'] - b_sum['mean_n']:+.3f} |",
            f"| Tổng diện tích vải thừa ($\\sum WA$, $\\text{{mm}}^2$) | {b_sum['total_wa']:,.2f} | {c_sum['total_wa']:,.2f} | **{delta_wa:+,.2f}** ({wa_reduction_pct:+.2f}% giảm WA) |",
            f"| Diện tích vải thừa TB / test ($\\text{{mm}}^2$) | {b_sum['mean_wa']:,.2f} | {c_sum['mean_wa']:,.2f} | {c_sum['mean_wa'] - b_sum['mean_wa']:+,.2f} |",
            f"| Tỷ lệ tận dụng vải TB (%) | {b_sum['mean_util']:.2f}% | {c_sum['mean_util']:.2f}% | **{delta_util:+.2f}%** |",
            f"| Tỷ lệ tận dụng vải Trung vị (%) | {b_sum['median_util']:.2f}% | {c_sum['median_util']:.2f}% | {c_sum['median_util'] - b_sum['median_util']:+.2f}% |",
            f"| Thời gian chạy TB / P95 / Max (s) | {b_sum['mean_runtime']:.3f} / {b_sum['p95_runtime']:.3f} / {b_sum['max_runtime']:.3f} | {c_sum['mean_runtime']:.3f} / {c_sum['p95_runtime']:.3f} / {c_sum['max_runtime']:.3f} | — |",
            f"| Tổng thời gian chạy (s) | {b_sum['total_runtime']:.3f}s | {c_sum['total_runtime']:.3f}s | {delta_rt:+.3f}s |",
            f"| Số test vượt ngưỡng cắt cứng 110s / 120s | {b_sum['over_110s_count']} / {b_sum['over_120s_count']} | {c_sum['over_110s_count']} / {c_sum['over_120s_count']} | — |",
            "",
        ]
    )

    # Head-to-head comparison on matched test_ids
    b_map = {r["test_id"]: r for r in baseline_rows}
    c_map = {r["test_id"]: r for r in candidate_rows}
    common_ids = sorted(set(b_map.keys()) & set(c_map.keys()))

    wins = ties = losses = 0
    for tid in common_ids:
        b_wa = b_map[tid]["wa"]
        c_wa = c_map[tid]["wa"]
        if b_wa - c_wa >= TIE_BREAKER_WA_EPS:
            wins += 1
        elif c_wa - b_wa >= TIE_BREAKER_WA_EPS:
            losses += 1
        else:
            ties += 1

    # Tie-breaker overall verdict per competition rules
    wa_abs_diff = abs(b_sum["total_wa"] - c_sum["total_wa"])
    if wa_abs_diff < TIE_BREAKER_WA_EPS:
        winner = candidate_label if c_sum["total_runtime"] < b_sum["total_runtime"] else baseline_label
        tie_note = (
            f"Chênh lệch tổng $WA = {wa_abs_diff:.6f}\\text{{ mm}}^2 < 0.01\\text{{ mm}}^2$ "
            f"-> Kích hoạt tiêu chí phụ (Tie-breaker): **{winner}** thắng nhờ tổng thời gian chạy nhỏ hơn."
        )
    else:
        winner = candidate_label if c_sum["total_wa"] < b_sum["total_wa"] else baseline_label
        tie_note = (
            f"**{winner}** thắng trực tiếp ở tiêu chí chính (tổng $WA$ thấp hơn "
            f"{wa_abs_diff:,.2f} $\\text{{mm}}^2$, tăng {abs(delta_n)} bộ hoàn chỉnh)."
        )

    lines.extend(
        [
            "## 2. Đối đầu trực tiếp (Head-to-Head) & Tiêu chí phụ (Tie-breaker)",
            "",
            f"- Số cặp test chung: `{len(common_ids)}`",
            f"- **{candidate_label} thắng (WA thấp hơn $\\ge 0.01\\text{{ mm}}^2$):** `{wins}` test",
            f"- **Hòa WA ($|\\Delta WA| < 0.01\\text{{ mm}}^2$):** `{ties}` test",
            f"- **{candidate_label} thua:** `{losses}` test",
            f"- **Kết luận xếp hạng BTC:** {tie_note}",
            "",
            "## 3. Phân tích theo nhóm đặc thù hình học",
            "",
            f"| Nhóm testcase | Số test | Util TB ({baseline_label}) | Util TB ({candidate_label}) | Chênh lệch |",
            "| :--- | ---: | ---: | ---: | ---: |",
        ]
    )

    slices = [
        ("Chứa hình tròn (KT-02)", lambda r: r["has_circles"]),
        ("Chứa đa giác lõm", lambda r: r["has_concave"]),
        ("Đa giác phức tạp (>= 100 đỉnh)", lambda r: r["max_vertex_count"] >= 100),
        ("Mảnh dài > W=1500mm (KT-04)", lambda r: r["exceeds_sheet_width"]),
    ]
    for title, pred in slices:
        ids = [tid for tid in common_ids if pred(c_map[tid])]
        if not ids:
            lines.append(f"| {title} | 0 | — | — | — |")
            continue
        b_u = statistics.mean(b_map[tid]["utilization_pct"] for tid in ids)
        c_u = statistics.mean(c_map[tid]["utilization_pct"] for tid in ids)
        lines.append(f"| {title} | {len(ids)} | {b_u:.2f}% | {c_u:.2f}% | {c_u - b_u:+.2f}% |")

    lines.append("")
    return "\n".join(lines)


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Analyze benchmark CSVs: triage TV1/TV2 bugs & build Proposal S1 B3 tables."
    )
    parser.add_argument("--baseline", required=True, help="Path to baseline benchmark.csv")
    parser.add_argument("--candidate", default=None, help="Optional path to candidate (Meta-Block+SA) benchmark.csv")
    parser.add_argument("--baseline-label", default="Baseline BLF", help="Label for baseline solver")
    parser.add_argument("--candidate-label", default="Meta-Block + SA", help="Label for candidate solver")
    parser.add_argument("--out-dir", required=True, help="Directory to write triage & proposal reports")
    parser.add_argument("--low-util-threshold", type=float, default=55.0, help="Low utilization cutoff (%)")

    args = parser.parse_args(argv)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    b_rows = load_benchmark_csv(args.baseline)
    c_rows = load_benchmark_csv(args.candidate) if args.candidate else None

    target_rows = c_rows if c_rows is not None else b_rows
    target_label = args.candidate_label if c_rows is not None else args.baseline_label

    triage = triage_cases(target_rows, low_util_threshold=args.low_util_threshold)
    (out_dir / "triage_report.json").write_text(
        json.dumps(triage, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    (out_dir / "triage_report.md").write_text(
        render_triage_markdown(triage, label=target_label), encoding="utf-8"
    )

    proposal_md = render_proposal_markdown(
        b_rows,
        c_rows,
        baseline_label=args.baseline_label,
        candidate_label=args.candidate_label,
    )
    (out_dir / "proposal_s1_b3.md").write_text(proposal_md, encoding="utf-8")

    print(
        f"Wrote triage_report.md (TV1={triage['tv1_count']}, TV2={triage['tv2_count']}, "
        f"infeasible={triage['expected_infeasible_count']}) and proposal_s1_b3.md to {out_dir}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
