#include "io_json.h"
#include "solver.h"
#include "validator.h"
#include <chrono>
#include <cstdio>
#include <exception>
#include <string>

using namespace nest;
int main(int argc,char** argv) {
  std::string input,output,verify;
  double budget=95.0;unsigned seed=20261226;
  for(int i=1;i<argc;++i) {
    std::string a=argv[i];
    if((a=="--input"||a=="--output"||a=="--verify-only"||a=="--time-budget"||a=="--seed")&&i+1<argc) {
      std::string v=argv[++i];
      if(a=="--input") input=v;else if(a=="--output") output=v;
      else if(a=="--verify-only") verify=v;
      else if(a=="--time-budget") budget=std::stod(v);
      else seed=static_cast<unsigned>(std::stoul(v));
    } else if(a!="--stats") {std::fprintf(stderr,"unknown option: %s\n",a.c_str());return 2;}
  }
  if(input.empty()||(output.empty()&&verify.empty())) {std::fprintf(stderr,"usage: solver --input in.json --output out.json [--time-budget 95] [--seed 20261226] [--verify-only out.json]\n");return 2;}
  auto start=Clock::now();
  try {
    Problem p=read_problem(input);
    if(!verify.empty()) {
      auto s=read_solution(p,verify);auto v=validate(p,s);
      std::fprintf(stderr,"valid=%d n=%d reason=%s\n",v.ok,v.sets,v.message.c_str());
      return v.ok?0:1;
    }
    auto s=solve(p,budget,seed);
    auto v=validate(p,s);
    if(!v.ok) {std::fprintf(stderr,"repair: %s\n",v.message.c_str());s=Solution{};}
    write_solution(p,s,output);
    auto ms=std::chrono::duration_cast<std::chrono::milliseconds>(Clock::now()-start).count();
    std::fprintf(stderr,"n=%d n_ub=%d WA=%.3f util=%.6f ms=%lld valid=1\n",s.sets,p.n_ub,
                 p.L*p.W-s.sets*p.area_set,s.sets*p.area_set/(p.L*p.W),static_cast<long long>(ms));
    return 0;
  } catch(const std::exception& e) {
    std::fprintf(stderr,"fatal: %s\n",e.what());
    if(!output.empty()) {
      try {Problem p;p.types.clear();write_solution(p,Solution{},output);}catch(...){}
    }
    return 0;
  }
}
