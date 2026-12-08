# Timing Constraints for rv32i_core
# Supports dynamic CLOCK_PERIOD injection for PPA sweeps (defaults to 10.0 ns / 100 MHz).

set clk_period [expr {[info exists ::env(CLOCK_PERIOD)] ? $::env(CLOCK_PERIOD) : 10.0}]
set clk_port   [get_ports clk]

create_clock -name core_clk -period $clk_period $clk_port

# Realistic clock uncertainty (jitter + pre/post-CTS skew margin) and transition
set_clock_uncertainty [expr {$clk_period * 0.05}] [get_clocks core_clk]
set_clock_transition  0.15 [get_clocks core_clk]

# Asynchronous active-low reset false path
set_false_path -from [get_ports rst_n]

# I/O budget: reserve 20% of cycle for external memory / wrapper delay
set io_delay_max [expr {$clk_period * 0.20}]
set io_delay_min [expr {$clk_period * 0.05}]

set non_clk_inputs [remove_from_collection [all_inputs] [get_ports {clk rst_n}]]
set_input_delay  -max $io_delay_max -clock core_clk $non_clk_inputs
set_input_delay  -min $io_delay_min -clock core_clk $non_clk_inputs

set_output_delay -max $io_delay_max -clock core_clk [all_outputs]
set_output_delay -min $io_delay_min -clock core_clk [all_outputs]

# Fanout and transition caps to prevent weak-driver / long-net DRC issues
set_max_fanout 16 [current_design]
set_max_transition [expr {$clk_period * 0.12}] [current_design]

# Standard capacitive load on output ports (in pF for Sky130 / adjusted by OpenSTA units)
set_load 0.0334 [all_outputs]
