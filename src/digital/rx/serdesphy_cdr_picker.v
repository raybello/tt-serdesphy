/*
 * SerDes PHY CDR phase picker (240 MHz RX domain).
 *
 * Input: snap[9:0], the ten phase samplers' outputs retimed into phase 0 (sample k taken k*T/10 after
 * phase 0). Output: 1 bit per cycle from the picked phase (0 or 2 when the pick wraps between 9 and 0,
 * which absorbs the frequency offset), the lock flag and debug signals.
 *
 * Stage 1  edge position: the first transition in the snapshot (t[0] = snap[0] ^ previous snap[9]), kept
 *          one-hot (eoh_q).
 * Stage 2  vote: with m = (edge - pick) mod 10, m = 0 or 6..9 votes late (move the pick up), m = 1..5
 *          votes early (move down), m = 4..7 counts as a good edge. Done as an AND-OR of eoh_q with three
 *          10-bit masks decoded from pick (no subtract / modulo / compare in the path).
 * Stage 3  sign + magnitude accumulator of the votes; |acc| reaching K moves the pick one step (and selects
 *          the delivered bit(s) for that outcome) and clears it. K = 2 << (CDR_GAIN - 3) clamped to 2..16
 *          (2 in fast lock until the first lock), 1 for the 8 edges after an idle gap of >= 16 cycles; the
 *          first edge after such a gap discards the accumulator (its votes predate the gap's phase drift)
 *          and steps in its own direction. The vote of the cycle after a move (made with the old pick) is
 *          ignored. The decision reads registered outcome flags (see up_u .. gr_d).
 * Stage 4  lock: windows of 256 cycles count all edges (e) and edges outside the good band (b). Lock when
 *          >= 16 edges and e >= 8b (7/8 good); unlock when < 4 edges or e < 4b (fewer than 3/4 good).
 *          data_ok (what the RX datapath takes bits on) is set by a lock and cleared only by a window
 *          with edges that fail (g < 3b): it holds through idle gaps.
 *
 * Reset: asynchronous assert (rst_n, or cdr_rst / !enable), released synchronously (rsync).
 */
`default_nettype none
`timescale 1ns / 1ps

