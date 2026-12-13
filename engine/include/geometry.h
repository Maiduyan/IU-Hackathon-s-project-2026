// geometry.h — TV1: hợp đồng hàm hình học dùng chung cho cả nhóm.
#pragma once

#include <vector>

#include "types.h"

namespace engine {

// Diện tích đa giác (có dấu, dùng shoelace).
double signed_area(const std::vector<Point>& polygon);

// Chuẩn hoá hướng đa giác về counter-clockwise.
void make_ccw(std::vector<Point>& polygon);

// Dịch đa giác.
std::vector<Point> translate(const std::vector<Point>& polygon, double dx,
                             double dy);

// Quay quanh gốc toạ độ (độ).
std::vector<Point> rotate(const std::vector<Point>& polygon, double degrees);

// Lật đa giác qua trục tung.
std::vector<Point> mirror_x(const std::vector<Point>& polygon);

// Offset phình ra `delta` mm (dùng Clipper2, +0.5mm theo thể lệ).
std::vector<Point> offset_outward(const std::vector<Point>& polygon,
                                  double delta);

// Bounding box.
struct Bounds {
    double min_x = 0.0;
    double min_y = 0.0;
    double max_x = 0.0;
    double max_y = 0.0;
};

Bounds bounds(const std::vector<Point>& polygon);

}  // namespace engine
