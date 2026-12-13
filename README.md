# it-hackathon-2026

Hướng dẫn build & câu lệnh chạy CLI chuẩn (Bắt buộc theo Thể lệ).

## Cấu trúc dự án

```
it-hackathon-2026/
├── README.md
├── CMakeLists.txt
├── .gitignore
├── engine/              # KHU VỰC LÕI C++ — TV1 & TV2
│   ├── include/
│   │   ├── types.h      # Cấu trúc dữ liệu chung: Point, PieceSpec
│   │   ├── io_json.h    # TV1: Đọc input.json & ghi output.json
│   │   ├── geometry.h   # TV1: Hợp đồng hàm hình học
│   │   └── solver.h     # TV2: Hợp đồng hàm thuật toán xếp hình
│   └── src/
│       ├── main.cpp     # Điểm vào CLI: ./solver --input <in> --output <out>
│       ├── io_json.cpp  # TV1: Parse JSON, kiểm tra Fail-Fast (< 1ms)
│       ├── geometry.cpp # TV1: Biến đổi cứng, Clipper2 offset (+0.5mm)
│       ├── blf.cpp      # TV2: Thuật toán Bottom-Left Fill cơ bản
│       ├── metablock.cpp# TV2: Đóng gói cụm 1-2 bộ lồng ngược & nhân bản dọc
│       └── optimizer.cpp# TV2: Simulated Annealing + Early Stopping (cắt cứng 110s)
├── tools/               # KHU VỰC KIỂM THỬ & BENCHMARK — TV3
│   ├── checker.py       # Local Checker chuẩn 100% quy tắc đề thi (IEEE 754 double)
│   ├── batch_runner.py  # Chạy đa luồng 1.000 file test, xuất báo cáo CSV
│   └── requirements.txt # shapely, numpy, tqdm
├── web/                 # KHU VỰC GIAO DIỆN DEMO & VISUALIZER — TV4
│   ├── backend/app.py   # FastAPI gọi subprocess ./solver và checker.py
│   └── frontend/
│       ├── index.html   # Giao diện nạp JSON, nút chạy, bảng chỉ số n / WA / Runtime
│       └── visualizer.js# Vẽ SVG 6000x1500, tô đỏ lỗi
└── prompts/             # KHO ĐÚC KẾT CHO VÒNG CHUNG KẾT — cả 4 TV
    ├── 01_geometry_spec.md
    ├── 02_solver_spec.md
    └── 03_extension_hooks.md
```

## Build

Yêu cầu: CMake >= 3.20, trình biên dịch hỗ trợ C++17.

```bash
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --config Release
```

`CMakeLists.txt` tự động kéo `nlohmann_json` và `Clipper2` qua `FetchContent`,
nên lần cấu hình đầu tiên cần có mạng.

## Chạy CLI

```bash
./build/solver --input input.json --output output.json
```

- `--input`  : đường dẫn file JSON đầu vào
- `--output` : đường dẫn file JSON kết quả

Trên Windows (MSVC) file thực thi nằm ở `build/Release/solver.exe`.

## Chạy checker cục bộ

```bash
pip install -r tools/requirements.txt
python tools/checker.py --input input.json --output output.json
```

## Thư mục bị bỏ qua

`build/`, `dataset/`, `results/` không được commit (xem `.gitignore`).
