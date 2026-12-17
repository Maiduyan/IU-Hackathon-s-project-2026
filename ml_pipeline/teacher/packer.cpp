// packer.cpp — Teacher packer: Bottom-Left + 16 góc xoay + Clipper2.
//
// Ý tưởng:
//   1. Mỗi mảnh được xoay thử 16 bin (22.5°). Mỗi bản xoay được inflate
//      +1.02 mm bằng Clipper2 để kiểm tra khe >= 1 mm với mảnh khác.
//   2. Thử vài thứ tự khởi tạo (diện tích / chiều cao / chu vi), mỗi thứ tự
//      chạy Bottom-Left: thử các toạ độ x từ mép phải mảnh đã đặt, y từ mép
//      trên mảnh đã đặt, chọn (y, x) nhỏ nhất.
//   3. Chọn layout tốt nhất theo (số mảnh, diện tích dùng, bbox, chiều cao).
//
// Đây là công cụ sinh nhãn, không phải lõi thi đấu.

#include "packer.hpp"

#include <clipper2/clipper.h>

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <limits>
#include <numeric>
#include <random>
#include <string>
#include <utility>
#include <vector>

namespace teacher {

namespace {

using i64 = std::int64_t;
using Path = Clipper2Lib::Path64;
using Paths = Clipper2Lib::Paths64;
using CPoint = Clipper2Lib::Point64;
using Clock = std::chrono::steady_clock;

constexpr double kPi = 3.14159265358979323846;
constexpr i64 kScale = 1000;          // 1 mm = 1000 đơn vị
constexpr i64 kInflate = 1020;        // +1.02 mm khi đặt (an toàn hơn 1 mm)
constexpr i64 kInflateCheck = 1005;   // +1.005 mm khi hậu kiểm (tránh chạm biên)
constexpr i64 kCellUnits = 50000;     // lưới 50 mm
constexpr double kMinOverlapArea = 1.0;  // 1e-6 mm^2

struct IBox {
    i64 min_x = 0;
    i64 min_y = 0;
    i64 max_x = 0;
    i64 max_y = 0;
};

inline bool box_strict_overlap(const IBox& a, const IBox& b) {
    return a.min_x < b.max_x && b.min_x < a.max_x && a.min_y < b.max_y &&
           b.min_y < a.max_y;
}

inline IBox box_of_path(const Path& path) {
    IBox box;
    if (path.empty()) {
        return box;
    }
    box.min_x = box.max_x = path.front().x;
    box.min_y = box.max_y = path.front().y;
    for (const CPoint& p : path) {
        box.min_x = std::min(box.min_x, p.x);
        box.max_x = std::max(box.max_x, p.x);
        box.min_y = std::min(box.min_y, p.y);
        box.max_y = std::max(box.max_y, p.y);
    }
    return box;
}

inline IBox union_box(const IBox& a, const IBox& b, bool a_valid, bool b_valid) {
    if (!a_valid) {
        return b;
    }
    if (!b_valid) {
        return a;
    }
    return IBox{std::min(a.min_x, b.min_x), std::min(a.min_y, b.min_y),
                std::max(a.max_x, b.max_x), std::max(a.max_y, b.max_y)};
}

inline double path_area_signed(const Path& path) {
    if (path.size() < 3) {
        return 0.0;
    }
    double sum = 0.0;
    const std::size_t n = path.size();
    for (std::size_t i = 0; i < n; ++i) {
        const CPoint& a = path[i];
        const CPoint& b = path[(i + 1) % n];
        sum += static_cast<double>(a.x) * static_cast<double>(b.y) -
               static_cast<double>(b.x) * static_cast<double>(a.y);
    }
    return sum * 0.5;
}

inline double polygon_area_double(const std::vector<Point>& poly) {
    if (poly.size() < 3) {
        return 0.0;
    }
    double sum = 0.0;
    const std::size_t n = poly.size();
    for (std::size_t i = 0; i < n; ++i) {
        const Point& a = poly[i];
        const Point& b = poly[(i + 1) % n];
        sum += a.x * b.y - b.x * a.y;
    }
    return std::fabs(sum * 0.5);
}

inline Path translate_path(const Path& path, i64 dx, i64 dy) {
    Path out = path;
    for (CPoint& p : out) {
        p.x += dx;
        p.y += dy;
    }
    return out;
}

inline i64 round_units(double value) {
    return static_cast<i64>(std::llround(value * static_cast<double>(kScale)));
}

struct Rot {
    double angle_deg = 0.0;
    Path path;               // integer units, chưa tịnh tiến
    std::vector<Point> poly; // double mm, chưa tịnh tiến (dùng để xuất)
    Paths inflated;          // +kInflate, integer units
    Paths inflated_check;    // +kInflateCheck, dùng hậu kiểm
    IBox bbox;               // bbox của path
    IBox ibox;               // bbox của inflated
    double dmin_x = 0.0;     // bbox của poly double (mm) — dùng khi xuất
    double dmin_y = 0.0;
    double dwidth = 0.0;
    double dheight = 0.0;
    i64 width = 0;
    i64 height = 0;
    i64 area_units = 0;
};

struct Instance {
    int type_index = 0;
    int set_id = 0;
    bool is_circle = false;
    double radius = 0.0;
    double area_mm2 = 0.0;
    std::vector<Point> base;
    std::vector<Rot> rots;
    std::vector<int> rot_order;  // sắp theo chiều cao tăng dần
    std::vector<int> try_order;  // thứ tự thử khi đặt (có thể xáo nhẹ)
};

struct PlacedPiece {
    int inst = 0;
    int rot = 0;
    i64 dx = 0;
    i64 dy = 0;
    IBox bbox;
    IBox ibox;
    Paths inflated_abs;    // inflated + tịnh tiến tuyệt đối (đặt)
    Paths check_abs;       // inflated_check + tịnh tiến tuyệt đối (hậu kiểm)
};

struct Layout {
    std::vector<PlacedPiece> placed;
    double used_area = 0.0;
    i64 max_x = 0;
    i64 max_y = 0;
};

bool better_layout(const Layout& a, const Layout& b) {
    if (a.placed.size() != b.placed.size()) {
        return a.placed.size() > b.placed.size();
    }
    if (a.used_area != b.used_area) {
        return a.used_area > b.used_area;
    }
    const long double area_a = static_cast<long double>(a.max_x) * a.max_y;
    const long double area_b = static_cast<long double>(b.max_x) * b.max_y;
    if (area_a != area_b) {
        return area_a < area_b;
    }
    return a.max_y < b.max_y;
}

struct Grid {
    i64 cell = kCellUnits;
    i64 cols = 0;
    i64 rows = 0;
    std::vector<std::vector<int>> cells;
    std::vector<int> stamp;
    int stamp_id = 0;

