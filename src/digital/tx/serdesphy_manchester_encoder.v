/* STUDY COPY (analog/build/dsyn_study): serdesphy_manchester_encoder compact 1-stage register.
 * Category (a): same 8b->16b Manchester encoding (0->10, 1->01); stores only 8-bit data + 1-bit valid
 * (9 flops instead of 29; drops redundant 16-bit encoded_data_reg + 4-state FSM).
 */
`default_nettype none

module serdesphy_manchester_encoder (
    input  wire        clk,
    input  wire        rst_n,
    input  wire [7:0]  data_in,
    input  wire        data_valid,
    output wire [15:0] manchester_data,
    output wire        manchester_valid,
    output reg         manchester_tog,    // flips once per new word (CDC handshake to the 240 MHz serializer)
    input  wire        serializer_ready
);
    reg [7:0] data_reg;
    reg [1:0] gap_cnt;      // 2-bit pacing: 1 cycle valid + 2 cycles idle gap (>=14 zero bits at 240 MHz)
    reg       valid_reg;

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            valid_reg      <= 1'b0;
            gap_cnt        <= 2'd0;
            manchester_tog <= 1'b0;
        end else if (valid_reg) begin
            if (serializer_ready) begin
                valid_reg <= 1'b0;
                gap_cnt   <= 2'd2;
            end
        end else if (gap_cnt != 2'd0) begin
            gap_cnt <= gap_cnt - 2'd1;
        end else if (data_valid) begin
            valid_reg      <= 1'b1;
            manchester_tog <= ~manchester_tog;
        end
    end

    always @(posedge clk) begin
        if (!valid_reg && gap_cnt == 2'd0 && data_valid)
            data_reg <= data_in;
    end

    assign manchester_data = {
        ~data_reg[7], data_reg[7],
        ~data_reg[6], data_reg[6],
        ~data_reg[5], data_reg[5],
        ~data_reg[4], data_reg[4],
        ~data_reg[3], data_reg[3],
        ~data_reg[2], data_reg[2],
        ~data_reg[1], data_reg[1],
        ~data_reg[0], data_reg[0]
    };
    assign manchester_valid = valid_reg;

endmodule
