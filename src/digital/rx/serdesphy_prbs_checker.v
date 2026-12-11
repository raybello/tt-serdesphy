/*
 * SerDes PHY RX PRBS-7 checker (x^7 + x^6 + 1, 8 bits per decoded byte).
 *
 * 240 MHz (clk) side: self-seeds its LFSR from the first byte after RX_ALIGN_RST (or reset), then checks
 * every following byte against the predicted one. The byte compare is registered (mismatch_q) and each
 * mismatch flips mm_tog.
 *
 * 24 MHz (clk_24m) side: mm_tog through a 2-FF synchroniser; each edge is one mismatch. Here live the
 * saturating 8-bit error counter, the sticky PRBS_ERR (cleared by a STATUS read, a new error wins over
 * the clear) and the "synced" flag (checker enabled and seeded), so STATUS, the uo_out pins and RXD in
 * RX_DATA_SEL=1 mode all read single-domain registers. Mismatches are at most one per received byte
 * (>= 20 chips = 2 reference cycles apart), so no edge is lost in the synchroniser.
 *
 * reset_counter / reset_alignment are the one-cycle RX_ALIGN_RST pulse (24 MHz). The counter ignores
 * mismatch edges for 6 cycles after it, so a mismatch already in the synchroniser when the LFSR is
 * re-seeded does not count.
 */
`default_nettype none
`timescale 1ns / 1ps

module serdesphy_prbs_checker (
    input  wire        clk,             // 240 MHz RX
    input  wire        rst_n,
    input  wire        clk_24m,
    input  wire        rst_n_24m,

    input  wire        enable,          // RX_EN && RX_PRBS_CHK_EN (24 MHz level, synchronised here)
    input  wire        reset_counter,   // 24 MHz pulse: clear count and sticky error
    input  wire        reset_alignment, // 24 MHz pulse: re-seed from the next byte
    input  wire        clear_sticky,    // 24 MHz pulse: STATUS read

    input  wire [7:0]  received_data,   // 240 MHz: decoded byte
    input  wire        data_valid,

    output wire        prbs_error,      // 24 MHz: sticky
    output wire [7:0]  error_count,     // 24 MHz: saturating at 255
    output wire        synced           // 24 MHz: enabled and seeded
);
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

    // ---------------- 240 MHz side ----------------
    reg [1:0] en_s, ra_s;
    reg [6:0] prbs_shift_reg;
    reg       seeded;
    reg       mismatch_q;
    reg       mm_tog;

    wire [14:0] prbs7_result    = prbs7_advance_byte(prbs_shift_reg);
    wire [7:0]  prbs_next_byte  = prbs7_result[7:0];
    wire [6:0]  prbs_next_state = prbs7_result[14:8];
    wire        en240  = en_s[1];
    wire        reseed = ra_s[1];

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            en_s           <= 2'b00;
            ra_s           <= 2'b00;
            prbs_shift_reg <= 7'h7F;
            seeded         <= 1'b0;
            mismatch_q     <= 1'b0;
            mm_tog         <= 1'b0;
        end else begin
            en_s       <= {en_s[0], enable};
            ra_s       <= {ra_s[0], reset_alignment};
            mismatch_q <= 1'b0;
            if (mismatch_q)
                mm_tog <= ~mm_tog;
            if (reseed) begin
                prbs_shift_reg <= 7'h7F;
                seeded         <= 1'b0;
            end else if (en240 && data_valid) begin
                if (!seeded) begin
                    // PRBS-7 identity: the byte's low 7 bits are the LFSR state after it
                    prbs_shift_reg <= received_data[6:0];
                    seeded         <= 1'b1;
                end else begin
                    prbs_shift_reg <= prbs_next_state;
                    mismatch_q     <= (received_data != prbs_next_byte);
                end
            end
        end
    end

    // ---------------- 24 MHz side ----------------
    reg [2:0] mm_s;
    reg [1:0] sy_s;
    reg [2:0] hold;
    reg [7:0] error_counter_reg;
    reg       sticky_error_reg;

    wire mm_ev = (mm_s[2] ^ mm_s[1]) && (hold == 3'd0);

    always @(posedge clk_24m or negedge rst_n_24m) begin
        if (!rst_n_24m) begin
            mm_s              <= 3'b000;
            sy_s              <= 2'b00;
            hold              <= 3'd0;
            error_counter_reg <= 8'h00;
            sticky_error_reg  <= 1'b0;
        end else begin
            mm_s <= {mm_s[1:0], mm_tog};
            sy_s <= {sy_s[0], seeded & en240};
            if (reset_counter) begin
                error_counter_reg <= 8'h00;
                sticky_error_reg  <= 1'b0;
                hold              <= 3'd6;
            end else begin
                if (hold != 3'd0)
                    hold <= hold - 3'd1;
                if (mm_ev && error_counter_reg != 8'hFF)
                    error_counter_reg <= error_counter_reg + 8'd1;
                if (mm_ev)
                    sticky_error_reg <= 1'b1;
                else if (clear_sticky)
                    sticky_error_reg <= 1'b0;
            end
        end
    end

    assign prbs_error  = sticky_error_reg;
    assign error_count = error_counter_reg;
    assign synced      = sy_s[1];

endmodule

`default_nettype wire
