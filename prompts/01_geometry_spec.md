# 01 — Geometry Spec (TV1)

Đặc tả các edge case hình học mà TV1 phải fix trước khi TV2 bắt đầu tối ưu.

## Hợp đồng dữ liệu

`engine/include/types.h` là nguồn sự thật duy nhất. Mọi thay đổi struct phải
thông báo cho TV2 + TV3 trước khi merge.

## Định dạng input.json

```json
{
  "sheet": { "width": 6000, "height": 1500, "spacing": 0.5 },
  "pieces": [
    { "id": "p0", "polygon": [[0, 0], [100, 0], [100, 50], [0, 50]],
      "can_rotate": true, "can_mirror": false }
  ]
}
```

## Danh sách edge case bắt buộc

| # | Case | Hành vi yêu cầu |
|---|------|-----------------|
| 1 | Đa giác clockwise | Chuẩn hoá về CCW bằng `make_ccw` |
| 2 | Đa giác tự cắt | Từ chối Fail-Fast kèm thông báo lỗi |
| 3 | Mảnh lớn hơn tấm | Từ chối ngay khi đọc input |
| 4 | `spacing = 0` | Vẫn phải không chồng lấn |
| 5 | Trùng đỉnh / đỉnh thẳng hàng | Loại bỏ đỉnh suy biến trước khi offset |
| 6 | Toạ độ âm | Cho phép, chuẩn hoá khi đặt mảnh |
| 7 | Số mảnh = 0 | Output JSON hợp lệ với `placements: []` |
| 8 | Đa giác lõm sâu | Offset Clipper2 phải giữ đúng topology |

## Fail-Fast (< 1ms)

- Parse bằng `nlohmann::json` một lần, không validate lặp lại.
- Không cấp phát lại vector trong vòng lặp parse (`reserve`).
- Kiểm tra biên (`sheet`) trước khi dựng toàn bộ polygon.

## Clipper2 offset

- `delta = +0.5 mm` theo thể lệ, `JoinType::Miter`, `miter_limit = 2.0`.
- Offset tính một lần cho mỗi mảnh, cache theo `(id, rotation, mirror)`.

## Output.json

Mỗi placement phải có `id`, `polygon` (đã biến đổi), và metadata
`mirrored` / `rotation_deg` để checker và visualizer tái lập được.
