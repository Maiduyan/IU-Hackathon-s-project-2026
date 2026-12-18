"""app.py — TV4: FastAPI Backend cho Fabric Nesting Visualizer (Phase 2).

Hỗ trợ:
  - GET  /api/health       : trạng thái solver binary & checker.
  - GET  /api/mocks        : danh sách bộ dữ liệu mẫu trong web/mock/.
  - POST /api/run          : chạy ./solver (hoặc Mock Fallback khi chưa có binary).
  - POST /api/inspect      : Inspect Mode upload trực tiếp cặp input.json + output.json.
  - POST /api/inspect-json : Inspect Mode nhận payload JSON trực tiếp từ UI.
  - POST /api/export       : xuất file output.json sạch chuẩn BTC (tọa độ >= 9 chữ số thập phân).
"""

from __future__ import annotations

import json
import math
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

from fastapi import Body, FastAPI, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

try:
    from web.backend.dxf_exporter import build_dxf
    from web.backend.schema_adapter import (
        compute_piece_area,
        format_clean_output,
        normalize_input,
        normalize_output,
        parse_error_log,
    )
except ImportError:  # pragma: no cover - khi chạy trực tiếp từ web/backend/
    from dxf_exporter import build_dxf  # type: ignore
    from schema_adapter import (  # type: ignore
        compute_piece_area,
        format_clean_output,
        normalize_input,
        normalize_output,
        parse_error_log,
    )

ROOT = Path(__file__).resolve().parents[2]
FRONTEND = ROOT / "web" / "frontend"
MOCK_DIR = ROOT / "web" / "mock"
CHECKER = ROOT / "tools" / "checker.py"
RUN_TIMEOUT = 110  # giây, khớp cắt cứng của thể lệ
DEFAULT_SOLVER_NAME = "solver.exe" if os.name == "nt" else "solver"

_CLEARANCE_IDX_RE = re.compile(r"clearance\s+at\s+(\d+)\s*,\s*(\d+)", re.IGNORECASE)

app = FastAPI(title="it-hackathon-2026 demo", version="2.0.0")


@app.middleware("http")
async def disable_static_cache(request: Any, call_next: Any) -> Any:
    """Ngăn trình duyệt cache lệch bản HTML/JS/CSS khi reload trang."""
    response = await call_next(request)
    path = request.url.path
    if path == "/" or path.startswith("/static/"):
        response.headers["Cache-Control"] = "no-store"
    return response


def resolve_solver_path() -> Path:
    """Đọc SOLVER_BIN từ env (hook mở rộng), mặc định build/solver(.exe)."""
    env_bin = os.environ.get("SOLVER_BIN", "").strip()
    if env_bin:
        return Path(env_bin)
    return ROOT / "build" / DEFAULT_SOLVER_NAME


def _checker_uses_named_flags(checker_path: Path) -> bool:
    """Nhận diện checker.py dùng --input/--output hay positional args [input, output]."""
    try:
        src = checker_path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return False
    return "--input" in src and "--output" in src


# ---------------------------------------------------------------------------
# Pure-Python geometry helpers (fallback validator khi checker.py chưa hỗ trợ
# schema BTC hoặc thiếu shapely trong môi trường độc lập Phase 2)
# ---------------------------------------------------------------------------


def _dist_point_to_segment(
    px: float, py: float, ax: float, ay: float, bx: float, by: float
) -> float:
    dx, dy = bx - ax, by - ay
    len_sq = dx * dx + dy * dy
    if len_sq <= 1e-18:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / len_sq))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def _orient(ax: float, ay: float, bx: float, by: float, cx: float, cy: float) -> float:
    return (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)


def _on_segment(ax: float, ay: float, bx: float, by: float, px: float, py: float) -> bool:
    eps = 1e-12
    return (
        min(ax, bx) - eps <= px <= max(ax, bx) + eps
        and min(ay, by) - eps <= py <= max(ay, by) + eps
    )


