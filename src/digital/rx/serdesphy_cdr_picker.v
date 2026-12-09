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

    // Pipelined for 240 MHz at the slow corner: stage 1 finds the edge in the incoming snapshot and
    // registers it with the snapshot; stage 2 votes, moves the pick and delivers bits from that registered
    // snapshot; each lock window is judged the cycle after it closes. The same decisions as one stage,
    // one period later.

    // ---- stage 1: edge position (first transition in the snapshot)
    reg        prev9;            // phase 9 of the previous snapshot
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
    reg  [9:0] snap_q;           // stage 2: the snapshot, its edge, and phase 9 of the one before it
    reg        he_q;
    reg  [3:0] ek_q;
    reg        prev9_q;

    // ---- stage 2: phase error in half-phase units, (2k + 9 - 2p) mod 20 mapped to -10..9. With
    // m = (k - p) mod 10 it is 9, -9, -7, -5, -3, -1, 1, 3, 5, 7 for m = 0..9: late (> 0) for m = 0, 6..9,
    // early for m = 1..5, within +-3 half-phases ("good") for m = 4..7. Registered (stage 3 uses it).
    wire [4:0] kd = {1'b0, ek_q} - {1'b0, pick};
    wire [3:0] m  = kd[4] ? kd[3:0] + 4'd10 : kd[3:0];
    wire       v_late  = he_q && (m == 4'd0 || m >= 4'd6);
    wire       v_early = he_q && (m >= 4'd1 && m <= 4'd5);
    wire       good    = he_q && (m >= 4'd4 && m <= 4'd7);
    reg        vl_q, ve_q, good_q, he_q2;
    reg  [9:0] snap_q2;
    reg        prev9_q2;

    // ---- stage 3: vote accumulator, pick, bits. A vote was measured against the pick of the period
    // before; right after a move that pick is stale, so the vote that follows a move is dropped.
    reg        moved;
    wire       vote_up = vl_q & ~moved;
    wire       vote_dn = ve_q & ~moved;
    reg        locked_once;
    wire [2:0] g = (cdr_gain < 3'd3) ? 3'd3 : (cdr_gain > 3'd6) ? 3'd6 : cdr_gain;
    reg  [4:0] idle_cnt;     // periods since the last edge (saturating)
    reg  [3:0] reacq;        // edges left in re-acquire mode
    wire signed [7:0] k_norm = (cdr_fast_lock && !locked_once) ? 8'sd2 : ($signed(8'sd2) <<< (g - 3'd3));
    reg  signed [7:0] k_th;  // the move threshold, registered (it follows reacq / lock a period late)
    reg  signed [7:0] acc;
    // acc + vote >= k_th / <= -k_th, as comparisons of acc alone
    wire       ge_km1 = acc >= k_th - 8'sd1, ge_k = acc >= k_th, ge_kp1 = acc >= k_th + 8'sd1;
    wire       le_km1 = acc <= -k_th + 8'sd1, le_k = acc <= -k_th, le_kp1 = acc <= -k_th - 8'sd1;
    wire       move_up = vote_up ? ge_km1 : vote_dn ? ge_kp1 : ge_k;
    wire       move_dn = vote_dn ? le_km1 : vote_up ? le_kp1 : le_k;
    wire signed [7:0] acc_next = acc + (vote_up ? 8'sd1 : vote_dn ? -8'sd1 : 8'sd0);
    wire [3:0] pick_up = (pick == 4'd9) ? 4'd0 : pick + 4'd1;
    wire [3:0] pick_dn = (pick == 4'd0) ? 4'd9 : pick - 4'd1;

    // ---- stage 4: lock windows of 256 periods (counts of the registered edge / good flags); a closed
    // window is judged over the next two periods (products, then comparisons)
    reg        he_r, good_r;
    reg  [7:0] win_cnt;
    reg  [7:0] win_edges, win_good;   // saturating
    wire [7:0] edges_end = (win_edges == 8'hFF) ? 8'hFF : win_edges + {7'd0, he_r};
    wire [7:0] good_end  = (win_good  == 8'hFF) ? 8'hFF : win_good  + {7'd0, good_r};
    reg  [1:0] judge;
    reg  [7:0] fin_edges, fin_good;
    reg  [9:0] e3;           // 3 x edges (<= 765)
    reg  [10:0] e7;          // 7 x edges (<= 1785)
    reg        few;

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
            snap_q <= 10'd0;
            he_q <= 1'b0;
            ek_q <= 4'd0;
            prev9_q <= 1'b0;
            vl_q <= 1'b0;
            ve_q <= 1'b0;
            good_q <= 1'b0;
            he_q2 <= 1'b0;
            snap_q2 <= 10'd0;
            prev9_q2 <= 1'b0;
            moved <= 1'b0;
            pick <= 4'd0;
            acc <= 8'sd0;
            k_th <= 8'sd2;
            idle_cnt <= 5'd0;
            reacq <= 4'd0;
            he_r <= 1'b0;
            good_r <= 1'b0;
            win_cnt <= 8'd0;
            win_edges <= 8'd0;
            win_good <= 8'd0;
            judge <= 2'b00;
            fin_edges <= 8'd0;
            fin_good <= 8'd0;
            e3 <= 10'd0;
            e7 <= 11'd0;
            few <= 1'b0;
            cdr_lock <= 1'b0;
            locked_once <= 1'b0;
            step_toggle <= 1'b0;
            nbits <= 2'd0;
            bit0 <= 1'b0;
            bit1 <= 1'b0;
            vote_early <= 1'b0;
            vote_late <= 1'b0;
        end else begin
            // stage 1
            prev9   <= snap[9];
            snap_q  <= snap;
            he_q    <= have_edge;
            ek_q    <= edge_k;
            prev9_q <= prev9;

            // stage 2
            vl_q     <= v_late;
            ve_q     <= v_early;
            good_q   <= good;
            he_q2    <= he_q;
            snap_q2  <= snap_q;
            prev9_q2 <= prev9_q;

            // stage 3
            vote_late  <= vote_up;
            vote_early <= vote_dn;
            he_r       <= he_q2;
            good_r     <= good_q;
            k_th       <= (reacq != 4'd0) ? 8'sd1 : k_norm;

            // gap detection / re-acquire
            if (he_q2) begin
                idle_cnt <= 5'd0;
                if (idle_cnt >= 5'd16)  reacq <= 4'd8;
                else if (reacq != 4'd0) reacq <= reacq - 4'd1;
            end else if (idle_cnt != 5'd31) begin
                idle_cnt <= idle_cnt + 5'd1;
            end

            // bits: one from the current pick unless the pick wraps (below)
            nbits <= 2'd1;
            bit0  <= snap_q2[pick];
            moved <= move_up | move_dn;

            if (move_up) begin
                acc <= 8'sd0;
                step_toggle <= ~step_toggle;
                pick <= pick_up;
                if (pick == 4'd9)
                    nbits <= 2'd0;              // next sample repeats a chip: no bit this period
                else
                    bit0  <= snap_q2[pick_up];
            end else if (move_dn) begin
                acc <= 8'sd0;
                step_toggle <= ~step_toggle;
                pick <= pick_dn;
                if (pick == 4'd0) begin
                    // the sample point jumps from last period's phase 0 to this period's phase 9:
                    // last period's phase-9 chip would be skipped, deliver it first
                    nbits <= 2'd2;
                    bit0  <= prev9_q2;
                    bit1  <= snap_q2[9];
                end else begin
                    bit0  <= snap_q2[pick_dn];
                end
            end else begin
                acc <= acc_next;
            end

            // stage 4: lock windows
            judge <= {judge[0], 1'b0};
            if (win_cnt == 8'd255) begin
                win_cnt   <= 8'd0;
                win_edges <= 8'd0;
                win_good  <= 8'd0;
                fin_edges <= edges_end;
                fin_good  <= good_end;
                judge[0]  <= 1'b1;
            end else begin
                win_cnt   <= win_cnt + 8'd1;
                win_edges <= edges_end;
                win_good  <= good_end;
            end
            if (judge[0]) begin
                e3  <= {2'b00, fin_edges} + {1'b0, fin_edges, 1'b0};
                e7  <= {1'b0, fin_edges, 2'b00} + {2'b00, fin_edges, 1'b0} + {3'b000, fin_edges};
                few <= fin_edges < 8'd4;
            end
            if (judge[1]) begin
                if (few || ({fin_good, 2'b00}) < e3) begin
                    cdr_lock <= 1'b0;               // no data, or poor phase
                end else if (fin_edges >= 8'd16 && {fin_good, 3'b000} >= e7) begin
                    cdr_lock    <= 1'b1;
                    locked_once <= 1'b1;
                end
            end
        end
    end

endmodule
