# Stage 4: Global/Detailed Routing, Filler Insertion, and Signoff STA/Power/Area Reports
puts "=== \[Stage 4\] Routing & Signoff ==="

set_routing_layers -signal met1-met5 -clock met3-met5

global_route \
    -congestion_iterations 100 \
    -verbose

# Insert antenna diodes and repair long routing segments if needed
repair_antennas

detailed_route \
    -output_drc "$REPORTS_DIR/04_drc.rpt" \
    -output_maze "$RESULTS_DIR/maze.log" \
    -verbose 1

filler_placement $FILL_CELLS
check_placement -verbose

# Post-route RC estimation & signoff reports
estimate_parasitics -global_routing

report_checks -path_delay max -fields {slew cap input_pins nets fanout} -digits 4 > "$REPORTS_DIR/04_sta_setup.rpt"
report_checks -path_delay min -fields {slew cap input_pins nets fanout} -digits 4 > "$REPORTS_DIR/04_sta_hold.rpt"
report_wns   > "$REPORTS_DIR/04_wns.rpt"
report_tns   > "$REPORTS_DIR/04_tns.rpt"
report_power > "$REPORTS_DIR/04_power.rpt"
report_design_area > "$REPORTS_DIR/04_area.rpt"

write_def     "$RESULTS_DIR/${DESIGN_NAME}.def"
write_verilog "$RESULTS_DIR/${DESIGN_NAME}_postroute.v"
write_sdc     "$RESULTS_DIR/${DESIGN_NAME}_signoff.sdc"
write_db      "$RESULTS_DIR/04_routed.odb"
puts "=== \[Stage 4\] Complete ==="
