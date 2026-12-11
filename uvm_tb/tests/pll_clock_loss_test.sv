// PLL clock loss (directed): the lock detector must notice a 240 MHz clock that stops.
//
//   PCL_001  PLL_LOCK asserts after PLL_RST release
//   PCL_002  with the PLL clock into the macro stopped, PLL_LOCK drops within 30 us
//              (watchdog: one reference window without an answer, then pll_ctrl's 240-cycle debounce)
//   PCL_003  with the clock back, PLL_LOCK re-asserts
//
// The clock is stopped on the tile model's clk_240m net (the wire from the analog PLL to the macro), so
// the same test runs against the RTL and the gate-level netlist.

class pll_clock_loss_test extends uvm_test;

  `uvm_component_utils(pll_clock_loss_test)

  serdesphy_env      env;
  virtual system_if  vif;

  function new(string name = "pll_clock_loss_test", uvm_component parent = null);
    super.new(name, parent);
  endfunction

  function void build_phase(uvm_phase phase);
    super.build_phase(phase);
    env = serdesphy_env::type_id::create("env", this);
    if (!uvm_config_db#(virtual system_if)::get(this, "", "vif", vif))
      `uvm_fatal("NOVIF", "pll_clock_loss_test: virtual interface not set via uvm_config_db")
  endfunction

  task run_phase(uvm_phase phase);
    system_init_vseq init_seq;

    phase.raise_objection(this);

    init_seq = system_init_vseq::type_id::create("init_seq");
    init_seq.start(env.vseqr);

    env.regmodel.set_pll_reset(1'b0, null);
    #(30us);
    if (vif.pll_lock !== 1'b1) begin
      `uvm_error("PLL_CLK_LOSS", "PCL_001: PLL_LOCK did not assert after PLL_RST release")
      phase.drop_objection(this);
      return;
    end
    `uvm_info("PLL_CLK_LOSS", "PCL_001: PLL locked - OK", UVM_LOW)

    force tb_top.u_system.dut.clk_240m = 1'b0;
    #(30us);
    if (vif.pll_lock !== 1'b0)
      `uvm_error("PLL_CLK_LOSS", "PCL_002: PLL_LOCK still high 30 us after the PLL clock stopped")
    else
      `uvm_info("PLL_CLK_LOSS", "PCL_002: PLL_LOCK dropped after the PLL clock stopped - OK", UVM_LOW)

    release tb_top.u_system.dut.clk_240m;
    #(30us);
    if (vif.pll_lock !== 1'b1)
      `uvm_error("PLL_CLK_LOSS", "PCL_003: PLL_LOCK did not re-assert after the clock came back")
    else
      `uvm_info("PLL_CLK_LOSS", "PCL_003: PLL_LOCK re-asserted - OK", UVM_LOW)

    phase.drop_objection(this);
  endtask : run_phase

endclass : pll_clock_loss_test
