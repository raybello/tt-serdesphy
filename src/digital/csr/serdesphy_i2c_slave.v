/*
 * SerDes PHY I2C slave front end (24 MHz): SDA / SCL through 2-FF synchronisers, a 3-tap debounce
 * (125 ns, above the 50 ns I2C spike limit) and a 2-tap delay; START / STOP detection; the protocol
 * engine (serdesphy_serialInterface) and the register file (serdesphy_registerInterface). SDA is
 * open-drain: sda_out is 0 and sda_oe drives it low.
 */
`default_nettype none
`timescale 1ns / 1ps

`include "serdesphy_i2c_defines.v"

module serdesphy_i2c_slave (
    input  wire        clk,
    input  wire        rst_n,
    input  wire        sda_in,
    output wire        sda_out,
    output wire        sda_oe,
    input  wire        scl,

    output wire [7:0]  reg_phy_enable,
    output wire [7:0]  reg_tx_config,
    output wire [7:0]  reg_rx_config,
    output wire [7:0]  reg_data_select,
    output wire [7:0]  reg_pll_config,
    output wire [7:0]  reg_cdr_config,
    input  wire [7:0]  reg_status,
    output wire [7:0]  reg_debug_enable,
    output wire [7:0]  reg_ana_config,

    output wire        reg_read_strobe,
    output wire [7:0]  reg_read_addr
);
    localparam DEB_LEN = 3;
    localparam SCL_DEL = 2;
    localparam SDA_DEL = 2;

    wire rst = ~rst_n;
    reg [1:0] rstPipe;
    wire rstSyncToClk = rstPipe[1];

    reg [1:0] sdaSync, sclSync;     // 2-FF synchronisers: the pins are asynchronous to clk
    reg sdaDeb, sclDeb;
    reg [DEB_LEN-1:0] sdaPipe, sclPipe;
    reg [SCL_DEL-1:0] sclDelayed;
    reg [SDA_DEL-1:0] sdaDelayed;
    reg [1:0] startStopDetState;
    reg startEdgeDet;

    wire clearStartStopDet;
    wire sdaOut;
    wire [7:0] regAddr, dataToRegIF, dataFromRegIF;
    wire writeEn;

    assign sda_out = 1'b0;
    assign sda_oe  = (sdaOut == 1'b0);

    always @(posedge clk) begin
        if (rst) rstPipe <= 2'b11;
        else     rstPipe <= {rstPipe[0], 1'b0};
    end

    always @(posedge clk) begin
        if (rstSyncToClk) begin
            sdaSync <= 2'b11; sclSync <= 2'b11;
            sdaPipe <= {DEB_LEN{1'b1}}; sdaDeb <= 1'b1;
            sclPipe <= {DEB_LEN{1'b1}}; sclDeb <= 1'b1;
        end else begin
            sdaSync <= {sdaSync[0], sda_in};
            sclSync <= {sclSync[0], scl};
            sdaPipe <= {sdaPipe[DEB_LEN-2:0], sdaSync[1]};
            sclPipe <= {sclPipe[DEB_LEN-2:0], sclSync[1]};
            if (&sclPipe)      sclDeb <= 1'b1;
            else if (~|sclPipe) sclDeb <= 1'b0;
            if (&sdaPipe)      sdaDeb <= 1'b1;
            else if (~|sdaPipe) sdaDeb <= 1'b0;
        end
    end

    always @(posedge clk) begin
        if (rstSyncToClk) begin
            sclDelayed <= {SCL_DEL{1'b1}};
            sdaDelayed <= {SDA_DEL{1'b1}};
        end else begin
            sclDelayed <= {sclDelayed[SCL_DEL-2:0], sclDeb};
            sdaDelayed <= {sdaDelayed[SDA_DEL-2:0], sdaDeb};
        end
    end

    always @(posedge clk) begin
        if (rstSyncToClk) begin
            startStopDetState <= `NULL_DET;
            startEdgeDet      <= 1'b0;
        end else begin
            startEdgeDet <= (sclDeb && !sdaDelayed[SDA_DEL-2] && sdaDelayed[SDA_DEL-1]);
            if (clearStartStopDet)
                startStopDetState <= `NULL_DET;
            else if (sclDeb) begin
                if (sdaDelayed[SDA_DEL-2] && !sdaDelayed[SDA_DEL-1])
                    startStopDetState <= `STOP_DET;
                else if (!sdaDelayed[SDA_DEL-2] && sdaDelayed[SDA_DEL-1])
                    startStopDetState <= `START_DET;
            end
        end
    end

    serdesphy_registerInterface u_registerInterface (
        .clk              (clk),
        .rst_n            (rst_n),
        .addr             (regAddr),
        .dataIn           (dataToRegIF),
        .writeEn          (writeEn),
        .dataOut          (dataFromRegIF),
        .reg_phy_enable   (reg_phy_enable),
        .reg_tx_config    (reg_tx_config),
        .reg_rx_config    (reg_rx_config),
        .reg_data_select  (reg_data_select),
        .reg_pll_config   (reg_pll_config),
        .reg_cdr_config   (reg_cdr_config),
        .reg_status       (reg_status),
        .reg_debug_enable (reg_debug_enable),
        .reg_ana_config   (reg_ana_config)
    );

    serdesphy_serialInterface u_serialInterface (
        .clk               (clk),
        .rst               (rstSyncToClk | startEdgeDet),
        .rstPor            (rstSyncToClk),
        .dataIn            (dataFromRegIF),
        .dataOut           (dataToRegIF),
        .writeEn           (writeEn),
        .regAddr           (regAddr),
        .scl               (sclDelayed[SCL_DEL-1]),
        .sdaIn             (sdaDeb),
        .sdaOut            (sdaOut),
        .startStopDetState (startStopDetState),
        .clearStartStopDet (clearStartStopDet),
        .readEn            (reg_read_strobe),
        .readAddr          (reg_read_addr)
    );

endmodule

`default_nettype wire
