#pragma once

#include "feature_extractor.hpp"
#include "neural_weights.hpp"
#include "types.h"
#include <array>
#include <cmath>
#include <vector>

namespace nest {

struct PieceGuidance {
  std::vector<int> type_order;                  // type indices sorted by neural priority (high -> low)
  std::vector<double> convexity;                // per-type convexity in [0, 1]
  std::vector<std::array<double, 3>> top3_rad;  // per-type top-3 predicted angles (radians)
};

inline PieceGuidance compute_ml_guidance(const Problem& p) {
  PieceGuidance g;
  const size_t n = p.types.size();
  if (n == 0) return g;

  std::vector<mlp::PieceInput> inputs(n);
  for (size_t i = 0; i < n; ++i) {
    const auto& t = p.types[i];
    inputs[i].quantity = t.quantity;
    inputs[i].is_circle = t.circle;
    inputs[i].radius = t.radius;
    if (!t.circle) {
      inputs[i].vertices.reserve(t.vertices.size());
      for (const auto& v : t.vertices) {
        inputs[i].vertices.push_back({v.x, v.y});
      }
    }
  }

  const double strip_w = (p.W > 1e-6) ? p.W : 1500.0;
  auto feats = mlp::extract_features(inputs, strip_w);

  std::vector<mlp::NeuralFeatures> nf(n);
  g.convexity.resize(n, 1.0);
  for (size_t i = 0; i < n; ++i) {
    g.convexity[i] = feats[i][5];
    for (int k = 0; k < mlp::kNeuralInputs; ++k) {
      nf[i].v[k] = feats[i][k];
    }
  }

  auto warm = mlp::predict_warm_start(nf);
  g.type_order = std::move(warm.order);
  g.top3_rad.resize(n);
  const double bin_rad = (2.0 * std::acos(-1.0)) / static_cast<double>(mlp::kAngleBins);
  for (size_t i = 0; i < n; ++i) {
    for (int j = 0; j < 3; ++j) {
      g.top3_rad[i][j] = static_cast<double>(warm.top3_angles[i][j]) * bin_rad;
    }
  }
  return g;
}

inline std::vector<double> build_candidate_angles(
    int type, bool is_circle, const PieceGuidance* guidance,
    const double* primary_angle = nullptr) {
  if (is_circle) return {0.0};
  const double pi = std::acos(-1.0);
  const double two_pi = 2.0 * pi;
  const double fallback[8] = {0, pi, pi * 0.5, pi * 1.5, pi / 6, -pi / 6, pi / 3, -pi / 3};

  std::vector<double> raw;
  raw.reserve(12);
  if (primary_angle != nullptr) {
    raw.push_back(*primary_angle);
  }
  if (guidance != nullptr && type >= 0 && static_cast<size_t>(type) < guidance->top3_rad.size()) {
    for (int j = 0; j < 3; ++j) {
      raw.push_back(guidance->top3_rad[static_cast<size_t>(type)][j]);
    }
  }
  for (double a : fallback) {
    raw.push_back(a);
  }

  std::vector<double> out;
  out.reserve(raw.size());
  for (double a : raw) {
    double norm_a = std::fmod(a, two_pi);
    if (norm_a < 0.0) norm_a += two_pi;
    bool dup = false;
    for (double existing : out) {
      double diff = std::abs(norm_a - existing);
      if (diff < 1e-3 || std::abs(diff - two_pi) < 1e-3) {
        dup = true;
        break;
      }
    }
    if (!dup) out.push_back(norm_a);
  }
  return out;
}

}  // namespace nest
