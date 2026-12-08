# Stage 2: Global Placement, Resizer Design/Timing Fixes, and Detailed Placement
puts "=== \[Stage 2\] Placement & Pre-CTS Optimization ==="

# Estimate wire RC for pre-CTS timing-driven placement
set_wire_rc -signal -layer met2
set_wire_rc -clock  -layer met5

global_placement \
    -density $PLACE_DENSITY \
    -timing_driven \
    -routability_driven

estimate_parasitics -placement

# Repair max slew, max cap, max fanout, and tie-offs
repair_design
repair_tie_fanout -separation 0 $TIEHI_CELL
repair_tie_fanout -separation 0 $TIELO_CELL

# Pre-CTS setup optimization
repair_timing -setup

detailed_placement
check_placement -verbose

report_design_area > "$REPORTS_DIR/02_place_area.rpt"
write_db "$RESULTS_DIR/02_placed.odb"
puts "=== \[Stage 2\] Complete ==="
