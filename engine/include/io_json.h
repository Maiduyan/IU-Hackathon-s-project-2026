#pragma once
#include "types.h"
#include <string>
namespace nest {
Problem read_problem(const std::string& file);
Solution read_solution(const Problem& p, const std::string& file);
void write_solution(const Problem& p, const Solution& s, const std::string& file);
}
