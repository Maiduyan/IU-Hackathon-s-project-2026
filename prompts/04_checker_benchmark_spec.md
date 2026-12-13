# Specification Prompt 04 — Local Checker, Batch Benchmark & Triage (TV3)

> **Mục đích (Mục tiêu 3 & Quy tắc 100% code mới — Điều 9, 10, 32):**
> Tài liệu đặc tả kỹ thuật chuẩn giúp Thành viên 3 tái tạo mới 100% hệ thống kiểm thử an toàn (`tools/checker.py`, `tools/batch_runner.py`, `tools/analyze_results.py`) trong **2 giờ đầu của Vòng Chung kết (26–27/12/2026)** trên repository trống, đảm bảo lưới an toàn tuyệt đối cho TV1/TV2 và mở rộng ngay theo **Đề phát triển thêm** trong 15 phút.

---

## 1. Kiến trúc Module & Hợp đồng Giao tiếp

1. **`tools/geometry_exact.py`** — Lõi hình học độc lập IEEE 754 `double` (Python `float` + `math.fsum`, 0 phụ thuộc ngoài để chạy offline 100%):
   - Diện tích đa giác (Shoelace có cộng bù `fsum`) và hình tròn ($\pi r^2$).
   - **Khớp biến đổi cứng thuận 2D ($\det(R) = +1$):**
     $$A = \sum_i (p_{i,x} q_{i,x} + p_{i,y} q_{i,y}), \quad B = \sum_i (p_{i,x} q_{i,y} - p_{i,y} q_{i,x}), \quad \theta^* = \operatorname{atan2}(B, A)$$
     $$T^* = \bar{Q} - R(\theta^*)\bar{P}, \quad E_{\max} = \max_i \|T^* + R(\theta^*) P_i - Q_i\|_2 \le 10^{-6}\text{ mm}$$
   - Chẩn đoán nguyên nhân sai lệch biến đổi cứng: phân biệt `RIGID_TRANSFORM_MIRRORED` (lật gương), `VERTEX_ORDER_REVERSED`, `VERTEX_ORDER_SHIFTED`, `RIGID_TRANSFORM_SCALED`.
   - **Khoảng cách giải tích không xấp xỉ hình tròn (KT-02):**
     - Tròn–Tròn: $d = \operatorname{hypot}(x_1 - x_2, y_1 - y_2) - (r_1 + r_2)$.
     - Tròn–Đa giác lõm: kiểm tra `point_in_polygon(C, P)` trước; nếu ngoài đa giác thì $d = \min_{e \in \partial P} d_{\text{pt-seg}}(C, e) - r$.
     - Đa giác–Đa giác lõm: kiểm tra cắt cạnh chính xác + kiểm tra lồng nhau (`P1[0] in P2` hoặc `P2[0] in P1`) + khoảng cách đoạn–đoạn cắt tỉa bằng AABB từng cạnh.

2. **`tools/checker.py`** — CLI & Python API (`verify_files`, `verify_solution`):
   - **Luật 0 (Schema & Timeout):** Chỉ chấp nhận duy nhất top-level key `"placements"` (KT-01), từ chối JSON chứa log debug (KT-03), phạt $n=0, WA=L\cdot W$ nếu `runtime_sec > 120.0`, kiểm toán $\ge 9$ chữ số thập phân.
   - **Luật 1 (Đủ bộ `set_id`):** `set_id` nguyên không âm liên tiếp (`0..n-1` hoặc `1..n`), loại `bool`, mỗi `set_id` đủ đúng `quantity` cho từng `piece_id`.
   - **Luật 2 & 3 (Đủ đỉnh đúng thứ tự & Biến đổi cứng):** So khớp đúng `len(vertices)`, sai số Kabsch $\le 10^{-6}\text{ mm}$, hình tròn đúng bán kính $\le 10^{-6}\text{ mm}$.
   - **Luật 4 (Biên tấm vải):** Mọi đỉnh đa giác $\in [0, L] \times [0, W]$; hình tròn thỏa $x_c \in [r, L-r], y_c \in [r, W-r]$ (`boundary_tol = 0.0`).
   - **Luật 5 (Khe cắt $\ge 1.0\text{ mm}$):** Sweep-and-Prune theo trục X (0 false negatives) + tính khoảng cách chính xác từng cặp; xuất tọa độ cặp điểm vi phạm (`point_a`, `point_b`) để TV4 tô đỏ trên SVG Visualizer; cảnh báo vùng nguy hiểm $[1.0, 1.0 + 10^{-5})\text{ mm}$.
   - **Chỉ số chấm điểm:** $n_{\text{effective}}$, $A_{\text{bộ}}$, $WA = L\cdot W - n_{\text{effective}}\cdot A_{\text{bộ}}$, `utilization_pct`, $n_{\max} = \lfloor (L\cdot W) / A_{\text{bộ}} \rfloor$.

