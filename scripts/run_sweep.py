#!/usr/bin/env python3
"""Orchestrate RTL-to-GDSII PPA parameter sweeps across OpenLane2 or OpenROAD Tcl."""

from __future__ import annotations

import argparse
import itertools
import json
import os
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

from parse_reports import normalize_run

REPO_ROOT = Path(__file__).resolve().parent.parent


def expand_sweep_grid(config: dict[str, Any]) -> list[dict[str, Any]]:
    """Build deterministic parameter combinations from sweep_config.json."""
    params = config["parameters"]
    keys = list(params.keys())
    values = [params[k] for k in keys]
    runs: list[dict[str, Any]] = []
    for combo in itertools.product(*values):
        item = dict(zip(keys, combo))
        run_id = (
            f"tclk{item['clock_period_ns']}_"
            f"util{item['fp_core_util']}_"
            f"dens{item['pl_target_density_pct']}_"
            f"ar{item['fp_aspect_ratio']}"
        ).replace(".", "p")
        item["run_id"] = run_id
        item["pdk"] = config.get("pdk", "sky130A")
        item["design_name"] = config.get("design_name", "rv32i_core")
        runs.append(item)
    return runs


def build_openlane_override(
    base_cfg_path: Path,
    run_params: dict[str, Any],
    out_cfg: Path,
    use_docker: bool,
) -> None:
    """Create a per-run OpenLane config JSON with swept floorplan/clock/density knobs."""
    base_cfg = json.loads(base_cfg_path.read_text(encoding="utf-8"))
    root_prefix = "/work" if use_docker else REPO_ROOT.as_posix()
    rtl_dir = REPO_ROOT / "rtl"
    base_cfg["VERILOG_FILES"] = [
        f"{root_prefix}/rtl/{p.name}" for p in sorted(rtl_dir.glob("*.v"))
    ]
    base_cfg["PNR_SDC_FILE"] = f"{root_prefix}/constraints/rv32i_core.sdc"
    base_cfg["SIGNOFF_SDC_FILE"] = f"{root_prefix}/constraints/rv32i_core.sdc"
    base_cfg["FP_PIN_ORDER_CFG"] = f"{root_prefix}/flow/openlane/pin_order.cfg"

    base_cfg["CLOCK_PERIOD"] = run_params["clock_period_ns"]
    base_cfg["FP_CORE_UTIL"] = run_params["fp_core_util"]
    base_cfg["PL_TARGET_DENSITY_PCT"] = run_params["pl_target_density_pct"]
    base_cfg["FP_ASPECT_RATIO"] = run_params["fp_aspect_ratio"]

    out_cfg.parent.mkdir(parents=True, exist_ok=True)
    out_cfg.write_text(json.dumps(base_cfg, indent=2) + "\n", encoding="utf-8")


def build_command(
    config: dict[str, Any],
    run_params: dict[str, Any],
    run_dir: Path,
    use_docker: bool,
) -> tuple[list[str], dict[str, str]]:
    """Construct the execution command and environment for a single sweep point."""
    mode = config.get("flow_mode", "openlane")
    env = os.environ.copy()
    env.update({
        "CLOCK_PERIOD": str(run_params["clock_period_ns"]),
        "CLOCK_PERIOD_PS": str(int(round(run_params["clock_period_ns"] * 1000))),
        "FP_CORE_UTIL": str(run_params["fp_core_util"]),
        "PL_TARGET_DENSITY": str(round(run_params["pl_target_density_pct"] / 100.0, 3)),
        "FP_ASPECT_RATIO": str(run_params["fp_aspect_ratio"]),
        "PDK": str(run_params["pdk"]),
    })

    if mode == "openlane":
        cfg_file = run_dir / "config.json"
        build_openlane_override(
            REPO_ROOT / "flow" / "openlane" / "config.json",
            run_params,
            cfg_file,
            use_docker=use_docker,
        )
        if use_docker:
            image = config.get("docker_image_openlane", "ghcr.io/efabless/openlane2:latest")
            rel_run = run_dir.relative_to(REPO_ROOT).as_posix()
            pdk_cache = REPO_ROOT / ".volare"
            pdk_cache.mkdir(parents=True, exist_ok=True)
            pdk_family = "asap7" if str(run_params["pdk"]).startswith("asap7") else "sky130"
            shell_cmd = (
                f"if [ ! -d /root/.volare/{run_params['pdk']} ]; then "
                f"volare enable --pdk {pdk_family} $(volare ls-remote --pdk {pdk_family} | head -n 1); "
                f"fi && "
                f"python3 -m openlane --pdk-root /root/.volare --pdk {run_params['pdk']} "
                f"--run-tag {run_params['run_id']} --overwrite /work/{rel_run}/config.json"
            )
            cmd = [
                "docker", "run", "--rm",
                "-v", f"{REPO_ROOT}:/work",
                "-v", f"{pdk_cache}:/root/.volare",
                "-w", "/work",
                image,
                "bash", "-c", shell_cmd,
            ]
        else:
            cmd = [
                "python3", "-m", "openlane",
                "--pdk", str(run_params["pdk"]),
                "--run-tag", run_params["run_id"],
                "--overwrite",
                str(cfg_file),
            ]
        return cmd, env

    if mode == "openroad_tcl":
        if use_docker:
            image = config.get("docker_image_openroad", "openroad/flow-ubuntu22.04-builder:latest")
            rel_run = run_dir.relative_to(REPO_ROOT).as_posix()
            shell_cmd = (
                f"mkdir -p /work/{rel_run}/synth /work/{rel_run}/results /work/{rel_run}/reports && "
                f"export CLOCK_PERIOD={run_params['clock_period_ns']} "
                f"CLOCK_PERIOD_PS={int(round(run_params['clock_period_ns'] * 1000))} "
                f"FP_CORE_UTIL={run_params['fp_core_util']} "
                f"PL_TARGET_DENSITY={round(run_params['pl_target_density_pct'] / 100.0, 3)} "
                f"FP_ASPECT_RATIO={run_params['fp_aspect_ratio']} "
                f"NETLIST_PATH=/work/{rel_run}/synth/rv32i_core_synth.v "
                f"SDC_PATH=/work/constraints/rv32i_core.sdc "
                f"RESULTS_DIR=/work/{rel_run}/results "
                f"REPORTS_DIR=/work/{rel_run}/reports && "
                f"yosys -s /work/flow/openroad_tcl/synth.ys && "
                f"openroad -exit /work/flow/openroad_tcl/run_flow.tcl"
            )
            cmd = ["docker", "run", "--rm", "-v", f"{REPO_ROOT}:/work", "-w", "/work", image, "bash", "-c", shell_cmd]
        else:
            cmd = ["openroad", "-exit", str(REPO_ROOT / "flow" / "openroad_tcl" / "run_flow.tcl")]
        return cmd, env

    raise ValueError(f"Unsupported flow_mode: {mode}")


