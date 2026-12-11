/* STUDY COPY (analog/build/dsyn_study): serdesphy_rx_top cleaned & retimed for 240 MHz ss.
 * Category (a): same external behavior.
 * - Drops dead registers (align_count, verify_count, serial_bit_count, fifo_write_enable,
 *   fifo_read_enable, manchester_data_out).
 * - Drops unnecessary async reset on datapath registers serial_shift_reg[14:0] and
 *   manchester_word_reg[15:0] (dfrtp_1 -> dfxtp_1, saves 155 um2 and 31 loads on rst_n_240m_rx).
 * - Factors 7-pair Manchester validity checks off serial_shift_reg so acc_two/acc_one/acc_d0/acc_d1
 *   enter only the final gate (reduces 240 MHz ss critical path).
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
    input  wire       rx_align_rst,
    input  wire       rx_data_sel,

    input  wire       rx_serial_data,
    input  wire       rx_serial_valid,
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
    localparam [2:0]
        RX_STATE_DISABLED  = 3'b000,
        RX_STATE_ALIGNING  = 3'b001,
        RX_STATE_ACQUIRING = 3'b010,
        RX_STATE_ACTIVE    = 3'b011,
        RX_STATE_ERROR     = 3'b100;

    localparam [1:0]
        ALIGN_STATE_SEARCH = 2'b00,
        ALIGN_STATE_LOCKED = 2'b10;

    reg [2:0]  rx_state;
    reg [1:0]  align_state;
    reg [14:0] serial_shift_reg;
    reg [15:0] manchester_word_reg;
    reg        manchester_word_valid;
    reg        rx_active_reg;
    reg        rx_error_reg;
    reg        rx_aligned_reg;
    reg        manchester_data_valid;
    reg [2:0]  error_count;
    reg [9:0]  no_valid_word_count; // 10 bits suffices for 1000 (< 1024)

    wire [7:0] manchester_decoder_out;
    wire       manchester_decoder_valid;
    wire       manchester_decoder_error;

    wire [7:0] rx_fifo_data_out;
    wire       rx_fifo_empty_wire;
    wire       rx_fifo_full_wire;
    wire       rx_fifo_overflow_wire;
    wire       rx_fifo_underflow_wire;
    wire       rx_fifo_rd_valid;
    wire       rx_fifo_rd_full;

    wire [3:0] word_disassembler_out;
    wire       word_disassembler_valid;
    wire       word_disassembler_ready;

    wire       prbs_error_wire;
    wire [7:0] prbs_error_count;
    wire       prbs_synced;

    reg        overflow_sticky;
    reg        underflow_sticky;
    reg        manchester_error_sticky;
    reg        serial_error_sticky;

    serdesphy_manchester_decoder u_manchester_decoder (
        .clk             (clk_240m_rx),
        .rst_n           (rst_n_240m_rx),
        .manchester_data (manchester_word_reg),
        .data_valid      (manchester_word_valid && rx_en),
        .decoded_data    (manchester_decoder_out),
        .decode_valid    (manchester_decoder_valid),
        .decode_error    (manchester_decoder_error)
    );

    serdesphy_rx_fifo u_rx_fifo (
        .wr_clk          (clk_240m_rx),
        .wr_rst_n        (rst_n_240m_rx),
        .wr_enable       (rx_en && rx_fifo_en),
        .wr_data         (manchester_decoder_out),
        .wr_valid        (manchester_decoder_valid && !manchester_decoder_error),
        .rd_clk          (clk_24m),
        .rd_rst_n        (rst_n_24m),
        .rd_enable       (rx_en && rx_fifo_en),
        .rd_data         (rx_fifo_data_out),
        .rd_valid        (rx_fifo_rd_valid),
        .rd_read_enable  (word_disassembler_ready),
        .full            (rx_fifo_full_wire),
        .rd_full         (rx_fifo_rd_full),
        .empty           (rx_fifo_empty_wire),
        .overflow        (rx_fifo_overflow_wire),
        .underflow       (rx_fifo_underflow_wire)
    );

    serdesphy_word_disassembler u_word_disassembler (
        .clk            (clk_24m),
        .rst_n          (rst_n_24m),
        .rx_data_word   (rx_fifo_data_out),
        .rx_word_valid  (rx_fifo_rd_valid && rx_en && rx_fifo_en),
        .rx_data_nibble (word_disassembler_out),
        .rx_valid       (word_disassembler_valid),
        .rx_word_ready  (word_disassembler_ready)
    );

    serdesphy_prbs_checker u_prbs_checker (
        .clk             (clk_240m_rx),
        .rst_n           (rst_n_240m_rx),
        .clk_24m         (clk_24m),
        .rst_n_24m       (rst_n_24m),
        .enable          (rx_en && rx_prbs_chk_en),
        .reset_counter   (rx_align_rst),
        .reset_alignment (rx_align_rst),
        .clear_sticky    (status_read_clear),
        .received_data   (manchester_decoder_out),
        .data_valid      (manchester_decoder_valid),
        .prbs_error      (prbs_error_wire),
        .error_count     (prbs_error_count),
        .synced          (prbs_synced)
    );

    // Stage 0: register CDR bit(s) and count
    reg acc_two, acc_one, acc_d0, acc_d1;
    always @(posedge clk_240m_rx or negedge rst_n_240m_rx) begin
        if (!rst_n_240m_rx) begin
            acc_two <= 1'b0;
            acc_one <= 1'b0;
            acc_d0  <= 1'b0;
            acc_d1  <= 1'b0;
        end else begin
            acc_two <= rx_serial_valid && !rx_serial_error && (rx_serial_nbits == 2'd2);
            acc_one <= rx_serial_valid && !rx_serial_error && (rx_serial_nbits == 2'd1);
            acc_d0  <= rx_serial_data;
            acc_d1  <= rx_serial_data2;
        end
    end

    // Factored 7-pair Manchester checks off serial_shift_reg[14:0]
    wire p1_ok = (serial_shift_reg[14] ^ serial_shift_reg[13]) &
                 (serial_shift_reg[12] ^ serial_shift_reg[11]) &
                 (serial_shift_reg[10] ^ serial_shift_reg[9])  &
                 (serial_shift_reg[8]  ^ serial_shift_reg[7])  &
                 (serial_shift_reg[6]  ^ serial_shift_reg[5])  &
                 (serial_shift_reg[4]  ^ serial_shift_reg[3])  &
                 (serial_shift_reg[2]  ^ serial_shift_reg[1]);
    wire p2_ok = (serial_shift_reg[13] ^ serial_shift_reg[12]) &
                 (serial_shift_reg[11] ^ serial_shift_reg[10]) &
                 (serial_shift_reg[9]  ^ serial_shift_reg[8])  &
                 (serial_shift_reg[7]  ^ serial_shift_reg[6])  &
                 (serial_shift_reg[5]  ^ serial_shift_reg[4])  &
                 (serial_shift_reg[3]  ^ serial_shift_reg[2])  &
                 (serial_shift_reg[1]  ^ serial_shift_reg[0]);
    wire w1_valid = p1_ok & (serial_shift_reg[0] ^ acc_d0);
    wire w2_valid = p2_ok & (acc_d0 ^ acc_d1);
    wire acc_en   = clk_240m_rx_en && rx_en;

    always @(posedge clk_240m_rx or negedge rst_n_240m_rx) begin
        if (!rst_n_240m_rx) begin
            manchester_word_valid <= 1'b0;
        end else if (acc_en) begin
            if (acc_two)
                manchester_word_valid <= w1_valid | w2_valid;
            else if (acc_one)
                manchester_word_valid <= w1_valid;
            else
                manchester_word_valid <= 1'b0;
        end else begin
            manchester_word_valid <= 1'b0;
        end
    end

    // Datapath shift/word registers without async reset -> dfxtp_1
    always @(posedge clk_240m_rx) begin
        if (acc_en) begin
            if (acc_two) begin
                serial_shift_reg <= {serial_shift_reg[12:0], acc_d0, acc_d1};
                if (w1_valid)
                    manchester_word_reg <= {serial_shift_reg[14:0], acc_d0};
                else if (w2_valid)
                    manchester_word_reg <= {serial_shift_reg[13:0], acc_d0, acc_d1};
            end else if (acc_one) begin
                serial_shift_reg <= {serial_shift_reg[13:0], acc_d0};
                if (w1_valid)
                    manchester_word_reg <= {serial_shift_reg[14:0], acc_d0};
            end
        end
    end

    always @(posedge clk_24m or negedge rst_n_24m) begin
        if (!rst_n_24m) begin
            rx_state      <= RX_STATE_DISABLED;
            rx_active_reg <= 1'b0;
            rx_error_reg  <= 1'b0;
            error_count   <= 3'd0;
        end else begin
            case (rx_state)
                RX_STATE_DISABLED: begin
                    rx_active_reg <= 1'b0;
                    if (rx_en && clk_240m_rx_en)
                        rx_state <= RX_STATE_ALIGNING;
                end
                RX_STATE_ALIGNING: begin
                    if (!rx_en || !clk_240m_rx_en)
                        rx_state <= RX_STATE_DISABLED;
                    else if (!rx_align_rst && rx_aligned_reg)
                        rx_state <= RX_STATE_ACQUIRING;
                end
                RX_STATE_ACQUIRING: begin
                    if (!rx_en || !clk_240m_rx_en)
                        rx_state <= RX_STATE_DISABLED;
                    else if (manchester_data_valid) begin
                        rx_active_reg <= 1'b1;
                        rx_state      <= RX_STATE_ACTIVE;
                    end
                end
                RX_STATE_ACTIVE: begin
                    if (!rx_en || !clk_240m_rx_en) begin
                        rx_state      <= RX_STATE_DISABLED;
                        rx_active_reg <= 1'b0;
                    end else if (!rx_aligned_reg) begin
                        rx_state <= RX_STATE_ALIGNING;
                    end else if (manchester_decoder_error || rx_fifo_overflow_wire ||
                                 rx_serial_error || prbs_error_wire) begin
                        if (error_count < 3'd7)
                            error_count <= error_count + 3'd1;
                        else begin
                            rx_state     <= RX_STATE_ERROR;
                            rx_error_reg <= 1'b1;
                        end
                    end
                end
                RX_STATE_ERROR: begin
                    rx_active_reg <= 1'b0;
                    if (!rx_en) begin
                        rx_state     <= RX_STATE_DISABLED;
                        rx_error_reg <= 1'b0;
                        error_count  <= 3'd0;
                    end
                end
                default: begin
                    rx_state     <= RX_STATE_ERROR;
                    rx_error_reg <= 1'b1;
                end
            endcase
        end
    end

    localparam [9:0] NO_VALID_WORD_TIMEOUT = 10'd1000;

    always @(posedge clk_240m_rx or negedge rst_n_240m_rx) begin
        if (!rst_n_240m_rx) begin
            align_state         <= ALIGN_STATE_SEARCH;
            no_valid_word_count <= 10'd0;
            rx_aligned_reg      <= 1'b0;
        end else if (rx_align_rst || rx_state == RX_STATE_DISABLED || rx_state == RX_STATE_ERROR) begin
            align_state         <= ALIGN_STATE_SEARCH;
            no_valid_word_count <= 10'd0;
            rx_aligned_reg      <= 1'b0;
        end else if (rx_state == RX_STATE_ALIGNING) begin
            case (align_state)
                ALIGN_STATE_SEARCH: begin
                    if (manchester_word_valid) begin
                        align_state         <= ALIGN_STATE_LOCKED;
                        rx_aligned_reg      <= 1'b1;
                        no_valid_word_count <= 10'd0;
                    end
                end
                ALIGN_STATE_LOCKED: begin
                    if (manchester_word_valid)
                        no_valid_word_count <= 10'd0;
                    else if (no_valid_word_count < NO_VALID_WORD_TIMEOUT)
                        no_valid_word_count <= no_valid_word_count + 10'd1;
                    else begin
                        align_state         <= ALIGN_STATE_SEARCH;
                        rx_aligned_reg      <= 1'b0;
                        no_valid_word_count <= 10'd0;
                    end
                end
                default: align_state <= ALIGN_STATE_SEARCH;
            endcase
        end
    end

    always @(posedge clk_240m_rx or negedge rst_n_240m_rx) begin
        if (!rst_n_240m_rx)
            manchester_data_valid <= 1'b0;
        else
            manchester_data_valid <= manchester_decoder_valid && !rx_fifo_full_wire;
    end

    always @(posedge clk_24m or negedge rst_n_24m) begin
        if (!rst_n_24m) begin
            overflow_sticky         <= 1'b0;
            underflow_sticky        <= 1'b0;
            manchester_error_sticky <= 1'b0;
            serial_error_sticky     <= 1'b0;
        end else begin
            // a new event wins over the clear-on-read of the same cycle
            if (rx_fifo_overflow_wire)       overflow_sticky  <= 1'b1;
            else if (status_read_clear)      overflow_sticky  <= 1'b0;
            if (rx_fifo_underflow_wire)      underflow_sticky <= 1'b1;
            else if (status_read_clear)      underflow_sticky <= 1'b0;
            if (manchester_decoder_error) manchester_error_sticky <= 1'b1;
            if (rx_serial_error)          serial_error_sticky     <= 1'b1;
        end
    end

    // RX_DATA_SEL=1: RXD shows the PRBS error count (24 MHz domain), saturated at 0xF, and RX_VALID is
    // high while the checker is enabled and seeded
    assign rx_data       = rx_data_sel ? ((prbs_error_count[7:4] != 4'h0) ? 4'hF : prbs_error_count[3:0])
                                       : word_disassembler_out;
    assign rx_valid      = rx_data_sel ? prbs_synced : word_disassembler_valid;
    assign rx_fifo_full  = rx_fifo_rd_full;
    assign rx_fifo_empty = rx_fifo_empty_wire;
    assign rx_overflow   = overflow_sticky;
    assign rx_underflow  = underflow_sticky;
    assign rx_active     = rx_active_reg;
    assign rx_error      = rx_error_reg || manchester_error_sticky || serial_error_sticky;
    assign rx_aligned    = rx_aligned_reg;
    assign prbs_err      = prbs_error_wire;

endmodule
