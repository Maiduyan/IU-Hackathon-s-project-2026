// packer.hpp — Teacher packer: Bottom-Left + 16 góc xoay + Clipper2.
//
// Đây là công cụ SINH NHÃN, không phải lõi thi đấu. Nó chỉ cần tạo lời giải
// hợp lệ (không chồng lấn, khe >= 1 mm, trong biên) để trích nhãn thứ tự/góc.

#pragma once

#include <memory>
#include <string>
#include <vector>

namespace teacher {

struct Point {
    double x = 0.0;
    double y = 0.0;
};

struct PieceType {
    std::string id;
    int quantity = 1;
    bool is_circle = false;
    double radius = 0.0;
    std::vector<Point> vertices;  // CCW, chỉ dùng khi không phải hình tròn
};

struct Problem {
    double L = 0.0;
    double W = 0.0;
    std::vector<PieceType> pieces;
};

struct PlacementOut {
    int set_id = 0;
    std::string piece_id;
    bool is_circle = false;
    double rotation_deg = 0.0;
    std::vector<Point> vertices;  // absolute, mm
    double center_x = 0.0;        // chỉ dùng cho hình tròn
    double center_y = 0.0;
};

struct Options {
    double time_limit = 3.0;
    double fill_ratio = 0.10;
    int max_instances = 120;
    // 0 = tắt. k > 0: xáo trộn k góc xoay thấp nhất (gần nhau) để nhãn góc
    // đa dạng hơn; vẫn giữ chất lượng xếp vì các góc này có chiều cao gần nhau.
    int angle_diversity = 0;
    unsigned seed = 0;
    bool validate = true;
    bool verbose = false;
};

struct PackStats {
    int instances = 0;
    int placed = 0;
    int strategies = 0;
    double fill = 0.0;
    double used_area = 0.0;
    double max_height = 0.0;
    double runtime_s = 0.0;
    bool valid = false;
    std::vector<std::string> errors;
};

class Packer {
public:
    Packer(Problem problem, Options options);
    ~Packer();

    Packer(Packer&&) noexcept;
    Packer& operator=(Packer&&) noexcept;
    Packer(const Packer&) = delete;
    Packer& operator=(const Packer&) = delete;

    std::vector<PlacementOut> pack(PackStats& stats);

    // Opaque implementation detail (public để free function trong .cpp dùng được).
    struct Impl;

private:
    std::unique_ptr<Impl> impl_;
};

}  // namespace teacher