    void reset(i64 width_units, i64 height_units, int max_items) {
        cell = kCellUnits;
        cols = std::max<i64>(1, (width_units + cell - 1) / cell);
        rows = std::max<i64>(1, (height_units + cell - 1) / cell);
        cells.assign(static_cast<std::size_t>(cols * rows), {});
        stamp.assign(static_cast<std::size_t>(max_items), 0);
        stamp_id = 0;
    }

    void add(const IBox& box, int item_id) {
        if (box.max_x < 0 || box.max_y < 0 || box.min_x > cols * cell ||
            box.min_y > rows * cell) {
            return;
        }
        const i64 cx0 = std::clamp<i64>(box.min_x / cell, 0, cols - 1);
        const i64 cx1 = std::clamp<i64>(box.max_x / cell, 0, cols - 1);
        const i64 cy0 = std::clamp<i64>(box.min_y / cell, 0, rows - 1);
        const i64 cy1 = std::clamp<i64>(box.max_y / cell, 0, rows - 1);
        for (i64 cy = cy0; cy <= cy1; ++cy) {
            for (i64 cx = cx0; cx <= cx1; ++cx) {
                cells[static_cast<std::size_t>(cy * cols + cx)].push_back(
                    item_id);
            }
        }
    }

    void query(const IBox& box, std::vector<int>& out) {
        out.clear();
        ++stamp_id;
        const i64 cx0 = std::clamp<i64>(box.min_x / cell, 0, cols - 1);
        const i64 cx1 = std::clamp<i64>(box.max_x / cell, 0, cols - 1);
        const i64 cy0 = std::clamp<i64>(box.min_y / cell, 0, rows - 1);
        const i64 cy1 = std::clamp<i64>(box.max_y / cell, 0, rows - 1);
        for (i64 cy = cy0; cy <= cy1; ++cy) {
            for (i64 cx = cx0; cx <= cx1; ++cx) {
                for (int id :
                     cells[static_cast<std::size_t>(cy * cols + cx)]) {
                    if (id >= 0 &&
                        stamp[static_cast<std::size_t>(id)] != stamp_id) {
                        stamp[static_cast<std::size_t>(id)] = stamp_id;
                        out.push_back(id);
                    }
                }
            }
        }
    }
};

inline bool paths_overlap(const Path& subject, const Paths& clips) {
    if (clips.empty()) {
        return false;
    }
    Paths subjects{subject};
    const Paths solution =
        Clipper2Lib::Intersect(subjects, clips, Clipper2Lib::FillRule::NonZero);
    double area = 0.0;
    for (const Path& path : solution) {
        area += std::fabs(Clipper2Lib::Area(path));
    }
    return area > kMinOverlapArea;
}

struct Spot {
    bool found = false;
    i64 y = 0;
    i64 x = 0;
    i64 area = std::numeric_limits<i64>::max();
    int rot = -1;
};

}  // namespace

struct Packer::Impl {
    Problem problem;
    Options options;
    std::vector<Instance> instances;
    i64 sheet_x = 0;
    i64 sheet_y = 0;
    double sheet_area_mm2 = 0.0;
    Clock::time_point start_time;

