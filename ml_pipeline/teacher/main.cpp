// main.cpp — CLI teacher packer: --input <json> --output <json> [options]
//
// Input : {"L":6000,"W":1500,"pieces":[{"id","quantity","vertices"|"radius"}]}
// Output: {"placements":[{"set_id","piece_id","vertices"|"center",
//                         "rotation_deg"}], "meta":{...}}

#include "packer.hpp"

#include <nlohmann/json.hpp>

#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>

namespace {

using json = nlohmann::json;

void print_usage(const char* exe) {
    std::fprintf(
        stderr,
        "Usage: %s --input <input.json> --output <output.json>\n"
        "  [--time-limit 3.0] [--fill-ratio 0.10] [--max-instances 120]\n"
        "  [--angle-diversity 0] [--seed 0] [--no-validate] [--quiet]"
        " [--strict]\n",
        exe);
}

teacher::Problem read_problem(const std::string& path) {
    std::ifstream in(path, std::ios::binary);
    if (!in) {
        throw std::runtime_error("không mở được file: " + path);
    }
    json doc;
    try {
        doc = json::parse(in);
    } catch (const std::exception& e) {
        throw std::runtime_error(std::string("JSON lỗi: ") + e.what());
    }

    teacher::Problem problem;
    problem.L = doc.at("L").get<double>();
    problem.W = doc.at("W").get<double>();
    if (problem.L <= 0.0 || problem.W <= 0.0) {
        throw std::runtime_error("L/W phải > 0");
    }

    const auto& pieces = doc.at("pieces");
    problem.pieces.reserve(pieces.size());
    for (std::size_t i = 0; i < pieces.size(); ++i) {
        const json& raw = pieces[i];
        teacher::PieceType piece;
        piece.id = raw.value("id", "piece" + std::to_string(i));
        piece.quantity = raw.value("quantity", 1);
        if (piece.quantity <= 0) {
            throw std::runtime_error(piece.id + ": quantity phải >= 1");
        }

        const bool has_radius =
            raw.contains("radius") && !raw["radius"].is_null();
        const bool has_vertices =
            raw.contains("vertices") && !raw["vertices"].is_null();
        if (has_radius && !has_vertices) {
            piece.is_circle = true;
            piece.radius = raw.at("radius").get<double>();
            if (piece.radius <= 0.0) {
                throw std::runtime_error(piece.id + ": radius phải > 0");
            }
        } else if (has_vertices) {
            for (const json& vertex : raw.at("vertices")) {
                if (!vertex.is_array() || vertex.size() < 2) {
                    throw std::runtime_error(piece.id + ": vertex không hợp lệ");
                }
                piece.vertices.push_back(
                    teacher::Point{vertex.at(0).get<double>(),
                                   vertex.at(1).get<double>()});
            }
            if (piece.vertices.size() < 3) {
                throw std::runtime_error(piece.id + ": cần >= 3 đỉnh");
            }
        } else {
            throw std::runtime_error(piece.id + ": thiếu vertices/radius");
        }
        problem.pieces.push_back(std::move(piece));
    }
    if (problem.pieces.empty()) {
        throw std::runtime_error("pieces rỗng");
    }
    return problem;
}

json to_json(const std::vector<teacher::PlacementOut>& placements,
             const teacher::PackStats& stats,
             const teacher::Options& options) {
    json out;
    out["placements"] = json::array();
    for (const teacher::PlacementOut& placement : placements) {
        json item;
        item["set_id"] = placement.set_id;
        item["piece_id"] = placement.piece_id;
        item["rotation_deg"] = placement.rotation_deg;
        if (placement.is_circle) {
            item["center"] = json::array(
                {placement.center_x, placement.center_y});
        } else {
            json vertices = json::array();
            for (const teacher::Point& p : placement.vertices) {
                vertices.push_back(json::array({p.x, p.y}));
            }
            item["vertices"] = std::move(vertices);
        }
        out["placements"].push_back(std::move(item));
    }

    json meta;
    meta["instances"] = stats.instances;
    meta["placed"] = stats.placed;
    meta["strategies"] = stats.strategies;
    meta["fill"] = stats.fill;
    meta["used_area"] = stats.used_area;
    meta["max_height"] = stats.max_height;
    meta["runtime_s"] = stats.runtime_s;
    meta["valid"] = stats.valid;
    meta["errors"] = stats.errors;
    meta["fill_ratio"] = options.fill_ratio;
    meta["time_limit"] = options.time_limit;
    meta["angle_diversity"] = options.angle_diversity;
    meta["seed"] = options.seed;
    out["meta"] = std::move(meta);
    return out;
}

}  // namespace

