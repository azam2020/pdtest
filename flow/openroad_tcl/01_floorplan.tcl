# Stage 1: Floorplan, Pin Placement, Tapcells, and Power Delivery Network (PDN)
puts "=== \[Stage 1\] Floorplan & PDN ==="

read_lef $TECH_LEF
read_lef $STD_LEF
read_liberty $LIB_FILE
read_verilog $NETLIST_PATH
link_design $DESIGN_NAME
read_sdc $SDC_PATH

initialize_floorplan \
    -utilization $CORE_UTIL \
    -aspect_ratio $ASPECT_RATIO \
    -core_space 4.0 \
    -site $SITE_NAME

make_tracks

# Place I/O pins on metal3/metal2 with minimum spacing
place_pins -hor_layers met3 -ver_layers met2

# Insert well-taps and endcaps
tapcell -distance 13 -tapcell_master $TAP_CELL -endcap_master $ENDCAP_CELL

# Global power/ground net connections
add_global_connection -net VDD -pin_pattern "^VPWR$" -power
add_global_connection -net VDD -pin_pattern "^VPB$"  -power
add_global_connection -net VSS -pin_pattern "^VGND$" -ground
add_global_connection -net VSS -pin_pattern "^VNB$"  -ground
global_connect

# Power grid generation (met1 rails + met4/met5 straps)
set_voltage_domain -name CORE -power VDD -ground VSS
define_pdn_grid -name core_grid -voltage_domains CORE
add_pdn_stripe -grid core_grid -layer met1 -width 0.48 -followpins
add_pdn_stripe -grid core_grid -layer met4 -width 1.60 -pitch 40.0 -offset 10.0
add_pdn_stripe -grid core_grid -layer met5 -width 1.60 -pitch 40.0 -offset 10.0
add_pdn_connect -grid core_grid -layers {met1 met4}
add_pdn_connect -grid core_grid -layers {met4 met5}
pdngen

write_db "$RESULTS_DIR/01_floorplan.odb"
puts "=== \[Stage 1\] Complete ==="
