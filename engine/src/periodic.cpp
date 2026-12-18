#include "periodic.h"
#include "geometry.h"
#include "validator.h"
#include "rl_selector.hpp"
#include <algorithm>
#include <cmath>
#include <numeric>
#include <random>

namespace nest {
struct Corner {double x,y;};
static Placement shifted(const Placement& a,double dx) {
  Placement b=a;b.box.x0+=dx;b.box.x1+=dx;
  if(b.circle) b.center.x+=dx;
  else for(auto& v:b.vertices) v.x+=dx;
  return b;
}
static bool fit(const Problem& p,const Placement& a,const std::vector<Placement>& used,double period) {
  if(a.box.x0< -1e-8||a.box.x0>=period||a.box.y0< -1e-8||a.box.y1>p.W+1e-8) return false;
  if(a.box.x1-a.box.x0+GAP>period) return false;
  for(const auto& b:used) for(int t=-1;t<=1;++t) {
    double dx=period*t;
    AABB box{b.box.x0+dx,b.box.y0,b.box.x1+dx,b.box.y1};
    if(aabb_near(a.box,box,GAP) && shapes_too_close(a,shifted(b,dx),GAP-1e-6)) return false;
  }
  return true;
}
// ---------- Contact Sliding cho periodic (chỉ trượt xuống để giữ khoảng thời gian) ----------
static Placement slide_piece_periodic(const Problem& p, Placement v,
                                      const std::vector<Placement>& used,double period) {
  Placement best = v;
  double lo_y = 0.0, hi_y = best.box.y0;
  for (int iter = 0; iter < 10 && hi_y - lo_y > 1e-4; ++iter) {
    double mid = (lo_y + hi_y) * 0.5;
    Placement trial = best;
    double dy = mid - best.box.y0;
    trial.box.y0 = mid; trial.box.y1 = mid + (best.box.y1 - best.box.y0);
    if (!trial.circle) {
      for (auto& q : trial.vertices) q.y += dy;
    } else {
      trial.center.y += dy;
    }
    if (fit(p, trial, used, period)) {
      best = std::move(trial);
      hi_y = mid;
    } else {
      lo_y = mid;
    }
  }
  return best;
}

static bool insert(const Problem& p,int type,int set_id,double period,
                   std::vector<Placement>& used,std::vector<Corner>& corners,
                   Clock::time_point deadline,const PieceGuidance* guidance) {
  auto candidates=corners;
  std::sort(candidates.begin(),candidates.end(),[](Corner a,Corner b){return a.y==b.y?a.x<b.x:a.y<b.y;});
  candidates.erase(std::unique(candidates.begin(),candidates.end(),[](Corner a,Corner b){
    return std::abs(a.x-b.x)<1e-6&&std::abs(a.y-b.y)<1e-6;
  }),candidates.end());
  const auto& piece=p.types[type];
  // Thêm đỉnh đa giác thật làm ứng viên (giới hạn số lượng để tránh chậm)
  if (!piece.circle) {
    for (const auto& vtx : piece.vertices) {
      candidates.push_back({vtx.x + GAP, vtx.y});
      candidates.push_back({vtx.x, vtx.y + GAP});
    }
  }
  auto angles=build_candidate_angles(type,piece.circle,guidance);
  for(auto c:candidates) {
    if(Clock::now()>=deadline) return false;
    if(c.y>p.W||c.x>=period) continue;
    for(double ang:angles) {
      auto v=place(piece,type,set_id,ang,c.x,c.y);
      if(!fit(p,v,used,period)) continue;
      // Contact Sliding: trượt xuống dưới trong khoảng thời gian
      v = slide_piece_periodic(p, std::move(v), used, period);
      auto b=v.box;used.push_back(std::move(v));
      corners.push_back({std::fmod(b.x1+GAP,period),b.y0});
      corners.push_back({b.x0,b.y1+GAP});
      corners.push_back({std::fmod(b.x1+GAP,period),b.y1+GAP});
      return true;
    }
  }
  return false;
}
static Solution cluster(const Problem& p,int k,double period,Clock::time_point deadline,int mode,
                        const PieceGuidance* guidance) {
  Solution s;std::vector<Corner> corners{{0,0}};
  std::vector<int> order;
  if(mode==2 && guidance!=nullptr && guidance->type_order.size()==p.types.size()) {
    for(int t:guidance->type_order) for(int n=0;n<p.types[t].quantity;++n) order.push_back(t);
  } else {
    for(size_t i=0;i<p.types.size();++i) for(int n=0;n<p.types[i].quantity;++n) order.push_back(int(i));
    auto score=[&](int i) {
      const auto& t=p.types[i];
      if(mode==0) return t.area;
      if(t.circle) return 4*t.radius*t.radius;
      auto b=bounds(t.vertices);return (b.x1-b.x0)*(b.y1-b.y0);
    };
    std::stable_sort(order.begin(),order.end(),[&](int a,int b){return score(a)>score(b);});
  }
  for(int set=1;set<=k;++set) {
    for(int type:order) if(!insert(p,type,set,period,s.placements,corners,deadline,guidance)) return {};
  }
  s.sets=k;return s;
}
static Solution tile(const Problem& p,const Solution& c,double period) {
  Solution s;if(c.sets==0) return s;
  double max_x=0;
  for(const auto& a:c.placements) max_x=std::max(max_x,a.box.x1);
  int repeats=std::max(0,int(std::floor((p.L-max_x)/period+1e-8))+1);
  if(repeats*c.sets>p.n_ub) repeats=p.n_ub/c.sets;
  s.placements.reserve(c.placements.size()*repeats);
  for(int r=0;r<repeats;++r) for(const auto& a:c.placements) {
    auto b=shifted(a,r*period);b.set_id=a.set_id+r*c.sets;s.placements.push_back(std::move(b));
  }
  s.sets=repeats*c.sets;return s;
}
Solution periodic_search(const Problem& p,Clock::time_point deadline,const PieceGuidance* guidance) {
  Solution best;
  double best_period=0.0;
  double min_width=0;
  for(const auto& t:p.types) {
    if(t.circle) min_width=std::max(min_width,2*t.radius+GAP);
    else {auto b=bounds(t.vertices);min_width=std::max(min_width,std::min(b.x1-b.x0,b.y1-b.y0)+GAP);}
  }
  const int modes_guided[3]={2,0,1};
  const int modes_plain[2]={0,1};
  const int* modes=(guidance!=nullptr)?modes_guided:modes_plain;
  const int num_modes=(guidance!=nullptr)?3:2;
  for(int k=1;k<=4 && k<=p.n_ub && Clock::now()<deadline;++k) for(int mi=0;mi<num_modes && Clock::now()<deadline;++mi) {
    int mode=modes[mi];
    double lo=std::max(min_width,k*p.area_set/(p.W*0.97));
    double hi=std::min(p.L,k*p.area_set/(p.W*0.45)+min_width);
    if(lo>=hi) continue;
    auto c=cluster(p,k,hi,deadline,mode,guidance);
    if(c.sets!=k) continue;
    for(int iter=0;iter<16 && hi-lo>0.5 && Clock::now()<deadline;++iter) {
      double mid=(lo+hi)*0.5;
      auto trial=cluster(p,k,mid,deadline,mode,guidance);
      if(trial.sets==k) {hi=mid;c=std::move(trial);}
      else lo=mid;
    }
    auto s=tile(p,c,hi);
    if(s.sets>best.sets && validate(p,s).ok) {
      best=std::move(s);
      best_period=hi;
    }
  }

  // ---------- Periodic RL+SA refinement ----------
  if(best.sets>0 && best_period>0.0 && Clock::now()<deadline) {
    mlp::LinUCB bandit(3,5,1.0,20261226u);
    std::mt19937 rng(20261226u);
    Solution cur=best;
    double cur_period=best_period;
    double temp_start=5.0;
    std::uniform_real_distribution<double> u01(0.0,1.0);
    int sa_iter=0;
    while(Clock::now()<deadline && sa_iter<300) {
      ++sa_iter;
      double frac=static_cast<double>(sa_iter)/300.0;
      double temp=temp_start*std::pow(0.001,frac);
      std::vector<double> ctx={
        1.0-frac,              // time remaining fraction
        temp/temp_start,       // temperature fraction
        static_cast<double>(cur.sets)/std::max(1,p.n_ub),
        cur_period/p.L,        // period relative to sheet length
        static_cast<double>(best.sets)/std::max(1,p.n_ub)
      };
      int op=bandit.select_operator(ctx);
      Solution trial=cur;
      double reward=0.0;
      if(op==0) {
        // Perturb period
        double new_period=cur_period*(1.0+(u01(rng)-0.5)*0.1);
        new_period=std::max(new_period,1.0);
        auto c=cluster(p,cur.sets,new_period,deadline,2,guidance);
        if(c.sets==cur.sets) {
          auto t=tile(p,c,new_period);
          if(t.sets>cur.sets) {
            cur=t; cur_period=new_period;
            reward=10.0;
          } else if(t.sets==cur.sets) {
            reward=1.0;
          }
        }
      } else if(op==1) {
        // Try different clustering mode with same period
        auto c=cluster(p,cur.sets,cur_period,deadline,(op%3),guidance);
        if(c.sets==cur.sets) {
          auto t=tile(p,c,cur_period);
          if(t.sets>cur.sets) {
            cur=t;
            reward=5.0;
          } else if(t.sets==cur.sets) {
            reward=1.0;
          }
        }
      } else {
        // Small period shrink/expand
        double new_period=cur_period*(1.0+(u01(rng)-0.5)*0.05);
        new_period=std::max(new_period,1.0);
        auto c=cluster(p,cur.sets,new_period,deadline,2,guidance);
        if(c.sets==cur.sets) {
          auto t=tile(p,c,new_period);
          if(t.sets>cur.sets) {
            cur=t; cur_period=new_period;
            reward=5.0;
          } else if(t.sets==cur.sets) {
            reward=1.0;
          }
        }
      }
      if(cur.sets>best.sets) {
        best=cur; best_period=cur_period;
      }
      bandit.update_reward(op,reward,ctx);
    }
  }

  return best;
}
}
