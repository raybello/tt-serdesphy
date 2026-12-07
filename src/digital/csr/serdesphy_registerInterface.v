//////////////////////////////////////////////////////////////////////
////                                                              ////
//// serdesphy_registerInterface.v                                ////
////                                                              ////
//// Based on OpenCore i2cSlave registerInterface                 ////
//// Modified for SerDes PHY CSR register bank                    ////
////                                                              ////
//// Module Description:                                          ////
//// 9-register bank for SerDes PHY configuration and status      ////
//// Registers 0x00-0x05, 0x07, 0x08 are read-write               ////
//// Register 0x06 is read-only (status)                          ////
////                                                              ////
//// Register Map:                                                ////
//// 0x00 - PHY_ENABLE:  PHY enable and isolation control         ////
//// 0x01 - TX_CONFIG:   TX enable, FIFO, PRBS, idle control      ////
//// 0x02 - RX_CONFIG:   RX enable, FIFO, PRBS check, align       ////
//// 0x03 - DATA_SELECT: TX/RX data path routing                  ////
//// 0x04 - PLL_CONFIG:  VCO trim, CP current, PLL control        ////
//// 0x05 - CDR_CONFIG:  CDR gain, fast lock, reset               ////
//// 0x06 - STATUS:      Read-only status (locks, FIFOs, errors)  ////
//// 0x07 - DEBUG_EN:    Debug output enables                     ////
//// 0x08 - ANA_CONFIG:  TX swing, analog debug mux, VCTRL force  ////
////                                                              ////
//// Original Author: Steve Fielding, sfielding@base2designs.com  ////
//// Copyright (C) 2008 Steve Fielding and OPENCORES.ORG          ////
////                                                              ////
//// This source file is free software; you can redistribute it   ////
//// and/or modify it under the terms of the GNU Lesser General   ////
//// Public License as published by the Free Software Foundation; ////
//// either version 2.1 of the License, or (at your option) any   ////
//// later version.                                               ////
////                                                              ////
//////////////////////////////////////////////////////////////////////

`default_nettype none
`timescale 1ns / 1ps

module serdesphy_registerInterface (
    input  wire        clk,
    input  wire        rst_n,
    input  wire [7:0]  addr,
    input  wire [7:0]  dataIn,
    input  wire        writeEn,
    output reg  [7:0]  dataOut,

    // Register outputs (directly accessible by CSR top)
    output reg  [7:0]  reg_phy_enable,    // 0x00
    output reg  [7:0]  reg_tx_config,     // 0x01
    output reg  [7:0]  reg_rx_config,     // 0x02
    output reg  [7:0]  reg_data_select,   // 0x03
    output reg  [7:0]  reg_pll_config,    // 0x04
    output reg  [7:0]  reg_cdr_config,    // 0x05
    input  wire [7:0]  reg_status,        // 0x06 (read-only, from external)
    output reg  [7:0]  reg_debug_enable,  // 0x07
    output reg  [7:0]  reg_ana_config,    // 0x08

    // Write strobe for external notification
    output reg         reg_write_strobe,
    output reg  [7:0]  reg_write_addr
);

    // I2C Read - multiplexed register output
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            dataOut <= 8'h00;
        end else begin
            // 4-bit decode: 0x08 is ANA_CONFIG (with a 3-bit decode it used to alias PHY_ENABLE)
            case (addr[3:0])
                4'h0: dataOut <= reg_phy_enable;
                4'h1: dataOut <= reg_tx_config;
                4'h2: dataOut <= reg_rx_config;
                4'h3: dataOut <= reg_data_select;
                4'h4: dataOut <= reg_pll_config;
                4'h5: dataOut <= reg_cdr_config;
                4'h6: dataOut <= reg_status;      // Read-only status
                4'h7: dataOut <= reg_debug_enable;
                4'h8: dataOut <= reg_ana_config;
                default: dataOut <= 8'h00;
            endcase
        end
    end

    // I2C Write - register bank update
    //
    // Reset values and reserved-bit masking below match docs/info.md
    // section 5: PLL_CONFIG resets to 0x68 (VCO_TRIM=0x8, CP_CURRENT=0x2,
    // PLL_RST=1) and CDR_CONFIG resets to 0x14 (CDR_GAIN=0x4, CDR_RST=1),
    // so the PLL/CDR power up held in reset at the documented nominal
    // trim, matching the docs/info.md section 8.1 init sequence (which
    // expects to have to explicitly release PLL_RST/CDR_RST). Every
    // register also masks its documented reserved bits to 0 on write, not
    // just PHY_ENABLE, so a reserved-bit readback is always 0 regardless
    // of what was written there.
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            reg_phy_enable   <= 8'h02;
            reg_tx_config    <= 8'h00;
            reg_rx_config    <= 8'h00;
            reg_data_select  <= 8'h00;
            reg_pll_config   <= 8'h68;
            reg_cdr_config   <= 8'h14;
            reg_debug_enable <= 8'h00;
            reg_ana_config   <= 8'h42;   // TX_SWING = 2, VCO_AUTOTRIM = 1
            reg_write_strobe <= 1'b0;
            reg_write_addr   <= 8'h00;
        end else begin
            reg_write_strobe <= 1'b0;  // Default: clear strobe

            if (writeEn == 1'b1) begin
                reg_write_strobe <= 1'b1;
                reg_write_addr   <= addr;

                case (addr[3:0])
                    4'h0: reg_phy_enable   <= {6'h00, dataIn[1:0]};
                    4'h1: reg_tx_config    <= {4'h0, dataIn[3:0]};
                    4'h2: reg_rx_config    <= {4'h0, dataIn[3:0]};
                    4'h3: reg_data_select  <= {6'h00, dataIn[1:0]};
                    4'h4: reg_pll_config   <= dataIn;  // all 8 bits defined
                    4'h5: reg_cdr_config   <= {3'h0, dataIn[4:0]};
                    // 4'h6: Status register is read-only, writes ignored
                    4'h7: reg_debug_enable <= {5'h00, dataIn[2:0]};
                    4'h8: reg_ana_config   <= {1'b0, dataIn[6:0]};
                    default: ;  // Ignore writes to undefined addresses
                endcase
            end
        end
    end

endmodule
