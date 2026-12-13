#include "validator.h"
#include "geometry.h"
#include "spatial.h"
#include <algorithm>
#include <cmath>
#include <sstream>
namespace nest {
Validation validate(const Problem& p,const Solution& s) {
  auto fail=[](const std::string& msg){return Validation{false,msg,0};};
  if(s.placements.empty()) return {true,"ok",0};
  int n=0;
  for(const auto& v:s.placements) {
    if(v.set_id<1||v.type<0||v.type>=int(p.types.size())) return fail("invalid id");
    n=std::max(n,v.set_id);
  }
  if(n>p.n_ub) return fail("more sets than area bound");
  std::vector<std::vector<int>> counts(n,std::vector<int>(p.types.size()));
  std::vector<Placement> fitted;fitted.reserve(s.placements.size());
  for(size_t i=0;i<s.placements.size();++i) {
    auto v=s.placements[i];const auto& t=p.types[v.type];
    if(++counts[v.set_id-1][v.type]>t.quantity) return fail("too many pieces in set");
    if(v.circle!=t.circle) return fail("shape kind mismatch");
    if(v.circle) {
      double r=t.radius;
      if(!std::isfinite(v.center.x)||!std::isfinite(v.center.y)) return fail("non-finite center");
      v.box={v.center.x-r,v.center.y-r,v.center.x+r,v.center.y+r};
    } else {
      double angle=0,residual=0;Vec2 shift;
      if(!fit_rigid(t.vertices,v.vertices,angle,shift,residual)) return fail("non-rigid vertices");
      double c=std::cos(angle),si=std::sin(angle);
      for(size_t k=0;k<v.vertices.size();++k) {
        auto q=t.vertices[k];v.vertices[k]={c*q.x-si*q.y+shift.x,si*q.x+c*q.y+shift.y};
      }
      v.box=bounds(v.vertices);
    }
    if(v.box.x0< -1e-7||v.box.y0< -1e-7||v.box.x1>p.L+1e-7||v.box.y1>p.W+1e-7)
      return fail("outside fabric");
    fitted.push_back(std::move(v));
  }
  for(int k=0;k<n;++k) for(size_t t=0;t<p.types.size();++t)
    if(counts[k][t]!=p.types[t].quantity) return fail("incomplete set");
  Grid grid;std::vector<int> near;
  for(size_t i=0;i<fitted.size();++i) {
    auto b=fitted[i].box;b.x0-=1.001;b.y0-=1.001;b.x1+=1.001;b.y1+=1.001;
    grid.query(b,near);
    for(int j:near) if(aabb_near(fitted[i].box,fitted[j].box,1.001))
      if(shapes_too_close(fitted[i],fitted[j],1.0-1e-7)) {
        std::ostringstream os;os<<"clearance < 1 mm at placements "<<j<<","<<i;return fail(os.str());
      }
    grid.insert(int(i),fitted[i].box);
  }
  return {true,"ok",n};
}
}
