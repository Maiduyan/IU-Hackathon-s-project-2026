#include "io_json.h"
#include "geometry.h"
#include <nlohmann/json.hpp>
#include <cmath>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <stdexcept>
#include <unordered_map>
#ifdef _WIN32
#include <io.h>
#include <windows.h>
#else
#include <unistd.h>
#endif

namespace nest {
using json=nlohmann::json;
Problem read_problem(const std::string& file) {
  std::ifstream f(file,std::ios::binary);if(!f) throw std::runtime_error("cannot open input");
  json j=json::parse(f);Problem p;p.L=j.at("L").get<double>();p.W=j.at("W").get<double>();
  if(p.L<=0||p.W<=0) throw std::runtime_error("invalid fabric size");
  for(const auto& e:j.at("pieces")) {
    PieceType q;q.id=e.at("id").get<std::string>();q.quantity=e.at("quantity").get<int>();
    if(q.quantity<1) throw std::runtime_error("invalid quantity");
    if(e.contains("radius")) {q.circle=true;q.radius=e.at("radius").get<double>();q.area=std::acos(-1.0)*q.radius*q.radius;}
    else {
      for(const auto& v:e.at("vertices")) q.vertices.push_back({v.at(0).get<double>(),v.at(1).get<double>()});
      if(q.vertices.size()<3) throw std::runtime_error("invalid polygon");
      q.area=polygon_area(q.vertices);
    }
    p.area_set+=q.area*q.quantity;p.types.push_back(std::move(q));
  }
  if(p.area_set<=0) throw std::runtime_error("zero set area");
  p.n_ub=std::max(0,static_cast<int>(std::floor(p.L*p.W/p.area_set+1e-10)));
  return p;
}
Solution read_solution(const Problem& p,const std::string& file) {
  std::ifstream f(file,std::ios::binary);if(!f) throw std::runtime_error("cannot open output");
  json j=json::parse(f);if(!j.is_object()||j.size()!=1||!j.contains("placements")||!j["placements"].is_array())
    throw std::runtime_error("output must contain only placements array");
  std::unordered_map<std::string,int> ids;
  for(size_t i=0;i<p.types.size();++i) ids[p.types[i].id]=static_cast<int>(i);
  Solution s;
  for(const auto& e:j["placements"]) {
    Placement v;v.set_id=e.at("set_id").get<int>();
    auto it=ids.find(e.at("piece_id").get<std::string>());
    if(it==ids.end()) throw std::runtime_error("unknown piece_id");
    v.type=it->second;v.circle=p.types[v.type].circle;
    if(v.circle) {
      if(!e.contains("center")||e.contains("vertices")) throw std::runtime_error("circle output format");
      v.center={e["center"].at(0).get<double>(),e["center"].at(1).get<double>()};
      double r=p.types[v.type].radius;v.box={v.center.x-r,v.center.y-r,v.center.x+r,v.center.y+r};
    } else {
      if(!e.contains("vertices")||e.contains("center")) throw std::runtime_error("polygon output format");
      for(const auto& x:e["vertices"]) v.vertices.push_back({x.at(0).get<double>(),x.at(1).get<double>()});
      if(v.vertices.size()!=p.types[v.type].vertices.size()) throw std::runtime_error("vertex count mismatch");
      v.box=bounds(v.vertices);
    }
    s.sets=std::max(s.sets,v.set_id);s.placements.push_back(std::move(v));
  }
  return s;
}
static void number(std::string& s,double x) {
  if(std::abs(x)<5e-11) x=0;
  char buf[80];std::snprintf(buf,sizeof(buf),"%.10f",x);s+=buf;
}
void write_solution(const Problem& p,const Solution& sol,const std::string& file) {
  std::string out="{\"placements\":[";
  for(size_t i=0;i<sol.placements.size();++i) {
    const auto& v=sol.placements[i];if(i) out+=',';
    out+="{\"set_id\":"+std::to_string(v.set_id)+",\"piece_id\":"+json(p.types[v.type].id).dump();
    if(v.circle) {
      out+=",\"center\":[";number(out,v.center.x);out+=',';number(out,v.center.y);out+=']';
    } else {
      out+=",\"vertices\":[";
      for(size_t k=0;k<v.vertices.size();++k) {
        if(k) out+=',';out+='[';number(out,v.vertices[k].x);out+=',';number(out,v.vertices[k].y);out+=']';
      }
      out+=']';
    }
    out+='}';
  }
  out+="]}\n";
  std::string tmp=file+".tmp";
  FILE* f=std::fopen(tmp.c_str(),"wb");if(!f) throw std::runtime_error("cannot open output tmp");
  bool good=std::fwrite(out.data(),1,out.size(),f)==out.size() && std::fflush(f)==0;
#ifdef _WIN32
  good=good&&_commit(_fileno(f))==0;
#else
  good=good&&fsync(fileno(f))==0;
#endif
  int close_status=std::fclose(f);
  good=good&&close_status==0;
  if(!good) throw std::runtime_error("output write failed");
#ifdef _WIN32
  if(!MoveFileExA(tmp.c_str(),file.c_str(),MOVEFILE_REPLACE_EXISTING|MOVEFILE_WRITE_THROUGH))
    throw std::runtime_error("atomic rename failed");
#else
  std::filesystem::rename(tmp,file);
#endif
}
}
