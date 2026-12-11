# serdesphy_digital: clocks, and the analog interface timing (docs: src/digital/rx/serdesphy_snap_retime.v)
set T 4.16
create_clock -name ref    -period 41.6 [get_ports {ui_in[0]}]
create_clock -name pll    -period $T   [get_ports clk_240m]
create_clock -name pll_rx -period $T   [get_ports clk_240m_rx]
set_clock_uncertainty 0.15 [all_clocks]
set_clock_transition 0.15 [all_clocks]
# pll / pll_rx: PLL phase 0 reaches both ports from the same tile net, so they are timed as one synchronous
# relationship (the TEST_MODE loopback, TX chip -> RX falling-edge capture, is a half-cycle path).
# ref <-> PLL clocks are asynchronous. Every crossing goes through a 2-FF synchroniser, a Gray-coded FIFO
# pointer, or a toggle handshake whose data is held >= 2 PLL cycles before it is captured: STA bounds the
# datapath of every crossing at one PLL period (clock latency ignored) and does not check hold across them.
set_max_delay $T -ignore_clock_latency -from [get_clocks ref] -to [get_clocks {pll pll_rx}]
set_max_delay $T -ignore_clock_latency -from [get_clocks {pll pll_rx}] -to [get_clocks ref]
set_false_path -hold -from [get_clocks ref] -to [get_clocks {pll pll_rx}]
set_false_path -hold -from [get_clocks {pll pll_rx}] -to [get_clocks ref]
# Tiny Tapeout pins are asynchronous to the PLL clocks (synchronised inside)
set_false_path -from [get_ports {ui_in[*] uio_in[*] ena}] -to [get_clocks {pll pll_rx}]
set_false_path -from [get_clocks {pll pll_rx}] -to [get_ports {uo_out[*] uio_out[*] uio_oe[*]}]
# PLL_BYPASS muxes the reference onto both 240 MHz trees (static, 24 MHz: not timed). The case analysis
# blocks the reference at the muxes for timing; OpenSTA's check_setup still lists the 240 MHz registers
# under "multiple clocks" (a topological count) - every timed path to them is launched / captured by
# pll / pll_rx only (sta_deep.tcl).
set_case_analysis 0 [get_pins {u_top.u_clkmux_tx/S u_top.u_clkmux_rx/S}]

# RX sampler outputs: sample k launched k*T/10 after phase 0 (+ clock-to-q and wire, 0.2 .. 0.6 ns)
for {set k 0} {$k < 10} {incr k} {
  set_input_delay -clock pll_rx -max [expr {$k * $T / 10.0 + 0.6}] [get_ports "snap[$k]"]
  set_input_delay -clock pll_rx -min [expr {$k * $T / 10.0 + 0.2}] [get_ports "snap[$k]"]
}
# TX bit to the CML driver: d and db from their own flops. The pre-driver is not clocked, so what the line
# needs is that each bit reaches the pins within its own PLL cycle (clock insertion delay included: output
# delay 0) with d and db matched (their arrival skew is checked at sign-off: signoff_check.sh)
set_output_delay -clock pll -max 0.0 [get_ports {tx_d tx_db}]
set_output_delay -clock pll -min 0.0 [get_ports {tx_d tx_db}]
# asynchronous / static analog signals: amplifier output, flags, enables, trims
set_false_path -from [get_ports {la_out rx_sd vctrl_hi vctrl_lo}]
set_false_path -to [get_ports {rx_d pll_ref pll_en pll_rst_n cp_isel[*] vco_trim[*] bias_en tx_en tx_swing[*] rx_en dbg_en[*] vext_en}]
# Tiny Tapeout pins: I2C, data and control relative to the reference clock
set_input_delay  -clock ref 5 [get_ports {ui_in[1] ui_in[2] ui_in[3] ui_in[4] ui_in[5] ui_in[6] ui_in[7] uio_in[*] ena}]
set_output_delay -clock ref 5 [get_ports {uo_out[*] uio_out[*] uio_oe[*]}]
set_load 0.02 [all_outputs]
set_driving_cell -lib_cell sky130_fd_sc_hd__inv_2 -pin Y [all_inputs]
