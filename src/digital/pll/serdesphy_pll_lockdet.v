/*
 * SerDes PHY PLL lock detector (synthesizable; part of the digital macro)
 *
 * A frequency window on the PLL output, the metric the behavioral PLL model used: the 240 MHz edges are
 * counted over 32 reference cycles (320 expected at 10x); |error| <= 6 edges (+-1.875 %) in 2 windows in a
 * row locks, 2 bad windows in a row unlock.
 *
 * Clock crossing: the reference domain toggles window_tog every 32 cycles; the 240 MHz domain
 * synchronises it, and on each toggle judges the window just ended (slow: count < 314, fast: count > 326)
 * and toggles done_tog. The reference domain synchronises done_tog and reads slow / fast, which then have
 * been stable for a whole window.
 *
 * freq_slow / freq_fast (reference domain) hold the verdict of the last judged window for the VCO_TRIM
 * calibration (serdesphy_pll_ctrl), which on silicon has no loop-filter window comparator and steers the
 * trim search from these alone. The watchdog (no answer from the 240 MHz side for a whole window: clock
 * stopped or far too slow) reports slow; both clear while the detector is disabled.
 */
`default_nettype none
`timescale 1ns / 1ps

module serdesphy_pll_lockdet (
    input  wire clk_ref_24m,
    input  wire clk_240m,
    input  wire rst_n,
    input  wire enable,          // PLL enabled and not bypassed
    output reg  pll_lock,
    output reg  freq_slow,       // last judged window: VCO below 240 MHz - 1.875 % (or not running)
    output reg  freq_fast        // last judged window: VCO above 240 MHz + 1.875 %
);
    localparam [4:0] WIN_LAST   = 5'd31;          // window: 32 reference cycles
    localparam [9:0] CNT_SLOW   = 10'd314;        // 320 expected edges - 6 (-1.875 %)
    localparam [9:0] CNT_FAST   = 10'd326;        // 320 + 6 (+1.875 %)
    localparam [1:0] LOCK_WINS  = 2'd2;           // windows in a row to lock / unlock

    // ---- reference domain: the window
    reg [4:0] ref_cnt;
    reg       window_tog;
    always @(posedge clk_ref_24m or negedge rst_n)
        if (!rst_n)                          begin ref_cnt <= 5'd0; window_tog <= 1'b0; end
        else if (!enable)                    begin ref_cnt <= 5'd0; end
        else if (ref_cnt == WIN_LAST) begin ref_cnt <= 5'd0; window_tog <= ~window_tog; end
        else                                 ref_cnt <= ref_cnt + 5'd1;

    // ---- 240 MHz domain: count edges, store at each window boundary
    reg [2:0]  wt_sync;
    reg [9:0]  cnt;
    reg        slow, fast;           // the window just ended: count < 314 / > 326
    reg        done_tog;
    wire       rst_n_240;            // rst_n released synchronously to clk_240m
    serdesphy_rst_sync u_rs (.clk(clk_240m), .arst_n(rst_n), .rst_n(rst_n_240));
    always @(posedge clk_240m or negedge rst_n_240)
        if (!rst_n_240) begin
            wt_sync <= 3'd0; cnt <= 10'd0; slow <= 1'b1; fast <= 1'b0; done_tog <= 1'b0;
        end else begin
            wt_sync <= {wt_sync[1:0], window_tog};
            if (wt_sync[2] != wt_sync[1]) begin
                slow     <= cnt < CNT_SLOW;
                fast     <= cnt > CNT_FAST;
                cnt      <= 10'd1;
                done_tog <= ~done_tog;
            end else if (cnt != 10'h3ff)
                cnt <= cnt + 10'd1;
        end

    // ---- reference domain: judge each window
    reg [2:0] dt_sync;
    reg       first;                       // the first window after enable is partial: skip it
    reg [1:0] good, bad;
    reg [1:0] miss;                        // reference windows ended since the 240 MHz side last answered
    wire in_win  = !slow && !fast;
    wire win_end = enable && (ref_cnt == WIN_LAST);
    wire answer  = dt_sync[2] != dt_sync[1];
    always @(posedge clk_ref_24m or negedge rst_n)
        if (!rst_n) begin
            dt_sync <= 3'd0; first <= 1'b1; good <= 2'd0; bad <= 2'd0; pll_lock <= 1'b0; miss <= 2'd0;
            freq_slow <= 1'b0; freq_fast <= 1'b0;
        end else begin
            dt_sync <= {dt_sync[1:0], done_tog};
            if (!enable) begin
                first <= 1'b1; good <= 2'd0; bad <= 2'd0; pll_lock <= 1'b0; miss <= 2'd0;
                freq_slow <= 1'b0; freq_fast <= 1'b0;
            end else if (miss == 2'd2) begin
                // watchdog: a whole window passed without the 240 MHz side answering (its clock stopped
                // or is far too slow): unlock, report slow, and treat the next answer's window as partial
                first <= 1'b1; good <= 2'd0; bad <= 2'd0; pll_lock <= 1'b0; miss <= 2'd0;
                freq_slow <= 1'b1; freq_fast <= 1'b0;
            end else if (answer) begin
                miss <= win_end ? 2'd1 : 2'd0;
                if (!first) begin
                    freq_slow <= slow;
                    freq_fast <= fast;
                end
                if (first)
                    first <= 1'b0;
                else if (in_win) begin
                    bad <= 2'd0;
                    if (good < LOCK_WINS) good <= good + 2'd1;
                    if (good >= LOCK_WINS - 2'd1) pll_lock <= 1'b1;
                end else begin
                    good <= 2'd0;
                    if (bad < LOCK_WINS) bad <= bad + 2'd1;
                    if (bad >= LOCK_WINS - 2'd1) pll_lock <= 1'b0;
                end
            end else if (win_end) begin
                miss <= miss + 2'd1;
            end
        end
endmodule

`default_nettype wire
