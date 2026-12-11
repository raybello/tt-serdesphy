/*
 * SerDes PHY I2C slave protocol engine (24 MHz, on the debounced SCL / SDA).
 *
 * 7-bit device address 0x42; writes: register address, then data bytes with auto-increment; reads
 * (after a repeated START) return bytes from the register pointer with auto-increment. A repeated START
 * keeps the register pointer. A 6-state FSM shares one 8-bit shift register between receive and
 * transmit. readEn / readAddr pulse once per byte shifted out (STATUS clear-on-read).
 */
`default_nettype none
`timescale 1ns / 1ps

`include "serdesphy_i2c_defines.v"

module serdesphy_serialInterface (
    input  wire       clk,
    input  wire       rst,       // por reset | START: returns the FSM to idle
    input  wire       rstPor,    // por reset only: the register pointer survives a (repeated) START
    input  wire [7:0] dataIn,
    output wire [7:0] dataOut,
    output wire [7:0] regAddr,
    input  wire       scl,
    input  wire       sdaIn,
    output reg        sdaOut,
    input  wire [1:0] startStopDetState,
    output wire       clearStartStopDet,
    output reg        writeEn,
    output reg        readEn,
    output wire [7:0] readAddr
);
    // Compact 6-state edge-driven I2C slave FSM
    localparam [2:0]
        S_IDLE     = 3'd0,
        S_RX_BYTE  = 3'd1,  // receiving 8 bits (addr, regAddr, or write data)
        S_RX_ACK   = 3'd2,  // driving ACK/NAK on 9th clock
        S_TX_BYTE  = 3'd3,  // shifting out 8 bits
        S_TX_ACK   = 3'd4,  // sampling host ACK/NAK on 9th clock
        S_IGNORE   = 3'd5;  // wrong address / done until next START

    localparam [1:0]
        PH_DEV_ADDR  = 2'd0,
        PH_REG_ADDR  = 2'd1,
        PH_WR_DATA   = 2'd2;

    reg [2:0] state;
    reg [1:0] rx_phase;
    reg [2:0] bit_cnt;
    reg [7:0] shreg;
    reg [4:0] addr_reg;      // [4]: out of range (register address >= 0x10, or auto-increment past 0x0F)
    reg [4:0] rd_addr_q;     // address of the byte just loaded for a read (the clear-on-read qualifier)
    reg       scl_prev;
    reg       clr_ss;

    wire scl_rise =  scl && !scl_prev;
    wire scl_fall = !scl &&  scl_prev;
    // auto-increment: 0x0F -> out of range (sticky until the next register-address byte)
    wire [4:0] addr_inc = addr_reg[4] ? addr_reg : (addr_reg[3:0] == 4'hF) ? 5'h10 : addr_reg + 5'd1;
    wire saw_start = (startStopDetState == `START_DET);
    wire saw_stop  = (startStopDetState == `STOP_DET);

    // Note: rst is (rstSyncToClk | startEdgeDet); addr_reg is NOT reset on START so repeated START
    // preserves the register pointer (same convention as original serialInterface).
    always @(posedge clk) begin
        scl_prev <= scl;
        writeEn  <= 1'b0;
        readEn   <= 1'b0;
        clr_ss   <= 1'b0;

        if (rstPor) begin
            addr_reg  <= 5'h00;
            rd_addr_q <= 5'h00;
        end
        if (rst) begin
            state    <= S_IDLE;
            rx_phase <= PH_DEV_ADDR;
            bit_cnt  <= 3'd0;
            shreg    <= 8'h00;
            sdaOut   <= 1'b1;
        end else if (saw_stop) begin
            state    <= S_IDLE;
            sdaOut   <= 1'b1;
            clr_ss   <= 1'b1;
        end else begin
            case (state)
                S_IDLE: begin
                    sdaOut <= 1'b1;
                    if (saw_start && scl_fall) begin
                        state    <= S_RX_BYTE;
                        rx_phase <= PH_DEV_ADDR;
                        bit_cnt  <= 3'd0;
                        clr_ss   <= 1'b1;
                    end
                end

                S_RX_BYTE: begin
                    sdaOut <= 1'b1;
                    if (scl_rise) begin
                        shreg <= {shreg[6:0], sdaIn};
                    end else if (scl_fall) begin
                        if (bit_cnt == 3'd7) begin
                            bit_cnt <= 3'd0;
                            case (rx_phase)
                                PH_DEV_ADDR: begin
                                    if (shreg[7:1] == `I2C_ADDRESS) begin
                                        sdaOut <= `I2C_ACK;
                                        state  <= S_RX_ACK;
                                    end else begin
                                        sdaOut <= `I2C_NAK;
                                        state  <= S_IGNORE;
                                    end
                                end
                                PH_REG_ADDR: begin
                                    addr_reg <= {|shreg[7:4], shreg[3:0]};
                                    sdaOut   <= `I2C_ACK;
                                    state    <= S_RX_ACK;
                                end
                                PH_WR_DATA: begin
                                    writeEn  <= 1'b1;
                                    sdaOut   <= `I2C_ACK;
                                    state    <= S_RX_ACK;
                                end
                                default: state <= S_IDLE;
                            endcase
                        end else begin
                            bit_cnt <= bit_cnt + 3'd1;
                        end
                    end
                end

                S_RX_ACK: begin
                    if (scl_fall) begin
                        if (rx_phase == PH_DEV_ADDR && shreg[0] == 1'b1) begin
                            // Read transaction: load first byte and assert readEn
                            shreg     <= {dataIn[6:0], 1'b0};
                            sdaOut    <= dataIn[7];
                            readEn    <= 1'b1;
                            rd_addr_q <= addr_reg;
                            addr_reg  <= addr_inc;
                            bit_cnt   <= 3'd0;
                            state     <= S_TX_BYTE;
                        end else begin
                            sdaOut <= 1'b1;
                            state  <= S_RX_BYTE;
                            if (rx_phase == PH_DEV_ADDR)
                                rx_phase <= PH_REG_ADDR;
                            else if (rx_phase == PH_REG_ADDR)
                                rx_phase <= PH_WR_DATA;
                            else if (rx_phase == PH_WR_DATA)
                                addr_reg <= addr_inc;
                        end
                    end
                end

                S_TX_BYTE: begin
                    if (scl_fall) begin
                        if (bit_cnt == 3'd7) begin
                            sdaOut  <= 1'b1; // release SDA for host ACK/NAK
                            bit_cnt <= 3'd0;
                            state   <= S_TX_ACK;
                        end else begin
                            sdaOut  <= shreg[7];
                            shreg   <= {shreg[6:0], 1'b0};
                            bit_cnt <= bit_cnt + 3'd1;
                        end
                    end
                end

                S_TX_ACK: begin
                    if (scl_rise) begin
                        if (sdaIn == `I2C_NAK)
                            state <= S_IGNORE;
                    end else if (scl_fall) begin
                        // Host ACKed: load next byte
                        shreg     <= {dataIn[6:0], 1'b0};
                        sdaOut    <= dataIn[7];
                        readEn    <= 1'b1;
                        rd_addr_q <= addr_reg;
                        addr_reg  <= addr_inc;
                        bit_cnt   <= 3'd0;
                        state     <= S_TX_BYTE;
                    end
                end

                default: begin
                    sdaOut <= 1'b1;
                end
            endcase
        end
    end

    assign dataOut           = shreg;
    assign regAddr           = {3'h0, addr_reg};
    assign readAddr          = {3'h0, rd_addr_q};   // valid with readEn: the address that byte was read from
    assign clearStartStopDet = clr_ss;

endmodule

`default_nettype wire
