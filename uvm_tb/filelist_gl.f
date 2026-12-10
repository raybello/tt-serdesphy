// Gate-level UVM filelist: replaces src/digital/** RTL with the real post-PnR
// synthesized/placed/routed netlist (macros/serdesphy_digital/serdesphy_digital.nl.v)
// plus sky130_fd_sc_hd behavioral Verilog cell models.
// Invoked via: uvm_tb/scripts/build.py --gate-level

+incdir+@@UVM_SRC_DIR@@
+incdir+@@REPO_ROOT@@/uvm_tb
+incdir+@@REPO_ROOT@@/uvm_tb/ral
+define+SERDESPHY_ANALOG_TILE
+define+GATE_LEVEL
+define+FUNCTIONAL
+define+UNIT_DELAY=

-DUVM_NO_DPI

// UVM library
@@UVM_SRC_DIR@@/uvm_pkg.sv

// sky130_fd_sc_hd standard-cell Verilog models (Verilator-native behavioral primitives + cell wrappers)
@@REPO_ROOT@@/uvm_tb/sky130_primitives_verilator.v
@@REPO_ROOT@@/uvm_tb/build/pdk_models/sky130_fd_sc_hd.v

// Post-PnR gate-level digital macro netlist (replaces all src/digital/** + serdesphy_top.v)
@@REPO_ROOT@@/macros/serdesphy_digital/serdesphy_digital.nl.v

// Analog behavioral tile wrapper (pin-accurate analog-to-digital macro boundary)
@@REPO_ROOT@@/src/analog/ana_pll/serdesphy_ana_frequency_divider.v
@@REPO_ROOT@@/src/analog/ana_pll/serdesphy_ana_phase_frequency_detector.v
@@REPO_ROOT@@/src/analog/ana_pll/serdesphy_ana_pll_charge_pump.v
@@REPO_ROOT@@/src/analog/ana_pll/serdesphy_ana_pll_loop_filter.v
@@REPO_ROOT@@/src/analog/ana_pll/serdesphy_ana_pll_vco.v
@@REPO_ROOT@@/src/analog/ana_pll/serdesphy_ana_pll.v
@@REPO_ROOT@@/src/analog/ana_rx/serdesphy_ana_cdr_vco.v
@@REPO_ROOT@@/src/analog/ana_rx/serdesphy_ana_cdr_samplers.v
@@REPO_ROOT@@/src/analog/ana_rx/serdesphy_ana_rx_differential_receiver.v
@@REPO_ROOT@@/src/analog/serdesphy_pma.v
@@REPO_ROOT@@/src/serdesphy_tile_model.v

// Test harness: defines, system_pkg, system_if, checkers, binds, system.sv
-f @@REPO_ROOT@@/uvm_tb/test_harness/filelist.f

// RAL (bus-agnostic register model)
@@REPO_ROOT@@/uvm_tb/ral/ral_pkg.sv

// UVM environment (agents, env, vseq_lib, tests) + top-level module
@@REPO_ROOT@@/uvm_tb/serdesphy_pkg.sv
@@REPO_ROOT@@/uvm_tb/tb_top.sv
