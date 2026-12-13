// io_json.cpp — TV1: Parse JSON, kiểm tra Fail-Fast (< 1ms).
#include "io_json.h"

#include <fstream>
#include <nlohmann/json.hpp>

namespace engine {
namespace {

using json = nlohmann::json;

std::vector<Point> parse_points(const json& arr) {
    std::vector<Point> points;
    points.reserve(arr.size());
    for (const auto& p : arr) {
        points.push_back(Point{p.at(0).get<double>(), p.at(1).get<double>()});
    }
    return points;
}

}  // namespace

std::optional<ProblemSpec> read_input(const std::filesystem::path& path,
                                      std::string& error) {
    std::ifstream in(path, std::ios::binary);
    if (!in) {
        error = "không mở được file: " + path.string();
        return std::nullopt;
    }

    json doc;
    try {
        doc = json::parse(in, nullptr, /*allow_exceptions=*/true);
    } catch (const std::exception& e) {
        error = std::string("JSON lỗi cú pháp: ") + e.what();
        return std::nullopt;
    }

    try {
        ProblemSpec problem;
        const auto& sheet = doc.at("sheet");
        problem.sheet_width = sheet.at("width").get<double>();
        problem.sheet_height = sheet.at("height").get<double>();
        problem.spacing = sheet.value("spacing", 0.0);

        for (const auto& piece : doc.at("pieces")) {
            PieceSpec spec;
            spec.id = piece.value("id", std::string{});
            spec.polygon = parse_points(piece.at("polygon"));
            spec.can_rotate = piece.value("can_rotate", true);
            spec.can_mirror = piece.value("can_mirror", false);
            problem.pieces.push_back(std::move(spec));
        }
        return problem;
    } catch (const std::exception& e) {
        error = std::string("thiếu trường bắt buộc: ") + e.what();
        return std::nullopt;
    }
}

bool write_output(const std::filesystem::path& path, const Solution& solution,
                  std::string& error) {
    json doc;
    doc["placements"] = json::array();
    for (const auto& p : solution.placements) {
        json item;
        item["id"] = p.id;
        item["mirrored"] = p.mirrored;
        item["rotation_deg"] = p.rotation_deg;
        item["polygon"] = json::array();
        for (const auto& pt : p.polygon) {
            item["polygon"].push_back({pt.x, pt.y});
        }
        doc["placements"].push_back(std::move(item));
    }

    std::ofstream out(path, std::ios::binary | std::ios::trunc);
    if (!out) {
        error = "không ghi được file: " + path.string();
        return false;
    }
    out << doc.dump();
    return static_cast<bool>(out);
}

}  // namespace engine
