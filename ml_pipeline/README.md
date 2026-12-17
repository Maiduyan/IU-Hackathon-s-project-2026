# ml_pipeline — Neural Warm-Start + RL Adaptive Operator (2D Irregular Bin Packing)

Tài liệu này tổng hợp toàn bộ thông tin từ `D:\Train Model\Prompt.md` và cung cấp **quy trình tái sử dụng** để retrain mô hình khi có bộ dữ liệu mới.

---

## 1. TỔNG QUAN BÀI TOÁN

| Mục | Nội dung |
|-----|----------|
| **Bài toán** | 2D Irregular Bin Packing / Nesting (xếp rập may mặc không đều) |
| **Không gian** | Tấm vải chữ nhật cố định: $L = 6000\text{ mm}$ (trục $x$), $W = 1500\text{ mm}$ (trục $y$) |
| **Mục tiêu chính** | Tối đa hóa số bộ hoàn chỉnh $n$ xếp được $\Rightarrow$ tối thiểu hóa diện tích vải thừa $WA = L \times W - n \times A_{\text{bộ}}$ |
| **Mục tiêu phụ (tie-breaker)** | Nếu $WA$ bằng nhau (chênh $< 0.01\text{ mm}^2$), lời giải chạy nhanh hơn thắng |
| **Giới hạn thời gian** | Tối đa **120 giây/test** (mục tiêu hoàn thiện tối ưu trong ~110–115s) |

### Quy tắc hình học & khe hở
- Mỗi mảnh là **đa giác đơn** (3–256 đỉnh, không lỗ, thứ tự CCW, có thể lõm) hoặc **hình tròn** (`radius` nguyên $\ge 1$).
- Được phép **xoay tự do** $\theta \in [0, 2\pi)$, **tuyệt đối không lật (no mirroring)**.
- Khoảng cách Euclid giữa 2 mảnh bất kỳ $\ge g = 1\text{ mm}$. Mảnh với mép vải được phép chạm nhau (khoảng cách $\ge 0$).
- Sai số checker $\varepsilon = 10^{-6}\text{ mm}$ (lõi C++ dùng biên an toàn $\Delta = 0.505\text{ mm}$).
- Cho phép lồng mảnh nhỏ vào hõm lõm của mảnh lớn nếu đảm bảo khe $\ge 1\text{ mm}$.

### Dữ liệu đầu vào
Thư mục `train/` chứa 1.000 file `train/set_000000.json` đến `train/set_000999.json`.

**Cấu trúc JSON đầu vào:**
```json
{
  "L": 6000,
  "W": 1500,
  "pieces": [
    {"id": "R1", "quantity": 2, "vertices": [[0,0],[60,0],[60,80],[0,80]]},
    {"id": "C1", "quantity": 1, "radius": 50}
  ]
}
```

**Cấu trúc JSON đầu ra:**
```json
{
  "placements": [
    {"set_id": 1, "piece_id": "R1", "vertices": [[...]]},
    {"set_id": 1, "piece_id": "C1", "center": [260, 50]}
  ]
}
```

---

## 2. RÀNG BUỘC KỸ THUẬT BẮT BUỘC TUÂN THỦ

1. **Zero-Conflict Rule:** KHÔNG tự ý chỉnh sửa các file lõi hình học của nhóm nếu chưa được yêu cầu.
2. Toàn bộ script Python huấn luyện đặt trong thư mục `ml_pipeline/`.
3. Toàn bộ code C++ mới xuất ra dưới dạng các file header độc lập:
   - `neural_weights.hpp`
   - `rl_selector.hpp`
   - `feature_extractor.hpp`
4. Chỉ dùng **C++17 chuẩn** (`<vector>`, `<array>`, `<cmath>`, `<algorithm>`, `<random>`, `<limits>`).
5. **Không phụ thuộc thư viện ML bên ngoài** khi chạy (inference cục bộ).
6. **Tuyệt đối không truy cập mạng** khi chạy inference.