    Impl(Problem p, Options o) : problem(std::move(p)), options(o) {
        sheet_x = round_units(problem.L);
        sheet_y = round_units(problem.W);
        sheet_area_mm2 = problem.L * problem.W;
        build_instances();
    }

    double elapsed() const {
        return std::chrono::duration<double>(Clock::now() - start_time).count();
    }

    static std::vector<Point> circle_polygon(double radius, int count = 64) {
        std::vector<Point> out;
        out.reserve(static_cast<std::size_t>(count));
        for (int i = 0; i < count; ++i) {
            const double t = 2.0 * kPi * static_cast<double>(i) /
                             static_cast<double>(count);
            out.push_back(Point{radius * std::cos(t), radius * std::sin(t)});
        }
        return out;
    }

    static bool ensure_ccw(std::vector<Point>& poly) {
        if (poly.size() < 3) {
            return false;
        }
        double sum = 0.0;
        const std::size_t n = poly.size();
        for (std::size_t i = 0; i < n; ++i) {
            const Point& a = poly[i];
            const Point& b = poly[(i + 1) % n];
            sum += a.x * b.y - b.x * a.y;
        }
        if (std::fabs(sum) < 1e-12) {
            return false;
        }
        if (sum < 0.0) {
            std::reverse(poly.begin(), poly.end());
        }
        return true;
    }

