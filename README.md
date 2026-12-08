# RV32I Core — End-to-End RTL-to-GDSII & Automated PPA Sweep

A reproducible open-source ASIC Physical Design portfolio project implementing a **3-stage pipelined RV32I RISC-V processor** from Verilog RTL through Synthesis, Floorplanning, Placement, Clock Tree Synthesis (CTS), Global/Detailed Routing, Signoff STA, and GDSII generation—paired with an automated **Power-Performance-Area (PPA) parameter sweep** and **Pareto frontier analyzer**.

---

## Architecture & Flow Overview

```
RTL (rtl/*.v) + SDC (constraints/rv32i_core.sdc)
        │
        ▼
scripts/run_sweep.py  ──►  Sweeps CLOCK_PERIOD × FP_CORE_UTIL × PL_TARGET_DENSITY_PCT
        │
        ├──► Mode 1: OpenLane2 (Docker: ghcr.io/efabless/openlane2) -> GDSII
        └──► Mode 2: Standalone Yosys + OpenROAD Tcl (flow/openroad_tcl/*.tcl) -> DEF/Signoff
        │
        ▼
scripts/parse_reports.py  ──► Normalizes WNS, TNS, Hold, Area, Power, DRC, Skew
        │
        ▼
scripts/generate_report.py
        ├──► reports/PPA_TRADEOFF_REPORT.md   (Pareto winners & full sweep table)
        ├──► reports/ppa_data.json            (Machine-readable metrics)
        └──► reports/ppa_dashboard.html       (Interactive SVG scatter & Pareto explorer)
```

---

## Repository Layout

| Path | Purpose |
|---|---|
| `rtl/` | Synthesizable 3-stage RV32I core (`rv32i_core.v`, `rv32i_alu.v`, `rv32i_regfile.v`, `rv32i_decoder.v`) |
| `tb/rv32i_core_tb.v` | Self-checking Verilog testbench (arithmetic, forwarding, branches, load-use stall) |
| `constraints/rv32i_core.sdc` | Dynamic SDC timing constraints parameterized by `CLOCK_PERIOD` |
| `flow/openlane/` | OpenLane2 configuration (`config.json`) supporting `sky130A` & `asap7` + `pin_order.cfg` |
| `flow/openroad_tcl/` | Explicit Yosys (`synth.ys`) + OpenROAD Tcl flow (`00_env.tcl` – `04_route_signoff.tcl`) |
| `scripts/sweep_config.json` | Sweep grid definition (`clock_period_ns`, `fp_core_util`, `pl_target_density_pct`, `fp_aspect_ratio`) |
| `scripts/run_sweep.py` | Multi-worker sweep orchestrator (Docker or native Linux, `--dry-run`, `--resume`) |
| `scripts/parse_reports.py` | Normalizes OpenLane `metrics.json`/`metrics.csv` and OpenROAD/OpenSTA `.rpt` files |
| `scripts/generate_report.py` | 3D Pareto frontier solver (`Fmax`, `Area`, `Power`) and Markdown/HTML report generator |
| `scripts/dashboard_template.html` | Zero-dependency interactive browser dashboard (also supports loading `ppa_data.json` directly) |
| `tests/test_pipeline.py` | Stdlib `unittest` suite for sweep expansion, report parsing, and Pareto computation |
| `.github/workflows/rtl2gds.yml` | GitHub Actions CI for RTL simulation, unit tests, and OpenLane2 smoke run |
| `setup/install_prereqs_windows.ps1` | Optional `winget` helper to install Python 3.12, Git, and Docker Desktop on Windows |

---

## Quick Start

### Option A: Run in the Cloud via GitHub Actions (No Local Tools Needed)
1. Push this repository to GitHub.
2. Open the **Actions** tab and trigger `RV32I RTL-to-GDSII & PPA Sweep`.
3. Download the `rv32i-ppa-artifacts` bundle containing the GDSII, DEF, and generated PPA reports.

### Option B: Run Locally on Windows (Docker Desktop + Python) or Linux/WSL2
1. If tools are not yet installed on Windows, run `setup/install_prereqs_windows.ps1` (requires `winget` and Docker Desktop/WSL2).
2. Verify the pipeline unit tests (uses only Python standard library):
   ```bash
   python -m unittest discover -s tests -v
   ```
3. Preview the sweep commands without launching Docker:
   ```bash
   python scripts/run_sweep.py --dry-run
   ```
4. Execute the full OpenLane2 RTL-to-GDSII sweep (pulls `ghcr.io/efabless/openlane2:latest` on first run):
   ```bash
   python scripts/run_sweep.py --mode openlane
   python scripts/generate_report.py
   ```
   Or run the explicit Yosys + OpenROAD Tcl flow:
   ```bash
   python scripts/run_sweep.py --mode openroad_tcl
   python scripts/generate_report.py
   ```
5. Open `reports/ppa_dashboard.html` in any browser to inspect the Pareto frontier, WNS vs. utilization curve, and full run matrix.

---

## Physical Design Highlights Demonstrated
- **Microarchitecture-aware Timing Closure:** Load-use hazard stalling breaks the synchronous data-memory read -> forwarding mux -> ALU -> address critical path.
- **Floorplan & PDN Engineering:** Explicit tapcell/endcap spacing, metal1-to-metal4/5 power grid (`pdngen`), and directional I/O pin constraints (`pin_order.cfg`).
- **Pre-CTS & Post-CTS Resizer Optimization:** `repair_design`, `repair_timing -setup`, CTS sink clustering/level balancing, `repair_clock_nets`, post-CTS hold fixing, and antenna diode repair.
- **Pareto-Optimal PPA Selection:** Filters out timing/DRC-violating runs before computing the non-dominated `(Effective Fmax, Silicon Area, Total Power)` frontier.