---

## 3. KIẾN TRÚC PIPELINE 4 GIAI ĐOẠN

```
┌─────────────────┐     ┌──────────────────┐     ┌─────────────────┐
│ Giai đoạn 1     │────▶│ Giai đoạn 2      │────▶│ Giai đoạn 3     │
│ Đặc trưng       │     │ Sinh nhãn        │     │ Huấn luyện MLP  │
│ (features.py)   │     │ (generate_dataset│     │ (train_and_export│
│ + C++ parity    │     │  .py)            │     │  .py)           │
└─────────────────┘     └──────────────────┘     └─────────────────┘
                                                           │
                                                           ▼
                                                  ┌─────────────────┐
                                                  │ Giai đoạn 4     │
                                                  │ RL UCB1         │
                                                  │ (rl_selector.hpp│
                                                  └─────────────────┘
```

### Giai đoạn 1 — Trích xuất đặc trưng hình énerg & kiểm tra parity
- **12 đặc trưng bất biến tịnh tiến** cho mỗi mảnh:
  1. `area` — Diện tích thực $A_i$
  2. `perimeter` — Chu vi $P_i$
  3. `obb_w`, `obb_h` — Chiều rộng/cao OBB (Oriented Bounding Box)
  4. `rectangularity` — $A_i / (W_{\text{OBB}} \times H_{\text{OBB}})$
  5. `convexity` — $A_i / A_{\text{ConvexHull}}$
  6. `aspect_ratio` — $\max(W_{\text{OBB}}, H_{\text{OBB}}) / \min(W_{\text{OBB}}, H_{\text{OBB}})$
  7. `compactness` — $4\pi A_i / P_i^2$ (hình tròn = 1.0)
  8. `vertex_count` — Số đỉnh (hình tròn quy ước = 64)
  9. `rel_area` — $A_i / \sum A_j$ (tỉ trọng diện tích trong 1 bộ)
  10. `quantity` — Số lượng bản sao của loại mảnh trong 1 bộ
  11. `strip_ratio` — $\max(W_{\text{OBB}}, H_{\text{OBB}}) / 1500.0$
- **Parity test:** Python ↔ C++ phải có sai số $< 10^{-5}$ trên `train/set_000000.json`.

### Giai đoạn 2 — Sinh nhãn từ tập train
- Gọi teacher packer (C++/Clipper2) trên các file `train/`, lấy nghiệm bố cục.
- Trích nhãn cho từng mảnh:
  - `y_rank` ∈ [0, 1]: Thứ hiệu ưu tiên theo vị trí đặt ($x + 0.1y$ tăng dần $\rightarrow$ điểm giảm dần từ 1.0 về 0.0).
  - `y_angle` ∈ {0 … 15}: Góc xoay quy về 16 bin đều $[0, 2\pi)$ (hình tròn = 0).
- Lưu thành `dataset.npz`.

### Giai đoạn 3 — Huấn luyện MLP & xuất C++17
- Mạng `12 → 32 → 32 → 17`, ReLU, `StandardScaler`.
- `out[0]`: `priority_score` (Loss: MSE).
- `out[1..16]`: Logits 16 góc xoay (Loss: CrossEntropy).
- Xuất toàn bộ tham số thành `constexpr double` trong `neural_weights.hpp`, kèm hàm `predict_warm_start()`.

### Giai đoạn 4 — Bộ điều phối RL Adaptive Operator
- `Discounted UCB1` ($\gamma = 0.95$, $C = 1.0$), 5 toán tử:
  - Op 0: Swap ngẫu nhiên 2 mảnh.
  - Op 1: Chèn mảnh lõm ($convexity < 0.8$) lên trước mảnh nhỏ.
  - Op 2: Đổi góc xoay theo Top-3 gợi ý neural.
  - Op 3: Tinh chỉnh góc $\Delta\theta \in [-3^\circ, +3^\circ]$.
  - Op 4: Ruin & Recreate (gỡ 15% mảnh biên phải).
