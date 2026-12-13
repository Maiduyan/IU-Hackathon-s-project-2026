# Kết quả kiểm thử bộ train BTC

Đã thêm 1.000 input JSON gốc của BTC vào [`tests/btc/`](../tests/btc/README.md).
Các file được sao chép từ `ITHackathon-main/ITHackathon-main/train/` trong
workspace SOKHAO. Tên file đầy đủ từ `set_000000.json` đến `set_000999.json`.

## Lượt kiểm tra toàn bộ

Chạy từ thư mục gốc của repo bằng lệnh:

```powershell
python tools\batch_runner.py --train tests\btc --limit 1000 --time-budget 1 --workers 8 --csv docs\btc_result.csv
```

Kết quả đo trên máy hiện tại:

| Chỉ số | Giá trị |
|---|---:|
| Input đã chạy | 1.000 |
| Output qua checker Python | 1.000 |
| Số bộ trung vị | 7 |
| Trung vị `n/n_ub` | 0,323 |
| Thời gian trung vị mỗi file | 1125 ms |
| Thời gian lớn nhất mỗi file | 1666 ms |

Chi tiết từng file nằm trong [btc_result.csv](btc_result.csv). CSV có đúng
1.000 dòng dữ liệu và các cột `file`, `n`, `n_ub`, `n_over_ub`, `util`, `WA`,
`ms`, `valid`, `error`. Tất cả dòng có `valid=True`.

Ngân sách tìm kiếm của lượt này là **1 giây/file**. Số bộ thu được phản ánh
ngân sách ngắn và việc chạy 8 tiến trình đồng thời. Kết quả không đại diện
cho điểm khi chạy mỗi file với ngân sách tối đa của solver. Checker chính thức
của BTC chưa có trong repo, nên `valid` ở đây là kết luận của checker Python
độc lập trong `tools/checker.py`.

## File output JSON mẫu

[`btc_set_000000_output.json`](btc_set_000000_output.json) là output được tạo
cho [`set_000000.json`](../tests/btc/set_000000.json) bằng lệnh:

```powershell
.\build\solver.exe --input tests\btc\set_000000.json --output docs\btc_set_000000_output.json --time-budget 1
```

File chỉ có khóa `placements` và chứa 168 placement, tương ứng 14 bộ hoàn
chỉnh. Validator C++ trả `valid=1 n=14 reason=ok`. Checker Python trả
`valid n=14`. Có thể kiểm tra lại bằng:

```powershell
python tools\checker.py tests\btc\set_000000.json docs\btc_set_000000_output.json
```

CSV là báo cáo của nhiều test. JSON mẫu là định dạng output solver cho một
input, dùng khi cần xem hoặc kiểm tra lời giải cụ thể.