3. **`tools/batch_runner.py`** — Benchmark đa tiến trình (`ProcessPoolExecutor`):
   - Chạy `./solver --input {input} --output {output}` qua toàn bộ 1.000 file test với timeout cứng `120.0s`.
   - Ghi `benchmark.csv`, `summary.json`, `failed_or_zero_cases.csv`, `low_utilization_cases.csv` và giữ lại `output.json` + `checker_report.json` cho các case lỗi.

4. **`tools/analyze_results.py`** — Phân loại lỗi & Bảng đối chứng:
   - Tự động phân tuyến lỗi: lỗi hình học/I/O/schema $\to$ **TV1**; lỗi timeout/thiếu bộ/KT-04/tận dụng kém $\to$ **TV2**; bất khả thi vật lý (`has_infeasible_circle` hoặc `n_max == 0`) $\to$ **INFO (Fail-Fast)**.
   - Xuất bảng đối chứng Markdown và đánh giá **Tie-breaker** ($|\Delta \sum WA| < 0.01\text{ mm}^2 \implies$ tổng thời gian chạy nhỏ hơn thắng).

---

## 2. Quy trình Tích hợp Đề phát triển thêm tại Phòng thi (Giờ 0–1, TL-02)

Khi Ban Tổ chức công bố yêu cầu mở rộng ngay trước giờ thi Chung kết:
1. Mở hàm `_check_extensions()` trong `tools/checker.py` (đã có sẵn khung cho `defect_zones` và `allowed_angles_deg`).
2. Thêm trường dữ liệu mới vào `parse_problem_input()` và bổ sung 1 hàm validator độc lập cho mỗi ràng buộc mới (ví dụ: nhiều khổ vải `sheet_id`, vùng cấm, giới hạn xoay canh sợi, thứ tự cắt).
3. Viết ngay 2–3 unit test trong `tests/test_checker.py` (cả case pass và case fail) trước khi TV1 & TV2 bắt đầu code phần mở rộng — biến `checker.py` thành **lưới an toàn TDD** cho cả đội!

---

## 3. Kế hoạch Commit định kỳ mỗi 2 giờ & Khai báo AI (Điều 9, 10, 32)

- **Lịch commit TV3 trong 24 giờ Chung kết:**
  - Giờ 1–2: `chore(env)` + `feat(eval)` (`geometry_exact.py`, `checker.py` — dựng lưới an toàn đầu tiên).
  - Giờ 3–4: `feat(eval)` (tích hợp luật Đề phát triển thêm TL-02 + `tests/test_checker.py`).
  - Giờ 5–6: `feat(benchmark)` (`batch_runner.py` + `analyze_results.py`).
  - Giờ 8–18: Chạy regression benchmark sau mỗi vòng tối ưu của TV1/TV2, commit bổ sung test edge cases mới (`test(tests): add regression case for ...`).
  - Giờ 18–24: Chạy stress-test tổng lực (xác nhận 0 lỗi `n=0`, max runtime $< 110\text{ s}$), chốt số liệu cho Slide (≤ 12 trang) và hoàn thiện biểu mẫu khai báo AI.
- **Khai báo AI trung thực (Tiêu chí 6 — 10 điểm):** Ghi rõ công cụ AI sử dụng, phạm vi (sinh khung mã nguồn theo đặc tả `04_checker_benchmark_spec.md`, viết unit test), và đảm bảo TV3 giải thích thành thạo trước Ban Giám khảo:
  1. Công thức Kabsch 2D ép $\det(R) = +1$ để chống lật gương và tính sai số cứng $\le 10^{-6}\text{ mm}$.
  2. Chứng minh giải tích khoảng cách Hình tròn – Đa giác lõm không xấp xỉ đa giác.
  3. Độ phức tạp Sweep-and-Prune + AABB pruning và lý do đạt 0 false negatives.