- API: `int select_operator()` / `void update_reward(int op_id, double reward)` (reward: 10/3/1/0).

---

## 4. CẤU TRÚC FILE BAN GIAO HÀNG

| File | Vai trò |
|------|---------|
| `ml_pipeline/feature_extractor.hpp` | 12 đặc trưng C++17 (đọc-only, không sửa) |
| `ml_pipeline/neural_weights.hpp` | Trọng số MLP `constexpr double` + `predict_warm_start()` |
| `ml_pipeline/rl_selector.hpp` | `DiscountedUCB1` C++17 |
| `ml_pipeline/tests/run_tests.ps1` | Chạy toàn bộ test (parity, RL, smoke) |

---

## 5. QUY TRÌNH TÁI SỬ DỤNG (KHI CÓ BỘ DATA MỚI)

Đây là phần quan trọng nhất — khi bạn có bộ train mới, hãy làm theo đúng 5 bước dưới đây để tạo mạng nơ-ron mới và xuất header C++ mới.

### Bước 0: Chuẩn bị thư mục train mới
```powershell
# Giả sử dữ liệu mới nằm ở D:\DuLieuMoi\train\
# Cấu trúc mỗi file phải giống mẫu trong Prompt.md (L, W, pieces[].{id,quantity,vertices|radius})
```

### Bước 1: Build teacher packer (nếu chưa build)
```powershell
cd "D:\Train Model\ml_pipeline"
cmake -S teacher -B teacher/build -DCMAKE_BUILD_TYPE=Release
cmake --build teacher/build --config Release --parallel 8
```

### Bước 2: Sinh dataset nhãn từ dữ liệu mới
```powershell
python generate_dataset.py `
  --train-dir "D:\DuLieuMoi\train" `
  --limit 500 `
  --time-limit 3 `
  --workers 8 `
  --seed 0 `
  --output "D:\Train Model\ml_pipeline\dataset_moi.npz" `
  --reports-dir "D:\Train Model\ml_pipeline\reports_moi" `
  --cache-dir "D:\Train Model\ml_pipeline\.cache\teacher_moi"
```

**Các tham số quan trọng:**
- `--train-dir`: Thư mục chứa file `set_*.json` mới.
- `--limit`: Số file muốn xử lý (ví dụ 500).
- `--time-limit`: Thời gian tối đa mỗi file (giây), khuyên dùng 3s.
- `--workers`: Số luồng xử lý song đơn (khuyên dùng `cpu_count // 2`).
- `--output`: Đường dẫn file `.npz` đầu ra.
- `--cache-dir`: Thư mục lưu placement trung gian của teacher.

**Kết quả:** File `dataset_moi.npz` chứa các mảng: `X`, `y_rank`, `y_angle`, `weight`, `angle_conf`, `file_id`, `type_index`, `feature_names`, `file_names`.

### Bước 3: (Tùy chọn) Ghép dữ liệu cũ và mới
Nếu bạn muốn giữ knowledge từ dữ liệu cũ và thêm dữ liệu mới:

```powershell
python -c "
import numpy as np
d1 = np.load('D:/Train Model/ml_pipeline/dataset.npz', allow_pickle=False)
d2 = np.load('D:/Train Model/ml_pipeline/dataset_moi.npz', allow_pickle=False)
keys = ['X','y_rank','y_angle','weight','angle_conf','file_id','type_index','feature_names','file_names']
merged = {}
for k in keys:
    if k in d1.files and k in d2.files:
        if k == 'feature_names':
            merged[k] = d1[k]
        elif k == 'file_names':
            merged[k] = np.concatenate([d1[k], d2[k]])
        else:
            merged[k] = np.concatenate([d1[k], d2[k]], axis=0 if d1[k].ndim > 1 else None)
    elif k in d1.files:
        merged[k] = d1[k]
    elif k in d2.files:
        merged[k] = d2[k]
# Re-index file_id để duy nhất across 2 batch
n1 = len(d1['file_id'])
fid = merged['file_id'].copy()
fid[n1:] = fid[n1:] + (int(fid[:n1].max()) + 1)
merged['file_id'] = fid
np.savez_compressed('D:/Train Model/ml_pipeline/dataset_merged.npz', **merged)
print('Rows:', merged['X'].shape[0], 'Files:', len(np.unique(merged['file_id'])))
"
```

