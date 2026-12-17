// feature_extractor.hpp — 12 đặc trưng hình học bất biến tịnh tiến.
//
// Header C++17 độc lập, chỉ dùng thư viện chuẩn. Thuật toán khớp 1-1 với
// ml_pipeline/features.py để bảo đảm parity (sai số < 1e-5).
//
// Hình tròn: vertex_count = 64, OBB = 2r x 2r.

#pragma once

#include <algorithm>
#include <array>
#include <cmath>
#include <limits>
#include <vector>

namespace mlp {

constexpr int kFeatureCount = 12;
constexpr int kCircleVertexCount = 64;
constexpr double kPi = 3.14159265358979323846;

struct Point {
    double x = 0.0;
    double y = 0.0;
};

struct PieceInput {
    int quantity = 1;
    bool is_circle = false;
    double radius = 0.0;
    std::vector<Point> vertices;
};

using FeatureVector = std::array<double, kFeatureCount>;

inline double signed_area(const std::vector<Point>& polygon) {
    const std::size_t n = polygon.size();
    if (n < 3) {
        return 0.0;
    }
    double total = 0.0;
    for (std::size_t i = 0; i < n; ++i) {
        const Point& a = polygon[i];
        const Point& b = polygon[(i + 1) % n];
        total += a.x * b.y - b.x * a.y;
    }
    return total * 0.5;
}

inline double polygon_area(const std::vector<Point>& polygon) {
    return std::fabs(signed_area(polygon));
}

inline double perimeter(const std::vector<Point>& polygon) {
    const std::size_t n = polygon.size();
    if (n < 2) {
        return 0.0;
    }
    double total = 0.0;
    for (std::size_t i = 0; i < n; ++i) {
        const Point& a = polygon[i];
        const Point& b = polygon[(i + 1) % n];
        total += std::hypot(b.x - a.x, b.y - a.y);
    }
    return total;
}

inline double cross3(const Point& o, const Point& a, const Point& b) {
    return (a.x - o.x) * (b.y - o.y) - (a.y - o.y) * (b.x - o.x);
}

// Andrew monotone chain; bỏ đỉnh trùng và đỉnh thẳng hàng (cross <= 0).
// Kết quả CCW, bắt đầu từ đỉnh nhỏ nhất theo (x, y).
inline std::vector<Point> convex_hull(std::vector<Point> points) {
    std::sort(points.begin(), points.end(), [](const Point& a, const Point& b) {
        if (a.x != b.x) {
            return a.x < b.x;
        }
        return a.y < b.y;
    });
    points.erase(std::unique(points.begin(), points.end(),
                             [](const Point& a, const Point& b) {
                                 return a.x == b.x && a.y == b.y;
                             }),
                 points.end());

    if (points.size() <= 2) {
        return points;
    }

    std::vector<Point> lower;
    for (const Point& p : points) {
        while (lower.size() >= 2 &&
               cross3(lower[lower.size() - 2], lower.back(), p) <= 0.0) {
            lower.pop_back();
        }
        lower.push_back(p);
    }

    std::vector<Point> upper;
    for (auto it = points.rbegin(); it != points.rend(); ++it) {
        while (upper.size() >= 2 &&
               cross3(upper[upper.size() - 2], upper.back(), *it) <= 0.0) {
            upper.pop_back();
        }
        upper.push_back(*it);
    }

    lower.pop_back();
    upper.pop_back();
    lower.insert(lower.end(), upper.begin(), upper.end());
    return lower;
}

// OBB diện tích nhỏ nhất; duyệt mọi cạnh hull theo thứ tự CCW,
// giữ ứng viên đầu tiên khi diện tích bằng nhau.
inline void min_area_obb(const std::vector<Point>& hull, double& out_w,
                         double& out_h) {
    out_w = 0.0;
    out_h = 0.0;
    const std::size_t n = hull.size();
    if (n < 3) {
        if (n == 0) {
            return;
        }
        double min_x = hull[0].x;
        double max_x = hull[0].x;
        double min_y = hull[0].y;
        double max_y = hull[0].y;
        for (const Point& p : hull) {
            min_x = std::min(min_x, p.x);
            max_x = std::max(max_x, p.x);
            min_y = std::min(min_y, p.y);
            max_y = std::max(max_y, p.y);
        }
        out_w = max_x - min_x;
        out_h = max_y - min_y;
        return;
    }

    double best_area = std::numeric_limits<double>::infinity();
    for (std::size_t i = 0; i < n; ++i) {
        const Point& a = hull[i];
        const Point& b = hull[(i + 1) % n];
        const double ex = b.x - a.x;
        const double ey = b.y - a.y;
        const double len = std::hypot(ex, ey);
        if (len <= 1e-12) {
            continue;
        }
        const double ux = ex / len;
        const double uy = ey / len;
        const double vx = -uy;
        const double vy = ux;

        double umin = std::numeric_limits<double>::infinity();
        double umax = -std::numeric_limits<double>::infinity();
        double vmin = std::numeric_limits<double>::infinity();
        double vmax = -std::numeric_limits<double>::infinity();
        for (const Point& p : hull) {
            const double pu = p.x * ux + p.y * uy;
            const double pv = p.x * vx + p.y * vy;
            umin = std::min(umin, pu);
            umax = std::max(umax, pu);
            vmin = std::min(vmin, pv);
            vmax = std::max(vmax, pv);
        }

        const double w = umax - umin;
        const double h = vmax - vmin;
        const double area = w * h;
        if (area < best_area) {
            best_area = area;
            out_w = w;
            out_h = h;
        }
    }
}

// Trả về (area, perimeter, obb_w, obb_h, convexity).
inline void piece_shape_stats(const PieceInput& piece, double& area,
                              double& per, double& obb_w, double& obb_h,
                              double& convexity) {
    if (piece.is_circle) {
        const double r = piece.radius;
        area = kPi * r * r;
        per = 2.0 * kPi * r;
        obb_w = 2.0 * r;
        obb_h = 2.0 * r;
        convexity = 1.0;
        return;
    }

    area = polygon_area(piece.vertices);
    per = perimeter(piece.vertices);
    const std::vector<Point> hull = convex_hull(piece.vertices);
    const double hull_area = polygon_area(hull);
    min_area_obb(hull, obb_w, obb_h);
    convexity = (hull_area > 0.0) ? (area / hull_area) : 0.0;
}

inline std::vector<FeatureVector> extract_features(
    const std::vector<PieceInput>& pieces, double strip_width = 1500.0) {
    std::vector<FeatureVector> result(pieces.size());

    double total_set_area = 0.0;
    for (const PieceInput& piece : pieces) {
        double area = 0.0;
        double per = 0.0;
        double obb_w = 0.0;
        double obb_h = 0.0;
        double convexity = 0.0;
        piece_shape_stats(piece, area, per, obb_w, obb_h, convexity);
        total_set_area += area * static_cast<double>(piece.quantity);
    }

    for (std::size_t idx = 0; idx < pieces.size(); ++idx) {
        const PieceInput& piece = pieces[idx];
        double area = 0.0;
        double per = 0.0;
        double obb_w = 0.0;
        double obb_h = 0.0;
        double convexity = 0.0;
        piece_shape_stats(piece, area, per, obb_w, obb_h, convexity);

        const double quantity = static_cast<double>(piece.quantity);
        const double obb_area = obb_w * obb_h;
        const double rectangularity = (obb_area > 0.0) ? (area / obb_area) : 0.0;
        const double smallest = std::min(obb_w, obb_h);
        const double aspect_ratio =
            (smallest > 0.0) ? (std::max(obb_w, obb_h) / smallest) : 0.0;
        const double compactness =
            (per > 0.0) ? (4.0 * kPi * area / (per * per)) : 0.0;
        const double rel_area =
            (total_set_area > 0.0) ? (area / total_set_area) : 0.0;
        const double strip_ratio = std::max(obb_w, obb_h) / strip_width;
        const double vertex_count =
            piece.is_circle ? static_cast<double>(kCircleVertexCount)
                            : static_cast<double>(piece.vertices.size());

        result[idx] = {area,
                       per,
                       obb_w,
                       obb_h,
                       rectangularity,
                       convexity,
                       aspect_ratio,
                       compactness,
                       vertex_count,
                       rel_area,
                       quantity,
                       strip_ratio};
    }

    return result;
}

}  // namespace mlp
