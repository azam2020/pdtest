#!/usr/bin/env python3
"""Parse OpenLane / OpenROAD / OpenSTA signoff reports into normalized PPA metrics."""

from __future__ import annotations

import argparse
import csv
import json
import re
from pathlib import Path
from typing import Any


def _safe_float(val: Any) -> float | None:
    if val is None or val == "":
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


def _safe_int(val: Any) -> int | None:
    fval = _safe_float(val)
    return int(round(fval)) if fval is not None else None


def _read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""


def parse_openlane_metrics(run_dir: Path) -> dict[str, Any]:
    """Extract normalized PPA metrics from OpenLane / OpenLane2 metrics files."""
    raw: dict[str, Any] = {}

    # OpenLane2 emits final/metrics.json (or runs/<tag>/final/metrics.json); OpenLane1 emits reports/metrics.csv
    candidates_json = [
        run_dir / "final" / "metrics.json",
        run_dir / "metrics.json",
        *sorted(run_dir.glob("runs/*/final/metrics.json")),
    ]
    for path in candidates_json:
        if path.is_file():
            raw = json.loads(_read_text(path))
            break

    if not raw:
        candidates_csv = [
            run_dir / "reports" / "metrics.csv",
            run_dir / "metrics.csv",
        ]
        for path in candidates_csv:
            if path.is_file():
                with path.open("r", encoding="utf-8", errors="replace") as fh:
                    rows = list(csv.DictReader(fh))
                    if rows:
                        raw = rows[-1]
                break

    if not raw:
        return {}

    def pick(*keys: str) -> Any:
        for k in keys:
            if k in raw and raw[k] not in (None, ""):
                return raw[k]
        return None

    wns = _safe_float(pick("timing__setup__ws", "timing__setup__wns", "wns"))
    tns = _safe_float(pick("timing__setup__tns", "tns"))
    hold_wns = _safe_float(pick("timing__hold__ws", "timing__hold__wns", "hold_wns"))
    area = _safe_float(
        pick("design__instance__area", "design__die__area", "DIEAREA_mm^2", "core_area_um2")
    )
    util = _safe_float(pick("design__instance__utilization", "FP_CORE_UTIL"))
    if util is not None and util <= 1.0:
        util *= 100.0

    # OpenLane2 reports power in Watts; normalize to mW
    total_pwr_w = _safe_float(pick("power__total", "total_power"))
    internal_pwr_w = _safe_float(pick("power__internal"))
    switching_pwr_w = _safe_float(pick("power__switching"))
    leakage_pwr_w = _safe_float(pick("power__leakage"))

    def to_mw(watts: float | None) -> float | None:
        return round(watts * 1000.0, 4) if watts is not None else None

    drc_cnt = _safe_int(
        pick("route__drc_errors", "magic__drc_error__count", "drc_violations")
    )
    wirelen = _safe_float(pick("route__wirelength", "wirelength_um"))
    skew = _safe_float(pick("clock__skew__worst_setup", "clock_skew_ns"))

    return {
        "wns_ns": wns,
        "tns_ns": tns,
        "hold_wns_ns": hold_wns,
        "area_um2": area,
        "actual_util_pct": round(util, 2) if util is not None else None,
        "total_power_mw": to_mw(total_pwr_w),
        "internal_power_mw": to_mw(internal_pwr_w),
        "switching_power_mw": to_mw(switching_pwr_w),
        "leakage_power_mw": to_mw(leakage_pwr_w),
        "drc_violations": drc_cnt,
        "wirelength_um": wirelen,
        "clock_skew_ns": skew,
    }


