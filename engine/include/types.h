// types.h — Cấu trúc dữ liệu chung dùng cho cả TV1 và TV2.
#pragma once

#include <string>
#include <vector>

namespace engine {

struct Point {
    double x = 0.0;
    double y = 0.0;
};

// Một mảnh cần xếp: đa giác đỉnh (theo thứ tự) + định danh.
struct PieceSpec {
    std::string id;
    std::vector<Point> polygon;
    bool can_rotate = true;
    bool can_mirror = false;
};

// Tham số bài toán đọc từ input.json.
struct ProblemSpec {
    double sheet_width = 0.0;
    double sheet_height = 0.0;
    double spacing = 0.0;   // khoảng cách tối thiểu giữa hai mảnh (mm)
    std::vector<PieceSpec> pieces;
};

// Kết quả đặt một mảnh trong output.json.
struct Placement {
    std::string id;
    std::vector<Point> polygon;  // đa giác đã biến đổi
    bool mirrored = false;
    double rotation_deg = 0.0;
};

struct Solution {
    std::vector<Placement> placements;
};

}  // namespace engine
