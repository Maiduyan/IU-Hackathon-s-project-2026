#pragma once
#include <chrono>
#include <string>
#include <vector>

namespace nest {
struct Vec2 { double x=0, y=0; };
struct AABB { double x0=0, y0=0, x1=0, y1=0; };
struct PieceType {
  std::string id;
  int quantity=1;
  bool circle=false;
  double radius=0;
  std::vector<Vec2> vertices;
  double area=0;
};
struct Problem {
  double L=0, W=0, area_set=0;
  int n_ub=0;
  std::vector<PieceType> types;
};
struct Placement {
  int set_id=0, type=0;
  bool circle=false;
  Vec2 center;
  std::vector<Vec2> vertices;
  AABB box;
};
struct Solution { std::vector<Placement> placements; int sets=0; };
struct Validation { bool ok=false; std::string message; int sets=0; };
using Clock = std::chrono::steady_clock;
}
