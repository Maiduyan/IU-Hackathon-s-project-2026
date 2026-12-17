// test_rl_selector.cpp — unit test Discounted UCB1.
// Build: g++ -std=c++17 -O2 -Wall -Wextra -o test_rl_selector.exe test_rl_selector.cpp

#include <array>
#include <cmath>
#include <cstdio>
#include <set>
#include <vector>

#include "../rl_selector.hpp"

namespace {

int failures = 0;

void check(bool condition, const char* message) {
    if (!condition) {
        std::printf("FAIL: %s\n", message);
        ++failures;
    }
}

void test_cold_start() {
    mlp::DiscountedUCB1 bandit(5, 0.95, 1.0, 7);
    std::set<int> seen;
    for (int i = 0; i < 5; ++i) {
        const int op = bandit.select_operator();
        seen.insert(op);
        bandit.update_reward(op, 0.0);
    }
    check(seen.size() == 5, "cold start phải phủ đủ 5 toán tử");
    check(bandit.total_count() > 0.0, "total_count phải > 0");
}

void test_discount() {
    mlp::DiscountedUCB1 bandit(3, 0.5, 1.0, 1);
    bandit.update_reward(0, 1.0);
    check(std::fabs(bandit.discounted_count(0) - 1.0) < 1e-12,
          "count arm0 sau update = 1");
    bandit.update_reward(1, 3.0);
    check(std::fabs(bandit.discounted_count(0) - 0.5) < 1e-12,
          "count arm0 phải decay theo gamma");
    check(std::fabs(bandit.discounted_count(1) - 1.0) < 1e-12,
          "count arm1 sau update = 1");
    check(std::fabs(bandit.total_count() - 1.5) < 1e-12,
          "total_count = 0.5 + 1");
    check(std::fabs(bandit.q_value(0) - 1.0) < 1e-12,
          "q_value arm0 giữ nguyên khi cả reward và count cùng decay");
}

void test_convergence() {
    mlp::DiscountedUCB1 bandit(5, 0.95, 1.0, 42);
    const std::array<double, 5> rewards{0.0, 1.0, 3.0, 10.0, 0.0};
    std::array<int, 5> picks{0, 0, 0, 0, 0};
    constexpr int kIters = 4000;
    constexpr int kWindow = 1000;
    for (int i = 0; i < kIters; ++i) {
        const int op = bandit.select_operator();
        if (i >= kIters - kWindow) {
            ++picks[static_cast<std::size_t>(op)];
        }
        bandit.update_reward(op, rewards[static_cast<std::size_t>(op)]);
    }
    const double best_ratio =
        static_cast<double>(picks[3]) / static_cast<double>(kWindow);
    std::printf("convergence: picks=%d/%d best_ratio=%.3f\n", picks[3],
                kWindow, best_ratio);
    check(best_ratio > 0.70, "UCB1 phải hội tụ về toán tử thưởng cao");
}

void test_determinism() {
    mlp::DiscountedUCB1 a(5, 0.95, 1.0, 123);
    mlp::DiscountedUCB1 b(5, 0.95, 1.0, 123);
    for (int i = 0; i < 200; ++i) {
        const int op_a = a.select_operator();
        const int op_b = b.select_operator();
        check(op_a == op_b, "cùng seed phải cho cùng chuỗi lựa chọn");
        a.update_reward(op_a, 1.0);
        b.update_reward(op_b, 1.0);
    }
}

void test_invalid_reward() {
    mlp::DiscountedUCB1 bandit(5, 0.95, 1.0, 0);
    bandit.update_reward(-1, 10.0);
    bandit.update_reward(99, 10.0);
    bandit.update_reward(0, std::nan(""));
    check(bandit.total_count() == 0.0, "reward/id không hợp lệ phải bị bỏ qua");
}

}  // namespace

int main() {
    test_cold_start();
    test_discount();
    test_convergence();
    test_determinism();
    test_invalid_reward();

    if (failures == 0) {
        std::printf("RL SELECTOR: PASS\n");
        return 0;
    }
    std::printf("RL SELECTOR: FAIL (%d)\n", failures);
    return 1;
}
