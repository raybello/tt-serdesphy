`define CDR_FAST_BITS
/*
 * STUDY COPY (analog/build/dsyn_study): serdesphy_cdr_picker, area / timing reduced.
 * Same ports and the same decisions as src/digital/rx/serdesphy_cdr_picker.v (see that file for the
 * algorithm). Changes:
 *  1. vote accumulator as sign + magnitude (5 bits) and the move threshold K (1, 2, 4, 8, 16) as a
 *     registered 5-bit mask: "|acc + vote| >= K" is an AND-OR of the magnitude with the mask instead of
 *     three 8-bit signed comparisons against k_th - 1 / k_th / k_th + 1 (the ss critical path, -3.9 ns).
 *  2. lock window judged from two running scores instead of edge / good counts plus 3x / 7x products:
 *       A = 8 good - 7 edges  (each edge: good +1, bad -7)  -> lock    needs A >= 0 and edges >= 16
 *       B = 4 good - 3 edges  (each edge: good +1, bad -3)  -> unlock when B < 0 or edges < 4
 *     frozen once below -256 (no window of 256 periods can recover from there, so freezing never changes a
 *     decision); edges only need counting to 16. Same two-period judge delay as the original.
 *  3. (`CDR_FAST_BITS) the bits are taken from the stage-1 snapshot instead of a second copy one period
 *     older (snap_q2 / prev9_q2 removed): data one period earlier, loop unchanged.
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
    output reg        data_ok       // tracking: set by the first lock, cleared only by a window of bad edges
);
    // ---- stage 1: edge position (first transition in the snapshot)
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
    reg  [9:0] snap_q;
    reg        he_q;
    reg  [3:0] ek_q;
    reg        prev9_q;

    // ---- stage 2: vote
    wire [4:0] kd = {1'b0, ek_q} - {1'b0, pick};
    wire [3:0] m  = kd[4] ? kd[3:0] + 4'd10 : kd[3:0];
    wire       v_late  = he_q && (m == 4'd0 || m >= 4'd6);
    wire       v_early = he_q && (m >= 4'd1 && m <= 4'd5);
    wire       good    = he_q && (m >= 4'd4 && m <= 4'd7);
    reg        vl_q, ve_q, good_q, he_q2;
`ifdef CDR_FAST_BITS
    wire [9:0] sbits  = snap_q;     // bits from the stage-1 snapshot
    wire       sprev9 = prev9_q;
`else
    reg  [9:0] snap_q2;
    reg        prev9_q2;
    wire [9:0] sbits  = snap_q2;
    wire       sprev9 = prev9_q2;
`endif

    // ---- stage 3: accumulator (sign + magnitude), pick, bits
    reg        moved;
    wire       vote_up = vl_q & ~moved;
    wire       vote_dn = ve_q & ~moved;
    reg        locked_once;
    wire [2:0] g = (cdr_gain < 3'd3) ? 3'd3 : (cdr_gain > 3'd6) ? 3'd6 : cdr_gain;
    reg  [4:0] idle_cnt;
    reg  [3:0] reacq;
    // K = 2 << (g - 3) (or 2 in fast lock, 1 in re-acquire) as the mask ~(K - 1) over 5 bits
    wire [4:0] k_mask_norm = (cdr_fast_lock && !locked_once) ? 5'b11110 :
                             (g == 3'd3) ? 5'b11110 : (g == 3'd4) ? 5'b11100 :
                             (g == 3'd5) ? 5'b11000 : 5'b10000;
    reg  [4:0] k_mask;          // registered, as k_th was (follows reacq / lock a period late)
    reg        acc_neg;         // accumulator = acc_neg ? -acc_mag : acc_mag, |acc| <= 16
    reg  [4:0] acc_mag;
    // the three candidates (vote up / down / none) in parallel from the registered accumulator, then select:
    // keeps the vote -> move -> pick / bit path short
    wire       mag_z   = (acc_mag == 5'd0);
    wire [4:0] mag_p   = acc_mag + 5'd1;
    wire [4:0] mag_m   = acc_mag - 5'd1;
    wire       r_p     = |(mag_p & k_mask);
    wire       r_m     = |(mag_m & k_mask);
    wire       r_0     = |(acc_mag & k_mask);
    // vote up: grows a positive (or zero) accumulator, shrinks a negative one; vote down the mirror image
    // fresh: the first edge after an idle gap (>= 16 cycles without one). The accumulator still holds votes
    // from before the gap, which the phase drift has made meaningless; with re-acquire's K = 1 they would
    // move the phase in their stale direction (it duplicated / dropped a chip mid-word). A fresh edge
    // discards them and moves one step in its own vote's direction.
    reg        fresh;
    wire       move_up_a = vote_up ? ((~acc_neg | mag_z) & r_p) : vote_dn ? (~acc_neg & ~mag_z & r_m) : (~acc_neg & r_0);
    wire       move_dn_a = vote_dn ? (( acc_neg | mag_z) & r_p) : vote_up ? ( acc_neg & ~mag_z & r_m) : ( acc_neg & r_0);
    wire       move_up = fresh ? vote_up : move_up_a;
    wire       move_dn = fresh ? vote_dn : move_dn_a;
    wire       grow    = (vote_up & (~acc_neg | mag_z)) | (vote_dn & (acc_neg | mag_z));
    wire [4:0] mag_nx  = grow ? mag_p : (vote_up | vote_dn) ? mag_m : acc_mag;
    wire       neg_nx  = grow ? vote_dn : acc_neg;
    wire [3:0] pick_up = (pick == 4'd9) ? 4'd0 : pick + 4'd1;
    wire [3:0] pick_dn = (pick == 4'd0) ? 4'd9 : pick - 4'd1;
    wire       b_stay  = sbits[pick];          // the bit for each outcome, from the registered pick
    wire       b_up    = sbits[pick_up];
    wire       b_dn    = sbits[pick_dn];

    // ---- stage 4: lock windows of 256 periods
    reg        he_r, good_r;
    reg  [7:0] win_cnt;
    reg  signed [9:0] sa, sb;   // 8g - 7e, 4g - 3e; frozen once below -256 (then no window can recover)
    reg  [4:0] win_e;           // edges, saturating at 16
    wire       sa_fl = sa[9] & ~sa[8];             // sa < -256
    wire       sb_fl = sb[9] & ~sb[8];
    wire signed [9:0] sa_end = sa_fl ? sa : sa + (good_r ? 10'sd1 : he_r ? -10'sd7 : 10'sd0);
    wire signed [9:0] sb_end = sb_fl ? sb : sb + (good_r ? 10'sd1 : he_r ? -10'sd3 : 10'sd0);
    wire [4:0] e_end = win_e[4] ? win_e : win_e + {4'd0, he_r};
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
            prev9 <= 1'b0; snap_q <= 10'd0; he_q <= 1'b0; ek_q <= 4'd0; prev9_q <= 1'b0;
            vl_q <= 1'b0; ve_q <= 1'b0; good_q <= 1'b0; he_q2 <= 1'b0;
`ifndef CDR_FAST_BITS
            snap_q2 <= 10'd0; prev9_q2 <= 1'b0;
