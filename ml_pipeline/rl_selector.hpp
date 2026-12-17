// rl_selector.hpp — Discounted UCB1 cho bộ điều phối toán tử SA.
//
// Header C++17 độc lập, chỉ dùng thư viện chuẩn; không cấp phát trong
// select_operator() và không truy cập mạng.
//
// Toán tử mặc định (đúng Prompt.md):
//   0: Swap ngẫu nhiên 2 mảnh.
//   1: Chèn mảnh lõm (convexity < 0.8) lên trước mảnh nhỏ.
//   2: Đổi góc xoay theo Top-3 gợi ý neural_weights.hpp.
//   3: Tinh chỉnh góc nhỏ Δθ ∈ [-3°, +3°].
//   4: Ruin & Recreate 15% mảnh ở biên phải.
//
// Reward khuyến nghị:
//   10 = phá kỷ lục toàn cục, 3 = cải thiện nghiệm hiện tại,
//    1 = SA chấp nhận, 0 = SA từ chối.

#pragma once

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <limits>
#include <random>
#include <vector>

namespace mlp {

class DiscountedUCB1 {
public:
    explicit DiscountedUCB1(int arm_count = 5, double gamma = 0.95,
                            double exploration = 1.0, unsigned seed = 0)
        : arms_(std::max(1, arm_count)),
          gamma_(std::clamp(gamma, 1e-6, 1.0)),
          exploration_(std::max(0.0, exploration)),
          rng_(seed),
          counts_(static_cast<std::size_t>(arms_), 0.0),
          rewards_(static_cast<std::size_t>(arms_), 0.0),
          total_count_(0.0) {}

    // Chọn toán tử theo Discounted UCB1. Arm chưa thử được ưu tiên.
    int select_operator() {
        if (arms_ <= 0) {
            return 0;
        }

        // Cold start: phủ đều mọi arm trước khi khai thác.
        std::vector<int> untried;
        untried.reserve(static_cast<std::size_t>(arms_));
        for (int i = 0; i < arms_; ++i) {
            if (counts_[static_cast<std::size_t>(i)] <= 0.0) {
                untried.push_back(i);
            }
        }
        if (!untried.empty()) {
            std::uniform_int_distribution<int> pick(
                0, static_cast<int>(untried.size()) - 1);
            return untried[static_cast<std::size_t>(pick(rng_))];
        }

        const double log_total = std::log(total_count_ + 1.0);
        double best_score = -std::numeric_limits<double>::infinity();
        std::vector<int> best_arms;
        best_arms.reserve(static_cast<std::size_t>(arms_));

        for (int i = 0; i < arms_; ++i) {
            const double n = counts_[static_cast<std::size_t>(i)];
            const double q = rewards_[static_cast<std::size_t>(i)] / n;
            const double bonus =
                exploration_ * std::sqrt(log_total / (n + 1e-12));
            const double score = q + bonus;
            if (score > best_score + 1e-12) {
                best_score = score;
                best_arms.clear();
                best_arms.push_back(i);
            } else if (std::fabs(score - best_score) <= 1e-12) {
                best_arms.push_back(i);
            }
        }

        if (best_arms.empty()) {
            return 0;
        }
        if (best_arms.size() == 1) {
            return best_arms.front();
        }
        std::uniform_int_distribution<int> pick(
            0, static_cast<int>(best_arms.size()) - 1);
        return best_arms[static_cast<std::size_t>(pick(rng_))];
    }

    // Cập nhật reward; mọi thống kê đều suy giảm theo gamma mỗi bước.
    void update_reward(int op_id, double reward) {
        if (op_id < 0 || op_id >= arms_) {
            return;
        }
        if (!std::isfinite(reward)) {
            return;
        }
        for (int i = 0; i < arms_; ++i) {
            counts_[static_cast<std::size_t>(i)] *= gamma_;
            rewards_[static_cast<std::size_t>(i)] *= gamma_;
        }
        total_count_ *= gamma_;
        counts_[static_cast<std::size_t>(op_id)] += 1.0;
        rewards_[static_cast<std::size_t>(op_id)] += reward;
        total_count_ += 1.0;
    }

    void reset() {
        std::fill(counts_.begin(), counts_.end(), 0.0);
        std::fill(rewards_.begin(), rewards_.end(), 0.0);
        total_count_ = 0.0;
    }

    int arm_count() const { return arms_; }
    double gamma() const { return gamma_; }
    double exploration() const { return exploration_; }
    double total_count() const { return total_count_; }
    double discounted_count(int op_id) const {
        if (op_id < 0 || op_id >= arms_) {
            return 0.0;
        }
        return counts_[static_cast<std::size_t>(op_id)];
    }
    double q_value(int op_id) const {
        if (op_id < 0 || op_id >= arms_) {
            return 0.0;
        }
        const double n = counts_[static_cast<std::size_t>(op_id)];
        return (n > 0.0) ? (rewards_[static_cast<std::size_t>(op_id)] / n)
                         : 0.0;
    }
    double ucb_score(int op_id) const {
        if (op_id < 0 || op_id >= arms_) {
            return 0.0;
        }
        const double n = counts_[static_cast<std::size_t>(op_id)];
        if (n <= 0.0) {
            return std::numeric_limits<double>::infinity();
        }
        return q_value(op_id) +
               exploration_ * std::sqrt(std::log(total_count_ + 1.0) / n);
    }

private:
    int arms_;
    double gamma_;
    double exploration_;
    std::mt19937 rng_;
    std::vector<double> counts_;
    std::vector<double> rewards_;
    double total_count_;
};

}  // namespace mlp
