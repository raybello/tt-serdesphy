/*
 * SerDes PHY CSR register file (24 MHz): registers 0x00 - 0x08, reset values, reserved bits masked on
 * write (read as 0), STATUS (0x06) read-only from reg_status, RX_ALIGN_RST (0x02 bit 3) self-clearing.
 * The read mux is combinational; addresses >= 0x09 read 0.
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
    output reg  [7:0]  reg_ana_config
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
        end else begin
            reg_rx_config[3] <= 1'b0;            // RX_ALIGN_RST: self-clearing (a one-cycle pulse per write of 1)
            if (writeEn) begin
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

`default_nettype wire
