# Deep STA of the hardened digital macro on one corner (OpenSTA): structural constraint checks, the worst
# slack of every path group and check type, pulse width, DRVs, clock skew and unconstrained endpoints.
#   sta -exit sta_deep.tcl  with env: RUN (run tag), LIB (liberty corner name), RC (nom / min / max)
set F runs/$::env(RUN)/final
set L $::env(PDK_ROOT)/sky130A/libs.ref/sky130_fd_sc_hd/lib
read_liberty $L/sky130_fd_sc_hd__$::env(LIB).lib.gz
read_verilog $F/nl/serdesphy_digital.nl.v
link_design serdesphy_digital
read_spef $F/spef/$::env(RC)/serdesphy_digital.$::env(RC).spef
read_sdc serdesphy_digital.sdc
set_propagated_clock [all_clocks]

puts "=== check_setup"
check_setup -verbose -unconstrained_endpoints -multiple_clock -no_clock -loops -generated_clocks
puts "=== case analysis on the clock-mux selects"
foreach pin [get_pins -quiet {u_top.u_clkmux_tx/S u_top.u_clkmux_rx/S}] { report_constant $pin }
puts "  matched select pins: [llength [get_pins -quiet {u_top.u_clkmux_tx/S u_top.u_clkmux_rx/S}]]"
puts "=== clocks reaching one 240 MHz flop"
report_checks -to [lindex [all_registers -clock pll -data_pins] 0] -format end -group_path_count 4
puts "=== worst slack per group"
report_checks -path_delay max -group_path_count 1 -format end
report_checks -path_delay min -group_path_count 1 -format end
puts "=== pulse width / DRV violators"
report_check_types -min_pulse_width -min_period -max_slew -max_capacitance -max_fanout -violators
puts "=== clock skew"
report_clock_skew -setup
report_clock_skew -hold
puts "=== clock latency"
report_clock_latency
