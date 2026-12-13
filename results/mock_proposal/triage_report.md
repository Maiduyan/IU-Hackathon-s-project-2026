# Báo cáo Phân loại Lỗi QA & Tối ưu (Triage) — Meta-Block + SA

## 1. Tổng hợp phân công xử lý

- **Gửi TV1 (Core Geometry & I/O — C++):** `22` testcase cần fix.
- **Gửi TV2 (Search & Optimization — C++):** `28` testcase (bao gồm `n=0` khả thi, timeout và tận dụng kém).
- **Testcase bất khả thi vật lý (Fail-Fast hợp lệ):** `0` testcase.

### Phân bố mã lỗi theo thành viên

| Thành viên | Mã phân loại | Số lượng |
| :--- | :--- | ---: |
| TV2 | `LOW_UTILIZATION` | 28 |
| TV1 | `VERTEX_COUNT_MISMATCH` | 22 |

## 2. Danh sách gửi TV1 (Lỗi Hình học / I/O / Schema)

| Test ID | Mức độ | Mã lỗi | n / n_max | Util (%) | Runtime (s) | Khuyến nghị xử lý |
| :--- | :--- | :--- | ---: | ---: | ---: | :--- |
| `set_000002` | P0-CRITICAL | `VERTEX_COUNT_MISMATCH` | 0 / 32 | 0.00% | 0.117 | KT-01 violation: export transformed RAW vertices, never Clipper2-simplified vertices. |
| `set_000003` | P0-CRITICAL | `VERTEX_COUNT_MISMATCH` | 0 / 20 | 0.00% | 0.119 | KT-01 violation: export transformed RAW vertices, never Clipper2-simplified vertices. |
| `set_000004` | P0-CRITICAL | `VERTEX_COUNT_MISMATCH` | 0 / 17 | 0.00% | 0.115 | KT-01 violation: export transformed RAW vertices, never Clipper2-simplified vertices. |
| `set_000008` | P0-CRITICAL | `VERTEX_COUNT_MISMATCH` | 0 / 13 | 0.00% | 0.114 | KT-01 violation: export transformed RAW vertices, never Clipper2-simplified vertices. |
| `set_000011` | P0-CRITICAL | `VERTEX_COUNT_MISMATCH` | 0 / 11 | 0.00% | 0.118 | KT-01 violation: export transformed RAW vertices, never Clipper2-simplified vertices. |
| `set_000013` | P0-CRITICAL | `VERTEX_COUNT_MISMATCH` | 0 / 33 | 0.00% | 0.127 | KT-01 violation: export transformed RAW vertices, never Clipper2-simplified vertices. |
| `set_000014` | P0-CRITICAL | `VERTEX_COUNT_MISMATCH` | 0 / 24 | 0.00% | 0.118 | KT-01 violation: export transformed RAW vertices, never Clipper2-simplified vertices. |
| `set_000015` | P0-CRITICAL | `VERTEX_COUNT_MISMATCH` | 0 / 12 | 0.00% | 0.114 | KT-01 violation: export transformed RAW vertices, never Clipper2-simplified vertices. |
| `set_000016` | P0-CRITICAL | `VERTEX_COUNT_MISMATCH` | 0 / 20 | 0.00% | 0.115 | KT-01 violation: export transformed RAW vertices, never Clipper2-simplified vertices. |
| `set_000017` | P0-CRITICAL | `VERTEX_COUNT_MISMATCH` | 0 / 17 | 0.00% | 0.112 | KT-01 violation: export transformed RAW vertices, never Clipper2-simplified vertices. |
| `set_000020` | P0-CRITICAL | `VERTEX_COUNT_MISMATCH` | 0 / 42 | 0.00% | 0.132 | KT-01 violation: export transformed RAW vertices, never Clipper2-simplified vertices. |
| `set_000024` | P0-CRITICAL | `VERTEX_COUNT_MISMATCH` | 0 / 12 | 0.00% | 0.116 | KT-01 violation: export transformed RAW vertices, never Clipper2-simplified vertices. |
| `set_000027` | P0-CRITICAL | `VERTEX_COUNT_MISMATCH` | 0 / 15 | 0.00% | 0.112 | KT-01 violation: export transformed RAW vertices, never Clipper2-simplified vertices. |
| `set_000028` | P0-CRITICAL | `VERTEX_COUNT_MISMATCH` | 0 / 22 | 0.00% | 0.114 | KT-01 violation: export transformed RAW vertices, never Clipper2-simplified vertices. |
| `set_000029` | P0-CRITICAL | `VERTEX_COUNT_MISMATCH` | 0 / 13 | 0.00% | 0.116 | KT-01 violation: export transformed RAW vertices, never Clipper2-simplified vertices. |
| `set_000033` | P0-CRITICAL | `VERTEX_COUNT_MISMATCH` | 0 / 9 | 0.00% | 0.113 | KT-01 violation: export transformed RAW vertices, never Clipper2-simplified vertices. |
| `set_000036` | P0-CRITICAL | `VERTEX_COUNT_MISMATCH` | 0 / 28 | 0.00% | 0.140 | KT-01 violation: export transformed RAW vertices, never Clipper2-simplified vertices. |
| `set_000039` | P0-CRITICAL | `VERTEX_COUNT_MISMATCH` | 0 / 19 | 0.00% | 0.111 | KT-01 violation: export transformed RAW vertices, never Clipper2-simplified vertices. |
| `set_000040` | P0-CRITICAL | `VERTEX_COUNT_MISMATCH` | 0 / 9 | 0.00% | 0.115 | KT-01 violation: export transformed RAW vertices, never Clipper2-simplified vertices. |
| `set_000044` | P0-CRITICAL | `VERTEX_COUNT_MISMATCH` | 0 / 10 | 0.00% | 0.119 | KT-01 violation: export transformed RAW vertices, never Clipper2-simplified vertices. |
| `set_000046` | P0-CRITICAL | `VERTEX_COUNT_MISMATCH` | 0 / 21 | 0.00% | 0.131 | KT-01 violation: export transformed RAW vertices, never Clipper2-simplified vertices. |
| `set_000049` | P0-CRITICAL | `VERTEX_COUNT_MISMATCH` | 0 / 10 | 0.00% | 0.116 | KT-01 violation: export transformed RAW vertices, never Clipper2-simplified vertices. |

