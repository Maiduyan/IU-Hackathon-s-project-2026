# Solver

The solver sorts the pieces in a set by raw or bounding-box area and greedily
places whole sets. Candidate lower-left positions come from the bounding-box
corners of already placed pieces. It tests eight rotations for polygons. Search
tries x-first and y-first positions, plus reversed and shuffled piece orders.
Only a complete set is committed. A partial set is discarded.

Each candidate is checked against nearby pieces with segment-to-segment
distance. The fixed seed is `20261226`; no filename or input hash is used.
Search stops when the area upper bound is reached or the time budget expires.
Every candidate solution passes the internal validator before it can become
the best output. An empty valid output is the final fallback.

After 10 seconds of constructive search, the solver tries cylindrical clusters
of one to four sets. It binary searches the period to a 0.5 mm tolerance and
tests collisions with copies shifted by one period on either side. It tiles a
valid cluster across the fabric and checks the resulting output. This stage is
bounded by 40 seconds total, leaving time for final validation and writing.

The search is a reliable baseline. Contact sliding, convex decomposition and
simulated annealing from the design report remain
unimplemented. The measured train density is therefore below its target.
