"""app.py — TV4: FastAPI gọi subprocess ./solver và checker.py."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from fastapi import FastAPI, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

ROOT = Path(__file__).resolve().parents[2]
FRONTEND = ROOT / "web" / "frontend"
SOLVER = Path(os.environ.get("SOLVER_BIN", ROOT / "build" / ("solver.exe" if os.name == "nt" else "solver")))
CHECKER = ROOT / "tools" / "checker.py"
RUN_TIMEOUT = 110  # giây, khớp cắt cứng của thể lệ

app = FastAPI(title="it-hackathon-2026 demo")


@app.get("/")
def index() -> FileResponse:
    return FileResponse(FRONTEND / "index.html")


@app.post("/api/run")
async def run(input_file: UploadFile) -> JSONResponse:
    problem = json.loads(await input_file.read())

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        input_path = tmp_path / "input.json"
        output_path = tmp_path / "output.json"
        input_path.write_text(json.dumps(problem), encoding="utf-8")

        try:
            proc = subprocess.run(
                [str(SOLVER), "--input", str(input_path), "--output", str(output_path)],
                capture_output=True,
                text=True,
                timeout=RUN_TIMEOUT,
            )
        except FileNotFoundError:
            raise HTTPException(500, f"Không tìm thấy solver: {SOLVER}")
        except subprocess.TimeoutExpired:
            raise HTTPException(504, "Solver vượt quá thời gian cho phép")

        if proc.returncode != 0:
            raise HTTPException(500, proc.stderr.strip() or "solver lỗi")

        check = subprocess.run(
            [sys.executable, str(CHECKER), str(input_path), str(output_path)],
            capture_output=True,
            text=True,
        )

        return JSONResponse(
            {
                "input": problem,
                "output": json.loads(output_path.read_text(encoding="utf-8")),
                "check_status": "OK" if check.returncode == 0 else "WA",
                "check_log": (check.stdout or check.stderr).strip(),
                "runtime_s": None,
            }
        )


app.mount("/static", StaticFiles(directory=FRONTEND), name="static")