def _segments_intersect(
    ax: float, ay: float, bx: float, by: float,
    cx: float, cy: float, dx: float, dy: float,
) -> bool:
    o1 = _orient(ax, ay, bx, by, cx, cy)
    o2 = _orient(ax, ay, bx, by, dx, dy)
    o3 = _orient(cx, cy, dx, dy, ax, ay)
    o4 = _orient(cx, cy, dx, dy, bx, by)
    eps = 1e-12
    if (o1 > eps and o2 < -eps or o1 < -eps and o2 > eps) and (
        o3 > eps and o4 < -eps or o3 < -eps and o4 > eps
    ):
        return True
    if abs(o1) <= eps and _on_segment(ax, ay, bx, by, cx, cy):
        return True
    if abs(o2) <= eps and _on_segment(ax, ay, bx, by, dx, dy):
        return True
    if abs(o3) <= eps and _on_segment(cx, cy, dx, dy, ax, ay):
        return True
    if abs(o4) <= eps and _on_segment(cx, cy, dx, dy, bx, by):
        return True
    return False


def _segment_distance(
    ax: float, ay: float, bx: float, by: float,
    cx: float, cy: float, dx: float, dy: float,
) -> float:
    if _segments_intersect(ax, ay, bx, by, cx, cy, dx, dy):
        return 0.0
    return min(
        _dist_point_to_segment(ax, ay, cx, cy, dx, dy),
        _dist_point_to_segment(bx, by, cx, cy, dx, dy),
        _dist_point_to_segment(cx, cy, ax, ay, bx, by),
        _dist_point_to_segment(dx, dy, ax, ay, bx, by),
    )


def _point_in_polygon(px: float, py: float, poly: list[list[float]]) -> bool:
    inside = False
    n = len(poly)
    if n < 3:
        return False
    j = n - 1
    for i in range(n):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if ((yi > py) != (yj > py)) and (
            px < (xj - xi) * (py - yi) / (yj - yi + 1e-30) + xi
        ):
            inside = not inside
        j = i
    return inside


def _item_bbox(item: dict[str, Any]) -> tuple[float, float, float, float]:
    if item.get("shape") == "circle":
        cx, cy = item.get("center") or [0.0, 0.0]
        r = float(item.get("radius") or 0.0)
        return (cx - r, cy - r, cx + r, cy + r)
    pts = item.get("polygon") or []
    if not pts:
        return (0.0, 0.0, 0.0, 0.0)
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return (min(xs), min(ys), max(xs), max(ys))


def _item_distance(a: dict[str, Any], b: dict[str, Any]) -> float:
    sa, sb = a.get("shape"), b.get("shape")
    if sa == "circle" and sb == "circle":
        ax, ay = a.get("center") or [0.0, 0.0]
        bx, by = b.get("center") or [0.0, 0.0]
        ra, rb = float(a.get("radius") or 0.0), float(b.get("radius") or 0.0)
        return math.hypot(ax - bx, ay - by) - ra - rb

    if sa == "circle" and sb == "polygon":
        return _item_distance(b, a)

    if sa == "polygon" and sb == "circle":
        poly = a.get("polygon") or []
        cx, cy = b.get("center") or [0.0, 0.0]
        r = float(b.get("radius") or 0.0)
        if not poly:
            return float("inf")
        if _point_in_polygon(cx, cy, poly):
            return -r
        best = float("inf")
        n = len(poly)
        for i in range(n):
            x1, y1 = poly[i]
            x2, y2 = poly[(i + 1) % n]
            best = min(best, _dist_point_to_segment(cx, cy, x1, y1, x2, y2))
        return best - r

    poly_a = a.get("polygon") or []
    poly_b = b.get("polygon") or []
    if not poly_a or not poly_b:
        return float("inf")
    if _point_in_polygon(poly_a[0][0], poly_a[0][1], poly_b) or _point_in_polygon(
        poly_b[0][0], poly_b[0][1], poly_a
    ):
        return 0.0

    best = float("inf")
    na, nb = len(poly_a), len(poly_b)
    for i in range(na):
        ax1, ay1 = poly_a[i]
        ax2, ay2 = poly_a[(i + 1) % na]
        for j in range(nb):
            bx1, by1 = poly_b[j]
            bx2, by2 = poly_b[(j + 1) % nb]
            d = _segment_distance(ax1, ay1, ax2, ay2, bx1, by1, bx2, by2)
            if d == 0.0:
                return 0.0
            if d < best:
                best = d
    return best


