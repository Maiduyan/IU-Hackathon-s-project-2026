// blf.cpp — TV2: Thuật toán Bottom-Left Fill cơ bản.
#include "solver.h"

#include <algorithm>
#include <vector>

#include "geometry.h"

namespace engine {

Solution bottom_left_fill(const ProblemSpec& problem) {
    Solution solution;
    solution.placements.reserve(problem.pieces.size());

    double cursor_x = 0.0;
    double cursor_y = 0.0;
    double row_height = 0.0;

    for (const auto& piece : problem.pieces) {
        std::vector<Point> poly = piece.polygon;
        make_ccw(poly);
        const Bounds b = bounds(poly);
        const double w = b.max_x - b.min_x;
        const double h = b.max_y - b.min_y;

        // Xuống dòng khi hết chỗ theo chiều ngang.
        if (cursor_x + w > problem.sheet_width && cursor_x > 0.0) {
            cursor_x = 0.0;
            cursor_y += row_height + problem.spacing;
            row_height = 0.0;
        }

        const double dx = cursor_x - b.min_x;
        const double dy = cursor_y - b.min_y;

        Placement placement;
        placement.id = piece.id;
        placement.polygon = translate(poly, dx, dy);
        solution.placements.push_back(std::move(placement));

        cursor_x += w + problem.spacing;
        row_height = std::max(row_height, h);
    }

    return solution;
}

}  // namespace engine
