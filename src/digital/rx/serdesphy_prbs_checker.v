/* STUDY COPY (analog/build/dsyn_study): serdesphy_prbs_checker compact 2-stage pipeline.
 * Category (a): same PRBS-7 self-sync, error detection, and saturating 8-bit error counter.
 * Drops expected_data_reg (8 flops) and 4-state FSM (4 flops); registers 1-bit mismatch_q so the
 * 8-bit compare and 8-bit saturating increment are split across 2 cycles at 240 MHz (fixes -1.16 ns
 * ss setup path manchester_decoder_out -> prbs_error_count).
 */
`default_nettype none

module serdesphy_prbs_checker (
    input  wire        clk,
    input  wire        rst_n,
    input  wire        enable,
    input  wire        reset_counter,
    input  wire        reset_alignment,
    input  wire        clear_sticky,
    input  wire [7:0]  received_data,
    input  wire        data_valid,
    output wire        prbs_error,
    output wire [7:0]  error_count,
    output wire        checker_busy
);
    reg [6:0] prbs_shift_reg;
    reg [7:0] error_counter_reg;
    reg       sticky_error_reg;
    reg       seeded;
    reg       mismatch_q;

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
            prbs_shift_reg    <= 7'h7F;
            error_counter_reg <= 8'h00;
            sticky_error_reg  <= 1'b0;
            seeded            <= 1'b0;
            mismatch_q        <= 1'b0;
        end else if (reset_alignment || reset_counter) begin
            mismatch_q <= 1'b0;
            if (reset_alignment) begin
                prbs_shift_reg <= 7'h7F;
                seeded         <= 1'b0;
            end
            if (reset_counter) begin
                error_counter_reg <= 8'h00;
                sticky_error_reg  <= 1'b0;
            end
        end else begin
            // Stage 2: update sticky flag & saturating counter on registered mismatch
            if (clear_sticky)
                sticky_error_reg <= 1'b0;
            else if (mismatch_q)
                sticky_error_reg <= 1'b1;

            if (mismatch_q && error_counter_reg != 8'hFF)
                error_counter_reg <= error_counter_reg + 8'd1;

            // Stage 1: check incoming byte against prbs_next_byte
            mismatch_q <= 1'b0;
            if (enable && data_valid) begin
                if (!seeded) begin
                    prbs_shift_reg <= received_data[6:0];
                    seeded         <= 1'b1;
                end else begin
                    prbs_shift_reg <= prbs_next_state;
                    mismatch_q     <= (received_data != prbs_next_byte);
                end
            end
        end
    end

    assign prbs_error   = sticky_error_reg;
    assign error_count  = error_counter_reg;
    assign checker_busy = mismatch_q;

endmodule