def _builtin_validate(
    norm_in: dict[str, Any],
    norm_out: dict[str, Any],
    tolerance: float = 1e-7,
) -> tuple[str, str, list[dict[str, Any]]]:
    """Bộ kiểm tra hình học thuần Python tương thích cả BTC & Legacy schema."""
    sheet = norm_in["sheet"]
    width = float(sheet["width"])
    height = float(sheet["height"])
    spacing = float(sheet.get("spacing", 1.0))
    placements = norm_out.get("placements", [])

    errors: list[dict[str, Any]] = []
    log_lines: list[str] = []

    if not placements:
        return "WA", "WA:\n  - Chưa có mảnh nào trong placements.", []

    # 1. Kiểm tra biên tấm vải & cấm lật (mirror)
    bboxes: list[tuple[float, float, float, float]] = []
    for p in placements:
        if p.get("mirrored"):
            reason = "vi phạm phép biến đổi cứng: không được lật (mirror)"
            errors.append({"id": p["id"], "reason": reason})
            log_lines.append(f"  - {p['id']}: {reason}")
        minx, miny, maxx, maxy = _item_bbox(p)
        bboxes.append((minx, miny, maxx, maxy))
        if (
            minx < -tolerance
            or miny < -tolerance
            or maxx > width + tolerance
            or maxy > height + tolerance
        ):
            reason = f"vượt biên tấm ({width:g} × {height:g} mm)"
            errors.append({"id": p["id"], "reason": reason})
            log_lines.append(f"  - {p['id']}: {reason}")

    # 2. Kiểm tra khoảng cách an toàn >= spacing (lọc nhanh theo bbox)
    n_items = len(placements)
    for i in range(n_items):
        ax0, ay0, ax1, ay1 = bboxes[i]
        for j in range(i + 1, n_items):
            bx0, by0, bx1, by1 = bboxes[j]
            if (
                ax1 + spacing < bx0 - tolerance
                or bx1 + spacing < ax0 - tolerance
                or ay1 + spacing < by0 - tolerance
                or by1 + spacing < ay0 - tolerance
            ):
                continue
            gap = _item_distance(placements[i], placements[j])
            if gap + tolerance < spacing:
                id_a, id_b = placements[i]["id"], placements[j]["id"]
                reason = f"khoảng cách {max(0.0, gap):.6f} mm < {spacing:g} mm"
                pair = [id_a, id_b]
                errors.append({"id": id_a, "reason": reason, "pair": pair})
                errors.append({"id": id_b, "reason": reason, "pair": pair})
                log_lines.append(f"  - {id_a} & {id_b}: {reason}")

    # 3. Kiểm tra đủ bộ đồng bộ (hỗ trợ cả BTC template schema lẫn Legacy multi-set input)
    pieces_in = norm_in.get("pieces", [])
    input_set_ids = {p.get("set_id", "default") for p in pieces_in}
    is_template_schema = len(input_set_ids) <= 1

    if pieces_in:
        counts_by_set: dict[Any, dict[str, int]] = {}
        for p in placements:
            sid = p.get("set_id", 1)
            pid = str(p.get("piece_id", p.get("id", "")))
            counts_by_set.setdefault(sid, {})
            counts_by_set[sid][pid] = counts_by_set[sid].get(pid, 0) + 1

        if is_template_schema:
            expected_qty: dict[str, int] = {}
            for piece in pieces_in:
                pid = str(piece.get("piece_id", piece.get("id", "")))
                expected_qty[pid] = expected_qty.get(pid, 0) + int(piece.get("quantity", 1))

            for sid, counts in sorted(counts_by_set.items(), key=lambda kv: str(kv[0])):
                for pid, req in expected_qty.items():
                    got = counts.get(pid, 0)
                    if got != req:
                        msg = f"set {sid} thiếu/dư mảnh {pid} ({got}/{req})"
                        log_lines.append(f"  - {msg}")
                        matching = [
                            p["id"] for p in placements
                            if p.get("set_id", 1) == sid and str(p.get("piece_id", p["id"])) == pid
                        ]
                        target_id = matching[0] if matching else f"{sid}:{pid}"
                        errors.append({"id": target_id, "reason": msg})
        else:
            expected_by_set: dict[Any, dict[str, int]] = {}
            for piece in pieces_in:
                sid = piece.get("set_id", "default")
                pid = str(piece.get("piece_id", piece.get("id", "")))
                expected_by_set.setdefault(sid, {})
                expected_by_set[sid][pid] = expected_by_set[sid].get(pid, 0) + int(piece.get("quantity", 1))

            for sid, req_map in sorted(expected_by_set.items(), key=lambda kv: str(kv[0])):
                got_map = counts_by_set.get(sid, {})
                for pid, req in req_map.items():
                    got = got_map.get(pid, 0)
                    if got != req:
                        msg = f"set {sid} thiếu/dư mảnh {pid} ({got}/{req})"
                        log_lines.append(f"  - {msg}")
                        errors.append({"id": pid, "reason": msg})

    if not log_lines:
        return "OK", f"PASS — {n_items} mảnh hợp lệ (built-in validator)", []

    return "WA", "WA:\n" + "\n".join(log_lines), errors


