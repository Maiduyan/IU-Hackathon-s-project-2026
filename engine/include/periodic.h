#pragma once
#include "ml_guidance.h"
#include "types.h"
namespace nest {
// Construct and tile a small periodic cluster, retaining only verified complete sets.
Solution periodic_search(const Problem& p, Clock::time_point deadline,
                         const PieceGuidance* guidance = nullptr);
}
