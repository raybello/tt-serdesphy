// Brings the system up then exercises RAL frontdoor read/write
// (through i2c_agent) on a handful of RW registers, checking the
// I2C readback against what was written. Uses the reg_model's
// name-based write_csr()/read_csr() convenience API for individual
// fields (which check their own status internally), and the plain
// register write()/read() for whole-byte checks.

class csr_rdwr_test extends uvm_test;

  `uvm_component_utils(csr_rdwr_test)

  serdesphy_env env;

  function new(string name = "csr_rdwr_test", uvm_component parent = null);
    super.new(name, parent);
  endfunction

  function void build_phase(uvm_phase phase);
    super.build_phase(phase);
    env = serdesphy_env::type_id::create("env", this);
  endfunction

  task run_phase(uvm_phase phase);
    system_init_vseq init_seq;
    uvm_status_e      status;
    uvm_reg_data_t     rdata;

    phase.raise_objection(this);

    init_seq = system_init_vseq::type_id::create("init_seq");
    init_seq.start(env.vseqr);

    // TX_CONFIG: enable TX + PRBS, field by field via write_csr/read_csr.
    env.regmodel.write_csr("tx_config", "tx_en", 1'b1, null);
    env.regmodel.write_csr("tx_config", "tx_prbs_en", 1'b1, null);

    env.regmodel.read_csr("tx_config", "tx_en", rdata, null);
    if (rdata != 1'h1)
      `uvm_error("CSR_RDWR", $sformatf("tx_config.tx_en readback mismatch: exp=1 got=%0d", rdata))

    env.regmodel.read_csr("tx_config", "tx_prbs_en", rdata, null);
    if (rdata != 1'h1)
      `uvm_error("CSR_RDWR",
                 $sformatf("tx_config.tx_prbs_en readback mismatch: exp=1 got=%0d", rdata))

    // DATA_SELECT: select FIFO on RX (whole-register write/read).
    env.regmodel.data_select.write(status, 8'h02, UVM_FRONTDOOR, env.regmodel.csr_map, null);
    env.regmodel.data_select.read(status, rdata, UVM_FRONTDOOR, env.regmodel.csr_map, null);
    if (rdata[1:0] != 2'h2)
      `uvm_error("CSR_RDWR",
                 $sformatf("DATA_SELECT readback mismatch: exp=0x2 got=0x%0h", rdata[1:0]))

    // DEBUG_ENABLE
    env.regmodel.write_csr("debug_enable", "dbg_vctrl", 1'b1, null);
    env.regmodel.write_csr("debug_enable", "dbg_pd", 1'b1, null);
    env.regmodel.read_csr("debug_enable", "dbg_vctrl", rdata, null);
    if (rdata != 1'h1)
      `uvm_error("CSR_RDWR",
                 $sformatf("debug_enable.dbg_vctrl readback mismatch: exp=1 got=%0d", rdata))
    env.regmodel.read_csr("debug_enable", "dbg_pd", rdata, null);
    if (rdata != 1'h1)
      `uvm_error("CSR_RDWR",
                 $sformatf("debug_enable.dbg_pd readback mismatch: exp=1 got=%0d", rdata))

    // ANA_CONFIG (0x08): reset value, reserved-bit masking, field readback, and no alias onto
    // PHY_ENABLE (with the old 3-bit address decode 0x08 wrote PHY_ENABLE)
    begin
      uvm_reg_data_t phy_before, phy_after, ana;
      env.regmodel.read_reg_by_addr(system_pkg::REG_ANA_CONFIG, ana, null);
      if (ana[7:0] != 8'h42)
        `uvm_error("CSR_RDWR", $sformatf("ANA_CONFIG reset value: exp=0x42 got=0x%02h", ana[7:0]))
      env.regmodel.read_reg_by_addr(system_pkg::REG_PHY_ENABLE, phy_before, null);
      env.regmodel.write_reg_by_addr(system_pkg::REG_ANA_CONFIG, 8'hFF, null);
      env.regmodel.read_reg_by_addr(system_pkg::REG_ANA_CONFIG, ana, null);
      if (ana[7:0] != 8'h7F)
        `uvm_error("CSR_RDWR", $sformatf("ANA_CONFIG after writing 0xFF: exp=0x7F (bit 7 reserved) got=0x%02h", ana[7:0]))
      env.regmodel.read_reg_by_addr(system_pkg::REG_PHY_ENABLE, phy_after, null);
      if (phy_after[7:0] != phy_before[7:0])
        `uvm_error("CSR_RDWR", $sformatf("writing ANA_CONFIG changed PHY_ENABLE: 0x%02h -> 0x%02h (address alias)",
                                         phy_before[7:0], phy_after[7:0]))
      env.regmodel.write_csr("ana_config", "dbg_ana_sel", 3'h5, null);
      env.regmodel.read_csr("ana_config", "dbg_ana_sel", rdata, null);
      if (rdata != 3'h5)
        `uvm_error("CSR_RDWR", $sformatf("ana_config.dbg_ana_sel readback mismatch: exp=5 got=%0d", rdata))
      env.regmodel.write_reg_by_addr(system_pkg::REG_ANA_CONFIG, 8'h42, null);   // back to reset
    end

    // STATUS is read-only - just log it.
    env.regmodel.read_csr("status", "pll_lock", rdata, null);
    `uvm_info("CSR_RDWR", $sformatf("STATUS.pll_lock = %0d", rdata), UVM_LOW)

    #5us;

    phase.drop_objection(this);
  endtask : run_phase

endclass : csr_rdwr_test
