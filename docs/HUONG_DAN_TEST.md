# Hướng dẫn chạy và kiểm thử chương trình

Các lệnh dưới đây chạy bằng PowerShell tại thư mục gốc của repo. Trong máy đang dùng, thư mục đó là `D:\Hackathon\SOKHAO\IU-Hackathon-s-project-2026`.

## 1. Chuẩn bị và build

Mở PowerShell và chuyển vào repo.

```powershell
Set-Location 'D:\Hackathon\SOKHAO\IU-Hackathon-s-project-2026'
```

Nếu đã có CMake 3.20+ và trình biên dịch C++17, chạy hai lệnh sau.

```powershell
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --config Release
```

Với MinGW, file chạy thường là `build\solver.exe`. Với Visual Studio, file thường là `build\Release\solver.exe`. CMake chưa được cài trên máy dùng để viết tài liệu này, nên đường build CMake chưa được kiểm chứng tại đây.

Trên máy hiện tại đã có `g++`. Lệnh build trực tiếp sau đây đã được chạy thành công và tạo `build\solver.exe`. Chạy lệnh tạo thư mục trước, rồi chạy nguyên dòng biên dịch.

```powershell
New-Item -ItemType Directory -Force build | Out-Null
g++ -std=c++17 -O3 -fno-math-errno -static -static-libgcc -static-libstdc++ -Iengine/include -Ithird_party/json/include -Ithird_party/clipper2/include engine/src/main.cpp engine/src/geometry.cpp engine/src/io_json.cpp engine/src/spatial.cpp engine/src/validator.cpp engine/src/solver.cpp engine/src/periodic.cpp third_party/clipper2/src/clipper.engine.cpp third_party/clipper2/src/clipper.offset.cpp third_party/clipper2/src/clipper.rectclip.cpp third_party/clipper2/src/clipper.triangulation.cpp -o build/solver.exe
```

Thư mục `build/` được Git bỏ qua. File thực thi cần được build lại sau khi clone repo trên máy khác.

## 2. Chạy hàm `main`

Điểm vào chương trình là `main()` trong `engine/src/main.cpp`. Sau khi build, chạy file thực thi. Không chạy trực tiếp file `.cpp`.

Thử ngay bằng một input nhỏ có sẵn trong repo.

```powershell
.\build\solver.exe --input tests\synthetic\boundary_000.json --output build\sample.json --time-budget 0.5
```

Một lần chạy trên máy này in ra `n=4 n_ub=7 WA=700.000 util=0.533333 ms=5 valid=1`. File `build\sample.json` được tạo sau khi solver xác nhận lời giải bằng validator nội bộ.

Chạy một đề train của ban tổ chức bằng đường dẫn tương đối từ repo.

```powershell
.\build\solver.exe --input tests\btc\set_000000.json --output build\train_000000.json --time-budget 10
```

Nếu dùng bản build Visual Studio, thay `.\build\solver.exe` bằng `.\build\Release\solver.exe` trong các lệnh tương ứng.

| Tham số | Cách dùng |
|---|---|
| `--input` | Đường dẫn JSON đầu vào, bắt buộc. |
| `--output` | Đường dẫn JSON kết quả, bắt buộc khi giải bài. Thư mục cha phải tồn tại. |
| `--time-budget` | Ngân sách tìm kiếm tính bằng giây. Mặc định CLI là 95, còn solver hiện giới hạn tìm kiếm tối đa 40 giây. |
| `--seed` | Seed ngẫu nhiên. Mặc định cố định là `20261226`. |
| `--verify-only` | Đọc và kiểm tra một output đã có. Dùng cùng `--input`, không cần `--output`. |

`main()` đọc input, gọi solver, kiểm tra lời giải, ghi output và in thống kê vào stderr. Khi lỗi xảy ra, chương trình có thể ghi `{"placements":[]}` và vẫn trả mã thoát 0. Vì vậy cần xem `n`, `valid` và chạy checker. `n=0` cũng có thể là kết quả hợp lệ nếu không xếp được bộ nào.

## 3. Định dạng input

Input có kích thước vải `L`, `W` theo mm và mảng `pieces`. Mỗi phần tử trong `pieces` là một loại mảnh của **một bộ rập**. `quantity` là số mảnh loại đó cần cho mỗi bộ. Đa giác dùng `vertices`, hình tròn dùng `radius`.

```json
{
  "L": 100,
  "W": 60,
  "pieces": [
    {"id": "than", "quantity": 2, "vertices": [[0, 0], [20, 0], [20, 10], [0, 10]]},
    {"id": "nut", "quantity": 1, "radius": 3}
  ]
}
```

Test nhỏ trong repo nằm tại `tests/synthetic/`. Tập train 1.000 file của ban tổ chức đã được thêm vào `tests/btc/`. Có thể thay đường dẫn `--input` bằng đường dẫn tuyệt đối đến một file JSON khác.

