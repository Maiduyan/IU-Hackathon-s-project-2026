// rl_selector.hpp — Discounted UCB1 và LinUCB cho bộ điều phối toán tử SA.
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
#include <numeric>
#include <random>
#include <vector>

namespace mlp {

// ============================================================================
// Discounted UCB1 (không ngữ cảnh, giữ lại cho tương thích)
// ============================================================================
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

    int select_operator() {
        if (arms_ <= 0) {
            return 0;
        }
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
        if (best_arms.empty()) return 0;
        if (best_arms.size() == 1) return best_arms.front();
        std::uniform_int_distribution<int> pick(
            0, static_cast<int>(best_arms.size() - 1));
        return best_arms[static_cast<std::size_t>(pick(rng_))];
    }

    void update_reward(int op_id, double reward) {
        if (op_id < 0 || op_id >= arms_) return;
        if (!std::isfinite(reward)) return;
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

private:
    int arms_;
    double gamma_;
    double exploration_;
    std::mt19937 rng_;
    std::vector<double> counts_;
    std::vector<double> rewards_;
    double total_count_;
};


// ============================================================================
// LinUCB (có ngữ cảnh) — thay thế DiscountedUCB1 cho bộ điều phối toán tử SA.
// Context (d=7):
//   0: thời gian còn lại / tổng thời gian (0-1)
//   1: số bộ đã hoàn thành / n_ub (0-1)
//   2: tỷ lệ mảnh đã đặt trong bộ hiện tại (0-1)
//   3: khoảng trống bên phải ((L - max_x) / L, 0-1)
//   4: nhiệt độ SA (log-scale, 0-1)
//   5: số lần lặp SA (log-scale, 0-1)
//   6: tỷ lệ bộ tốt nhất / n_ub (0-1)
// ============================================================================
class LinUCB {
public:
    LinUCB(int arm_count, int context_dim, double alpha, unsigned seed)
        : arms_(std::max(1, arm_count)),
          d_(std::max(1, context_dim)),
          alpha_(std::max(0.0, alpha)),
          rng_(seed),
          A_(static_cast<std::size_t>(arms_),
             std::vector<std::vector<double>>(
                 static_cast<std::size_t>(d_),
                 std::vector<double>(static_cast<std::size_t>(d_), 0.0))),
          b_(static_cast<std::size_t>(arms_),
             std::vector<double>(static_cast<std::size_t>(d_), 0.0)),
          theta_(static_cast<std::size_t>(arms_),
                 std::vector<double>(static_cast<std::size_t>(d_), 0.0)) {
        for (int a = 0; a < arms_; ++a) {
            for (int i = 0; i < d_; ++i) {
                A_[static_cast<std::size_t>(a)][static_cast<std::size_t>(i)]
                    [static_cast<std::size_t>(i)] = 1.0;
            }
        }
    }

    int select_operator(const std::vector<double>& context) {
        if (arms_ <= 0) return 0;
        if (static_cast<int>(context.size()) != d_) return 0;

        std::vector<int> untried;
        untried.reserve(static_cast<std::size_t>(arms_));
        for (int a = 0; a < arms_; ++a) {
            bool used = false;
            for (int i = 0; i < d_; ++i) {
                if (b_[static_cast<std::size_t>(a)][static_cast<std::size_t>(i)] != 0.0) {
                    used = true;
                    break;
                }
            }
            if (!used) untried.push_back(a);
        }
        if (!untried.empty()) {
            std::uniform_int_distribution<int> pick(
                0, static_cast<int>(untried.size()) - 1);
            return untried[static_cast<std::size_t>(pick(rng_))];
        }

        double best_score = -std::numeric_limits<double>::infinity();
        int best_arm = 0;
        std::vector<int> best_arms;
        best_arms.reserve(static_cast<std::size_t>(arms_));

        for (int a = 0; a < arms_; ++a) {
            double mean = 0.0;
            for (int i = 0; i < d_; ++i) {
                mean += context[static_cast<std::size_t>(i)] *
                        theta_[static_cast<std::size_t>(a)][static_cast<std::size_t>(i)];
            }

            double var = 0.0;
            for (int i = 0; i < d_; ++i) {
                double ti = theta_[static_cast<std::size_t>(a)][static_cast<std::size_t>(i)];
                var += context[static_cast<std::size_t>(i)] * context[static_cast<std::size_t>(i)] * ti * ti;
            }
            var = std::max(var, 1e-12);

            double score = mean + alpha_ * std::sqrt(var);

            if (score > best_score + 1e-12) {
                best_score = score;
                best_arms.clear();
                best_arms.push_back(a);
            } else if (std::fabs(score - best_score) <= 1e-12) {
                best_arms.push_back(a);
            }
        }

        if (best_arms.empty()) return 0;
        if (best_arms.size() == 1) return best_arms.front();
        std::uniform_int_distribution<int> pick(
            0, static_cast<int>(best_arms.size() - 1));
        return best_arms[static_cast<std::size_t>(pick(rng_))];
    }

