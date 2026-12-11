/*
 * SerDes PHY TX PRBS-7 generator (x^7 + x^6 + 1, seed 7'h7F), 24 MHz: one 8-bit word per prbs_ready
 * handshake. The next byte's low 7 bits equal the next LFSR state, so the state is 7 flops plus the
 * byte's MSB and a valid flag.
 */
`default_nettype none
`timescale 1ns / 1ps

module serdesphy_prbs_generator (
    input  wire       clk,
    input  wire       rst_n,
    input  wire       enable,
    input  wire       reset_pattern,
    output wire [7:0] prbs_data,
    output wire       prbs_valid,
    input  wire       prbs_ready
);
    reg [6:0] prbs_shift_reg;
    reg       msb_reg;
    reg       valid_reg;

    function automatic [14:0] prbs7_advance_byte;
        input [6:0] state;
        integer i;
        reg [6:0] s;
        reg [7:0] b;
        reg       fb;
        begin
            s = state;
            for (i = 0; i < 8; i = i + 1) begin
                fb = s[6] ^ s[5];
                b[7-i] = fb;
                s = {s[5:0], fb};
            end
            prbs7_advance_byte = {s, b};
        end
    endfunction

    wire [14:0] prbs7_result    = prbs7_advance_byte(prbs_shift_reg);
    wire [7:0]  prbs_next_byte  = prbs7_result[7:0];
    wire [6:0]  prbs_next_state = prbs7_result[14:8];

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            prbs_shift_reg <= 7'h7F;
            msb_reg        <= 1'b0;
            valid_reg      <= 1'b0;
        end else if (reset_pattern) begin
            prbs_shift_reg <= 7'h7F;
            msb_reg        <= 1'b0;
            valid_reg      <= 1'b0;
        end else if (!enable) begin
            valid_reg      <= 1'b0;
        end else if (!valid_reg || prbs_ready) begin
            prbs_shift_reg <= prbs_next_state;
            msb_reg        <= prbs_next_byte[7];
            valid_reg      <= 1'b1;
        end
    end

    assign prbs_data  = {msb_reg, prbs_shift_reg};
    assign prbs_valid = valid_reg;

endmodule

`default_nettype wire