### Bước 4: Huấn luyện MLP và xuất header C++
```powershell
python train_and_export.py `
  --dataset "D:\Train Model\ml_pipeline\dataset_moi.npz" `
  --folds 5 `
  --epochs 1000 `
  --seed 0
```

**Các tham số quan trọng:**
- `--dataset`: Đường dẫn file `.npz` (mới hoặc merged).
- `--folds`: Số fold cross-validation theo `file_id` (khuyên dùng 5).
- `--epochs`: Số epoch tối đa (khuyên dùng 800–1000, early stopping sẽ dừng sớm nếu không cải thiện).
- `--seed`: Seed ngẫu nhiên để tái lập kết quả.

**File đầu ra:**
- `ml_pipeline/neural_weights.hpp` — **header C++17 cần copy vào core solver**.
- `ml_pipeline/neural_weights.npz` — Trọng số dạng numpy (lưu trữ).
- `ml_pipeline/tests/neural_fixture.hpp` — Fixture kiểm tra parity C++ ↔ Python.
- `ml_pipeline/reports\train_report.json` — Báo cáo số liệu chi tiết.

### Bước 5: Kiểm tra parity trước khi đưa vào core
```powershell
powershell -ExecutionPolicy Bypass -File "D:\Train Model\ml_pipeline\tests\run_tests.ps1"
```

**Bắt buộc phải pass:**
- `Feature parity (Python <-> C++)`: OK
- `Neural parity (C++ vs numpy)`: OK (max abs err < 1e-9)
- `Pipeline smoke (3 header)`: OK

Nếu bất kỳ bước nào FAIL, **không được copy `neural_weights.hpp` vào core** cho đến khi sửa lỗi.

### Bước 6: Copy header vào core solver
```powershell
copy "D:\Train Model\ml_pipeline\neural_weights.hpp" "D:\it-hackathon-2026\engine\include\neural_weights.hpp"
copy "D:\Train Model\ml_pipeline\feature_extractor.hpp" "D:\it-hackathon-2026\engine\include\feature_extractor.hpp"
copy "D:\Train Model\ml_pipeline\rl_selector.hpp" "D:\it-hackathon-2026\engine\include\rl_selector.hpp"
```

---

## 6. CÁCH TÍCH HỢP VÀO CORE C++

```cpp
#include "feature_extractor.hpp"   // mlp::extract_features(...)
#include "neural_weights.hpp"      // mlp::predict_warm_start(...)
#include "rl_selector.hpp"         // mlp::DiscountedUCB1

// 1. Đọc JSON input -> vector<mlp::PieceInput> pieces
// 2. Trích 12 đặc trưng
auto features = mlp::extract_features(pieces, 1500.0);

// 3. Neural warm-start
std::vector<mlp::NeuralFeatures> nf;
for (auto& f : features) {
    mlp::NeuralFeatures item;
    for (int i = 0; i < mlp::kNeuralInputs; ++i) item.v[i] = f[i];
    nf.push_back(item);
}
auto warm = mlp::predict_warm_start(nf);   // warm.order, warm.top3_angles

// 4. Sắp xếp mảnh theo warm.order, lấy góc khởi tạo từ warm.top3_angles
// 5. Chạy BLF/SA như bình thường

// 6. Trong vòng lặp SA, dùng RL selector:
mlp::DiscountedUCB1 bandit(5, 0.95, 1.0, seed);
int op = bandit.select_operator();
// ... thực thi toán tử, chấm điểm ...
bandit.update_reward(op, reward);   // 10 / 3 / 1 / 0
```

