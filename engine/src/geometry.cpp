#include "geometry.h"
#include <algorithm>
#include <cmath>
#include <limits>

namespace nest {
static Vec2 sub(Vec2 a, Vec2 b) { return {a.x-b.x,a.y-b.y}; }
static double dot(Vec2 a, Vec2 b) { return a.x*b.x+a.y*b.y; }
static double cross(Vec2 a, Vec2 b) { return a.x*b.y-a.y*b.x; }
static double norm(Vec2 a) { return std::sqrt(dot(a,a)); }
double polygon_area(const std::vector<Vec2>& p) {
  double a=0;
  for(size_t i=0;i<p.size();++i) a+=cross(p[i],p[(i+1)%p.size()]);
  return std::abs(a)*0.5;
}
AABB bounds(const std::vector<Vec2>& p) {
  AABB b{std::numeric_limits<double>::infinity(),std::numeric_limits<double>::infinity(),
         -std::numeric_limits<double>::infinity(),-std::numeric_limits<double>::infinity()};
  for(auto v:p) {b.x0=std::min(b.x0,v.x);b.y0=std::min(b.y0,v.y);b.x1=std::max(b.x1,v.x);b.y1=std::max(b.y1,v.y);}
  return b;
}
bool aabb_near(const AABB& a,const AABB& b,double g) {
  return a.x0<=b.x1+g && b.x0<=a.x1+g && a.y0<=b.y1+g && b.y0<=a.y1+g;
}
static double point_seg(Vec2 p,Vec2 a,Vec2 b) {
  Vec2 d=sub(b,a); double len=dot(d,d);
  double t=len>0?std::clamp(dot(sub(p,a),d)/len,0.0,1.0):0;
  return norm(sub(p,{a.x+t*d.x,a.y+t*d.y}));
}
static double point_seg_sq(Vec2 p,Vec2 a,Vec2 b) {
  Vec2 d=sub(b,a);double len=dot(d,d);
  double t=len>0?std::clamp(dot(sub(p,a),d)/len,0.0,1.0):0;
  Vec2 z=sub(p,{a.x+t*d.x,a.y+t*d.y});return dot(z,z);
}
static int orient(Vec2 a,Vec2 b,Vec2 c) {
  double v=cross(sub(b,a),sub(c,a));
  return v>1e-10?1:(v< -1e-10?-1:0);
}
static bool on_seg(Vec2 p,Vec2 a,Vec2 b) {
  return p.x>=std::min(a.x,b.x)-1e-10 && p.x<=std::max(a.x,b.x)+1e-10 &&
         p.y>=std::min(a.y,b.y)-1e-10 && p.y<=std::max(a.y,b.y)+1e-10 && orient(a,b,p)==0;
}
static bool intersect(Vec2 a,Vec2 b,Vec2 c,Vec2 d) {
  int o1=orient(a,b,c),o2=orient(a,b,d),o3=orient(c,d,a),o4=orient(c,d,b);
  if(o1*o2<0 && o3*o4<0) return true;
  return (o1==0&&on_seg(c,a,b))||(o2==0&&on_seg(d,a,b))||
         (o3==0&&on_seg(a,c,d))||(o4==0&&on_seg(b,c,d));
}
static bool inside(Vec2 p,const std::vector<Vec2>& poly) {
  bool hit=false;
  for(size_t i=0,j=poly.size()-1;i<poly.size();j=i++) {
    Vec2 a=poly[j],b=poly[i];
    if(on_seg(p,a,b)) return true;
    if((a.y>p.y)!=(b.y>p.y) && p.x < (b.x-a.x)*(p.y-a.y)/(b.y-a.y)+a.x) hit=!hit;
  }
  return hit;
}
static double poly_poly(const Placement& a,const Placement& b) {
  const auto& A=a.vertices; const auto& B=b.vertices;
  if(inside(A[0],B)||inside(B[0],A)) return 0;
  double best=std::numeric_limits<double>::infinity();
  for(size_t i=0;i<A.size();++i) {
    Vec2 p=A[i],q=A[(i+1)%A.size()];
    for(size_t j=0;j<B.size();++j) {
      Vec2 r=B[j],s=B[(j+1)%B.size()];
      if(intersect(p,q,r,s)) return 0;
      best=std::min(best,point_seg(p,r,s));best=std::min(best,point_seg(q,r,s));
      best=std::min(best,point_seg(r,p,q));best=std::min(best,point_seg(s,p,q));
    }
  }
  return best;
}
static double circle_poly(const Placement& c,const Placement& p) {
  double d=std::numeric_limits<double>::infinity();
  if(inside(c.center,p.vertices)) return 0;
  for(size_t i=0;i<p.vertices.size();++i)
    d=std::min(d,point_seg(c.center,p.vertices[i],p.vertices[(i+1)%p.vertices.size()]));
  return std::max(0.0,d-(c.box.x1-c.box.x0)*0.5);
}
double shape_distance(const Placement& a,const Placement& b) {
  if(a.circle&&b.circle) return std::max(0.0,norm(sub(a.center,b.center))-
    (a.box.x1-a.box.x0+b.box.x1-b.box.x0)*0.5);
  if(a.circle) return circle_poly(a,b);
  if(b.circle) return circle_poly(b,a);
  return poly_poly(a,b);
}
bool shapes_too_close(const Placement& a,const Placement& b,double gap) {
  double dx=std::max({0.0,a.box.x0-b.box.x1,b.box.x0-a.box.x1});
  double dy=std::max({0.0,a.box.y0-b.box.y1,b.box.y0-a.box.y1});
  if(dx>=gap-1e-8||dy>=gap-1e-8) return false;
  double g2=(gap-1e-8)*(gap-1e-8);
  if(a.circle&&b.circle) {
    double r=(a.box.x1-a.box.x0+b.box.x1-b.box.x0)*0.5+gap-1e-8;
    return dot(sub(a.center,b.center),sub(a.center,b.center))<r*r;
  }
  if(a.circle||b.circle) {
    const auto& c=a.circle?a:b;const auto& p=a.circle?b:a;
    if(inside(c.center,p.vertices)) return true;
    double r=(c.box.x1-c.box.x0)*0.5+gap-1e-8;
    for(size_t i=0;i<p.vertices.size();++i)
      if(point_seg_sq(c.center,p.vertices[i],p.vertices[(i+1)%p.vertices.size()])<r*r) return true;
    return false;
  }
  if(inside(a.vertices[0],b.vertices)||inside(b.vertices[0],a.vertices)) return true;
  const auto& A=a.vertices;const auto& B=b.vertices;
  for(size_t i=0;i<A.size();++i) {
    Vec2 p=A[i],q=A[(i+1)%A.size()];
    for(size_t j=0;j<B.size();++j) {
      Vec2 r=B[j],s=B[(j+1)%B.size()];
      double ex=std::max({0.0,std::min(p.x,q.x)-std::max(r.x,s.x),std::min(r.x,s.x)-std::max(p.x,q.x)});
      double ey=std::max({0.0,std::min(p.y,q.y)-std::max(r.y,s.y),std::min(r.y,s.y)-std::max(p.y,q.y)});
      if(ex*ex+ey*ey>=g2) continue;
      if(intersect(p,q,r,s)||point_seg_sq(p,r,s)<g2||point_seg_sq(q,r,s)<g2||
         point_seg_sq(r,p,q)<g2||point_seg_sq(s,p,q)<g2) return true;
    }
  }
  return false;
}
Placement place(const PieceType& p,int type,int set_id,double theta,double x0,double y0) {
  Placement v;v.set_id=set_id;v.type=type;v.circle=p.circle;
  if(p.circle) {
    v.center={x0+p.radius,y0+p.radius};v.box={x0,y0,x0+2*p.radius,y0+2*p.radius};
  } else {
    double c=std::cos(theta),s=std::sin(theta);
    v.vertices.reserve(p.vertices.size());
    for(auto q:p.vertices) v.vertices.push_back({c*q.x-s*q.y,s*q.x+c*q.y});
    auto b=bounds(v.vertices);
    double dx=x0-b.x0,dy=y0-b.y0;
    for(auto& q:v.vertices) {q.x+=dx;q.y+=dy;}
    v.box={x0,y0,b.x1+dx,b.y1+dy};
  }
  return v;
}
bool fit_rigid(const std::vector<Vec2>& p,const std::vector<Vec2>& q,
               double& theta,Vec2& t,double& residual) {
  if(p.size()!=q.size()||p.size()<3) return false;
  Vec2 a{},b{};
  for(size_t i=0;i<p.size();++i) {a.x+=p[i].x;a.y+=p[i].y;b.x+=q[i].x;b.y+=q[i].y;}
  double inv=1.0/p.size();a.x*=inv;a.y*=inv;b.x*=inv;b.y*=inv;
  double re=0,im=0;
  for(size_t i=0;i<p.size();++i) {
    Vec2 u=sub(p[i],a),v=sub(q[i],b);re+=dot(u,v);im+=cross(u,v);
  }
  theta=std::atan2(im,re);double c=std::cos(theta),s=std::sin(theta);
  t={b.x-c*a.x+s*a.y,b.y-s*a.x-c*a.y};residual=0;
  for(size_t i=0;i<p.size();++i)
    residual=std::max(residual,norm(sub(q[i],{c*p[i].x-s*p[i].y+t.x,s*p[i].x+c*p[i].y+t.y})));
  return residual<=1e-6;
}
}