## 4. Định dạng output và cách đọc thống kê

Output chỉ có khóa `placements`. Mỗi placement có `set_id` và `piece_id`. Đa giác có `vertices` theo đúng số lượng và thứ tự đỉnh của input sau phép xoay, dời. Hình tròn có `center`. Tọa độ được in với 10 chữ số sau dấu thập phân.

Ví dụ một output hợp lệ có một bộ và một mảnh đa giác.

```json
{
  "placements": [
    {
      "set_id": 1,
      "piece_id": "one",
      "vertices": [[0.0000000000, 0.0000000000], [10.0000000000, 0.0000000000], [10.0000000000, 20.0000000000], [0.0000000000, 20.0000000000]]
    }
  ]
}
```

Ví dụ trên phù hợp với `tests/synthetic/boundary_000.json`. Với mỗi `set_id`, output phải có đủ số lượng của **mọi** `piece_id` trong input. `set_id` đánh số từ 1 đến `n`.

Solver in một dòng thống kê ra terminal, chẳng hạn `n=4 n_ub=7 WA=700.000 util=0.533333 ms=5 valid=1`. `n` là số bộ hoàn chỉnh, `n_ub` là cận trên tính từ diện tích, `WA` là diện tích vải thừa theo mm², `util` là tỷ lệ diện tích sử dụng và `ms` là thời gian tính bằng mili giây. `valid=1` nghĩa là validator C++ nội bộ chấp nhận output.

## 5. Kiểm tra một output bằng hai validator

Kiểm tra bằng chính solver.

```powershell
.\build\solver.exe --input tests\synthetic\boundary_000.json --verify-only build\sample.json
```

Với output được tạo ở mục 2, lệnh này in `valid=1 n=4 reason=ok` và trả mã thoát 0. Output sai sẽ in `valid=0` cùng lý do và trả mã thoát 1.

Kiểm tra độc lập bằng Python. Script dùng thư viện chuẩn của Python, không cần cài Shapely.

```powershell
python tools\checker.py tests\synthetic\boundary_000.json build\sample.json
```

Kết quả trên máy này là `valid n=4`. Lệnh sẽ báo lỗi khi thiếu mảnh, sai phép biến đổi cứng, vượt biên hoặc khe giữa hai mảnh nhỏ hơn 1 mm.

## 6. Test nhiều file và xem CSV

Chạy 10 file train đầu tiên với 4 tiến trình đồng thời. File CSV được ghi vào `results\test10.csv`.

```powershell
python tools\batch_runner.py --limit 10 --time-budget 10 --workers 4 --csv results\test10.csv
```

Chạy 30 file lấy đều trong 1.000 file.

```powershell
python tools\batch_runner.py --limit 30 --sample --time-budget 10 --workers 4 --csv results\test30.csv
```

Chạy toàn bộ tập train.

```powershell
python tools\batch_runner.py --limit 1000 --time-budget 40 --workers 4 --csv results\test1000.csv
```

Với bản Visual Studio, thêm `--solver build\Release\solver.exe`. Để chạy một thư mục test khác, thêm `--train <đường-dẫn-thư-mục>`. Dùng `--limit 75 --train tests\synthetic` cho 75 ca biên có sẵn.

Batch runner in tổng số file, số output hợp lệ, số bộ trung vị, tỷ lệ `n/n_ub` trung vị và thời gian chạy. CSV chứa một dòng mỗi file với các cột `file`, `n`, `n_ub`, `n_over_ub`, `util`, `WA`, `ms`, `valid`, `error`. `valid=True` nghĩa là output đã qua checker Python. `results/` và `*.csv` không được commit lên GitHub.

## 7. Kiểm tra validator bằng ca cố ý sai

Sau khi build bằng MinGW, chạy lệnh sau để kiểm tra 9 trường hợp hợp lệ và không hợp lệ, gồm chồng hình, khe 0,99 mm, thiếu mảnh, vượt biên, biến dạng đa giác và va chạm tròn với đa giác.

```powershell
python tools\test_validator.py
```

Kết quả đã kiểm chứng là `9 mutation cases passed in both validators`.

## 8. Giới hạn của kết quả test

Checker C++ và Python nằm trong repo. Chưa có checker chính thức của ban tổ chức trong thư mục này. Một lượt smoke test trước đây trên 1.000 file với ngân sách 1 giây/file cho 1.000 output hợp lệ, còn mẫu 12 file với ngân sách 40 giây đạt trung vị 14,5 bộ. Các số đó phản ánh cấu hình test tương ứng. Chương trình vẫn chưa đạt mục tiêu mật độ trong báo cáo thiết kế của nhóm.

Kết quả mới nhất trên toàn bộ input BTC và một output JSON mẫu được ghi tại [`BTC_TEST_RESULTS.md`](BTC_TEST_RESULTS.md).