# ---------------------------------------------------------------------------
# Metrics, Checker Runner & Mock Matcher
# ---------------------------------------------------------------------------


def compute_metrics(norm_in: dict[str, Any], norm_out: dict[str, Any]) -> dict[str, Any]:
    """Tính các chỉ số n (số bộ hoàn chỉnh), số mảnh, diện tích và hiệu suất vải."""
    sheet = norm_in["sheet"]
    width = float(sheet["width"])
    height = float(sheet["height"])
    sheet_area = max(1e-9, width * height)

    placements = norm_out.get("placements", [])
    used_area = sum(compute_piece_area(p) for p in placements)
    utilization_ratio = used_area / sheet_area
    utilization_pct = utilization_ratio * 100.0

    pieces_in = norm_in.get("pieces", [])
    input_set_ids = {p.get("set_id", "default") for p in pieces_in}
    is_template_schema = len(input_set_ids) <= 1

    complete_sets = 0
    expected_per_set = 0
    if pieces_in and placements:
        counts_by_set: dict[Any, dict[str, int]] = {}
        for p in placements:
            sid = p.get("set_id", 1)
            pid = str(p.get("piece_id", p.get("id", "")))
            counts_by_set.setdefault(sid, {})
            counts_by_set[sid][pid] = counts_by_set[sid].get(pid, 0) + 1

        if is_template_schema:
            expected_qty: dict[str, int] = {}
            for piece in pieces_in:
                pid = str(piece.get("piece_id", piece.get("id", "")))
                expected_qty[pid] = expected_qty.get(pid, 0) + int(piece.get("quantity", 1))
            expected_per_set = sum(expected_qty.values())
            for counts in counts_by_set.values():
                if all(counts.get(pid, 0) >= req for pid, req in expected_qty.items()):
                    complete_sets += 1
        else:
            expected_by_set: dict[Any, dict[str, int]] = {}
            for piece in pieces_in:
                sid = piece.get("set_id", "default")
                pid = str(piece.get("piece_id", piece.get("id", "")))
                expected_by_set.setdefault(sid, {})
                expected_by_set[sid][pid] = expected_by_set[sid].get(pid, 0) + int(piece.get("quantity", 1))
            expected_per_set = sum(int(p.get("quantity", 1)) for p in pieces_in)
            for sid, req_map in expected_by_set.items():
                got_map = counts_by_set.get(sid, {})
                if all(got_map.get(pid, 0) >= req for pid, req in req_map.items()):
                    complete_sets += 1

    return {
        "n": complete_sets,
        "placed_count": len(placements),
        "expected_per_set": expected_per_set,
        "used_area": round(used_area, 4),
        "sheet_area": round(sheet_area, 4),
        "utilization_ratio": round(utilization_ratio, 6),
        "utilization_pct": round(utilization_pct, 2),
        "sheet_width": width,
        "sheet_height": height,
    }