---

## 7. KHAI BÁO CÔNG CỤ AI THEO THỂ LỆ IT HACKATHON 2026

Theo **Điều 10 Thể lệ**, đội thi được phép sử dụng công cụ AI nhưng **bắt buộc khai báo trung thực**. Dưới đây là bản khai báo gợi ý để đưa vào README / Hướng dẫn cài đặt của hồ sơ nộp bài:

### Công cụ AI sử dụng

| Mục | Nội dung |
|-----|----------|
| **Tên công cụ** | MLP (Multi-Layer Perceptron), PyTorch dùng cho giai đoạn huấn luyện |
| **Phạm vi sử dụng** | Dự đoán thứ hiệu ưu tiên đặt mảnh và Top-3 góc xoay gợi ý cho bài toán 2D Irregular Bin Packing |
| **Mục đích** | Warm-start heuristic: giúp solver BLF/SA khởi tạo từ thứ tự mảnh và góc xoay tốt hơn, giảm không gian tìm kiếm |
| **Cách triển khai** | Trọng số MLP xuất thành mảng `constexpr double` trong header `neural_weights.hpp`. Inference C++ thực hiện forward pass đơn giản (nhân ma trận + ReLU), **không cần PyTorch, không cần kết nối mạng** |
| **Nguồn dữ liệu** | Tập dữ liệu `train/` do Ban Tổ chức cung cấp (`set_*.json`) |
| **Dữ liệu cá nhân / bí mật** | KHÔNG sử dụng dữ liệu cá nhân, dữ liệu bí mật của NTT, hoặc bí mật nhà nước |

### Cam kết
- Đã hiểu và giải thích được mã nguồn do công cụ AI hỗ trợ tạo ra.
- Tuân thủ Luật Trí tuệ nhân tạo 134/2025/QH15 và Thể lệ cuộc thi.
- Không khai báo sai hoặc giấu chứa việc sử dụng AI.

> **Lưu ý:** Nếu MLP được huấn luyện trước thời gian thi, theo Điều 9.2 Thể lệ, phần mô hình này được coi là "mã nguồn có sẵn" và **không tính điểm** vào tiêu chí "phần việc tự làm trong 24+ giờ". Nếu muốn tính điểm phần này, đội thi cần huấn luyện hoặc tinh chỉnh MLP trong thời gian 24+ giờ thi.

---

## 8. KẾT QUẢ THỬ NGHIỆM (TẬP 1000 FILE, SAU RETRAIN)

| Chỉ số | Giá trị | So sánh baseline |
|--------|---------|------------------|
| Số dòng nhãn | 11.335 | - |
| Số file | 1000 | - |
| rank_mae (CV) | 0.182 | 0.364 (tốt hơn) |
| rank_spearman (CV) | 0.409 | -0.188 (tốt hơn) |
| angle_top1 (CV) | 0.443 | 0.284 (tốt hơn) |
| angle_top3 (CV) | 0.676 | 0.284 (tốt hơn) |
| Parity đặc trưng | max abs err 4.5e-13 | ngưỡng < 1e-5 ✓ |
| Parity neural | max abs err 8.9e-15 | ngưỡng < 1e-9 ✓ |
| RL selector hội tụ | 94.1% | ngưỡng > 70% ✓ |

---

## 9. GHI HẠN CHẾ

- Dữ liệu train ban đầu **không có hình tròn**, nhưng code đã xử lý hình tròn (đa giác 64 cạnh nội tiếp, bin góc = 0).
- **MLP chỉ là warm-start**, không thay thế trình giải packing. Vẫn cần BLF shelf + SA + offset/metablock để tính toạ độ thực tế.
- Số liệu angle_top1 (~44%) cho thấy **không nên tin cậy tuyệt đối vào góc đơn nhất**; hãy dùng Top-3 góc làm danh sách ưu tiên trong BLF/SA.

---
