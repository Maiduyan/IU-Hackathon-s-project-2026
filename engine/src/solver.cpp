#include "solver.h"
#include "geometry.h"
#include "ml_guidance.h"
#include "periodic.h"
#include "rl_selector.hpp"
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

// ---------- Contact Sliding: trượt mảnh sát biên sau khi đặt ----------
static Placement slide_piece(const Problem& p, Placement v,
                             const std::vector<Placement>& used,
                             Grid& grid, std::vector<int>& nearby) {
  Placement best = v;
  // Trượt sang trái: binary search trên x
  double lo_x = 0.0, hi_x = best.box.x0;
  for (int iter = 0; iter < 12 && hi_x - lo_x > 1e-4; ++iter) {
    double mid = (lo_x + hi_x) * 0.5;
    Placement trial = best;
    double dx = mid - best.box.x0;
    trial.box.x0 = mid; trial.box.x1 = mid + (best.box.x1 - best.box.x0);
    if (!trial.circle) {
      for (auto& q : trial.vertices) q.x += dx;
    } else {
      trial.center.x += dx;
    }
    if (feasible(p, trial, used, grid, nearby)) {
      best = std::move(trial);
      hi_x = mid;
    } else {
      lo_x = mid;
    }
  }
  // Trượt xuống dưới: binary search trên y
  double lo_y = 0.0, hi_y = best.box.y0;
  for (int iter = 0; iter < 12 && hi_y - lo_y > 1e-4; ++iter) {
    double mid = (lo_y + hi_y) * 0.5;
    Placement trial = best;
    double dy = mid - best.box.y0;
    trial.box.y0 = mid; trial.box.y1 = mid + (best.box.y1 - best.box.y0);
    if (!trial.circle) {
      for (auto& q : trial.vertices) q.y += dy;
    } else {
      trial.center.y += dy;
    }
    if (feasible(p, trial, used, grid, nearby)) {
      best = std::move(trial);
      hi_y = mid;
    } else {
      lo_y = mid;
    }
  }
  return best;
}

