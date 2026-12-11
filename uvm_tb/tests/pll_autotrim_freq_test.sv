// PLL VCO auto-trim without the vctrl window comparator (directed, silicon-like).
//
// On silicon the loop-filter window comparator does not exist: the macro's vctrl_hi / vctrl_lo inputs are
// tied low, so pll_ctrl always sees the control voltage "in window" and the calibration has to steer the
// VCO_TRIM search from the lock detector's frequency flags alone. This test forces the two tile-model wires
// low (exactly the silicon tie-off) and checks, from several starting VCO_TRIM codes, that the calibration
// still ends with PLL_LOCK set and the PLL output at 235-245 MHz.
//
// Run it with +VCO_TRIM_STEP_MHZ=8.5 (the regression lists do): the behavioral VCO then steps like the
// transistor-level one (7.5-9.5 MHz per code), so from the end codes the loop filter alone can no longer
// pull the VCO to 240 MHz and the trim search has to move. With the default 5 MHz step every code locks.
// +VCO_OFFSET_MHZ=<real> shifts the whole VCO (a process corner), so the SAR has to land on another code.
//
//   PAT_001  for each start trim: PLL_LOCK asserts within the timeout after PLL_RST release
//   PAT_002  for each start trim: the measured PLL output is 235-245 MHz
//
// Only pins, the system_if frequency monitor and tile-model nets are used, so the test also runs against
// the gate-level netlist (where cal_done is not observable: the test waits for PLL_LOCK instead).

class pll_autotrim_freq_test extends uvm_test;

  `uvm_component_utils(pll_autotrim_freq_test)

  serdesphy_env      env;
  virtual system_if  vif;

  function new(string name = "pll_autotrim_freq_test", uvm_component parent = null);
    super.new(name, parent);
  endfunction

  function void build_phase(uvm_phase phase);
    super.build_phase(phase);
    env = serdesphy_env::type_id::create("env", this);
    if (!uvm_config_db#(virtual system_if)::get(this, "", "vif", vif))
      `uvm_fatal("NOVIF", "pll_autotrim_freq_test: virtual interface not set")
  endfunction

  // wait until PLL_LOCK equals val, or the timeout; returns 1 on success
  task automatic wait_lock(input bit val, input realtime timeout_ns, output bit got, output realtime t_ns);
    realtime t0;
    bit      seen;
    t0   = $realtime;
    seen = 1'b0;
    fork : lock_wait_blk
      begin
        wait (vif.pll_lock === val);
        seen = 1'b1;
      end
      begin
        #(timeout_ns * 1ns);
      end
    join_any
    disable lock_wait_blk;
    got  = seen;
    t_ns = $realtime - t0;
  endtask

  task run_phase(uvm_phase phase);
    system_init_vseq init_seq;
    int unsigned     starts[$] = '{0, 1, 3, 5, 8, 10, 12, 14, 15};
    bit              got;
    realtime         t_ns, worst_ns;
    real             freq_mhz;

    phase.raise_objection(this);

    if ($value$plusargs("VCO_TRIM_STEP_MHZ=%f", freq_mhz))
      `uvm_info("PLL_AUTOTRIM", $sformatf("behavioral VCO trim step %0.2f MHz", freq_mhz), UVM_LOW)
    else
      `uvm_info("PLL_AUTOTRIM", "behavioral VCO trim step 5 MHz (default; +VCO_TRIM_STEP_MHZ=8.5 is silicon-like)",
                UVM_LOW)
    if ($value$plusargs("VCO_OFFSET_MHZ=%f", freq_mhz))
      `uvm_info("PLL_AUTOTRIM", $sformatf("behavioral VCO offset %0.2f MHz", freq_mhz), UVM_LOW)

    init_seq = system_init_vseq::type_id::create("init_seq");
    init_seq.start(env.vseqr);

    // silicon: no vctrl window comparator, both flags tied low ("in window")
    force tb_top.u_system.dut.vctrl_hi = 1'b0;
    force tb_top.u_system.dut.vctrl_lo = 1'b0;

    worst_ns = 0;
    foreach (starts[i]) begin
      `uvm_info("PLL_AUTOTRIM", $sformatf("Calibrating from VCO_TRIM=%0d (vctrl flags tied low)", starts[i]),
                UVM_LOW)

      env.regmodel.set_pll_reset(1'b1, null);
      wait_lock(1'b0, 50_000, got, t_ns);
      if (!got)
        `uvm_error("PLL_AUTOTRIM", $sformatf("start=%0d: PLL_LOCK did not drop during PLL_RST", starts[i]))
      #(1us);
      env.regmodel.write_csr("pll_config", "vco_trim", starts[i], null);
      fork
        env.regmodel.set_pll_reset(1'b0, null);
      join_none
      // time the calibration from the PLL reset release on the tile (not the end of the I2C write)
      wait (tb_top.u_system.dut.pll_rst_n === 1'b1);
      wait_lock(1'b1, 400_000, got, t_ns);
      wait fork;
      if (!got) begin
        #(2us);
        `uvm_error("PLL_AUTOTRIM",
                   $sformatf("PAT_001 start=%0d: PLL_LOCK not set 400 us after PLL_RST release (trim=%0d, %0.1f MHz)",
                             starts[i], vif.pll_vco_trim, vif.pll_freq_mhz))
        continue;
      end
      if (t_ns > worst_ns) worst_ns = t_ns;

      #(3us); // let the 1 us frequency monitor refresh
      freq_mhz = vif.pll_freq_mhz;
      if (freq_mhz < 235.0 || freq_mhz > 245.0)
        `uvm_error("PLL_AUTOTRIM",
                   $sformatf("PAT_002 start=%0d: final trim=%0d, output %0.3f MHz outside 235-245 MHz",
                             starts[i], vif.pll_vco_trim, freq_mhz))
      else
        `uvm_info("PLL_AUTOTRIM",
                  $sformatf("  start=%0d -> trim=%0d, %0.3f MHz, PLL_LOCK after %0.2f us",
                            starts[i], vif.pll_vco_trim, freq_mhz, t_ns / 1000.0), UVM_LOW)
      if (vif.pll_lock !== 1'b1)
        `uvm_error("PLL_AUTOTRIM", $sformatf("start=%0d: PLL_LOCK fell after locking", starts[i]))
    end
    `uvm_info("PLL_AUTOTRIM", $sformatf("worst PLL reset release -> PLL_LOCK: %0.2f us", worst_ns / 1000.0),
              UVM_LOW)

    release tb_top.u_system.dut.vctrl_hi;
    release tb_top.u_system.dut.vctrl_lo;

    phase.drop_objection(this);
  endtask : run_phase

endclass : pll_autotrim_freq_test