    Rot make_rotation(const std::vector<Point>& base, double angle_deg,
                      int bin) {
        Rot rot;
        rot.angle_deg = angle_deg;
        const double rad = angle_deg * kPi / 180.0;
        const double c = std::cos(rad);
        const double s = std::sin(rad);

        rot.poly.reserve(base.size());
        for (const Point& p : base) {
            if (bin == 0) {
                rot.poly.push_back(p);
            } else {
                rot.poly.push_back(Point{p.x * c - p.y * s,
                                         p.x * s + p.y * c});
            }
        }

        Path path;
        path.reserve(rot.poly.size());
        for (const Point& p : rot.poly) {
            const i64 x = round_units(p.x);
            const i64 y = round_units(p.y);
            if (!path.empty() && path.back().x == x && path.back().y == y) {
                continue;
            }
            path.push_back(CPoint{x, y});
        }
        while (path.size() >= 2 && path.front().x == path.back().x &&
               path.front().y == path.back().y) {
            path.pop_back();
        }
        if (path.size() < 3) {
            return rot;
        }
        if (!Clipper2Lib::IsPositive(path)) {
            std::reverse(path.begin(), path.end());
        }

        const double signed_area = path_area_signed(path);
        if (std::fabs(signed_area) < 1.0) {
            return rot;
        }

        Paths inflate_in{path};
        Paths inflated = Clipper2Lib::InflatePaths(
            inflate_in, static_cast<double>(kInflate),
            Clipper2Lib::JoinType::Miter, Clipper2Lib::EndType::Polygon, 2.0);
        if (inflated.empty()) {
            inflated.push_back(path);
        }
        Paths inflated_check = Clipper2Lib::InflatePaths(
            inflate_in, static_cast<double>(kInflateCheck),
            Clipper2Lib::JoinType::Miter, Clipper2Lib::EndType::Polygon, 2.0);
        if (inflated_check.empty()) {
            inflated_check.push_back(path);
        }

        rot.path = std::move(path);
        rot.inflated = std::move(inflated);
        rot.inflated_check = std::move(inflated_check);
        rot.bbox = box_of_path(rot.path);
        rot.width = rot.bbox.max_x - rot.bbox.min_x;
        rot.height = rot.bbox.max_y - rot.bbox.min_y;
        rot.area_units = rot.width * rot.height;

        if (!rot.poly.empty()) {
            rot.dmin_x = rot.dmin_y = std::numeric_limits<double>::infinity();
            double dmax_x = -std::numeric_limits<double>::infinity();
            double dmax_y = -std::numeric_limits<double>::infinity();
            for (const Point& p : rot.poly) {
                rot.dmin_x = std::min(rot.dmin_x, p.x);
                rot.dmin_y = std::min(rot.dmin_y, p.y);
                dmax_x = std::max(dmax_x, p.x);
                dmax_y = std::max(dmax_y, p.y);
            }
            rot.dwidth = dmax_x - rot.dmin_x;
            rot.dheight = dmax_y - rot.dmin_y;
        }

        bool valid = false;
        for (const Path& p : rot.inflated) {
            rot.ibox = union_box(rot.ibox, box_of_path(p), valid, true);
            valid = true;
        }
        return rot;
    }

