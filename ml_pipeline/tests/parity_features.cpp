// parity_features.cpp — so sánh 12 đặc trưng C++ với vector kỳ vọng từ Python.
//
// Build:
//   g++ -std=c++17 -O2 -Wall -Wextra -o parity_features.exe parity_features.cpp
// Run:
//   ./parity_features.exe

#include <cmath>
#include <cstdio>
#include <vector>

#include "../feature_extractor.hpp"
#include "fixture.hpp"

int main() {
    double max_abs = 0.0;
    double max_rel = 0.0;
    int failures = 0;
    int row_index = 0;

    for (int file_index = 0; file_index < fixture::kFileCount; ++file_index) {
        const fixture::RawFile& raw_file = fixture::kFiles[file_index];
        std::vector<mlp::PieceInput> pieces;
        pieces.reserve(static_cast<std::size_t>(raw_file.piece_count));

        for (int i = 0; i < raw_file.piece_count; ++i) {
            const fixture::RawPiece& raw_piece =
                fixture::kPieces[raw_file.piece_begin + i];
            mlp::PieceInput piece;
            piece.quantity = raw_piece.quantity;
            piece.is_circle = raw_piece.is_circle != 0;
            piece.radius = raw_piece.radius;
            if (!piece.is_circle) {
                piece.vertices.reserve(
                    static_cast<std::size_t>(raw_piece.vcount));
                for (int v = 0; v < raw_piece.vcount; ++v) {
                    const double* xy = fixture::kVertices[raw_piece.vbegin + v];
                    piece.vertices.push_back(mlp::Point{xy[0], xy[1]});
                }
            }
            pieces.push_back(std::move(piece));
        }

        const std::vector<mlp::FeatureVector> computed =
            mlp::extract_features(pieces);

        for (const mlp::FeatureVector& row : computed) {
            for (int f = 0; f < mlp::kFeatureCount; ++f) {
                const double expected =
                    fixture::kExpected[row_index][f];
                const double got = row[static_cast<std::size_t>(f)];
                const double abs_err = std::fabs(got - expected);
                const double denom =
                    std::fmax(1.0, std::fabs(expected));
                const double rel_err = abs_err / denom;
                if (abs_err > max_abs) {
                    max_abs = abs_err;
                }
                if (rel_err > max_rel) {
                    max_rel = rel_err;
                }
                if (abs_err > 1e-5) {
                    if (failures < 10) {
                        std::printf(
                            "FAIL %s row=%d feature=%d expected=%.17g "
                            "got=%.17g abs=%.3e\n",
                            raw_file.name, row_index, f, expected, got,
                            abs_err);
                    }
                    ++failures;
                }
            }
            ++row_index;
        }
    }

    std::printf("rows=%d max_abs_err=%.6e max_rel_err=%.6e failures=%d\n",
                row_index, max_abs, max_rel, failures);
    if (failures != 0) {
        std::printf("PARITY: FAIL\n");
        return 1;
    }
    std::printf("PARITY: PASS\n");
    return 0;
}
