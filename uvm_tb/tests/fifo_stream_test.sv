// Byte-exact FIFO loopback stream (directed): TX nibbles -> TX FIFO -> line -> CDR -> RX FIFO -> RXD.
//
// Every payload byte must come out once, in order, with nothing dropped, duplicated or inserted, and
// FIFO_ERR must stay 0. Bytes are sent back to back at the documented 12 MHz nibble rate.
//
//   stream: 150 x 0x96 (CDR acquisition), header A5 5A C3 3C, NPAYLOAD payload bytes, 80 x 0x96
//   check:  the first header in the RXD nibble stream, then the payload compared nibble for nibble
//
// Plusargs:
//   +SPECIAL=1   payload includes 0x00 / 0xFF runs (the all-equal Manchester patterns; otherwise excluded)
//   +GAP_US=N    bursty: an idle line gap of N us after every 8 payload bytes (the CDR loses lock in a gap
//                longer than its 256-cycle window; the data after the gap must still arrive)
//   +NPAYLOAD=N  payload length (default 96)

class fifo_stream_test extends uvm_test;

  `uvm_component_utils(fifo_stream_test)

  serdesphy_env      env;
  virtual system_if  vif;

  function new(string name = "fifo_stream_test", uvm_component parent = null);
    super.new(name, parent);
  endfunction

  function void build_phase(uvm_phase phase);
    super.build_phase(phase);
    env = serdesphy_env::type_id::create("env", this);
    if (!uvm_config_db#(virtual system_if)::get(this, "", "vif", vif))
      `uvm_fatal("NOVIF", "fifo_stream_test: virtual interface not set via uvm_config_db")
  endfunction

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
    int              special = 0, gap_us = 0, npay = 96;
    int              start, nerr, first_err;
    bit              collecting;
    uvm_reg_data_t   st;

    void'($value$plusargs("SPECIAL=%d", special));
    void'($value$plusargs("GAP_US=%d", gap_us));
    void'($value$plusargs("NPAYLOAD=%d", npay));

    phase.raise_objection(this);

    init_seq = system_init_vseq::type_id::create("init_seq");
    init_seq.start(env.vseqr);
    env.regmodel.set_pll_reset(1'b0, null);
    #(20us);
    if (!vif.pll_lock) `uvm_error("FIFO_STREAM", "PLL_LOCK did not assert")

    env.regmodel.write_reg_by_addr(system_pkg::REG_DATA_SELECT, 8'h01, null);  // TX from FIFO, RXD from FIFO
    env.regmodel.write_reg_by_addr(system_pkg::REG_RX_CONFIG, 8'h03, null);    // RX_EN, RX_FIFO_EN
    env.regmodel.write_reg_by_addr(system_pkg::REG_TX_CONFIG, 8'h03, null);    // TX_EN, TX_FIFO_EN
    env.regmodel.read_reg_by_addr(system_pkg::REG_STATUS, st, null);           // clear stale stickies

    for (int i = 0; i < npay; i++) begin
      bit [7:0] b;
      if (special && (i % 6) < 3) b = (i % 12) < 6 ? 8'h00 : 8'hFF;   // runs of 0x00 and 0xFF
      else begin
        do b = 8'($urandom); while (b == 8'h00 || b == 8'hFF);
      end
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

    for (int i = 0; i < 150; i++) send(8'h96);
    send(8'hA5); send(8'h5A); send(8'hC3); send(8'h3C);
    foreach (payload[i]) begin
      send(payload[i]);
      if (gap_us != 0 && (i % 8) == 7) #(gap_us * 1us);
    end
    for (int i = 0; i < 80; i++) send(8'h96);
    #(10us);
    collecting = 1'b0;

    start = -1;
    for (int i = 0; i + 8 <= rx.size() && start < 0; i++) begin
      bit m = 1'b1;
      for (int j = 0; j < 8; j++) if (rx[i + j] !== hdr[j]) m = 1'b0;
      if (m) start = i + 8;
    end
    if (start < 0) begin
      `uvm_error("FIFO_STREAM", $sformatf("header A5 5A C3 3C not found in %0d RX nibbles", rx.size()))
    end else begin
      nerr = 0; first_err = -1;
      foreach (payload[i]) begin
        bit [3:0] lo = (start + 2*i     < rx.size()) ? rx[start + 2*i]     : 4'hx;
        bit [3:0] hi = (start + 2*i + 1 < rx.size()) ? rx[start + 2*i + 1] : 4'hx;
        if ({hi, lo} !== payload[i]) begin
          nerr++;
          if (first_err < 0) first_err = i;
          if (nerr <= 8)
            `uvm_info("FIFO_STREAM", $sformatf("byte %0d: sent 0x%02h received 0x%01h%01h", i, payload[i], hi, lo), UVM_LOW)
        end
      end
      if (nerr == 0)
        `uvm_info("FIFO_STREAM", $sformatf("FS_001: %0d payload bytes received exactly, in order (special=%0d gap_us=%0d) - OK",
                                          payload.size(), special, gap_us), UVM_LOW)
      else
        `uvm_error("FIFO_STREAM", $sformatf("FS_001: %0d of %0d payload bytes wrong, first at byte %0d (special=%0d gap_us=%0d)",
                                           nerr, payload.size(), first_err, special, gap_us))
    end

    env.regmodel.read_reg_by_addr(system_pkg::REG_STATUS, st, null);
    if (st[7])
      `uvm_error("FIFO_STREAM", "FS_002: FIFO_ERR set during the stream (a FIFO overflowed)")
    else
      `uvm_info("FIFO_STREAM", "FS_002: no FIFO overflow at the 12 MHz nibble rate - OK", UVM_LOW)

    phase.drop_objection(this);
  endtask : run_phase

endclass : fifo_stream_test
