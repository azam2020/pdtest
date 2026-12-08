# Stage 3: Clock Tree Synthesis (CTS) and Post-CTS Setup/Hold Repair
puts "=== \[Stage 3\] Clock Tree Synthesis ==="

clock_tree_synthesis \
    -root_buf $CTS_BUF_CELL \
    -buf_list [list $CTS_BUF_CELL sky130_fd_sc_hd__clkbuf_8 sky130_fd_sc_hd__clkbuf_16] \
    -sink_clustering_enable \
    -balance_levels

set_propagated_clock [all_clocks]
repair_clock_nets

detailed_placement
estimate_parasitics -placement

# Post-CTS hold & setup timing repair
repair_timing -setup -hold

detailed_placement
check_placement -verbose

report_cts -out_file "$REPORTS_DIR/03_cts.rpt"
report_clock_skew -setup > "$REPORTS_DIR/03_clock_skew_setup.rpt"
report_clock_skew -hold  > "$REPORTS_DIR/03_clock_skew_hold.rpt"
write_db "$RESULTS_DIR/03_cts.odb"
puts "=== \[Stage 3\] Complete ==="
