/* STUDY COPY (analog/build/dsyn_study): 4-deep TX FIFO (was 8-deep).
 * Category (b): changes FIFO depth from 8 to 4 (visible to software/burst tolerance).
 */
`default_nettype none

module serdesphy_tx_fifo #(
    parameter FIFO_DEPTH = 4,
    parameter ADDR_WIDTH = 2
) (
    input  wire       clk,
    input  wire       rst_n,
    input  wire       enable,
    input  wire       write_enable,
    input  wire       read_enable,
    input  wire [7:0] data_in,
    input  wire       write_valid,
    output wire [7:0] data_out,
    output wire       read_valid,
    output wire       full,
    output wire       empty,
    output wire       overflow,
    output wire       underflow
);
    reg [ADDR_WIDTH:0] write_ptr;
    reg [ADDR_WIDTH:0] read_ptr;
    reg [7:0]          fifo_mem [0:FIFO_DEPTH-1];
    reg                full_flag;
    reg                empty_flag;
    reg                overflow_flag;
    reg                underflow_flag;

    wire wr_fire = enable && write_enable && write_valid && !full_flag;
    wire rd_fire = enable && read_enable && !empty_flag;

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n)
            write_ptr <= {(ADDR_WIDTH+1){1'b0}};
        else if (wr_fire)
            write_ptr <= write_ptr + {{ADDR_WIDTH{1'b0}}, 1'b1};
    end

    always @(posedge clk) begin
        if (wr_fire)
            fifo_mem[write_ptr[ADDR_WIDTH-1:0]] <= data_in;
    end

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n)
            read_ptr <= {(ADDR_WIDTH+1){1'b0}};
        else if (rd_fire)
            read_ptr <= read_ptr + {{ADDR_WIDTH{1'b0}}, 1'b1};
    end

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            full_flag      <= 1'b0;
            empty_flag     <= 1'b1;
            overflow_flag  <= 1'b0;
            underflow_flag <= 1'b0;
        end else if (enable) begin
            full_flag  <= (write_ptr[ADDR_WIDTH] != read_ptr[ADDR_WIDTH]) &&
                          (write_ptr[ADDR_WIDTH-1:0] == read_ptr[ADDR_WIDTH-1:0]);
            empty_flag <= (write_ptr == read_ptr);
            if (write_enable && write_valid && full_flag) overflow_flag  <= 1'b1;
            if (read_enable && empty_flag)                underflow_flag <= 1'b1;
        end
    end

    assign data_out   = fifo_mem[read_ptr[ADDR_WIDTH-1:0]];
    assign read_valid = enable && !empty_flag;
    assign full       = full_flag;
    assign empty      = empty_flag;
    assign overflow   = overflow_flag;
    assign underflow  = underflow_flag;

endmodule
