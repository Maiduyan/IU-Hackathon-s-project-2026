#pragma once
#include "types.h"
#include <cstdint>
#include <unordered_map>
#include <vector>
namespace nest {
class Grid {
  double cell_;
  std::unordered_map<std::uint64_t,std::vector<int>> cells_;
  mutable std::vector<unsigned> seen_;
  mutable unsigned generation_=0;
  static std::uint64_t key(int x,int y);
public:
  explicit Grid(double cell=80):cell_(cell){}
  void insert(int id,AABB b);
  void query(AABB b,std::vector<int>& out) const;
};
}
