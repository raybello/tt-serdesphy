/*
 * SerDes PHY PLL controller (24 MHz reference domain): PLL_LOCK qualification and VCO_TRIM calibration.
 *
 * PLL_LOCK: the raw lock (serdesphy_pll_lockdet), VCO / charge-pump OK and, with auto-trim on, a finished
 * calibration must hold for 5 reference cycles to set it; once set it survives 240 unhealthy cycles.
 *
 * VCO_TRIM calibration (ANA_CONFIG.VCO_AUTOTRIM): each trial code is applied, the loop gets CAL_SETTLE
 * cycles (8 us) to settle, then CAL_CHECK cycles (2.7 us) in which "success" (raw lock and the loop-filter
 * control inside its window) ends the calibration on that code. The trials:
 *   1. the start code (PLL_CONFIG.VCO_TRIM), so a per-corner code set by software is kept when it locks;
 *   2. otherwise a 4-bit SAR over the whole range, MSB first, from 4'b1000: a trial that does not succeed
 *      decides its bit - VCO too fast (control below its window, or the lock detector's last window fast)
 *      clears it; too slow (control above its window, or the last window slow / no PLL clock) or no
 *      information keeps it - and the next lower bit is set for the next trial;
 *   3. after the LSB decision, the final code is settled and checked once more.
 * The calibration then finishes (cal_done) on the last code whether or not it locked; without lock
 * PLL_LOCK stays low. Worst case: 6 trials x (CAL_SETTLE + CAL_CHECK) ~ 65 us.
 *
 * On silicon there is no loop-filter window comparator (vctrl_hi / vctrl_lo tied low, so the control
 * always reads in-window): the frequency flags alone steer the search, which converges because the VCO
 * frequency is monotonic in VCO_TRIM.
 *
 * A falling pll_cp_ok (PLL reset / disable), PHY_EN low or VCO_AUTOTRIM low restarts the calibration.
 * With VCO_AUTOTRIM low the CSR code drives the VCO directly.
 */
`default_nettype none
`timescale 1ns / 1ps

