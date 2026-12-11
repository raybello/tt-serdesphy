/*
 * SerDes PHY deserializer interface: the CDR picker's bits to the RX datapath.
 *
 * 240 MHz (clk_240m_rx): rx_serial_valid qualifies the picker's 0 / 1 / 2 bits per cycle. It is high
 * while RX is enabled (RX_EN, 2-FF synchronised here) and the picker is tracking (data_ok: set at the
 * first CDR lock, held through idle gaps, cleared by a window of badly placed edges), so bursts that
 * follow an idle gap are received while CDR_LOCK re-acquires.
 *
 * 24 MHz: the CDR lock through a 2-FF synchroniser (STATUS, the CDR_LOCK pin, the RX clock enable) and
 * the registered RX enable towards the analog amplifier / picker reset.
 *
 * TEST_MODE (deserializer_bypass, the ui_in[7] pin, 2-FF synchronised): digital loopback. The RX
 * datapath takes the TX serializer's chip (tx_bit, PLL clock domain) instead of the CDR, one chip per
 * cycle, and the analog RX amplifier and the CDR picker are kept off (deserializer_enable low). TX and RX
 * run on the same PLL clock (the same tile net), so the chip is captured on the RX clock's falling edge,
 * half a chip away from the TX flop's transitions, then retimed to the rising edge. Exercises the
 * whole digital TX -> RX path on silicon without the analog receiver.
 */
`default_nettype none

module serdesphy_deserializer_if (
    input  wire       clk_24m,
    input  wire       clk_240m_rx,
    input  wire       rst_n_24m,
    input  wire       rst_n_240m_rx,

    input  wire       rx_en,
    input  wire       deserializer_bypass,

    input  wire       deserializer_data,
    input  wire       deserializer_data2,
    input  wire [1:0] deserializer_nbits,
    output wire       deserializer_enable,
    output wire       deserializer_clock,
    output wire       deserializer_reset_n,

    input  wire       deserializer_ready,
    input  wire       deserializer_lock,
    input  wire       deserializer_error,
    input  wire       deserializer_data_ok,   // picker tracking (240 MHz)
    input  wire       tx_bit,                 // TX serializer chip (PLL clock), for TEST_MODE loopback

    output wire       rx_serial_data,
    output wire       rx_serial_data2,
    output wire [1:0] rx_serial_nbits,
    output wire       rx_serial_valid,        // 240 MHz domain
    output wire       rx_serial_error,

    output wire       deserializer_active,
    output wire       deserializer_status,    // CDR lock, 24 MHz domain
    output wire       if_error
);
    // ---- 24 MHz
    reg       en_q;
    reg [1:0] lock_sync;
    always @(posedge clk_24m or negedge rst_n_24m) begin
        if (!rst_n_24m) begin
            en_q      <= 1'b0;
            lock_sync <= 2'b00;
        end else begin
            en_q      <= rx_en && !deserializer_bypass;
            lock_sync <= {lock_sync[0], deserializer_lock && deserializer_ready && !deserializer_error};
        end
    end

    // ---- 240 MHz
    reg [1:0] on_s, tm_s;
    reg       lb_neg, lb_bit;
    always @(negedge clk_240m_rx)
        lb_neg <= tx_bit;
    always @(posedge clk_240m_rx or negedge rst_n_240m_rx) begin
        if (!rst_n_240m_rx) begin
            on_s   <= 2'b00;
            tm_s   <= 2'b00;
            lb_bit <= 1'b0;
        end else begin
            on_s   <= {on_s[0], rx_en};
            tm_s   <= {tm_s[0], deserializer_bypass};
            lb_bit <= lb_neg;
        end
    end
    wire tm = tm_s[1];

    assign deserializer_enable  = en_q;
    assign deserializer_clock   = 1'b0;
    assign deserializer_reset_n = rst_n_24m && en_q;

    assign rx_serial_data  = tm ? lb_bit : deserializer_data;
    assign rx_serial_data2 = tm ? 1'b0   : deserializer_data2;
    assign rx_serial_nbits = tm ? 2'd1   : deserializer_nbits;
    assign rx_serial_valid = on_s[1] && (tm || deserializer_data_ok);
    assign rx_serial_error = deserializer_error;

    assign deserializer_active = en_q && lock_sync[1];
    assign deserializer_status = lock_sync[1];
    assign if_error            = deserializer_error;

endmodule

`default_nettype wire
