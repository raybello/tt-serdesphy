/*
 * SerDes PHY RX datapath.
 *
 * 240 MHz: the CDR's 0 / 1 / 2 chips per cycle (rx_serial_valid qualifies them) -> one register stage ->
 * framer / Manchester decoder (serdesphy_manchester_decoder: registered byte + valid) -> RX FIFO write
 * and PRBS checker.
 * 24 MHz: RX FIFO read -> word disassembler (RXD nibbles, low first) or, with RX_DATA_SEL=1, the PRBS
 * error count (saturated at 0xF) with RX_VALID = checker synced.
 *
 * Controls from the CSRs (24 MHz levels) are 2-FF synchronised into the 240 MHz domain. Status (24 MHz):
 * FIFO full (read-side view) / empty, sticky overflow / underflow cleared by a STATUS read (an event in
 * the same cycle wins), sticky PRBS_ERR (in the checker).
 */
`default_nettype none

module serdesphy_rx_top (
    input  wire       clk_24m,
    input  wire       clk_240m_rx,
    input  wire       rst_n_24m,
    input  wire       rst_n_240m_rx,

    input  wire       rx_en,
    input  wire       rx_fifo_en,
    input  wire       rx_prbs_chk_en,
    input  wire       rx_align_rst,       // 24 MHz one-cycle pulse (self-clearing CSR bit)
    input  wire       rx_data_sel,

    input  wire       rx_serial_data,
    input  wire       rx_serial_valid,    // 240 MHz domain
    input  wire       rx_serial_data2,
    input  wire [1:0] rx_serial_nbits,
    input  wire       rx_serial_error,

    output wire [3:0] rx_data,
    output wire       rx_valid,

    output wire       rx_fifo_full,
    output wire       rx_fifo_empty,
    output wire       rx_overflow,
    output wire       rx_underflow,
    output wire       rx_active,
    output wire       rx_error,
    output wire       rx_aligned,
    output wire       prbs_err,

    input  wire       clk_240m_rx_en,
    input  wire       status_read_clear
);
    // ---------------- 240 MHz side ----------------
    reg  [1:0] fifo_en_s;
    reg        acc_two, acc_one, acc_d0, acc_d1;
    wire       fifo_wr_en = fifo_en_s[1];

    always @(posedge clk_240m_rx or negedge rst_n_240m_rx) begin
        if (!rst_n_240m_rx) begin
            fifo_en_s <= 2'b00;
            acc_two   <= 1'b0;
            acc_one   <= 1'b0;
            acc_d0    <= 1'b0;
            acc_d1    <= 1'b0;
        end else begin
            fifo_en_s <= {fifo_en_s[0], rx_en && rx_fifo_en};
            acc_two   <= rx_serial_valid && (rx_serial_nbits == 2'd2);
            acc_one   <= rx_serial_valid && (rx_serial_nbits == 2'd1);
            acc_d0    <= rx_serial_data;
            acc_d1    <= rx_serial_data2;
        end
    end

    wire [7:0] dec_data;
    wire       dec_valid;
    serdesphy_manchester_decoder u_manchester_decoder (
        .clk          (clk_240m_rx),
        .rst_n        (rst_n_240m_rx),
        .enable       (1'b1),
        .two          (acc_two),
        .one          (acc_one),
        .d0           (acc_d0),
        .d1           (acc_d1),
        .decoded_data (dec_data),
        .decode_valid (dec_valid)
    );

    // ---------------- RX FIFO (240 MHz write, 24 MHz read) ----------------
    wire [7:0] fifo_head;
    wire       fifo_rd_valid, fifo_pop;
    wire       fifo_full_wr, fifo_full_rd, fifo_empty, fifo_overflow, fifo_underflow;

    serdesphy_rx_fifo u_rx_fifo (
        .wr_clk          (clk_240m_rx),
        .wr_rst_n        (rst_n_240m_rx),
        .wr_enable       (fifo_wr_en),
        .wr_data         (dec_data),
        .wr_valid        (dec_valid),
        .rd_clk          (clk_24m),
        .rd_rst_n        (rst_n_24m),
        .rd_enable       (rx_en && rx_fifo_en),
        .rd_data         (fifo_head),
        .rd_valid        (fifo_rd_valid),
        .rd_read_enable  (fifo_pop),
        .full            (fifo_full_wr),
        .rd_full         (fifo_full_rd),
        .empty           (fifo_empty),
        .overflow        (fifo_overflow),
        .underflow       (fifo_underflow)
    );

    // ---------------- PRBS checker ----------------
    wire [7:0] prbs_error_count;
    wire       prbs_error_wire, prbs_synced;

    serdesphy_prbs_checker u_prbs_checker (
        .clk             (clk_240m_rx),
        .rst_n           (rst_n_240m_rx),
        .clk_24m         (clk_24m),
        .rst_n_24m       (rst_n_24m),
        .enable          (rx_en && rx_prbs_chk_en),
        .reset_counter   (rx_align_rst),
        .reset_alignment (rx_align_rst),
        .clear_sticky    (status_read_clear),
        .received_data   (dec_data),
        .data_valid      (dec_valid),
        .prbs_error      (prbs_error_wire),
        .error_count     (prbs_error_count),
        .synced          (prbs_synced)
    );

    // ---------------- 24 MHz side ----------------
    wire [3:0] dis_nibble;
    wire       dis_valid;

    serdesphy_word_disassembler u_word_disassembler (
        .clk            (clk_24m),
        .rst_n          (rst_n_24m),
        .rx_data_word   (fifo_head),
        .rx_word_valid  (fifo_rd_valid),
        .rx_data_nibble (dis_nibble),
        .rx_valid       (dis_valid),
        .rx_word_ready  (fifo_pop)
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

    assign rx_data       = rx_data_sel ? ((prbs_error_count[7:4] != 4'h0) ? 4'hF : prbs_error_count[3:0])
                                       : dis_nibble;
    assign rx_valid      = rx_data_sel ? prbs_synced : dis_valid;
    assign rx_fifo_full  = fifo_full_rd;
    assign rx_fifo_empty = fifo_empty;
    assign rx_overflow   = overflow_sticky;
    assign rx_underflow  = underflow_sticky;
    assign rx_active     = rx_en;
    assign rx_error      = 1'b0;
    assign rx_aligned    = 1'b0;
    assign prbs_err      = prbs_error_wire;

    wire _unused = &{fifo_full_wr, rx_serial_error, clk_240m_rx_en, 1'b0};

endmodule

`default_nettype wire