int main(int argc, char** argv) {
    std::string input_path;
    std::string output_path;
    teacher::Options options;
    bool quiet = false;
    bool strict = false;

    for (int i = 1; i < argc; ++i) {
        const char* arg = argv[i];
        auto next_value = [&](const char* name) -> std::string {
            if (i + 1 >= argc) {
                throw std::runtime_error(std::string(name) + " thiếu giá trị");
            }
            return argv[++i];
        };
        try {
            if (std::strcmp(arg, "--input") == 0) {
                input_path = next_value("--input");
            } else if (std::strcmp(arg, "--output") == 0) {
                output_path = next_value("--output");
            } else if (std::strcmp(arg, "--time-limit") == 0) {
                options.time_limit = std::stod(next_value("--time-limit"));
            } else if (std::strcmp(arg, "--fill-ratio") == 0) {
                options.fill_ratio = std::stod(next_value("--fill-ratio"));
            } else if (std::strcmp(arg, "--max-instances") == 0) {
                options.max_instances = std::stoi(next_value("--max-instances"));
            } else if (std::strcmp(arg, "--angle-diversity") == 0) {
                options.angle_diversity =
                    std::stoi(next_value("--angle-diversity"));
            } else if (std::strcmp(arg, "--seed") == 0) {
                options.seed = static_cast<unsigned>(
                    std::stoul(next_value("--seed")));
            } else if (std::strcmp(arg, "--no-validate") == 0) {
                options.validate = false;
            } else if (std::strcmp(arg, "--quiet") == 0) {
                quiet = true;
            } else if (std::strcmp(arg, "--verbose") == 0) {
                options.verbose = true;
            } else if (std::strcmp(arg, "--strict") == 0) {
                strict = true;
            } else if (std::strcmp(arg, "--help") == 0 ||
                       std::strcmp(arg, "-h") == 0) {
                print_usage(argv[0]);
                return 0;
            } else {
                print_usage(argv[0]);
                return 2;
            }
        } catch (const std::exception& e) {
            std::fprintf(stderr, "Lỗi tham số: %s\n", e.what());
            return 2;
        }
    }

    if (input_path.empty() || output_path.empty()) {
        print_usage(argv[0]);
        return 2;
    }

    try {
        teacher::Problem problem = read_problem(input_path);
        teacher::Packer packer(std::move(problem), options);
        teacher::PackStats stats;
        const std::vector<teacher::PlacementOut> placements =
            packer.pack(stats);

        const json doc = to_json(placements, stats, options);
        const std::filesystem::path out_path(output_path);
        if (out_path.has_parent_path()) {
            std::error_code ec;
            std::filesystem::create_directories(out_path.parent_path(), ec);
        }
        std::ofstream out(output_path, std::ios::binary | std::ios::trunc);
        if (!out) {
            throw std::runtime_error("không ghi được: " + output_path);
        }
        out << doc.dump();
        out.close();

        if (!quiet) {
            std::printf(
                "placed=%d/%d strategies=%d fill=%.3f used=%.0fmm2 "
                "max_y=%.1fmm time=%.3fs valid=%s\n",
                stats.placed, stats.instances, stats.strategies, stats.fill,
                stats.used_area, stats.max_height, stats.runtime_s,
                stats.valid ? "yes" : "NO");
            for (const std::string& error : stats.errors) {
                std::fprintf(stderr, "  ! %s\n", error.c_str());
            }
        }
        if (strict && !stats.valid) {
            return 3;
        }
        return 0;
    } catch (const std::exception& e) {
        std::fprintf(stderr, "teacher: %s\n", e.what());
        return 1;
    }
}
