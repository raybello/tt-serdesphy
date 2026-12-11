// TEST_MODE (ui_in[7]): digital loopback (directed, pin-level: runs on the RTL and the gate-level netlist).
//
// With TEST_MODE=1 the RX datapath takes the TX serializer's chips directly (no RX amplifier, samplers
// or CDR), so FIFO traffic loops back with the analog receiver off.
//
//   TM_001  TEST_MODE=1 turns the analog RX enable (the macro's rx_en pin) off and CDR_LOCK stays low
//   TM_002  a byte stream through TX FIFO -> serializer -> RX framer -> RX FIFO arrives exactly
//   TM_003  TEST_MODE=0 gives the receiver back to the analog path (rx_en pin high again)

class test_mode_test extends uvm_test;

  `uvm_component_utils(test_mode_test)

  serdesphy_env      env;
  virtual system_if  vif;

  function new(string name = "test_mode_test", uvm_component parent = null);
    super.new(name, parent);
  endfunction

  function void build_phase(uvm_phase phase);
    super.build_phase(phase);
    env = serdesphy_env::type_id::create("env", this);
    if (!uvm_config_db#(virtual system_if)::get(this, "", "vif", vif))
      `uvm_fatal("NOVIF", "test_mode_test: virtual interface not set via uvm_config_db")
  endfunction

  task automatic set_pins(input bit tm, input bit lpbk);
    phy_set_config_seq cfg = phy_set_config_seq::type_id::create("cfg");
    cfg.lpbk_en   = lpbk;
    cfg.test_mode = tm;
    cfg.start(env.vseqr.phy_io_sqr);
  endtask

  task automatic send(input bit [7:0] b);
    phy_send_byte_seq seq = phy_send_byte_seq::type_id::create("b");
    seq.byte_val   = b;
    seq.gap_cycles = 0;
    seq.start(env.vseqr.phy_io_sqr);
  endtask

  task run_phase(uvm_phase phase);
    system_init_vseq init_seq;
    bit [7:0]        payload[$];
    bit [3:0]        rx[$];
    bit [3:0]        hdr[8] = '{4'h5, 4'hA, 4'hA, 4'h5, 4'h3, 4'hC, 4'hC, 4'h3};
    int              start, nerr;
    bit              collecting;

    phase.raise_objection(this);

    init_seq = system_init_vseq::type_id::create("init_seq");
    init_seq.start(env.vseqr);
    env.regmodel.set_pll_reset(1'b0, null);
    #(20us);
    if (!vif.pll_lock) `uvm_error("TEST_MODE", "PLL_LOCK did not assert")

    env.regmodel.write_reg_by_addr(system_pkg::REG_DATA_SELECT, 8'h01, null);
    env.regmodel.write_reg_by_addr(system_pkg::REG_RX_CONFIG, 8'h03, null);
    env.regmodel.write_reg_by_addr(system_pkg::REG_TX_CONFIG, 8'h03, null);
    set_pins(1'b1, 1'b0);       // TEST_MODE on, analog loopback off
    #(1us);

    if (tb_top.u_system.dut.rx_en !== 1'b0)
      `uvm_error("TEST_MODE", "TM_001: analog RX enable still on with TEST_MODE=1")
    else
      `uvm_info("TEST_MODE", "TM_001: TEST_MODE=1 turns the analog RX amplifier off - OK", UVM_LOW)

    for (int i = 0; i < 48; i++) begin
      bit [7:0] b;
      do b = 8'($urandom); while (b == 8'h00 || b == 8'hFF);
      payload.push_back(b);
    end
    collecting = 1'b1;
    fork
      forever begin
        @(posedge vif.clk_ref_24m);
        if (!collecting) break;
        if (vif.rx_valid) rx.push_back(vif.rx_data);
      end
    join_none
    send(8'hA5); send(8'h5A); send(8'hC3); send(8'h3C);
    foreach (payload[i]) send(payload[i]);
    #(5us);
    collecting = 1'b0;

    if (vif.cdr_lock !== 1'b0)
      `uvm_error("TEST_MODE", "TM_001: CDR_LOCK high in TEST_MODE (the picker should be held off)")

    start = -1;
    for (int i = 0; i + 8 <= rx.size() && start < 0; i++) begin
      bit m = 1'b1;
      for (int j = 0; j < 8; j++) if (rx[i + j] !== hdr[j]) m = 1'b0;
      if (m) start = i + 8;
    end
    nerr = 0;
    if (start < 0) nerr = payload.size();
    else foreach (payload[i]) begin
      bit [3:0] lo = (start + 2*i     < rx.size()) ? rx[start + 2*i]     : 4'hx;
      bit [3:0] hi = (start + 2*i + 1 < rx.size()) ? rx[start + 2*i + 1] : 4'hx;
      if ({hi, lo} !== payload[i]) nerr++;
    end
    if (nerr == 0)
      `uvm_info("TEST_MODE", $sformatf("TM_002: %0d bytes looped back digitally, exact - OK", payload.size()), UVM_LOW)
    else
      `uvm_error("TEST_MODE", $sformatf("TM_002: %0d of %0d bytes wrong or missing (header at nibble %0d of %0d)",
                                        nerr, payload.size(), start, rx.size()))

    set_pins(1'b0, 1'b1);
    #(1us);
    if (tb_top.u_system.dut.rx_en !== 1'b1)
      `uvm_error("TEST_MODE", "TM_003: analog RX enable not restored with TEST_MODE=0")
    else
      `uvm_info("TEST_MODE", "TM_003: TEST_MODE=0 restores the analog receiver - OK", UVM_LOW)

    phase.drop_objection(this);
  endtask : run_phase

endclass : test_mode_test
