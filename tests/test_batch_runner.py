"""End-to-end integration tests for synthetic suite, batch_runner.py, and analyze_results.py."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

from tools.analyze_results import (
    load_benchmark_csv,
    render_proposal_markdown,
    render_triage_markdown,
    triage_cases,
)
from tools.batch_runner import _build_solver_argv, run_batch
from tools.synthetic_suite import generate_dataset


class TestBatchRunnerAndAnalyzer(unittest.TestCase):
    def test_windows_paths_with_spaces_and_backslashes(self) -> None:
        cmd = r'"D:\Test Lap\Python\python.exe" "C:\Users\ADMIN\tools\synthetic_suite.py" solve --input {input} --output {output}'
        argv = _build_solver_argv(cmd, r"C:\data\set_000000.json", r"C:\tmp\out.json", is_windows=True)
        self.assertEqual(
            argv,
            [
                r"D:\Test Lap\Python\python.exe",
                r"C:\Users\ADMIN\tools\synthetic_suite.py",
                "solve",
                "--input",
                r"C:\data\set_000000.json",
                "--output",
                r"C:\tmp\out.json",
            ],
        )

        # Also test Windows relative exe with backslashes without placeholders
        exe_argv = _build_solver_argv(r".\build\Release\solver.exe", "in.json", "out.json", is_windows=True)
        self.assertEqual(exe_argv, [r".\build\Release\solver.exe", "--input", "in.json", "--output", "out.json"])

    def test_end_to_end_baseline_vs_metablock_and_triage(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            ds_dir = root / "dataset"
            generate_dataset(ds_dir, count=10, seed=2026)

            py = sys.executable
            suite_script = str(Path(__file__).resolve().parent.parent / "tools" / "synthetic_suite.py")

            base_cmd = f'"{py}" "{suite_script}" solve --mode baseline --input {{input}} --output {{output}}'
            meta_cmd = f'"{py}" "{suite_script}" solve --mode metablock --input {{input}} --output {{output}}'

            base_dir = root / "results_baseline"
            meta_dir = root / "results_metablock"

            base_summary = run_batch(
                dataset_dir=ds_dir,
                solver_cmd=base_cmd,
                out_dir=base_dir,
                label="Baseline BLF",
                workers=2,
                timeout_sec=30.0,
                show_progress=False,
            )
            meta_summary = run_batch(
                dataset_dir=ds_dir,
                solver_cmd=meta_cmd,
                out_dir=meta_dir,
                label="Meta-Block + SA",
                workers=2,
                timeout_sec=30.0,
                show_progress=False,
            )

            self.assertEqual(base_summary["total_tests"], 10)
            self.assertEqual(meta_summary["total_tests"], 10)
            # Every generated output must pass 5-rule Local Checker (0 geometry violations!)
            self.assertEqual(base_summary["valid_count"], 10)
            self.assertEqual(meta_summary["valid_count"], 10)
            # Meta-Block should outperform Baseline in total n & lower WA (and solve KT-04 case #1!)
            self.assertGreater(meta_summary["total_n"], base_summary["total_n"])
            self.assertLess(meta_summary["total_wa_mm2"], base_summary["total_wa_mm2"])

            # Verify triage routes KT-04 missed case #1 on baseline to TV2 and infeasible case #2 to INFEASIBLE
            b_rows = load_benchmark_csv(base_dir / "benchmark.csv")
            c_rows = load_benchmark_csv(meta_dir / "benchmark.csv")

            b_triage = triage_cases(b_rows, low_util_threshold=55.0)
            self.assertEqual(b_triage["expected_infeasible_count"], 1)
            self.assertTrue(
                any(t["primary_error_code"] == "MISSED_OVERSIZED_ROTATION_KT04" for t in b_triage["tv2_tickets"])
            )

            c_triage = triage_cases(c_rows, low_util_threshold=55.0)
            self.assertEqual(c_triage["tv1_count"], 0)
            self.assertEqual(c_triage["expected_infeasible_count"], 1)
            self.assertFalse(
                any(t["primary_error_code"] == "MISSED_OVERSIZED_ROTATION_KT04" for t in c_triage["tv2_tickets"])
            )

            # Verify Markdown outputs render cleanly
            triage_md = render_triage_markdown(b_triage, label="Baseline BLF")
            self.assertIn("MISSED_OVERSIZED_ROTATION_KT04", triage_md)
            prop_md = render_proposal_markdown(b_rows, c_rows)
            self.assertIn("Baseline BLF", prop_md)
            self.assertIn("Meta-Block + SA", prop_md)
            self.assertIn("Tie-breaker", prop_md)

    def test_bug_injection_routed_to_tv1(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            ds_dir = root / "dataset"
            generate_dataset(ds_dir, count=3, seed=2026)
            py = sys.executable
            suite_script = str(Path(__file__).resolve().parent.parent / "tools" / "synthetic_suite.py")
            bug_cmd = f'"{py}" "{suite_script}" solve --mode metablock --inject-bug mirror --input {{input}} --output {{output}}'
            out_dir = root / "results_buggy"
            summary = run_batch(
                dataset_dir=ds_dir,
                solver_cmd=bug_cmd,
                out_dir=out_dir,
                label="Buggy Mirror Solver",
                workers=1,
                show_progress=False,
            )
            # Cases 0 and 1 have placements -> mirror bug triggers -> penalized to n=0!
            self.assertEqual(summary["invalid_penalized_n0_count"], 2)
            rows = load_benchmark_csv(out_dir / "benchmark.csv")
            triage = triage_cases(rows)
            self.assertEqual(triage["tv1_count"], 2)
            self.assertTrue(all(t["primary_error_code"] == "RIGID_TRANSFORM_MIRRORED" for t in triage["tv1_tickets"]))


if __name__ == "__main__":
    unittest.main()
