#include "solver.h"
#include "geometry.h"
#include "periodic.h"
#include "spatial.h"
#include "validator.h"
#include <algorithm>
#include <cmath>
#include <numeric>
#include <random>

namespace nest {
struct Corner {double x,y;};
static bool feasible(const Problem& p,const Placement& v,const std::vector<Placement>& used,
                     const Grid& grid,std::vector<int>& nearby) {
  if(v.box.x0< -1e-8||v.box.y0< -1e-8||v.box.x1>p.L+1e-8||v.box.y1>p.W+1e-8) return false;
  AABB q=v.box;q.x0-=GAP;q.y0-=GAP;q.x1+=GAP;q.y1+=GAP;
  grid.query(q,nearby);
  for(int id:nearby) if(aabb_near(v.box,used[id].box,GAP))
    if(shapes_too_close(v,used[id],GAP-1e-6)) return false;
  return true;
}
static bool insert_piece(const Problem& p,int type,int set_id,
                         std::vector<Placement>& used,std::vector<Corner>& corners,
                         Grid& grid,Clock::time_point deadline,bool prefer_x) {
  const auto& t=p.types[type];
  std::vector<Corner> candidates=corners;
  std::sort(candidates.begin(),candidates.end(),[&](Corner a,Corner b) {
    return prefer_x?(a.x==b.x?a.y<b.y:a.x<b.x):(a.y==b.y?a.x<b.x:a.y<b.y);
  });
  candidates.erase(std::unique(candidates.begin(),candidates.end(),[](Corner a,Corner b){
    return std::abs(a.x-b.x)<1e-6&&std::abs(a.y-b.y)<1e-6;
  }),candidates.end());
  std::vector<int> nearby;
  const double pi=std::acos(-1.0);
  const double angles[]={0,pi,pi*0.5,pi*1.5,pi/6,-pi/6,pi/3,-pi/3};
  Placement best;bool found=false;
  for(size_t ci=0;ci<candidates.size();++ci) {
    if(Clock::now()>=deadline) return false;
    auto c=candidates[ci];
    if(c.y>p.W || c.x>p.L) continue;
    if(found && (prefer_x?c.x>best.box.x0+1e-8:c.y>best.box.y0+1e-8)) break;
    for(int ai=0;ai<(t.circle?1:8);++ai) {
      auto v=place(t,type,set_id,angles[ai],c.x,c.y);
      if(found && (prefer_x?(v.box.x0>best.box.x0+1e-8 ||
          (std::abs(v.box.x0-best.box.x0)<1e-8&&v.box.y0>best.box.y0+1e-8)):
          (v.box.y0>best.box.y0+1e-8 ||
          (std::abs(v.box.y0-best.box.y0)<1e-8&&v.box.x0>best.box.x0+1e-8)))) continue;
      if(feasible(p,v,used,grid,nearby)) {
        bool better=prefer_x?
          (v.box.x0<best.box.x0-1e-8 ||
           (std::abs(v.box.x0-best.box.x0)<1e-8 &&
           (v.box.y0<best.box.y0-1e-8 ||
           (std::abs(v.box.y0-best.box.y0)<1e-8 && v.box.x1<best.box.x1)))):
          (v.box.y0<best.box.y0-1e-8 ||
           (std::abs(v.box.y0-best.box.y0)<1e-8 &&
           (v.box.x0<best.box.x0-1e-8 ||
           (std::abs(v.box.x0-best.box.x0)<1e-8 && v.box.y1<best.box.y1))));
        if(!found||better) {
          best=std::move(v);found=true;
        }
      }
    }
  }
  if(!found) return false;
  int id=int(used.size());used.push_back(std::move(best));grid.insert(id,used.back().box);
  auto b=used.back().box;
  corners.push_back({b.x1+GAP,b.y0});
  corners.push_back({b.x0,b.y1+GAP});
  corners.push_back({b.x1+GAP,b.y1+GAP});
  return true;
}
static Solution one_run(const Problem& p,const std::vector<int>& order,
                        Clock::time_point deadline,bool prefer_x) {
  Solution out;
  std::vector<Placement> used;std::vector<Corner> corners{{0,0}};
  Grid grid;
  for(int set=1;set<=p.n_ub;++set) {
    if(Clock::now()>=deadline) break;
    size_t mark=used.size(),cm=corners.size();bool ok=true;
    for(int type:order) {
      if(!insert_piece(p,type,set,used,corners,grid,deadline,prefer_x)) {ok=false;break;}
    }
    if(!ok) {used.resize(mark);corners.resize(cm);break;}
    out.sets=set;out.placements=used;
  }
  return out;
}
Solution solve(const Problem& p,double seconds,unsigned seed) {
  Solution best;if(p.n_ub==0) return best;
  auto start=Clock::now();
  auto deadline=start+std::chrono::duration_cast<Clock::duration>(std::chrono::duration<double>(std::max(0.05,std::min(seconds,40.0))));
  auto constructive_end=start+std::chrono::duration_cast<Clock::duration>(std::chrono::duration<double>(std::max(0.05,std::min(seconds,10.0))));
  std::vector<int> base;
  for(size_t i=0;i<p.types.size();++i) for(int n=0;n<p.types[i].quantity;++n) base.push_back(int(i));
  auto by_area=base;
  std::stable_sort(by_area.begin(),by_area.end(),[&](int a,int b){return p.types[a].area>p.types[b].area;});
  auto box_area=[&](int i) {
    const auto& t=p.types[i];if(t.circle) return 4*t.radius*t.radius;
    auto b=bounds(t.vertices);return (b.x1-b.x0)*(b.y1-b.y0);
  };
  auto by_box=base;
  std::stable_sort(by_box.begin(),by_box.end(),[&](int a,int b){return box_area(a)>box_area(b);});
  std::mt19937 rng(seed);
  for(int attempt=0;attempt<8 && Clock::now()<constructive_end;++attempt) {
    std::vector<int> order;
    if(attempt<2) order=by_area;
    else if(attempt<4) order=by_box;
    else if(attempt<6) {order=by_area;std::reverse(order.begin(),order.end());}
    else {order=base;std::shuffle(order.begin(),order.end(),rng);}
    auto candidate=one_run(p,order,constructive_end,(attempt%2)==1);
    if(candidate.sets>best.sets && validate(p,candidate).ok) best=std::move(candidate);
    if(best.sets==p.n_ub) break;
  }
  if(best.sets<p.n_ub && Clock::now()<deadline) {
    auto candidate=periodic_search(p,deadline);
    if(candidate.sets>best.sets) best=std::move(candidate);
  }
  return best;
}
}
