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
 *          ignored. The threshold tests are registered flags (see f_p / f_0 / f_m).
 * Stage 4  lock: windows of 256 cycles count good (g) and other (b) edges. Lock when >= 16 edges and
 *          g >= 7b (7/8 of the edges good); unlock when < 4 edges or g < 3b (fewer than 3/4 good).
 *          data_ok (what the RX datapath takes bits on) is set by a lock and cleared only by a window
 *          with edges that fail (g < 3b): it holds through idle gaps.
 *
 * Reset: asynchronous assert (rst_n, or cdr_rst / !enable), released synchronously (rsync).
 */
`default_nettype none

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
    // bit k of a mask: (k - pick) mod 10 in the set
    function automatic [9:0] rot_mask;
        input [3:0] p;
        input [9:0] base;                        // the mask for pick = 0
        integer k;
        begin
            for (k = 0; k < 10; k = k + 1)
                rot_mask[k] = base[(k + 10 - p) % 10];
        end
    endfunction
    reg  [9:0] m_late, m_early, m_good;
    always @(*) begin
        case (pick)
            4'd0: begin m_late = rot_mask(4'd0, 10'b1111000001); m_early = rot_mask(4'd0, 10'b0000111110); m_good = rot_mask(4'd0, 10'b0011110000); end
            4'd1: begin m_late = rot_mask(4'd1, 10'b1111000001); m_early = rot_mask(4'd1, 10'b0000111110); m_good = rot_mask(4'd1, 10'b0011110000); end
            4'd2: begin m_late = rot_mask(4'd2, 10'b1111000001); m_early = rot_mask(4'd2, 10'b0000111110); m_good = rot_mask(4'd2, 10'b0011110000); end
            4'd3: begin m_late = rot_mask(4'd3, 10'b1111000001); m_early = rot_mask(4'd3, 10'b0000111110); m_good = rot_mask(4'd3, 10'b0011110000); end
            4'd4: begin m_late = rot_mask(4'd4, 10'b1111000001); m_early = rot_mask(4'd4, 10'b0000111110); m_good = rot_mask(4'd4, 10'b0011110000); end
            4'd5: begin m_late = rot_mask(4'd5, 10'b1111000001); m_early = rot_mask(4'd5, 10'b0000111110); m_good = rot_mask(4'd5, 10'b0011110000); end
            4'd6: begin m_late = rot_mask(4'd6, 10'b1111000001); m_early = rot_mask(4'd6, 10'b0000111110); m_good = rot_mask(4'd6, 10'b0011110000); end
            4'd7: begin m_late = rot_mask(4'd7, 10'b1111000001); m_early = rot_mask(4'd7, 10'b0000111110); m_good = rot_mask(4'd7, 10'b0011110000); end
            4'd8: begin m_late = rot_mask(4'd8, 10'b1111000001); m_early = rot_mask(4'd8, 10'b0000111110); m_good = rot_mask(4'd8, 10'b0011110000); end
            default: begin m_late = rot_mask(4'd9, 10'b1111000001); m_early = rot_mask(4'd9, 10'b0000111110); m_good = rot_mask(4'd9, 10'b0011110000); end
        endcase
    end
    wire       v_late  = |(eoh_q & m_late);
    wire       v_early = |(eoh_q & m_early);
    wire       good    = |(eoh_q & m_good);
    reg        vl_q, ve_q, good_q, he_q2;

    // ---------------- stage 3: accumulate, decide, move ----------------
    reg        moved;                        // a move last cycle: this cycle's vote used the old pick
    wire       vote_up = vl_q & ~moved;
    wire       vote_dn = ve_q & ~moved;
    reg        locked_once;
    wire [2:0] gsel = (cdr_gain < 3'd3) ? 3'd3 : (cdr_gain > 3'd6) ? 3'd6 : cdr_gain;
    reg  [4:0] idle_cnt;
    reg  [3:0] reacq;
    reg        fresh;                        // the first edge after an idle gap
    wire [4:0] k_mask_norm = (cdr_fast_lock && !locked_once) ? 5'b11110 :
                             (gsel == 3'd3) ? 5'b11110 : (gsel == 3'd4) ? 5'b11100 :
                             (gsel == 3'd5) ? 5'b11000 : 5'b10000;
    wire [4:0] k_mask_nx = (reacq != 4'd0) ? 5'b11111 : k_mask_norm;   // ~(K - 1) of the next cycle
    reg        acc_neg;                      // accumulator = acc_neg ? -acc_mag : acc_mag, |acc| <= 16
    reg  [4:0] acc_mag;
    // threshold flags of the current accumulator against the current K, registered:
    //   f_p = |acc| + 1 >= K,  f_0 = |acc| >= K,  f_m = |acc| - 1 >= K,  f_z = |acc| == 0
    // The next accumulator is one of |acc| + 1, |acc| - 1, |acc|, 0: the flags of all four against the
    // next cycle's K are computed here in parallel (from registers only) and the decision just selects
    // one set, so the vote -> move -> pick / bit loop is a few gates long.
    reg        f_p, f_0, f_m, f_z;
    function automatic ge;                   // x >= K, with km = ~(K - 1), K a power of two <= 16
        input [5:0] x;
        input [4:0] km;
        ge = !x[5] && (x[4:0] & km) != 5'd0;
    endfunction
    wire [5:0] a6  = {1'b0, acc_mag};
    wire       g_p2 = ge(a6 + 6'd2, k_mask_nx), g_p1 = ge(a6 + 6'd1, k_mask_nx), g_0 = ge(a6, k_mask_nx);
    wire       g_m1 = ge(a6 - 6'd1, k_mask_nx), g_m2 = ge(a6 - 6'd2, k_mask_nx);
    wire       k1_nx = k_mask_nx[0];         // K = 1 next cycle: 0 + 1 >= K
    // vote up grows a positive (or zero) accumulator and shrinks a negative one; vote down the mirror image
    wire       move_up_a = vote_up ? ((~acc_neg | f_z) & f_p) : vote_dn ? (~acc_neg & ~f_z & f_m) : (~acc_neg & f_0);
    wire       move_dn_a = vote_dn ? (( acc_neg | f_z) & f_p) : vote_up ? ( acc_neg & ~f_z & f_m) : ( acc_neg & f_0);
    wire       move_up = fresh ? vote_up : move_up_a;
    wire       move_dn = fresh ? vote_dn : move_dn_a;
    wire       clear   = move_up | move_dn | fresh;
    wire       grow    = (vote_up & (~acc_neg | f_z)) | (vote_dn & (acc_neg | f_z));
    wire       shrink  = (vote_up | vote_dn) & ~grow;
    wire [3:0] pick_up = (pick == 4'd9) ? 4'd0 : pick + 4'd1;
    wire [3:0] pick_dn = (pick == 4'd0) ? 4'd9 : pick - 4'd1;
    wire       b_stay  = snap_q[pick];        // the bit for each outcome, from the registered pick
    wire       b_up    = snap_q[pick_up];
    wire       b_dn    = snap_q[pick_dn];

    // ---------------- stage 4: lock windows of 256 cycles ----------------
    reg        he_r, good_r;
    reg  [7:0] win_cnt;
    reg  [7:0] g_cnt, b_cnt;                 // good / other edges, saturating
    reg  [4:0] win_e;                        // edges, saturating at 16
    reg  [7:0] gw, bw;                       // the ended window's counts
    reg        ew16, ew4;                    // the ended window had >= 16 / < 4 edges
    wire [7:0] g_end = (good_r && g_cnt != 8'hFF) ? g_cnt + 8'd1 : g_cnt;
    wire [7:0] b_end = (he_r && !good_r && b_cnt != 8'hFF) ? b_cnt + 8'd1 : b_cnt;
    wire [4:0] e_end = win_e[4] ? win_e : win_e + {4'd0, he_r};
    wire [10:0] bw7  = {bw, 3'b000} - {3'b000, bw};
    wire [9:0]  bw3  = {1'b0, bw, 1'b0} + {2'b00, bw};
    wire        q78  = {3'b000, gw} >= bw7;  // g >= 7b: 8g >= 7e
    wire        q34  = {2'b00, gw} <  bw3;   // g < 3b:  4g <  3e
    reg  [1:0] judge;
    reg        lock_ok, lock_bad, lock_noisy;

    wire       arst_n = rst_n & ~cdr_rst & enable;
    reg  [1:0] rsync;
    always @(posedge clk or negedge arst_n)
        if (!arst_n) rsync <= 2'b00;
        else         rsync <= {rsync[0], 1'b1};
    wire       srst_n = rsync[1];

    always @(posedge clk or negedge srst_n) begin
        if (!srst_n) begin
            prev9 <= 1'b0; snap_q <= 10'd0; eoh_q <= 10'd0; prev9_q <= 1'b0; he_q <= 1'b0;
            vl_q <= 1'b0; ve_q <= 1'b0; good_q <= 1'b0; he_q2 <= 1'b0;
            moved <= 1'b0; pick <= 4'd0; acc_neg <= 1'b0; acc_mag <= 5'd0;
            f_p <= 1'b0; f_0 <= 1'b0; f_m <= 1'b1; f_z <= 1'b1;
            idle_cnt <= 5'd0; reacq <= 4'd0; fresh <= 1'b0;
            he_r <= 1'b0; good_r <= 1'b0; win_cnt <= 8'd0; g_cnt <= 8'd0; b_cnt <= 8'd0; win_e <= 5'd0;
            gw <= 8'd0; bw <= 8'd0; ew16 <= 1'b0; ew4 <= 1'b1;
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
            vl_q   <= v_late;
            ve_q   <= v_early;
            good_q <= good;
            he_q2  <= he_q;

            // stage 3
            vote_late  <= vote_up;
            vote_early <= vote_dn;
            fresh      <= he_q && !he_q2 && (idle_cnt >= 5'd15);   // he_q is next cycle's he_q2
            if (he_q2) begin
                idle_cnt <= 5'd0;
                if (idle_cnt >= 5'd16)  reacq <= 4'd8;
                else if (reacq != 4'd0) reacq <= reacq - 4'd1;
            end else if (idle_cnt != 5'd31) begin
                idle_cnt <= idle_cnt + 5'd1;
            end

            if (clear) begin
                acc_neg <= 1'b0; acc_mag <= 5'd0;
                f_p <= k1_nx; f_0 <= 1'b0; f_m <= 1'b0; f_z <= 1'b1;
            end else if (grow) begin
                acc_neg <= vote_dn; acc_mag <= acc_mag + 5'd1;
                f_p <= g_p2; f_0 <= g_p1; f_m <= g_0; f_z <= 1'b0;
            end else if (shrink) begin
                acc_mag <= acc_mag - 5'd1;
                f_p <= g_0; f_0 <= g_m1; f_m <= g_m2; f_z <= (acc_mag == 5'd1);
            end else begin
                f_p <= g_p1; f_0 <= g_0; f_m <= g_m1;
            end

            nbits <= 2'd1;
            bit0  <= b_stay;
            moved <= move_up | move_dn;
            if (move_up) begin
                step_toggle <= ~step_toggle;
                pick <= pick_up;
                if (pick == 4'd9) nbits <= 2'd0;
                else              bit0  <= b_up;
            end else if (move_dn) begin
                step_toggle <= ~step_toggle;
                pick <= pick_dn;
                if (pick == 4'd0) begin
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
            if (win_cnt == 8'd255) begin
                win_cnt <= 8'd0;
                g_cnt <= 8'd0; b_cnt <= 8'd0; win_e <= 5'd0;
                gw <= g_end; bw <= b_end; ew16 <= e_end[4]; ew4 <= (e_end < 5'd4);
                judge[0] <= 1'b1;
            end else begin
                win_cnt <= win_cnt + 8'd1;
                g_cnt <= g_end; b_cnt <= b_end; win_e <= e_end;
            end
            if (judge[0]) begin
                lock_ok    <= ew16 && q78;
                lock_bad   <= ew4 || q34;
                lock_noisy <= !ew4 && q34;
            end
            if (judge[1]) begin
                if (lock_bad)     cdr_lock <= 1'b0;
                else if (lock_ok) begin cdr_lock <= 1'b1; locked_once <= 1'b1; end
                if (lock_noisy)   data_ok <= 1'b0;
                else if (lock_ok) data_ok <= 1'b1;
            end
        end
    end
endmodule

`default_nettype wire
