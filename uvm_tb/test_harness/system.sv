// Instantiates the DUT (tt_um_raybello_serdesphy_top) and packs/unpacks
// its Tiny Tapeout ui_in/uio_in/uo_out/uio_out buses onto system_if.
//
// This is the module tb_top.sv instantiates; it owns no stimulus of
// its own (clocks/reset come from clk_reset_agent, CSR access comes
// from i2c_agent) - it is pure wiring.

`timescale 1ns / 1ps

module system (
    system_if vif
);

  import system_pkg::*;

  logic       ena = 1'b1;
  logic       clk = 1'b0;    // unused by the design itself
  logic       rst_n = 1'b1;  // unused by the design itself

  logic [7:0] ui_in;
  logic [7:0] uio_in;
  wire  [7:0] uo_out;
  wire  [7:0] uio_out;
  wire  [7:0] uio_oe;
  wire  [7:0] ua;            // analog pins (SERDESPHY_ANALOG_TILE pin map)
  integer     pll_freq_edges;

  // test_mode/lpbk_en/tx_data/tx_valid are driven by phy_io_agent
  // (uvm_tb/agents/phy_io_agent); rxp/rxn are unused in loopback mode
  // (lpbk_en routes the TX driver's own output back into the RX front
  // end inside serdesphy_pma.v) and tied off here since no standalone
  // serial RX stimulus driver exists.
  assign vif.rxp = 1'b0;
  assign vif.rxn = 1'b0;

  // ------------------------------------------------------------------
  // Pack/unpack the Tiny Tapeout ui_in / uio_in / uo_out buses
  // ------------------------------------------------------------------
  assign ui_in[0]   = vif.clk_ref_24m;
  assign ui_in[1]   = vif.dut_rst_n;
  assign ui_in[5:2] = vif.tx_data;
  assign ui_in[6]   = vif.tx_valid;
  assign ui_in[7]   = vif.test_mode;

  assign uio_in[0] = vif.sda;
  assign uio_in[1] = vif.scl;
  assign uio_in[5:2] = 4'b0000;  // PLL_DIV16, RXBIT_DIV16, FB_DIV, CDR_STEP (outputs)
  assign uio_in[6]   = vif.lpbk_en;
  assign uio_in[7]   = 1'b0;     // DBG_DIG (output)
  // analog pins: RXP/RXN driven here, TXP/TXN read back (ua[0]/ua[1] are driven by the DUT)
  assign ua[2] = vif.rxp;
  assign ua[3] = vif.rxn;

  // The DUT's SDA line is open-drain: sda_out is always driven 0, so
  // whether it pulls the shared bus low is entirely governed by
  // sda_oe (uio_oe[0]).
  assign vif.slv_sda_drive_low = uio_oe[0];

  assign vif.rx_data  = uo_out[3:0];
  assign vif.pll_lock = uo_out[4];
  assign vif.cdr_lock = uo_out[5];
  assign vif.prbs_err = uo_out[6];
  assign vif.rx_valid = uo_out[7];
  assign vif.txp      = ua[0];
  assign vif.txn      = ua[1];

  // ------------------------------------------------------------------
  // DUT - CDR frequency offset controlled via compile-time parameter
  // ------------------------------------------------------------------
  // Set via -DCDR_FREQ_OFFSET_PPM=<value> at compile time, or 0.0 default
`ifndef CDR_FREQ_OFFSET_PPM
  `define CDR_FREQ_OFFSET_PPM 0.0
`endif

  tt_um_raybello_serdesphy_top #(
      .CDR_FREQ_OFFSET_PPM(`CDR_FREQ_OFFSET_PPM)
  ) dut (
      .ui_in  (ui_in),
      .uo_out (uo_out),
      .uio_in (uio_in),
      .uio_out(uio_out),
      .uio_oe (uio_oe),
      .ua     (ua),
      .ena    (ena),
      .clk    (clk),
      .rst_n  (rst_n)
  );

  // ------------------------------------------------------------------
  // PLL observability for the UVM PLL tests. Hierarchical references are
  // intentional: these are internal analog behavioral-model signals, not
  // part of the Tiny Tapeout pin interface.
  // ------------------------------------------------------------------
  assign vif.clk_240m_pll    = dut.u_ana.u_pll.clk_240m_out;
  assign vif.pll_vco_control = dut.u_ana.u_pll.vco_control;
`ifdef GATE_LEVEL
  assign vif.pll_vco_trim    = dut.u_dig.vco_trim;
  assign vif.pll_cal_done    = 1'b1;
  assign vif.pll_cal_active  = 1'b0;
  assign vif.pll_lock_raw    = vif.pll_lock;
`else
  assign vif.pll_vco_trim    = dut.u_dig.u_top.u_pcs.u_pll_ctrl.vco_trim_out;
  assign vif.pll_cal_done    = dut.u_dig.u_top.u_pcs.u_pll_ctrl.cal_done;
  assign vif.pll_cal_active  = dut.u_dig.u_top.u_pcs.u_pll_ctrl.cal_active;
  assign vif.pll_lock_raw    = dut.u_dig.u_top.u_lockdet.pll_lock;
`endif

  // 1 us frequency monitor: count VCO edges and present MHz directly.
  initial begin
    pll_freq_edges = 0;
    vif.pll_freq_mhz = 0.0;
    forever begin
      #1000;
      vif.pll_freq_mhz = pll_freq_edges / 1.0;
      pll_freq_edges = 0;
    end
  end

  always @(posedge vif.clk_240m_pll) pll_freq_edges = pll_freq_edges + 1;

endmodule : system