## 3. Danh sách gửi TV2 (Lỗi n=0 khả thi / Timeout / Tận dụng kém)

| Test ID | Mức độ | Mã lỗi | n / n_max | Util (%) | Runtime (s) | Khuyến nghị xử lý |
| :--- | :--- | :--- | ---: | ---: | ---: | :--- |
| `set_000022` | P1-OPTIMIZATION | `LOW_UTILIZATION` | 11 / 28 | 38.09% | 0.116 | Utilization=38.09% (n=11/28, profile=concave). Tune Meta-Block 0°/180° nesting or SA angle set. |
| `set_000031` | P1-OPTIMIZATION | `LOW_UTILIZATION` | 7 / 17 | 40.69% | 0.105 | Utilization=40.69% (n=7/17, profile=concave). Tune Meta-Block 0°/180° nesting or SA angle set. |
| `set_000009` | P1-OPTIMIZATION | `LOW_UTILIZATION` | 13 / 31 | 40.85% | 0.110 | Utilization=40.85% (n=13/31, profile=concave). Tune Meta-Block 0°/180° nesting or SA angle set. |
| `set_000026` | P1-OPTIMIZATION | `LOW_UTILIZATION` | 14 / 33 | 41.26% | 0.112 | Utilization=41.26% (n=14/33, profile=concave). Tune Meta-Block 0°/180° nesting or SA angle set. |
| `set_000018` | P1-OPTIMIZATION | `LOW_UTILIZATION` | 8 / 19 | 41.51% | 0.111 | Utilization=41.51% (n=8/19, profile=concave). Tune Meta-Block 0°/180° nesting or SA angle set. |
| `set_000042` | P1-OPTIMIZATION | `LOW_UTILIZATION` | 18 / 43 | 41.81% | 0.118 | Utilization=41.81% (n=18/43, profile=concave). Tune Meta-Block 0°/180° nesting or SA angle set. |
| `set_000032` | P1-OPTIMIZATION | `LOW_UTILIZATION` | 9 / 20 | 43.13% | 0.115 | Utilization=43.13% (n=9/20, profile=concave). Tune Meta-Block 0°/180° nesting or SA angle set. |
| `set_000019` | P1-OPTIMIZATION | `LOW_UTILIZATION` | 11 / 25 | 43.37% | 0.108 | Utilization=43.37% (n=11/25, profile=concave). Tune Meta-Block 0°/180° nesting or SA angle set. |
| `set_000034` | P1-OPTIMIZATION | `LOW_UTILIZATION` | 10 / 22 | 43.70% | 0.112 | Utilization=43.70% (n=10/22, profile=concave). Tune Meta-Block 0°/180° nesting or SA angle set. |
| `set_000038` | P1-OPTIMIZATION | `LOW_UTILIZATION` | 8 / 17 | 44.45% | 0.115 | Utilization=44.45% (n=8/17, profile=concave). Tune Meta-Block 0°/180° nesting or SA angle set. |
| `set_000000` | P1-OPTIMIZATION | `LOW_UTILIZATION` | 16 / 35 | 44.61% | 0.111 | Utilization=44.61% (n=16/35, profile=concave). Tune Meta-Block 0°/180° nesting or SA angle set. |
| `set_000012` | P1-OPTIMIZATION | `LOW_UTILIZATION` | 13 / 29 | 44.66% | 0.118 | Utilization=44.66% (n=13/29, profile=concave). Tune Meta-Block 0°/180° nesting or SA angle set. |
| `set_000025` | P1-OPTIMIZATION | `LOW_UTILIZATION` | 8 / 17 | 45.37% | 0.110 | Utilization=45.37% (n=8/17, profile=concave). Tune Meta-Block 0°/180° nesting or SA angle set. |
| `set_000045` | P1-OPTIMIZATION | `LOW_UTILIZATION` | 13 / 28 | 45.72% | 0.121 | Utilization=45.72% (n=13/28, profile=concave). Tune Meta-Block 0°/180° nesting or SA angle set. |
| `set_000043` | P1-OPTIMIZATION | `LOW_UTILIZATION` | 14 / 29 | 47.92% | 0.132 | Utilization=47.92% (n=14/29, profile=concave). Tune Meta-Block 0°/180° nesting or SA angle set. |
| `set_000035` | P1-OPTIMIZATION | `LOW_UTILIZATION` | 9 / 18 | 47.94% | 0.116 | Utilization=47.94% (n=9/18, profile=concave). Tune Meta-Block 0°/180° nesting or SA angle set. |
| `set_000030` | P1-OPTIMIZATION | `LOW_UTILIZATION` | 7 / 14 | 48.33% | 0.110 | Utilization=48.33% (n=7/14, profile=concave). Tune Meta-Block 0°/180° nesting or SA angle set. |
| `set_000010` | P1-OPTIMIZATION | `LOW_UTILIZATION` | 13 / 26 | 48.55% | 0.114 | Utilization=48.55% (n=13/26, profile=concave). Tune Meta-Block 0°/180° nesting or SA angle set. |
| `set_000021` | P1-OPTIMIZATION | `LOW_UTILIZATION` | 12 / 24 | 48.60% | 0.121 | Utilization=48.60% (n=12/24, profile=concave). Tune Meta-Block 0°/180° nesting or SA angle set. |
| `set_000023` | P1-OPTIMIZATION | `LOW_UTILIZATION` | 14 / 28 | 48.84% | 0.115 | Utilization=48.84% (n=14/28, profile=concave). Tune Meta-Block 0°/180° nesting or SA angle set. |
| `set_000048` | P1-OPTIMIZATION | `LOW_UTILIZATION` | 5 / 10 | 48.98% | 0.111 | Utilization=48.98% (n=5/10, profile=concave). Tune Meta-Block 0°/180° nesting or SA angle set. |
| `set_000006` | P1-OPTIMIZATION | `LOW_UTILIZATION` | 10 / 20 | 49.62% | 0.107 | Utilization=49.62% (n=10/20, profile=concave). Tune Meta-Block 0°/180° nesting or SA angle set. |
| `set_000037` | P1-OPTIMIZATION | `LOW_UTILIZATION` | 17 / 34 | 49.71% | 0.138 | Utilization=49.71% (n=17/34, profile=concave). Tune Meta-Block 0°/180° nesting or SA angle set. |
| `set_000041` | P1-OPTIMIZATION | `LOW_UTILIZATION` | 16 / 32 | 49.78% | 0.123 | Utilization=49.78% (n=16/32, profile=concave). Tune Meta-Block 0°/180° nesting or SA angle set. |
| `set_000047` | P1-OPTIMIZATION | `LOW_UTILIZATION` | 6 / 11 | 50.47% | 0.116 | Utilization=50.47% (n=6/11, profile=concave). Tune Meta-Block 0°/180° nesting or SA angle set. |

_Hiển thị 25/28 testcase ưu tiên cao nhất._

## 4. Testcase bất khả thi vật lý (Xác nhận Fail-Fast < 1ms)

_Không có testcase nào thuộc nhóm này (0 lỗi)._
