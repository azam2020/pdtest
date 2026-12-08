# Master OpenROAD RTL-to-DEF/Signoff Script
# Usage: openroad -exit flow/openroad_tcl/run_flow.tcl

set script_dir [file dirname [file normalize [info script]]]

source "$script_dir/00_env.tcl"
source "$script_dir/01_floorplan.tcl"
source "$script_dir/02_placement.tcl"
source "$script_dir/03_cts.tcl"
source "$script_dir/04_route_signoff.tcl"

puts "OpenROAD flow finished successfully for $DESIGN_NAME (Tclk=${CLOCK_PERIOD}ns, Util=${CORE_UTIL}%)."