module serdesphy_cdr_picker (
    input  wire       clk,
    input  wire       rst_n,
    input  wire       cdr_rst,
    input  wire       enable,
    input  wire [2:0] cdr_gain,
    input  wire       cdr_fast_lock,
    input  wire [9:0] snap,

    output reg  [1:0] nbits,
    output reg        bit0,
    output reg        bit1,
    output reg        cdr_lock,
    output reg        step_toggle,
    output reg  [3:0] pick,
    output reg        vote_early,
    output reg        vote_late,
    output reg        data_ok       // tracking: set by a lock, cleared only by a window of bad edges
);
    // ---------------- stage 1: first transition, one-hot ----------------
    reg        prev9;
    wire [9:0] t   = {snap[9:1] ^ snap[8:0], snap[0] ^ prev9};
    wire [9:0] eoh = t & (~t + 10'd1);          // lowest set bit
    reg  [9:0] snap_q, eoh_q;
    reg        prev9_q, he_q;

    // ---------------- stage 2: vote ----------------
    // pick is also kept one-hot (pick_oh): with m = (edge - pick) mod 10, a vote is an OR over the
    // (edge, pick) pairs whose distance is in the set: an AND-OR of eoh_q and pick_oh, no arithmetic.
    reg  [9:0] pick_oh;
    function automatic dist_or;                  // OR of eoh[k] & poh[p] over (k - p) mod 10 in set
        input [9:0] e, poh, set;
        integer k, p;
        begin
            dist_or = 1'b0;
            for (k = 0; k < 10; k = k + 1)
                for (p = 0; p < 10; p = p + 1)
                    if (set[(k + 10 - p) % 10]) dist_or = dist_or | (e[k] & poh[p]);
        end
    endfunction
    wire       v_late  = dist_or(eoh_q, pick_oh, 10'b1111000001);    // m = 0, 6..9
    wire       v_early = dist_or(eoh_q, pick_oh, 10'b0000111110);    // m = 1..5
    wire       good    = dist_or(eoh_q, pick_oh, 10'b0011110000);    // m = 4..7
    reg        vu_q, vd_q, good_q, he_q2;     // votes, already masked after a move (see stage 3)

    // ---------------- stage 3: accumulate, decide, move ----------------
    // the vote of the cycle after a move was made with the old pick: it is dropped when registered
    wire       vote_up = vu_q;
    wire       vote_dn = vd_q;
    reg        locked_once;
    wire [2:0] gsel = (cdr_gain < 3'd3) ? 3'd3 : (cdr_gain > 3'd6) ? 3'd6 : cdr_gain;
    reg  [4:0] idle_cnt;
    reg  [3:0] reacq;
    reg        fresh;                        // the first edge after an idle gap
    // K selection, registered: k_norm_q (from CDR_GAIN / CDR_FAST_LOCK, 24 MHz CSR levels, and the
    // next-cycle locked_once) and reacq_nz (= reacq != 0) are flops, so the threshold path starts at them
    reg        locked_once_nx;
    reg  [3:0] reacq_nx;
    reg  [4:0] k_norm_q;                     // K one-hot (bit i: K = 2^i)
    reg        reacq_nz;
    wire [4:0] k_oh_norm = (cdr_fast_lock && !locked_once_nx) ? 5'b00010 :
                           (gsel == 3'd3) ? 5'b00010 : (gsel == 3'd4) ? 5'b00100 :
                           (gsel == 3'd5) ? 5'b01000 : 5'b10000;
    wire [4:0] k_oh_nx = reacq_nz ? 5'b00001 : k_norm_q;     // K of the next cycle, one-hot
    reg        acc_neg;                      // accumulator sign
    reg  [15:0] acc_th;                      // magnitude, thermometer: acc_th[j] = |acc| > j (|acc| <= 16)
    // The move decision is made from registered outcome flags. For the current accumulator (sign n,
    // magnitude m) and the current K:
    //   up_u / up_d / up_0  : a vote up / down / none moves the pick up      ((~n|z) & m+1>=K, ~n & ~z & m-1>=K, ~n & m>=K)
    //   dn_d / dn_u / dn_0  : a vote down / up / none moves the pick down    (the mirror image)
    //   gr_u / gr_d         : a vote up / down grows the magnitude           (~n | z, n | z)
    // The next accumulator is one of 0 (after a move), m+1 with either sign, m-1, m: the flags of each of
    // them against the next cycle's K are computed in parallel from registers and the decision selects one
    // set. A fresh edge (the first after an idle gap) behaves as accumulator 0 with K = 1: it moves the pick
    // one step in its own vote's direction and the stale votes are dropped.
    reg        up_u, up_d, up_0, dn_d, dn_u, dn_0, gr_u, gr_d;
    function automatic [7:0] outcomes;       // {up_u, up_d, up_0, dn_d, dn_u, dn_0, gr_u, gr_d}
        input n, z, fp, f0, fm;
        outcomes = {(~n | z) & fp, ~n & ~z & fm, ~n & f0, (n | z) & fp, n & ~z & fm, n & f0, ~n | z, n | z};
    endfunction
    function automatic gek;                  // |acc| + d >= K: one thermometer bit per K, K one-hot
        input [15:0] th;
        input [4:0]  koh;
        input integer d;
        integer i, thr;
        begin
            gek = 1'b0;
            for (i = 0; i < 5; i = i + 1) begin
                thr = (1 << i) - d;              // |acc| >= thr
                if (koh[i] && (thr <= 0 || (thr <= 16 && th[thr - 1]))) gek = 1'b1;
            end
        end
    endfunction
    wire       g_p2 = gek(acc_th, k_oh_nx, 2), g_p1 = gek(acc_th, k_oh_nx, 1), g_0 = gek(acc_th, k_oh_nx, 0);
    wire       g_m1 = gek(acc_th, k_oh_nx, -1), g_m2 = gek(acc_th, k_oh_nx, -2);
    wire       mag_z  = ~acc_th[0];
    wire       mag_1  = acc_th[0] & ~acc_th[1];
    wire       k1_nx = k_oh_nx[0];           // K = 1 next cycle
    wire [7:0] o_clear  = outcomes(1'b0, 1'b1, k1_nx, 1'b0, 1'b0);
    wire [7:0] o_grow_u = outcomes(1'b0, 1'b0, g_p2, g_p1, g_0);
    wire [7:0] o_grow_d = outcomes(1'b1, 1'b0, g_p2, g_p1, g_0);
    wire [7:0] o_shrink = outcomes(acc_neg, mag_1, g_0, g_m1, g_m2);
    wire [7:0] o_stay   = outcomes(acc_neg, mag_z, g_p1, g_0, g_m1);
    wire [7:0] o_fresh  = 8'b10010011;       // accumulator 0, K = 1
    wire       fresh_nx = he_q && !he_q2 && (idle_cnt >= 5'd15);   // he_q is next cycle's he_q2

    wire       move_up = vote_up ? up_u : vote_dn ? up_d : up_0;
    wire       move_dn = vote_dn ? dn_d : vote_up ? dn_u : dn_0;
    wire       clear   = move_up | move_dn | fresh;
    // next state without a move (from registers and the vote only); the late 'clear' selects last
    wire [7:0] o_vote  = vote_up ? (gr_u ? o_grow_u : o_shrink) : vote_dn ? (gr_d ? o_grow_d : o_shrink) : o_stay;
    wire [15:0] th_inc = {acc_th[14:0], 1'b1};
    wire [15:0] th_dec = {1'b0, acc_th[15:1]};
    wire [15:0] m_vote = vote_up ? (gr_u ? th_inc : th_dec) : vote_dn ? (gr_d ? th_inc : th_dec) : acc_th;
    wire       n_vote  = (vote_up & gr_u) ? 1'b0 : (vote_dn & gr_d) ? 1'b1 : acc_neg;
    wire [7:0] o_nomv  = fresh_nx ? o_fresh : o_vote;
    wire [7:0] o_mv    = fresh_nx ? o_fresh : o_clear;
    wire [3:0] pick_up = (pick == 4'd9) ? 4'd0 : pick + 4'd1;
    wire [3:0] pick_dn = (pick == 4'd0) ? 4'd9 : pick - 4'd1;
    wire [9:0] oh_up   = {pick_oh[8:0], pick_oh[9]};     // pick + 1 (mod 10)
    wire [9:0] oh_dn   = {pick_oh[0], pick_oh[9:1]};     // pick - 1 (mod 10)
    wire       b_stay  = |(snap_q & pick_oh);            // the bit for each outcome, from the registered pick
    wire       b_up    = |(snap_q & oh_up);
    wire       b_dn    = |(snap_q & oh_dn);

    // ---------------- stage 4: lock windows of 256 cycles ----------------
    // e = all edges, b = edges outside the good band (9 bits: at most one edge per cycle, no saturation).
    // With g = e - b:  8g >= 7e <=> e >= 8b,  4g < 3e <=> e < 4b: shifts, no adders in the compare.
    reg        he_r, good_r;
    reg  [7:0] win_cnt;
    reg        win_last;                     // win_cnt == 255 (registered: it fans out to the counters)
    reg  [8:0] e_cnt, b_cnt;
    reg  [8:0] ew, bw;                       // the ended window's counts
    wire [8:0] e_end = e_cnt + {8'd0, he_r};
    wire [8:0] b_end = b_cnt + {8'd0, he_r & ~good_r};
    wire       q78   = {3'b000, ew} >= {bw, 3'b000};   // g >= 7b
    wire       q34   = {2'b00, ew}  <  {bw, 2'b00};    // g <  3b
    reg  [1:0] judge;
    reg        lock_ok, lock_bad, lock_noisy;

    always @(*) begin
        reacq_nx = reacq;
        if (he_q2) begin
            if (idle_cnt >= 5'd16)  reacq_nx = 4'd8;
            else if (reacq != 4'd0) reacq_nx = reacq - 4'd1;
        end
        locked_once_nx = locked_once | (judge[1] & ~lock_bad & lock_ok);
    end

    wire       arst_n = rst_n & ~cdr_rst & enable;
    reg  [1:0] rsync;
    always @(posedge clk or negedge arst_n)
        if (!arst_n) rsync <= 2'b00;
        else         rsync <= {rsync[0], 1'b1};
    wire       srst_n = rsync[1];

    always @(posedge clk or negedge srst_n) begin
        if (!srst_n) begin
            prev9 <= 1'b0; snap_q <= 10'd0; eoh_q <= 10'd0; prev9_q <= 1'b0; he_q <= 1'b0;
            vu_q <= 1'b0; vd_q <= 1'b0; good_q <= 1'b0; he_q2 <= 1'b0;
            pick <= 4'd0; pick_oh <= 10'd1; acc_neg <= 1'b0; acc_th <= 16'd0;
            {up_u, up_d, up_0, dn_d, dn_u, dn_0, gr_u, gr_d} <= 8'b00000011;   // accumulator 0, K = 2
            idle_cnt <= 5'd0; reacq <= 4'd0; reacq_nz <= 1'b0; k_norm_q <= 5'b00010; fresh <= 1'b0;
            he_r <= 1'b0; good_r <= 1'b0; win_cnt <= 8'd0; win_last <= 1'b0; e_cnt <= 9'd0; b_cnt <= 9'd0;
            ew <= 9'd0; bw <= 9'd0;
            judge <= 2'b00; lock_ok <= 1'b0; lock_bad <= 1'b0; lock_noisy <= 1'b0; data_ok <= 1'b0;
            cdr_lock <= 1'b0; locked_once <= 1'b0; step_toggle <= 1'b0;
            nbits <= 2'd0; bit0 <= 1'b0; bit1 <= 1'b0; vote_early <= 1'b0; vote_late <= 1'b0;
        end else begin
            // stage 1
            prev9   <= snap[9];
            snap_q  <= snap;
            eoh_q   <= eoh;
            prev9_q <= prev9;
            he_q    <= |t;

            // stage 2
            vu_q   <= v_late  & ~(move_up | move_dn);
            vd_q   <= v_early & ~(move_up | move_dn);
            good_q <= good;
            he_q2  <= he_q;

            // stage 3
            vote_late  <= vote_up;
            vote_early <= vote_dn;
            fresh      <= fresh_nx;
            if (he_q2)                   idle_cnt <= 5'd0;
            else if (idle_cnt != 5'd31)  idle_cnt <= idle_cnt + 5'd1;
            reacq    <= reacq_nx;
            reacq_nz <= (reacq_nx != 4'd0);
            k_norm_q <= k_oh_norm;

            acc_th  <= clear ? 16'd0 : m_vote;
            acc_neg <= clear ? 1'b0 : n_vote;
            {up_u, up_d, up_0, dn_d, dn_u, dn_0, gr_u, gr_d} <= clear ? o_mv : o_nomv;

            nbits <= 2'd1;
            bit0  <= b_stay;
            if (move_up) begin
                step_toggle <= ~step_toggle;
                pick    <= pick_up;
                pick_oh <= oh_up;
                if (pick_oh[9]) nbits <= 2'd0;
                else            bit0  <= b_up;
            end else if (move_dn) begin
                step_toggle <= ~step_toggle;
                pick    <= pick_dn;
                pick_oh <= oh_dn;
                if (pick_oh[0]) begin
                    nbits <= 2'd2;
                    bit0  <= prev9_q;
                    bit1  <= snap_q[9];
                end else begin
                    bit0  <= b_dn;
                end
            end

            // stage 4
            he_r   <= he_q2;
            good_r <= good_q;
            judge  <= {judge[0], 1'b0};
            win_cnt  <= win_cnt + 8'd1;
            win_last <= (win_cnt == 8'd254);
            if (win_last) begin
                e_cnt <= 9'd0; b_cnt <= 9'd0;
                ew <= e_end; bw <= b_end;
                judge[0] <= 1'b1;
            end else begin
                e_cnt <= e_end; b_cnt <= b_end;
            end
            if (judge[0]) begin
                lock_ok    <= (ew >= 9'd16) && q78;          // >= 16 edges, 7/8 good
                lock_bad   <= (ew <  9'd4)  || q34;          // < 4 edges, or fewer than 3/4 good
                lock_noisy <= (ew >= 9'd4)  && q34;          // edges present but badly placed
            end
            locked_once <= locked_once_nx;
            if (judge[1]) begin
                if (lock_bad)     cdr_lock <= 1'b0;
                else if (lock_ok) cdr_lock <= 1'b1;
                if (lock_noisy)   data_ok <= 1'b0;
                else if (lock_ok) data_ok <= 1'b1;
            end
        end
    end
endmodule

`default_nettype wire
