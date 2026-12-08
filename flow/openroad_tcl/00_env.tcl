# Shared environment & PDK helper variables for standalone OpenROAD Tcl flow
proc get_env_or {name default_val} {
    if {[info exists ::env($name)] && $::env($name) ne ""} {
        return $::env($name)
    }
    return $default_val
}

set DESIGN_NAME   [get_env_or DESIGN_NAME   "rv32i_core"]
set NETLIST_PATH  [get_env_or NETLIST_PATH  "./synth/rv32i_core_synth.v"]
set SDC_PATH      [get_env_or SDC_PATH      "../../constraints/rv32i_core.sdc"]
set RESULTS_DIR   [get_env_or RESULTS_DIR   "./results"]
set REPORTS_DIR   [get_env_or REPORTS_DIR   "./reports"]

set CLOCK_PERIOD  [get_env_or CLOCK_PERIOD  10.0]
set CORE_UTIL     [get_env_or FP_CORE_UTIL  50]
set ASPECT_RATIO  [get_env_or FP_ASPECT_RATIO 1.0]
set PLACE_DENSITY [get_env_or PL_TARGET_DENSITY 0.58]

# PDK-specific paths (populated automatically inside ORFS / OpenLane containers or via PDK_ROOT)
set PDK_ROOT      [get_env_or PDK_ROOT "/pdk"]
set PDK           [get_env_or PDK "sky130A"]
set TECH_LEF      [get_env_or TECH_LEF "$PDK_ROOT/$PDK/libs.ref/sky130_fd_sc_hd/techlef/sky130_fd_sc_hd__nom.tlef"]
set STD_LEF       [get_env_or STD_LEF  "$PDK_ROOT/$PDK/libs.ref/sky130_fd_sc_hd/lef/sky130_fd_sc_hd.lef"]
set LIB_FILE      [get_env_or LIB_FILE "$PDK_ROOT/$PDK/libs.ref/sky130_fd_sc_hd/lib/sky130_fd_sc_hd__tt_025C_1v80.lib"]

set SITE_NAME     [get_env_or SITE_NAME "unithd"]
set TAP_CELL      [get_env_or TAP_CELL  "sky130_fd_sc_hd__tapvpwrvgnd_1"]
set ENDCAP_CELL   [get_env_or ENDCAP_CELL "sky130_fd_sc_hd__decap_3"]
set TIEHI_CELL    [get_env_or TIEHI_CELL "sky130_fd_sc_hd__conb_1/HI"]
set TIELO_CELL    [get_env_or TIELO_CELL "sky130_fd_sc_hd__conb_1/LO"]
set FILL_CELLS    [get_env_or FILL_CELLS "sky130_fd_sc_hd__fill_1 sky130_fd_sc_hd__fill_2 sky130_fd_sc_hd__fill_4 sky130_fd_sc_hd__fill_8"]
set CTS_BUF_CELL  [get_env_or CTS_BUF_CELL "sky130_fd_sc_hd__clkbuf_4"]

file mkdir $RESULTS_DIR
file mkdir $REPORTS_DIR
