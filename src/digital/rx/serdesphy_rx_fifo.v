/* STUDY COPY (analog/build/dsyn_study): 4-deep RX FIFO with direct Gray-code full check.
 * Category (b): changes FIFO depth from 8 to 4 (visible to software/burst tolerance).
 */
`default_nettype none

module serdesphy_rx_fifo #(
    parameter FIFO_DEPTH = 4,
    parameter ADDR_WIDTH = 2
) (
    input  wire       wr_clk,
    input  wire       wr_rst_n,
    input  wire       wr_enable,
    input  wire [7:0] wr_data,
    input  wire       wr_valid,

    input  wire       rd_clk,
    input  wire       rd_rst_n,
    input  wire       rd_enable,
    output wire [7:0] rd_data,
    output wire       rd_valid,
    input  wire       rd_read_enable,

    output wire       full,
    output wire       empty,
    output wire       overflow,
    output wire       underflow
);
    reg [ADDR_WIDTH:0] wr_ptr_binary, wr_ptr_gray;
    reg [ADDR_WIDTH:0] rd_ptr_binary, rd_ptr_gray;
    reg [ADDR_WIDTH:0] wr_ptr_gray_sync1, wr_ptr_gray_sync2;
    reg [ADDR_WIDTH:0] rd_ptr_gray_sync1, rd_ptr_gray_sync2;
    reg [7:0]          fifo_mem [0:FIFO_DEPTH-1];
    reg                full_flag, empty_flag;
    reg                overflow_flag, underflow_flag;

    wire wr_fire = wr_enable && wr_valid && !full_flag;
    wire rd_fire = rd_enable && rd_read_enable && !empty_flag;

    wire [ADDR_WIDTH:0] wr_bin_next  = wr_ptr_binary + {{ADDR_WIDTH{1'b0}}, 1'b1};
    wire [ADDR_WIDTH:0] wr_gray_next = wr_bin_next ^ (wr_bin_next >> 1);
    wire [ADDR_WIDTH:0] rd_bin_next  = rd_ptr_binary + {{ADDR_WIDTH{1'b0}}, 1'b1};
    wire [ADDR_WIDTH:0] rd_gray_next = rd_bin_next ^ (rd_bin_next >> 1);

    wire [ADDR_WIDTH:0] wr_gray_cmp = wr_fire ? wr_gray_next : wr_ptr_gray;
    wire [ADDR_WIDTH:0] rd_gray_cmp = rd_fire ? rd_gray_next : rd_ptr_gray;

    always @(posedge wr_clk or negedge wr_rst_n) begin
        if (!wr_rst_n) begin
            wr_ptr_binary     <= {(ADDR_WIDTH+1){1'b0}};
            wr_ptr_gray       <= {(ADDR_WIDTH+1){1'b0}};
            rd_ptr_gray_sync1 <= {(ADDR_WIDTH+1){1'b0}};
            rd_ptr_gray_sync2 <= {(ADDR_WIDTH+1){1'b0}};
            full_flag         <= 1'b0;
            overflow_flag     <= 1'b0;
        end else begin
            rd_ptr_gray_sync1 <= rd_ptr_gray;
            rd_ptr_gray_sync2 <= rd_ptr_gray_sync1;
            if (wr_fire) begin
                wr_ptr_binary <= wr_bin_next;
                wr_ptr_gray   <= wr_gray_next;
            end
            full_flag <= (wr_gray_cmp == {~rd_ptr_gray_sync2[ADDR_WIDTH:ADDR_WIDTH-1],
                                           rd_ptr_gray_sync2[ADDR_WIDTH-2:0]});
            if (wr_valid && full_flag)
                overflow_flag <= 1'b1;
        end
    end

    always @(posedge wr_clk) begin
        if (wr_fire)
            fifo_mem[wr_ptr_binary[ADDR_WIDTH-1:0]] <= wr_data;
    end

    always @(posedge rd_clk or negedge rd_rst_n) begin
        if (!rd_rst_n) begin
            rd_ptr_binary     <= {(ADDR_WIDTH+1){1'b0}};
            rd_ptr_gray       <= {(ADDR_WIDTH+1){1'b0}};
            wr_ptr_gray_sync1 <= {(ADDR_WIDTH+1){1'b0}};
            wr_ptr_gray_sync2 <= {(ADDR_WIDTH+1){1'b0}};
            empty_flag        <= 1'b1;
            underflow_flag    <= 1'b0;
        end else begin
            wr_ptr_gray_sync1 <= wr_ptr_gray;
            wr_ptr_gray_sync2 <= wr_ptr_gray_sync1;
            if (rd_fire) begin
                rd_ptr_binary <= rd_bin_next;
                rd_ptr_gray   <= rd_gray_next;
            end
            empty_flag <= (rd_gray_cmp == wr_ptr_gray_sync2);
            if (rd_read_enable && empty_flag)
                underflow_flag <= 1'b1;
        end
    end

    assign rd_data   = fifo_mem[rd_ptr_binary[ADDR_WIDTH-1:0]];
    assign rd_valid  = rd_enable && !empty_flag;
    assign full      = full_flag;
    assign empty     = empty_flag;
    assign overflow  = overflow_flag;
    assign underflow = underflow_flag;

endmodule
