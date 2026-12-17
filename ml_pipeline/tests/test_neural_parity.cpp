// test_neural_parity.cpp — kiểm tra forward pass C++ khớp fixture Python.
//
// Fixture do train_and_export.py sinh ra: đầu vào thô (12 đặc trưng) và
// đầu ra kỳ vọng (17 trị) tính bằng numpy float64. Test này chạy
// mlp::neural_forward trên cùng đầu vào và so sánh.
//
// Build:
//   g++ -std=c++17 -O2 -Wall -Wextra -I.. -o test_neural_parity.exe
//       test_neural_parity.cpp

#include <algorithm>
#include <cmath>
#include <cstdio>

#include "neural_weights.hpp"
#include "neural_fixture.hpp"

namespace {

int failures = 0;

void check(bool condition, const char* message, int index, double got,
           double expected) {
    if (!condition) {
        std::printf("FAIL [%d] %s: got=%.17g expected=%.17g\n", index, message,
                    got, expected);
        ++failures;
    }
}

}  // namespace

int main() {
    constexpr int count = neural_fixture::kCount;
    constexpr int inputs = neural_fixture::kInputs;
    constexpr int outputs = neural_fixture::kOutputs;
    static_assert(inputs == mlp::kNeuralInputs, "fixture input dim sai");
    static_assert(outputs == mlp::kNeuralOutputs, "fixture output dim sai");

    double max_abs = 0.0;
    double max_rel = 0.0;
    int worst = -1;

    for (int row = 0; row < count; ++row) {
        mlp::NeuralFeatures features;
        for (int i = 0; i < inputs; ++i) {
            features.v[i] = neural_fixture::kInputsRaw[row][i];
        }
        const auto got = mlp::neural_forward(features);
        for (int j = 0; j < outputs; ++j) {
            const double expected = neural_fixture::kExpected[row][j];
            const double diff = std::fabs(got[static_cast<std::size_t>(j)] -
                                          expected);
            const double scale = std::max(1.0, std::fabs(expected));
            if (diff > max_abs) {
                max_abs = diff;
                worst = row * outputs + j;
            }
            max_rel = std::max(max_rel, diff / scale);
            check(diff <= 1e-9 * scale, "forward lệch quá 1e-9", row * outputs + j,
                  got[static_cast<std::size_t>(j)], expected);
            if (failures > 20) {
                std::printf("NEURAL PARITY: FAIL (quá nhiều lỗi)\n");
                return 1;
            }
        }
    }

    std::printf("rows=%d outputs=%d max_abs_err=%.3e max_rel_err=%.3e "
                "worst=%d failures=%d\n",
                count, outputs, max_abs, max_rel, worst, failures);
    if (failures == 0) {
        std::printf("NEURAL PARITY: PASS\n");
        return 0;
    }
    std::printf("NEURAL PARITY: FAIL (%d)\n", failures);
    return 1;
}