def execute_single_run(
    config: dict[str, Any],
    run_params: dict[str, Any],
    runs_root: Path,
    use_docker: bool,
    dry_run: bool,
    resume: bool,
) -> dict[str, Any]:
    """Run or dry-run one PPA sweep point and persist run_meta.json."""
    run_dir = runs_root / run_params["run_id"]
    run_dir.mkdir(parents=True, exist_ok=True)
    meta_path = run_dir / "run_meta.json"

    if resume and meta_path.is_file():
        existing = json.loads(meta_path.read_text(encoding="utf-8"))
        if existing.get("status") == "completed":
            return normalize_run(run_dir, existing)

    cmd, env = build_command(config, run_params, run_dir, use_docker)
    meta = {**run_params, "command": cmd, "status": "dry_run" if dry_run else "running"}
    meta_path.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")

    if dry_run:
        return normalize_run(run_dir, meta)

    log_path = run_dir / "flow.log"
    with log_path.open("w", encoding="utf-8") as log_fh:
        proc = subprocess.run(cmd, cwd=REPO_ROOT, env=env, stdout=log_fh, stderr=subprocess.STDOUT)

    meta["status"] = "completed" if proc.returncode == 0 else f"failed_rc_{proc.returncode}"
    meta["returncode"] = proc.returncode
    meta_path.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    return normalize_run(run_dir, meta)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run RTL-to-GDSII PPA parameter sweep.")
    parser.add_argument("--config", type=Path, default=REPO_ROOT / "scripts" / "sweep_config.json")
    parser.add_argument("--runs-dir", type=Path, default=REPO_ROOT / "runs")
    parser.add_argument("--mode", choices=["openlane", "openroad_tcl"], help="Override flow_mode in config.")
    parser.add_argument("--no-docker", action="store_true", help="Invoke openlane/openroad directly on host PATH.")
    parser.add_argument("--dry-run", action="store_true", help="Generate configs and commands without running EDA tools.")
    parser.add_argument("--resume", action="store_true", help="Skip already completed runs.")
    parser.add_argument("--max-runs", type=int, default=0, help="Limit number of sweep points (0 = all).")
    parser.add_argument("--workers", type=int, default=1, help="Parallel run workers.")
    args = parser.parse_args()

    config = json.loads(args.config.read_text(encoding="utf-8"))
    if args.mode:
        config["flow_mode"] = args.mode

    use_docker = not args.no_docker
    if not args.dry_run and use_docker and shutil.which("docker") is None:
        raise SystemExit("Error: 'docker' not found on PATH. Install Docker or pass --no-docker / --dry-run.")

    grid = expand_sweep_grid(config)
    if args.max_runs > 0:
        grid = grid[: args.max_runs]

    print(f"Prepared {len(grid)} sweep points (mode={config['flow_mode']}, dry_run={args.dry_run}).")

    results: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        futures = [
            pool.submit(execute_single_run, config, item, args.runs_dir, use_docker, args.dry_run, args.resume)
            for item in grid
        ]
        for fut in as_completed(futures):
            res = fut.result()
            results.append(res)
            print(f"  [{res['run_id']}] status={res['status']} wns={res.get('wns_ns')} area={res.get('area_um2')}")

    summary_path = args.runs_dir / "sweep_results.json"
    args.runs_dir.mkdir(parents=True, exist_ok=True)
    summary_path.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    print(f"Saved sweep summary to {summary_path}")


if __name__ == "__main__":
    main()
