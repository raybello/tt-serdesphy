/*
 * SerDes PHY physical coding sublayer: the 24 MHz control side and the TX / RX datapaths.
 *
 * serdesphy_por (supply / reset sequencing, analog isolation and reset release), serdesphy_reset_synchronizer
 * (per-domain resets, gated by PHY_EN), serdesphy_csr_top (I2C slave + register map), serdesphy_pll_ctrl
 * (PLL lock qualification and VCO trim calibration), serdesphy_tx_top (FIFO / PRBS -> Manchester
 * serializer) and serdesphy_rx_top (Manchester decoder -> RX FIFO / PRBS checker).
 */
`default_nettype none
`timescale 1ns / 1ps

module serdesphy_pcs (
    // Clock and Reset
    input  wire       clk_ref_24m,        // 24 MHz reference clock
    input  wire       rst_n,              // Global reset (active-low)
    output wire       phy_en,             // PHY enable
    output wire       iso_en,             // Isolation enable

    // Power Monitoring (from top level)
    input  wire       dvdd_ok,            // 1.8V digital supply OK
    input  wire       avdd_ok,            // 3.3V analog supply OK

    // Clock domains
    input  wire       clk_240m_tx,        // 240 MHz TX clock (from PLL)
    input  wire       clk_240m_rx,        // 240 MHz RX clock

    output wire       rst_n_24m,          // 24MHz domain reset
    output wire       rst_n_240m_tx,      // 240MHz TX domain reset
    output wire       rst_n_240m_rx,      // 240MHz RX domain reset

    input  wire       clk_240m_tx_en,     // PLL locked (24 MHz level): the TX serializer runs

    // CSR Interface - I2C (separate signals for Tiny Tapeout IO)
    input  wire       sda_in,             // I2C data input
    output wire       sda_out,            // I2C data output
    output wire       sda_oe,             // I2C data output enable
    input  wire       scl,                // I2C clock

    // CSR Interface - TX / RX enables
    output wire       tx_en,              // Transmit enable
    output wire       rx_en,              // Receive enable

    // CSR Interface - PLL Controls
    output wire [3:0] vco_trim,           // VCO trim control
    output wire [1:0] cp_current,         // Charge pump current
    output wire       pll_rst,            // PLL reset
    output wire       pll_bypass,         // PLL bypass

    // CSR Interface - CDR Controls
    output wire [2:0] cdr_gain,           // CDR loop gain
    output wire       cdr_fast_lock,      // CDR fast lock enable
    output wire       cdr_rst,            // CDR reset

    // CSR Interface - Debug
    output wire       dbg_vctrl,          // DEBUG_ENABLE.DBG_VCTRL: VCTRL on DBG_ANA
    output wire       dbg_pd,             // DEBUG_ENABLE.DBG_PD: CDR late votes on DBG_DIG
    output wire       dbg_fifo,           // DEBUG_ENABLE.DBG_FIFO: FIFO full on DBG_DIG

    // TX Data Interface
    input  wire [3:0] tx_data,            // 4-bit transmit data
    input  wire       tx_valid,           // TX data valid strobe

    // TX Serial Interface to PMA
    output wire       tx_serial_data,     // Serial data to serializer

    // RX Serial Interface from PMA
    input  wire       rx_serial_data,     // Serial data from deserializer
    input  wire       rx_serial_valid,    // Serial data valid
    input  wire       rx_serial_data2,    // Second bit when the CDR delivers two this cycle
    input  wire [1:0] rx_serial_nbits,    // Bits delivered this cycle by the CDR (0, 1 or 2)

    // RX Data Interface
    output wire [3:0] rx_data,            // 4-bit receive data
    output wire       rx_valid,           // RX data valid strobe

    // PLL Status
    output wire       pll_lock,           // PLL lock indication

    // CDR Status
    input  wire       cdr_lock,           // CDR lock (24 MHz-synchronised), for STATUS

    // FIFO full flags (for DBG_DIG)
    output wire       tx_fifo_full,       // TX FIFO full flag
    output wire       rx_fifo_full,       // RX FIFO full flag (read-side view)

    // Analog PLL raw status (from PMA), for serdesphy_pll_ctrl's lock
    // qualification - independent of TX/RX enable state (see
    // docs/implementation/01-spec-vs-implementation.md Finding 2.1)
    input  wire       pll_lock_raw,       // Raw PLL lock from analog
    input  wire       pll_freq_slow,      // Lock detector: last window slow (VCO_TRIM calibration)
    input  wire       pll_freq_fast,      // Lock detector: last window fast (VCO_TRIM calibration)
    input  wire       pll_vco_ok,         // VCO operating range indicator
    input  wire       pll_cp_ok,          // Charge pump OK indicator
    input  wire [7:0] pll_vco_control,    // Loop filter output for calibration

    // PRBS Error
    output wire       prbs_err,           // PRBS error indication

    // ANA_CONFIG fields
    output wire [1:0] tx_swing,           // CML tail current select
    output wire [2:0] dbg_ana_sel,        // DBG_ANA mux source
    output wire       vctrl_ext_en,       // VCTRL_EXT forces the VCO control node

    // Reset Control Outputs
    output wire       analog_iso_n,       // Analog isolation control (active-low)
    output wire       analog_reset_n      // Analog domain reset release
);

    // Internal signals for reset synchronization
    wire digital_reset_n;
	wire phy_en_r;

	// Clear-on-read pulse for the sticky STATUS bits (docs/info.md 5.7)
	wire status_read_pulse;

	// CSR fields and status used only inside the PCS
	wire tx_fifo_en, tx_prbs_en, tx_idle, tx_data_sel;
	wire rx_fifo_en, rx_prbs_chk_en, rx_align_rst, rx_data_sel;
	wire tx_fifo_empty, tx_overflow, tx_underflow;
	wire rx_fifo_empty, rx_overflow, rx_underflow;

	assign phy_en = phy_en_r;

	// PLL Lock Qualifier - see Finding 2.1: PLL_LOCK must depend only on
	// the PLL itself, never on TX_EN/serializer state.
	wire [3:0] vco_trim_csr;        // VCO trim from CSR register
	wire [3:0] vco_trim_calibrated; // Calibrated VCO trim from pll_ctrl
	wire       vco_autotrim;        // ANA_CONFIG.VCO_AUTOTRIM
	wire       pll_cal_done;
	wire       pll_cal_active;
	wire       pll_ready;           // pll_ctrl status not used by the PHY
	wire [7:0] pll_status;
	wire       pll_error;

	// Use calibrated VCO trim value (automatic binary search)
	// pll_ctrl performs binary search on vco_trim until PLL locks
	assign vco_trim = vco_trim_calibrated;

	serdesphy_pll_ctrl u_pll_ctrl (
		.clk_ref_24m     (clk_ref_24m),
		.rst_n           (digital_reset_n),
		.phy_en          (phy_en_r),
		.csr_vco_trim    (vco_trim_csr),  // Initial value/manual override (if cal disabled via future CSR)
		.cal_enable      (vco_autotrim),   // ANA_CONFIG.VCO_AUTOTRIM (default on)
		.loop_filter_out (pll_vco_control),
		.pll_lock_raw    (pll_lock_raw),
		.pll_freq_slow   (pll_freq_slow),
		.pll_freq_fast   (pll_freq_fast),
		.pll_vco_ok      (pll_vco_ok),
		.pll_cp_ok       (pll_cp_ok),
		.pll_lock        (pll_lock),
		.pll_ready       (pll_ready),
		.pll_status      (pll_status),
		.pll_error       (pll_error),
		.vco_trim_out    (vco_trim_calibrated),
		.cal_done        (pll_cal_done),
		.cal_active      (pll_cal_active)
	);


    // Power-on-Reset Controller
	serdesphy_por u_por (
		.dvdd_ok        (dvdd_ok),
		.avdd_ok        (avdd_ok),
		.rst_n_in       (rst_n),
		.clk            (clk_ref_24m),
		.iso_en         (iso_en),
		.analog_iso_n   (analog_iso_n),
		.digital_reset_n(digital_reset_n),
		.analog_reset_n (analog_reset_n)
	);

	// Reset Synchronizer
	serdesphy_reset_synchronizer u_reset_sync (
		.clk_ref_24m     (clk_ref_24m),
		.rst_n_in        (digital_reset_n),
		.clk_240m_tx     (clk_240m_tx),
		.clk_240m_rx     (clk_240m_rx),
		.phy_en          (phy_en_r),
		.rst_n_24m       (rst_n_24m),
		.rst_n_240m_tx   (rst_n_240m_tx),
		.rst_n_240m_rx   (rst_n_240m_rx)
	);

	// CSR Top Module
	serdesphy_csr_top u_csr_top (
		.clk             (clk_ref_24m),
		.rst_n           (digital_reset_n),
		.sda_in          (sda_in),
		.sda_out         (sda_out),
		.sda_oe          (sda_oe),
		.scl             (scl),

		// Control outputs
		.phy_en          (phy_en_r),
		.iso_en          (iso_en),
		.tx_en           (tx_en),
		.tx_fifo_en      (tx_fifo_en),
		.tx_prbs_en      (tx_prbs_en),
		.tx_idle         (tx_idle),
		.rx_en           (rx_en),
		.rx_fifo_en      (rx_fifo_en),
		.rx_prbs_chk_en  (rx_prbs_chk_en),
		.rx_align_rst    (rx_align_rst),
		.tx_data_sel     (tx_data_sel),
		.rx_data_sel     (rx_data_sel),
		.vco_trim        (vco_trim_csr),
		.cp_current      (cp_current),
		.pll_rst         (pll_rst),
		.pll_bypass      (pll_bypass),
		.cdr_gain        (cdr_gain),
		.cdr_fast_lock   (cdr_fast_lock),
		.cdr_rst         (cdr_rst),
		.dbg_vctrl       (dbg_vctrl),
		.dbg_pd          (dbg_pd),
		.dbg_fifo        (dbg_fifo),
		.tx_swing        (tx_swing),
		.dbg_ana_sel     (dbg_ana_sel),
		.vctrl_ext_en    (vctrl_ext_en),
		.vco_autotrim    (vco_autotrim),

		// Status inputs (STATUS register 0x06)
		.tx_fifo_full    (tx_fifo_full),
		.tx_fifo_empty   (tx_fifo_empty),
		.tx_overflow     (tx_overflow),
		.tx_underflow    (tx_underflow),
		.rx_fifo_full    (rx_fifo_full),
		.rx_fifo_empty   (rx_fifo_empty),
		.rx_overflow     (rx_overflow),
		.rx_underflow    (rx_underflow),
		.pll_lock        (pll_lock),
		.cdr_lock        (cdr_lock),
		.prbs_err        (prbs_err),
		.status_read_pulse(status_read_pulse)
	);


	// TX Top Module
	serdesphy_tx_top u_tx (
		.clk_24m          (clk_ref_24m),
		.clk_240m_tx      (clk_240m_tx),
		.rst_n_24m        (rst_n_24m),
		.rst_n_240m_tx    (rst_n_240m_tx),
		.tx_en            (tx_en),
		.tx_fifo_en       (tx_fifo_en),
		.tx_prbs_en       (tx_prbs_en),
		.tx_idle          (tx_idle),
		.tx_data_sel      (tx_data_sel),
		.tx_data          (tx_data),
		.tx_valid         (tx_valid),
		.tx_serial_data   (tx_serial_data),
		.tx_fifo_full     (tx_fifo_full),
		.tx_fifo_empty    (tx_fifo_empty),
		.tx_overflow      (tx_overflow),
		.tx_underflow     (tx_underflow),
		.clk_240m_tx_en   (clk_240m_tx_en),
		.status_read_clear(status_read_pulse)
	);

    // RX Top Module
	serdesphy_rx_top u_rx (
		.clk_24m          (clk_ref_24m),
		.clk_240m_rx      (clk_240m_rx),
		.rst_n_24m        (rst_n_24m),
		.rst_n_240m_rx    (rst_n_240m_rx),
		.rx_en            (rx_en),
		.rx_fifo_en       (rx_fifo_en),
		.rx_prbs_chk_en   (rx_prbs_chk_en),
		.rx_align_rst     (rx_align_rst),
		.rx_data_sel      (rx_data_sel),
		.rx_serial_data   (rx_serial_data),
		.rx_serial_valid  (rx_serial_valid),
		.rx_serial_data2  (rx_serial_data2),
		.rx_serial_nbits  (rx_serial_nbits),
		.rx_data          (rx_data),
		.rx_valid         (rx_valid),
		.rx_fifo_full     (rx_fifo_full),
		.rx_fifo_empty    (rx_fifo_empty),
		.rx_overflow      (rx_overflow),
		.rx_underflow     (rx_underflow),
		.prbs_err         (prbs_err),
		.status_read_clear(status_read_pulse)
	);

endmodule

`default_nettype wire