def parse_openroad_reports(reports_dir: Path) -> dict[str, Any]:
    """Extract normalized PPA metrics from standalone OpenROAD/OpenSTA text reports."""
    wns_txt = _read_text(reports_dir / "04_wns.rpt")
    tns_txt = _read_text(reports_dir / "04_tns.rpt")
    setup_txt = _read_text(reports_dir / "04_sta_setup.rpt")
    hold_txt = _read_text(reports_dir / "04_sta_hold.rpt")
    power_txt = _read_text(reports_dir / "04_power.rpt")
    area_txt = _read_text(reports_dir / "04_area.rpt")
    drc_txt = _read_text(reports_dir / "04_drc.rpt")
    skew_txt = _read_text(reports_dir / "03_clock_skew_setup.rpt")

    if not any([wns_txt, tns_txt, setup_txt, power_txt, area_txt]):
        return {}

    def extract_num(pattern: str, text: str) -> float | None:
        m = re.search(pattern, text, re.IGNORECASE | re.MULTILINE)
        return float(m.group(1)) if m else None

    wns = extract_num(r"wns(?:\s+max)?\s+([-+]?\d+(?:\.\d+)?)", wns_txt)
    if wns is None:
        wns = extract_num(r"([-+]?\d+(?:\.\d+)?)\s+slack\s+\(", setup_txt)

    tns = extract_num(r"tns(?:\s+max)?\s+([-+]?\d+(?:\.\d+)?)", tns_txt)
    hold_wns = extract_num(r"([-+]?\d+(?:\.\d+)?)\s+slack\s+\(", hold_txt)

    area = extract_num(r"Design area\s+([\d.]+)\s+u\^2", area_txt)
    util = extract_num(r"([\d.]+)%\s+utilization", area_txt)

    # OpenSTA report_power Total line: Total <internal> <switching> <leakage> <total> <pct>
    total_mw = internal_mw = switching_mw = leakage_mw = None
    m_pwr = re.search(
        r"^Total\s+([\d.eE+-]+)\s+([\d.eE+-]+)\s+([\d.eE+-]+)\s+([\d.eE+-]+)",
        power_txt,
        re.MULTILINE,
    )
    if m_pwr:
        internal_mw = round(float(m_pwr.group(1)) * 1000.0, 4)
        switching_mw = round(float(m_pwr.group(2)) * 1000.0, 4)
        leakage_mw = round(float(m_pwr.group(3)) * 1000.0, 4)
        total_mw = round(float(m_pwr.group(4)) * 1000.0, 4)

    drc_count = 0
    if drc_txt.strip():
        drc_count = len(re.findall(r"violation type:", drc_txt, re.IGNORECASE))

    skew = extract_num(r"([-+]?\d+(?:\.\d+)?)\s+clock skew", skew_txt)

    return {
        "wns_ns": wns,
        "tns_ns": tns,
        "hold_wns_ns": hold_wns,
        "area_um2": area,
        "actual_util_pct": util,
        "total_power_mw": total_mw,
        "internal_power_mw": internal_mw,
        "switching_power_mw": switching_mw,
        "leakage_power_mw": leakage_mw,
        "drc_violations": drc_count,
        "wirelength_um": None,
        "clock_skew_ns": skew,
    }


def normalize_run(run_dir: Path, run_meta: dict[str, Any] | None = None) -> dict[str, Any]:
    """Merge run parameters with parsed signoff metrics and compute derived KPIs."""
    meta = dict(run_meta or {})
    meta_file = run_dir / "run_meta.json"
    if meta_file.is_file():
        meta.update(json.loads(_read_text(meta_file)))

    parsed = parse_openlane_metrics(run_dir)
    if not parsed:
        reports_dir = run_dir / "reports"
        parsed = parse_openroad_reports(reports_dir if reports_dir.is_dir() else run_dir)

    merged: dict[str, Any] = {
        "run_id": meta.get("run_id", run_dir.name),
        "pdk": meta.get("pdk", "sky130A"),
        "clock_period_ns": _safe_float(meta.get("clock_period_ns")),
        "fp_core_util": _safe_float(meta.get("fp_core_util")),
        "pl_target_density_pct": _safe_float(meta.get("pl_target_density_pct")),
        "fp_aspect_ratio": _safe_float(meta.get("fp_aspect_ratio", 1.0)),
        "status": meta.get("status", "parsed" if parsed else "missing_reports"),
        **parsed,
    }

    t_clk = merged.get("clock_period_ns")
    wns = merged.get("wns_ns")
    hold_wns = merged.get("hold_wns_ns")
    drc = merged.get("drc_violations")

    if t_clk and t_clk > 0:
        merged["target_freq_mhz"] = round(1000.0 / t_clk, 2)
        if wns is not None:
            eff_period = t_clk - wns
            merged["effective_fmax_mhz"] = round(1000.0 / eff_period, 2) if eff_period > 0 else None
    else:
        merged["target_freq_mhz"] = None
        merged["effective_fmax_mhz"] = None

    setup_met = (wns is not None) and (wns >= 0.0)
    hold_met = (hold_wns is None) or (hold_wns >= 0.0)
    drc_clean = (drc is not None) and (drc == 0)

    merged["timing_met"] = setup_met and hold_met
    merged["drc_clean"] = drc_clean
    merged["signoff_pass"] = bool(parsed) and setup_met and hold_met and drc_clean
    return merged


def main() -> None:
    parser = argparse.ArgumentParser(description="Parse PD run directory into normalized JSON.")
    parser.add_argument("run_dir", type=Path, help="Path to a single run directory.")
    parser.add_argument("-o", "--output", type=Path, help="Optional output JSON path.")
    args = parser.parse_args()

    result = normalize_run(args.run_dir)
    payload = json.dumps(result, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(payload + "\n", encoding="utf-8")
    else:
        print(payload)


if __name__ == "__main__":
    main()
