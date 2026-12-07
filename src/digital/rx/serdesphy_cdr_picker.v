/*
 * SerDes PHY CDR phase picker (synthesizable; docs/implementation/cdr/README.md)
 *
 * Input: snap[9:0], ten samples of the received data taken by the PLL's ten phases during the
 * previous clk period (snap[0] at phase 0 ... snap[9] at phase 9, 0.1 UI apart), retimed into clk.
 *
 *  1. Edge detector: an edge at position k (k = 0..9) means snap[k] differs from the sample before it
 *     (snap[k-1], or last period's snap[9] for k = 0). The ideal sampling phase is half a UI after the
 *     edge, k + 4.5: the picker steers its pick p toward k + 4 / k + 5.
 *  2. Vote: err = (2k + 9 - 2p) mod 20 mapped to -10..9 (half-phase units); err > 0 votes late (move p
 *     later), err < 0 early. One vote per period with an edge.
 *  3. Votes accumulate; when the net count reaches +K (or -K) p moves one step later (earlier) and the
 *     count restarts. K = 2 << (cdr_gain - 3), cdr_gain clamped to 3..6 (K = 2, 4, 8, 16); K = 2 while
 *     cdr_fast_lock and not yet locked. Tracking therefore scales with the number of edges, not with
 *     time: sparse (bursty) traffic still tracks, and with no data the count and p simply hold.
 *     Re-acquire: after >= 16 periods without an edge (an idle gap, during which the clocks kept
 *     drifting) the next 8 edges use K = 1, so the phase catches up within the first bits of a word.
 *  4. Bits: the received bit is snap[p]. When p wraps 9 -> 0 the next sample would repeat a chip, so
 *     that period delivers no bit (nbits = 0); when p wraps 0 -> 9 a chip would be skipped, so that
 *     period delivers two (last period's snap[9], then this period's: nbits = 2, bit0 first).
 *  5. Lock, judged per window of 256 periods by phase quality: an edge is good when it lands within
 *     +-1.5 phases of where the current pick expects it (|err| <= 3 half-phases). Lock when the window
 *     held >= 16 edges (data present: an idle line never reads as locked) and >= 7/8 of them were good;
 *     unlock when < 3/4 were good or the window held < 4 edges. Steady moves while tracking a frequency
 *     offset do not affect lock.
 */

