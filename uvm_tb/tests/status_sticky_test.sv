// STATUS sticky bits, clear-on-read, RX_ALIGN_RST and the PRBS error view on RXD (directed).
//
//   SS_001  FIFO_ERR and PRBS_ERR read 0 after reset and init (no spurious underflow from an idle RX FIFO)
//   SS_002  a TX FIFO overflow sets FIFO_ERR; reading CDR_CONFIG (0x05) does NOT clear it
//   SS_003  the first STATUS read returns FIFO_ERR=1 and clears it; the next read returns 0
//   SS_004  RX_ALIGN_RST self-clears: RX_CONFIG reads back without bit 3 after writing it
//   SS_005  RX_DATA_SEL=1: RXD = PRBS error count (0 on a clean link), RX_VALID = checker synced
//   SS_006  injected PRBS mismatches set PRBS_ERR (pin and STATUS) and the RXD count saturates at 0xF
//   SS_007  with the mismatches stopped, the first STATUS read returns PRBS_ERR=1 and clears it (pin too)
//   SS_008  RX_ALIGN_RST clears the error count (RXD back to 0)

class status_sticky_test extends uvm_test;

  `uvm_component_utils(status_sticky_test)

  serdesphy_env      env;
  virtual system_if  vif;

  function new(string name = "status_sticky_test", uvm_component parent = null);
    super.new(name, parent);
  endfunction

  function void build_phase(uvm_phase phase);
    super.build_phase(phase);
    env = serdesphy_env::type_id::create("env", this);
    if (!uvm_config_db#(virtual system_if)::get(this, "", "vif", vif))
      `uvm_fatal("NOVIF", "status_sticky_test: virtual interface not set via uvm_config_db")
  endfunction

  task automatic check(input bit ok, input string id, input string msg);
    if (ok) `uvm_info("STATUS_STICKY", {id, ": ", msg, " - OK"}, UVM_LOW)
    else    `uvm_error("STATUS_STICKY", {id, ": ", msg, " - FAILED"})
  endtask

  task automatic read_status_byte(output bit [7:0] st);
    uvm_reg_data_t d;
    env.regmodel.read_reg_by_addr(system_pkg::REG_STATUS, d, null);
    st = d[7:0];
  endtask

  task run_phase(uvm_phase phase);
    system_init_vseq init_seq;
    uvm_reg_data_t   d;
    bit [7:0]        st;
    bit              got;

    phase.raise_objection(this);

    init_seq = system_init_vseq::type_id::create("init_seq");
    init_seq.start(env.vseqr);

    // SS_001: RX enabled with its FIFO idle and empty must not raise FIFO_ERR
    env.regmodel.write_reg_by_addr(system_pkg::REG_RX_CONFIG, 8'h03, null);   // RX_EN, RX_FIFO_EN
    #(5us);
    read_status_byte(st);
    check(st[7] == 1'b0 && st[6] == 1'b0, "SS_001",
          $sformatf("FIFO_ERR=%0d PRBS_ERR=%0d after init with the RX FIFO idle (expect 0, 0)", st[7], st[6]));

    env.regmodel.set_pll_reset(1'b0, null);
    #(20us);
    if (!vif.pll_lock) `uvm_error("STATUS_STICKY", "PLL_LOCK did not assert")

    // SS_002: fill the TX FIFO with nothing draining it (TX_DATA_SEL=0 = PRBS, PRBS off), then overflow it
    env.regmodel.write_reg_by_addr(system_pkg::REG_DATA_SELECT, 8'h00, null);
    env.regmodel.write_reg_by_addr(system_pkg::REG_TX_CONFIG, 8'h03, null);   // TX_EN, TX_FIFO_EN
    for (int unsigned i = 0; i < 6; i++) begin
      phy_send_byte_seq seq = phy_send_byte_seq::type_id::create($sformatf("ovf_%0d", i));
      seq.byte_val = 8'h10 + i;
      seq.start(env.vseqr.phy_io_sqr);
    end
    #(2us);
    env.regmodel.read_reg_by_addr(system_pkg::REG_CDR_CONFIG, d, null);       // must not clear
    read_status_byte(st);
    check(st[7] == 1'b1 && st[2] == 1'b1, "SS_002",
          $sformatf("after 6 bytes into the 4-deep FIFO and a CDR_CONFIG read: FIFO_ERR=%0d TX_FIFO_FULL=%0d (expect 1, 1)",
                    st[7], st[2]));
    // SS_003: that read cleared it (the overflow is a past event)
    read_status_byte(st);
    check(st[7] == 1'b0, "SS_003", $sformatf("second STATUS read FIFO_ERR=%0d (expect 0: cleared on read)", st[7]));

    // PRBS link: TX PRBS -> loopback -> CDR -> checker
    env.regmodel.write_reg_by_addr(system_pkg::REG_TX_CONFIG, 8'h05, null);   // TX_EN, TX_PRBS_EN
    env.regmodel.write_reg_by_addr(system_pkg::REG_RX_CONFIG, 8'h05, null);   // RX_EN, RX_PRBS_CHK_EN
    got = 1'b0;
    fork : cdr_wait
      begin wait (vif.cdr_lock == 1'b1); got = 1'b1; end
      begin #(600us); end
    join_any
    disable cdr_wait;
    if (!got) begin
      `uvm_error("STATUS_STICKY", "CDR_LOCK did not assert - cannot continue")
      phase.drop_objection(this);
      return;
    end

    // SS_004: RX_ALIGN_RST pulse, read back without it
    env.regmodel.write_reg_by_addr(system_pkg::REG_RX_CONFIG, 8'h0D, null);
    env.regmodel.read_reg_by_addr(system_pkg::REG_RX_CONFIG, d, null);
    check(d[7:0] == 8'h05, "SS_004", $sformatf("RX_CONFIG after writing 0x0D reads 0x%02h (expect 0x05)", d[7:0]));

    // SS_005: error view on RXD
    env.regmodel.write_reg_by_addr(system_pkg::REG_DATA_SELECT, 8'h02, null);  // TX PRBS, RX_DATA_SEL=1
    #(20us);
    read_status_byte(st);
    check(vif.rx_valid === 1'b1 && vif.rx_data === 4'h0 && st[6] == 1'b0, "SS_005",
          $sformatf("clean link: RX_VALID=%b RXD=0x%0h PRBS_ERR=%0d (expect 1, 0, 0)", vif.rx_valid, vif.rx_data, st[6]));

    // SS_006: stale checker LFSR after disable / enable mismatches every byte
    env.regmodel.write_reg_by_addr(system_pkg::REG_RX_CONFIG, 8'h01, null);
    #(2us);
    env.regmodel.write_reg_by_addr(system_pkg::REG_RX_CONFIG, 8'h05, null);
    #(20us);
    read_status_byte(st);
    check(vif.prbs_err === 1'b1 && st[6] == 1'b1 && vif.rx_data === 4'hF, "SS_006",
          $sformatf("injected mismatches: PRBS_ERR pin=%b STATUS=%0d RXD=0x%0h (expect 1, 1, 0xF)", vif.prbs_err, st[6], vif.rx_data));

    // SS_007: stop the mismatches (checker off), then clear-on-read
    env.regmodel.write_reg_by_addr(system_pkg::REG_RX_CONFIG, 8'h01, null);
    #(2us);
    read_status_byte(st);
    check(st[6] == 1'b1, "SS_007", $sformatf("first STATUS read after the errors PRBS_ERR=%0d (expect 1)", st[6]));
    read_status_byte(st);
    check(st[6] == 1'b0 && vif.prbs_err === 1'b0, "SS_007",
          $sformatf("second STATUS read PRBS_ERR=%0d pin=%b (expect 0, 0)", st[6], vif.prbs_err));

    // SS_008: the count survives until RX_ALIGN_RST
    check(vif.rx_data === 4'hF, "SS_008", $sformatf("RXD count kept after clear-on-read: 0x%0h (expect 0xF)", vif.rx_data));
    env.regmodel.write_reg_by_addr(system_pkg::REG_RX_CONFIG, 8'h0D, null);   // re-enable + RX_ALIGN_RST
    #(20us);
    check(vif.rx_data === 4'h0 && vif.prbs_err === 1'b0, "SS_008",
          $sformatf("after RX_ALIGN_RST: RXD=0x%0h PRBS_ERR=%b (expect 0, 0: count cleared, checker re-seeded)", vif.rx_data, vif.prbs_err));

    phase.drop_objection(this);
  endtask : run_phase

endclass : status_sticky_test
