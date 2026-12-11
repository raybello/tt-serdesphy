/*
 * SerDes PHY reset synchronizer: asynchronous-assert, synchronous-release resets for the three clock
 * domains. The 24 MHz reset is the POR's digital reset through two flops, gated by PHY_EN; the 240 MHz
 * TX and RX resets follow it through two flops each in their own domain.
 *
 * serdesphy_rst_sync: the same 2-flop reset synchroniser for one domain (bring-up debug counters).
 */
`default_nettype none
`timescale 1ns / 1ps

module serdesphy_reset_synchronizer (
    // Primary clock and reset
    input  wire       clk_ref_24m,     // 24 MHz reference clock
    input  wire       rst_n_in,        // POR digital reset (asynchronous, active low)

    // Clock domains to synchronize to
    input  wire       clk_240m_tx,     // 240 MHz TX clock
    input  wire       clk_240m_rx,     // 240 MHz RX clock

    // Control inputs
    input  wire       phy_en,          // PHY enable

    // Synchronized reset outputs
    output wire       rst_n_24m,       // Synchronized 24MHz reset
    output wire       rst_n_240m_tx,   // Synchronized 240MHz TX reset
    output wire       rst_n_240m_rx    // Synchronized 240MHz RX reset
);

    // Internal reset generation
    wire       master_reset_n;    // Master synchronized reset
    reg        rst_24m_sync1, rst_24m_sync2;
    reg        rst_240m_tx_sync1, rst_240m_tx_sync2;
    reg        rst_240m_rx_sync1, rst_240m_rx_sync2;

    // Master reset synchronization (to 24MHz domain)
    // Active-low convention: 0 = in reset, 1 = normal operation
    always @(posedge clk_ref_24m or negedge rst_n_in) begin
        if (!rst_n_in) begin
            rst_24m_sync1 <= 1'b0;   // Hold low while reset asserted
            rst_24m_sync2 <= 1'b0;
        end else begin
            rst_24m_sync1 <= 1'b1;   // Release: propagate high through chain
            rst_24m_sync2 <= rst_24m_sync1;
        end
    end

    // Generate master reset (consider PHY enable)
    assign master_reset_n = rst_24m_sync2 && phy_en;

    // Synchronize reset to 240MHz TX clock domain
    // Active-low convention: 0 = in reset, 1 = normal operation
    always @(posedge clk_240m_tx or negedge master_reset_n) begin
        if (!master_reset_n) begin
            rst_240m_tx_sync1 <= 1'b0;  // Hold low while reset asserted
            rst_240m_tx_sync2 <= 1'b0;
        end else begin
            rst_240m_tx_sync1 <= 1'b1;  // Release: propagate high through chain
            rst_240m_tx_sync2 <= rst_240m_tx_sync1;
        end
    end

    // Synchronize reset to 240MHz RX clock domain
    // Active-low convention: 0 = in reset, 1 = normal operation
    always @(posedge clk_240m_rx or negedge master_reset_n) begin
        if (!master_reset_n) begin
            rst_240m_rx_sync1 <= 1'b0;  // Hold low while reset asserted
            rst_240m_rx_sync2 <= 1'b0;
        end else begin
            rst_240m_rx_sync1 <= 1'b1;  // Release: propagate high through chain
            rst_240m_rx_sync2 <= rst_240m_rx_sync1;
        end
    end

    // Output assignments
    assign rst_n_24m = master_reset_n;
    assign rst_n_240m_tx = rst_240m_tx_sync2;
    assign rst_n_240m_rx = rst_240m_rx_sync2;

endmodule

// Asynchronous-assert, synchronous-deassert reset for one clock domain (2 flops).
module serdesphy_rst_sync (
    input  wire clk,
    input  wire arst_n,     // asynchronous, active low
    output wire rst_n       // asserted with arst_n, released two clk edges after it
);
    reg [1:0] q;
    always @(posedge clk or negedge arst_n)
        if (!arst_n) q <= 2'b00;
        else         q <= {q[0], 1'b1};
    assign rst_n = q[1];
endmodule

`default_nettype wire
