# 03 — Extension Hooks (chốt mở rộng cho vòng 26/12)

Các điểm mở rộng đã chừa sẵn trong code — vòng chung kết chỉ cần cắm thêm,
không phải refactor.

## Engine

| Hook | Vị trí | Cách mở rộng |
|------|--------|--------------|
| Thuật toán mới | `engine/src/optimizer.cpp::solve` | Thêm nhánh `if (options.…)` trước SA |
| Ràng buộc mới | `engine/include/types.h::ProblemSpec` | Thêm field + đọc trong `io_json.cpp` |
| Offset khác | `geometry.cpp::offset_outward` | Đổi `JoinType`/`delta` theo tham số |
| Đa mục tiêu | `optimizer.cpp::cost` (TODO) | Tách thành `std::function<double(const Solution&)>` |

## Checker

`tools/checker.py::validate` nhận `tolerance` qua CLI — thêm rule mới bằng cách
thêm một khối `result.check(...)` độc lập; không sửa rule cũ.

## Web

- `app.py` đọc `SOLVER_BIN` từ env → đổi binary không cần sửa code.
- `visualizer.js::render(input, output, errors)` nhận mảng `errors` với
  `{id}` → tô đỏ; mọi nguồn lỗi mới chỉ cần trả về đúng shape này.
- `toSvgY` là điểm duy nhất xử lý lật trục — đừng rải phép lật ra nơi khác.

## Quy ước trước khi merge

1. `README.md` cập nhật câu lệnh CLI nếu thêm flag.
2. Thêm case vào `dataset/` (không commit) và chạy `batch_runner.py` 1.000 case.
3. Không đổi chữ ký public trong `engine/include/*.h` mà không báo cả nhóm.
