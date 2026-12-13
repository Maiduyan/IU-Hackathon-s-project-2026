# 02 — Solver Spec (TV2)

Siêu tham số & chiến thuật xếp tối ưu cho TV2 — chốt trước 26/12.

## Pipeline

```
read_input → bottom_left_fill → pack_metablocks → optimize (SA) → write_output
```

Mỗi bước đều phải trả về một `Solution` **hợp lệ** (không chồng lấn, trong biên),
để nếu cắt thời gian giữa chừng vẫn có kết quả nộp được.

## 1. Bottom-Left Fill

- Sắp mảnh giảm dần theo diện tích (FFD).
- Thử 4 góc quay `{0, 90, 180, 270}` nếu `can_rotate`.
- Đặt tại vị trí trái-nhất, thấp-nhất còn hợp lệ.
- Độ phức tạp mục tiêu: `O(n²)` với n ≤ 1.000.

## 2. Metablocks

- Ghép cặp mảnh có bao lồi (convex hull) gần nhau nhất khi lồng ngược 180°.
- Chỉ ghép khi tổng bbox của cụm nhỏ hơn tổng bbox rời ≥ 10%.
- Nhân bản dọc (vertical tiling) cụm cho tới khi hết chiều cao tấm.

## 3. Simulated Annealing

| Tham số | Giá trị khởi điểm |
|---------|-------------------|
| `T0` | 5.0 |
| `T_min` | 1e-3 |
| cooling | hình học, `α = 0.995` |
| moves | hoán vị thứ tự, đổi góc quay, dịch ±`spacing` |
| early stop | 2.000 vòng không cải thiện |
| time limit | 110 s (cắt cứng) |

## Hàm mục tiêu

```
cost = α · (chiều cao bao còn lại) + β · (diện tích bao) + γ · (số mảnh lỗi)
```

Ưu tiên `α ≫ β` để tối thiểu chiều cao sử dụng.

## Ràng buộc kỹ thuật

- Không dùng RNG toàn cục — `std::mt19937` với seed truyền vào để tái lập.
- Kiểm tra thời gian mỗi 100 vòng bằng `steady_clock`, không mỗi vòng.
- Không `throw` trong vòng lặp nóng.