static bool insert_piece(const Problem& p,int type,int set_id,
                         std::vector<Placement>& used,std::vector<Corner>& corners,
                         Grid& grid,Clock::time_point deadline,bool prefer_x,
                         const PieceGuidance& guidance,double primary_angle) {
  const auto& t=p.types[type];
  std::vector<Corner> candidates=corners;
  std::sort(candidates.begin(),candidates.end(),[&](Corner a,Corner b) {
    return prefer_x?(a.x==b.x?a.y<b.y:a.x<b.x):(a.y==b.y?a.x<b.x:a.y<b.y);
  });
  candidates.erase(std::unique(candidates.begin(),candidates.end(),[](Corner a,Corner b){
    return std::abs(a.x-b.x)<1e-6&&std::abs(a.y-b.y)<1e-6;
  }),candidates.end());
  // Thêm đỉnh của các đa giác lom đã đặt làm điểm ứng viên (phù hợp khe hẹp)
  if (!t.circle) {
    for (const auto& vtx : t.vertices) {
      candidates.push_back({vtx.x + GAP, vtx.y});
      candidates.push_back({vtx.x, vtx.y + GAP});
    }
  }
  std::vector<int> nearby;
  auto angles=build_candidate_angles(type,t.circle,&guidance,&primary_angle);
  Placement best;bool found=false;
  for(size_t ci=0;ci<candidates.size();++ci) {
    if(Clock::now()>=deadline) return false;
    auto c=candidates[ci];
    if(c.y>p.W || c.x>p.L) continue;
    if(found && (prefer_x?c.x>best.box.x0+1e-8:c.y>best.box.y0+1e-8)) break;
    for(double ang:angles) {
      auto v=place(t,type,set_id,ang,c.x,c.y);
      if(found && (prefer_x?(v.box.x0>best.box.x0+1e-8 ||
          (std::abs(v.box.x0-best.box.x0)<1e-8&&v.box.y0>best.box.y0+1e-8)):
          (v.box.y0>best.box.y0+1e-8 ||
          (std::abs(v.box.y0-best.box.y0)<1e-8&&v.box.x0>best.box.x0+1e-8)))) continue;
      if(feasible(p,v,used,grid,nearby)) {
        // Contact Sliding: trượt sát biên trái và dưới sau khi đặt
        v = slide_piece(p, std::move(v), used, grid, nearby);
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
  // Thêm các đỉnh của đa giác vừa đặt làm corners (giúp lấp khe vùng lom)
  if (!used.back().circle) {
    for (const auto& vtx : used.back().vertices) {
      corners.push_back({vtx.x + GAP, vtx.y});
      corners.push_back({vtx.x, vtx.y + GAP});
    }
  }
  return true;
}

struct StrategyState {
  std::vector<int> order;
  std::vector<double> angles;
  bool prefer_x=false;
};

static Solution one_run_guided(const Problem& p,const StrategyState& st,
                               const PieceGuidance& guidance,Clock::time_point deadline,
                               double& out_score,double reject_threshold=0.0) {
  Solution out;
  std::vector<Placement> used;std::vector<Corner> corners{{0,0}};
  Grid grid;
  double max_x=0.0;
  double partial_ratio=0.0;
  const size_t M=st.order.size();
  for(int set=1;set<=p.n_ub;++set) {
    if(Clock::now()>=deadline) break;
    size_t mark=used.size(),cm=corners.size();bool ok=true;
    size_t placed_in_set=0;
    for(size_t idx=0;idx<M;++idx) {
      if(!insert_piece(p,st.order[idx],set,used,corners,grid,deadline,st.prefer_x,guidance,st.angles[idx])) {
        ok=false;break;
      }
      ++placed_in_set;
    }
    if(!ok) {
      if(M>0) partial_ratio=static_cast<double>(placed_in_set)/static_cast<double>(M);
      used.resize(mark);corners.resize(cm);break;
    }
    for(size_t k=mark;k<used.size();++k) max_x=std::max(max_x,used[k].box.x1);
    out.sets=set;out.placements=used;

    // Fast-reject: nếu upper-bound của điểm số chưa vượt ngưỡng chấm dứt sớm
    if(reject_threshold>0.0) {
      double partial_upper = static_cast<double>(out.sets)*10000.0 + (p.L - max_x);
      if(partial_upper < reject_threshold) {
        // Không thể thắng, trả về điểm số thấp để bị từ chối
        out_score = partial_upper + partial_ratio*100.0;
        return out;
      }
    }
  }
  out_score=static_cast<double>(out.sets)*10000.0+(p.L-max_x)+partial_ratio*100.0;
  return out;
}

static std::vector<double> default_angles_for_order(const std::vector<int>& order,
                                                    const PieceGuidance& guidance) {
  std::vector<double> ang(order.size(),0.0);
  for(size_t i=0;i<order.size();++i) {
    int t=order[i];
    if(t>=0 && static_cast<size_t>(t)<guidance.top3_rad.size()) {
      ang[i]=guidance.top3_rad[static_cast<size_t>(t)][0];
    }
  }
  return ang;
}

static StrategyState apply_rl_operator(int op,const StrategyState& cur,
                                       const PieceGuidance& guidance,const Problem& p,
                                       std::mt19937& rng) {
  StrategyState next=cur;
  const size_t M=next.order.size();
  if(M<2) return next;
  const double pi=std::acos(-1.0);

  if(op==0) {
    // Op 0: Hoán đổi 2 mảnh, ưu tiên hoán đổi mảnh diện tích lớn (xuống biên phải).
    std::uniform_int_distribution<size_t> dist(0,M-1);
    size_t i=dist(rng),j=dist(rng);
    if(i!=j) {
      // Bias: chọn i với xác suất cao hơn nếu diện tích lớn (tạo kè trống biên phải)
      double area_i=p.types[next.order[i]].area;
      double area_j=p.types[next.order[j]].area;
      std::uniform_real_distribution<double> u01(0.0,1.0);
      if(area_i < area_j && u01(rng) < 0.7) {
        std::swap(i,j); // đưa mảnh lớn ra vị trí i
      }
      std::swap(next.order[i],next.order[j]);
      std::swap(next.angles[i],next.angles[j]);
    }
  } else if(op==1) {
    // Op 1: Move a concave piece (convexity < 0.8) before a smaller-area piece.
    std::vector<size_t> concave_pos;
    for(size_t i=1;i<M;++i) {
      int t=next.order[i];
      if(t>=0 && static_cast<size_t>(t)<guidance.convexity.size() &&
         guidance.convexity[static_cast<size_t>(t)]<0.8) {
        concave_pos.push_back(i);
      }
    }
    bool moved=false;
    if(!concave_pos.empty()) {
      std::uniform_int_distribution<size_t> pick(0,concave_pos.size()-1);
      size_t i=concave_pos[pick(rng)];
      double area_i=p.types[next.order[i]].area;
      for(size_t j=0;j<i;++j) {
        if(p.types[next.order[j]].area<area_i) {
          int ot=next.order[i];double oa=next.angles[i];
          next.order.erase(next.order.begin()+static_cast<ptrdiff_t>(i));
          next.angles.erase(next.angles.begin()+static_cast<ptrdiff_t>(i));
          next.order.insert(next.order.begin()+static_cast<ptrdiff_t>(j),ot);
          next.angles.insert(next.angles.begin()+static_cast<ptrdiff_t>(j),oa);
          moved=true;
          break;
        }
      }
    }
    if(!moved) {
      std::uniform_int_distribution<size_t> dist(0,M-1);
      size_t i=dist(rng),j=dist(rng);
      if(i!=j) {
        if(p.types[next.order[i]].area>p.types[next.order[j]].area && i>j) {
          std::swap(next.order[i],next.order[j]);
          std::swap(next.angles[i],next.angles[j]);
        } else if(i!=j) {
          std::swap(next.order[i],next.order[j]);
          std::swap(next.angles[i],next.angles[j]);
        }
      }
    }
  } else if(op==2) {
    // Op 2: Switch angle to one of neural top-3 angles.
    std::uniform_int_distribution<size_t> dist(0,M-1);
    size_t i=dist(rng);
    int t=next.order[i];
    if(!p.types[t].circle && t>=0 && static_cast<size_t>(t)<guidance.top3_rad.size()) {
      std::uniform_int_distribution<int> kdist(0,2);
      next.angles[i]=guidance.top3_rad[static_cast<size_t>(t)][static_cast<size_t>(kdist(rng))];
    }
  } else if(op==3) {
    // Op 3: Fine-tune angle by delta in [-3 deg, +3 deg].
    std::uniform_int_distribution<size_t> dist(0,M-1);
    size_t i=dist(rng);
    int t=next.order[i];
    if(!p.types[t].circle) {
      std::uniform_real_distribution<double> ddeg(-3.0,3.0);
      next.angles[i]+=ddeg(rng)*(pi/180.0);
    }
  } else {
    // Op 4: Ruin & Recreate last 15% of pieces (rightmost/latest).
    size_t tail=std::max<size_t>(2,static_cast<size_t>(std::ceil(static_cast<double>(M)*0.15)));
    if(tail>M) tail=M;
    size_t start_idx=M-tail;
    std::vector<size_t> perm(tail);
    std::iota(perm.begin(),perm.end(),start_idx);
    std::shuffle(perm.begin(),perm.end(),rng);
    std::vector<int> sub_ord(tail);
    std::vector<double> sub_ang(tail);
    std::uniform_int_distribution<int> kdist(0,2);
    for(size_t k=0;k<tail;++k) {
      int t=next.order[perm[k]];
      sub_ord[k]=t;
      if(!p.types[t].circle && t>=0 && static_cast<size_t>(t)<guidance.top3_rad.size()) {
        sub_ang[k]=guidance.top3_rad[static_cast<size_t>(t)][static_cast<size_t>(kdist(rng))];
      } else {
        sub_ang[k]=0.0;
      }
    }
    for(size_t k=0;k<tail;++k) {
      next.order[start_idx+k]=sub_ord[k];
      next.angles[start_idx+k]=sub_ang[k];
    }
  }
  return next;
}

Solution solve(const Problem& p,double seconds,unsigned seed) {
  Solution best;if(p.n_ub==0) return best;
  auto start=Clock::now();
  const double total_sec=std::max(0.05,std::min(seconds,110.0));
  auto to_dur=[](double s){return std::chrono::duration_cast<Clock::duration>(std::chrono::duration<double>(s));};
  auto deadline=start+to_dur(total_sec);
  auto constructive_end=start+to_dur(std::min(total_sec*0.30,8.0));

  PieceGuidance guidance=compute_ml_guidance(p);

  std::vector<int> base;
  for(size_t i=0;i<p.types.size();++i) for(int n=0;n<p.types[i].quantity;++n) base.push_back(int(i));

  std::vector<int> neural_order;
  if(guidance.type_order.size()==p.types.size()) {
    for(int t:guidance.type_order) for(int n=0;n<p.types[t].quantity;++n) neural_order.push_back(t);
  } else {
    neural_order=base;
  }

  auto by_area=base;
  std::stable_sort(by_area.begin(),by_area.end(),[&](int a,int b){return p.types[a].area>p.types[b].area;});
  auto box_area=[&](int i) {
    const auto& t=p.types[i];if(t.circle) return 4*t.radius*t.radius;
    auto b=bounds(t.vertices);return (b.x1-b.x0)*(b.y1-b.y0);
  };
  auto by_box=base;
  std::stable_sort(by_box.begin(),by_box.end(),[&](int a,int b){return box_area(a)>box_area(b);});

  std::mt19937 rng(seed);
  StrategyState best_state{neural_order,default_angles_for_order(neural_order,guidance),false};
  double best_score=-1.0;

  // Phase 1: Constructive search (Neural Warm-Start first, then area/box/shuffled)
  for(int attempt=0;attempt<10 && Clock::now()<constructive_end;++attempt) {
    std::vector<int> order;
    if(attempt<2) order=neural_order;
    else if(attempt<4) order=by_area;
    else if(attempt<6) order=by_box;
    else if(attempt<8) {order=by_area;std::reverse(order.begin(),order.end());}
    else {order=base;std::shuffle(order.begin(),order.end(),rng);}

    StrategyState st{std::move(order),{},(attempt%2)==1};
    st.angles=default_angles_for_order(st.order,guidance);
    double score=0.0;
    auto candidate=one_run_guided(p,st,guidance,constructive_end,score);
    if((candidate.sets>best.sets || (candidate.sets==best.sets && score>best_score)) &&
       validate(p,candidate).ok) {
      best=std::move(candidate);
      best_score=score;
      best_state=std::move(st);
    }
    if(best.sets==p.n_ub) break;
  }

  // Phase 2: Periodic search with Neural Warm-Start
  if(best.sets<p.n_ub && Clock::now()<deadline) {
    auto periodic_end=std::min(deadline,start+to_dur(std::min(total_sec*0.65,total_sec*0.30+20.0)));
    auto candidate=periodic_search(p,periodic_end,&guidance);
    if(candidate.sets>best.sets) {
      best=std::move(candidate);
      best_score=static_cast<double>(best.sets)*10000.0;
    }
  }

  // Phase 3: RL Adaptive Operator (DiscountedUCB1) + Simulated Annealing
  if(best.sets<p.n_ub && Clock::now()<deadline && !best_state.order.empty()) {
    mlp::LinUCB bandit(5,7,1.0,seed);
    StrategyState cur_state=best_state;
    double cur_score=best_score;
    auto sa_start=Clock::now();
    const double sa_total_ms=std::max(1.0,std::chrono::duration<double,std::milli>(deadline-sa_start).count());
    std::uniform_real_distribution<double> u01(0.0,1.0);
    int sa_iter=0;
    double best_max_x=0.0;
    for(const auto& pl:best.placements) best_max_x=std::max(best_max_x,pl.box.x1);
    auto make_context=[&](double time_frac,double temp_frac) -> std::vector<double> {
      double sets_frac=static_cast<double>(best.sets)/static_cast<double>(std::max(1,p.n_ub));
      double gap_frac=(p.L>0.0)?(p.L-best_max_x)/p.L:0.0;
      double temp_log=std::log(std::max(1.0,temp_frac*200.0))/std::log(200.0);
      double iter_log=std::log(static_cast<double>(sa_iter+1))/std::log(1000.0);
      double score_frac=best_score/(static_cast<double>(p.n_ub)*10000.0+p.L);
      return {time_frac,sets_frac,0.0,gap_frac,temp_log,iter_log,score_frac};
    };

    while(Clock::now()<deadline && best.sets<p.n_ub) {
      double elapsed_ms=std::chrono::duration<double,std::milli>(Clock::now()-sa_start).count();
      double frac=std::clamp(elapsed_ms/sa_total_ms,0.0,1.0);
      double temp=200.0*std::pow(0.005,frac); // cools 200.0 -> 1.0
      double time_frac=std::clamp(1.0-elapsed_ms/sa_total_ms,0.0,1.0);

      std::vector<double> ctx=make_context(time_frac,temp);
      int op=bandit.select_operator(ctx);
      StrategyState cand_state=apply_rl_operator(op,cur_state,guidance,p,rng);
      double cand_score=0.0;
      auto cand_sol=one_run_guided(p,cand_state,guidance,deadline,cand_score,cur_score);

      if(Clock::now()>=deadline && cand_sol.sets<best.sets) break;

      double reward=0.0;
      if(cand_score>best_score && (cand_sol.sets>best.sets ||
         (cand_sol.sets==best.sets && cand_sol.sets>0)) && validate(p,cand_sol).ok) {
        best=std::move(cand_sol);
        best_score=cand_score;
        best_state=cand_state;
        cur_score=cand_score;
        cur_state=std::move(cand_state);
        best_max_x=0.0;
        for(const auto& pl:best.placements) best_max_x=std::max(best_max_x,pl.box.x1);
        reward=10.0;
      } else if(cand_score>cur_score) {
        cur_score=cand_score;
        cur_state=std::move(cand_state);
        reward=3.0;
      } else {
        double delta=cand_score-cur_score;
        double prob=std::exp(std::max(-50.0,delta/std::max(1.0,temp)));
        if(u01(rng)<prob) {
          cur_score=cand_score;
          cur_state=std::move(cand_state);
          reward=1.0;
        } else {
          reward=0.0;
        }
      }
      bandit.update_reward(op,reward,ctx);
      ++sa_iter;
    }
  }

  return best;
}
}
