#include "spatial.h"
#include <algorithm>
#include <cmath>
namespace nest {
std::uint64_t Grid::key(int x,int y) {
  return (std::uint64_t(std::uint32_t(x))<<32)|std::uint32_t(y);
}
void Grid::insert(int id,AABB b) {
  if(id>=int(seen_.size())) seen_.resize(id+1,0);
  int a=int(std::floor(b.x0/cell_)),c=int(std::floor(b.x1/cell_));
  int d=int(std::floor(b.y0/cell_)),e=int(std::floor(b.y1/cell_));
  for(int x=a;x<=c;++x) for(int y=d;y<=e;++y) cells_[key(x,y)].push_back(id);
}
void Grid::query(AABB b,std::vector<int>& out) const {
  out.clear();++generation_;
  if(generation_==0) {std::fill(seen_.begin(),seen_.end(),0);generation_=1;}
  int a=int(std::floor(b.x0/cell_)),c=int(std::floor(b.x1/cell_));
  int d=int(std::floor(b.y0/cell_)),e=int(std::floor(b.y1/cell_));
  for(int x=a;x<=c;++x) for(int y=d;y<=e;++y) {
    auto it=cells_.find(key(x,y));if(it==cells_.end()) continue;
    for(int id:it->second) if(seen_[id]!=generation_) {seen_[id]=generation_;out.push_back(id);}
  }
}
}
