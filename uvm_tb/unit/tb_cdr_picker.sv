// Unit test: CDR phase samplers + picker (src/analog/ana_rx/serdesphy_ana_cdr_samplers.v,
// src/digital/rx/serdesphy_cdr_picker.v). A continuous Manchester-coded PRBS-7 stream at 240 Mchip/s
// is received with an RX clock offset by PPM (+: RX faster than the data) and edge jitter JIT_PS;
// the delivered chips (0/1/2 per cycle) are aligned to the transmitted chips and every one compared.
//   iverilog -g2012 -DPPM=2000 -DJIT_PS=0 -o tb uvm_tb/unit/tb_cdr_picker.sv <the two sources> && vvp tb
`timescale 1ns / 1fs      // fine enough that #UI and #(TRX/2) don't round into a frequency offset
`ifndef PPM
 `define PPM 0
`endif
`ifndef JIT_PS
 `define JIT_PS 0
`endif
`ifndef GAP_MIN
 `define GAP_MIN 4
`endif
`ifndef GAP_MAX
 `define GAP_MAX 120
`endif
`ifndef SEED
 `define SEED 7
`endif
module tb_cdr_picker;
  localparam real UI = 1000.0 / 240.0;               // data chip period, ns
  localparam real TRX = UI / (1.0 + `PPM * 1e-6);    // RX clock period
  localparam integer NCHIPS = 40000;

  reg clk = 0, rst_n = 0, data = 0;
  wire [9:0] snap;
  wire [1:0] nbits;
  wire bit0, bit1, lock, step;
  wire [3:0] pick;
  wire ve, vl;

  wire [9:0] sraw;
  serdesphy_ana_cdr_samplers u_s (.clk(clk), .data(data), .s(sraw));
  serdesphy_snap_retime u_r (.clk(clk), .rst_n(rst_n), .s(sraw), .snap(snap));
  serdesphy_cdr_picker u_p (.clk(clk), .rst_n(rst_n), .cdr_rst(1'b0), .enable(1'b1), .cdr_gain(3'd4),
                            .cdr_fast_lock(1'b0), .snap(snap), .nbits(nbits), .bit0(bit0), .bit1(bit1),
                            .cdr_lock(lock), .step_toggle(step), .pick(pick), .vote_early(ve), .vote_late(vl));

  always #(TRX / 2.0) clk = ~clk;

  // transmitted chips: Manchester PRBS-7 (0 -> 10, 1 -> 01). With BURST, 8-bit words (a start chip 1
  // then 16 chips) are separated by idle-low gaps of GAP_MIN..GAP_MAX chips, as the TX sends them.
  reg tx [0:NCHIPS-1];
  realtime tstart [0:NCHIPS];
  reg [7:0] words [0:NCHIPS/16];
  integer i, s, w, nwords, gseed, j, b;
  initial begin
    s = 7'h7f; i = 0; nwords = 0; gseed = `SEED;
`ifdef BURST
    while (i < NCHIPS - 64) begin
      w = 0;
      for (b = 0; b < 8; b = b + 1) begin s = {s[5:0], s[6] ^ s[5]}; w = (w << 1) | s[0]; end
      words[nwords] = w[7:0]; nwords = nwords + 1;
      tx[i] = 1'b1; i = i + 1;                       // start chip
      for (b = 7; b >= 0; b = b - 1) begin
        tx[i] = w[b] ? 1'b0 : 1'b1; tx[i + 1] = w[b] ? 1'b1 : 1'b0; i = i + 2;
      end
      j = $dist_uniform(gseed, `GAP_MIN, `GAP_MAX);
      for (b = 0; b < j && i < NCHIPS; b = b + 1) begin tx[i] = 1'b0; i = i + 1; end
    end
    for (; i < NCHIPS; i = i + 1) tx[i] = 1'b0;
`else
    for (i = 0; i < NCHIPS; i = i + 2) begin
      s = {s[5:0], s[6] ^ s[5]};
      tx[i] = s[0] ? 1'b0 : 1'b1;
      tx[i + 1] = s[0] ? 1'b1 : 1'b0;
    end
`endif
  end
  integer seed = `SEED - 6;
  initial begin
    #3.3;
    for (i = 0; i < NCHIPS; i = i + 1) begin
      data = tx[i];
      tstart[i] = $realtime;
      #(UI + ($dist_uniform(seed, -`JIT_PS, `JIT_PS) / 1000.0) * (i % 2 ? 1 : -1));
    end
  end

  // received chips
  reg rx [0:2*NCHIPS];
  integer nrx = 0, t_lock_ns = -1, wraps0 = 0, wraps2 = 0;
  always @(posedge clk) if (rst_n) begin
    if (nbits >= 1) begin rx[nrx] = bit0; nrx = nrx + 1; end
    if (nbits == 2) begin rx[nrx] = bit1; nrx = nrx + 1; wraps2 = wraps2 + 1; end
    if (nbits == 0) wraps0 = wraps0 + 1;
    if (lock && t_lock_ns < 0) t_lock_ns = $realtime;
  end

  integer off, best_off, best_err, err, n, k, first_err;
  // ---- ground truth: which transmitted chip each delivered bit was sampled from
  realtime te [0:4];          // last posedge times, te[0] newest
  integer last_chip = -1, anomalies = 0, npos = 0, nedge_s = 0, hh;
  integer hist [0:9];
  integer pickhist [0:9];
  initial for (hh = 0; hh < 10; hh = hh + 1) pickhist[hh] = 0;
  initial for (hh = 0; hh < 10; hh = hh + 1) hist[hh] = 0;
  real    m;
  task automatic deliver(input realtime ts, input integer pk, input integer which);
    integer c; real pos;
    // chip containing ts, from the recorded chip start times (search forward from the last one)
    c = (last_chip > 2) ? last_chip - 2 : 0;
    while (c < NCHIPS - 1 && tstart[c + 1] <= ts) c = c + 1;
    pos = c + (ts - tstart[c]) / (tstart[c + 1] - tstart[c]);
    if ($realtime > 2000) begin
      npos = npos + 1;
      if (pos - c < 0.2 || pos - c > 0.8) nedge_s = nedge_s + 1;
      hh = $rtoi((pos - c) * 10); if (hh > 9) hh = 9; hist[hh] = hist[hh] + 1;
    end
    if (last_chip >= 0 && c != last_chip + 1 && anomalies < 6 && $realtime > 200) begin
      anomalies = anomalies + 1;
      $display("ANOMALY t=%0.1f ns: chip %0d after %0d (pick %0d, bit %0d, pos-in-chip %0.2f UI) nbits %0d",
               $realtime, c, last_chip, pk, which, pos - c, nbits);
    end
    last_chip = c;
  endtask
`ifdef TRACE
  always @(posedge clk) if ($realtime > 1500 && $realtime < 1650)
    $display("TRACE t=%0.2f snap=%b prev9=%b edge=%0d k=%0d d=%0d acc=%0d pick=%0d up=%b dn=%b", $realtime, u_p.snap, u_p.prev9,
             u_p.have_edge, u_p.edge_k, u_p.d, u_p.acc, u_p.pick, u_p.move_up, u_p.move_dn);
`endif
  always @(posedge clk) begin te[4] = te[3]; te[3] = te[2]; te[2] = te[1]; te[1] = te[0]; te[0] = $realtime; end
  always @(negedge clk) if (rst_n && $realtime > 100) begin
    // outputs of the last posedge (te[0]). The picker read snap before the samplers updated it at that
    // same edge, so its snapshot covers [te[2], te[1]) and prev9 is from [te[3], te[2]).
    if (nbits == 1) deliver(te[2] + pick * (te[1] - te[2]) / 10.0, pick, 0);
    else if (nbits == 2) begin
      deliver(te[3] + 9 * (te[2] - te[3]) / 10.0, 9, 0);
      deliver(te[2] + 9 * (te[1] - te[2]) / 10.0, 9, 1);
    end
    if ($realtime > 2000) pickhist[pick] = pickhist[pick] + 1;
  end
`ifdef BURST
  // word-level receive as serdesphy_manchester_decoder: low chip, start chip, 8 valid Manchester pairs
  reg [17:0] win = 0;
  integer nw_rx = 0, wi;
  reg [7:0] rxw [0:NCHIPS/16];
  function automatic valid16(input [15:0] x);
    valid16 = (x[1]^x[0]) && (x[3]^x[2]) && (x[5]^x[4]) && (x[7]^x[6]) && (x[9]^x[8]) && (x[11]^x[10]) && (x[13]^x[12]) && (x[15]^x[14]);
  endfunction
  function automatic [7:0] dec16(input [15:0] x);
    integer q; for (q = 0; q < 8; q = q + 1) dec16[q] = x[2*q];   // 01 -> 1 (low chip of the pair is 1)
  endfunction
  task automatic push(input c);
    win = {win[16:0], c};
    if (!win[17] && win[16] && valid16(win[15:0])) begin rxw[nw_rx] = dec16(win[15:0]); nw_rx = nw_rx + 1; end
  endtask
  always @(posedge clk) if (rst_n) begin
    if (nbits >= 1) push(bit0);
    if (nbits == 2) push(bit1);
  end
`endif
  initial begin
    #20 rst_n = 1;
    #(UI * (NCHIPS - 40));
`ifdef BURST
    // find the first transmitted word the receiver produced, then compare the rest in order
    best_off = -1;
    for (k = 0; k < 40 && best_off < 0; k = k + 1)
      for (wi = 0; wi < 10; wi = wi + 1)
        if (best_off < 0 && rxw[k] === words[wi] && rxw[k+1] === words[wi+1] && rxw[k+2] === words[wi+2]) best_off = k - wi;
    err = 0; n = 0; first_err = -1;
    for (wi = 30; wi < nwords - 4 && wi + best_off < nw_rx; wi = wi + 1) begin
      n = n + 1;
      if (rxw[wi + best_off] !== words[wi]) begin err = err + 1; if (first_err < 0) first_err = wi; end
    end
    $display("POSHIST %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d (near-edge %0d of %0d)", hist[0], hist[1], hist[2], hist[3], hist[4], hist[5], hist[6], hist[7], hist[8], hist[9], nedge_s, npos);
    $display("RESULT burst ppm %0d jitter_ps %0d words_sent %0d words_received %0d words_checked %0d word_errors %0d first_error_word %0d lock_ns %0d zero_bit_cycles %0d two_bit_cycles %0d",
             `PPM, `JIT_PS, nwords, nw_rx, n, err, first_err, t_lock_ns, wraps0, wraps2);
    $finish;
`endif
    // align: find the offset (rx index - tx index) with the fewest mismatches over a middle window
    best_err = 1 << 30;
    for (off = -200; off <= 200; off = off + 1) begin
      err = 0;
      for (k = 2000; k < 2400; k = k + 1) if (k + off >= 0 && k + off < nrx && rx[k + off] !== tx[k]) err = err + 1;
      if (err < best_err) begin best_err = err; best_off = off; end
    end
    // compare every chip after acquisition (first 1000 chips skipped)
    err = 0; n = 0; first_err = -1;
    for (k = 1000; k < NCHIPS - 100 && k + best_off < nrx; k = k + 1) begin
      n = n + 1;
      if (rx[k + best_off] !== tx[k]) begin err = err + 1; if (first_err < 0) first_err = k; end
    end
    $display("POSHIST %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d (near-edge %0d of %0d)", hist[0], hist[1], hist[2], hist[3], hist[4], hist[5], hist[6], hist[7], hist[8], hist[9], nedge_s, npos);
    $display("PICKHIST %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d", pickhist[0], pickhist[1], pickhist[2], pickhist[3], pickhist[4], pickhist[5], pickhist[6], pickhist[7], pickhist[8], pickhist[9]);
    $display("RESULT ppm %0d jitter_ps %0d chips_checked %0d errors %0d first_error_chip %0d lock_ns %0d zero_bit_cycles %0d two_bit_cycles %0d",
             `PPM, `JIT_PS, n, err, first_err, t_lock_ns, wraps0, wraps2);
    $finish;
  end
endmodule