def _parse_checker_errors(
    check_log: str,
    norm_out: dict[str, Any],
) -> list[dict[str, Any]]:
    placements = norm_out.get("placements", [])
    known_ids = {p["id"] for p in placements}
    errors = parse_error_log(check_log, known_ids)

    # Hỗ trợ thêm định dạng `clearance at j,i` của checker bản origin/N3
    for match in _CLEARANCE_IDX_RE.finditer(check_log or ""):
        idx_a, idx_b = int(match.group(1)), int(match.group(2))
        if 0 <= idx_a < len(placements) and 0 <= idx_b < len(placements):
            id_a, id_b = placements[idx_a]["id"], placements[idx_b]["id"]
            pair = [id_a, id_b]
            reason = f"vi phạm khoảng cách an toàn ({match.group(0)})"
            errors.append({"id": id_a, "reason": reason, "pair": pair})
            errors.append({"id": id_b, "reason": reason, "pair": pair})

    return errors


def run_checker_with_fallback(
    input_path: Path,
    output_path: Path,
    norm_in: dict[str, Any],
    norm_out: dict[str, Any],
) -> tuple[str, str, list[dict[str, Any]], str]:
    """Chạy tools/checker.py (hỗ trợ cả positional lẫn --input/--output), fallback khi không tương thích."""
    if CHECKER.is_file():
        if _checker_uses_named_flags(CHECKER):
            cmd = [sys.executable, str(CHECKER), "--input", str(input_path), "--output", str(output_path)]
        else:
            cmd = [sys.executable, str(CHECKER), str(input_path), str(output_path)]

        try:
            sub_env = {**os.environ, "PYTHONUTF8": "1"}
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                env=sub_env,
                timeout=30,
            )
            combined_log = "\n".join(
                part for part in (proc.stdout.strip(), proc.stderr.strip()) if part
            ).strip()
            lower_log = combined_log.lower()

            # Nếu checker gặp lỗi môi trường (thiếu shapely/import) hoặc lệch schema (KeyError) -> fallback
            env_or_schema_failure = (
                proc.returncode != 0
                and any(
                    marker in lower_log
                    for marker in (
                        "shapely",
                        "requirements.txt",
                        "modulenotfounderror",
                        "importerror",
                        "keyerror:",
                        "traceback",
                    )
                )
                and "valueerror:" not in lower_log
            )
            if not env_or_schema_failure:
                status = "OK" if proc.returncode == 0 else "WA"
                errors = [] if status == "OK" else _parse_checker_errors(combined_log, norm_out)
                return status, combined_log or ("PASS" if status == "OK" else "WA"), errors, "checker.py"
        except (OSError, subprocess.TimeoutExpired):
            pass

    status, log_text, errors = _builtin_validate(norm_in, norm_out)
    return status, log_text, errors, "builtin_fallback"