`endif
            moved <= 1'b0; pick <= 4'd0; acc_neg <= 1'b0; acc_mag <= 5'd0; k_mask <= 5'b11110;
            idle_cnt <= 5'd0; reacq <= 4'd0; fresh <= 1'b0;
            he_r <= 1'b0; good_r <= 1'b0; win_cnt <= 8'd0; sa <= 10'sd0; sb <= 10'sd0; win_e <= 5'd0;
            judge <= 2'b00; lock_ok <= 1'b0; lock_bad <= 1'b0; lock_noisy <= 1'b0; data_ok <= 1'b0;
            cdr_lock <= 1'b0; locked_once <= 1'b0; step_toggle <= 1'b0;
            nbits <= 2'd0; bit0 <= 1'b0; bit1 <= 1'b0; vote_early <= 1'b0; vote_late <= 1'b0;
        end else begin
            prev9   <= snap[9];
            snap_q  <= snap;
            he_q    <= have_edge;
            ek_q    <= edge_k;
            prev9_q <= prev9;

            vl_q     <= v_late;
            ve_q     <= v_early;
            good_q   <= good;
            he_q2    <= he_q;
`ifndef CDR_FAST_BITS
            snap_q2  <= snap_q;
            prev9_q2 <= prev9_q;
`endif

            vote_late  <= vote_up;
            vote_early <= vote_dn;
            he_r       <= he_q2;
            good_r     <= good_q;
            k_mask     <= (reacq != 4'd0) ? 5'b11111 : k_mask_norm;

            // registered: he_q becomes he_q2 next cycle, after idle_cnt reached 16 (or saturated)
            fresh <= he_q && !he_q2 && (idle_cnt >= 5'd15);
            if (he_q2) begin
                idle_cnt <= 5'd0;
                if (idle_cnt >= 5'd16)  reacq <= 4'd8;
                else if (reacq != 4'd0) reacq <= reacq - 4'd1;
            end else if (idle_cnt != 5'd31) begin
                idle_cnt <= idle_cnt + 5'd1;
            end

            nbits <= 2'd1;
            bit0  <= b_stay;
            moved <= move_up | move_dn;

            if (move_up) begin
                acc_neg <= 1'b0; acc_mag <= 5'd0;
                step_toggle <= ~step_toggle;
                pick <= pick_up;
                if (pick == 4'd9) nbits <= 2'd0;
                else              bit0  <= b_up;
            end else if (move_dn) begin
                acc_neg <= 1'b0; acc_mag <= 5'd0;
                step_toggle <= ~step_toggle;
                pick <= pick_dn;
                if (pick == 4'd0) begin
                    nbits <= 2'd2;
                    bit0  <= sprev9;
                    bit1  <= sbits[9];
                end else begin
                    bit0  <= b_dn;
                end
            end else if (fresh) begin
                acc_neg <= 1'b0; acc_mag <= 5'd0;
            end else begin
                acc_neg <= neg_nx; acc_mag <= mag_nx;
            end

            // lock windows
            judge <= {judge[0], 1'b0};
            if (win_cnt == 8'd255) begin
                win_cnt  <= 8'd0;
                sa <= 10'sd0; sb <= 10'sd0; win_e <= 5'd0;
                lock_ok  <= !e_end[4] ? 1'b0 : (sa_end >= 0);     // >= 16 edges and 8g >= 7e
                lock_bad <= (e_end < 5'd4) || (sb_end < 0);        // < 4 edges or 4g < 3e
                lock_noisy <= (e_end >= 5'd4) && (sb_end < 0);     // edges present but badly placed
                judge[0] <= 1'b1;
            end else begin
                win_cnt <= win_cnt + 8'd1;
                sa <= sa_end; sb <= sb_end; win_e <= e_end;
            end
            if (judge[1]) begin
                if (lock_bad)     cdr_lock <= 1'b0;
                else if (lock_ok) begin cdr_lock <= 1'b1; locked_once <= 1'b1; end
                // data_ok holds through idle gaps (no edges is not evidence of a wrong phase), so a burst
                // after a gap is received while CDR_LOCK re-acquires; noise or a wrong phase clears it
                if (lock_noisy)   data_ok <= 1'b0;
                else if (lock_ok) data_ok <= 1'b1;
            end
        end
    end
endmodule

`default_nettype wire
