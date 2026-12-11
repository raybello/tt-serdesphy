// The digital core: everything but the analog blocks. serdesphy_digital (the hardened macro) wraps it
// with the Tiny Tapeout pin map; the ana_* ports face the analog blocks (docs/info.md section 3).
// Here: the PLL_BYPASS clock muxes, the PCS (CSRs, POR, TX / RX datapaths, PLL control), the CDR (sampler
// retiming + phase picker + deserializer interface), the PLL lock detector, the TX output flop, the
// analog control decode and the bring-up debug outputs.
`default_nettype none
`timescale 1ns / 1ps

module serdesphy_top (
	// Reset & Clock
	input  wire       clk_ref_24m,
	input  wire       rst_n,
	output wire       pll_lock,
	// CSR Interface - I2C (separate signals for Tiny Tapeout IO)
	input  wire       sda_in,
	output wire       sda_out,
	output wire       sda_oe,
	input  wire       scl,
	// Transmit
	input  wire [3:0] tx_data,
	input  wire       tx_valid,
	// Receive
	output wire [3:0] rx_data,
	output wire       rx_valid,
	output wire       cdr_lock,
	output wire       prbs_err,
	// Configuration
	input  wire       test_mode,
	input  wire       lpbk_en,

	// Bring-up debug outputs (uio[2..5], uio[7])
	output wire       pll_div16,       // PLL output / 16
	output wire       rxbit_div16,     // received-bit count / 16
	output wire       fb_div,          // PLL feedback divider output (24 MHz when locked)
	output wire       cdr_step,        // toggles on every CDR phase move
	output wire       dbg_dig,         // DEBUG_ENABLE-selected digital debug
	// Power Monitoring Inputs
	input  wire       dvdd_ok,
	input  wire       avdd_ok,
	// Analog interface
	input  wire       ana_clk_240m_tx,	// PLL phase 0 (TX / logic clock)
	input  wire       ana_clk_240m_rx,	// the clock the RX samplers run on (the same PLL phase 0 on silicon)
	input  wire [9:0] ana_snap,		// RX sampler outputs, sample k on phase k
	input  wire       ana_la_out,		// RX limiting amplifier output (CMOS)
	input  wire       ana_rx_sd,		// RX signal detect (tied high on silicon; not used by the logic)
	input  wire       ana_vctrl_hi,		// vctrl window comparator (tied low on silicon)
	input  wire       ana_vctrl_lo,
	output wire       ana_bias_en,
	output wire       ana_pll_en,
	output wire       ana_pll_rst_n,
	output wire [2:0] ana_cp_isel,
	output wire [3:0] ana_vco_trim,
	output wire       ana_tx_en,
	output wire       ana_tx_d,
	output wire       ana_tx_db,
	output wire [1:0] ana_tx_swing,
	output wire       ana_rx_en,
	output wire       ana_rx_d,		// RX sampler input
	output wire [4:0] ana_dbg_en,		// DBG_ANA mux gates
	output wire       ana_vext_en		// VCTRL_EXT switch
	);

	// Internal clocks
	wire clk_240m_tx;
	wire clk_240m_rx;

	wire rst_n_24m;
	wire rst_n_240m_tx;
	wire rst_n_240m_rx;

	// Power-on-Reset signals
	wire analog_iso_n;
	wire digital_reset_n;
	wire analog_reset_n;

	// PLL / CDR controls from the CSRs
	wire phy_en;
	wire iso_en;
	wire [3:0] vco_trim;
	wire [1:0] cp_current;
	wire pll_rst;
	wire pll_bypass;
	wire [2:0] cdr_gain;
	wire cdr_fast_lock;
	wire cdr_rst;
	wire clk_240m_tx_en;

	// CSR Control signals
	wire tx_en;
	wire rx_en;

	// Debug signals
	wire dbg_vctrl;
	wire dbg_pd;
	wire dbg_fifo;

	// TX Interface signals
	wire tx_serial_data;
	wire tx_fifo_full;

	// RX Interface signals
	wire rx_serial_data;
	wire rx_serial_valid;
	wire rx_fifo_full;

	// PCS to PMA interface signals
	wire pll_enable;
	wire pll_reset_n;
	wire pll_bypass_en;
	wire serializer_enable;
	wire serializer_reset_n;
	wire deserializer_enable;
	wire deserializer_data;
	wire deserializer_data2;
	wire [1:0] deserializer_nbits;
	wire rx_serial_data2;
	wire [1:0] rx_serial_nbits;
	wire cdr_vote_late;
	wire [1:0] tx_swing;
	wire [2:0] dbg_ana_sel;
	wire vctrl_ext_en;

	// PMA to PCS interface signals
	wire deserializer_ready;
	wire deserializer_lock;
	wire cdr_lock_24m;          // CDR lock through deserializer_if's 2-FF synchroniser (24 MHz domain)
	wire cdr_data_ok;           // CDR picker tracking (240 MHz RX domain): qualifies the RX bits

	// PLL status towards serdesphy_pll_ctrl
	wire pll_lock_raw;
	wire pll_freq_slow, pll_freq_fast;  // lock detector's last window: slow / fast (VCO_TRIM calibration)
	wire pll_vco_ok;
	wire pll_cp_ok;
	wire [7:0] pll_vco_control;

	// PMA clock outputs
	wire clk_240m_pll;
	wire clk_240m_cdr;

	wire _unused = &{ana_rx_sd, 1'b0};

	// =========================================================================
	// Clock Connections from PMA
	// =========================================================================

	// Connect 240 MHz clocks from PMA (PLL and CDR)
	// PLL_BYPASS: the logic runs from the reference clock (a clock mux in front of both trees)
	// (hardened: explicit mux cells, so the macro's SDC can time the PLL clocks through them with the
	// select held at 0; bypass runs at 24 MHz and is not timed separately)
`ifdef SYNTHESIS
	sky130_fd_sc_hd__mux2_2 u_clkmux_tx (.A0(ana_clk_240m_tx), .A1(clk_ref_24m), .S(pll_bypass_en), .X(clk_240m_pll));
	sky130_fd_sc_hd__mux2_2 u_clkmux_rx (.A0(ana_clk_240m_rx), .A1(clk_ref_24m), .S(pll_bypass_en), .X(clk_240m_cdr));
`else
	assign clk_240m_pll = pll_bypass_en ? clk_ref_24m : ana_clk_240m_tx;
	assign clk_240m_cdr = pll_bypass_en ? clk_ref_24m : ana_clk_240m_rx;
`endif
	assign clk_240m_tx = clk_240m_pll;
	assign clk_240m_rx = clk_240m_cdr;

	// the pin reset, for the PLL divider / PFD reset
	assign digital_reset_n = rst_n;

	// CDR_LOCK pin and STATUS bit: the picker's lock through deserializer_if's 2-FF synchroniser
	assign cdr_lock = cdr_lock_24m;

	// TX serializer runs while the PLL is locked (24 MHz level; synchronised in serdesphy_tx_top)
	assign clk_240m_tx_en = pll_lock_raw;

	// =========================================================================

	// PCS Internal Logic - Generate PMA control signals
	// PLL enable requires: PHY enabled, not isolated, AND not in reset
	// This prevents PLL from auto-starting during init before SW configures VCO trim
	assign pll_enable = phy_en && !iso_en && !pll_rst;
	assign pll_reset_n = digital_reset_n && !pll_rst;
	assign pll_bypass_en = pll_bypass;

	// Serializer control signals
	assign serializer_enable = tx_en && !iso_en;
	assign serializer_reset_n = rst_n_240m_tx;

	// Deserializer interface: the CDC boundary between the RX clock domain and clk_24m, and the
	// TEST_MODE digital loopback of the RX path (see serdesphy_deserializer_if)
	serdesphy_deserializer_if u_deserializer_if (
		.clk_24m             (clk_ref_24m),
		.clk_240m_rx         (clk_240m_rx),
		.rst_n_24m           (rst_n_24m),
		.rst_n_240m_rx       (rst_n_240m_rx),
		.rx_en               (rx_en),
		.deserializer_bypass (test_mode),
		.deserializer_data   (deserializer_data),
		.deserializer_data2  (deserializer_data2),
		.deserializer_nbits  (deserializer_nbits),
		.deserializer_enable (deserializer_enable),
		.deserializer_ready  (deserializer_ready),
		.deserializer_lock   (deserializer_lock),
		.deserializer_data_ok(cdr_data_ok),
		.tx_bit              (tx_serial_data),
		.rx_serial_data      (rx_serial_data),
		.rx_serial_valid     (rx_serial_valid),
		.rx_serial_data2     (rx_serial_data2),
		.rx_serial_nbits     (rx_serial_nbits),
		.deserializer_status (cdr_lock_24m)
	);

	// Physical Coding Sublayer
	serdesphy_pcs u_pcs (
		// Clock and Reset
		.clk_ref_24m        (clk_ref_24m),
		.rst_n              (rst_n),
		.phy_en             (phy_en),
		.iso_en             (iso_en),

		// Power On Reset
		.dvdd_ok            (dvdd_ok),
		.avdd_ok            (avdd_ok),

		// Clock domains
		.clk_240m_tx        (clk_240m_tx),
		.clk_240m_rx        (clk_240m_rx),
		// Clock domains reset
		.rst_n_24m          (rst_n_24m),
		.rst_n_240m_tx      (rst_n_240m_tx),
		.rst_n_240m_rx      (rst_n_240m_rx),

		// TX clock enable (PLL locked)
		.clk_240m_tx_en     (clk_240m_tx_en),

		// CSR Interface - I2C
		.sda_in             (sda_in),
		.sda_out            (sda_out),
		.sda_oe             (sda_oe),
		.scl                (scl),

		// CSR Interface - TX / RX enables
		.tx_en              (tx_en),
		.rx_en              (rx_en),

		// CSR Interface - PLL Controls
		.vco_trim           (vco_trim),
		.cp_current         (cp_current),
		.pll_rst            (pll_rst),
		.pll_bypass         (pll_bypass),

		// CSR Interface - CDR Controls
		.cdr_gain           (cdr_gain),
		.cdr_fast_lock      (cdr_fast_lock),
		.cdr_rst            (cdr_rst),

		// CSR Interface - Debug
		.dbg_vctrl          (dbg_vctrl),
		.dbg_pd             (dbg_pd),
		.dbg_fifo           (dbg_fifo),
		.tx_swing           (tx_swing),
		.dbg_ana_sel        (dbg_ana_sel),
		.vctrl_ext_en       (vctrl_ext_en),

		// TX Data Interface
		.tx_data            (tx_data),
		.tx_valid           (tx_valid),

		// TX Serial Interface to PMA
		.tx_serial_data     (tx_serial_data),

		// RX Serial Interface from PMA
		.rx_serial_data     (rx_serial_data),
		.rx_serial_valid    (rx_serial_valid),
		.rx_serial_data2    (rx_serial_data2),
		.rx_serial_nbits    (rx_serial_nbits),

		// RX Data Interface
		.rx_data            (rx_data),
		.rx_valid           (rx_valid),

		// Analog PLL raw status (for PLL lock qualification)
		.pll_lock_raw       (pll_lock_raw),
		.pll_freq_slow      (pll_freq_slow),
		.pll_freq_fast      (pll_freq_fast),
		.pll_vco_ok         (pll_vco_ok),
		.pll_cp_ok          (pll_cp_ok),
		.pll_vco_control    (pll_vco_control),

		// PLL Status
		.pll_lock           (pll_lock),

		// CDR Status (24 MHz-synchronised)
		.cdr_lock           (cdr_lock_24m),

		// FIFO full flags (DBG_DIG)
		.tx_fifo_full       (tx_fifo_full),
		.rx_fifo_full       (rx_fifo_full),

		// PRBS Error
		.prbs_err           (prbs_err),

		// Reset Control Outputs
		.analog_iso_n       (analog_iso_n),
		.analog_reset_n     (analog_reset_n)
	);

	// Physical Medium Attachment
	// =========================================================================
	// Analog side: the PLL, CDR samplers, TX driver and RX amplifier are analog blocks outside the
	// macro (analog/xschem/*.sch). What they need from here, and what comes back:
	// =========================================================================
	// PLL lock: frequency window on the PLL output (was inside the behavioral PLL model)
	serdesphy_pll_lockdet u_lockdet (
		.clk_ref_24m (clk_ref_24m),
		.clk_240m    (ana_clk_240m_tx),
		.rst_n       (rst_n),
		.enable      (pll_enable && analog_iso_n && analog_reset_n && !pll_bypass_en),
		.pll_lock    (pll_lock_raw),
		.freq_slow   (pll_freq_slow),
		.freq_fast   (pll_freq_fast)
	);
	assign pll_vco_ok = pll_lock_raw;
	assign pll_cp_ok  = pll_enable && analog_iso_n && analog_reset_n;
	// no ADC on the loop filter: a window comparator's high / low flags (tied low on silicon: the
	// calibration then steers VCO_TRIM from the lock detector's slow / fast flags alone)
	assign pll_vco_control = ana_vctrl_hi ? 8'd255 : ana_vctrl_lo ? 8'd0 : 8'd128;

	// PLL controls (analog/xschem/pll.sch): enable, divider / PFD reset, CP current (thermometer),
	// VCO trim. The 24 MHz reference goes to the PFD straight from the pin.
	wire analog_en = analog_iso_n && analog_reset_n;
	assign ana_pll_en    = pll_enable && analog_en && !pll_bypass_en;
	assign ana_pll_rst_n = rst_n && analog_reset_n && pll_reset_n;
	assign ana_cp_isel   = {cp_current == 2'd3, cp_current >= 2'd2, cp_current != 2'd0};
	assign ana_vco_trim  = vco_trim;
	assign ana_bias_en   = analog_en;

	// TX: the serial bit and its complement from flops on the 240 MHz clock to the CML driver
	// (TX enable: a 24 MHz level, through a 2-FF synchroniser into the PLL domain)
	// d and db come from ONE flop's complementary outputs (Q / Q_N): matched by construction, and reset
	// to d = 0, db = 1, the CML pair's defined idle state (two separate flops, one of them a set flop,
	// gave 0.33 ns of d / db skew at ss: data-dependent jitter on the differential crossing)
	wire tx_d_q, tx_db_q;
	reg  [1:0] tx_on_s;
	wire tx_bit_nx = tx_on_s[1] & tx_serial_data;
	always @(posedge clk_240m_tx or negedge serializer_reset_n)
		if (!serializer_reset_n) tx_on_s <= 2'b00;
		else                     tx_on_s <= {tx_on_s[0], serializer_enable && analog_en};
`ifdef SYNTHESIS
	sky130_fd_sc_hd__dfrbp_2 u_txff (.CLK(clk_240m_tx), .D(tx_bit_nx), .RESET_B(serializer_reset_n), .Q(tx_d_q), .Q_N(tx_db_q));
`else
	reg tx_q;
	always @(posedge clk_240m_tx or negedge serializer_reset_n)
		if (!serializer_reset_n) tx_q <= 1'b0;
		else                     tx_q <= tx_bit_nx;
	assign tx_d_q  = tx_q;
	assign tx_db_q = ~tx_q;
`endif
	assign ana_tx_d   = tx_d_q;
	assign ana_tx_db  = tx_db_q;
	assign ana_tx_en  = serializer_enable && analog_en;
	assign ana_tx_swing = tx_swing;

	// RX: amplifier enable; the samplers' input is the amplifier output, or in loopback the TX bit
	assign ana_rx_en = deserializer_enable && analog_en;
	assign ana_rx_d  = lpbk_en ? tx_d_q : ana_la_out;

	// CDR: the ten sampler outputs (each in its own phase's domain) retimed into clk_240m_rx, then
	// the phase picker
	wire [9:0] cdr_snap;
	serdesphy_snap_retime u_retime (
		.clk   (clk_240m_rx),
		.rst_n (1'b1),
		.s     (ana_snap),
		.snap  (cdr_snap)
	);
	// the picker runs while RX is enabled and CDR_RST is clear: one 24 MHz flop (no glitches from the
	// AND of several signals reach the asynchronous reset); the picker releases it synchronously
	reg cdr_run;
	always @(posedge clk_ref_24m or negedge rst_n)
		if (!rst_n) cdr_run <= 1'b0;
		else        cdr_run <= analog_reset_n && !cdr_rst && deserializer_enable && analog_en;
	wire cdr_lock_int;
	serdesphy_cdr_picker u_cdr_picker (
		.clk           (clk_240m_rx),
		.rst_n         (cdr_run),
		.cdr_rst       (1'b0),
		.enable        (1'b1),
		.cdr_gain      (cdr_gain),
		.cdr_fast_lock (cdr_fast_lock),
		.snap          (cdr_snap),
		.nbits         (deserializer_nbits),
		.bit0          (deserializer_data),
		.bit1          (deserializer_data2),
		.cdr_lock      (cdr_lock_int),
		.step_toggle   (cdr_step),
		.pick          (),
		.vote_early    (),
		.vote_late     (cdr_vote_late),
		.data_ok       (cdr_data_ok)
	);
	assign deserializer_ready  = deserializer_enable && analog_en;
	assign deserializer_lock   = cdr_lock_int;

	// debug: DBG_ANA mux gate enables (one-hot, sources 1..5), VCTRL_EXT switch
	wire [2:0] dbg_src = (dbg_ana_sel != 3'd0) ? dbg_ana_sel : (dbg_vctrl ? 3'd1 : 3'd0);
	assign ana_dbg_en  = (analog_en && dbg_src >= 3'd1 && dbg_src <= 3'd5) ? (5'd1 << (dbg_src - 3'd1)) : 5'd0;
	assign ana_vext_en = analog_en && vctrl_ext_en;

	// =========================================================================
	// Bring-up debug outputs (docs/info.md section 3.1 and 8.2)
	// =========================================================================
	wire rst_n_pll_dbg, rst_n_rx_dbg;
	serdesphy_rst_sync u_rs_pll (.clk(clk_240m_tx), .arst_n(rst_n), .rst_n(rst_n_pll_dbg));
	serdesphy_rst_sync u_rs_rx  (.clk(clk_240m_rx), .arst_n(rst_n), .rst_n(rst_n_rx_dbg));

	reg [3:0] pll_div_cnt;
	always @(posedge clk_240m_tx or negedge rst_n_pll_dbg)
		if (!rst_n_pll_dbg) pll_div_cnt <= 4'd0;
		else        pll_div_cnt <= pll_div_cnt + 4'd1;
	assign pll_div16 = pll_div_cnt[3];

	// model of the PLL's /10 feedback divider (on silicon: pll_div's output)
	reg [2:0] fb_cnt;
	reg       fb_q;
	always @(posedge clk_240m_tx or negedge rst_n_pll_dbg)
		if (!rst_n_pll_dbg) begin fb_cnt <= 3'd0; fb_q <= 1'b0; end
		else if (fb_cnt == 3'd4) begin fb_cnt <= 3'd0; fb_q <= ~fb_q; end
		else fb_cnt <= fb_cnt + 3'd1;
	assign fb_div = fb_q;

	// received bits / 16: counts what the CDR delivers, so it differs from PLL_DIV16 by the link's
	// frequency offset
	reg [3:0] rxbit_cnt;
	always @(posedge clk_240m_rx or negedge rst_n_rx_dbg)
		if (!rst_n_rx_dbg) rxbit_cnt <= 4'd0;
		else               rxbit_cnt <= rxbit_cnt + {2'b00, deserializer_nbits};   // the CDR's own count (0 in reset)
	assign rxbit_div16 = rxbit_cnt[3];

	// DEBUG_ENABLE: DBG_PD -> CDR late votes, DBG_FIFO -> any FIFO full
	assign dbg_dig = dbg_pd ? cdr_vote_late : dbg_fifo ? (tx_fifo_full | rx_fifo_full) : 1'b0;

endmodule

`default_nettype wire
