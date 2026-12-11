/* STUDY COPY (analog/build/dsyn_study): serdesphy_registerInterface with combinational read mux.
 * Category (a): exact same register map, reset values, and reserved-bit masking; drops the
 * redundant 8-bit registered dataOut (serialInterface latches dataIn into its shift register).
 */
`default_nettype none
`timescale 1ns / 1ps

module serdesphy_registerInterface (
    input  wire        clk,
    input  wire        rst_n,
    input  wire [7:0]  addr,
    input  wire [7:0]  dataIn,
    input  wire        writeEn,
    output reg  [7:0]  dataOut,

    output reg  [7:0]  reg_phy_enable,
    output reg  [7:0]  reg_tx_config,
    output reg  [7:0]  reg_rx_config,
    output reg  [7:0]  reg_data_select,
    output reg  [7:0]  reg_pll_config,
    output reg  [7:0]  reg_cdr_config,
    input  wire [7:0]  reg_status,
    output reg  [7:0]  reg_debug_enable,
    output reg  [7:0]  reg_ana_config,

    output reg         reg_write_strobe,
    output reg  [7:0]  reg_write_addr
);
    always @(*) begin
        case (addr[4:0])                     // addr[4]: out of range (>= 0x10), reads 0
            5'h00: dataOut = reg_phy_enable;
            5'h01: dataOut = reg_tx_config;
            5'h02: dataOut = reg_rx_config;
            5'h03: dataOut = reg_data_select;
            5'h04: dataOut = reg_pll_config;
            5'h05: dataOut = reg_cdr_config;
            5'h06: dataOut = reg_status;
            5'h07: dataOut = reg_debug_enable;
            5'h08: dataOut = reg_ana_config;
            default: dataOut = 8'h00;
        endcase
    end

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            reg_phy_enable   <= 8'h02;
            reg_tx_config    <= 8'h00;
            reg_rx_config    <= 8'h00;
            reg_data_select  <= 8'h00;
            reg_pll_config   <= 8'h68;
            reg_cdr_config   <= 8'h14;
            reg_debug_enable <= 8'h00;
            reg_ana_config   <= 8'h42;
            reg_write_strobe <= 1'b0;
            reg_write_addr   <= 8'h00;
        end else begin
            reg_write_strobe <= 1'b0;
            reg_rx_config[3] <= 1'b0;            // RX_ALIGN_RST: self-clearing (a one-cycle pulse per write of 1)
            if (writeEn) begin
                reg_write_strobe <= 1'b1;
                reg_write_addr   <= addr;
                case (addr[4:0])
                    5'h00: reg_phy_enable   <= {6'h00, dataIn[1:0]};
                    5'h01: reg_tx_config    <= {4'h0,  dataIn[3:0]};
                    5'h02: reg_rx_config    <= {4'h0,  dataIn[3:0]};
                    5'h03: reg_data_select  <= {6'h00, dataIn[1:0]};
                    5'h04: reg_pll_config   <= dataIn;
                    5'h05: reg_cdr_config   <= {3'h0,  dataIn[4:0]};
                    5'h07: reg_debug_enable <= {5'h00, dataIn[2:0]};
                    5'h08: reg_ana_config   <= {1'b0,  dataIn[6:0]};
                    default: ;
                endcase
            end
        end
    end

endmodule
