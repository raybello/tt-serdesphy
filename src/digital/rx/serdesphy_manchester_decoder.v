/* STUDY COPY (analog/build/dsyn_study): serdesphy_manchester_decoder 1-cycle registered decode.
 * Category (a): same decoded output & error detection, 2 cycles lower latency; removes redundant
 * 16-bit manchester_data_reg (already held in rx_top.manchester_word_reg) and 4-state FSM.
 * Saves 21 flops (31 -> 10).
 */
`default_nettype none

module serdesphy_manchester_decoder (
    input  wire        clk,
    input  wire        rst_n,
    input  wire [15:0] manchester_data,
    input  wire        data_valid,
    output wire [7:0]  decoded_data,
    output wire        decode_valid,
    output wire        decode_error
);
    // 2'b10 -> 0, 2'b01 -> 1; invalid when both bits of any pair are equal
    wire [7:0] dec_bits = {
        manchester_data[14], manchester_data[12], manchester_data[10], manchester_data[8],
        manchester_data[6],  manchester_data[4],  manchester_data[2],  manchester_data[0]
    };
    wire dec_err = ~(
        (manchester_data[15] ^ manchester_data[14]) && (manchester_data[13] ^ manchester_data[12]) &&
        (manchester_data[11] ^ manchester_data[10]) && (manchester_data[9]  ^ manchester_data[8])  &&
        (manchester_data[7]  ^ manchester_data[6])  && (manchester_data[5]  ^ manchester_data[4])  &&
        (manchester_data[3]  ^ manchester_data[2])  && (manchester_data[1]  ^ manchester_data[0])
    );

    reg [7:0] decoded_data_reg;
    reg       decode_valid_reg;
    reg       error_reg;

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            decode_valid_reg <= 1'b0;
            error_reg        <= 1'b0;
        end else begin
            decode_valid_reg <= data_valid;
            error_reg        <= data_valid && dec_err;
        end
    end

    // Datapath register: no async reset needed (qualified by decode_valid_reg) -> dfxtp_1
    always @(posedge clk) begin
        if (data_valid)
            decoded_data_reg <= dec_err ? 8'h00 : dec_bits;
    end

    assign decoded_data = decoded_data_reg;
    assign decode_valid = decode_valid_reg;
    assign decode_error = error_reg;

endmodule
