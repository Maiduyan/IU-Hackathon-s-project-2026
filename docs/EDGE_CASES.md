# Edge cases

`python tools/gen_synthetic.py` generates 75 deterministic inputs: 30 circle,
20 thin strip, 5 impossible oversized, 10 concave, and 10 boundary cases.
Use `python tools/batch_runner.py --train tests/synthetic --limit 75` to check them.
The Python checker independently checks set completeness, rigid transforms,
fabric bounds, and the 1 mm clearance.
