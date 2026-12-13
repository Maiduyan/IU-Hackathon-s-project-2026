# IT Hackathon 2026 fabric nesting

C++17 solver for the supplied training format. The solver writes complete sets
only, checks the 1 mm clearance using Euclidean polygon/circle geometry, and
atomically writes a `placements`-only JSON file. No network access is needed.

Build from the repository root with CMake 3.20+ and a C++17 compiler:

```sh
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release && cmake --build build --config Release
```

Run:

```sh
./build/solver --input tests/btc/set_000000.json --output output.json --time-budget 40
```

`--verify-only output.json` checks an existing output. `--seed` defaults to the
fixed value `20261226`. Progress and scoring statistics go to stderr.

On Windows, use `build/solver.exe` with MinGW or `build/Release/solver.exe`
with a multi-configuration generator. To check and benchmark outputs:

```sh
python tools/checker.py tests/btc/set_000000.json output.json
python tools/batch_runner.py --solver build/solver.exe --limit 30 --sample --time-budget 10 --workers 4
```

The current constructive search uses exact clearance tests and several order and
axis strategies. It also tries a bounded cylindrical cluster search. It does
**not** yet implement continuous contact search or simulated annealing proposed in
the project report. See `docs/02_solver_spec.md` for algorithm details.

Hướng dẫn chạy `main`, định dạng JSON và các lệnh kiểm thử nằm trong
[`docs/HUONG_DAN_TEST.md`](docs/HUONG_DAN_TEST.md).

Bộ train BTC nằm trong `tests/btc/`. Kết quả chạy 1.000 file và một output
JSON mẫu nằm trong [`docs/BTC_TEST_RESULTS.md`](docs/BTC_TEST_RESULTS.md).
