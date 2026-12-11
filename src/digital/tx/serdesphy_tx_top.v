/* STUDY COPY (analog/build/dsyn_study): serdesphy_tx_top with fast 240 MHz serializer control.
 * Category (a): exact same TX datapath behavior.
 * - Replaces 5-bit serial_bit_count zero-check with 4-bit counter + registered serial_busy flag
 *   (fixes -2.63 ns sta_ss / -2.26 ns signoff ss critical path serial_bit_count -> serial_shift_reg).
 * - Drops async reset on serial_shift_reg[14:0] (dfrtp_1 -> dfxtp_1).
 * - Removes unused dead registers.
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

    input  wire       clk_240m_tx_en,
    input  wire       status_read_clear
);
    localparam [2:0]
        TX_STATE_DISABLED  = 3'b000,
        TX_STATE_IDLE      = 3'b001,
        TX_STATE_STARTING  = 3'b010,
        TX_STATE_ACTIVE    = 3'b011,
        TX_STATE_STOPPING  = 3'b100,
        TX_STATE_ERROR     = 3'b101;

    reg [2:0]  tx_state;
    reg [14:0] serial_shift_reg;
    reg [3:0]  serial_bit_count;
    reg        serial_busy;
    reg        tx_serial_data_reg;
    reg        tx_serial_valid_reg;
    reg        tx_idle_pattern_reg;
    reg        tx_active_reg;
    reg        tx_error_reg;
    reg [2:0]  error_count;

    wire [7:0]  word_assembler_out;
    wire        word_assembler_valid;
    wire        word_assembler_ready;

    wire [7:0]  tx_fifo_data_out;
    wire        tx_fifo_empty_wire;
    wire        tx_fifo_full_wire;
    wire        tx_fifo_overflow_wire;
    wire        tx_fifo_underflow_wire;
    wire        fifo_read_valid;

    wire [7:0]  prbs_data_out;
    wire        prbs_data_valid;

    wire [7:0]  tx_mux_data_out;
    wire        tx_mux_data_valid;
    wire        mux_fifo_ready;
    wire        mux_prbs_ready;

    wire [15:0] manchester_encoder_out;
    wire        manchester_encoder_valid;
    wire        manchester_encoder_tog;

    reg         overflow_sticky;
    reg         underflow_sticky;

    serdesphy_word_assembler u_word_assembler (
        .clk            (clk_24m),
        .rst_n          (rst_n_24m),
        .tx_data_nibble (tx_data),
        .tx_valid       (tx_valid && tx_en && tx_fifo_en),
        .tx_data_word   (word_assembler_out),
        .tx_word_valid  (word_assembler_valid),
        .tx_word_ready  (word_assembler_ready)
    );

    serdesphy_tx_fifo u_tx_fifo (
        .clk          (clk_24m),
        .rst_n        (rst_n_24m),
        .enable       (tx_en && tx_fifo_en),
        .write_enable (1'b1),
        .read_enable  (mux_fifo_ready),
        .data_in      (word_assembler_out),
        .write_valid  (word_assembler_valid),
        .data_out     (tx_fifo_data_out),
        .read_valid   (fifo_read_valid),
        .full         (tx_fifo_full_wire),
        .empty        (tx_fifo_empty_wire),
        .overflow     (tx_fifo_overflow_wire),
        .underflow    (tx_fifo_underflow_wire)
    );

    serdesphy_prbs_generator u_prbs_generator (
        .clk           (clk_24m),
        .rst_n         (rst_n_24m),
        .enable        (tx_en && tx_prbs_en),
        .reset_pattern (1'b0),
        .prbs_data     (prbs_data_out),
        .prbs_valid    (prbs_data_valid),
        .prbs_ready    (mux_prbs_ready)
    );

    serdesphy_tx_data_mux u_tx_data_mux (
        .clk          (clk_24m),
        .rst_n        (rst_n_24m),
        .enable       (tx_en),
        .tx_idle      (tx_idle),
        .tx_data_sel  (tx_data_sel),
        .fifo_data    (tx_fifo_data_out),
        .fifo_valid   (fifo_read_valid),
        .fifo_ready   (mux_fifo_ready),
        .prbs_data    (prbs_data_out),
        .prbs_valid   (prbs_data_valid),
        .prbs_ready   (mux_prbs_ready),
        .mux_data     (tx_mux_data_out),
        .mux_valid    (tx_mux_data_valid),
        .mux_ready    (1'b1)
    );

    serdesphy_manchester_encoder u_manchester_encoder (
        .clk             (clk_24m),
        .rst_n           (rst_n_24m),
        .data_in         (tx_mux_data_out),
        .data_valid      (tx_mux_data_valid),
        .manchester_data (manchester_encoder_out),
        .manchester_valid(manchester_encoder_valid),
        .manchester_tog  (manchester_encoder_tog),
        .serializer_ready(1'b1)
    );

    always @(posedge clk_24m or negedge rst_n_24m) begin
        if (!rst_n_24m) begin
            tx_state      <= TX_STATE_DISABLED;
            tx_active_reg <= 1'b0;
            tx_error_reg  <= 1'b0;
            error_count   <= 3'd0;
        end else begin
            case (tx_state)
                TX_STATE_DISABLED: begin
                    tx_active_reg <= 1'b0;
                    if (tx_en && clk_240m_tx_en)
                        tx_state <= TX_STATE_IDLE;
                end
                TX_STATE_IDLE: begin
                    if (!tx_en || !clk_240m_tx_en)
                        tx_state <= TX_STATE_DISABLED;
                    else if (tx_idle)
                        tx_active_reg <= 1'b0;
                    else if ((tx_fifo_en && word_assembler_valid) ||
                             (tx_prbs_en && prbs_data_valid))
                        tx_state <= TX_STATE_STARTING;
                end
                TX_STATE_STARTING: begin
                    tx_active_reg <= 1'b1;
                    if (manchester_encoder_valid)
                        tx_state <= TX_STATE_ACTIVE;
                end
                TX_STATE_ACTIVE: begin
                    if (!tx_en || !clk_240m_tx_en)
                        tx_state <= TX_STATE_STOPPING;
                    else if (tx_idle)
                        tx_state <= TX_STATE_IDLE;
                    else if (tx_fifo_underflow_wire) begin
                        if (error_count < 3'd7)
                            error_count <= error_count + 3'd1;
                        else begin
                            tx_state     <= TX_STATE_ERROR;
                            tx_error_reg <= 1'b1;
                        end
                    end
                end
                TX_STATE_STOPPING: begin
                    if (!manchester_encoder_valid) begin
                        tx_active_reg <= 1'b0;
                        tx_state      <= TX_STATE_DISABLED;
                    end
                end
                TX_STATE_ERROR: begin
                    tx_active_reg <= 1'b0;
                    if (!tx_en) begin
                        tx_state     <= TX_STATE_DISABLED;
                        tx_error_reg <= 1'b0;
                        error_count  <= 3'd0;
                    end
                end
                default: begin
                    tx_state     <= TX_STATE_ERROR;
                    tx_error_reg <= 1'b1;
                end
            endcase
        end
    end

    always @(posedge clk_24m or negedge rst_n_24m) begin
        if (!rst_n_24m) begin
            overflow_sticky  <= 1'b0;
            underflow_sticky <= 1'b0;
        end else begin
            // a new event wins over the clear-on-read of the same cycle
            if (tx_fifo_overflow_wire)       overflow_sticky  <= 1'b1;
            else if (status_read_clear)      overflow_sticky  <= 1'b0;
            if (tx_fifo_underflow_wire)      underflow_sticky <= 1'b1;
            else if (status_read_clear)      underflow_sticky <= 1'b0;
        end
    end

    // ---- 24 -> 240 MHz crossing. The encoder holds its word (data_reg) for >= 3 reference cycles and
    // flips manchester_tog when it loads one; the toggle goes through a 2-FF synchroniser and its edge
    // loads the serializer, by which time the word has been stable for >= 2 PLL cycles. TX_IDLE and the
    // PLL-lock enable are quasi-static levels, synchronised the same way.
    reg [2:0] wtog_s;
    reg [1:0] idle_s, en_s;
    wire      word_new  = wtog_s[2] ^ wtog_s[1];
    wire      idle_240  = idle_s[1];
    wire      run_240   = en_s[1];

    always @(posedge clk_240m_tx or negedge rst_n_240m_tx) begin
        if (!rst_n_240m_tx) begin
            wtog_s <= 3'b000;
            idle_s <= 2'b11;
            en_s   <= 2'b00;
        end else begin
            wtog_s <= {wtog_s[1:0], manchester_encoder_tog};
            idle_s <= {idle_s[0], tx_idle};
            en_s   <= {en_s[0], clk_240m_tx_en};
        end
    end

    // 240 MHz serializer: registered serial_busy eliminates 5-bit comparator on shift-reg mux
    always @(posedge clk_240m_tx or negedge rst_n_240m_tx) begin
        if (!rst_n_240m_tx) begin
            serial_bit_count    <= 4'd0;
            serial_busy         <= 1'b0;
            tx_serial_data_reg  <= 1'b0;
            tx_serial_valid_reg <= 1'b0;
            tx_idle_pattern_reg <= 1'b1;
        end else if (run_240) begin
            if (idle_240) begin
                tx_serial_data_reg  <= 1'b0;
                tx_serial_valid_reg <= 1'b0;
                tx_idle_pattern_reg <= 1'b1;
            end else if (!serial_busy && word_new) begin
                serial_bit_count    <= 4'd14; // 15 remaining bits: counts 14 down to 0
                serial_busy         <= 1'b1;
                tx_serial_data_reg  <= manchester_encoder_out[15];
                tx_serial_valid_reg <= 1'b1;
                tx_idle_pattern_reg <= 1'b0;
            end else if (serial_busy) begin
                serial_bit_count    <= serial_bit_count - 4'd1;
                serial_busy         <= (serial_bit_count != 4'd0);
                tx_serial_data_reg  <= serial_shift_reg[14];
                tx_serial_valid_reg <= 1'b1;
                tx_idle_pattern_reg <= 1'b0;
            end else begin
                tx_serial_data_reg  <= 1'b0;
                tx_serial_valid_reg <= 1'b0;
                tx_idle_pattern_reg <= 1'b0;
            end
        end else begin
            tx_serial_data_reg  <= 1'b0;
            tx_serial_valid_reg <= 1'b0;
            tx_idle_pattern_reg <= 1'b0;
        end
    end

    // Datapath shift register without async reset -> dfxtp_1
    always @(posedge clk_240m_tx) begin
        if (run_240 && !idle_240) begin
            if (!serial_busy && word_new)
                serial_shift_reg <= manchester_encoder_out[14:0];
            else if (serial_busy)
                serial_shift_reg <= {serial_shift_reg[13:0], 1'b0};
        end
    end

    assign tx_serial_data  = tx_serial_data_reg;
    assign tx_serial_valid = tx_serial_valid_reg;
    assign tx_idle_pattern = tx_idle_pattern_reg;
    assign tx_fifo_full    = tx_fifo_full_wire;
    assign tx_fifo_empty   = tx_fifo_empty_wire;
    assign tx_overflow     = overflow_sticky;
    assign tx_underflow    = underflow_sticky;
    assign tx_active       = tx_active_reg;
    assign tx_error        = tx_error_reg;

endmodule