module serdesphy_pll_ctrl (
    input  wire       clk_ref_24m,
    input  wire       rst_n,

    input  wire       phy_en,
    input  wire [3:0] csr_vco_trim,
    input  wire       cal_enable,

    input  wire [7:0] loop_filter_out,

    input  wire       pll_lock_raw,
    input  wire       pll_freq_slow,     // lock detector: last window slow (or no PLL clock)
    input  wire       pll_freq_fast,     // lock detector: last window fast
    input  wire       pll_vco_ok,
    input  wire       pll_cp_ok,

    output wire       pll_lock,
    output wire       pll_ready,
    output wire [7:0] pll_status,
    output wire       pll_error,

    output wire [3:0] vco_trim_out,
    output wire       cal_done,
    output wire       cal_active
);

    localparam [2:0] LOCK_COUNT_MAX = 3'd4;
    localparam [7:0] UNLOCK_COUNT   = 8'd240;

    localparam [1:0]
        LOCK_STATE_UNLOCKED  = 2'b00,
        LOCK_STATE_ACQUIRING = 2'b01,
        LOCK_STATE_LOCKED    = 2'b10;

    reg [1:0] lock_state;
    reg [2:0] lock_counter;
    reg [7:0] unlock_counter;
    reg       pll_lock_reg;
    reg       pll_ready_reg;
    reg       cal_done_reg;

    wire pll_healthy = phy_en && pll_lock_raw && pll_vco_ok && pll_cp_ok &&
                       (!cal_enable || cal_done_reg);

    always @(posedge clk_ref_24m or negedge rst_n) begin
        if (!rst_n) begin
            lock_state     <= LOCK_STATE_UNLOCKED;
            lock_counter   <= 3'd0;
            unlock_counter <= 8'd0;
            pll_lock_reg   <= 1'b0;
            pll_ready_reg  <= 1'b0;
        end else begin
            case (lock_state)
                LOCK_STATE_UNLOCKED: begin
                    if (pll_healthy) begin
                        lock_state     <= LOCK_STATE_ACQUIRING;
                        lock_counter   <= 3'd0;
                        unlock_counter <= 8'd0;
                    end
                end
                LOCK_STATE_ACQUIRING: begin
                    if (pll_healthy) begin
                        if (lock_counter < LOCK_COUNT_MAX)
                            lock_counter <= lock_counter + 3'd1;
                        else begin
                            lock_state    <= LOCK_STATE_LOCKED;
                            pll_lock_reg  <= 1'b1;
                            pll_ready_reg <= 1'b1;
                        end
                    end else begin
                        lock_state     <= LOCK_STATE_UNLOCKED;
                        lock_counter   <= 3'd0;
                        unlock_counter <= 8'd0;
                    end
                end
                LOCK_STATE_LOCKED: begin
                    if (!phy_en) begin
                        lock_state    <= LOCK_STATE_UNLOCKED;
                        pll_lock_reg  <= 1'b0;
                        pll_ready_reg <= 1'b0;
                    end else if (!pll_healthy) begin
                        if (unlock_counter < UNLOCK_COUNT)
                            unlock_counter <= unlock_counter + 8'd1;
                        else begin
                            lock_state     <= LOCK_STATE_UNLOCKED;
                            pll_lock_reg   <= 1'b0;
                            pll_ready_reg  <= 1'b0;
                            unlock_counter <= 8'd0;
                        end
                    end else begin
                        unlock_counter <= 8'd0;
                    end
                end
                default: lock_state <= LOCK_STATE_UNLOCKED;
            endcase
        end
    end

    assign pll_lock   = pll_lock_reg;
    assign pll_ready  = pll_ready_reg;
    assign pll_error  = 1'b0;
    assign pll_status = {4'b0000, pll_cp_ok, pll_vco_ok, pll_lock_raw, phy_en};

    // Closed-loop VCO trim calibration: the start code, then a 4-bit SAR over the whole range
    localparam [1:0]
        CAL_IDLE   = 2'b00,
        CAL_SETTLE = 2'b01,
        CAL_CHECK  = 2'b10,
        CAL_DONE   = 2'b11;

    localparam [7:0] CAL_SETTLE_CYCLES = 8'd192;
    localparam [7:0] CAL_CHECK_CYCLES  = 8'd64;
    localparam [7:0] CTRL_LO = 8'd112;
    localparam [7:0] CTRL_HI = 8'd144;

    wire ctrl_too_high = (loop_filter_out > CTRL_HI);
    wire ctrl_too_low  = (loop_filter_out < CTRL_LO);
    wire ctrl_in_win   = !ctrl_too_high && !ctrl_too_low;
    wire cal_success   = pll_lock_raw && ctrl_in_win;
    wire vco_too_fast  = ctrl_too_low || pll_freq_fast;   // otherwise slow (or no information): keep the bit

    reg [1:0] cal_state;
    reg [3:0] vco_trim_cal;
    reg       cal_start;     // the trial is the start code
    reg [3:0] sar_mask;      // one-hot bit under test: 1000 -> 0100 -> 0010 -> 0001; 0000: final check
    reg [7:0] cal_timer;
    reg       pll_cp_ok_prev;

    always @(posedge clk_ref_24m or negedge rst_n) begin
        if (!rst_n) begin
            cal_state      <= CAL_IDLE;
            vco_trim_cal   <= 4'h8;
            cal_start      <= 1'b1;
            sar_mask       <= 4'b1000;
            cal_timer      <= 8'd0;
            cal_done_reg   <= 1'b0;
            pll_cp_ok_prev <= 1'b0;
        end else begin
            pll_cp_ok_prev <= pll_cp_ok;
            if ((pll_cp_ok_prev && !pll_cp_ok) || !phy_en || !cal_enable) begin
                cal_done_reg <= 1'b0;
                cal_state    <= CAL_IDLE;
            end else begin
                case (cal_state)
                    CAL_IDLE: begin
                        if (cal_enable && phy_en && !cal_done_reg && pll_cp_ok) begin
                            vco_trim_cal <= csr_vco_trim;
                            cal_start    <= 1'b1;
                            sar_mask     <= 4'b1000;
                            cal_timer    <= 8'd0;
                            cal_state    <= CAL_SETTLE;
                        end
                    end
                    CAL_SETTLE: begin
                        if (cal_timer < CAL_SETTLE_CYCLES)
                            cal_timer <= cal_timer + 8'd1;
                        else begin
                            cal_timer <= 8'd0;
                            cal_state <= CAL_CHECK;
                        end
                    end
                    CAL_CHECK: begin
                        if (cal_success) begin
                            cal_done_reg <= 1'b1;
                            cal_state    <= CAL_DONE;
                        end else if (cal_timer < CAL_CHECK_CYCLES) begin
                            cal_timer <= cal_timer + 8'd1;
                        end else begin
                            cal_timer <= 8'd0;
                            if (cal_start) begin
                                // the start code did not lock: SAR from the MSB
                                cal_start    <= 1'b0;
                                vco_trim_cal <= 4'b1000;
                                cal_state    <= CAL_SETTLE;
                            end else if (sar_mask == 4'd0) begin
                                // the final code did not lock either: finish (PLL_LOCK stays low)
                                cal_done_reg <= 1'b1;
                                cal_state    <= CAL_DONE;
                            end else begin
                                // decide the bit under test, then try the next lower one
                                vco_trim_cal <= (vco_too_fast ? (vco_trim_cal & ~sar_mask) : vco_trim_cal) |
                                                {1'b0, sar_mask[3:1]};
                                sar_mask     <= {1'b0, sar_mask[3:1]};
                                cal_state    <= CAL_SETTLE;
                            end
                        end
                    end
                    CAL_DONE: begin
                        if (!cal_enable || !phy_en || !cal_done_reg)
                            cal_state <= CAL_IDLE;
                    end
                endcase
            end
        end
    end

    assign vco_trim_out = cal_enable ? vco_trim_cal : csr_vco_trim;
    assign cal_done     = cal_done_reg;
    assign cal_active   = (cal_state != CAL_IDLE) && (cal_state != CAL_DONE);

endmodule
`default_nettype wire
