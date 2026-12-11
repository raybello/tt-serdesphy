/*
 * SerDes PHY power-on reset sequencer (24 MHz). Once both supplies are good (and rst_n_in is released)
 * it waits 48 + 12 cycles and releases the analog isolation (to ~ISO_EN), the digital reset 24 cycles
 * later and the analog reset 12 cycles after that; 12 cycles on it reaches READY, where the analog
 * isolation keeps following ISO_EN. A supply drop or rst_n_in returns everything to reset.
 */
`default_nettype none
`timescale 1ns / 1ps

module serdesphy_por (
    input  wire dvdd_ok,
    input  wire avdd_ok,
    input  wire rst_n_in,
    input  wire clk,
    input  wire iso_en,

    output wire analog_iso_n,
    output wire digital_reset_n,
    output wire analog_reset_n
);
    localparam [2:0]
        S_RESET       = 3'd0,
        S_WAIT_SUPPLY = 3'd1,
        S_SEQ_ISO     = 3'd2,
        S_SEQ_DIG     = 3'd3,
        S_SEQ_ANA     = 3'd4,
        S_SEQ_DONE    = 3'd5,
        S_READY       = 3'd6;

    localparam [5:0] SUPPLY_STABLE_CYCLES = 6'd48;
    localparam [5:0] RESET_HOLD_CYCLES    = 6'd24;
    localparam [5:0] RELEASE_DELAY_CYCLES = 6'd12;

    reg [2:0] state;
    reg [5:0] timer;
    reg       analog_iso_n_reg;
    reg       digital_reset_n_reg;
    reg       analog_reset_n_reg;

    wire supplies_ok = dvdd_ok && avdd_ok;

    always @(posedge clk or negedge rst_n_in) begin
        if (!rst_n_in) begin
            state               <= S_RESET;
            timer               <= 6'd0;
            analog_iso_n_reg    <= 1'b0;
            digital_reset_n_reg <= 1'b0;
            analog_reset_n_reg  <= 1'b0;
        end else if (!supplies_ok) begin
            state               <= S_RESET;
            analog_iso_n_reg    <= 1'b0;
            digital_reset_n_reg <= 1'b0;
            analog_reset_n_reg  <= 1'b0;
        end else begin
            case (state)
                S_RESET: begin
                    timer <= SUPPLY_STABLE_CYCLES;
                    state <= S_WAIT_SUPPLY;
                end
                S_WAIT_SUPPLY: begin
                    if (timer == 6'd0) begin
                        timer <= RELEASE_DELAY_CYCLES;
                        state <= S_SEQ_ISO;
                    end else
                        timer <= timer - 6'd1;
                end
                S_SEQ_ISO: begin
                    if (timer == 6'd0) begin
                        analog_iso_n_reg <= ~iso_en;
                        timer <= RESET_HOLD_CYCLES;
                        state <= S_SEQ_DIG;
                    end else
                        timer <= timer - 6'd1;
                end
                S_SEQ_DIG: begin
                    if (timer == 6'd0) begin
                        digital_reset_n_reg <= 1'b1;
                        timer <= RELEASE_DELAY_CYCLES;
                        state <= S_SEQ_ANA;
                    end else
                        timer <= timer - 6'd1;
                end
                S_SEQ_ANA: begin
                    if (timer == 6'd0) begin
                        analog_reset_n_reg <= 1'b1;
                        timer <= RELEASE_DELAY_CYCLES;
                        state <= S_SEQ_DONE;
                    end else
                        timer <= timer - 6'd1;
                end
                S_SEQ_DONE: begin
                    if (timer == 6'd0) begin
                        state <= S_READY;
                    end else
                        timer <= timer - 6'd1;
                end
                S_READY: begin
                    analog_iso_n_reg <= ~iso_en;
                end
                default: state <= S_RESET;
            endcase
        end
    end

    assign analog_iso_n    = analog_iso_n_reg;
    assign digital_reset_n = digital_reset_n_reg;
    assign analog_reset_n  = analog_reset_n_reg;

endmodule

`default_nettype wire
