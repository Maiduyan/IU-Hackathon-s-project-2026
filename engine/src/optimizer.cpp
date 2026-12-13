// optimizer.cpp — TV2: Simulated Annealing + Early Stopping (cắt cứng 110s).
#include "solver.h"

#include <utility>

namespace engine {

Solution optimize(const ProblemSpec& problem, Solution current,
                  const SolverOptions& options) {
    // TODO(TV2): vòng lặp SA trên thứ tự mảnh + góc quay, dừng sớm khi
    // không cải thiện trong N vòng hoặc khi chạm time_limit_seconds.
    (void)problem;
    (void)options;
    return current;
}

Solution solve(const ProblemSpec& problem, const SolverOptions& options) {
    Solution baseline = bottom_left_fill(problem);

    if (options.use_metablock) {
        baseline = pack_metablocks(problem, baseline);
    }
    if (options.use_annealing) {
        baseline = optimize(problem, std::move(baseline), options);
    }
    return baseline;
}

}  // namespace engine
