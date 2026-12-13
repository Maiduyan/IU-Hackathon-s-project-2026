// solver.h — TV2: hợp đồng hàm thuật toán xếp hình.
#pragma once

#include "types.h"

namespace engine {

// Tùy chọn chạy bộ giải.
struct SolverOptions {
    double time_limit_seconds = 110.0;  // cắt cứng theo thể lệ
    bool use_metablock = true;
    bool use_annealing = true;
    unsigned seed = 0;
};

// Điểm vào chính: nhận bài toán, trả về cách đặt các mảnh.
Solution solve(const ProblemSpec& problem, const SolverOptions& options = {});

// Bước 1: Bottom-Left Fill cơ bản (luôn có kết quả hợp lệ).
Solution bottom_left_fill(const ProblemSpec& problem);

// Bước 2: đóng gói cụm 1-2 bộ lồng ngược & nhân bản dọc.
Solution pack_metablocks(const ProblemSpec& problem,
                         const Solution& baseline);

// Bước 3: Simulated Annealing + Early Stopping.
Solution optimize(const ProblemSpec& problem, Solution current,
                  const SolverOptions& options);

}  // namespace engine
