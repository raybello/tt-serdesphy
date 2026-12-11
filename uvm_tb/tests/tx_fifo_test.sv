// TX FIFO status/overflow tests (TEST_CHECKLIST.md category 5.2,
// TX_003-008) plus TX_IDLE override (TX_CONFIG bit 3, REG_008/REG_009 in
// the register-map category, re-checked here against live data flow
// rather than just a register readback).
//
// TX_FIFO_FULL/overflow is forced by selecting PRBS as the TX_DATA_SEL source (so serdesphy_tx_word
// never pops the FIFO) while still feeding nibbles with TX_FIFO_EN=1 - the FIFO write path
// (serdesphy_word_assembler -> serdesphy_tx_fifo) does not depend on TX_DATA_SEL. With TX_DATA_SEL=FIFO
// the line drains a word every 3 reference cycles, faster than nibbles at the documented 12 MHz fill it.

class tx_fifo_test extends uvm_test;

  `uvm_component_utils(tx_fifo_test)

  serdesphy_env      env;
  virtual system_if  vif;

  function new(string name = "tx_fifo_test", uvm_component parent = null);
    super.new(name, parent);
  endfunction

  function void build_phase(uvm_phase phase);
    super.build_phase(phase);
    env = serdesphy_env::type_id::create("env", this);
    if (!uvm_config_db#(virtual system_if)::get(this, "", "vif", vif))
      `uvm_fatal("NOVIF", "tx_fifo_test: virtual interface not set via uvm_config_db")
  endfunction

  task run_phase(uvm_phase phase);
    system_init_vseq init_seq;
    uvm_reg_data_t    rdata;

    phase.raise_objection(this);

    init_seq = system_init_vseq::type_id::create("init_seq");
    init_seq.start(env.vseqr);

    // The TX serializer/driver is clocked from the PLL. csr_init_vseq leaves
    // PLL_RST asserted so tests can program VCO_TRIM first; release it here so
    // the TX output stage has a clock before checking idle levels.
    env.regmodel.set_pll_reset(1'b0, null);
    #(20us);
    if (!vif.pll_lock)
      `uvm_error("TX_FIFO", "PLL did not lock; TX serializer has no clock")

    // TX_003: FIFO depth = 4 words. Verify full asserts after 4 writes.
    //
    // TX_DATA_SEL=0 (PRBS, with TX_PRBS_EN=0) so the FIFO write side fills but the word stage never
    // takes from it; TX_FIFO_EN=1 so word_assembler/tx_fifo are enabled.
    env.regmodel.write_reg_by_addr(system_pkg::REG_DATA_SELECT, 8'h00, null);
    env.regmodel.write_reg_by_addr(system_pkg::REG_TX_CONFIG, 8'h03, null);  // TX_EN=1, TX_FIFO_EN=1

    env.regmodel.read_csr("status", "tx_fifo_empty", rdata, null);
    if (rdata != 1'h1)
      `uvm_error("TX_FIFO", $sformatf("TX_006: expected TX_FIFO_EMPTY=1 before any writes, got %0d", rdata))
    else
      `uvm_info("TX_FIFO", "TX_006: TX_FIFO_EMPTY asserted before any writes - OK", UVM_LOW)

    for (int unsigned i = 0; i < 4; i++) begin
      phy_send_byte_seq seq = phy_send_byte_seq::type_id::create($sformatf("fill_%0d", i));
      seq.byte_val = 8'h00 + i;
      seq.start(env.vseqr.phy_io_sqr);
    end
    #(2us);  // let the last write settle through the CDC/status path

    env.regmodel.read_csr("status", "tx_fifo_full", rdata, null);
    if (rdata != 1'h1)
      `uvm_error("TX_FIFO", $sformatf("TX_005: expected TX_FIFO_FULL=1 after 4 writes, got %0d", rdata))
    else
      `uvm_info("TX_FIFO", "TX_005: TX_FIFO_FULL asserted after 4 writes - OK", UVM_LOW)

    // TX_007: FIFO_ERR is 0 while the FIFO is merely full (no write refused yet) ...
    env.regmodel.read_csr("status", "fifo_err", rdata, null);
    if (rdata != 1'h0)
      `uvm_error("TX_FIFO", $sformatf("TX_007: expected FIFO_ERR=0 with the FIFO full but not overflowed, got %0d", rdata))
    else
      `uvm_info("TX_FIFO", "TX_007: FIFO_ERR=0 before any overflow - OK", UVM_LOW)

    // ... one more write while full overflows and sets FIFO_ERR (sticky, docs/info.md 4.2/5.7),
    // discarding the data.
    begin
      phy_send_byte_seq seq = phy_send_byte_seq::type_id::create("overflow_byte");
      seq.byte_val = 8'hFF;
      seq.start(env.vseqr.phy_io_sqr);
    end
    #(2us);

    env.regmodel.read_csr("status", "fifo_err", rdata, null);
    if (rdata != 1'h1)
      `uvm_error("TX_FIFO", $sformatf("TX_007: expected FIFO_ERR=1 after overflow write, got %0d", rdata))
    else
      `uvm_info("TX_FIFO", "TX_007: FIFO_ERR (overflow) asserted - OK", UVM_LOW)

    // that read cleared it (clear-on-read; the overflow is a past event)
    env.regmodel.read_csr("status", "fifo_err", rdata, null);
    if (rdata != 1'h0)
      `uvm_error("TX_FIFO", $sformatf("TX_007: FIFO_ERR still %0d on the read after the one that reported it", rdata))
    else
      `uvm_info("TX_FIFO", "TX_007: FIFO_ERR cleared by the STATUS read - OK", UVM_LOW)

    // TX_008/TX_009: TX_IDLE (bit 3) forces the idle pattern and
    // overrides all data sources (docs/info.md 5.2) - verified here by
    // observing txp/txn go to their defined idle levels once selected,
    // regardless of the still-full FIFO/PRBS data sitting behind it.
    env.regmodel.write_reg_by_addr(system_pkg::REG_TX_CONFIG, 8'h0B, null);  // TX_EN=1,TX_FIFO_EN=1,TX_IDLE=1
    #(1us);
    if (vif.txp !== 1'b0 || vif.txn !== 1'b1)
      `uvm_error("TX_FIFO",
                 $sformatf("TX_008/009: TX_IDLE did not force the documented idle levels (txp=%b txn=%b)",
                            vif.txp, vif.txn))
    else
      `uvm_info("TX_FIFO", "TX_008/009: TX_IDLE forces idle output levels, overriding FIFO/PRBS - OK", UVM_LOW)

    phase.drop_objection(this);
  endtask : run_phase

endclass : tx_fifo_test
