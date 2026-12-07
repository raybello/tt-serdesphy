/*
 * SerDes PHY Deserializer Interface Module
 * Interface between analog deserializer and rx_top digital logic
 * Handles clock domain crossing, data synchronization, and deserializer control
 */

`default_nettype none

module serdesphy_deserializer_if (
    // Clock and reset
    input  wire       clk_24m,          // 24 MHz system clock
    input  wire       clk_240m_rx,      // 240 MHz RX clock (from CDR)
    input  wire       rst_n_24m,         // 24MHz domain reset
    input  wire       rst_n_240m_rx,     // 240MHz RX domain reset
    
    // Control inputs from CSR
    input  wire       rx_en,            // Receive enable
    input  wire       deserializer_bypass,// Deserializer bypass (test mode)
    
    // Analog deserializer interface
    input  wire       deserializer_data, // Serial data from analog deserializer
    input  wire       deserializer_data2,// Second bit when the CDR delivers two this cycle
    input  wire [1:0] deserializer_nbits,// Bits delivered this cycle by the CDR (0, 1 or 2)
    output wire       deserializer_enable,// Deserializer enable
    output wire       deserializer_clock, // Deserializer clock reference
    output wire       deserializer_reset_n,// Deserializer reset (active-low)
    
    // Deserializer status from analog
    input  wire       deserializer_ready, // Deserializer ready flag
    input  wire       deserializer_lock,  // Deserializer lock status
    input  wire       deserializer_error, // Deserializer error flag
    
    // Digital interface to rx_top
    output wire       rx_serial_data,   // Serial data to rx_top
    output wire       rx_serial_data2,  // Second bit to rx_top
    output wire [1:0] rx_serial_nbits,  // Bits this cycle to rx_top
    output wire       rx_serial_valid,  // Serial data valid to rx_top
    output wire       rx_serial_error,  // Serial data error to rx_top
    
    // Status outputs to rx_top/CSR
    output wire       deserializer_active,// Deserializer active status
    output wire       deserializer_status,// Deserializer status
    output wire       if_error          // Interface error flag
);

    // Deserializer control state machine
    localparam [2:0]
        DESIF_STATE_DISABLED   = 3'b000,  // Deserializer disabled
        DESIF_STATE_RESET      = 3'b001,  // Reset deserializer
        DESIF_STATE_CONFIG     = 3'b010,  // Configure deserializer
        DESIF_STATE_STARTING   = 3'b011,  // Starting deserializer
        DESIF_STATE_ACQUIRE    = 3'b100,  // Acquire lock
        DESIF_STATE_ACTIVE     = 3'b101,  // Deserializer active
        DESIF_STATE_ERROR      = 3'b110;  // Error state
    
    // Internal signals
    reg [2:0]   desif_state;
    reg         deserializer_enable_reg;
    reg         deserializer_clock_reg;
    reg         deserializer_reset_n_reg;
    reg         deserializer_active_reg;
    reg         deserializer_status_reg;
    reg         if_error_reg;
    reg [2:0]   error_count;
    reg [7:0]   lock_counter;
    
    // Data validity tracking
    reg         last_data;
    reg         transition_detected;
    reg [7:0]   transition_counter;
    reg [7:0]   no_transition_run;
    
    // Transition/activity tracking, used by DESIF_STATE_ACQUIRE below to
    // confirm real data activity before declaring the interface active.
    //
    // transition_counter used to be missing from this reset entirely, so
    // it started (and, since X+1 is X, permanently stayed) X in
    // simulation instead of a real 0 - DESIF_STATE_ACQUIRE's
    // "transition_counter >= 8'd100" exit check always evaluates to X
    // (treated as false), so the deserializer interface could never
    // reach DESIF_STATE_ACTIVE and just oscillated between
    // DESIF_STATE_STARTING and DESIF_STATE_ACQUIRE on every lock_counter
    // timeout instead, forever.
    //
    // no_transition_run counts consecutive cycles with NO detected
    // transition, resetting to 0 the instant one occurs - this is what
    // the data-error check below actually needs ("has real activity
    // stopped"). It is deliberately a SEPARATE register from
    // transition_counter above: that one is a monotonically-increasing,
    // free-running activity counter (correct for DESIF_STATE_ACQUIRE's
    // "have we seen at least 100 transitions total since reset" check),
    // but an 8-bit free-running counter wraps through exactly 0 every
    // 256 real transitions - roughly every 10-12 words at this design's
    // transition rate - which the data-error check below used to read
    // as "no transitions for 100+ cycles" every single time it wrapped,
    // even though data was flowing completely normally. That spurious
    // one-cycle rx_serial_error pulse made the accumulation FSM in
    // serdesphy_rx_top.v skip shifting in that cycle's bit (see its
    // "if (rx_serial_valid && !rx_serial_error)" gating), permanently
    // shifting Manchester word framing by one bit from that point on -
    // the root cause of the intermittent PRBS_ERR failures in
    // tx_rx_loopback_test.
    always @(posedge clk_240m_rx or negedge rst_n_240m_rx) begin
        if (!rst_n_240m_rx) begin
            last_data <= 1'b0;
            transition_counter <= 8'd0;
            no_transition_run <= 8'd0;
        end else begin
            // Detect data transitions for validity indication
            if (deserializer_data != last_data) begin
                transition_detected <= 1'b1;
                transition_counter <= transition_counter + 1;
                no_transition_run <= 8'd0;
            end else begin
                transition_detected <= 1'b0;
                if (no_transition_run != 8'hFF) begin
                    no_transition_run <= no_transition_run + 1;
                end
            end
            last_data <= deserializer_data;
        end
    end
    
    // rx_serial_data/rx_serial_valid must update every clk_240m_rx cycle
    // to match rx_top's bit-at-a-time 240MHz accumulator - resampling
    // into the slower clk_24m domain (as this block originally did, and
    // gating "valid" on transition_detected rather than on the interface
    // simply being active) drops the vast majority of bits and desyncs
    // Manchester word framing entirely. deserializer_data is already
    // synchronous to clk_240m_rx at the PMA (the RX differential receiver
    // is clocked by the same CDR-recovered clock), so this just needs a
    // clean single-cycle register, not an actual domain crossing - see
    // docs/implementation/01-spec-vs-implementation.md Finding 2.2.
    reg rx_serial_data_240m;
    reg rx_serial_data2_240m;
    reg [1:0] rx_serial_nbits_240m;
    always @(posedge clk_240m_rx or negedge rst_n_240m_rx) begin
        if (!rst_n_240m_rx) begin
            rx_serial_data_240m  <= 1'b0;
            rx_serial_data2_240m <= 1'b0;
            rx_serial_nbits_240m <= 2'd0;
        end else begin
            rx_serial_data_240m  <= deserializer_data;
            rx_serial_data2_240m <= deserializer_data2;
            rx_serial_nbits_240m <= deserializer_nbits;
        end
    end
    
    // Deserializer state machine (24MHz domain)
    always @(posedge clk_24m or negedge rst_n_24m) begin
        if (!rst_n_24m) begin
            desif_state <= DESIF_STATE_DISABLED;
            deserializer_enable_reg <= 1'b0;
            deserializer_reset_n_reg <= 1'b1;  // No reset initially
            deserializer_active_reg <= 1'b0;
            if_error_reg <= 1'b0;
            error_count <= 3'd0;
            lock_counter <= 8'd0;
        end else begin
            case (desif_state)
                DESIF_STATE_DISABLED: begin
                    deserializer_enable_reg <= 1'b0;
                    deserializer_reset_n_reg <= 1'b0;  // Assert reset
                    deserializer_active_reg <= 1'b0;
                    if (rx_en && !deserializer_bypass) begin
                        desif_state <= DESIF_STATE_RESET;
                    end
                end
                
                DESIF_STATE_RESET: begin
                    // Hold reset for a few cycles
                    if (lock_counter < 8'd10) begin
                        lock_counter <= lock_counter + 1;
                    end else begin
                        deserializer_reset_n_reg <= 1'b1;  // Release reset
                        desif_state <= DESIF_STATE_CONFIG;
                        lock_counter <= 8'd0;
                    end
                end
                
                DESIF_STATE_CONFIG: begin
                    deserializer_enable_reg <= 1'b1;
                    if (deserializer_ready) begin
                        desif_state <= DESIF_STATE_STARTING;
                    end
                end
                
                DESIF_STATE_STARTING: begin
                    // Wait for initial lock acquisition
                    if (deserializer_lock) begin
                        if (lock_counter < 8'd50) begin  // Debounce lock
                            lock_counter <= lock_counter + 1;
                        end else begin
                            deserializer_active_reg <= 1'b1;
                            desif_state <= DESIF_STATE_ACQUIRE;
                            lock_counter <= 8'd0;
                        end
                    end else begin
                        lock_counter <= 8'd0;
                    end
                end
                
                DESIF_STATE_ACQUIRE: begin
                    // Verify stable data reception
                    if (transition_counter >= 8'd100) begin  // Found sufficient transitions
                        desif_state <= DESIF_STATE_ACTIVE;
                        lock_counter <= 8'd0;
                    end else if (lock_counter < 8'd200) begin  // Timeout after 200 cycles
                        lock_counter <= lock_counter + 1;
                    end else begin
                        // Timeout - return to starting
                        desif_state <= DESIF_STATE_STARTING;
                        lock_counter <= 8'd0;
                    end
                end
                
                DESIF_STATE_ACTIVE: begin
                    if (!rx_en) begin
                        desif_state <= DESIF_STATE_DISABLED;
                    end else if (deserializer_error || !deserializer_ready || !deserializer_lock) begin
                        if (error_count < 3'd7) begin
                            error_count <= error_count + 1;
                        end else begin
                            desif_state <= DESIF_STATE_ERROR;
                            if_error_reg <= 1'b1;
                        end
                    end
                end
                
                DESIF_STATE_ERROR: begin
                    deserializer_active_reg <= 1'b0;
                    if (!rx_en) begin
                        desif_state <= DESIF_STATE_DISABLED;
                        if_error_reg <= 1'b0;
                        error_count <= 3'd0;
                    end
                end
                
                default: begin
                    desif_state <= DESIF_STATE_ERROR;
                    if_error_reg <= 1'b1;
                end
            endcase
        end
    end
    
    // Deserializer clock generation (24MHz reference)
    always @(posedge clk_24m or negedge rst_n_24m) begin
        if (!rst_n_24m) begin
            deserializer_clock_reg <= 1'b0;
        end else if (deserializer_enable_reg) begin
            deserializer_clock_reg <= !deserializer_clock_reg;  // Divide by 2 for 12MHz
        end else begin
            deserializer_clock_reg <= 1'b0;
        end
    end
    
    // Data error detection
    //
    // active_timeout_counter is deliberately a SEPARATE register from the
    // FSM's lock_counter above, even though both are "count cycles since
    // entering a state" counters. lock_counter is reused by the state
    // machine for three different per-state purposes (RESET hold,
    // STARTING lock debounce, ACQUIRE timeout) and is reset to 0 on every
    // state transition; driving it from a second always block here used
    // to silently win every posedge clk_24m (last non-blocking assignment
    // to a variable in a given time step takes effect), forcing
    // lock_counter back to 0 on every cycle while deserializer_active_reg
    // was still 0 - which is always, since that's set only after passing
    // through DESIF_STATE_RESET, whose own lock_counter increment this
    // was clobbering. That permanently trapped the FSM in
    // DESIF_STATE_RESET (deserializer_enable/rx_serial_valid never
    // asserted), which is why CDR lock could never be reached downstream.
    reg data_error_reg;
    reg [7:0] active_timeout_counter;
    always @(posedge clk_24m or negedge rst_n_24m) begin
        if (!rst_n_24m) begin
            data_error_reg <= 1'b0;
            active_timeout_counter <= 8'd0;
        end else begin
            // Error if we expect data but don't get transitions.
            // no_transition_run (not transition_counter - see its
            // declaration above) is what correctly measures "stuck", so
            // a genuinely idle/silent line is what trips this, not a
            // free-running counter's periodic wraparound.
            if (deserializer_active_reg && deserializer_lock &&
                active_timeout_counter > 8'd100 && no_transition_run > 8'd100) begin
                data_error_reg <= 1'b1;
            end else if (no_transition_run == 8'd0) begin
                data_error_reg <= 1'b0;
            end

            // Increment timeout counter in active state
            if (deserializer_active_reg) begin
                active_timeout_counter <= active_timeout_counter + 1;
            end else begin
                active_timeout_counter <= 8'd0;
            end
        end
    end

    // Status monitoring
    always @(posedge clk_24m or negedge rst_n_24m) begin
        if (!rst_n_24m) begin
            deserializer_status_reg <= 1'b0;
        end else begin
            deserializer_status_reg <= deserializer_ready && 
                                      deserializer_lock && 
                                      !deserializer_error;
        end
    end
    
    // Output assignments
    assign deserializer_enable = deserializer_enable_reg;
    assign deserializer_clock = deserializer_clock_reg;
    assign deserializer_reset_n = deserializer_reset_n_reg;
    
    assign rx_serial_data = deserializer_bypass ? deserializer_data : rx_serial_data_240m;
    assign rx_serial_data2 = deserializer_bypass ? 1'b0 : rx_serial_data2_240m;
    assign rx_serial_nbits = deserializer_bypass ? 2'd1 : rx_serial_nbits_240m;
    // Valid every clk_240m_rx cycle once the interface has completed its
    // enable/reset/lock sequencing (matches what rx_top's accumulator
    // needs: a new bit every cycle, not just on detected transitions).
    assign rx_serial_valid = deserializer_bypass ? 1'b1 : deserializer_active_reg;
    assign rx_serial_error = data_error_reg || deserializer_error;
    
    assign deserializer_active = deserializer_active_reg;
    assign deserializer_status = deserializer_status_reg;
    assign if_error = if_error_reg;

endmodule