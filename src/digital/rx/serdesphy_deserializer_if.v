/* STUDY COPY (analog/build/dsyn_study): serdesphy_deserializer_if simplified for digital CDR picker.
 * Category (c): removes dead analog-deserializer FSM/counters (clock, reset_n, transition_counter,
 * no_transition_run, active_timeout_counter) and eliminates the spurious 100-cycle idle-gap data_error
 * bug (cdr_picker already validates edge density over 256-cycle windows and rx_top already times out
 * alignment at 1000 cycles). Also removes the redundant 4-flop 240 MHz pipeline stage (cdr_picker
 * outputs are registered and rx_top registers them again in acc_*).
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

    output wire       rx_serial_data,
    output wire       rx_serial_data2,
    output wire [1:0] rx_serial_nbits,
    output wire       rx_serial_valid,
    output wire       rx_serial_error,

    output wire       deserializer_active,
    output wire       deserializer_status,
    output wire       if_error
);
    // 2-FF sync of deserializer_lock into 24 MHz domain for clean status/active gating
    reg       en_q;
    reg [1:0] lock_sync;
    wire _unused = &{clk_240m_rx, rst_n_240m_rx, 1'b0};

    always @(posedge clk_24m or negedge rst_n_24m) begin
        if (!rst_n_24m) begin
            en_q      <= 1'b0;
            lock_sync <= 2'b00;
        end else begin
            en_q      <= rx_en && !deserializer_bypass;
            lock_sync <= {lock_sync[0], deserializer_lock && deserializer_ready && !deserializer_error};
        end
    end

    wire active = en_q && lock_sync[1];

    assign deserializer_enable  = en_q;
    assign deserializer_clock   = 1'b0;
    assign deserializer_reset_n = rst_n_24m && en_q;

    assign rx_serial_data  = deserializer_data;
    assign rx_serial_data2 = deserializer_bypass ? 1'b0 : deserializer_data2;
    assign rx_serial_nbits = deserializer_bypass ? 2'd1 : deserializer_nbits;
    assign rx_serial_valid = deserializer_bypass ? 1'b1 : active;
    assign rx_serial_error = deserializer_error;

    assign deserializer_active = active;
    assign deserializer_status = lock_sync[1];
    assign if_error            = deserializer_error;

endmodule
