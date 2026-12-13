#pragma once
#include "types.h"
namespace nest {
constexpr double GAP = 1.06;
double polygon_area(const std::vector<Vec2>& p);
AABB bounds(const std::vector<Vec2>& p);
bool aabb_near(const AABB& a, const AABB& b, double gap);
double shape_distance(const Placement& a, const Placement& b);
bool shapes_too_close(const Placement& a, const Placement& b, double gap);
Placement place(const PieceType& piece, int type, int set_id, double theta, double x0, double y0);
bool fit_rigid(const std::vector<Vec2>& source, const std::vector<Vec2>& target,
               double& theta, Vec2& shift, double& residual);
}
