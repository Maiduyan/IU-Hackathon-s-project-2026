# Bộ train của BTC

Thư mục chứa 1.000 input JSON, từ `set_000000.json` đến
`set_000999.json`, sao chép nguyên bản từ
`ITHackathon-main/ITHackathon-main/train/` trong workspace SOKHAO.
Mỗi file mô tả một bộ rập cần xếp trên tấm vải 6000 × 1500 mm.

Chạy toàn bộ và ghi kết quả CSV từ thư mục gốc của repo:

```powershell
python tools\batch_runner.py --train tests\btc --limit 1000 --time-budget 1 --workers 8 --csv docs\btc_result.csv
```

CSV chỉ là báo cáo kiểm thử. Output nộp cho một test phải là JSON chứa
`placements`, được tạo bằng `solver --input <file> --output <file>`.
