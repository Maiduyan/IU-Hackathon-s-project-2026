"""Comprehensive unit tests for TV3 exact geometry primitives & 5-rule Local Checker."""

from __future__ import annotations

import json
import math
import tempfile
import unittest
from pathlib import Path

from tools.checker import parse_problem_input, verify_files, verify_solution
from tools.geometry_exact import (
    circle_to_circle_distance,
    circle_to_polygon_distance,
    fit_proper_rigid_2d,
    polygon_area,
    polygon_to_polygon_distance,
    transform_vertices,
)


def _sample_input_dict() -> dict:
    # A concave U-shape + a small circle that can even nest inside the U-pocket!
    u_verts = [
        [0.0, 0.0],
        [200.0, 0.0],
        [200.0, 200.0],
        [160.0, 200.0],
        [160.0, 40.0],
        [40.0, 40.0],
        [40.0, 200.0],
        [0.0, 200.0],
    ]
    return {
        "fabric": {"L": 6000.0, "W": 1500.0},
        "min_clearance": 1.0,
        "pieces": [
            {"id": "u_panel", "type": "polygon", "quantity": 1, "vertices": u_verts},
            {"id": "disc", "type": "circle", "quantity": 1, "center": [0.0, 0.0], "radius": 30.0},
        ],
    }


def _make_valid_output(problem, *, angle_rad: float = 0.0, set_id: int = 0) -> dict:
    u_spec = problem.pieces["u_panel"]
    u_placed = transform_vertices(u_spec.vertices, angle_rad, 100.0, 100.0)
    # Place circle centered cleanly inside the U-pocket at (200, 220) when angle=0:
    # Pocket is x in [140, 260], y in [140, 300]; at (200, 220), distance to inner walls is 60, 80 -> clearance 30mm!
    c_center = transform_vertices([(100.0, 120.0)], angle_rad, 100.0, 100.0)[0]
    return {
        "placements": [
            {
                "set_id": set_id,
                "piece_id": "u_panel",
                "type": "polygon",
                "vertices": [[round(x, 10), round(y, 10)] for x, y in u_placed],
            },
            {
                "set_id": set_id,
                "piece_id": "disc",
                "type": "circle",
                "center": [round(c_center[0], 10), round(c_center[1], 10)],
                "radius": 30.0,
            },
        ]
    }


class TestExactGeometry(unittest.TestCase):
    def test_rigid_transform_fit_exact(self) -> None:
        verts = [(0.0, 0.0), (120.5, 0.0), (120.5, 45.25), (30.0, 90.75), (0.0, 60.0)]
        theta = 1.23456789
        moved = transform_vertices(verts, theta, 412.345678901, 287.654321098)
        fit = fit_proper_rigid_2d(verts, moved)
        self.assertLess(fit.max_error, 1e-12)
        self.assertAlmostEqual(fit.angle_rad, theta, places=12)

    def test_circle_to_circle_analytical(self) -> None:
        res_ok = circle_to_circle_distance((0.0, 0.0), 50.0, (101.000001, 0.0), 50.0)
        self.assertFalse(res_ok.overlapped)
        self.assertGreater(res_ok.distance, 1.0)

        res_bad = circle_to_circle_distance((0.0, 0.0), 50.0, (100.999999, 0.0), 50.0)
        self.assertFalse(res_bad.overlapped)
        self.assertLess(res_bad.distance, 1.0)

        res_ov = circle_to_circle_distance((0.0, 0.0), 50.0, (80.0, 0.0), 50.0)
        self.assertTrue(res_ov.overlapped)
        self.assertAlmostEqual(res_ov.distance, -20.0, places=9)

    def test_circle_to_concave_polygon_all_cases(self) -> None:
        u_poly = [(0, 0), (200, 0), (200, 200), (160, 200), (160, 40), (40, 40), (40, 200), (0, 200)]
        # 1. Circle neatly inside concave pocket (disjoint!): center (100, 120), r=58.5 -> wall dist = 60 -> clearance = 1.5
        res_pocket = circle_to_polygon_distance((100.0, 120.0), 58.5, u_poly)
        self.assertFalse(res_pocket.overlapped)
        self.assertAlmostEqual(res_pocket.distance, 1.5, places=9)

        # 2. Circle center inside U-shape arm: (20, 100)
        res_inside = circle_to_polygon_distance((20.0, 100.0), 10.0, u_poly)
        self.assertTrue(res_inside.overlapped)
        self.assertLess(res_inside.distance, 0.0)

        # 3. Tiny polygon completely inside a big circle (circle center outside polygon!)
        tiny_sq = [(10.0, 10.0), (12.0, 10.0), (12.0, 12.0), (10.0, 12.0)]
        res_contain = circle_to_polygon_distance((0.0, 0.0), 50.0, tiny_sq)
        self.assertTrue(res_contain.overlapped)
        self.assertLess(res_contain.distance, 0.0)

    def test_nested_polygons_without_edge_intersection(self) -> None:
        outer = [(0.0, 0.0), (100.0, 0.0), (100.0, 100.0), (0.0, 100.0)]
        inner = [(20.0, 20.0), (40.0, 20.0), (40.0, 40.0), (20.0, 40.0)]
        res = polygon_to_polygon_distance(outer, inner)
        self.assertTrue(res.overlapped)
        self.assertEqual(res.distance, 0.0)