    void update_reward(int op_id, double reward,
                       const std::vector<double>& context) {
        if (op_id < 0 || op_id >= arms_) return;
        if (!std::isfinite(reward)) return;
        if (static_cast<int>(context.size()) != d_) return;

        auto& A = A_[static_cast<std::size_t>(op_id)];
        auto& b = b_[static_cast<std::size_t>(op_id)];

        for (int i = 0; i < d_; ++i) {
            double ci = context[static_cast<std::size_t>(i)];
            for (int j = 0; j < d_; ++j) {
                A[static_cast<std::size_t>(i)][static_cast<std::size_t>(j)] +=
                    ci * context[static_cast<std::size_t>(j)];
            }
            b[static_cast<std::size_t>(i)] += reward * ci;
        }

        solve_linear(A, b, theta_[static_cast<std::size_t>(op_id)]);
    }

    void reset() {
        for (int a = 0; a < arms_; ++a) {
            for (int i = 0; i < d_; ++i) {
                for (int j = 0; j < d_; ++j) {
                    A_[static_cast<std::size_t>(a)][static_cast<std::size_t>(i)]
                        [static_cast<std::size_t>(j)] = 0.0;
                }
                A_[static_cast<std::size_t>(a)][static_cast<std::size_t>(i)]
                    [static_cast<std::size_t>(i)] = 1.0;
                b_[static_cast<std::size_t>(a)][static_cast<std::size_t>(i)] = 0.0;
                theta_[static_cast<std::size_t>(a)][static_cast<std::size_t>(i)] = 0.0;
            }
        }
    }

    int arm_count() const { return arms_; }
    int context_dim() const { return d_; }

private:
    static void solve_linear(std::vector<std::vector<double>>& A,
                              const std::vector<double>& b,
                              std::vector<double>& x) {
        int n = static_cast<int>(b.size());
        x.assign(static_cast<std::size_t>(n), 0.0);

        std::vector<std::vector<double>> M(
            static_cast<std::size_t>(n),
            std::vector<double>(static_cast<std::size_t>(n + 1), 0.0));
        for (int i = 0; i < n; ++i) {
            for (int j = 0; j < n; ++j) {
                M[static_cast<std::size_t>(i)][static_cast<std::size_t>(j)] =
                    A[static_cast<std::size_t>(i)][static_cast<std::size_t>(j)];
            }
            M[static_cast<std::size_t>(i)][static_cast<std::size_t>(n)] = b[static_cast<std::size_t>(i)];
        }

        for (int col = 0; col < n; ++col) {
            int pivot = col;
            double max_val = std::fabs(M[static_cast<std::size_t>(col)][static_cast<std::size_t>(col)]);
            for (int row = col + 1; row < n; ++row) {
                double val = std::fabs(M[static_cast<std::size_t>(row)][static_cast<std::size_t>(col)]);
                if (val > max_val) {
                    max_val = val;
                    pivot = row;
                }
            }
            if (max_val < 1e-12) continue;

            if (pivot != col) {
                M[static_cast<std::size_t>(col)].swap(M[static_cast<std::size_t>(pivot)]);
            }

            double piv = M[static_cast<std::size_t>(col)][static_cast<std::size_t>(col)];
            for (int row = col + 1; row < n; ++row) {
                double factor = M[static_cast<std::size_t>(row)][static_cast<std::size_t>(col)] / piv;
                for (int k = col; k <= n; ++k) {
                    M[static_cast<std::size_t>(row)][static_cast<std::size_t>(k)] -=
                        factor * M[static_cast<std::size_t>(col)][static_cast<std::size_t>(k)];
                }
            }
        }

        for (int i = n - 1; i >= 0; --i) {
            double sum = M[static_cast<std::size_t>(i)][static_cast<std::size_t>(n)];
            for (int j = i + 1; j < n; ++j) {
                sum -= M[static_cast<std::size_t>(i)][static_cast<std::size_t>(j)] *
                       x[static_cast<std::size_t>(j)];
            }
            double diag = M[static_cast<std::size_t>(i)][static_cast<std::size_t>(i)];
            x[static_cast<std::size_t>(i)] = (std::fabs(diag) > 1e-12) ? sum / diag : 0.0;
        }
    }

private:
    int arms_;
    int d_;
    double alpha_;
    std::mt19937 rng_;
    std::vector<std::vector<std::vector<double>>> A_;
    std::vector<std::vector<double>> b_;
    std::vector<std::vector<double>> theta_;
};

}  // namespace mlp
