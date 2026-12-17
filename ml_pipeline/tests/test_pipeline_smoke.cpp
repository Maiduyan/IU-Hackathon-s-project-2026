// test_pipeline_smoke.cpp — kiểm tra 3 header bàn giao dùng chung được.
//
// Pipeline: đặc trưng hình học (feature_extractor.hpp)
//        -> warm start + top-3 góc (neural_weights.hpp)
//        -> chọn toán tử RL (rl_selector.hpp)
//
// Build:
//   g++ -std=c++17 -O2 -Wall -Wextra -I.. -o test_pipeline_smoke.exe
//       test_pipeline_smoke.cpp

#include <cmath>
#include <cstdio>
#include <set>
#include <vector>

#include "feature_extractor.hpp"
#include "neural_weights.hpp"
#include "rl_selector.hpp"

namespace {

int failures = 0;

void check(bool condition, const char* message) {
    if (!condition) {
        std::printf("FAIL: %s\n", message);
        ++failures;
    }
}

mlp::PieceInput rect(double w, double h, int quantity) {
    mlp::PieceInput piece;
    piece.quantity = quantity;
    piece.vertices = {{0.0, 0.0}, {w, 0.0}, {w, h}, {0.0, h}};
    return piece;
}

mlp::PieceInput ell(double w, double h, int quantity) {
    mlp::PieceInput piece;
    piece.quantity = quantity;
    // Chữ L: hình chữ nhật lớn trừ góc dưới-phải.
    piece.vertices = {{0.0, 0.0}, {w, 0.0}, {w, h * 0.4},
                      {w * 0.4, h * 0.4}, {w * 0.4, h}, {0.0, h}};
    return piece;
}

void test_feature_to_neural() {
    std::vector<mlp::PieceInput> pieces;
    pieces.push_back(rect(800.0, 300.0, 2));
    pieces.push_back(ell(600.0, 500.0, 1));
    pieces.push_back(rect(120.0, 120.0, 3));

    const auto features = mlp::extract_features(pieces, 1500.0);
    check(features.size() == 3, "phải có 3 vector đặc trưng");
    check(features[0].size() == mlp::kNeuralInputs,
          "bản ghi đặc trưng phải có 12 phần tử");

    std::vector<mlp::NeuralFeatures> inputs;
    inputs.reserve(features.size());
    for (const auto& feature : features) {
        mlp::NeuralFeatures item;
        for (int i = 0; i < mlp::kNeuralInputs; ++i) {
            item.v[i] = feature[static_cast<std::size_t>(i)];
            check(std::isfinite(item.v[i]), "đặc trưng phải hữu hạn");
        }
        inputs.push_back(item);
    }

    const mlp::WarmStartResult result = mlp::predict_warm_start(inputs);
    check(static_cast<int>(result.order.size()) == 3, "order phải có 3 mảnh");
    check(result.top3_angles.size() == 3, "top3 phải có 3 mảnh");

    std::set<int> seen;
    for (int index : result.order) {
        check(index >= 0 && index < 3, "chỉ số order nằm trong [0,3)");
        seen.insert(index);
    }
    check(seen.size() == 3, "order phải là hoán vị");

    for (const auto& top3 : result.top3_angles) {
        std::set<int> bins;
        for (int bin : top3) {
            check(bin >= 0 && bin < mlp::kAngleBins, "bin góc nằm trong [0,16)");
            bins.insert(bin);
        }
        check(bins.size() == 3, "Top-3 góc phải khác nhau");
    }
}

void test_rl_over_warm_start() {
    mlp::DiscountedUCB1 bandit(5, 0.95, 1.0, 2026);
    std::set<int> ops;
    for (int step = 0; step < 400; ++step) {
        const int op = bandit.select_operator();
        check(op >= 0 && op < 5, "op_id nằm trong [0,5)");
        ops.insert(op);
        const double reward = (op == 2) ? 3.0 : 1.0;
        bandit.update_reward(op, reward);
    }
    check(ops.size() == 5, "RL phải thử đủ 5 toán tử");
    check(bandit.q_value(2) > bandit.q_value(0), "op thưởng cao phải có q cao");
}

}  // namespace

int main() {
    test_feature_to_neural();
    test_rl_over_warm_start();
    if (failures == 0) {
        std::printf("PIPELINE SMOKE: PASS\n");
        return 0;
    }
    std::printf("PIPELINE SMOKE: FAIL (%d)\n", failures);
    return 1;
}
