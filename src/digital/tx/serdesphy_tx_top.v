/*
 * SerDes PHY TX datapath.
 *
 * 24 MHz: word assembler (nibbles -> bytes) -> 4-deep TX FIFO -> word stage (FIFO or PRBS-7 source,
 * paced at one word per 3 cycles) -> word_data + word_tog.
 * 240 MHz: word_tog through a 2-FF synchroniser; on its edge the serializer sends a start chip (1) and
 * then the Manchester-coded word (0 -> 10, 1 -> 01, MSB first), one chip per cycle: 17 chips per word.
 * Between words the line is low (>= 13 chips), so every word starts with the 0 -> 1 preamble the
 * receiver frames on (serdesphy_manchester_decoder).
 *
 * Status (24 MHz): FIFO full / empty, sticky overflow / underflow (cleared by a STATUS read; an event in
 * the same cycle wins).
 */
`default_nettype none

module serdesphy_tx_top (
    input  wire       clk_24m,
    input  wire       clk_240m_tx,
    input  wire       rst_n_24m,
    input  wire       rst_n_240m_tx,

    input  wire       tx_en,
    input  wire       tx_fifo_en,
    input  wire       tx_prbs_en,
    input  wire       tx_idle,
    input  wire       tx_data_sel,

    input  wire [3:0] tx_data,
    input  wire       tx_valid,

    output wire       tx_serial_data,
    output wire       tx_serial_valid,
    output wire       tx_idle_pattern,

    output wire       tx_fifo_full,
    output wire       tx_fifo_empty,
    output wire       tx_overflow,
    output wire       tx_underflow,
    output wire       tx_active,
    output wire       tx_error,

    input  wire       clk_240m_tx_en,     // PLL locked (24 MHz level)
    input  wire       status_read_clear
);
    // ---------------- 24 MHz side ----------------
    wire [7:0] asm_word;
    wire       asm_valid;
    wire [7:0] fifo_head;
    wire       fifo_valid, fifo_pop;
    wire       fifo_full, fifo_empty, fifo_overflow, fifo_underflow;
    wire [7:0] prbs_data;
    wire       prbs_valid, prbs_ready;
    wire [7:0] word_data;
    wire       word_tog, word_load;
    wire       tx_run = tx_en && clk_240m_tx_en;

    serdesphy_word_assembler u_word_assembler (
        .clk            (clk_24m),
        .rst_n          (rst_n_24m),
        .enable         (tx_en && tx_fifo_en),
        .tx_data_nibble (tx_data),
        .tx_valid       (tx_valid),
        .tx_data_word   (asm_word),
        .tx_word_valid  (asm_valid)
    );

    serdesphy_tx_fifo u_tx_fifo (
        .clk          (clk_24m),
        .rst_n        (rst_n_24m),
        .enable       (tx_en && tx_fifo_en),
        .write_enable (1'b1),
        .read_enable  (fifo_pop),
        .data_in      (asm_word),
        .write_valid  (asm_valid),
        .data_out     (fifo_head),
        .read_valid   (fifo_valid),
        .full         (fifo_full),
        .empty        (fifo_empty),
        .overflow     (fifo_overflow),
        .underflow    (fifo_underflow)
    );

    serdesphy_prbs_generator u_prbs_generator (
        .clk           (clk_24m),
        .rst_n         (rst_n_24m),
        .enable        (tx_en && tx_prbs_en),
        .reset_pattern (1'b0),
        .prbs_data     (prbs_data),
        .prbs_valid    (prbs_valid),
        .prbs_ready    (prbs_ready)
    );

    serdesphy_tx_word u_tx_word (
        .clk         (clk_24m),
        .rst_n       (rst_n_24m),
        .enable      (tx_run),
        .tx_idle     (tx_idle),
        .tx_data_sel (tx_data_sel),
        .fifo_data   (fifo_head),
        .fifo_valid  (fifo_valid),
        .fifo_pop    (fifo_pop),
        .prbs_data   (prbs_data),
        .prbs_valid  (prbs_valid),
        .prbs_ready  (prbs_ready),
        .word_data   (word_data),
        .word_tog    (word_tog),
        .word_load   (word_load)
    );

    reg overflow_sticky, underflow_sticky;
    always @(posedge clk_24m or negedge rst_n_24m) begin
        if (!rst_n_24m) begin
            overflow_sticky  <= 1'b0;
            underflow_sticky <= 1'b0;
        end else begin
            if (fifo_overflow)          overflow_sticky  <= 1'b1;
            else if (status_read_clear) overflow_sticky  <= 1'b0;
            if (fifo_underflow)         underflow_sticky <= 1'b1;
            else if (status_read_clear) underflow_sticky <= 1'b0;
        end
    end

    // ---------------- 24 -> 240 MHz crossing ----------------
    // word_data is held >= 3 reference cycles; its toggle reaches the serializer through 2 flops, so the
    // word has been stable >= 2 PLL cycles when it is loaded. The PLL-lock enable is a quasi-static
    // level, synchronised the same way.
    reg [2:0] wtog_s;
    reg [1:0] en_s;
    wire      word_new = wtog_s[2] ^ wtog_s[1];
    wire      run_240  = en_s[1];

    // ---------------- 240 MHz serializer ----------------
    reg [15:0] serial_shift_reg;     // the 16 Manchester chips after the start chip
    reg [3:0]  serial_bit_count;
    reg        serial_busy;
    reg        tx_serial_data_reg;

    wire [15:0] manchester = {~word_data[7], word_data[7], ~word_data[6], word_data[6],
                              ~word_data[5], word_data[5], ~word_data[4], word_data[4],
                              ~word_data[3], word_data[3], ~word_data[2], word_data[2],
                              ~word_data[1], word_data[1], ~word_data[0], word_data[0]};
    wire        load = run_240 && !serial_busy && word_new;

    always @(posedge clk_240m_tx or negedge rst_n_240m_tx) begin
        if (!rst_n_240m_tx) begin
            wtog_s             <= 3'b000;
            en_s               <= 2'b00;
            serial_bit_count   <= 4'd0;
            serial_busy        <= 1'b0;
            tx_serial_data_reg <= 1'b0;
        end else begin
            wtog_s <= {wtog_s[1:0], word_tog};
            en_s   <= {en_s[0], clk_240m_tx_en};
            if (!run_240) begin
                serial_busy        <= 1'b0;
                tx_serial_data_reg <= 1'b0;
            end else if (load) begin
                serial_bit_count   <= 4'd15;          // 16 chips left after the start chip
                serial_busy        <= 1'b1;
                tx_serial_data_reg <= 1'b1;           // start chip
            end else if (serial_busy) begin
                serial_bit_count   <= serial_bit_count - 4'd1;
                serial_busy        <= (serial_bit_count != 4'd0);
                tx_serial_data_reg <= serial_shift_reg[15];
            end else begin
                tx_serial_data_reg <= 1'b0;
            end
        end
    end

    // datapath shift register: no reset (only read while serial_busy)
    always @(posedge clk_240m_tx) begin
        if (load)
            serial_shift_reg <= manchester;
        else if (serial_busy)
            serial_shift_reg <= {serial_shift_reg[14:0], 1'b0};
    end

    assign tx_serial_data  = tx_serial_data_reg;
    assign tx_serial_valid = serial_busy;
    assign tx_idle_pattern = !serial_busy;
    assign tx_fifo_full    = fifo_full;
    assign tx_fifo_empty   = fifo_empty;
    assign tx_overflow     = overflow_sticky;
    assign tx_underflow    = underflow_sticky;
    assign tx_active       = tx_run;
    assign tx_error        = 1'b0;

    wire _unused = &{word_load, 1'b0};

endmodule

`default_nettype wire
