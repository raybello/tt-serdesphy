/* STUDY COPY (analog/build/dsyn_study): serdesphy_pll_ctrl with sized counters and 4-bit SAR calibration.
 * Category (c): improves calibration (replaces 5-bit search_min/search_max binary search with 4-bit SAR,
 * removes 10 flops + 5-bit adder/comparators; same lock qualification and settle timing).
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

    // Closed-loop VCO trim calibration: 4-bit SAR (no search_min/search_max bounds)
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

    reg [1:0] cal_state;
    reg [3:0] vco_trim_cal;
    reg [3:0] sar_mask;      // one-hot step: 4'b1000 -> 0100 -> 0010 -> 0001 -> 0000
    reg [7:0] cal_timer;
    reg       pll_cp_ok_prev;

    always @(posedge clk_ref_24m or negedge rst_n) begin
        if (!rst_n) begin
            cal_state      <= CAL_IDLE;
            vco_trim_cal   <= 4'h8;
            sar_mask       <= 4'b0100;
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
                            sar_mask     <= 4'b0100;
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
                        if (ctrl_in_win && pll_lock_raw) begin
                            cal_done_reg <= 1'b1;
                            cal_state    <= CAL_DONE;
                        end else if (cal_timer < CAL_CHECK_CYCLES) begin
                            cal_timer <= cal_timer + 8'd1;
                        end else begin
                            cal_timer <= 8'd0;
                            if (sar_mask == 4'd0) begin
                                cal_done_reg <= 1'b1;
                                cal_state    <= CAL_DONE;
                            end else begin
                                if (ctrl_too_high)
                                    vco_trim_cal <= (vco_trim_cal + sar_mask > 5'd15) ? 4'hF : (vco_trim_cal + sar_mask);
                                else if (ctrl_too_low)
                                    vco_trim_cal <= (vco_trim_cal < sar_mask) ? 4'h0 : (vco_trim_cal - sar_mask);
                                sar_mask  <= {1'b0, sar_mask[3:1]};
                                cal_state <= CAL_SETTLE;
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
