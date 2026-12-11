// 4-state system smoke test of the analog tile model (iverilog): the digital macro as RTL or as the
// post-PnR netlist (optionally SDF-annotated), with the behavioral analog blocks.
//
// Verilator (the UVM regression) is 2-state: it cannot see X propagation, uninitialised state or reset
// problems. This bench runs the bring-up sequence in a 4-state simulator and fails on any X on an output
// pin after reset, besides the functional checks:
//   1  after reset and POR: no X on uo_out / uio_out / uio_oe; STATUS reads FIFO_ERR = PRBS_ERR = 0
//   2  PLL_LOCK after PLL_RST release
//   3  PRBS-7 loopback: CDR_LOCK, then RX_DATA_SEL=1 shows 0 errors with RX_VALID (checker synced)
//   4  FIFO loopback: header + 40 bytes (0x00 / 0xFF included) come back exactly
//   5  TEST_MODE digital loopback: 16 bytes come back exactly with the analog receiver off
//   6  STATUS clear-on-read: FIFO_ERR / PRBS_ERR are 0 at the end
//
// Build / run: uvm_tb/gls/run_gls.sh rtl | gl | gl_sdf
`timescale 1ns / 1ps
`default_nettype none

module tb_gls;
    reg  [7:0] ui_in = 8'h02;                  // rst_n starts high: asserting it is an edge (async resets)
    reg  [7:0] uio_drv = 8'h00;
    wire [7:0] uo_out, uio_out, uio_oe;
    wire [7:0] ua;
    reg        sda_m = 1'b1, scl = 1'b1;
    reg        clk_ref = 1'b0;
    integer    errors = 0;

    always #20.833 clk_ref = ~clk_ref;          // 24 MHz reference

    // I2C: open drain, the DUT pulls SDA low through uio_oe[0] (uio_out[0] = 0)
    wire sda = (uio_oe[0] && !uio_out[0]) ? 1'b0 : sda_m;
    wire [7:0] uio_in = {uio_drv[7], uio_drv[6], uio_drv[5:2], scl, sda};
    assign ua[2] = 1'b0;
    assign ua[3] = 1'b0;

    tt_um_raybello_serdesphy_top dut (
        .ui_in (ui_in), .uo_out (uo_out), .uio_in (uio_in), .uio_out (uio_out), .uio_oe (uio_oe),
        .ua (ua), .ena (1'b1), .clk (clk_ref), .rst_n (ui_in[1])
    );
    always @(*) ui_in[0] = clk_ref;

    // ---------------- X watch on the outputs (after reset and POR) ----------------
    reg watch_x = 1'b0;
    integer nx = 0;
    always @(posedge clk_ref) if (watch_x && (^{uo_out, uio_oe, uio_out[7:2]} === 1'bx)) begin
        if (nx < 5) $display("[%0t] X on outputs: uo_out=%b uio_oe=%b uio_out=%b", $time, uo_out, uio_oe, uio_out);
        nx = nx + 1;
    end

    // ---------------- I2C master (500 kHz) ----------------
    localparam real H = 1000.0;                 // half bit, ns
    task i2c_start; begin sda_m = 1; scl = 1; #(H); sda_m = 0; #(H); scl = 0; #(H); end endtask
    task i2c_stop;  begin sda_m = 0; #(H); scl = 1; #(H); sda_m = 1; #(H); end endtask
    task i2c_wbyte(input [7:0] b); integer i; begin
        for (i = 7; i >= 0; i = i - 1) begin sda_m = b[i]; #(H); scl = 1; #(H); scl = 0; end
        sda_m = 1; #(H); scl = 1;
        if (sda !== 1'b0) begin $display("[%0t] I2C: no ACK for 0x%02h", $time, b); errors = errors + 1; end
        #(H); scl = 0; #(H);
    end endtask
    task i2c_rbyte(output [7:0] b); integer i; begin
        sda_m = 1;
        for (i = 7; i >= 0; i = i - 1) begin #(H); scl = 1; #(H / 2); b[i] = sda; #(H / 2); scl = 0; end
        sda_m = 1; #(H); scl = 1; #(H); scl = 0; #(H);    // NACK
    end endtask
    task wr(input [7:0] a, input [7:0] d); begin
        i2c_start; i2c_wbyte(8'h84); i2c_wbyte(a); i2c_wbyte(d); i2c_stop;
    end endtask
    task rd(input [7:0] a, output [7:0] d); begin
        i2c_start; i2c_wbyte(8'h84); i2c_wbyte(a); i2c_start; i2c_wbyte(8'h85); i2c_rbyte(d); i2c_stop;
    end endtask

    // ---------------- TX nibbles / RX nibble capture ----------------
    task send_byte(input [7:0] b); begin
        @(negedge clk_ref); ui_in[5:2] = b[3:0]; ui_in[6] = 1; @(negedge clk_ref); ui_in[6] = 0;
        @(negedge clk_ref); ui_in[5:2] = b[7:4]; ui_in[6] = 1; @(negedge clk_ref); ui_in[6] = 0;
    end endtask
    reg [3:0] rxq [0:4095];
    integer   nrx = 0;
    reg       cap = 1'b0;
    always @(posedge clk_ref) if (cap && uo_out[7]) begin
        if (nrx < 4096) rxq[nrx] = uo_out[3:0];
        nrx = nrx + 1;
    end

    reg [7:0] pay [0:63];
    task check_stream(input integer n, input [8*16-1:0] what); integer i, j, st; reg m; begin
        st = -1;
        for (i = 0; i + 8 <= nrx && st < 0; i = i + 1) begin
            m = (rxq[i] == 4'h5) && (rxq[i+1] == 4'hA) && (rxq[i+2] == 4'hA) && (rxq[i+3] == 4'h5) &&
                (rxq[i+4] == 4'h3) && (rxq[i+5] == 4'hC) && (rxq[i+6] == 4'hC) && (rxq[i+7] == 4'h3);
            if (m) st = i + 8;
        end
        if (st < 0) begin
            $display("FAIL %0s: header not found in %0d nibbles", what, nrx); errors = errors + 1;
        end else begin
            j = 0;
            for (i = 0; i < n; i = i + 1)
                if ({rxq[st + 2*i + 1], rxq[st + 2*i]} !== pay[i]) begin
                    if (j < 4) $display("  %0s byte %0d: sent %02h got %01h%01h", what, i, pay[i], rxq[st + 2*i + 1], rxq[st + 2*i]);
                    j = j + 1;
                end
            if (j == 0) $display("pass %0s: %0d bytes exact", what, n);
            else begin $display("FAIL %0s: %0d of %0d bytes wrong", what, j, n); errors = errors + 1; end
        end
    end endtask

    task wait_pin(input integer bitn, input real us, input [8*16-1:0] what); real t0; begin
        t0 = $realtime;
        while (uo_out[bitn] !== 1'b1 && ($realtime - t0) < us * 1000.0) @(posedge clk_ref);
        if (uo_out[bitn] === 1'b1) $display("pass %0s after %0.1f us", what, ($realtime - t0) / 1000.0);
        else begin $display("FAIL %0s: not high within %0.0f us", what, us); errors = errors + 1; end
    end endtask

    integer i;
    reg [7:0] st;
    initial begin
        #(1); ui_in[1] = 0; uio_drv[6] = 1;           // reset, LPBK_EN on
        #(2000); ui_in[1] = 1;
        #(10000);                                     // POR sequence (~110 reference cycles)
        watch_x = 1'b1;

        // 1
        rd(8'h06, st);
        if (st[7] !== 1'b0 || st[6] !== 1'b0) begin $display("FAIL 1: STATUS 0x%02h (FIFO_ERR/PRBS_ERR set after reset)", st); errors = errors + 1; end
        else $display("pass 1: STATUS 0x%02h after reset", st);

        // init as csr_init_vseq: PHY_EN, ISO off, CDR_RST off; then PLL_RST off
        wr(8'h00, 8'h01); wr(8'h05, 8'h04); wr(8'h04, 8'h28);
        wait_pin(4, 60.0, "2 PLL_LOCK");

        // 3
        wr(8'h01, 8'h05); wr(8'h02, 8'h05);           // TX PRBS, RX PRBS check
        wait_pin(5, 600.0, "3 CDR_LOCK");
        wr(8'h02, 8'h0D);                             // RX_ALIGN_RST pulse
        wr(8'h03, 8'h02);                             // RX_DATA_SEL=1
        #(20000);
        if (uo_out[7] !== 1'b1 || uo_out[3:0] !== 4'h0 || uo_out[6] !== 1'b0) begin
            $display("FAIL 3: PRBS view RX_VALID=%b RXD=%h PRBS_ERR=%b", uo_out[7], uo_out[3:0], uo_out[6]); errors = errors + 1;
        end else $display("pass 3: PRBS loopback, 0 errors");

        // 4
        wr(8'h03, 8'h01); wr(8'h02, 8'h03); wr(8'h01, 8'h03);
        for (i = 0; i < 40; i = i + 1) pay[i] = (i % 5 == 0) ? 8'h00 : (i % 5 == 1) ? 8'hFF : (8'h37 * i + 8'h11);
        for (i = 0; i < 120; i = i + 1) send_byte(8'h96);  // keep the CDR busy
        nrx = 0; cap = 1;
        send_byte(8'hA5); send_byte(8'h5A); send_byte(8'hC3); send_byte(8'h3C);
        for (i = 0; i < 40; i = i + 1) send_byte(pay[i]);
        for (i = 0; i < 40; i = i + 1) send_byte(8'h96);
        #(5000); cap = 0;
        check_stream(40, "4 FIFO loopback");

        // 5
        ui_in[7] = 1; uio_drv[6] = 0;                 // TEST_MODE, analog loopback off
        #(2000);
        if (dut.rx_en !== 1'b0) begin $display("FAIL 5: analog RX enable on in TEST_MODE"); errors = errors + 1; end
        for (i = 0; i < 16; i = i + 1) pay[i] = 8'hC5 ^ (8'h29 * i);
        nrx = 0; cap = 1;
        send_byte(8'hA5); send_byte(8'h5A); send_byte(8'hC3); send_byte(8'h3C);
        for (i = 0; i < 16; i = i + 1) send_byte(pay[i]);
        #(3000); cap = 0;
        check_stream(16, "5 TEST_MODE");
        ui_in[7] = 0; uio_drv[6] = 1;

        // 6
        rd(8'h06, st); rd(8'h06, st);
        if (st[7] !== 1'b0 || st[6] !== 1'b0) begin $display("FAIL 6: STATUS 0x%02h after clear-on-read", st); errors = errors + 1; end
        else $display("pass 6: STATUS 0x%02h", st);

        if (nx != 0) begin $display("FAIL: %0d cycles with X on output pins", nx); errors = errors + 1; end
        else $display("pass: no X on output pins after reset");
        if (errors == 0) $display("GLS SMOKE: PASS");
        else             $display("GLS SMOKE: FAILED (%0d)", errors);
        $finish;
    end

    initial begin #(3_000_000); $display("GLS SMOKE: FAILED (timeout)"); $finish; end
endmodule

`default_nettype wire