def _list_mock_cases() -> list[dict[str, Any]]:
    if not MOCK_DIR.is_dir():
        return []
    cases: list[dict[str, Any]] = []
    for in_file in sorted(MOCK_DIR.glob("*_input.json")):
        case_id = in_file.name.removesuffix("_input.json")
        out_file = MOCK_DIR / f"{case_id}_output.json"
        if out_file.is_file():
            cases.append(
                {
                    "id": case_id,
                    "input_file": in_file.name,
                    "output_file": out_file.name,
                }
            )
    return cases


def _select_mock_output(problem: dict[str, Any], filename: str = "") -> tuple[dict[str, Any], str]:
    """Tìm bộ mock output phù hợp nhất trong web/mock/ cho Mock Fallback."""
    norm_target = normalize_input(problem)
    target_pids = {str(p.get("piece_id", p["id"])) for p in norm_target.get("pieces", [])}
    target_w = norm_target["sheet"]["width"]
    target_h = norm_target["sheet"]["height"]
    fname_lower = (filename or "").lower()

    best_match: tuple[int, Path, str] | None = None
    for case in _list_mock_cases():
        cid = case["id"]
        in_path = MOCK_DIR / case["input_file"]
        out_path = MOCK_DIR / case["output_file"]
        try:
            mock_in = json.loads(in_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue

        norm_mock = normalize_input(mock_in)
        mock_pids = {str(p.get("piece_id", p["id"])) for p in norm_mock.get("pieces", [])}

        score = 0
        if cid.lower() in fname_lower:
            score += 50
        if target_pids and target_pids == mock_pids:
            score += 100
        elif target_pids and target_pids.issubset(mock_pids):
            score += 40
        if (
            abs(norm_mock["sheet"]["width"] - target_w) < 1e-6
            and abs(norm_mock["sheet"]["height"] - target_h) < 1e-6
        ):
            score += 20

        if score > 0 and (best_match is None or score > best_match[0]):
            best_match = (score, out_path, cid)

    if best_match is not None:
        _, out_path, cid = best_match
        return json.loads(out_path.read_text(encoding="utf-8")), cid

    return {"placements": []}, "none"


def _evaluate_pair(
    problem: dict[str, Any],
    solution: dict[str, Any],
    mode: str,
    started_at: float,
    extra_log_prefix: str = "",
) -> dict[str, Any]:
    norm_in = normalize_input(problem)
    norm_out = normalize_output(solution, norm_in)

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        input_path = tmp_path / "input.json"
        output_path = tmp_path / "output.json"
        input_path.write_text(json.dumps(problem, ensure_ascii=False), encoding="utf-8")
        output_path.write_text(json.dumps(solution, ensure_ascii=False), encoding="utf-8")

        check_status, check_log, errors, checker_source = run_checker_with_fallback(
            input_path, output_path, norm_in, norm_out
        )

    runtime_s = round(time.perf_counter() - started_at, 4)
    metrics = compute_metrics(norm_in, norm_out)
    full_log = f"{extra_log_prefix}\n{check_log}".strip() if extra_log_prefix else check_log

    return {
        "mode": mode,
        "solver_available": resolve_solver_path().is_file(),
        "checker_source": checker_source,
        "input": problem,
        "output": solution,
        "metrics": metrics,
        "check_status": check_status,
        "check_log": full_log,
        "errors": errors,
        "runtime_s": runtime_s,
    }


async def _read_json_upload(upload: UploadFile, label: str) -> dict[str, Any]:
    raw_bytes = await upload.read()
    try:
        parsed = json.loads(raw_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise HTTPException(400, f"Tệp {label} không phải JSON hợp lệ: {exc}") from exc
    if not isinstance(parsed, dict):
        raise HTTPException(400, f"Tệp {label} phải là JSON object ở cấp gốc.")
    return parsed


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------


@app.get("/")
def index() -> FileResponse:
    return FileResponse(FRONTEND / "index.html")


@app.get("/api/health")
def health() -> JSONResponse:
    solver_path = resolve_solver_path()
    solver_ready = solver_path.is_file()
    return JSONResponse(
        {
            "status": "ok",
            "solver_path": str(solver_path),
            "solver_available": solver_ready,
            "checker_path": str(CHECKER),
            "checker_available": CHECKER.is_file(),
            "default_mode": "solver" if solver_ready else "mock",
        }
    )


@app.get("/api/mocks")
def list_mocks() -> JSONResponse:
    return JSONResponse({"mocks": _list_mock_cases()})


def _build_solver_input(problem: dict[str, Any]) -> dict[str, Any]:
    """Chuẩn hóa mọi input (BTC hoặc Legacy) sang đúng JSON BTC cho ./solver (id bắt buộc là string)."""
    norm_in = normalize_input(problem)
    sheet = norm_in["sheet"]
    pieces_out: list[dict[str, Any]] = []
    for idx, p in enumerate(norm_in.get("pieces", [])):
        entry: dict[str, Any] = {
            "id": str(p.get("id", f"piece{idx + 1}")),
            "quantity": max(1, int(p.get("quantity", 1))),
        }
        if p.get("shape") == "circle":
            entry["radius"] = float(p.get("radius") or 0.0)
        else:
            entry["vertices"] = [
                [float(pt[0]), float(pt[1])] for pt in (p.get("polygon") or [])
            ]
        pieces_out.append(entry)
    return {
        "L": float(sheet["width"]),
        "W": float(sheet["height"]),
        "pieces": pieces_out,
    }


def _resolve_solver_time_budget() -> str | None:
    """Ngân sách chạy solver cho Web Demo (mặc định 3s, đặt SOLVER_TIME_BUDGET=0 để dùng mặc định C++)."""
    raw = os.environ.get("SOLVER_TIME_BUDGET", "3").strip()
    if not raw:
        return None
    try:
        val = float(raw)
    except ValueError:
        return "3"
    return None if val <= 0 else str(val)


@app.post("/api/run")
async def run_solver(
    input_file: UploadFile = File(...),
    mode: str = Query(default="auto", pattern="^(auto|solver|mock)$"),
) -> JSONResponse:
    started_at = time.perf_counter()
    problem = await _read_json_upload(input_file, "input_file")
    solver_path = resolve_solver_path()
    use_real_solver = (mode == "solver") or (mode == "auto" and solver_path.is_file())

    if mode == "solver" and not solver_path.is_file():
        raise HTTPException(
            503,
            f"Không tìm thấy binary solver tại {solver_path}. Chuyển sang chế độ auto/mock hoặc thiết lập SOLVER_BIN.",
        )

    if use_real_solver:
        solver_input = _build_solver_input(problem)
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            input_path = tmp_path / "input.json"
            output_path = tmp_path / "output.json"
            input_path.write_text(json.dumps(solver_input, ensure_ascii=False), encoding="utf-8")

            cmd = [str(solver_path), "--input", str(input_path), "--output", str(output_path)]
            time_budget = _resolve_solver_time_budget()
            if time_budget is not None:
                cmd.extend(["--time-budget", time_budget])

            try:
                proc = subprocess.run(
                    cmd,
                    capture_output=True,
                    text=True,
                    timeout=RUN_TIMEOUT,
                )
            except subprocess.TimeoutExpired as exc:
                raise HTTPException(504, f"Solver vượt quá giới hạn {RUN_TIMEOUT}s") from exc

            if proc.returncode != 0:
                raise HTTPException(500, proc.stderr.strip() or proc.stdout.strip() or "Solver thoát với mã lỗi")

            if not output_path.is_file():
                raise HTTPException(500, "Solver hoàn tất nhưng không tạo file output.json")

            try:
                solution = json.loads(output_path.read_text(encoding="utf-8"))
            except json.JSONDecodeError as exc:
                raise HTTPException(500, f"Output từ solver không phải JSON hợp lệ: {exc}") from exc

        payload = _evaluate_pair(solver_input, solution, mode="solver", started_at=started_at)
        return JSONResponse(payload)

    # Mock Fallback: không trả 500 khi chưa có binary ./solver
    mock_output, matched_id = _select_mock_output(problem, input_file.filename or "")
    prefix = (
        f"[Mock Fallback] Chưa có binary solver ({solver_path.name}); nạp kết quả giả lập khớp '{matched_id}'."
        if matched_id != "none"
        else f"[Mock Fallback] Chưa có binary solver ({solver_path.name}) và không có mock khớp trực tiếp."
    )
    payload = _evaluate_pair(
        problem,
        mock_output,
        mode="mock",
        started_at=started_at,
        extra_log_prefix=prefix,
    )
    payload["mock_case"] = matched_id
    return JSONResponse(payload)


@app.post("/api/inspect")
async def inspect_files(
    input_file: UploadFile = File(...),
    output_file: UploadFile = File(...),
) -> JSONResponse:
    """Inspect Mode: upload trực tiếp cặp input.json + output.json để soi hình & lỗi."""
    started_at = time.perf_counter()
    problem = await _read_json_upload(input_file, "input_file")
    solution = await _read_json_upload(output_file, "output_file")
    payload = _evaluate_pair(problem, solution, mode="inspect", started_at=started_at)
    return JSONResponse(payload)


@app.post("/api/inspect-json")
async def inspect_json(payload_body: dict[str, Any] = Body(...)) -> JSONResponse:
    """Inspect Mode nhận JSON trực tiếp từ Frontend editor."""
    started_at = time.perf_counter()
    problem = payload_body.get("input")
    solution = payload_body.get("output")
    if not isinstance(problem, dict) or not isinstance(solution, dict):
        raise HTTPException(400, "Payload phải chứa hai object 'input' và 'output'.")
    payload = _evaluate_pair(problem, solution, mode="inspect", started_at=started_at)
    return JSONResponse(payload)


@app.post("/api/export")
async def export_clean_output(payload_body: dict[str, Any] = Body(...)) -> Response:
    """Xuất file output.json sạch (chỉ gồm placements, tọa độ >= 9 chữ số thập phân)."""
    raw_input = payload_body.get("input")
    raw_output = payload_body.get("output")
    if not isinstance(raw_output, dict):
        raise HTTPException(400, "Payload phải chứa object 'output'.")

    precision = max(9, int(payload_body.get("precision", 9)))
    schema_mode = str(payload_body.get("schema_mode", "btc")).strip().lower()
    if schema_mode not in ("btc", "legacy"):
        schema_mode = "btc"

    norm_in = normalize_input(raw_input) if isinstance(raw_input, dict) else None
    norm_out = normalize_output(raw_output, norm_in)
    clean_text = format_clean_output(norm_out, precision=precision, schema_mode=schema_mode)

    return Response(
        content=clean_text,
        media_type="application/json; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="output.json"'},
    )


@app.post("/api/export-dxf")
async def export_cad_dxf(payload_body: dict[str, Any] = Body(...)) -> Response:
    """Xuất bản vẽ CAD (.dxf) từ danh sách placements & vùng vải lỗi (mm, gốc dưới-trái)."""
    raw_input = payload_body.get("input")
    raw_output = payload_body.get("output")
    if not isinstance(raw_output, dict):
        raise HTTPException(400, "Payload phải chứa object 'output'.")

    norm_in = normalize_input(raw_input if isinstance(raw_input, dict) else {})
    norm_out = normalize_output(raw_output, norm_in)
    defects = payload_body.get("defects")
    dxf_text = build_dxf(norm_in, norm_out, defects=defects if isinstance(defects, list) else None)

    return Response(
        content=dxf_text,
        media_type="application/dxf; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="nesting_layout.dxf"'},
    )


app.mount("/static", StaticFiles(directory=FRONTEND), name="static")