class TestLocalCheckerAllFiveRules(unittest.TestCase):
    def setUp(self) -> None:
        self.problem = parse_problem_input(_sample_input_dict())

    def test_valid_nested_concave_and_circle(self) -> None:
        out = _make_valid_output(self.problem, angle_rad=0.37)
        report = verify_solution(self.problem, out)
        self.assertTrue(report.valid, msg=str(report.violations))
        self.assertEqual(report.status, "VALID")
        self.assertEqual(report.n_effective, 1)
        self.assertGreaterEqual(report.min_clearance_mm or 0.0, 29.9)
        expected_set_area = (200 * 200 - 120 * 160) + math.pi * 30.0 * 30.0
        self.assertAlmostEqual(report.set_area, expected_set_area, places=6)
        self.assertAlmostEqual(report.wa, 6000.0 * 1500.0 - expected_set_area, places=6)

    def test_valid_empty_solution(self) -> None:
        report = verify_solution(self.problem, {"placements": []})
        self.assertTrue(report.valid)
        self.assertEqual(report.status, "VALID_EMPTY")
        self.assertEqual(report.n_effective, 0)
        self.assertAlmostEqual(report.wa, 6000.0 * 1500.0, places=6)

    def test_rule0_schema_extra_keys_and_timeout(self) -> None:
        out = _make_valid_output(self.problem)
        out["debug_info"] = "leaked"
        report = verify_solution(self.problem, out)
        self.assertFalse(report.valid)
        self.assertEqual(report.n_effective, 0)
        self.assertEqual(report.violations[0].code, "SCHEMA_EXTRA_KEYS")

        out_clean = _make_valid_output(self.problem)
        rep_to = verify_solution(self.problem, out_clean, runtime_sec=120.001)
        self.assertFalse(rep_to.valid)
        self.assertEqual(rep_to.status, "TIMEOUT")
        self.assertEqual(rep_to.n_effective, 0)
        self.assertAlmostEqual(rep_to.wa, 6000.0 * 1500.0, places=6)

    def test_rule0_low_precision_warning_and_strict_mode(self) -> None:
        out = _make_valid_output(self.problem, angle_rad=0.37)
        # Round to 6 decimals -> still passes rigid tol (~1e-6) or emits warning
        out["placements"][0]["vertices"] = [[round(x, 6), round(y, 6)] for x, y in out["placements"][0]["vertices"]]
        raw = json.dumps(out)
        rep_warn = verify_solution(self.problem, out, raw_output_text=raw, strict_precision=False)
        self.assertTrue(any("fewer than 9 decimal" in w for w in rep_warn.warnings))
        rep_strict = verify_solution(self.problem, out, raw_output_text=raw, strict_precision=True)
        self.assertFalse(rep_strict.valid)
        self.assertTrue(any(v.code == "PRECISION_BELOW_9_DECIMALS" for v in rep_strict.violations))

    def test_rule1_incomplete_and_nonconsecutive_sets(self) -> None:
        out = _make_valid_output(self.problem)
        out["placements"].pop()  # Missing disc
        rep = verify_solution(self.problem, out)
        self.assertFalse(rep.valid)
        self.assertEqual(rep.status, "INVALID_SET")
        self.assertEqual(rep.violations[0].code, "INCOMPLETE_SET")

        # Gap in set_id (0 and 2, missing 1)
        out_gap = _make_valid_output(self.problem, set_id=0)
        out2 = _make_valid_output(self.problem, set_id=2)
        for p in out2["placements"]:
            if "vertices" in p:
                p["vertices"] = [[x + 500.0, y] for x, y in p["vertices"]]
            else:
                p["center"] = [p["center"][0] + 500.0, p["center"][1]]
        out_gap["placements"].extend(out2["placements"])
        rep_gap = verify_solution(self.problem, out_gap)
        self.assertFalse(rep_gap.valid)
        self.assertTrue(any(v.code == "SET_ID_NON_CONSECUTIVE" for v in rep_gap.violations))

        # Bool set_id rejected
        out_bool = _make_valid_output(self.problem)
        out_bool["placements"][0]["set_id"] = True
        rep_bool = verify_solution(self.problem, out_bool)
        self.assertFalse(rep_bool.valid)
        self.assertTrue(any(v.code == "INVALID_SET_ID" for v in rep_bool.violations))

    def test_rule2_and_3_vertices_mirror_order_scale_and_circle(self) -> None:
        # Simplified polygon (missing 1 vertex -> KT-01)
        out_simp = _make_valid_output(self.problem)
        out_simp["placements"][0]["vertices"].pop()
        rep_simp = verify_solution(self.problem, out_simp)
        self.assertFalse(rep_simp.valid)
        self.assertEqual(rep_simp.violations[0].code, "VERTEX_COUNT_MISMATCH")

        # Mirrored polygon (reflection det=-1)
        out_mir = _make_valid_output(self.problem)
        verts = out_mir["placements"][0]["vertices"]
        out_mir["placements"][0]["vertices"] = [[400.0 - x, y] for x, y in verts]
        # Move circle out of way
        out_mir["placements"][1]["center"] = [1000.0, 500.0]
        rep_mir = verify_solution(self.problem, out_mir)
        self.assertFalse(rep_mir.valid)
        self.assertEqual(rep_mir.violations[0].code, "RIGID_TRANSFORM_MIRRORED")

        # Reversed vertex order
        out_rev = _make_valid_output(self.problem)
        out_rev["placements"][0]["vertices"] = list(reversed(out_rev["placements"][0]["vertices"]))
        rep_rev = verify_solution(self.problem, out_rev)
        self.assertFalse(rep_rev.valid)
        self.assertEqual(rep_rev.violations[0].code, "VERTEX_ORDER_REVERSED")

        # Cyclically shifted vertex order
        out_sh = _make_valid_output(self.problem)
        v = out_sh["placements"][0]["vertices"]
        out_sh["placements"][0]["vertices"] = v[2:] + v[:2]
        rep_sh = verify_solution(self.problem, out_sh)
        self.assertFalse(rep_sh.valid)
        self.assertEqual(rep_sh.violations[0].code, "VERTEX_ORDER_SHIFTED")

        # Perturbation > 1e-6 mm fails
        out_pert = _make_valid_output(self.problem)
        out_pert["placements"][0]["vertices"][0][0] += 5e-6
        rep_pert = verify_solution(self.problem, out_pert)
        self.assertFalse(rep_pert.valid)
        self.assertEqual(rep_pert.violations[0].code, "RIGID_TRANSFORM_ERROR")

        # Circle radius mismatch > 1e-6
        out_cr = _make_valid_output(self.problem)
        out_cr["placements"][1]["radius"] = 30.00001
        rep_cr = verify_solution(self.problem, out_cr)
        self.assertFalse(rep_cr.valid)
        self.assertEqual(rep_cr.violations[0].code, "CIRCLE_RADIUS_MISMATCH")

        # Circle exported as polygon (KT-02 violation)
        out_cp = _make_valid_output(self.problem)
        out_cp["placements"][1] = {
            "set_id": 0,
            "piece_id": "disc",
            "vertices": [[500, 500], [560, 500], [560, 560], [500, 560]],
        }
        rep_cp = verify_solution(self.problem, out_cp)
        self.assertFalse(rep_cp.valid)
        self.assertEqual(rep_cp.violations[0].code, "CIRCLE_POLYGONIZED")

    def test_rule4_boundary_containment_and_kt04_rotation(self) -> None:
        out_oob = _make_valid_output(self.problem)
        # Shift polygon to x=-0.0001
        out_oob["placements"][0]["vertices"] = [[x - 100.0001, y] for x, y in out_oob["placements"][0]["vertices"]]
        rep = verify_solution(self.problem, out_oob)
        self.assertFalse(rep.valid)
        self.assertTrue(any(v.code == "OUT_OF_BOUNDS_POLYGON" for v in rep.violations))

        # Circle slightly past top edge y_c = W - r + 1e-5
        out_coob = _make_valid_output(self.problem)
        out_coob["placements"][1]["center"] = [500.0, 1500.0 - 30.0 + 1e-5]
        rep_c = verify_solution(self.problem, out_coob)
        self.assertFalse(rep_c.valid)
        self.assertTrue(any(v.code == "OUT_OF_BOUNDS_CIRCLE" for v in rep_c.violations))

        # KT-04: Piece taller than W=1500mm (1850mm), rotated 90 deg fits cleanly!
        kt04_prob = parse_problem_input(
            {
                "fabric": {"L": 6000.0, "W": 1500.0},
                "pieces": [
                    {"id": "long_bar", "type": "polygon", "vertices": [[0, 0], [100, 0], [100, 1850], [0, 1850]]}
                ],
            }
        )
        self.assertTrue(kt04_prob.exceeds_sheet_width)
        rot90 = transform_vertices(kt04_prob.pieces["long_bar"].vertices, math.pi / 2.0, 1860.0, 10.0)
        rep_kt04 = verify_solution(
            kt04_prob,
            {"placements": [{"set_id": 0, "piece_id": "long_bar", "vertices": [[x, y] for x, y in rot90]}]},
        )
        self.assertTrue(rep_kt04.valid, msg=str(rep_kt04.violations))

    def test_rule5_pairwise_clearance_and_danger_zone(self) -> None:
        # Place circle inside U-pocket right near inner wall x=140:
        # Circle radius=30, center at (170.9999, 220) -> clearance = 0.9999 < 1.0 -> FAIL
        out_fail = _make_valid_output(self.problem, angle_rad=0.0)
        out_fail["placements"][1]["center"] = [140.0 + 30.0 + 0.9999, 220.0]
        rep_fail = verify_solution(self.problem, out_fail)
        self.assertFalse(rep_fail.valid)
        self.assertEqual(rep_fail.violations[0].code, "CLEARANCE_VIOLATION")
        self.assertIsNotNone(rep_fail.violations[0].point_a)
        self.assertIsNotNone(rep_fail.violations[0].point_b)

        # Danger zone: clearance = 1.000001 -> VALID with warning
        out_dz = _make_valid_output(self.problem, angle_rad=0.0)
        out_dz["placements"][1]["center"] = [140.0 + 30.0 + 1.000001, 220.0]
        rep_dz = verify_solution(self.problem, out_dz)
        self.assertTrue(rep_dz.valid, msg=str(rep_dz.violations))
        self.assertTrue(any("danger zone" in w for w in rep_dz.warnings))

    def test_tl02_extension_hooks_defect_zone_and_grain_angle(self) -> None:
        raw = _sample_input_dict()
        raw["defect_zones"] = [{"x": 110.0, "y": 110.0, "width": 20.0, "height": 20.0}]
        raw["pieces"][0]["allowed_angles_deg"] = [0.0, 180.0]
        prob = parse_problem_input(raw)

        # Piece rotated 20 deg and overlapping defect zone (110..130, 110..130)
        out = _make_valid_output(prob, angle_rad=math.radians(20.0))

        # Standard rules ignore extension hooks
        rep_std = verify_solution(prob, out, enable_extensions=False)
        self.assertTrue(rep_std.valid)

        # Finals extension mode flags BOTH defect zone and grain angle violations
        rep_ext = verify_solution(prob, out, enable_extensions=True)
        self.assertFalse(rep_ext.valid)
        codes = {v.code for v in rep_ext.violations}
        self.assertIn("EXT_DEFECT_ZONE_OVERLAP", codes)
        self.assertIn("EXT_GRAIN_ANGLE_VIOLATION", codes)

    def test_verify_files_corrupted_json_kt03(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            in_p = Path(td) / "in.json"
            out_p = Path(td) / "out.json"
            in_p.write_text(json.dumps(_sample_input_dict()), encoding="utf-8")
            out_p.write_text('DEBUG: starting solver...\n{"placements": []}', encoding="utf-8")
            rep = verify_files(in_p, out_p)
            self.assertFalse(rep.valid)
            self.assertEqual(rep.violations[0].code, "INVALID_JSON_SYNTAX")

    def test_official_btc_web_schema_instances_and_center_only_circle(self) -> None:
        raw_in = {
            "L": 6000,
            "W": 1500,
            "pieces": [
                {"id": "A", "quantity": 2, "vertices": [[0, 0], [50, 0], [50, 50], [0, 50]]},
                {"id": "C", "quantity": 1, "radius": 20.0},
            ],
        }
        prob = parse_problem_input(raw_in)
        # Valid official web output: set_id=1, piece_id="A1","A2","C1", circle has center ONLY
        out_ok = {
            "placements": [
                {"set_id": 1, "piece_id": "A1", "vertices": [[10, 10], [60, 10], [60, 60], [10, 60]]},
                {"set_id": 1, "piece_id": "A2", "vertices": [[70, 10], [120, 10], [120, 60], [70, 60]]},
                {"set_id": 1, "piece_id": "C1", "center": [200, 50]},
            ]
        }
        rep_ok = verify_solution(prob, out_ok)
        self.assertTrue(rep_ok.valid, msg=str(rep_ok.violations))
        self.assertEqual(rep_ok.n_effective, 1)

        # Duplicate instance ID ("A1" twice instead of "A1" and "A2") must fail
        out_dup = {
            "placements": [
                {"set_id": 1, "piece_id": "A1", "vertices": [[10, 10], [60, 10], [60, 60], [10, 60]]},
                {"set_id": 1, "piece_id": "A1", "vertices": [[70, 10], [120, 10], [120, 60], [70, 60]]},
                {"set_id": 1, "piece_id": "C1", "center": [200, 50]},
            ]
        }
        rep_dup = verify_solution(prob, out_dup)
        self.assertFalse(rep_dup.valid)
        self.assertTrue(any(v.code == "DUPLICATE_PIECE_INSTANCE" for v in rep_dup.violations))


if __name__ == "__main__":
    unittest.main()
