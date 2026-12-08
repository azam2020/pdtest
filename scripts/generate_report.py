#!/usr/bin/env python3
"""Compute Pareto-optimal PPA runs and generate Markdown + HTML trade-off reports."""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from parse_reports import normalize_run

REPO_ROOT = Path(__file__).resolve().parent.parent


def is_dominated(candidate: dict[str, Any], other: dict[str, Any]) -> bool:
    """Return True if `other` is at least as good in all PPA objectives and strictly better in >=1."""
    f_c = candidate.get("effective_fmax_mhz")
    a_c = candidate.get("area_um2")
    p_c = candidate.get("total_power_mw")
    f_o = other.get("effective_fmax_mhz")
    a_o = other.get("area_um2")
    p_o = other.get("total_power_mw")

    if None in (f_c, a_c, p_c, f_o, a_o, p_o):
        return False

    no_worse = (f_o >= f_c) and (a_o <= a_c) and (p_o <= p_c)
    strictly_better = (f_o > f_c) or (a_o < a_c) or (p_o < p_c)
    return no_worse and strictly_better


def compute_pareto_frontier(runs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Mark `pareto_optimal` on signoff-passing runs and return the frontier subset."""
    passing = [
        r for r in runs
        if r.get("signoff_pass")
        and r.get("effective_fmax_mhz") is not None
        and r.get("area_um2") is not None
        and r.get("total_power_mw") is not None
    ]
    for r in runs:
        r["pareto_optimal"] = False

    frontier: list[dict[str, Any]] = []
    for cand in passing:
        if not any(is_dominated(cand, other) for other in passing if other is not cand):
            cand["pareto_optimal"] = True
            frontier.append(cand)

    frontier.sort(key=lambda r: -(r.get("effective_fmax_mhz") or 0.0))
    return frontier


def _fmt(val: Any, suffix: str = "", digits: int = 2) -> str:
    if val is None:
        return "N/A"
    if isinstance(val, bool):
        return "PASS" if val else "FAIL"
    if isinstance(val, int):
        return f"{val}{suffix}"
    if isinstance(val, float):
        return f"{val:.{digits}f}{suffix}"
    return f"{val}{suffix}"


def generate_markdown_report(runs: list[dict[str, Any]], frontier: list[dict[str, Any]]) -> str:
    """Format a structured Physical Design PPA Trade-Off Markdown report."""
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    passing = [r for r in runs if r.get("signoff_pass")]

    lines = [
        "# RV32I Core — Automated PPA Trade-Off Report",
        "",
        f"- **Generated:** {now}",
        f"- **Total Sweep Points:** {len(runs)}",
        f"- **Signoff Passing (Setup >= 0, Hold >= 0, DRC = 0):** {len(passing)}",
        f"- **Pareto-Optimal Points:** {len(frontier)}",
        "",
    ]

    if frontier:
        best_fmax = max(frontier, key=lambda r: r["effective_fmax_mhz"])
        min_area = min(frontier, key=lambda r: r["area_um2"])
        min_power = min(frontier, key=lambda r: r["total_power_mw"])
        lines.extend([
            "## Key Design Winners (Signoff-Clean)",
            "",
            f"- **Peak Effective Fmax:** `{best_fmax['run_id']}` — "
            f"**{best_fmax['effective_fmax_mhz']:.2f} MHz** "
            f"(Area: {best_fmax['area_um2']:.1f} um^2, Power: {best_fmax['total_power_mw']:.3f} mW)",
            f"- **Minimum Silicon Area:** `{min_area['run_id']}` — "
            f"**{min_area['area_um2']:.1f} um^2** "
            f"(Fmax: {min_area['effective_fmax_mhz']:.2f} MHz, Power: {min_area['total_power_mw']:.3f} mW)",
            f"- **Minimum Total Power:** `{min_power['run_id']}` — "
            f"**{min_power['total_power_mw']:.3f} mW** "
            f"(Fmax: {min_power['effective_fmax_mhz']:.2f} MHz, Area: {min_power['area_um2']:.1f} um^2)",
            "",
        ])

    lines.extend([
        "## Full Sweep Matrix",
        "",
        "| Run ID | Tclk (ns) | Util (%) | Dens (%) | WNS (ns) | TNS (ns) | Eff. Fmax (MHz) | Area (um^2) | Power (mW) | DRC | Signoff | Pareto |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|:---:|:---:|",
    ])

    ordered = sorted(runs, key=lambda r: (not r.get("signoff_pass", False), -(r.get("effective_fmax_mhz") or 0.0)))
    for r in ordered:
        lines.append(
            f"| `{r['run_id']}` | {_fmt(r.get('clock_period_ns'))} | {_fmt(r.get('fp_core_util'), digits=0)} | "
            f"{_fmt(r.get('pl_target_density_pct'), digits=0)} | {_fmt(r.get('wns_ns'), digits=3)} | "
            f"{_fmt(r.get('tns_ns'), digits=3)} | {_fmt(r.get('effective_fmax_mhz'))} | "
            f"{_fmt(r.get('area_um2'), digits=1)} | {_fmt(r.get('total_power_mw'), digits=3)} | "
            f"{_fmt(r.get('drc_violations'))} | {_fmt(r.get('signoff_pass'))} | "
            f"{'YES' if r.get('pareto_optimal') else '-'} |"
        )

    lines.extend([
        "",
        "## Physical Design Observations",
        "",
        "- **Clock Scaling vs. Area/Power:** Tighter `CLOCK_PERIOD` pushes resizer/ABC toward higher-drive and lower-VT cells, increasing both cell area and leakage/dynamic power.",
        "- **Utilization vs. Routability:** Higher `FP_CORE_UTIL` reduces die area but increases local routing congestion, buffer detours, and DRC pressure.",
        "- **Pareto Selection:** Use the interactive HTML dashboard (`reports/ppa_dashboard.html`) to inspect the Fmax-vs-Area-vs-Power trade-off surface.",
        "",
    ])
    return "\n".join(lines)


def collect_runs(runs_dir: Path) -> list[dict[str, Any]]:
    """Discover and parse all run subdirectories under `runs_dir`."""
    if not runs_dir.is_dir():
        return []
    runs: list[dict[str, Any]] = []
    for child in sorted(runs_dir.iterdir()):
        if child.is_dir():
            runs.append(normalize_run(child))
    return runs


def generate_all_reports(runs: list[dict[str, Any]], output_dir: Path, dashboard_template: Path) -> dict[str, Path]:
    """Write ppa_data.json, PPA_TRADEOFF_REPORT.md, and embedded ppa_dashboard.html."""
    output_dir.mkdir(parents=True, exist_ok=True)
    frontier = compute_pareto_frontier(runs)

    data_payload = {
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "total_runs": len(runs),
        "passing_runs": sum(1 for r in runs if r.get("signoff_pass")),
        "pareto_count": len(frontier),
        "runs": runs,
    }

    json_path = output_dir / "ppa_data.json"
    json_path.write_text(json.dumps(data_payload, indent=2) + "\n", encoding="utf-8")

    md_path = output_dir / "PPA_TRADEOFF_REPORT.md"
    md_path.write_text(generate_markdown_report(runs, frontier), encoding="utf-8")

    html_path = output_dir / "ppa_dashboard.html"
    if dashboard_template.is_file():
        tpl = dashboard_template.read_text(encoding="utf-8")
        embedded = tpl.replace("__EMBEDDED_PPA_DATA__", json.dumps(data_payload))
        html_path.write_text(embedded, encoding="utf-8")

    return {"json": json_path, "markdown": md_path, "html": html_path}


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate PPA Trade-Off Report and HTML dashboard.")
    parser.add_argument("--runs-dir", type=Path, default=REPO_ROOT / "runs")
    parser.add_argument("--output-dir", type=Path, default=REPO_ROOT / "reports")
    parser.add_argument(
        "--template",
        type=Path,
        default=REPO_ROOT / "scripts" / "dashboard_template.html",
    )
    args = parser.parse_args()

    runs = collect_runs(args.runs_dir)
    outputs = generate_all_reports(runs, args.output_dir, args.template)
    print("Generated reports:")
    for kind, path in outputs.items():
        print(f"  {kind}: {path}")


if __name__ == "__main__":
    main()
