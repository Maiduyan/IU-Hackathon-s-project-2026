# Geometry and validation

All placement coordinates are transformed from the original polygon vertices.
The output preserves their count and order. `fit_rigid` recovers rotation and
translation with a 2D Procrustes fit and rejects residuals above `1e-6` mm.

Collision checks use the raw Euclidean distance between full line segments, with
intersection and containment tests. Search uses a clearance of 1.06 mm, the
same safety margin as two 0.53 mm offsets. The independent validator accepts
distances of at least 1.0 mm. Circle to circle and circle to polygon cases are
handled directly. An 80 mm spatial grid limits narrow-phase comparisons.

Clipper2 is vendored and linked as specified in the project report. This
implementation uses raw exact distance instead of Clipper2's polygon offset
for its clearance decisions; this avoids approximating round arcs.
