# Bảng Số liệu Thực nghiệm đối chứng — Proposal Mẫu S1 (Mục B3)

Tất cả kết quả bên dưới được kiểm chứng độc lập bằng **Local Checker IEEE 754 `double`** (`tools/checker.py`) theo đủ 5 ràng buộc hình học của Ban Tổ chức (khe cắt $\ge 1.0\text{ mm}$, sai số biến đổi cứng $\le 10^{-6}\text{ mm}$, giải tích hình tròn, giới hạn thời gian $\le 120\text{ s/test}$).

## 1. Bảng so sánh tổng thể (Baseline vs. Đề xuất)

| Chỉ số đánh giá | Baseline BLF | Meta-Block + SA | Cải thiện ($\Delta$) |
| :--- | ---: | ---: | ---: |
| Số bộ test đánh giá | 50 | 50 | — |
| Tỷ lệ hợp lệ 100% (0 lỗi hình học) | 56.00% (28/50) | 56.00% (28/50) | +0.00% |
| Số test bị phạt `n = 0` (lỗi / quá giờ) | 22 | 22 | +0 |
| Tổng số bộ hoàn chỉnh ($\sum n$) | 209 | 322 | **+113** |
| Số bộ trung bình / test ($\bar{n}$) | 4.180 | 6.440 | +2.260 |
| Tổng diện tích vải thừa ($\sum WA$, $\text{mm}^2$) | 373,012,356.95 | 332,768,013.62 | **-40,244,343.33** (+10.79% giảm WA) |
| Diện tích vải thừa TB / test ($\text{mm}^2$) | 7,460,247.14 | 6,655,360.27 | -804,886.87 |
| Tỷ lệ tận dụng vải TB (%) | 17.11% | 26.05% | **+8.94%** |
| Tỷ lệ tận dụng vải Trung vị (%) | 21.84% | 41.05% | +19.22% |
| Thời gian chạy TB / P95 / Max (s) | 0.109 / 0.118 / 0.120 | 0.117 / 0.132 / 0.140 | — |
| Tổng thời gian chạy (s) | 5.456s | 5.836s | +0.380s |
| Số test vượt ngưỡng cắt cứng 110s / 120s | 0 / 0 | 0 / 0 | — |

## 2. Đối đầu trực tiếp (Head-to-Head) & Tiêu chí phụ (Tie-breaker)

- Số cặp test chung: `50`
- **Meta-Block + SA thắng (WA thấp hơn $\ge 0.01\text{ mm}^2$):** `27` test
- **Hòa WA ($|\Delta WA| < 0.01\text{ mm}^2$):** `22` test
- **Meta-Block + SA thua:** `1` test
- **Kết luận xếp hạng BTC:** **Meta-Block + SA** thắng trực tiếp ở tiêu chí chính (tổng $WA$ thấp hơn 40,244,343.33 $\text{mm}^2$, tăng 113 bộ hoàn chỉnh).

## 3. Phân tích theo nhóm đặc thù hình học

| Nhóm testcase | Số test | Util TB (Baseline BLF) | Util TB (Meta-Block + SA) | Chênh lệch |
| :--- | ---: | ---: | ---: | ---: |
| Chứa hình tròn (KT-02) | 0 | — | — | — |
| Chứa đa giác lõm | 50 | 17.11% | 26.05% | +8.94% |
| Đa giác phức tạp (>= 100 đỉnh) | 0 | — | — | — |
| Mảnh dài > W=1500mm (KT-04) | 0 | — | — | — |
