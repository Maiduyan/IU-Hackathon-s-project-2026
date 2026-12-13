// main.cpp — Điểm vào CLI: ./solver --input <in> --output <out>
#include <cstdio>
#include <cstring>
#include <string>

#include "io_json.h"
#include "solver.h"

namespace {

void print_usage(const char* exe) {
    std::fprintf(stderr,
                 "Usage: %s --input <input.json> --output <output.json>\n", exe);
}

}  // namespace

int main(int argc, char** argv) {
    std::string input_path;
    std::string output_path;

    for (int i = 1; i < argc; ++i) {
        if (std::strcmp(argv[i], "--input") == 0 && i + 1 < argc) {
            input_path = argv[++i];
        } else if (std::strcmp(argv[i], "--output") == 0 && i + 1 < argc) {
            output_path = argv[++i];
        } else {
            print_usage(argv[0]);
            return 2;
        }
    }

    if (input_path.empty() || output_path.empty()) {
        print_usage(argv[0]);
        return 2;
    }

    std::string error;
    auto problem = engine::read_input(input_path, error);
    if (!problem) {
        std::fprintf(stderr, "Invalid input: %s\n", error.c_str());
        return 1;
    }

    engine::SolverOptions options;
    const engine::Solution solution = engine::solve(*problem, options);

    if (!engine::write_output(output_path, solution, error)) {
        std::fprintf(stderr, "Cannot write output: %s\n", error.c_str());
        return 1;
    }
    return 0;
}
