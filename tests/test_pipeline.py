#!/usr/bin/env python3
"""Unit and integration tests for sweep grid expansion, report parsing, and Pareto calculation."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

from generate_report import compute_pareto_frontier, generate_all_reports  # noqa: E402
from parse_reports import normalize_run, parse_openroad_reports  # noqa: E402
from run_sweep import expand_sweep_grid  # noqa: E402


class TestPPAPipeline(unittest.TestCase):
    def test_expand_sweep_grid(self) -> None:
        cfg = {
            "design_name": "rv32i_core",
            "pdk": "sky130A",
            "parameters": {
                "clock_period_ns": [8.0, 10.0],
                "fp_core_util": [40, 55],
                "pl_target_density_pct": [50],
                "fp_aspect_ratio": [1.0],
            },
        }
        grid = expand_sweep_grid(cfg)
        self.assertEqual(len(grid), 4)
        self.assertEqual(grid[0]["run_id"], "tclk8p0_util40_dens50_ar1p0")

    def test_parse_openlane_and_pareto(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            def make_run(name: str, tclk: float, util: int, wns: float, area: float, pwr_w: float, drc: int) -> None:
                rdir = root / name
                (rdir / "final").mkdir(parents=True)
                (rdir / "run_meta.json").write_text(json.dumps({
                    "run_id": name,
                    "clock_period_ns": tclk,
                    "fp_core_util": util,
                    "pl_target_density_pct": util + 8,
                    "fp_aspect_ratio": 1.0,
                }), encoding="utf-8")
                (rdir / "final" / "metrics.json").write_text(json.dumps({
                    "timing__setup__ws": wns,
                    "timing__setup__tns": min(0.0, wns * 3),
                    "timing__hold__ws": 0.12,
                    "design__instance__area": area,
                    "design__instance__utilization": util / 100.0,
                    "power__total": pwr_w,
                    "power__internal": pwr_w * 0.5,
                    "power__switching": pwr_w * 0.45,
                    "power__leakage": pwr_w * 0.05,
                    "route__drc_errors": drc,
                    "route__wirelength": 45000,
                }), encoding="utf-8")

            # Fast & slightly larger (Pareto)
            make_run("r_fast", 6.5, 45, 0.10, 22000.0, 0.0042, 0)
            # Slower & smallest & lowest power (Pareto)
            make_run("r_small", 10.0, 65, 0.45, 16500.0, 0.0028, 0)
            # Dominated by r_fast (slower, larger, higher power)
            make_run("r_dom", 8.0, 40, 0.05, 24000.0, 0.0048, 0)
            # Timing fail (excluded from Pareto)
            make_run("r_fail", 5.0, 70, -0.42, 16000.0, 0.0055, 2)

            runs = [normalize_run(root / n) for n in ["r_fast", "r_small", "r_dom", "r_fail"]]
            frontier = compute_pareto_frontier(runs)
            frontier_ids = {r["run_id"] for r in frontier}
            self.assertEqual(frontier_ids, {"r_fast", "r_small"})

            out_dir = root / "out"
            tpl = SCRIPTS_DIR / "dashboard_template.html"
            outs = generate_all_reports(runs, out_dir, tpl)
            self.assertTrue(outs["json"].is_file())
            self.assertTrue(outs["markdown"].is_file())
            self.assertTrue(outs["html"].is_file())
            self.assertIn("r_fast", outs["markdown"].read_text(encoding="utf-8"))

    def test_parse_openroad_text_reports(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            rpt_dir = Path(tmp)
            (rpt_dir / "04_wns.rpt").write_text("wns max 0.24\n", encoding="utf-8")
            (rpt_dir / "04_tns.rpt").write_text("tns max 0.00\n", encoding="utf-8")
            (rpt_dir / "04_sta_hold.rpt").write_text("  0.11  slack (MET)\n", encoding="utf-8")
            (rpt_dir / "04_area.rpt").write_text("Design area 18420 u^2 52% utilization.\n", encoding="utf-8")
            (rpt_dir / "04_power.rpt").write_text(
                "Total  1.20e-03  1.10e-03  5.00e-05  2.35e-03  100.0%\n",
                encoding="utf-8",
            )
            (rpt_dir / "04_drc.rpt").write_text("", encoding="utf-8")

            parsed = parse_openroad_reports(rpt_dir)
            self.assertAlmostEqual(parsed["wns_ns"], 0.24)
            self.assertAlmostEqual(parsed["area_um2"], 18420.0)
            self.assertAlmostEqual(parsed["total_power_mw"], 2.35)
            self.assertEqual(parsed["drc_violations"], 0)


if __name__ == "__main__":
    unittest.main()