`default_nettype none

module serdesphy_cdr_picker (
    input  wire       clk,            // CLK_240M (PLL phase 0, or the RX-side PLL in offset tests)
    input  wire       rst_n,
    input  wire       cdr_rst,        // CSR CDR_RST (active high)
    input  wire       enable,
    input  wire [2:0] cdr_gain,       // update interval select
    input  wire       cdr_fast_lock,
    input  wire [9:0] snap,           // samples of the previous period, phase order

    output reg  [1:0] nbits,          // bits delivered this period (0, 1 or 2)
    output reg        bit0,           // first (or only) bit
    output reg        bit1,           // second bit when nbits == 2
    output reg        cdr_lock,
    output reg        step_toggle,    // toggles on every phase move (CDR_STEP debug pin)
    output reg  [3:0] pick,           // current phase (0..9)
    output reg        vote_early,     // debug: this period voted early
    output reg        vote_late       // debug: this period voted late
);

    // ---- edge position (first transition in the snapshot)
    reg        prev9;
    reg        have_edge;
    reg  [3:0] edge_k;
    integer    i;
    always @(*) begin
        have_edge = 1'b0;
        edge_k    = 4'd0;
        for (i = 9; i >= 1; i = i - 1)
            if (snap[i] != snap[i - 1]) begin
                have_edge = 1'b1;
                edge_k    = i[3:0];
            end
        if (snap[0] != prev9) begin
            have_edge = 1'b1;
            edge_k    = 4'd0;
        end
    end

    // ---- phase error in half-phase units: (2k + 9 - 2p) mod 20 -> -10..9
    reg  [5:0]        d_raw;
    reg  signed [5:0] d;
    always @(*) begin
        d_raw = ({2'b00, edge_k} << 1) + 6'd9 + 6'd20 - ({2'b00, pick} << 1);
        if (d_raw >= 6'd20) d_raw = d_raw - 6'd20;
        d = (d_raw >= 6'd10) ? $signed(d_raw) - 6'sd20 : $signed(d_raw);
    end
    wire               v_late  = have_edge && (d > 0);
    wire               v_early = have_edge && (d < 0);
    wire signed [7:0]  vote    = v_late ? 8'sd1 : v_early ? -8'sd1 : 8'sd0;

    // ---- vote accumulator
    reg        locked_once;
    wire [2:0] g = (cdr_gain < 3'd3) ? 3'd3 : (cdr_gain > 3'd6) ? 3'd6 : cdr_gain;
    reg  [4:0] idle_cnt;     // periods since the last edge (saturating)
    reg  [3:0] reacq;        // edges left in re-acquire mode
    wire signed [7:0] k_norm = (cdr_fast_lock && !locked_once) ? 8'sd2 : ($signed(8'sd2) <<< (g - 3'd3));
    wire signed [7:0] k_th   = (reacq != 4'd0) ? 8'sd1 : k_norm;
    reg  signed [7:0] acc;
    wire signed [7:0] acc_next = acc + vote;
    wire              move_up  = (acc_next >= k_th);
    wire              move_dn  = (acc_next <= -k_th);

    // ---- lock windows of 256 periods
    reg  [7:0] win_cnt;
    reg  [7:0] win_edges, win_good;   // saturating
    wire       good = have_edge && (d >= -6'sd3) && (d <= 6'sd3);
    wire [7:0] edges_end = (win_edges == 8'hFF) ? 8'hFF : win_edges + {7'd0, have_edge};
    wire [7:0] good_end  = (win_good  == 8'hFF) ? 8'hFF : win_good  + {7'd0, good};

    // Reset: CDR_RST, disable and the chip reset clear everything at once, without needing the clock (it
    // stops when PLL_RST is asserted together with CDR_RST); release is synchronised to clk.
    wire       arst_n = rst_n & ~cdr_rst & enable;
    reg  [1:0] rsync;
    always @(posedge clk or negedge arst_n)
        if (!arst_n) rsync <= 2'b00;
        else         rsync <= {rsync[0], 1'b1};
    wire       srst_n = rsync[1];

    always @(posedge clk or negedge srst_n) begin
        if (!srst_n) begin
            prev9 <= 1'b0;
            pick <= 4'd0;
            acc <= 8'sd0;
            idle_cnt <= 5'd0;
            reacq <= 4'd0;
            win_cnt <= 8'd0;
            win_edges <= 8'd0;
            win_good <= 8'd0;
            cdr_lock <= 1'b0;
            locked_once <= 1'b0;
            step_toggle <= 1'b0;
            nbits <= 2'd0;
            bit0 <= 1'b0;
            bit1 <= 1'b0;
            vote_early <= 1'b0;
            vote_late <= 1'b0;
        end else begin
            prev9      <= snap[9];
            vote_late  <= v_late;
            vote_early <= v_early;

            // gap detection / re-acquire
            if (have_edge) begin
                idle_cnt <= 5'd0;
                if (idle_cnt >= 5'd16)  reacq <= 4'd8;
                else if (reacq != 4'd0) reacq <= reacq - 4'd1;
            end else if (idle_cnt != 5'd31) begin
                idle_cnt <= idle_cnt + 5'd1;
            end

            // bits: one from the current pick unless the pick wraps (below)
            nbits <= 2'd1;
            bit0  <= snap[pick];

            if (move_up) begin
                acc <= 8'sd0;
                step_toggle <= ~step_toggle;
                if (pick == 4'd9) begin
                    pick  <= 4'd0;
                    nbits <= 2'd0;              // next sample repeats a chip: no bit this period
                end else begin
                    pick  <= pick + 4'd1;
                    bit0  <= snap[pick + 4'd1];
                end
            end else if (move_dn) begin
                acc <= 8'sd0;
                step_toggle <= ~step_toggle;
                if (pick == 4'd0) begin
                    // the sample point jumps from last period's phase 0 to this period's phase 9:
                    // last period's phase-9 chip would be skipped, deliver it first
                    pick  <= 4'd9;
                    nbits <= 2'd2;
                    bit0  <= prev9;
                    bit1  <= snap[9];
                end else begin
                    pick  <= pick - 4'd1;
                    bit0  <= snap[pick - 4'd1];
                end
            end else begin
                acc <= acc_next;
            end

            // lock windows
            if (win_cnt == 8'd255) begin
                win_cnt   <= 8'd0;
                win_edges <= 8'd0;
                win_good  <= 8'd0;
                if (edges_end < 8'd4 || ({2'b00, good_end} << 2) < ({2'b00, edges_end} * 10'd3)) begin
                    cdr_lock <= 1'b0;               // no data, or poor phase
                end else if (edges_end >= 8'd16 && ({2'b00, good_end} << 3) >= ({2'b00, edges_end} * 10'd7)) begin
                    cdr_lock    <= 1'b1;
                    locked_once <= 1'b1;
                end
            end else begin
                win_cnt   <= win_cnt + 8'd1;
                win_edges <= edges_end;
                win_good  <= good_end;
            end
        end
    end

endmodule
