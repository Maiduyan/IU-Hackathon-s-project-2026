# Hướng dẫn Chạy Benchmark 1.000 Testcase & Xuất Bảng Số liệu Proposal Mẫu S1 (Mục B3)

Tài liệu này hướng dẫn quy trình chuẩn của **Thành viên 3** để kiểm chứng lõi C++ của TV1 & TV2 trên toàn bộ **1.000 file dữ liệu mẫu** (`set_000000.json` $\to$ `set_000999.json`), phân loại bug và xuất bảng số liệu đối chứng điền trực tiếp vào **Proposal Mẫu S1 (trước 23:59 ngày 20/12/2026)**.

---

## 1. Quy trình 3 lệnh chuẩn trên bộ 1.000 file mẫu BTC

Đặt thư mục dữ liệu BTC vào `dataset/official_1000/` (đã nằm trong `.gitignore`, không bao giờ push lên GitHub).

```bash
# Bước 1: Benchmark thuật toán Baseline (Bottom-Left Fill)
python3 tools/batch_runner.py \
  --dataset-dir dataset/official_1000 \
  --solver-cmd "./build/solver --algo blf --input {input} --output {output}" \
  --out-dir results/official_blf \
  --label "Baseline BLF" \
  --workers 8 \
  --timeout 120.0

# Bước 2: Benchmark thuật toán Đề xuất (Meta-Block + Simulated Annealing + Early Stopping 110s)
python3 tools/batch_runner.py \
  --dataset-dir dataset/official_1000 \
  --solver-cmd "./build/solver --algo metablock_sa --input {input} --output {output}" \
  --out-dir results/official_metablock_sa \
  --label "Meta-Block + SA" \
  --workers 8 \
  --timeout 120.0

# Bước 3: Tự động phân loại lỗi gửi TV1/TV2 và xuất bảng số liệu Proposal Mẫu S1 (Mục B3)
python3 tools/analyze_results.py \
  --baseline results/official_blf/benchmark.csv \
  --candidate results/official_metablock_sa/benchmark.csv \
  --baseline-label "Baseline BLF" \
  --candidate-label "Meta-Block + SA" \
  --out-dir results/proposal_final
```

Các file kết quả được tạo tự động trong `results/proposal_final/`:
- `proposal_s1_b3.md`: Bảng đối chứng tổng thể (số bộ $\sum n$, tổng $WA$, tỷ lệ tận dụng vải, thời gian chạy TB/P95/Max, phân tích Tie-breaker $< 0.01\text{ mm}^2$ và nhóm hình học) — **dán trực tiếp vào Mục B3 của Proposal Mẫu S1**.
- `triage_report.md` & `triage_report.json`: Danh sách lỗi phân công thẳng cho **TV1** (hình học/I/O/schema) và **TV2** (`n=0` khả thi, KT-04, timeout, tận dụng kém).
- `results/<run>/failed_or_zero_cases.csv` & `results/<run>/outputs/`: Lưu nguyên vẹn `output.json` và `checker_report.json` của các testcase lỗi để TV4 mở lên SVG Visualizer soi đỏ trực quan.

---

## 2. Kết quả kiểm chứng Pipeline trên 50 Testcase Tổng hợp (Mock Verification)

Trước khi nhận binary C++ của TV1 & TV2, toàn bộ pipeline đã được kiểm chứng end-to-end trên 50 testcase tổng hợp (`dataset/synthetic_50`, bao gồm đa giác lõm, hình tròn, đa giác 256 đỉnh, mảnh dài $> 1500\text{ mm}$ KT-04 và testcase bất khả thi Fail-Fast):

| Chỉ số đánh giá | Baseline BLF (Mock) | Meta-Block + SA (Mock) | Cải thiện ($\Delta$) |
| :--- | ---: | ---: | ---: |
| Số bộ test đánh giá | 50 | 50 | — |
| Tỷ lệ hợp lệ 100% (0 lỗi hình học) | 100.00% (50/50) | 100.00% (50/50) | +0.00% |
| Số test bị phạt `n = 0` (lỗi / quá giờ) | 0 | 0 | +0 |
| Tổng số bộ hoàn chỉnh ($\sum n$) | 378 | 518 | **+140** |
| Số bộ trung bình / test ($\bar{n}$) | 7.560 | 10.360 | +2.800 |
| Tổng diện tích vải thừa ($\sum WA$, $\text{mm}^2$) | 299,191,782.90 | 241,533,107.87 | **-57,658,675.02** (+19.27% giảm WA) |
| Tỷ lệ tận dụng vải TB (%) | 33.51% | 46.33% | **+12.81%** |
| Tỷ lệ tận dụng vải Trung vị (%) | 33.84% | 48.01% | +14.16% |
| Thời gian chạy TB / P95 / Max (s) | 0.251 / 0.287 / 0.342 | 0.252 / 0.304 / 0.339 | — |
| Testcase KT-04 (mảnh dài $> 1500\text{ mm}$) | 0.00% util (`n=0`) | 5.99% util (giải thành công) | +5.99% |

> **Lưu ý:** Bảng trên là kết quả chạy kiểm chứng hạ tầng trên mock solver Python; khi TV1 & TV2 hoàn thiện lõi C++, chỉ cần chạy lại đúng 3 lệnh mục 1 trên 1.000 file BTC để thay số liệu chính thức vào Proposal Mẫu S1.

---

## 3. Tiêu chí nghiệm thu QA trước khi chốt nộp Proposal & trước Vòng Chung kết

1. **Tỷ lệ hợp lệ 100% trên 1.000/1.000 test** (`invalid_penalized_n0_count == 0`).
2. **0 testcase vượt mốc cắt cứng 110s** (`over_110s_count == 0`, tuyệt đối `over_120s_count == 0`).
3. **0 lỗi `MISSED_OVERSIZED_ROTATION_KT04`** trên bộ test mở rộng có mảnh dài $> 1500\text{ mm}$.
4. **0 cảnh báo `PRECISION_BELOW_9_DECIMALS`** khi chạy `checker.py --strict-precision`.
5. Xác nhận **Fail-Fast $< 1\text{ ms}$** cho các testcase bất khả thi vật lý (`has_infeasible_circle == True` hoặc `n_max_theoretical == 0`).