    void build_instances() {
        double set_area = 0.0;
        int pieces_per_set = 0;
        for (const PieceType& piece : problem.pieces) {
            double area = 0.0;
            if (piece.is_circle) {
                area = kPi * piece.radius * piece.radius;
            } else {
                area = polygon_area_double(piece.vertices);
            }
            set_area += area * static_cast<double>(piece.quantity);
            pieces_per_set += std::max(0, piece.quantity);
        }

        double target_area = options.fill_ratio * sheet_area_mm2;
        int reps = 1;
        if (set_area > 1e-9 && target_area > 0.0) {
            reps = static_cast<int>(
                std::ceil(target_area / set_area - 1e-9));
        }
        reps = std::max(1, reps);
        const int cap = std::max(1, options.max_instances);
        if (pieces_per_set > 0) {
            reps = std::min(reps, std::max(1, cap / pieces_per_set));
        }
        reps = std::min(reps, 40);

        for (int set_id = 0; set_id < reps; ++set_id) {
            for (int type_index = 0;
                 type_index < static_cast<int>(problem.pieces.size());
                 ++type_index) {
                const PieceType& piece =
                    problem.pieces[static_cast<std::size_t>(type_index)];
                for (int copy = 0; copy < piece.quantity; ++copy) {
                    Instance inst;
                    inst.type_index = type_index;
                    inst.set_id = set_id;
                    inst.is_circle = piece.is_circle;
                    inst.radius = piece.radius;
                    if (piece.is_circle) {
                        inst.area_mm2 = kPi * piece.radius * piece.radius;
                        inst.base = circle_polygon(piece.radius);
                    } else {
                        inst.base = piece.vertices;
                        if (!ensure_ccw(inst.base)) {
                            continue;
                        }
                        inst.area_mm2 = polygon_area_double(inst.base);
                    }
                    const int bins = piece.is_circle ? 1 : 16;
                    inst.rots.reserve(static_cast<std::size_t>(bins));
                    for (int bin = 0; bin < bins; ++bin) {
                        const double angle =
                            piece.is_circle ? 0.0 : 22.5 * bin;
                        Rot rot = make_rotation(inst.base, angle, bin);
                        if (rot.path.size() < 3) {
                            continue;
                        }
                        inst.rots.push_back(std::move(rot));
                    }
                    if (inst.rots.empty()) {
                        continue;
                    }
                    inst.rot_order.resize(inst.rots.size());
                    std::iota(inst.rot_order.begin(), inst.rot_order.end(), 0);
                    std::stable_sort(
                        inst.rot_order.begin(), inst.rot_order.end(),
                        [&inst](int a, int b) {
                            const Rot& ra = inst.rots[static_cast<std::size_t>(a)];
                            const Rot& rb = inst.rots[static_cast<std::size_t>(b)];
                            if (ra.height != rb.height) {
                                return ra.height < rb.height;
                            }
                            if (ra.area_units != rb.area_units) {
                                return ra.area_units < rb.area_units;
                            }
                            return ra.angle_deg < rb.angle_deg;
                        });

                    inst.try_order = inst.rot_order;
                    if (options.angle_diversity > 1 &&
                        inst.try_order.size() > 1) {
                        const int k = std::min<int>(
                            options.angle_diversity,
                            static_cast<int>(inst.try_order.size()));
                        // Seed tất định theo (seed, set, type, copy) để tái lập.
                        unsigned mix = options.seed * 2654435761u;
                        mix ^= static_cast<unsigned>(set_id) * 40503u;
                        mix ^= static_cast<unsigned>(type_index) * 2246822519u;
                        mix ^= static_cast<unsigned>(copy) * 3266489917u;
                        std::mt19937 rng(mix);
                        std::shuffle(inst.try_order.begin(),
                                     inst.try_order.begin() + k, rng);
                    }
                    instances.push_back(std::move(inst));
                }
            }
        }
    }
};

Packer::Packer(Problem problem, Options options)
    : impl_(std::make_unique<Impl>(std::move(problem), options)) {}

Packer::~Packer() = default;
Packer::Packer(Packer&&) noexcept = default;
Packer& Packer::operator=(Packer&&) noexcept = default;

namespace {

struct QueryScratch {
    std::vector<int> neighbors;
};

bool fits_at(const Packer::Impl& impl, const Instance& inst, const Rot& rot,
             i64 x, i64 y, const std::vector<PlacedPiece>& placed,
             Grid& grid, QueryScratch& scratch) {
    // Biên: kiểm tra trên bbox double thực sự xuất ra (đơn vị mm).
    const double out_min_x =
        static_cast<double>(x) / static_cast<double>(kScale);
    const double out_min_y =
        static_cast<double>(y) / static_cast<double>(kScale);
    if (out_min_x < 0.0 || out_min_y < 0.0) {
        return false;
    }
    if (out_min_x + rot.dwidth > impl.problem.L + 1e-9 ||
        out_min_y + rot.dheight > impl.problem.W + 1e-9) {
        return false;
    }
    if (x + rot.width > impl.sheet_x || y + rot.height > impl.sheet_y) {
        return false;
    }

    const IBox abs_box{x, y, x + rot.width, y + rot.height};
    grid.query(abs_box, scratch.neighbors);

    const i64 dx = x - rot.bbox.min_x;
    const i64 dy = y - rot.bbox.min_y;
    Path subject;
    bool subject_built = false;

    for (int id : scratch.neighbors) {
        if (id < 0 || id >= static_cast<int>(placed.size())) {
            continue;
        }
        const PlacedPiece& other = placed[static_cast<std::size_t>(id)];
        if (!box_strict_overlap(abs_box, other.ibox)) {
            continue;
        }
        if (!subject_built) {
            subject = translate_path(rot.path, dx, dy);
            subject_built = true;
        }
        if (paths_overlap(subject, other.inflated_abs)) {
            return false;
        }
    }
    (void)inst;
    return true;
}

Spot best_spot_for_piece(const Packer::Impl& impl, const Instance& inst,
                         const std::vector<i64>& xs,
                         const std::vector<i64>& ys,
                         const std::vector<PlacedPiece>& placed, Grid& grid,
                         QueryScratch& scratch, double elapsed,
                         double time_limit) {
    Spot best;
    const bool first_fit = impl.options.angle_diversity > 0;
    int rot_limit = static_cast<int>(inst.try_order.size());
    const double frac = (time_limit > 1e-9) ? (elapsed / time_limit) : 1.0;
    if (frac > 0.9) {
        rot_limit = std::min(rot_limit, 2);
    } else if (frac > 0.75) {
        rot_limit = std::min(rot_limit, 4);
    } else if (frac > 0.55) {
        rot_limit = std::min(rot_limit, 8);
    }

    for (int oi = 0; oi < rot_limit; ++oi) {
        const int rot_index = inst.try_order[static_cast<std::size_t>(oi)];
        const Rot& rot = inst.rots[static_cast<std::size_t>(rot_index)];
        if (rot.height > impl.sheet_y || rot.width > impl.sheet_x) {
            continue;
        }

        bool found_this_rotation = false;
        for (i64 y : ys) {
            if (y + rot.height > impl.sheet_y) {
                break;
            }
            for (i64 x : xs) {
                if (x + rot.width > impl.sheet_x) {
                    break;
                }
                if (!fits_at(impl, inst, rot, x, y, placed, grid, scratch)) {
                    continue;
                }
                const i64 area = rot.area_units;
                const bool better =
                    !best.found || y < best.y ||
                    (y == best.y &&
                     (x < best.x ||
                      (x == best.x && area < best.area)));
                if (better) {
                    best.found = true;
                    best.y = y;
                    best.x = x;
                    best.area = area;
                    best.rot = rot_index;
                }
                found_this_rotation = true;
                break;
            }
            if (found_this_rotation) {
                break;
            }
        }
        if (first_fit && best.found) {
            break;
        }
        if (best.found && best.y == 0 && best.x == 0) {
            break;
        }
    }
    return best;
}

Layout run_order(Packer::Impl& impl, const std::vector<int>& order,
                 Grid& grid, QueryScratch& scratch, double hard_deadline) {
    Layout layout;
    layout.placed.clear();
    layout.placed.reserve(order.size());
    grid.reset(impl.sheet_x, impl.sheet_y,
               static_cast<int>(impl.instances.size()));

    std::vector<i64> xs;
    std::vector<i64> ys;

    for (int inst_index : order) {
        if (impl.elapsed() > hard_deadline) {
            break;
        }
        const Instance& inst =
            impl.instances[static_cast<std::size_t>(inst_index)];

        xs.clear();
        ys.clear();
        xs.push_back(0);
        ys.push_back(0);
        xs.reserve(layout.placed.size() + 1);
        ys.reserve(layout.placed.size() + 1);
        for (const PlacedPiece& placed : layout.placed) {
            xs.push_back(placed.ibox.max_x);
            ys.push_back(placed.ibox.max_y);
        }
        std::sort(xs.begin(), xs.end());
        xs.erase(std::unique(xs.begin(), xs.end()), xs.end());
        std::sort(ys.begin(), ys.end());
        ys.erase(std::unique(ys.begin(), ys.end()), ys.end());

        const Spot spot = best_spot_for_piece(
            impl, inst, xs, ys, layout.placed, grid, scratch, impl.elapsed(),
            impl.options.time_limit);
        if (!spot.found) {
            continue;
        }

        const Rot& rot = inst.rots[static_cast<std::size_t>(spot.rot)];
        PlacedPiece placed;
        placed.inst = inst_index;
        placed.rot = spot.rot;
        placed.dx = spot.x - rot.bbox.min_x;
        placed.dy = spot.y - rot.bbox.min_y;
        placed.bbox = IBox{spot.x, spot.y, spot.x + rot.width,
                           spot.y + rot.height};
        placed.ibox = IBox{rot.ibox.min_x + placed.dx,
                           rot.ibox.min_y + placed.dy,
                           rot.ibox.max_x + placed.dx,
                           rot.ibox.max_y + placed.dy};
        placed.inflated_abs.clear();
        placed.inflated_abs.reserve(rot.inflated.size());
        for (const Path& p : rot.inflated) {
            placed.inflated_abs.push_back(
                translate_path(p, placed.dx, placed.dy));
        }
        placed.check_abs.clear();
        placed.check_abs.reserve(rot.inflated_check.size());
        for (const Path& p : rot.inflated_check) {
            placed.check_abs.push_back(
                translate_path(p, placed.dx, placed.dy));
        }

        grid.add(placed.ibox, static_cast<int>(layout.placed.size()));
        layout.used_area += inst.area_mm2;
        layout.max_x = std::max(layout.max_x, placed.bbox.max_x);
        layout.max_y = std::max(layout.max_y, placed.bbox.max_y);
        layout.placed.push_back(std::move(placed));
    }
    return layout;
}

std::vector<int> make_order(const Packer::Impl& impl, int strategy,
                            unsigned seed) {
    std::vector<int> order(impl.instances.size());
    std::iota(order.begin(), order.end(), 0);

    auto base_size = [&impl](int idx) {
        const Instance& inst =
            impl.instances[static_cast<std::size_t>(idx)];
        if (inst.base.empty()) {
            return 0.0;
        }
        double min_x = inst.base.front().x;
        double max_x = inst.base.front().x;
        double min_y = inst.base.front().y;
        double max_y = inst.base.front().y;
        for (const Point& p : inst.base) {
            min_x = std::min(min_x, p.x);
            max_x = std::max(max_x, p.x);
            min_y = std::min(min_y, p.y);
            max_y = std::max(max_y, p.y);
        }
        return std::max(max_x - min_x, max_y - min_y);
    };
    auto perimeter = [&impl](int idx) {
        const Instance& inst =
            impl.instances[static_cast<std::size_t>(idx)];
        double sum = 0.0;
        const std::size_t n = inst.base.size();
        for (std::size_t i = 0; i < n; ++i) {
            const Point& a = inst.base[i];
            const Point& b = inst.base[(i + 1) % n];
            sum += std::hypot(b.x - a.x, b.y - a.y);
        }
        return sum;
    };

    if (strategy == 0) {
        std::stable_sort(order.begin(), order.end(), [&impl](int a, int b) {
            return impl.instances[static_cast<std::size_t>(a)].area_mm2 >
                   impl.instances[static_cast<std::size_t>(b)].area_mm2;
        });
    } else if (strategy == 1) {
        std::stable_sort(order.begin(), order.end(),
                         [&](int a, int b) { return base_size(a) > base_size(b); });
    } else if (strategy == 2) {
        std::stable_sort(order.begin(), order.end(),
                         [&](int a, int b) { return perimeter(a) > perimeter(b); });
    } else {
        std::mt19937 rng(seed);
        std::shuffle(order.begin(), order.end(), rng);
    }
    return order;
}

bool validate_layout(const Packer::Impl& impl, const Layout& layout,
                     std::vector<std::string>& errors) {
    errors.clear();
    const int n = static_cast<int>(layout.placed.size());
    for (int i = 0; i < n; ++i) {
        const PlacedPiece& placed =
            layout.placed[static_cast<std::size_t>(i)];
        const Instance& inst =
            impl.instances[static_cast<std::size_t>(placed.inst)];
        if (placed.bbox.min_x < -1 || placed.bbox.min_y < -1 ||
            placed.bbox.max_x > impl.sheet_x + 1 ||
            placed.bbox.max_y > impl.sheet_y + 1) {
            errors.push_back(std::string("bbox ngoài biên: ") +
                             (inst.is_circle ? "circle" : "piece"));
            if (errors.size() > 20) {
                break;
            }
        }
        const Rot& rot = inst.rots[static_cast<std::size_t>(placed.rot)];
        const double expected_area = polygon_area_double(rot.poly);
        if (!inst.is_circle && inst.area_mm2 > 0.0) {
            const double rel =
                std::fabs(expected_area - inst.area_mm2) / inst.area_mm2;
            if (rel > 1e-6) {
                errors.push_back("diện tích lệch");
            }
        }
    }

    if (errors.empty()) {
        for (int i = 0; i < n && errors.size() <= 20; ++i) {
            const PlacedPiece& a =
                layout.placed[static_cast<std::size_t>(i)];
            for (int j = i + 1; j < n; ++j) {
                const PlacedPiece& b =
                    layout.placed[static_cast<std::size_t>(j)];
                if (!box_strict_overlap(a.ibox, b.bbox)) {
                    continue;
                }
                const Instance& inst_b =
                    impl.instances[static_cast<std::size_t>(b.inst)];
                const Rot& rot_b =
                    inst_b.rots[static_cast<std::size_t>(b.rot)];
                const Path original_b =
                    translate_path(rot_b.path, b.dx, b.dy);
                if (paths_overlap(original_b, a.check_abs)) {
                    errors.push_back("khe < 1 mm hoặc chồng lấn");
                    break;
                }
            }
        }
    }
    return errors.empty();
}

}  // namespace

std::vector<PlacementOut> Packer::pack(PackStats& stats) {
    Impl& impl = *impl_;
    impl.start_time = Clock::now();
    stats = PackStats{};
    stats.instances = static_cast<int>(impl.instances.size());

    const double time_limit = std::max(0.05, impl.options.time_limit);
    const double hard_deadline = time_limit;

    Grid grid;
    QueryScratch scratch;
    Layout best;
    bool has_best = false;

    const int strategy_count = 3;
    for (int strategy = 0; strategy < strategy_count; ++strategy) {
        if (strategy > 0 && impl.elapsed() >= hard_deadline * 0.95) {
            break;
        }
        std::vector<int> order =
            make_order(impl, strategy, impl.options.seed + strategy);
        Layout layout = run_order(impl, order, grid, scratch, hard_deadline);
        ++stats.strategies;
        if (!has_best || better_layout(layout, best)) {
            best = std::move(layout);
            has_best = true;
        }
    }

    std::vector<PlacementOut> output;
    output.reserve(best.placed.size());
    for (const PlacedPiece& placed : best.placed) {
        const Instance& inst =
            impl.instances[static_cast<std::size_t>(placed.inst)];
        const Rot& rot = inst.rots[static_cast<std::size_t>(placed.rot)];
        PlacementOut out;
        out.set_id = inst.set_id;
        out.piece_id = impl.problem.pieces[static_cast<std::size_t>(
                                              inst.type_index)]
                           .id;
        out.is_circle = inst.is_circle;
        out.rotation_deg = rot.angle_deg;
        const double dx_mm =
            static_cast<double>(placed.bbox.min_x) /
                static_cast<double>(kScale) -
            rot.dmin_x;
        const double dy_mm =
            static_cast<double>(placed.bbox.min_y) /
                static_cast<double>(kScale) -
            rot.dmin_y;
        if (inst.is_circle) {
            out.center_x = dx_mm;
            out.center_y = dy_mm;
        } else {
            out.vertices.reserve(rot.poly.size());
            for (const Point& p : rot.poly) {
                out.vertices.push_back(Point{p.x + dx_mm, p.y + dy_mm});
            }
        }
        output.push_back(std::move(out));
    }

    stats.placed = static_cast<int>(output.size());
    stats.used_area = best.used_area;
    stats.fill = (impl.sheet_area_mm2 > 0.0)
                     ? (best.used_area / impl.sheet_area_mm2)
                     : 0.0;
    stats.max_height = static_cast<double>(best.max_y) / kScale;
    stats.runtime_s = impl.elapsed();

    if (impl.options.validate) {
        stats.valid = validate_layout(impl, best, stats.errors);
    } else {
        stats.valid = true;
    }
    return output;
}

}  // namespace teacher
