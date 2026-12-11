/*
 * SerDes PHY RX FIFO: 4 entries of 8 bits, asynchronous (240 MHz RX write, 24 MHz read), Gray-coded
 * pointers through 2-FF synchronisers. Write-side full and read-side full / empty flags; a write while
 * full is refused and reported as an overflow pulse in the read domain (toggle synchroniser), a read
 * while empty as an underflow pulse.
 */
`default_nettype none
`timescale 1ns / 1ps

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

    output wire       full,       // write domain
    output wire       rd_full,    // read domain (conservative: from the synchronised write pointer)
    output wire       empty,      // read domain
    output wire       overflow,   // read domain: one-cycle pulse per refused write (synchronised)
    output wire       underflow   // read domain: one-cycle pulse per read of an empty FIFO
);
    reg [ADDR_WIDTH:0] wr_ptr_binary, wr_ptr_gray;
    reg [ADDR_WIDTH:0] rd_ptr_binary, rd_ptr_gray;
    reg [ADDR_WIDTH:0] wr_ptr_gray_sync1, wr_ptr_gray_sync2;
    reg [ADDR_WIDTH:0] rd_ptr_gray_sync1, rd_ptr_gray_sync2;
    reg [7:0]          fifo_mem [0:FIFO_DEPTH-1];
    reg                full_flag, empty_flag;
    reg                ovf_tog;               // write domain: toggles on every refused write
    reg  [2:0]         ovf_sync;              // read domain: 2-FF synchroniser + edge detect
    reg                underflow_ev;

    wire wr_fire = wr_enable && wr_valid && !full_flag;
    wire rd_fire = rd_enable && rd_read_enable && !empty_flag;

    wire [ADDR_WIDTH:0] wr_bin_next  = wr_ptr_binary + {{ADDR_WIDTH{1'b0}}, 1'b1};
    wire [ADDR_WIDTH:0] wr_gray_next = wr_bin_next ^ (wr_bin_next >> 1);
    wire [ADDR_WIDTH:0] rd_bin_next  = rd_ptr_binary + {{ADDR_WIDTH{1'b0}}, 1'b1};
    wire [ADDR_WIDTH:0] rd_gray_next = rd_bin_next ^ (rd_bin_next >> 1);

    wire [ADDR_WIDTH:0] rd_full_pat = {~rd_ptr_gray_sync2[ADDR_WIDTH:ADDR_WIDTH-1], rd_ptr_gray_sync2[ADDR_WIDTH-2:0]};
    wire                full_if_wr  = (wr_gray_next == rd_full_pat);
    wire                full_if_no  = (wr_ptr_gray  == rd_full_pat);
    wire [ADDR_WIDTH:0] rd_gray_cmp = rd_fire ? rd_gray_next : rd_ptr_gray;

    always @(posedge wr_clk or negedge wr_rst_n) begin
        if (!wr_rst_n) begin
            wr_ptr_binary     <= {(ADDR_WIDTH+1){1'b0}};
            wr_ptr_gray       <= {(ADDR_WIDTH+1){1'b0}};
            rd_ptr_gray_sync1 <= {(ADDR_WIDTH+1){1'b0}};
            rd_ptr_gray_sync2 <= {(ADDR_WIDTH+1){1'b0}};
            full_flag         <= 1'b0;
            ovf_tog           <= 1'b0;
        end else begin
            rd_ptr_gray_sync1 <= rd_ptr_gray;
            rd_ptr_gray_sync2 <= rd_ptr_gray_sync1;
            if (wr_fire) begin
                wr_ptr_binary <= wr_bin_next;
                wr_ptr_gray   <= wr_gray_next;
            end
            // both outcomes compared in parallel from registers, then selected by the write
            full_flag <= wr_fire ? full_if_wr : full_if_no;
            if (wr_enable && wr_valid && full_flag)
                ovf_tog <= ~ovf_tog;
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
            ovf_sync          <= 3'b000;
            underflow_ev      <= 1'b0;
        end else begin
            wr_ptr_gray_sync1 <= wr_ptr_gray;
            wr_ptr_gray_sync2 <= wr_ptr_gray_sync1;
            if (rd_fire) begin
                rd_ptr_binary <= rd_bin_next;
                rd_ptr_gray   <= rd_gray_next;
            end
            empty_flag   <= (rd_gray_cmp == wr_ptr_gray_sync2);
            ovf_sync     <= {ovf_sync[1:0], ovf_tog};
            underflow_ev <= rd_enable && rd_read_enable && empty_flag;
        end
    end

    assign rd_data   = fifo_mem[rd_ptr_binary[ADDR_WIDTH-1:0]];
    assign rd_valid  = rd_enable && !empty_flag;
    assign full      = full_flag;
    assign rd_full   = (rd_ptr_gray == {~wr_ptr_gray_sync2[ADDR_WIDTH:ADDR_WIDTH-1],
                                         wr_ptr_gray_sync2[ADDR_WIDTH-2:0]});
    assign empty     = empty_flag;
    assign overflow  = ovf_sync[2] ^ ovf_sync[1];
    assign underflow = underflow_ev;

endmodule

`default_nettype wire
