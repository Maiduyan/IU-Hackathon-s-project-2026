// geometry.cpp — TV1: Biến đổi cứng, Clipper2 offset (+0.5mm).
#include "geometry.h"

#include <algorithm>
#include <cmath>

namespace engine {
namespace {
constexpr double kPi = 3.14159265358979323846;
}  // namespace

double signed_area(const std::vector<Point>& polygon) {
    double sum = 0.0;
    const std::size_t n = polygon.size();
    for (std::size_t i = 0; i < n; ++i) {
        const Point& a = polygon[i];
        const Point& b = polygon[(i + 1) % n];
        sum += a.x * b.y - b.x * a.y;
    }
    return sum * 0.5;
}

void make_ccw(std::vector<Point>& polygon) {
    if (signed_area(polygon) < 0.0) {
        std::reverse(polygon.begin(), polygon.end());
    }
}

std::vector<Point> translate(const std::vector<Point>& polygon, double dx,
                             double dy) {
    std::vector<Point> out = polygon;
    for (auto& p : out) {
        p.x += dx;
        p.y += dy;
    }
    return out;
}

std::vector<Point> rotate(const std::vector<Point>& polygon, double degrees) {
    const double rad = degrees * kPi / 180.0;
    const double c = std::cos(rad);
    const double s = std::sin(rad);
    std::vector<Point> out = polygon;
    for (auto& p : out) {
        const double x = p.x * c - p.y * s;
        const double y = p.x * s + p.y * c;
        p.x = x;
        p.y = y;
    }
    return out;
}

std::vector<Point> mirror_x(const std::vector<Point>& polygon) {
    std::vector<Point> out = polygon;
    for (auto& p : out) {
        p.x = -p.x;
    }
    std::reverse(out.begin(), out.end());
    return out;
}

std::vector<Point> offset_outward(const std::vector<Point>& polygon,
                                  double delta) {
    // TODO(TV1): nối Clipper2::InflatePaths với join_type = Miter, miter_limit = 2.0.
    // Hiện trả về nguyên bản để build được.
    (void)delta;
    return polygon;
}

Bounds bounds(const std::vector<Point>& polygon) {
    Bounds b;
    if (polygon.empty()) {
        return b;
    }
    b.min_x = b.max_x = polygon.front().x;
    b.min_y = b.max_y = polygon.front().y;
    for (const auto& p : polygon) {
        b.min_x = std::min(b.min_x, p.x);
        b.max_x = std::max(b.max_x, p.x);
        b.min_y = std::min(b.min_y, p.y);
        b.max_y = std::max(b.max_y, p.y);
    }
    return b;
}

}  // namespace engine
