<!---

This file is used to generate your project datasheet. Please fill in the information below and delete any unused
sections.

You can also include images in this folder and reference them in the markdown. Each image must be less than
512 kb in size, and the combined size of all images must be less than 1 MB.

(Analog module plots live on the pages in docs/modules/ and are linked, not embedded, to stay within that limit.)
-->

## 1\. DEVICE OVERVIEW

The SKY130 SerDes PHY is a single-lane serial transceiver implementing Manchester-encoded differential signalling at 240 Mbps. The device integrates a transmit PLL whose multi-phase ring VCO also clocks a phase-picking receive clock/data recovery circuit, CML transmit driver, limiting receive amplifier, dual FIFOs, and a pseudorandom bit sequence (PRBS) test pattern generator/checker. Configuration and monitoring are provided through an I²C slave interface.

It is a Tiny Tapeout **analog** project: a 4×2 tile on sky130 with a hardened digital macro and transistor-level analog blocks. Design flow, commands and per-block results: [README](../README.md), [analog module pages](modules/), [implementation plan](implementation/03-ook-integration-plan.md).

### 1.1 Key Features

* Single-lane differential TX/RX at 240 Mbps on dedicated analog pins
* Manchester line coding for DC balance
* 24 MHz reference clock input
* Ring-oscillator transmit PLL with 10× multiplication, 4-bit coarse VCO trim
* **Phase-picking CDR**: the PLL's 5-stage ring provides 10 clock phases (T/10 = 417 ps); the receiver samples the data on all phases and digitally selects the centre phase — no second VCO
* CML transmit driver (100 Ω differential, programmable swing)
* Limiting receive amplifier with a high-impedance input (100 Ω termination on the board at the RX pins)
* 4-word deep TX and RX FIFOs with 4-bit external interface (up to 8 MB/s payload on the line)
* PRBS-7 pattern generation and verification
* I²C register-based configuration (slave address 0x42)
* Internal loopback (TX serializer to the RX samplers), digital loopback (TEST_MODE) and analog debug multiplexer
* Single 1.8 V supply (VDPWR); the 3.3 V supply (VAPWR) is not used

### 1.2 Applications

* High-density FPGA/ASIC prototyping
* Multi-chip module serial links
* Educational SerDes demonstration
* Tiny Tapeout SoC integration

---

## 2\. FUNCTIONAL BLOCK DIAGRAM

![System Overview](./arch.svg)

*(arch.svg predates the phase-picking CDR: read "CDR VCO" as "phase picker on the PLL phases".)*

---

## 3\. PIN CONFIGURATION

### 3.1 Pin Assignment (Tiny Tapeout analog tile)

**INPUTS (`ui_in`):**

| Pin | Symbol | Description | Electrical |
| -- | -- | -- | -- |
| ui\[0\] | CLK_REF | 24 MHz reference clock (also clocks the I²C slave: keep it running for register access) | CMOS, 50% duty |
| ui\[1\] | RST_N | Active-low reset | CMOS, async |
| ui\[2\] | TXD\[0\] | Transmit data bit 0 | CMOS, sampled on CLK_REF ↑ |
| ui\[3\] | TXD\[1\] | Transmit data bit 1 | CMOS, sampled on CLK_REF ↑ |
| ui\[4\] | TXD\[2\] | Transmit data bit 2 | CMOS, sampled on CLK_REF ↑ |
| ui\[5\] | TXD\[3\] | Transmit data bit 3 | CMOS, sampled on CLK_REF ↑ |
| ui\[6\] | TX_VALID | TX nibble valid: one nibble (low nibble first) taken on every CLK_REF cycle it is high | CMOS, sampled on CLK_REF ↑ |
| ui\[7\] | TEST_MODE | Digital loopback (§4.5): the RX datapath takes the TX serializer's chips directly; RX amplifier and CDR off | CMOS, synchronised |

**OUTPUTS (`uo_out`):**

| Pin | Symbol | Description | Electrical |
| -- | -- | -- | -- |
| uo\[0\] | RXD\[0\] | Receive data bit 0 | CMOS, registered on CLK_REF ↑ |
| uo\[1\] | RXD\[1\] | Receive data bit 1 | CMOS, registered on CLK_REF ↑ |
| uo\[2\] | RXD\[2\] | Receive data bit 2 | CMOS, registered on CLK_REF ↑ |
| uo\[3\] | RXD\[3\] | Receive data bit 3 | CMOS, registered on CLK_REF ↑ |
| uo\[4\] | PLL_LOCK | PLL lock (same as STATUS\[0\]) | CMOS |
| uo\[5\] | CDR_LOCK | CDR lock, synchronised to CLK_REF (same as STATUS\[1\]) | CMOS |
| uo\[6\] | PRBS_ERR | PRBS error, sticky (same as STATUS\[6\]; cleared by a STATUS read or RX_ALIGN_RST) | CMOS |
| uo\[7\] | RX_VALID | RXD valid: one nibble per CLK_REF cycle while high (RX_DATA_SEL = 1: PRBS checker synced) | CMOS, registered on CLK_REF ↑ |

**BIDIRECTIONAL (`uio`):**

| Pin | Symbol | Dir | Description | Electrical |
| -- | -- | -- | -- | -- |
| uio\[0\] | SDA | I/O | I²C data | Open-drain |
| uio\[1\] | SCL | I | I²C clock | CMOS |
| uio\[2\] | PLL_DIV16 | O | PLL output ÷ 16 (15 MHz when locked) — bring-up frequency counter | CMOS |
| uio\[3\] | RXBIT_DIV16 | O | Received-bit strobe ÷ 16 (15 MHz nominal; differs from PLL_DIV16 by the link's frequency offset) | CMOS |
| uio\[4\] | FB_DIV | O | PLL feedback divider output (24 MHz when locked; compare with CLK_REF) | CMOS |
| uio\[5\] | CDR_STEP | O | Toggles each time the CDR moves to the next/previous phase | CMOS |
| uio\[6\] | LPBK_EN | I | Internal loopback enable (TX serial bit → RX samplers, bypassing the CML driver and the RX amplifier) | CMOS |
| uio\[7\] | DBG_DIG | O | Digital debug output (selected by DEBUG_ENABLE) | CMOS |

**ANALOG (`ua`, `analog_pins: 6`):**

| Pin | Symbol | Dir | Description | Electrical |
| -- | -- | -- | -- | -- |
| ua\[0\] | TXP | O | TX differential (+) | CML, 200 Ω load to VDPWR on chip |
| ua\[1\] | TXN | O | TX differential (−) | CML, 200 Ω load to VDPWR on chip |
| ua\[2\] | RXP | I | RX differential (+) | High impedance; 100 Ω differential termination **on the board** at the pins |
| ua\[3\] | RXN | I | RX differential (−) | High impedance; 100 Ω differential termination **on the board** at the pins |
| ua\[4\] | DBG_ANA | O | Analog debug multiplexer output (ANA_CONFIG.DBG_ANA_SEL) | Analog, 0–1.8 V, 220 kΩ source resistance, high impedance when off |
| ua\[5\] | VCTRL_EXT | I/O | VCO control voltage: sense, or force when ANA_CONFIG.VCTRL_EXT_EN = 1 (open-loop VCO test) | Analog, 0–1.8 V |

The digital pins are the hardened macro's (`src/digital/serdesphy_digital.v`); `src/project.v` is the tile's Tiny Tapeout stub and `src/serdesphy_tile_model.v` the RTL model of the whole tile (macro + behavioral analog blocks) that the UVM regression runs.

All analog pins are thin-oxide (1.8 V) circuits: keep them within 0–1.8 V. Each TT analog pin path adds about 125 Ω in series (a 3.3 V-gated transmission gate and 50 Ω) and about 5 pF. That is why the receiver termination belongs on the board at the RX pins (a termination inside the chip would sit behind the path's resistance and divide the signal), and why the transmitter needs no separate back-termination: the path's series resistance is the source termination.


### 3.2 Tile layout

![Tile layout](tile.png)

The tile is a Tiny Tapeout analog 4×2 (682.6 × 225.8 µm, `gds/tt_um_raybello_serdesphy_top.gds`). The hardened digital macro (320 × 202 µm) sits at the west edge with its pins straight under the digital TT pins; the analog blocks are east of it: the TX CML driver, RX amplifier and bias generator along the bottom; the PLL (phase detector, charge pump, loop filter, VCO, divider) across the top with the RX samplers next to the VCO's phase outputs; the debug mux and the VCTRL_EXT switch at the top right. The `ua[]` wires run in a strip under the macro to the analog pins at the bottom left. Two pairs of full-height VDPWR / VGND straps (east of the macro, east edge) are the supply pins; the macro's power stripes and every block's supplies are routed to them. Layout, checks and export: `tools/tile` (README §8).
---

## 4\. DETAILED FUNCTIONAL DESCRIPTION

### 4.1 Clock Architecture

The device operates from a single 24 MHz reference clock (CLK_REF). One PLL generates every high-speed clock.

**Clock Domains:**

* **CLK_24M:** Reference clock domain (all CSRs, FIFO control, word assembly)
* **CLK_240M:** PLL phase 0 (10× reference). Clocks the TX serializer and the whole RX path after the samplers.
* **PH\[9:0\]:** the ten PLL phases. They only clock the ten RX phase samplers; no clock is ever multiplexed between phases. The CDR selects *which sample* is the bit and issues a bit-valid strobe in the CLK_240M domain, so a frequency offset between two chips is followed by the selection rotating, never by a clock switch.

**Clock domain crossings (digital macro):** every crossing between CLK_24M and the CLK_240M domains goes through a 2-FF synchroniser (quasi-static levels: enables, RX_EN, TEST_MODE, PLL / CDR lock, the I²C pins), a Gray-pointer asynchronous FIFO (RX FIFO, 240 → 24 MHz) or a toggle handshake (TX word hand-off, PRBS mismatches, RX FIFO overflow, lock-detector windows). The sampler outputs are retimed into CLK_240M before the CDR. Each domain has its own reset synchroniser (asynchronous assert, synchronous release). PLL_BYPASS switches both CLK_240M trees to CLK_REF through clock muxes.

**PLL architecture:** tri-state PFD → charge pump (CP_CURRENT) → passive loop filter → 5-stage current-starved ring VCO (VCO_TRIM coarse, vctrl fine) → ÷10 feedback. The ring's five taps and their complements are ten phases spaced T/10 ≈ 417 ps apart (0.1 UI at 240 Mbps).

**PLL Specifications:**

| Parameter | Min | Typ | Max | Unit |
| -- | -- | -- | -- | -- |
| Input frequency | 23.5 | 24.0 | 24.5 | MHz |
| Output frequency | 235 | 240 | 245 | MHz |
| Multiplication ratio | — | 10 | — | — |
| Lock time | — | 8 | 10 | µs |
| Jitter (RMS) | — | 50 | 100 | ps |
| VCO tuning range (all trim codes) | ≤200 | — | ≥300 | MHz |
| Output phases | — | 10 | — | — |
| Phase position error (vs k·T/10) | — | — | ±0.05 | UI |

Simulated values for every PLL block are in the analog status table (§12) (transistor-level VCO: 97–341 MHz over all trim codes). The behavioral RTL model used by the UVM regression spans about 160–315 MHz (see §5.5).

### 4.2 Transmit Datapath

The transmit path accepts 4-bit nibbles on TXD (a nibble on every CLK_REF cycle TX_VALID is high, low nibble first; documented rate 12 MHz = 6 MB/s) and sends them as Manchester chips at 240 Mchip/s. The line carries at most one byte per 3 reference cycles (8 MB/s), so the 12 MHz nibble rate never overflows the FIFO; a sustained rate above 8 MB/s (TX_VALID high on more than 2 of every 3 cycles) overflows it.

**TX Signal Flow:**

1. **Word Assembler:** holds the low nibble and writes {high, low} into the TX FIFO on the high nibble's cycle (no wait states). TX_EN or TX_FIFO_EN low restarts it at a low nibble
2. **TX FIFO:** 4-deep × 8-bit, CLK_24M. A write to a full FIFO is discarded and sets FIFO_ERR
3. **Word stage:** takes the next byte from the FIFO (DATA_SELECT.TX_DATA_SEL = 1) or the PRBS generator (TX_DATA_SEL = 0), at most one per 3 CLK_24M cycles, while TX_EN = 1, TX_IDLE = 0 and the PLL lock detector is locked. Hands it to the 240 MHz domain with a toggle handshake
4. **Serializer + Manchester encoder (CLK_240M):** sends each byte as a start chip (1) followed by 16 Manchester chips (0 → 10, 1 → 01, MSB first), one chip per cycle (4.17 ns), then holds the line low: ≥ 13 low chips between words (30 chips per word slot). With nothing to send the line stays low. The chip is retimed on PLL phase 0 next to the driver
5. **CML Driver:** NMOS differential pair switched rail-to-rail by std-cell pre-drivers, 200 Ω on-chip loads to VDPWR, programmable tail current (ANA_CONFIG.TX_SWING); the TT pad path's ~125 Ω series resistance acts as source termination. A 1 pF on-chip capacitor across the outputs (two 0.5 pF MIMs in anti-parallel) slows the driver's edge to ~0.6 ns, so the reflections described below arrive inside the rising edge instead of after it

**TX link: edges, reflections and board guidelines.** Neither end of the link can be impedance-matched: each TT analog pin has about 125 Ω in series and 5 pF (2 pF at the pin, 3 pF behind 1 nH), so an edge reflects back and forth between the two pad paths over the 5 cm line (0.6 ns round trip). Without the on-chip edge capacitor this showed as a 17 % dip about 1.2 ns after every edge at the receiver (18 % at the worst corner) and up to 7.5 ns to settle within ±5 %. Simulated causes, one change at a time (TX_SWING 2, tt): an ideal 50 Ω source removes it (0.9 % ripple); removing the pad capacitance at both ends brings the 0.3–0.7 UI window ripple from 35 % to 5 %; a 0 cm line removes the dip but leaves 12 % of slow settling through the pads; a 20 cm line raises the dip to 37 %; the pad inductance, a common-mode termination, the load resistance and the simulator's integration method change nothing. With the 1 pF edge capacitor the dip is ≤ 4.2 % and settling ≤ 2.9 ns at every corner, for 4 mV of eye height at tt (324 → 320 mV) and no extra current; slowing the pre-driver instead does better at tt but collapses at the slow corners (eye width 0.92 UI at ss 85 °C). The edge that remains still settles through the pads' RC (26 % peak-to-peak in the 0.3–0.7 UI window: it is the edge still arriving, not ringing, and only removing the pad capacitance at both ends brings it near 5 %); the far-end eye stays ≥ 255 mV at every corner, 2.5× the 100 mV spec. On the board:

* Keep the TX-to-RX traces short: the dip grows with the line delay (≤ 5 cm: < 5 %; 20 cm: ~28 % even with the edge capacitor). Route TXP / TXN (and RXP / RXN) as a 100 Ω differential pair with equal lengths.
* Terminate at the receiver: 100 Ω across RXP / RXN, as close to the pins as possible. A split termination (2 × 50 Ω to a decoupled centre tap) is fine but does not reduce this ripple (it is differential).
* Add no capacitance at the pins: no test points, ESD arrays or probe pads on these traces; every picofarad at a pin adds to the reflection.
* Do not back-terminate the TX pins on the board unless the line is long: a 100 Ω shunt across TXP / TXN cuts the window ripple from 35 % to 13 % but halves the swing (eye 324 → 175 mV, width 0.74 UI); with a long line use it together with TX_SWING 3.

**PRBS Generator:**

* Polynomial: x⁷ + x⁶ + 1 (starts from state 0x7F after reset)
* Output width: 8 bits parallel
* Update rate: one byte per word sent (up to 8 MB/s)
* Selected by TX_DATA_SEL = 0; needs TX_PRBS_EN = 1 (the FIFO is not used)

**FIFO Characteristics (TX and RX):**

| Parameter | Value |
| -- | -- |
| Depth | 4 words |
| Width (internal) | 8 bits |
| Width (external) | 4 bits (low nibble first) |
| TX write | CLK_24M; a nibble on every TX_VALID cycle, a byte on every second (documented rate 12 MHz nibbles) |
| TX read | at most one byte per 3 CLK_24M cycles (8 MB/s) |
| RX write / read | CLK_240M (decoded bytes) / CLK_24M (one byte per 2 cycles); the RX FIFO cannot overflow at line rate |
| Overflow action | FIFO_ERR set, the byte is discarded |

### 4.3 Receive Datapath

The receive path recovers the 240 Mchip/s differential signal and presents each received byte as two 4-bit nibbles on RXD (low nibble first), one nibble per CLK_REF cycle with RX_VALID high: a byte every 2 reference cycles while the RX FIFO holds data, so RX_VALID can stay high on consecutive cycles.

**RX Signal Flow:**

1. **Limiting Amplifier:** high-impedance input (100 Ω termination on the board), AC-coupled multi-stage NMOS differential-pair limiting amplifier with offset cancellation, CML-to-CMOS converter
2. **Phase Samplers:** ten flip-flops sample the amplified data on the ten PLL phases (0.1 UI apart) every bit period; a two-stage retimer brings the ten samples into the CLK_240M domain (10× oversampling)
3. **Phase Picker (CDR):** finds the data transitions among the ten samples, votes early/late over a window of bits, and moves the selected sampling phase one step (T/10) toward the eye centre. Wrapping from phase 9 to phase 0 (or back) slips one bit, which the deserializer absorbs, so any frequency offset within the tracking range is followed indefinitely.
4. **Chip qualification:** the picker delivers 1 chip per CLK_240M cycle (0 or 2 when the selection wraps between phase 9 and phase 0). Chips are taken while RX_EN = 1 and the CDR is tracking: set at the first CDR_LOCK, held through idle gaps (so a burst after an idle gap is received while CDR_LOCK re-acquires), cleared by a 256-cycle window whose edges are mostly misplaced (noise, the CDR_LOCK unlock test with edges present)
5. **Framer + Manchester Decoder:** a word is an 18-chip window: a low chip, the start chip (1), then 8 valid Manchester pairs (10 = 0, 01 = 1, MSB first). The window is unique, so every byte value, 0x00 and 0xFF included, decodes exactly once; the byte is decoded straight from the window
6. **RX FIFO:** 4-deep × 8-bit asynchronous FIFO (Gray pointers), written at CLK_240M, read at CLK_24M. Needs RX_FIFO_EN = 1
7. **Word Disassembler:** reads the FIFO head in place: low nibble, then high nibble (and pop), 2 CLK_24M cycles per byte, back to back (12 MB/s > the 8 MB/s line, so the RX FIFO cannot overflow at line rate)

With DATA_SELECT.RX_DATA_SEL = 1, RXD shows the PRBS checker's error count saturated at 0xF and RX_VALID is high while the checker is enabled and seeded (synced).

**CDR Specifications:**

| Parameter | Min | Typ | Max | Unit |
| -- | -- | -- | -- | -- |
| Phase resolution | — | 0.1 | — | UI |
| Frequency tracking range (continuous traffic) | ±2000 | ±5000 | — | ppm |
| Frequency tracking range (bursty traffic) | longest idle gap × offset ≤ 0.25 UI (≈ 120 idle chips at ±2000 ppm) | | | |
| Lock time (from first data, PRBS-7) | — | 1.1 | 5 | µs |
| Votes per phase step K | 2 | 4 | 16 | edges (CDR_GAIN) |
| Sampling position in the chip after lock | 0.3 | 0.5 | 0.7 | UI |

Values from the RTL CDR regression (`tools/osic bash uvm_tb/unit/run_cdr_unit.sh`: samplers + picker with an RX clock offset and 60 ps edge jitter, every chip or word checked) and the UVM `cdr_freq_offset_test` at ±2000 ppm. With no edges (an idle line) the picker cannot correct its phase, so the phase drifts by gap × offset during idle gaps: that sets the bursty-traffic limit.

**PRBS Checker:**

* Enabled by RX_EN and RX_PRBS_CHK_EN (independent of RX_FIFO_EN); checks every decoded byte
* Self-seeds from the first byte after RX_ALIGN_RST or reset (its low 7 bits are the LFSR state), then compares each following byte with the predicted PRBS-7 byte
* One count per mismatched byte; 8-bit counter saturating at 255 (RXD shows it saturated at 0xF with RX_DATA_SEL = 1)
* PRBS_ERR (STATUS\[6\], uo\[6\]): sticky, set by any mismatch, cleared by a STATUS read
* RX_ALIGN_RST re-seeds the checker and clears the count and PRBS_ERR. A lost or extra byte puts the checker out of step (every following byte mismatches) until RX_ALIGN_RST

### 4.4 Manchester Encoding

Manchester encoding ensures DC balance and embedded clock recovery. Each data bit is encoded as a transition:

* Logic 0: High-to-Low transition at bit center (chips 10)
* Logic 1: Low-to-High transition at bit center (chips 01)

**Word format on the line:** start chip (1), 16 chips of Manchester (MSB first), then ≥ 13 low chips before the next word (17 chips per word, one word per 30-chip slot at full rate). The receiver frames on the low chip before the start chip.

**Encoding Properties:**

* Doubles symbol rate (1 bit → 2 chips)
* At least one transition per bit inside a word
* DC balance: ±0 over each bit's two chips
* Run length: at most 2 chips inside a word; the line is low between words

### 4.5 Digital loopback (TEST_MODE)

TEST_MODE (ui\[7\], synchronised on chip) is a digital loopback for bring-up of the digital datapath without the analog receiver: the RX datapath takes the TX serializer's chips directly, one per CLK_240M cycle (no RX amplifier, samplers or CDR), and the analog RX amplifier and the CDR are kept off (CDR_LOCK stays 0). The PLL must be running and locked (the TX sends only with the lock detector locked) and TX_EN / RX_EN set as for normal operation; the RX FIFO, RXD / RX_VALID and the PRBS checker then see exactly what the TX sends. LPBK_EN (uio\[6\]) is the analog loopback instead: it feeds the TX chip to the RX samplers, so it exercises the samplers and the CDR.

---

## 5\. REGISTER DESCRIPTION

All configuration and status registers (CSRs) are accessible via I²C slave interface at address 0x42 (7-bit). All registers are 8 bits wide with byte-level addressing.

| Address | Register | Access | Reset |
| -- | -- | -- | -- |
| 0x00 | PHY_ENABLE | R/W | 0x02 |
| 0x01 | TX_CONFIG | R/W | 0x00 |
| 0x02 | RX_CONFIG | R/W | 0x00 |
| 0x03 | DATA_SELECT | R/W | 0x00 |
| 0x04 | PLL_CONFIG | R/W | 0x68 |
| 0x05 | CDR_CONFIG | R/W | 0x14 |
| 0x06 | STATUS | R (clear-on-read stickies) | — |
| 0x07 | DEBUG_ENABLE | R/W | 0x00 |
| 0x08 | ANA_CONFIG | R/W | 0x42 |
| 0x09–0x0F | — | read 0, writes ignored | — |
| ≥ 0x10 | — | read 0, writes ignored (no aliasing onto 0x00–0x0F) | — |

Reserved bits read 0 and ignore writes. Multi-byte reads and writes auto-increment the register address; incrementing past 0x0F leaves the range (reads 0, writes ignored) until the next register-address byte.

### 5.1 PHY_ENABLE (Address 0x00)

| Bit | Name | R/W | Default | Description |
| -- | -- | -- | -- | -- |
| 0 | PHY_EN | R/W | 0 | PHY global enable (0=off, 1=on) |
| 1 | ISO_EN | R/W | 1 | Analog isolation (0=connected, 1=isolated): bias generator off when set |
| 7:2 | — | — | 0 | Reserved |

**Functional Description:**

PHY_EN = 0 holds the TX / RX datapaths, FIFOs, PRBS logic and CDR in reset and turns the PLL off (PLL_LOCK low); the I²C slave and the CSRs stay active. ISO_EN disables the analog bias generator (and so every analog block) when set. During power-up, PHY_EN must remain 0 until supply voltages stabilize.

### 5.2 TX_CONFIG (Address 0x01)

| Bit | Name | R/W | Default | Description |
| -- | -- | -- | -- | -- |
| 0 | TX_EN | R/W | 0 | Enable transmit datapath and CML driver |
| 1 | TX_FIFO_EN | R/W | 0 | Enable the word assembler and TX FIFO (TXD input) |
| 2 | TX_PRBS_EN | R/W | 0 | Enable PRBS generator |
| 3 | TX_IDLE | R/W | 0 | Stop sending new words (the word in flight completes; the line stays low) |
| 7:4 | — | — | 0 | Reserved |

**Register Interactions:**

* DATA_SELECT.TX_DATA_SEL picks the source: 0 = PRBS (needs TX_PRBS_EN = 1), 1 = FIFO (needs TX_FIFO_EN = 1)
* TX_IDLE overrides all data sources; the TX FIFO keeps its contents and still accepts nibbles
* Words are sent only while the PLL lock detector is locked

### 5.3 RX_CONFIG (Address 0x02)

| Bit | Name | R/W | Default | Description |
| -- | -- | -- | -- | -- |
| 0 | RX_EN | R/W | 0 | Enable receive datapath, limiting amplifier and CDR |
| 1 | RX_FIFO_EN | R/W | 0 | Enable RX FIFO (writes and RXD output) |
| 2 | RX_PRBS_CHK_EN | R/W | 0 | Enable PRBS checker |
| 3 | RX_ALIGN_RST | W (self-clearing) | 0 | Re-seed the PRBS checker; clear its error count and PRBS_ERR |
| 7:4 | — | — | 0 | Reserved |

**Functional Description:**

RX_ALIGN_RST is self-clearing: writing 1 gives a one-cycle pulse and the bit reads back 0. The checker then seeds itself from the next decoded byte. RX_PRBS_CHK_EN requires PRBS data on the serial input.

### 5.4 DATA_SELECT (Address 0x03)

| Bit | Name | R/W | Default | Description |
| -- | -- | -- | -- | -- |
| 0 | TX_DATA_SEL | R/W | 0 | TX source: 0=PRBS, 1=FIFO |
| 1 | RX_DATA_SEL | R/W | 0 | RXD output: 0=RX FIFO nibbles, 1=PRBS error count (saturated at 0xF; RX_VALID = checker synced) |
| 7:2 | — | — | 0 | Reserved |

**Note:**

A change of TX_DATA_SEL takes effect at the next word: the word in flight completes from the old source.

### 5.5 PLL_CONFIG (Address 0x04)

| Bit | Name | R/W | Default | Description |
| -- | -- | -- | -- | -- |
| 3:0 | VCO_TRIM | R/W | 0x8 | VCO frequency coarse trim (current DAC: base + code × iref/12) |
| 5:4 | CP_CURRENT | R/W | 0x2 | Charge pump current select |
| 6 | PLL_RST | R/W | 1 | PLL reset (active high) |
| 7 | PLL_BYPASS | R/W | 0 | Bypass PLL (test mode): the CLK_240M logic runs from CLK_REF; the PLL and its lock detector are off, so PLL_LOCK stays 0 and the TX sends nothing |

**VCO_TRIM Encoding:** monotonic; code 0x8 centres the nominal chip at 240 MHz with vctrl mid-range. The simulated frequency of every code of the transistor-level VCO and the code each process corner needs are on the [VCO page](modules/pll_vco.md).

Behavioral RTL model (UVM regression):

| Value | Frequency |
| -- | -- |
| 0x0 | \~200 MHz |
| 0x8 | \~240 MHz (nominal) |
| 0xF | \~275 MHz |

The behavioral model uses a linear 5 MHz/step coarse map around the 240 MHz
nominal point. Combined with the +/-40 MHz fine range this gives a total VCO
range of approximately 160-315 MHz. The 4-bit trim is a coarse centering knob;
the continuous loop-filter control provides the fine frequency setting.

**CP_CURRENT Encoding:**

| Value | Current |
| -- | -- |
| 0x0 | 10 µA |
| 0x1 | 20 µA |
| 0x2 | 40 µA (default) |
| 0x3 | 80 µA (fast acquisition; loop bandwidth ≈ f_ref/8 — not for continuous use) |

### 5.6 CDR_CONFIG (Address 0x05)

| Bit | Name | R/W | Default | Description |
| -- | -- | -- | -- | -- |
| 2:0 | CDR_GAIN | R/W | 0x4 | Net early/late votes per phase step (see below) |
| 3 | CDR_FAST_LOCK | R/W | 0 | Acquisition mode: K = 2 until the first CDR_LOCK, then CDR_GAIN |
| 4 | CDR_RST | R/W | 1 | CDR reset (active high): phase picker to phase 0, counters cleared. The CDR is also held in reset while RX_EN = 0 or TEST_MODE = 1 |
| 7:5 | — | — | 0 | Reserved |

**CDR_GAIN:** every data edge votes early or late; when the net count reaches K the picked phase moves one step (0.1 UI) and the count restarts. K = 2 (0x3), 4 (0x4, default), 8 (0x5), 16 (0x6); 0x0–0x2 behave as 0x3, 0x7 as 0x6. Smaller K tracks larger frequency offsets and locks faster; larger K filters more noise. After an idle gap of 16 or more CLK_240M cycles without an edge, the first edge discards the votes from before the gap and steps the phase in its own direction, and the next 8 edges use K = 1, so the phase catches up at the start of a burst. Recommended range: 0x3–0x5.

### 5.7 STATUS (Address 0x06, Read-Only)

| Bit | Name | R | Description |
| -- | -- | -- | -- |
| 0 | PLL_LOCK | R | PLL frequency lock indicator (same as the uo\[4\] pin) |
| 1 | CDR_LOCK | R | CDR phase lock indicator (same as the uo\[5\] pin) |
| 2 | TX_FIFO_FULL | R | TX FIFO full flag |
| 3 | TX_FIFO_EMPTY | R | TX FIFO empty flag |
| 4 | RX_FIFO_FULL | R | RX FIFO full flag (read-side view) |
| 5 | RX_FIFO_EMPTY | R | RX FIFO empty flag |
| 6 | PRBS_ERR | R | PRBS error detected (sticky, clear on STATUS read) |
| 7 | FIFO_ERR | R | TX or RX FIFO overflow or underflow (sticky, clear on STATUS read) |

**Status Flags:**

* PLL_LOCK (from the PLL controller): the PLL lock detector counts the PLL output edges over windows of 32 reference cycles (320 expected); a window within ±6 edges (±1.875 %) is good. 2 good windows in a row lock it, 2 bad windows in a row unlock it, and a stopped PLL clock unlocks it at the second window end without a count (watchdog, ≤ 64 reference cycles). PLL_LOCK follows a few reference cycles after the detector locks (and, with VCO_AUTOTRIM = 1, after the calibration ends); a loss must last 240 reference cycles (10 µs) before PLL_LOCK clears (immediately with PHY_EN = 0)
* CDR_LOCK asserts when, over a 256-cycle window (CLK_240M), at least 16 data edges were seen and at least 7/8 of them landed within ±1.5 phase steps of where the current pick expects them; it clears when fewer than 3/4 do or the window holds fewer than 4 edges (no data). Steady phase steps while following a frequency offset do not affect it. It reaches STATUS and the pin through a 2-FF synchroniser. An idle gap longer than a window clears CDR_LOCK, but the RX keeps receiving (§4.3)
* PRBS_ERR and FIFO_ERR are sticky and cleared by a read of STATUS (an event in the same cycle as the read wins, so none is lost); reading other registers does not clear them. RX_ALIGN_RST also clears PRBS_ERR

### 5.8 DEBUG_ENABLE (Address 0x07)

| Bit | Name | R/W | Default | Description |
| -- | -- | -- | -- | -- |
| 0 | DBG_VCTRL | R/W | 0 | Shortcut: route VCO control voltage to DBG_ANA (same as DBG_ANA_SEL = 1) |
| 1 | DBG_PD | R/W | 0 | Route the CDR's late votes (one CLK_240M cycle per vote) to DBG_DIG (uio\[7\]) |
| 2 | DBG_FIFO | R/W | 0 | Route "TX or RX FIFO full" to DBG_DIG (uio\[7\]) |
| 7:3 | — | — | 0 | Reserved |

**Note:** DBG_PD takes priority over DBG_FIFO; with neither set DBG_DIG is 0. DBG_VCTRL applies only while ANA_CONFIG.DBG_ANA_SEL = 0.

### 5.9 ANA_CONFIG (Address 0x08)

| Bit | Name | R/W | Default | Description |
| -- | -- | -- | -- | -- |
| 1:0 | TX_SWING | R/W | 0x2 | CML tail current: 0=4 mA, 1=5.3 mA, 2=6.7 mA, 3=8 mA (simulated far-end eye height through both pad paths and 5 cm of board: ≈200 / – / 330 / 390 mV, see the [TX page](modules/tx_cml.md)) |
| 4:2 | DBG_ANA_SEL | R/W | 0 | DBG_ANA source: 0=off (high-Z), 1=vctrl (charge-pump output), 3=bias reference (`serdes_bias` vcm). Sources 2, 4 and 5 (loop-filter zero node, RX common mode, VDPWR/2) are not wired in this tile: their mux gates have no input |
| 5 | VCTRL_EXT_EN | R/W | 0 | Connect VCTRL_EXT (ua\[5\]) to the VCO control node (with PLL_RST = 1: open-loop VCO) |
| 6 | VCO_AUTOTRIM | R/W | 1 | After PLL_RST release, calibrate VCO_TRIM: first the VCO_TRIM start code written over I²C (PLL_CONFIG\[3:0\]; a per-corner code from the [VCO page](modules/pll_vco.md) is kept when it locks), otherwise a 4-bit successive-approximation search over all 16 codes, MSB first, each code given ~11 µs to settle and lock (≤ ~65 µs in all). Each step is decided by the frequency the lock detector measures (VCO too fast clears the bit, too slow or no clock keeps it), so it needs no vctrl window comparator (the tile has none). PLL_LOCK stays low until the calibration ends, and stays low if no code locks; PLL_CONFIG.VCO_TRIM keeps reading the start code. 0: VCO_TRIM drives the VCO as written (VCTRL_EXT on ua\[5\] shows where vctrl settles) |
| 7 | — | — | 0 | Reserved |

---

## 6\. I²C INTERFACE TIMING

### 6.1 AC Characteristics

| Parameter | Symbol | Min | Max | Unit |
| -- | -- | -- | -- | -- |
| SCL clock frequency (Fast mode, guaranteed) | f_SCL | 0 | 400 | kHz |
| SCL clock frequency (with t_LOW ≥ 0.5 µs) | f_SCL | 0 | 1000 | kHz |
| SCL low period | t_LOW | 0.5 | — | µs |
| SCL high period | t_HIGH | 0.26 | — | µs |
| SDA setup time | t_SU | 100 | — | ns |
| SDA hold time | t_HD | 0 | — | ns |
| Start condition hold | t_HD:STA | 0.6 | — | µs |
| Stop condition setup | t_SU:STO | 0.6 | — | µs |
| SCL ↓ to slave SDA output valid (ACK / read data) | t_VD | 0.33 | 0.38 | µs |
| Suppressed spike width | t_SP | — | 83 | ns |

The slave runs on CLK_REF (24 MHz) and needs no other clock: SDA and SCL pass a 2-FF synchroniser and a 3-sample debounce (a level must be stable for 3 consecutive CLK_REF cycles), and SCL is delayed 2 more cycles so SDA is sampled after it settles. The slave drives SDA 8–9 CLK_REF cycles after an SCL falling edge (t_VD; simulated 354–370 ns), which is why t_LOW ≥ 0.5 µs. Timings scale with the CLK_REF period. SDA is open-drain (the slave only pulls low); the slave does not stretch SCL.

### 6.2 Transaction Format

**Write Operation:**

```
START | ADDR(0x42) + W | ACK | REG_ADDR | ACK | DATA | ACK | STOP
```

**Read Operation:**

```
START | ADDR(0x42) + W | ACK | REG_ADDR | ACK |
START | ADDR(0x42) + R | ACK | DATA | NACK | STOP
```

More DATA bytes in a write (each ACKed), or ACKs from the host in a read, continue at the next register address (auto-increment). The register address survives a repeated START or a STOP, so a read may also follow a separate address write. Other device addresses are not acknowledged; the slave then ignores the bus until the next START.

---

## 7\. ELECTRICAL CHARACTERISTICS

### 7.1 Absolute Maximum Ratings

| Parameter | Min | Max | Unit |
| -- | -- | -- | -- |
| Supply (VDPWR) | −0.3 | 2.0 | V |
| Input voltage (digital) | −0.3 | VDPWR+0.3 | V |
| Analog pins (ua\[5:0\]) | −0.3 | VDPWR+0.3 | V |
| Storage temperature | −65 | 150 | °C |

### 7.2 Recommended Operating Conditions

| Parameter | Min | Typ | Max | Unit |
| -- | -- | -- | -- | -- |
| Supply (VDPWR) | 1.62 | 1.8 | 1.98 | V |
| Operating temperature | −40 | 25 | 85 | °C |
| Reference clock frequency | 23.5 | 24.0 | 24.5 | MHz |

Analog blocks are simulated over tt/ss/ff/sf/fs × {−40, 27, 85 °C} × {1.62, 1.80, 1.98 V}.

### 7.3 DC Characteristics (T_A = 25°C, VDPWR = 1.8V)

| Parameter | Condition | Min | Typ | Max | Unit |
| -- | -- | -- | -- | -- | -- |
| Logic high input (V_IH) | Digital pins | 0.7×VDPWR | — | VDPWR | V |
| Logic low input (V_IL) | Digital pins | 0 | — | 0.3×VDPWR | V |
| Logic high output (V_OH) | I_OH = −2 mA | 0.8×VDPWR | — | — | V |
| Logic low output (V_OL) | I_OL = 2 mA | — | — | 0.2×VDPWR | V |
| Differential input sensitivity | RXP/RXN | 25 | — | — | mV_pp |
| Far-end eye height | 100 Ω at RX pins, 5 cm, TX_SWING=2 | 100 | 330 | — | mV |
| Supply current (active) | PHY_EN=1, TX+RX | — | 12 | 18 | mA |
| Supply current (idle) | PHY_EN=0 | — | 100 | 200 | µA |

---

## 8\. TYPICAL APPLICATION

### 8.1 Loopback Test Configuration

![Loopback Test Circuit](./typ_ckt.svg)

**Initialization Sequence:**

 1. Apply VDPWR
 2. Assert RST_N low for ≥10 CLK_REF cycles
 3. Configure I²C: Write 0x01 to PHY_ENABLE (enable PHY, analog connected)
 4. Write 0x28 to PLL_CONFIG (release PLL reset; VCO_TRIM 0x8, CP_CURRENT 0x2)
 5. Poll STATUS\[0\] until PLL_LOCK asserts
 6. Write 0x05 to TX_CONFIG (enable TX with PRBS)
 7. Write 0x00 to DATA_SELECT (select PRBS source)
 8. Write 0x04 to CDR_CONFIG (release CDR reset; CDR_GAIN 0x4)
 9. Write 0x05 to RX_CONFIG (enable RX with PRBS check)
10. Poll STATUS\[1\] until CDR_LOCK asserts
11. Optionally write 0x0D to RX_CONFIG (RX_ALIGN_RST: re-seed the checker, clear the count and PRBS_ERR)
12. Monitor STATUS\[6\] / uo\[6\] (PRBS_ERR should remain low); with DATA_SELECT = 0x02, RXD shows the error count

For FIFO data instead of PRBS: TX_CONFIG = 0x03, DATA_SELECT = 0x01, RX_CONFIG = 0x03; drive nibbles on TXD with TX_VALID and read them on RXD / RX_VALID (low nibble first).

For an external loop, wire TXP→RXP and TXN→RXN on the board with a 100 Ω resistor across RXP/RXN at the pins. For an on-chip loop without external wiring, set LPBK_EN (uio\[6\]) high: the TX serial bit then drives the RX samplers directly (the CML driver and the RX amplifier are not in that loop; use the external loop to test them).

### 8.2 Bring-up aids

* Count PLL_DIV16 (uio\[2\]) and FB_DIV (uio\[4\]) with the demo board's RP2040: 15 MHz and 24 MHz when locked.
* Digital datapath without the analog receiver: TEST_MODE (ui\[7\]) high, then the sequence of §8.1 without step 10 (CDR_LOCK stays 0 in this mode; data and PRBS checking work without it, §4.5).
* Open-loop VCO: PLL_RST = 1, ANA_CONFIG.VCTRL_EXT_EN = 1, sweep a voltage on VCTRL_EXT (ua\[5\]) and count PLL_DIV16 for each VCO_TRIM code; compare with the tuning curves on the [VCO page](modules/pll_vco.md).
* Observe vctrl / the loop-filter zero node / bias on DBG_ANA (ua\[4\]) with a high-impedance probe. The pin has a 220 kΩ series isolation resistor, so a probe draws at most ~4 µA from the selected node (the PLL stays locked; a few degrees of static phase shift with a 1 MΩ probe). Use a 10 MΩ (×10) probe for accurate DC: a 1 MΩ probe reads ~80 % of the node voltage. Bandwidth is ~40 kHz: DC levels and slow trends, not loop transients.

---

## 9\. MECHANICAL DATA

### 9.1 Package Information

Tiny Tapeout chip: the design occupies a 4×2 analog tile (682.6 × 225.8 µm) on the shared die; pins are reached through the TT carrier board.

---

## 10\. ORDERING INFORMATION

Not applicable (Tiny Tapeout shuttle project).

---

## 11\. REVISION HISTORY

| Rev | Date | Description | Author |
| -- | -- | -- | -- |
| v0.0.1 | 17/12/25 | Initial Draft | Ray Bello |
| v0.1.0 | 07/12/26 | Analog tile: TX/RX/debug on ua\[5:0\], 1.8 V only, CML TX, phase-picking CDR on the PLL phases, ANA_CONFIG register, analog status section | Ray Bello |
| v0.1.1 | 11/12/26 | Digital sections matched to the RTL: 4-deep FIFOs, start-chip word framing, RX data qualified by CDR tracking, TEST_MODE digital loopback, register map / STATUS clear-on-read, PLL lock detector, I²C timing | Ray Bello |

---

## 12\. ANALOG IMPLEMENTATION STATUS

Each analog module has a page with its schematic, every simulation (corners, waveforms, annotated plots) and a pass/fail table against its specification. One command reruns a module's tests and rewrites its page and this table: `tools/regress <module>` (all modules: `tools/regress`).

<!-- AUTO:analog-status BEGIN -->

_Generated by `tools/regress` from the module tests in `analog/sim/`. Each plot is the simulation it describes; module pages with the same content: [modules/](modules/)._

| Module | Status | Extracted layout | Key results |
|:---|:--|:--|:------|
| Bias generator and distribution (serdes_bias) | pass | pass | output current (tt, 27 °C, 1.80 V): 8.87 µA; output-to-output spread: 0.00 %; output current min over PVT: 6.09 µA |
| PLL VCO (pll_vco) | pass | pass | corners lockable at 240 MHz: 47 of 47; Kvco at lock point: 154 MHz/V; phase position error (max \|·\|): 0.029 UI |
| PLL phase-frequency detector (pll_pfd) | pass | pass | small-signal gain around 0 (normalised): 1.079; reset pulse min over corners: 195 ps |
| PLL charge pump (pll_cp) | pass | pass | max \|mismatch\| in 0.5–1.3 V, all codes: 3.61 %; worst \|mismatch\| over PVT, code 2: 6.67 %; static phase offset from CP (max \|·\|): 18.4 ps |
| PLL loop filter and loop dynamics (pll_lf) | pass | pass | crossover, code 2 (default): 1.66 MHz; phase margin, code 2: 61 °; worst phase margin, code 2, filter corners × Kvco ±30 % × I_cp (bias ×0.6 … ×1.4): 50 ° |
| PLL feedback divider ÷10 (pll_div) | pass | pass | division ratio at 240 MHz: 10.000; max clock with ÷10 correct (worst corner): 1500 MHz |
| PLL closed loop (pll) | pass | pass | lock time (±0.1 %) after reset, tt: 1.08 µs; lock time (±0.1 %) after reset, ss: 2.07 µs; period jitter (deterministic) RMS, tt: 0.17 ps |
| TX CML driver (tx_cml) | pass | pass | far-end eye height, TX_SWING 2: 320 mV; worst far-end eye height over corners, TX_SWING 2: 255 mV; supply current, TX_SWING 2: 6.46 mA |
| RX limiting amplifier (rx_la) | pass | pass | mid-band gain (min over corners): 36.8 dB; smallest error-free input: 5 mV p-p; chip errors at 25 mV, worst corner: 0 |
| CDR phase samplers (rx_samplers) | pass | pass | sampling-grid error max \|·\|, tt: 0.006 UI; phases in order, tt: 1; sampling-grid error max \|·\|, ss: 0.009 UI |
| Analog debug multiplexer (dbg_mux) | pass | pass | gate on-resistance, max over 0–1.8 V: 5.70 kΩ; gate on-resistance, worst corner: 10.71 kΩ; channel resistance in → pin, tt: 221 kΩ |
| PLL random jitter (VCO device noise) | pass | – | PLL absolute jitter (RMS), VCO noise: 1.5 ps |
| Device mismatch, Monte Carlo (rx_la, pll_cp) | pass | – | samples with chip errors at 25 mV: 0 of 30; worst edge jitter p-p at 25 mV: 0.122 UI; CP mismatch \|mean\| + 3σ: 5.6 % |

### 12.1 Bias generator and distribution (serdes_bias)

**PASS**: 9 specifications met, 0 failed (simulated 2026-12-08 02:02).

ook-asic-radio's `bias_gen` (I = VDD/3 / R with an OTA and a high_po poly reference, enable-gated) supplies 60 µA, which an NMOS/PMOS mirror pair splits into five 10 µA outputs: VCO, charge pump, RX amplifier, TX driver and a spare. Because the reference is a poly resistor, the corners here combine MOS and resistor corners (`hh`/`ll`). Schematic: [`analog/xschem/serdes_bias.sch`](../analog/xschem/serdes_bias.sch), generator [`serdes_misc.py`](../analog/xschem/gen/serdes_misc.py).

| Parameter | Condition | Measured | Spec | Check |
|:-----|:----|:---|:---|:-|
| output current (tt, 27 °C, 1.80 V) (VDD/3 reference) | mean of 5 outputs | 8.87 µA | 8.50 … 11.00 µA | pass |
| output-to-output spread | tt, systematic | 0.00 % | ≤ 2.00 % | pass |
| output current min over PVT (every block is verified down to this iref) | 63 corners incl. hh/ll | 6.09 µA | ≥ 6.00 µA | pass |
| output current max over PVT (every block is verified up to this iref) | 63 corners incl. hh/ll | 13.29 µA | ≤ 14.00 µA | pass |
| supply current incl. 5 × 10 µA outputs | tt | 206 µA | ≤ 250 µA | pass |
| vcm output | tt (2/3 VDD) | 1.201 V | 1.150 … 1.250 V | pass |
| compliance (within 5 %) up to | tt | 1.18 V | ≥ 1.00 V | pass |
| settled (±2 %) after supply ramp start | tt, 10 µs ramp | 10.3 µs | ≤ 15.0 µs | pass |
| supply current, en = 0 | tt | 0.009 µA | ≤ 1.000 µA | pass |

| Analysis | Result |
|:----|:--------|
| **Bias output current across process (MOS + resistor) / temperature / supply.** Mean output current at every corner. The reference is VDD/3 across a poly resistor, so the resistor corners (hh/ll) and the supply move it; the VCO trim calibration and the PLL loop absorb this spread. | ![bias_pvt](modules/bias/bias_pvt.png) |
| **Output compliance (iref_vco, tt).** One output's current vs. the voltage at its load. The blocks' NMOS diode inputs sit at 0.5–0.9 V, well inside the flat region. | ![bias_compliance](modules/bias/bias_compliance.png) |
| **Power-up: VDD and en ramp 0 → 1.8 V in 10 µs (tt).** The reference has no zero-current state to get stuck in: the output follows the supply ramp and settles as soon as VDD is up. | ![bias_powerup](modules/bias/bias_powerup.png) |

**Extracted layout (PEX): PASS**: 9 specifications met, 0 failed (simulated 2026-12-10 06:38; blocks simulated from their R + C extraction: `bias_gen`, `serdes_bias`; PVT sweeps at nominal and the four extremes). Page: [modules/pex/bias.md](modules/pex/bias.md).

| Metric | Schematic | Extracted | Change | Spec | |
|:--|--:|--:|--:|:--|:-:|
| output current (tt, 27 °C, 1.80 V) | 8.87 µA | 8.86 µA | -0.2 % | 8.50 … 11.00 | pass |
| output-to-output spread | 0.00 % | 0.02 % |  | ≤ 2.00 | pass |
| output current min over PVT | 6.09 µA | 6.09 µA | -0.0 % | ≥ 6.00 | pass |
| output current max over PVT | 13.29 µA | 13.26 µA | -0.3 % | ≤ 14.00 | pass |
| supply current incl. 5 × 10 µA outputs | 206 µA | 206 µA | -0.2 % | ≤ 250 | pass |
| vcm output | 1.201 V | 1.201 V | -0.0 % | 1.150 … 1.250 | pass |
| compliance (within 5 %) up to | 1.18 V | 1.18 V | +0.0 % | ≥ 1.00 | pass |
| settled (±2 %) after supply ramp start | 10.3 µs | 10.4 µs | +0.2 % | ≤ 15.0 | pass |
| supply current, en = 0 | 0.009 µA | 0.009 µA | +0.4 % | ≤ 1.000 | pass |

| Analysis (extracted layout) | Result |
|:----|:--------|
| **Bias output current across process (MOS + resistor) / temperature / supply.** Mean output current at every corner. The reference is VDD/3 across a poly resistor, so the resistor corners (hh/ll) and the supply move it; the VCO trim calibration and the PLL loop absorb this spread. | ![bias_pvt](modules/pex/bias/bias_pvt.png) |
| **Output compliance (iref_vco, tt).** One output's current vs. the voltage at its load. The blocks' NMOS diode inputs sit at 0.5–0.9 V, well inside the flat region. | ![bias_compliance](modules/pex/bias/bias_compliance.png) |
| **Power-up: VDD and en ramp 0 → 1.8 V in 10 µs (tt).** The reference has no zero-current state to get stuck in: the output follows the supply ramp and settles as soon as VDD is up. | ![bias_powerup](modules/pex/bias/bias_powerup.png) |

**Layout quality (bias_gen, `01b4d6b`)**: worst gradient-induced mismatch 0.021 %; worst centroid offset 2.14 µm; worst IR drop VDD 0.55 mV; worst IR drop VSS 0.65 mV; worst J / J_max 0.05. Full report: [modules/layout/bias_gen.md](modules/layout/bias_gen.md).

| Layout analysis | Result |
|:----|:--------|
| **Simplified layout.** Simplified view (diffusion, poly, met1–met4, MIM in flat colours) for reading the floorplan at datasheet size. | ![render_simple](modules/layout/bias_gen/render_simple.png) |
| **Matched groups.** Each matched group zoomed: member gate fingers in their colour, member centroids (X), the common centroid (★), source→drain arrows and hatched dummies. Good is X marks on top of the ★, equal arrow patterns and dummies at the row ends; the title gives the mismatch a 1 %/100 µm gradient would cause. | ![match_groups](modules/layout/bias_gen/match_groups.png) |

**Layout quality (serdes_bias, `656e41d+wt`)**: worst gradient-induced mismatch 0.050 %; worst centroid offset 5.00 µm; worst IR drop VDD 1.22 mV; worst IR drop VSS 1.01 mV; worst J / J_max 0.05. Full report: [modules/layout/serdes_bias.md](modules/layout/serdes_bias.md).

| Layout metric | eec5be2 | 656e41d+wt |
|:--|--:|--:|
| device-area utilisation (%) | 43.1 | 43.4 |
| weighted placement cost (HPWL) (µm) | 291 | 140 |
| worst critical-net C (fF) | 78.9 | 78.1 |
| worst gradient-induced mismatch (%) | 0.742 | 0.050 |
| worst centroid offset (µm) | 51.35 | 5.00 |
| worst IR drop VDD (mV) | 1.19 | 1.22 |
| worst IR drop VSS (mV) | 1.01 | 1.01 |
| m3 window density max (%) | 35 | 37 |
| worst antenna ratio / limit () | 0.01 | 0.01 |

| Layout analysis | Result |
|:----|:--------|
| **Simplified layout, before / after.** Simplified view (diffusion, poly, met1–met4, MIM in flat colours) for reading the floorplan at datasheet size. | ![ba_render_simple](modules/layout/serdes_bias/ba_render_simple.png) |
| **Matched groups, before / after.** Each matched group zoomed: member gate fingers in their colour, member centroids (X), the common centroid (★), source→drain arrows and hatched dummies. Good is X marks on top of the ★, equal arrow patterns and dummies at the row ends; the title gives the mismatch a 1 %/100 µm gradient would cause. | ![ba_match_groups](modules/layout/serdes_bias/ba_match_groups.png) |

### 12.2 PLL VCO (pll_vco)

**PASS**: 17 specifications met, 0 failed (simulated 2026-12-09 08:44).

5-stage current-starved ring oscillator: 240 MHz nominal, coarse `VCO_TRIM[3:0]` (current DAC from the bias reference), fine `vctrl` from the loop filter (degenerated V→I), 5 buffered taps giving 10 phases at T/10 for the phase-picking CDR. Schematic: [`analog/xschem/pll_vco.sch`](../analog/xschem/pll_vco.sch), generator [`pll_vco.py`](../analog/xschem/gen/pll_vco.py).

| Parameter | Condition | Measured | Spec | Check |
|:-----|:----|:---|:---|:-|
| f at trim 8, vctrl 0.9 V | tt 27 °C 1.80 V | 235 MHz | 215 … 265 MHz | pass |
| lock vctrl at trim 8 | tt 27 °C 1.80 V | 0.93 V | 0.60 … 1.20 V | pass |
| tuning range low (trim 0, min vctrl) | tt 27 °C 1.80 V | 109 MHz | ≤ 200 MHz | pass |
| tuning range high (trim 15, max vctrl) | tt 27 °C 1.80 V | 327 MHz | ≥ 300 MHz | pass |
| coarse step (min … max) | vctrl 0.9 V | 7.5 … 9.5 MHz | — |  |
| coarse steps monotonic | all codes | 1 | ≥ 1 | pass |
| fine range / largest coarse step | trim 8, vctrl window | 9.58 × | ≥ 1.3 × | pass |
| Kvco at lock point | trim 8, tt 27 °C 1.80 V | 154 MHz/V | 50 … 300 MHz/V | pass |
| worst-case lock margin over PVT | ss -40° 1.62 | 0.13 V | ≥ 0.10 V | pass |
| corners lockable at 240 MHz | 45 PVT + iref ×0.6 / ×1.4 | 47 of 47 | ≥ 47 of 47 | pass |
| phase position error (max \|·\|) (sampling-point error for the CDR) | tt, lock point | 0.029 UI | ≤ 0.050 UI | pass |
| phase spacing error (max \|·\|) (complements inherit the tap duty error) | tt, lock point | 121 ps | — |  |
| ten phases in order | tt, lock point | 1 | ≥ 1 | pass |
| tap duty cycle (min) | tt, lock point | 52.8 % | 45.0 … 55.0 % | pass |
| tap duty cycle (max) | tt, lock point | 52.9 % | 45.0 … 55.0 % | pass |
| supply current at lock (incl. iref) (budget raised from 200 µA: the ring stages are 8 units of the bias diode, so the layout's ring-node wiring (~22 fF) is a small part of the node C) | tt 27 °C 1.80 V | 245 µA | ≤ 300 µA | pass |
| normalised supply sensitivity | tt 27 °C, around 1.80 V | -0.17 | -1.50 … 1.50 | pass |
| en = 0 stops the ring | tt | 1 | ≥ 1 | pass |
| supply current, en = 0 (excl. iref) | tt 27 °C | 0.01 µA | ≤ 1.00 µA | pass |

**Notes**
- Ideal 10 µA `iref`; the bias generator's spread (7–13 µA, bias.md) is covered by the ±30 % columns of the coverage plot.
- Phase outputs are loaded with 5 fF each; layout parasitics will lower all frequencies (re-run with `--pex` once the layout exists).
- Rising-edge order for the CDR: ph0, ~ph1, ph2, ~ph3, ph4, ~ph0, ph1, ~ph2, ph3, ~ph4.

| Analysis | Result |
|:----|:--------|
| **VCO tuning curves, all trim codes (tt, 27 °C, 1.80 V).** Frequency vs. vctrl for every VCO_TRIM code at the nominal corner. The red band is the required PLL output; the blue band the charge pump's linear output range. Trim 8 crosses 240 MHz near mid-range, so the loop has headroom both ways. | ![vco_tuning](modules/pll_vco/vco_tuning.png) |
| **VCO gain vs. vctrl (tt, 27 °C, 1.80 V).** Kvco = df/dvctrl. The PLL loop filter is sized for the value at the lock point; the spread across codes and vctrl sets the loop-bandwidth variation. | ![vco_kvco](modules/pll_vco/vco_kvco.png) |
| **VCO coverage at every PVT corner (bar: trim 0 @ min vctrl … trim 15 @ max vctrl).** Tuning span at all 45 process/temperature/supply corners plus ±30 % bias current (the bias generator's spread). Green: some trim code puts the 240 MHz lock point inside the charge-pump range with ≥ 0.1 V to spare. | ![vco_pvt_coverage](modules/pll_vco/vco_pvt_coverage.png) |
| **Best VCO_TRIM code for 240 MHz per corner (auto-trim result).** The trim code (from 0/3/6/9/12/15) that centres the 240 MHz lock point in the vctrl window. The digital auto-trim must reach this spread; firmware can also set it over I²C. | ![vco_trim_map](modules/pll_vco/vco_trim_map.png) |
| **VCO taps at the lock point (240.2 MHz, tt).** Top: the five buffered taps. Bottom: the ten rising edges (taps and complements) and how far each gap and each edge position is from ideal. The CDR needs the ten sampling points in order and within ±0.05 UI of k·T/10; the falling-edge (complement) phases carry the taps' duty error. | ![vco_phases](modules/pll_vco/vco_phases.png) |
| **VCO supply sensitivity (tt, 27 °C, trim 8, vctrl 0.93 V).** Frequency vs. supply with control fixed. Supply ripple turns into jitter through this slope, so it sets how quiet the VCO's supply must be. | ![vco_supply](modules/pll_vco/vco_supply.png) |

**Extracted layout (PEX): PASS**: 17 specifications met, 0 failed (simulated 2026-12-11 01:17; blocks simulated from their R + C extraction: `pll_vco`; PVT sweeps at nominal and the four extremes). Page: [modules/pex/pll_vco.md](modules/pex/pll_vco.md).

| Metric | Schematic | Extracted | Change | Spec | |
|:--|--:|--:|--:|:--|:-:|
| f at trim 8, vctrl 0.9 V | 235 MHz | 233 MHz | -0.9 % | 215 … 265 | pass |
| lock vctrl at trim 8 | 0.93 V | 0.95 V | +1.7 % | 0.60 … 1.20 | pass |
| tuning range low (trim 0, min vctrl) | 109 MHz | 107 MHz | -2.5 % | ≤ 200 | pass |
| tuning range high (trim 15, max vctrl) | 327 MHz | 325 MHz | -0.7 % | ≥ 300 | pass |
| coarse step (min … max) | 7.5 … 9.5 MHz | 6.8 … 10.9 MHz |  |  |  |
| coarse steps monotonic | 1  | 1  | +0.0 % | ≥ 1 | pass |
| fine range / largest coarse step | 9.58 × | 8.21 × | -14.3 % | ≥ 1.3 | pass |
| Kvco at lock point | 154 MHz/V | 150 MHz/V | -3.1 % | 50 … 300 | pass |
| worst-case lock margin over PVT | 0.13 V | 0.16 V | +22.2 % | ≥ 0.10 | pass |
| corners lockable at 240 MHz | 47 of 7 | 7 of 7 | -85.1 % | ≥ 7 | pass |
| phase position error (max \|·\|) | 0.029 UI | 0.014 UI | -50.6 % | ≤ 0.050 | pass |
| phase spacing error (max \|·\|) | 121 ps | 94 ps | -22.4 % |  |  |
| ten phases in order | 1  | 1  | +0.0 % | ≥ 1 | pass |
| tap duty cycle (min) | 52.8 % | 50.6 % | -4.3 % | 45.0 … 55.0 | pass |
| tap duty cycle (max) | 52.9 % | 51.0 % | -3.6 % | 45.0 … 55.0 | pass |
| supply current at lock (incl. iref) | 245 µA | 287 µA | +17.0 % | ≤ 300 | pass |
| normalised supply sensitivity | -0.17  | -0.36  | -114.9 % | -1.50 … 1.50 | pass |
| en = 0 stops the ring | 1  | 1  | +0.0 % | ≥ 1 | pass |
| supply current, en = 0 (excl. iref) | 0.01 µA | 0.01 µA | +10.9 % | ≤ 1.00 | pass |

| Analysis (extracted layout) | Result |
|:----|:--------|
| **VCO tuning curves, all trim codes (tt, 27 °C, 1.80 V).** Frequency vs. vctrl for every VCO_TRIM code at the nominal corner. The red band is the required PLL output; the blue band the charge pump's linear output range. Trim 8 crosses 240 MHz near mid-range, so the loop has headroom both ways. | ![vco_tuning](modules/pex/pll_vco/vco_tuning.png) |
| **VCO gain vs. vctrl (tt, 27 °C, 1.80 V).** Kvco = df/dvctrl. The PLL loop filter is sized for the value at the lock point; the spread across codes and vctrl sets the loop-bandwidth variation. | ![vco_kvco](modules/pex/pll_vco/vco_kvco.png) |
| **VCO coverage at every PVT corner (bar: trim 0 @ min vctrl … trim 15 @ max vctrl).** Tuning span at all 45 process/temperature/supply corners plus ±30 % bias current (the bias generator's spread). Green: some trim code puts the 240 MHz lock point inside the charge-pump range with ≥ 0.1 V to spare. | ![vco_pvt_coverage](modules/pex/pll_vco/vco_pvt_coverage.png) |
| **Best VCO_TRIM code for 240 MHz per corner (auto-trim result).** The trim code (from 0/3/6/9/12/15) that centres the 240 MHz lock point in the vctrl window. The digital auto-trim must reach this spread; firmware can also set it over I²C. | ![vco_trim_map](modules/pex/pll_vco/vco_trim_map.png) |
| **VCO taps at the lock point (240.4 MHz, tt).** Top: the five buffered taps. Bottom: the ten rising edges (taps and complements) and how far each gap and each edge position is from ideal. The CDR needs the ten sampling points in order and within ±0.05 UI of k·T/10; the falling-edge (complement) phases carry the taps' duty error. | ![vco_phases](modules/pex/pll_vco/vco_phases.png) |
| **VCO supply sensitivity (tt, 27 °C, trim 8, vctrl 0.95 V).** Frequency vs. supply with control fixed. Supply ripple turns into jitter through this slope, so it sets how quiet the VCO's supply must be. | ![vco_supply](modules/pex/pll_vco/vco_supply.png) |

**Layout quality (pll_vco, `8e9e1a1+wt`)**: worst clock-to-high-Z coupling 1.2 fF; worst gradient-induced mismatch 0.561 %; worst centroid offset 28.73 µm; worst IR drop VDD 6.89 mV; worst IR drop VSS 6.38 mV. Full report: [modules/layout/pll_vco.md](modules/layout/pll_vco.md).

| Layout analysis | Result |
|:----|:--------|
| **Simplified layout.** Simplified view (diffusion, poly, met1–met4, MIM in flat colours) for reading the floorplan at datasheet size. | ![render_simple](modules/layout/pll_vco/render_simple.png) |
| **Net capacitance (extracted).** Extracted capacitance of the block's main nets, split into C to supply / substrate (blue) and coupling to other signal nets (orange); ★ marks the nets that set performance. Shorter bars are better; a dashed line is the wiring C the schematic already assumes. | ![pex_cbars](modules/layout/pll_vco/pex_cbars.png) |
| **Matched groups.** Each matched group zoomed: member gate fingers in their colour, member centroids (X), the common centroid (★), source→drain arrows and hatched dummies. Good is X marks on top of the ★, equal arrow patterns and dummies at the row ends; the title gives the mismatch a 1 %/100 µm gradient would cause. | ![match_groups](modules/layout/pll_vco/match_groups.png) |

### 12.3 PLL phase-frequency detector (pll_pfd)

**PASS**: 7 specifications met, 0 failed (simulated 2026-12-09 17:23).

Tri-state PFD from sky130_fd_sc_hd cells: two resettable flip-flops (D = 1) clocked by the reference and the feedback clock; when both outputs are high one AOI cell (a21oi: NOT(up AND dn OR NOT rst_n)) drives both RESET_B pins, resetting them. The reset pulse (both outputs high together) removes the dead zone. Schematic: [`analog/xschem/pll_pfd.sch`](../analog/xschem/pll_pfd.sch), generator [`pll.py`](../analog/xschem/gen/pll.py).

| Parameter | Condition | Measured | Spec | Check |
|:-----|:----|:---|:---|:-|
| small-signal gain around 0 (normalised) | tt, \|Δt\| ≤ 200 ps | 1.079 | 0.900 … 1.100 | pass |
| linearity error over ±0.8 T | tt | 0.04 % of T | ≤ 3.00 % of T | pass |
| reset pulse width at Δt = 0 | tt 27 °C 1.80 V | 288 ps | 150 … 800 ps | pass |
| reset pulse min over corners | 15 corners | 195 ps | ≥ 150 ps | pass |
| reset pulse max over corners | 15 corners | 456 ps | ≤ 800 ps | pass |
| frequency detection sign correct | 16–32 MHz feedback | 1 | ≥ 1 | pass |
| outputs low while rst_n = 0 (max V) | tt | 0.001 V | ≤ 0.100 V | pass |

| Analysis | Result |
|:----|:--------|
| **PFD phase transfer (tt), 24 MHz.** Left: average up − down output vs. the delay of the feedback clock over almost a full period. Right: the ±200 ps region; a dead zone would show as a flat step around zero. | ![pfd_transfer](modules/pll_pfd/pfd_transfer.png) |
| **PFD reset pulse width at Δt = 0 across corners.** Width of the simultaneous up/down pulse at zero phase error. It must exceed the charge-pump switches' turn-on (no dead zone) at the fast corner and stay small at the slow one. | ![pfd_reset_pvt](modules/pll_pfd/pfd_reset_pvt.png) |
| **Frequency detection: the sign always pulls f_fb toward f_ref.** With the feedback at a different frequency the PFD output keeps the sign that moves the VCO toward lock (up when the feedback is slow), so the PLL cannot false-lock. | ![pfd_frequency](modules/pll_pfd/pfd_frequency.png) |

**Extracted layout (PEX): PASS**: 7 specifications met, 0 failed (simulated 2026-12-10 22:45; blocks simulated from their R + C extraction: `pll_pfd`; PVT sweeps at nominal and the four extremes). Page: [modules/pex/pll_pfd.md](modules/pex/pll_pfd.md).

| Metric | Schematic | Extracted | Change | Spec | |
|:--|--:|--:|--:|:--|:-:|
| small-signal gain around 0 (normalised) | 1.079  | 1.056  | -2.1 % | 0.900 … 1.100 | pass |
| linearity error over ±0.8 T | 0.04 % of T | 0.05 % of T | +53.6 % | ≤ 3.00 | pass |
| reset pulse width at Δt = 0 | 288 ps | 466 ps | +61.9 % | 150 … 800 | pass |
| reset pulse min over corners | 195 ps | 312 ps | +59.6 % | ≥ 150 | pass |
| reset pulse max over corners | 456 ps | 748 ps | +64.1 % | ≤ 800 | pass |
| frequency detection sign correct | 1  | 1  | +0.0 % | ≥ 1 | pass |
| outputs low while rst_n = 0 (max V) | 0.001 V | 0.001 V | -20.9 % | ≤ 0.100 | pass |

| Analysis (extracted layout) | Result |
|:----|:--------|
| **PFD phase transfer (tt), 24 MHz.** Left: average up − down output vs. the delay of the feedback clock over almost a full period. Right: the ±200 ps region; a dead zone would show as a flat step around zero. | ![pfd_transfer](modules/pex/pll_pfd/pfd_transfer.png) |
| **PFD reset pulse width at Δt = 0 across corners.** Width of the simultaneous up/down pulse at zero phase error. It must exceed the charge-pump switches' turn-on (no dead zone) at the fast corner and stay small at the slow one. | ![pfd_reset_pvt](modules/pex/pll_pfd/pfd_reset_pvt.png) |
| **Frequency detection: the sign always pulls f_fb toward f_ref.** With the feedback at a different frequency the PFD output keeps the sign that moves the VCO toward lock (up when the feedback is slow), so the PLL cannot false-lock. | ![pfd_frequency](modules/pex/pll_pfd/pfd_frequency.png) |

**Layout quality (pll_pfd, `d0d0d5c+wt`)**: worst differential ΔC 42 %; m3 window density max 7 %; worst latch-up distance 6.3 µm; worst antenna ratio / limit 0.08; extracted specs met 100 %. Full report: [modules/layout/pll_pfd.md](modules/layout/pll_pfd.md).

| Layout analysis | Result |
|:----|:--------|
| **Simplified layout.** Simplified view (diffusion, poly, met1–met4, MIM in flat colours) for reading the floorplan at datasheet size. | ![render_simple](modules/layout/pll_pfd/render_simple.png) |
| **Net capacitance (extracted).** Extracted capacitance of the block's main nets, split into C to supply / substrate (blue) and coupling to other signal nets (orange); ★ marks the nets that set performance. Shorter bars are better; a dashed line is the wiring C the schematic already assumes. | ![pex_cbars](modules/layout/pll_pfd/pex_cbars.png) |

### 12.4 PLL charge pump (pll_cp)

**PASS**: 16 specifications met, 0 failed (simulated 2026-12-07 22:51).

Current-steering charge pump with 10 / 20 / 40 / 80 µA settings (`CP_CURRENT`, thermometer `isel[2:0]`). The down current comes from switched NMOS mirror legs, the up current from an identical replica set mirrored 1:1 through a PMOS diode; idle current is steered into a dummy node that a unity-gain buffer (complementary low-Vt OTAs) holds at vctrl, so the sources never switch off and switching causes no charge sharing. Schematic: [`analog/xschem/pll_cp.sch`](../analog/xschem/pll_cp.sch), generator [`pll.py`](../analog/xschem/gen/pll.py).

| Parameter | Condition | Measured | Spec | Check |
|:-----|:----|:---|:---|:-|
| I_up at 0.9 V, code 0 | tt 27 °C 1.80 V | 9.9 µA | 9.0 … 11.0 µA | pass |
| I_dn at 0.9 V, code 0 | tt 27 °C 1.80 V | 10.0 µA | 9.0 … 11.0 µA | pass |
| compliance (both within ±10 %), code 0 | tt | 0.20 … 1.68 V | — |  |
| I_up at 0.9 V, code 1 | tt 27 °C 1.80 V | 19.7 µA | 18.0 … 22.0 µA | pass |
| I_dn at 0.9 V, code 1 | tt 27 °C 1.80 V | 20.0 µA | 18.0 … 22.0 µA | pass |
| compliance (both within ±10 %), code 1 | tt | 0.20 … 1.64 V | — |  |
| I_up at 0.9 V, code 2 | tt 27 °C 1.80 V | 39.3 µA | 36.0 … 44.0 µA | pass |
| I_dn at 0.9 V, code 2 | tt 27 °C 1.80 V | 40.0 µA | 36.0 … 44.0 µA | pass |
| compliance (both within ±10 %), code 2 | tt | 0.22 … 1.60 V | — |  |
| compliance low edge, code 2 | tt | 0.22 V | ≤ 0.50 V | pass |
| compliance high edge, code 2 | tt | 1.60 V | ≥ 1.30 V | pass |
| I_up at 0.9 V, code 3 | tt 27 °C 1.80 V | 77.8 µA | 72.0 … 88.0 µA | pass |
| I_dn at 0.9 V, code 3 | tt 27 °C 1.80 V | 79.7 µA | 72.0 … 88.0 µA | pass |
| compliance (both within ±10 %), code 3 | tt | 0.24 … 1.50 V | — |  |
| max \|mismatch\| in 0.5–1.3 V, all codes | tt 27 °C 1.80 V | 3.61 % | ≤ 5.00 % | pass |
| worst \|mismatch\| over PVT, code 2 | 45 corners | 6.67 % | ≤ 10.00 % | pass |
| current spread over PVT, code 2 | 45 corners | 38.5 … 40.2 µA | — |  |
| min current over PVT, code 2 | 45 corners | 38.5 µA | ≥ 36.0 µA | pass |
| max current over PVT, code 2 | 45 corners | 40.2 µA | ≤ 44.0 µA | pass |
| idle output current at 0.9 V (up = dn = 0) | tt, code 2 | 0.00 nA | ≤ 50.00 nA | pass |
| static phase offset from CP (max \|·\|) | tt, code 2, vctrl 0.5–1.3 V | 18.4 ps | ≤ 50.0 ps | pass |

| Analysis | Result |
|:----|:--------|
| **Charge-pump currents vs. output voltage (tt, 27 °C, 1.80 V).** Up (solid) and down (dashed) currents for every CP_CURRENT code. The flat region must cover the VCO's control range (blue). | ![cp_currents](modules/pll_cp/cp_currents.png) |
| **Up/down current mismatch (tt).** Mismatch between up and down currents. In lock, mismatch is cancelled by a static phase offset and leaks a reference spur onto vctrl, so it is kept small over the control range. | ![cp_mismatch](modules/pll_cp/cp_mismatch.png) |
| **Code 2 (40 µA) across PVT, ideal 10 µA reference.** Current and worst-case mismatch at every corner for the default setting. The absolute current tracks the bias reference (ideal here); the PLL bandwidth scales with it. | ![cp_pvt](modules/pll_cp/cp_pvt.png) |
| **Simultaneous 300 ps up + dn pulses (PFD reset), code 2, tt.** Charge left on vctrl when up and dn pulse together, as they do every cycle in lock. The loop cancels it with a static phase offset between reference and feedback. | ![cp_charge](modules/pll_cp/cp_charge.png) |

**Extracted layout (PEX): PASS**: 16 specifications met, 0 failed (simulated 2026-12-09 14:41; blocks simulated from their R + C extraction: `pll_cp`; PVT sweeps at nominal and the four extremes). Page: [modules/pex/pll_cp.md](modules/pex/pll_cp.md).

| Metric | Schematic | Extracted | Change | Spec | |
|:--|--:|--:|--:|:--|:-:|
| I_up at 0.9 V, code 0 | 9.9 µA | 9.9 µA | -0.3 % | 9.0 … 11.0 | pass |
| I_dn at 0.9 V, code 0 | 10.0 µA | 10.0 µA | -0.0 % | 9.0 … 11.0 | pass |
| compliance (both within ±10 %), code 0 | 0.20 … 1.68 V | 0.20 … 1.68 V |  |  |  |
| I_up at 0.9 V, code 1 | 19.7 µA | 19.7 µA | -0.3 % | 18.0 … 22.0 | pass |
| I_dn at 0.9 V, code 1 | 20.0 µA | 20.0 µA | +0.0 % | 18.0 … 22.0 | pass |
| compliance (both within ±10 %), code 1 | 0.20 … 1.64 V | 0.20 … 1.64 V |  |  |  |
| I_up at 0.9 V, code 2 | 39.3 µA | 39.1 µA | -0.3 % | 36.0 … 44.0 | pass |
| I_dn at 0.9 V, code 2 | 40.0 µA | 40.0 µA | +0.0 % | 36.0 … 44.0 | pass |
| compliance (both within ±10 %), code 2 | 0.22 … 1.60 V | 0.22 … 1.60 V |  |  |  |
| compliance low edge, code 2 | 0.22 V | 0.22 V | +0.0 % | ≤ 0.50 | pass |
| compliance high edge, code 2 | 1.60 V | 1.60 V | +0.0 % | ≥ 1.30 | pass |
| I_up at 0.9 V, code 3 | 77.8 µA | 77.6 µA | -0.3 % | 72.0 … 88.0 | pass |
| I_dn at 0.9 V, code 3 | 79.7 µA | 79.8 µA | +0.0 % | 72.0 … 88.0 | pass |
| compliance (both within ±10 %), code 3 | 0.24 … 1.50 V | 0.24 … 1.50 V |  |  |  |
| max \|mismatch\| in 0.5–1.3 V, all codes | 3.61 % | 3.84 % | +6.4 % | ≤ 5.00 | pass |
| worst \|mismatch\| over PVT, code 2 | 6.67 % | 5.62 % | -15.6 % | ≤ 10.00 | pass |
| current spread over PVT, code 2 | 38.5 … 40.2 µA | 38.5 … 40.2 µA |  |  |  |
| min current over PVT, code 2 | 38.5 µA | 38.5 µA | -0.1 % | ≥ 36.0 | pass |
| max current over PVT, code 2 | 40.2 µA | 40.2 µA | -0.1 % | ≤ 44.0 | pass |
| idle output current at 0.9 V (up = dn = 0) | 0.00 nA | 0.00 nA | -96.9 % | ≤ 50.00 | pass |
| static phase offset from CP (max \|·\|) | 18.4 ps | 31.7 ps | +72.5 % | ≤ 50.0 | pass |

| Analysis (extracted layout) | Result |
|:----|:--------|
| **Charge-pump currents vs. output voltage (tt, 27 °C, 1.80 V).** Up (solid) and down (dashed) currents for every CP_CURRENT code. The flat region must cover the VCO's control range (blue). | ![cp_currents](modules/pex/pll_cp/cp_currents.png) |
| **Up/down current mismatch (tt).** Mismatch between up and down currents. In lock, mismatch is cancelled by a static phase offset and leaks a reference spur onto vctrl, so it is kept small over the control range. | ![cp_mismatch](modules/pex/pll_cp/cp_mismatch.png) |
| **Code 2 (40 µA) across PVT, ideal 10 µA reference.** Current and worst-case mismatch at every corner for the default setting. The absolute current tracks the bias reference (ideal here); the PLL bandwidth scales with it. | ![cp_pvt](modules/pex/pll_cp/cp_pvt.png) |
| **Simultaneous 300 ps up + dn pulses (PFD reset), code 2, tt.** Charge left on vctrl when up and dn pulse together, as they do every cycle in lock. The loop cancels it with a static phase offset between reference and feedback. | ![cp_charge](modules/pex/pll_cp/cp_charge.png) |

**Layout quality (pll_cp, `eec5be2`)**: worst clock-to-high-Z coupling 1.82 fF; worst differential ΔC 197 %; worst gradient-induced mismatch 0.275 %; worst centroid offset 27.53 µm; worst IR drop VDD 3.21 mV. Full report: [modules/layout/pll_cp.md](modules/layout/pll_cp.md).

| Layout analysis | Result |
|:----|:--------|
| **Simplified layout.** Simplified view (diffusion, poly, met1–met4, MIM in flat colours) for reading the floorplan at datasheet size. | ![render_simple](modules/layout/pll_cp/render_simple.png) |
| **Coupling matrix (extracted).** Coupling capacitance between every pair of the block's main nets (log colour), nets grouped by class (label colour: red clock, purple bias, blue high-Z). Red boxes mark a clock-class net coupling to a bias or high-impedance net: good is no red box. | ![pex_coupling](modules/layout/pll_cp/pex_coupling.png) |
| **Matched groups.** Each matched group zoomed: member gate fingers in their colour, member centroids (X), the common centroid (★), source→drain arrows and hatched dummies. Good is X marks on top of the ★, equal arrow patterns and dummies at the row ends; the title gives the mismatch a 1 %/100 µm gradient would cause. | ![match_groups](modules/layout/pll_cp/match_groups.png) |
| **Layout sensitivity.** How much the headline metric (static phase offset) moves when one net's extracted capacitance is removed (blue) or doubled (orange), simulated on the extracted netlist at tt. The longest bars are the nets where layout effort pays off. | ![sens_tornado](modules/layout/pll_cp/sens_tornado.png) |

### 12.5 PLL loop filter and loop dynamics (pll_lf)

**PASS**: 10 specifications met, 0 failed (simulated 2026-12-09 08:48).

Passive third-order loop filter: series R (xhigh poly) + C1 (thin-oxide MOS capacitor) to ground, with C2 (MIM) directly on vctrl. Sized for a ~2 MHz loop bandwidth and ~60° phase margin at the default 40 µA pump current. The loop analysis uses the *measured* filter impedance, the VCO gain from [pll_vco](modules/pll_vco.md) and the pump currents from [pll_cp](modules/pll_cp.md). Schematic: [`analog/xschem/pll_lf.sch`](../analog/xschem/pll_lf.sch).

| Parameter | Condition | Measured | Spec | Check |
|:-----|:----|:---|:---|:-|
| C1 + C2 at vctrl 0.9 V | tt | 17.3 pF | 15.0 … 22.0 pF | pass |
| C at 0.7 V / C at 0.9 V | tt | 0.94 | ≥ 0.85 | pass |
| crossover, code 2 (default) | tt | 1.66 MHz | 0.50 … 2.40 MHz | pass |
| phase margin, code 2 | tt | 61 ° | ≥ 50 ° | pass |
| closed-loop −3 dB bandwidth, code 2 | tt | 2.51 MHz | — |  |
| phase margin, code 0 | tt, fc 0.57 MHz | 42 ° | ≥ 40 ° | pass |
| phase margin, code 1 | tt, fc 0.93 MHz | 53 ° | ≥ 40 ° | pass |
| phase margin, code 3 | tt, fc 3.06 MHz | 61 ° | ≥ 40 ° | pass |
| crossover, code 3 (fastest) (f_ref/6: below the sampled-loop limit (~f_ref/π) with margin; code 3 is for fast acquisition) | tt | 3.06 MHz | ≤ 4.00 MHz | pass |
| worst phase margin, code 2, filter corners × Kvco ±30 % × I_cp (bias ×0.6 … ×1.4) | fs 85°C 1.62 V, Kvco ×0.7, I_cp ×0.6 | 50 ° | ≥ 45 ° | pass |
| crossover range, code 2, same set | corners × Kvco ±30 % × I_cp | 0.81 … 2.84 MHz | — |  |
| max crossover, code 2, same set (below the sampled-loop limit (~f_ref/π) with margin) | corners × Kvco ±30 % × I_cp | 2.84 MHz | ≤ 4.00 MHz | pass |

**Component values (tt)**
- R ≈ 0.5 kΩ (real part of Z at 50 MHz), C1 + C2 ≈ 17.3 pF at 0.9 V
- Loop inputs: Kvco = 154 MHz/V (pll_vco), I_cp = 9.9, 19.7, 39.3, 77.8 µA (pll_cp), N = 10, f_ref = 24 MHz.

| Analysis | Result |
|:----|:--------|
| **Loop-filter capacitance vs. bias (MOS C1).** The thin-oxide MOS capacitor only has its full value in inversion: below ~0.6 V the capacitance (and so the loop zero) moves. The auto-trimmed lock point stays in 0.7–1.1 V. | ![lf_cv](modules/pll_lf/lf_cv.png) |
| **Loop gain with the measured filter (tt), Kvco 154 MHz/V, N = 10.** Open-loop Bode plot for each CP_CURRENT code: dots mark the unity-gain crossover. The default setting stays below f_ref/10, where the continuous-time model is accurate; the sampled-loop stability limit is near f_ref/π. | ![lf_bode](modules/pll_lf/lf_bode.png) |
| **Closed-loop transfer (reference phase → VCO phase / N).** Closed-loop response: peaking reflects the phase margin; the bandwidth sets lock time and how much VCO noise the loop removes. | ![lf_closed](modules/pll_lf/lf_closed.png) |

**Extracted layout (PEX): PASS**: 10 specifications met, 0 failed (simulated 2026-12-09 12:25; blocks simulated from their R + C extraction: `pll_lf`; PVT sweeps at nominal and the four extremes). Page: [modules/pex/pll_lf.md](modules/pex/pll_lf.md).

| Metric | Schematic | Extracted | Change | Spec | |
|:--|--:|--:|--:|:--|:-:|
| C1 + C2 at vctrl 0.9 V | 17.3 pF | 17.5 pF | +1.2 % | 15.0 … 22.0 | pass |
| C at 0.7 V / C at 0.9 V | 0.94  | 0.94  | +0.1 % | ≥ 0.85 | pass |
| crossover, code 2 (default) | 1.66 MHz | 1.59 MHz | -4.7 % | 0.50 … 2.40 | pass |
| phase margin, code 2 | 61 ° | 61 ° | -0.5 % | ≥ 50 | pass |
| closed-loop −3 dB bandwidth, code 2 | 2.51 MHz | 2.51 MHz | +0.0 % |  |  |
| phase margin, code 0 | 42 ° | 41 ° | -1.6 % | ≥ 40 | pass |
| phase margin, code 1 | 53 ° | 53 ° | -1.2 % | ≥ 40 | pass |
| phase margin, code 3 | 61 ° | 61 ° | +0.2 % | ≥ 40 | pass |
| crossover, code 3 (fastest) | 3.06 MHz | 2.92 MHz | -4.7 % | ≤ 4.00 | pass |
| worst phase margin, code 2, filter corners × Kvco ±30 % × I_cp (bias ×0.6 … ×1.4) | 50 ° | 50 ° | -1.2 % | ≥ 45 | pass |
| crossover range, code 2, same set | 0.81 … 2.84 MHz | 0.78 … 2.70 MHz |  |  |  |
| max crossover, code 2, same set | 2.84 MHz | 2.70 MHz | -4.8 % | ≤ 4.00 | pass |

| Analysis (extracted layout) | Result |
|:----|:--------|
| **Loop-filter capacitance vs. bias (MOS C1).** The thin-oxide MOS capacitor only has its full value in inversion: below ~0.6 V the capacitance (and so the loop zero) moves. The auto-trimmed lock point stays in 0.7–1.1 V. | ![lf_cv](modules/pex/pll_lf/lf_cv.png) |
| **Loop gain with the measured filter (tt), Kvco 147 MHz/V, N = 10.** Open-loop Bode plot for each CP_CURRENT code: dots mark the unity-gain crossover. The default setting stays below f_ref/10, where the continuous-time model is accurate; the sampled-loop stability limit is near f_ref/π. | ![lf_bode](modules/pex/pll_lf/lf_bode.png) |
| **Closed-loop transfer (reference phase → VCO phase / N).** Closed-loop response: peaking reflects the phase margin; the bandwidth sets lock time and how much VCO noise the loop removes. | ![lf_closed](modules/pex/pll_lf/lf_closed.png) |

**Layout quality (pll_lf, `01b4d6b`)**: m3 window density max 1 %; worst latch-up distance 6.5 µm; worst antenna ratio / limit 0.00; extracted specs met 100 %; worst extracted spec margin 3.5 %. Full report: [modules/layout/pll_lf.md](modules/layout/pll_lf.md).

| Layout analysis | Result |
|:----|:--------|
| **Simplified layout.** Simplified view (diffusion, poly, met1–met4, MIM in flat colours) for reading the floorplan at datasheet size. | ![render_simple](modules/layout/pll_lf/render_simple.png) |
| **Latch-up distance.** Distance from every diffusion pixel to the nearest tap of its own well or substrate. Green is close; the colour reaches red at the 15 µm latch-up limit; the circle is the worst point. | ![hyg_latchup](modules/layout/pll_lf/hyg_latchup.png) |

### 12.6 PLL feedback divider ÷10 (pll_div)

**PASS**: 3 specifications met, 0 failed (simulated 2026-12-07 22:57).

Five-flop Johnson counter (sky130_fd_sc_hd `dfrtp_1`, last output inverted into the first input): divides the VCO by exactly 10 with a 50 % duty output and recovers from reset in one count. Schematic: [`analog/xschem/pll_div.sch`](../analog/xschem/pll_div.sch), generator [`pll.py`](../analog/xschem/gen/pll.py).

| Parameter | Condition | Measured | Spec | Check |
|:-----|:----|:---|:---|:-|
| division ratio at 240 MHz | tt | 10.000 | 9.990 … 10.010 | pass |
| output duty cycle | tt, 240 MHz | 50.0 % | 48.0 … 52.0 % | pass |
| max clock with ÷10 correct (worst corner) | ss 85 °C / ss −40 °C 1.62 V | 1500 MHz | ≥ 450 MHz | pass |

| Analysis | Result |
|:----|:--------|
| **÷10 at 240 MHz (tt): ratio 10.000, duty 50.0 %.** Divider output for a 240 MHz clock after reset release: one fb period per ten clocks, high for five. | ![div_waveform](modules/pll_div/div_waveform.png) |
| **Divider ratio vs. clock frequency.** Measured division ratio as the clock speeds up. The counter must divide by exactly 10 beyond the VCO's highest frequency at the slowest corner. | ![div_fmax](modules/pll_div/div_fmax.png) |

**Extracted layout (PEX): PASS**: 3 specifications met, 0 failed (simulated 2026-12-10 22:49; blocks simulated from their R + C extraction: `pll_div`; PVT sweeps at nominal and the four extremes). Page: [modules/pex/pll_div.md](modules/pex/pll_div.md).

| Metric | Schematic | Extracted | Change | Spec | |
|:--|--:|--:|--:|:--|:-:|
| division ratio at 240 MHz | 10.000  | 10.000  | +0.0 % | 9.990 … 10.010 | pass |
| output duty cycle | 50.0 % | 50.0 % | +0.1 % | 48.0 … 52.0 | pass |
| max clock with ÷10 correct (worst corner) | 1500 MHz | 800 MHz | -46.7 % | ≥ 450 | pass |

| Analysis (extracted layout) | Result |
|:----|:--------|
| **÷10 at 240 MHz (tt): ratio 10.000, duty 50.0 %.** Divider output for a 240 MHz clock after reset release: one fb period per ten clocks, high for five. | ![div_waveform](modules/pex/pll_div/div_waveform.png) |
| **Divider ratio vs. clock frequency.** Measured division ratio as the clock speeds up. The counter must divide by exactly 10 beyond the VCO's highest frequency at the slowest corner. | ![div_fmax](modules/pex/pll_div/div_fmax.png) |

**Layout quality (pll_div, `d0d0d5c+wt`)**: m3 window density max 3 %; worst latch-up distance 6.4 µm; worst antenna ratio / limit 0.18; extracted specs met 100 %; worst extracted spec margin 49.8 %. Full report: [modules/layout/pll_div.md](modules/layout/pll_div.md).

| Layout analysis | Result |
|:----|:--------|
| **Simplified layout.** Simplified view (diffusion, poly, met1–met4, MIM in flat colours) for reading the floorplan at datasheet size. | ![render_simple](modules/layout/pll_div/render_simple.png) |

### 12.7 PLL closed loop (pll)

**PASS**: 15 specifications met, 0 failed (simulated 2026-12-09 18:07).

The complete PLL at transistor level — PFD, charge pump, loop filter, 10-phase VCO and ÷10 — locking from power-up. Uses the trim code the [VCO trim map](modules/pll_vco.md) gives for each corner and the default 40 µA pump current. Schematic: [`analog/xschem/pll.sch`](../analog/xschem/pll.sch).

| Parameter | Condition | Measured | Spec | Check |
|:-----|:----|:---|:---|:-|
| lock time (±0.1 %) after reset, tt | tt 27°C 1.80 V | 1.08 µs | ≤ 10.00 µs | pass |
| frequency error in lock, tt | tt 27°C 1.80 V | -1.0 ppm | -100.0 … 100.0 ppm | pass |
| vctrl in lock, tt | tt 27°C 1.80 V | 0.871 V | 0.500 … 1.300 V | pass |
| vctrl ripple p-p, tt | tt 27°C 1.80 V | 4.40 mV | ≤ 20.00 mV | pass |
| period jitter (deterministic) RMS, tt | tt 27°C 1.80 V | 0.17 ps | ≤ 50.00 ps | pass |
| static phase offset ref→fb, tt | tt 27°C 1.80 V | -89 ps | — |  |
| lock time (±0.1 %) after reset, ss | ss 85°C 1.62 V | 2.07 µs | ≤ 10.00 µs | pass |
| frequency error in lock, ss | ss 85°C 1.62 V | -1.0 ppm | -100.0 … 100.0 ppm | pass |
| vctrl in lock, ss | ss 85°C 1.62 V | 0.928 V | 0.500 … 1.300 V | pass |
| vctrl ripple p-p, ss | ss 85°C 1.62 V | 6.26 mV | ≤ 20.00 mV | pass |
| period jitter (deterministic) RMS, ss | ss 85°C 1.62 V | 0.11 ps | ≤ 50.00 ps | pass |
| static phase offset ref→fb, ss | ss 85°C 1.62 V | -146 ps | — |  |
| lock time (±0.1 %) after reset, ff | ff -40°C 1.98 V | 1.22 µs | ≤ 10.00 µs | pass |
| frequency error in lock, ff | ff -40°C 1.98 V | -0.9 ppm | -100.0 … 100.0 ppm | pass |
| vctrl in lock, ff | ff -40°C 1.98 V | 0.906 V | 0.500 … 1.300 V | pass |
| vctrl ripple p-p, ff | ff -40°C 1.98 V | 3.28 mV | ≤ 20.00 mV | pass |
| period jitter (deterministic) RMS, ff | ff -40°C 1.98 V | 0.14 ps | ≤ 50.00 ps | pass |
| static phase offset ref→fb, ff | ff -40°C 1.98 V | -51 ps | — |  |

| Analysis | Result |
|:----|:--------|
| **PLL lock from power-up (transistor level, CP code 2).** Top: control voltage after reset release (dashed). Bottom: VCO frequency averaged over each reference period; dotted lines mark where it enters and stays within ±0.1 % of 240 MHz. | ![pll_lock](modules/pll_loop/pll_lock.png) |
| **Phase error, each reference cycle (tt).** Left: reference-to-feedback edge offset settling. Middle: the 24 MHz ripple the charge pump leaves on vctrl. Right: spread of VCO periods in lock (deterministic only; no device noise). | ![pll_inlock](modules/pll_loop/pll_inlock.png) |

**Extracted layout (PEX): PASS**: 15 specifications met, 0 failed (simulated 2026-12-11 09:53; blocks simulated from their R + C extraction: `pll`, `pll_cp`, `pll_div`, `pll_lf`, `pll_pfd`, `pll_vco`; PVT sweeps at nominal and the four extremes). Page: [modules/pex/pll_loop.md](modules/pex/pll_loop.md).

| Metric | Schematic | Extracted | Change | Spec | |
|:--|--:|--:|--:|:--|:-:|
| lock time (±0.1 %) after reset, tt | 1.08 µs | 1.09 µs | +1.1 % | ≤ 10.00 | pass |
| frequency error in lock, tt | -1.0 ppm | -0.8 ppm | +23.2 % | -100.0 … 100.0 | pass |
| vctrl in lock, tt | 0.871 V | 0.839 V | -3.6 % | 0.500 … 1.300 | pass |
| vctrl ripple p-p, tt | 4.40 mV | 9.48 mV | +115.7 % | ≤ 20.00 | pass |
| period jitter (deterministic) RMS, tt | 0.17 ps | 0.21 ps | +26.9 % | ≤ 50.00 | pass |
| static phase offset ref→fb, tt | -89 ps | -360 ps | -305.7 % |  |  |
| lock time (±0.1 %) after reset, ss | 2.07 µs | 1.58 µs | -23.8 % | ≤ 10.00 | pass |
| frequency error in lock, ss | -1.0 ppm | -0.9 ppm | +8.4 % | -100.0 … 100.0 | pass |
| vctrl in lock, ss | 0.928 V | 0.822 V | -11.4 % | 0.500 … 1.300 | pass |
| vctrl ripple p-p, ss | 6.26 mV | 13.34 mV | +113.1 % | ≤ 20.00 | pass |
| period jitter (deterministic) RMS, ss | 0.11 ps | 0.44 ps | +304.8 % | ≤ 50.00 | pass |
| static phase offset ref→fb, ss | -146 ps | -628 ps | -331.0 % |  |  |
| lock time (±0.1 %) after reset, ff | 1.22 µs | 1.20 µs | -1.4 % | ≤ 10.00 | pass |
| frequency error in lock, ff | -0.9 ppm | -0.9 ppm | +3.3 % | -100.0 … 100.0 | pass |
| vctrl in lock, ff | 0.906 V | 0.776 V | -14.4 % | 0.500 … 1.300 | pass |
| vctrl ripple p-p, ff | 3.28 mV | 7.31 mV | +122.4 % | ≤ 20.00 | pass |
| period jitter (deterministic) RMS, ff | 0.14 ps | 0.17 ps | +28.1 % | ≤ 50.00 | pass |
| static phase offset ref→fb, ff | -51 ps | -214 ps | -316.7 % |  |  |

| Analysis (extracted layout) | Result |
|:----|:--------|
| **PLL lock from power-up (transistor level, CP code 2).** Top: control voltage after reset release (dashed). Bottom: VCO frequency averaged over each reference period; dotted lines mark where it enters and stays within ±0.1 % of 240 MHz. | ![pll_lock](modules/pex/pll_loop/pll_lock.png) |
| **Phase error, each reference cycle (tt).** Left: reference-to-feedback edge offset settling. Middle: the 24 MHz ripple the charge pump leaves on vctrl. Right: spread of VCO periods in lock (deterministic only; no device noise). | ![pll_inlock](modules/pex/pll_loop/pll_inlock.png) |

**Layout quality (pll, `481e088+wt`)**: worst clock-to-high-Z coupling 1.82 fF; worst differential ΔC 76.8 %; worst gradient-induced mismatch 0.561 %; worst centroid offset 28.73 µm; m3 window density max 55 %. Full report: [modules/layout/pll.md](modules/layout/pll.md).

| Layout analysis | Result |
|:----|:--------|
| **Simplified layout.** Simplified view (diffusion, poly, met1–met4, MIM in flat colours) for reading the floorplan at datasheet size. | ![render_simple](modules/layout/pll/render_simple.png) |
| **Floorplan and flylines.** Parts (or blocks) with their size and device-area utilisation, and each net's flylines (minimum spanning tree of its device terminals) coloured by class, thicker for the critical nets. Short thick lines and few long clock lines across high-Z areas mean a good placement; the number in the title is the weighted half-perimeter cost. | ![fp_flylines](modules/layout/pll/fp_flylines.png) |
| **Net capacitance (extracted).** Extracted capacitance of the block's main nets, split into C to supply / substrate (blue) and coupling to other signal nets (orange); ★ marks the nets that set performance. Shorter bars are better; a dashed line is the wiring C the schematic already assumes. | ![pex_cbars](modules/layout/pll/pex_cbars.png) |

### 12.8 TX CML driver (tx_cml)

**PASS**: 17 specifications met, 0 failed (simulated 2026-12-10 08:27).

CML output stage for TXP/TXN on `ua[0]`/`ua[1]`: NMOS differential pair switched rail-to-rail by std-cell pre-drivers, poly load resistors to VDDPWR as back-termination, programmable tail current (`TX_SWING`: 4.0 / 5.3 / 6.7 / 8.0 mA). The link model is the TT analog pad path at both ends ([`pad_model`](../analog/xschem/pad_model.sch) from ook-asic-radio: 3.3 V transmission gate, 50 Ω, 5 pF, 1 nH), 5 cm of 50 Ω line, a 100 Ω differential termination on the board at the receiver's pins, and the receiver's high-impedance input behind its own pad path. Schematic: [`analog/xschem/tx_cml.sch`](../analog/xschem/tx_cml.sch), generator [`serdes_tx.py`](../analog/xschem/gen/serdes_tx.py).

| Parameter | Condition | Measured | Spec | Check |
|:-----|:----|:---|:---|:-|
| far-end eye height, TX_SWING 0 | tt | 194 mV | — |  |
| far-end swing (p-p, diff), TX_SWING 0 | tt | 197 mV | — |  |
| supply current, TX_SWING 0 | tt | 4.15 mA | ≤ 10.00 mA | pass |
| far-end eye height, TX_SWING 1 | tt | 258 mV | — |  |
| far-end swing (p-p, diff), TX_SWING 1 | tt | 262 mV | — |  |
| supply current, TX_SWING 1 | tt | 5.33 mA | ≤ 10.00 mA | pass |
| far-end eye height, TX_SWING 2 | tt | 320 mV | ≥ 100 mV | pass |
| far-end swing (p-p, diff), TX_SWING 2 | tt | 324 mV | — |  |
| supply current, TX_SWING 2 | tt | 6.46 mA | ≤ 10.00 mA | pass |
| far-end eye height, TX_SWING 3 | tt | 377 mV | — |  |
| far-end swing (p-p, diff), TX_SWING 3 | tt | 381 mV | — |  |
| supply current, TX_SWING 3 | tt | 7.49 mA | ≤ 10.00 mA | pass |
| far-end eye width, TX_SWING 2 | tt | 0.96 UI | ≥ 0.75 UI | pass |
| eye height at the TX pin, TX_SWING 2 | tt | 328 mV | — |  |
| far-end eye height over a ±0.2 UI window, TX_SWING 2 | tt | 304 mV | ≥ 100 mV | pass |
| RX-core dip after an edge (ringing), TX_SWING 2 | tt | 3.6 % of settled | ≤ 10.0 % of settled | pass |
| RX-core overshoot after an edge, TX_SWING 2 | tt | 0.0 % of settled | — |  |
| RX-core undershoot after the first peak, TX_SWING 2 | tt | 1.0 % of settled | — |  |
| RX-core p-p in the 0.3–0.7 UI window, TX_SWING 2 | tt | 26.4 % of settled | — |  |
| RX-core settling to ±5 %, TX_SWING 2 | tt | 2.90 ns | — |  |
| RX-core ringing frequency, TX_SWING 2 | tt | 1370 MHz | — |  |
| RX-core dip after an edge without the edge cap (reference), TX_SWING 2 | tt, MIMs removed | 16.8 % of settled | — |  |
| far-end eye height without the edge cap (reference), TX_SWING 2 | tt, MIMs removed | 324 mV | — |  |
| worst far-end eye height over corners, TX_SWING 2 | 15 corners | 255 mV | ≥ 100 mV | pass |
| worst far-end eye width over corners, TX_SWING 2 | 15 corners | 0.95 UI | ≥ 0.70 UI | pass |
| worst far-end eye height over a ±0.2 UI window, corners, TX_SWING 2 | 15 corners | 242 mV | ≥ 100 mV | pass |
| worst RX-core dip after an edge over corners, TX_SWING 2 | 15 corners | 4.2 % of settled | ≤ 10.0 % of settled | pass |
| worst RX-core overshoot over corners, TX_SWING 2 | 15 corners | 0.0 % of settled | — |  |
| worst RX-core p-p in the 0.3–0.7 UI window over corners, TX_SWING 2 | 15 corners | 26.6 % of settled | — |  |
| worst RX-core settling to ±5 % over corners, TX_SWING 2 | 15 corners | 2.90 ns | — |  |
| far-end eye width, TX_SWING 2, 35 cm line | tt (informative) | 0.71 UI | — |  |
| far-end eye height, TX_SWING 2, 35 cm line | tt (informative) | 324 mV | — |  |
| far-end eye height, TX_SWING 2, iref 6 µA (bias ×0.6) | tt | 204 mV | ≥ 100 mV | pass |
| supply current, TX_SWING 2, iref 6 µA (bias ×0.6) | tt | 4.19 mA | ≤ 10.00 mA | pass |
| far-end eye height, TX_SWING 2, iref 14 µA (bias ×1.4) | tt | 398 mV | ≥ 100 mV | pass |
| supply current, TX_SWING 2, iref 14 µA (bias ×1.4) | tt | 8.02 mA | ≤ 10.00 mA | pass |
| supply current, en = 0 (excl. iref) | tt | 0.00 µA | ≤ 5.00 µA | pass |

| Analysis | Result |
|:----|:--------|
| **Far-end eye at 240 Mbps (PRBS-7 Manchester, tt): TX pads → 5 cm line → 100 Ω at RX pins → RX pads.** Differential eye at the receiving chip's core node for each swing code, after both TT pad paths and the board line. The red arrow marks the vertical opening at the best sampling phase. | ![tx_eyes](modules/tx_cml/tx_eyes.png) |
| **Edge-averaged step along the link, TX_SWING 2 (tt; two-chip runs, sign-folded).** Average of every edge followed by two equal chips, each node normalised to its settled level, from the node's own zero crossing. Reflections from the pad paths show as a dip after the first rise; the green band is where the receiver samples. | ![tx_step](modules/tx_cml/tx_step.png) |
| **Edge-averaged step, TX_SWING 2 (tt): the reflections between the two pad paths, without and with the edge cap.** The same link without (left) and with (right) the 1 pF capacitor across the driver outputs. Without it the reflections between the two pad paths dip the receiver signal after every edge; the slower edge merges them into the rise. Green: the sampling window; grey: ±5 % of settled. | ![tx_edgecap](modules/tx_cml/tx_edgecap.png) |
| **Signal along the link, TX_SWING 2 (tt).** The same bits at the driver, at the TX pin and at the receiver: the pad path's series resistance and capacitance set how much of the driver swing arrives. | ![tx_link](modules/tx_cml/tx_link.png) |
| **Far-end eye across corners, TX_SWING 2 (numbers: eye width in UI).** Eye height (bars) and width (labels) at every process corner at the temperature/supply extremes. | ![tx_pvt](modules/tx_cml/tx_pvt.png) |

**Extracted layout (PEX): PASS**: 17 specifications met, 0 failed (simulated 2026-12-11 02:49; blocks simulated from their R + C extraction: `tx_cml`; PVT sweeps at nominal and the four extremes). Page: [modules/pex/tx_cml.md](modules/pex/tx_cml.md).

| Metric | Schematic | Extracted | Change | Spec | |
|:--|--:|--:|--:|:--|:-:|
| far-end eye height, TX_SWING 0 | 194 mV | 227 mV | +17.0 % |  |  |
| far-end swing (p-p, diff), TX_SWING 0 | 197 mV | 230 mV | +17.0 % |  |  |
| supply current, TX_SWING 0 | 4.15 mA | 4.81 mA | +15.9 % | ≤ 10.00 | pass |
| far-end eye height, TX_SWING 1 | 258 mV | 300 mV | +16.0 % |  |  |
| far-end swing (p-p, diff), TX_SWING 1 | 262 mV | 304 mV | +15.9 % |  |  |
| supply current, TX_SWING 1 | 5.33 mA | 6.13 mA | +15.0 % | ≤ 10.00 | pass |
| far-end eye height, TX_SWING 2 | 320 mV | 365 mV | +14.2 % | ≥ 100 | pass |
| far-end swing (p-p, diff), TX_SWING 2 | 324 mV | 370 mV | +14.1 % |  |  |
| supply current, TX_SWING 2 | 6.46 mA | 7.33 mA | +13.4 % | ≤ 10.00 | pass |
| far-end eye height, TX_SWING 3 | 377 mV | 416 mV | +10.4 % |  |  |
| far-end swing (p-p, diff), TX_SWING 3 | 381 mV | 420 mV | +10.3 % |  |  |
| supply current, TX_SWING 3 | 7.49 mA | 8.25 mA | +10.2 % | ≤ 10.00 | pass |
| far-end eye width, TX_SWING 2 | 0.96 UI | 0.96 UI | +0.0 % | ≥ 0.75 | pass |
| eye height at the TX pin, TX_SWING 2 | 328 mV | 374 mV | +14.1 % |  |  |
| far-end eye height over a ±0.2 UI window, TX_SWING 2 | 304 mV | 349 mV | +14.8 % | ≥ 100 | pass |
| RX-core dip after an edge (ringing), TX_SWING 2 | 3.6 % of settled | 3.6 % of settled | -0.2 % | ≤ 10.0 | pass |
| RX-core overshoot after an edge, TX_SWING 2 | 0.0 % of settled | 0.0 % of settled | +21.7 % |  |  |
| RX-core undershoot after the first peak, TX_SWING 2 | 1.0 % of settled | 1.0 % of settled | -0.5 % |  |  |
| RX-core p-p in the 0.3–0.7 UI window, TX_SWING 2 | 26.4 % of settled | 26.2 % of settled | -0.9 % |  |  |
| RX-core settling to ±5 %, TX_SWING 2 | 2.90 ns | 2.90 ns | +0.0 % |  |  |
| RX-core ringing frequency, TX_SWING 2 | 1370 MHz | 1332 MHz | -2.8 % |  |  |
| RX-core dip after an edge without the edge cap (reference), TX_SWING 2 | 16.8 % of settled | 16.7 % of settled | -0.1 % |  |  |
| far-end eye height without the edge cap (reference), TX_SWING 2 | 324 mV | 370 mV | +14.1 % |  |  |
| worst far-end eye height over corners, TX_SWING 2 | 255 mV | 274 mV | +7.6 % | ≥ 100 | pass |
| worst far-end eye width over corners, TX_SWING 2 | 0.95 UI | 0.96 UI | +1.1 % | ≥ 0.70 | pass |
| worst far-end eye height over a ±0.2 UI window, corners, TX_SWING 2 | 242 mV | 260 mV | +7.7 % | ≥ 100 | pass |
| worst RX-core dip after an edge over corners, TX_SWING 2 | 4.2 % of settled | 4.3 % of settled | +3.4 % | ≤ 10.0 | pass |
| worst RX-core overshoot over corners, TX_SWING 2 | 0.0 % of settled | 0.2 % of settled | +1327.2 % |  |  |
| worst RX-core p-p in the 0.3–0.7 UI window over corners, TX_SWING 2 | 26.6 % of settled | 26.4 % of settled | -0.7 % |  |  |
| worst RX-core settling to ±5 % over corners, TX_SWING 2 | 2.90 ns | 2.90 ns | +0.0 % |  |  |
| far-end eye width, TX_SWING 2, 35 cm line | 0.71 UI | 0.73 UI | +2.8 % |  |  |
| far-end eye height, TX_SWING 2, 35 cm line | 324 mV | 369 mV | +14.1 % |  |  |
| far-end eye height, TX_SWING 2, iref 6 µA (bias ×0.6) | 204 mV | 239 mV | +17.1 % | ≥ 100 | pass |
| supply current, TX_SWING 2, iref 6 µA (bias ×0.6) | 4.19 mA | 4.87 mA | +16.2 % | ≤ 10.00 | pass |
| far-end eye height, TX_SWING 2, iref 14 µA (bias ×1.4) | 398 mV | 423 mV | +6.4 % | ≥ 100 | pass |
| supply current, TX_SWING 2, iref 14 µA (bias ×1.4) | 8.02 mA | 8.55 mA | +6.6 % | ≤ 10.00 | pass |
| supply current, en = 0 (excl. iref) | 0.00 µA | 0.00 µA | +0.0 % | ≤ 5.00 | pass |

| Analysis (extracted layout) | Result |
|:----|:--------|
| **Far-end eye at 240 Mbps (PRBS-7 Manchester, tt): TX pads → 5 cm line → 100 Ω at RX pins → RX pads.** Differential eye at the receiving chip's core node for each swing code, after both TT pad paths and the board line. The red arrow marks the vertical opening at the best sampling phase. | ![tx_eyes](modules/pex/tx_cml/tx_eyes.png) |
| **Edge-averaged step along the link, TX_SWING 2 (tt; two-chip runs, sign-folded).** Average of every edge followed by two equal chips, each node normalised to its settled level, from the node's own zero crossing. Reflections from the pad paths show as a dip after the first rise; the green band is where the receiver samples. | ![tx_step](modules/pex/tx_cml/tx_step.png) |
| **Edge-averaged step, TX_SWING 2 (tt): the reflections between the two pad paths, without and with the edge cap.** The same link without (left) and with (right) the 1 pF capacitor across the driver outputs. Without it the reflections between the two pad paths dip the receiver signal after every edge; the slower edge merges them into the rise. Green: the sampling window; grey: ±5 % of settled. | ![tx_edgecap](modules/pex/tx_cml/tx_edgecap.png) |
| **Signal along the link, TX_SWING 2 (tt).** The same bits at the driver, at the TX pin and at the receiver: the pad path's series resistance and capacitance set how much of the driver swing arrives. | ![tx_link](modules/pex/tx_cml/tx_link.png) |
| **Far-end eye across corners, TX_SWING 2 (numbers: eye width in UI).** Eye height (bars) and width (labels) at every process corner at the temperature/supply extremes. | ![tx_pvt](modules/pex/tx_cml/tx_pvt.png) |

**Layout quality (tx_cml, `6b76f78+wt`)**: worst clock-to-high-Z coupling 0.533 fF; worst differential ΔC 23.6 %; worst gradient-induced mismatch 0.180 %; worst centroid offset 18.00 µm; worst IR drop VDD 5.68 mV. Full report: [modules/layout/tx_cml.md](modules/layout/tx_cml.md).

| Layout analysis | Result |
|:----|:--------|
| **Simplified layout.** Simplified view (diffusion, poly, met1–met4, MIM in flat colours) for reading the floorplan at datasheet size. | ![render_simple](modules/layout/tx_cml/render_simple.png) |
| **Current density (EM).** Current density of every supply-wire segment as a fraction of the PDK electromigration limit (DC average, 90 °C), from the same operating point; width from the narrowest metal under the segment. Orange circles are over 0.7, red over 1.0; good is all blue. | ![pwr_em](modules/layout/tx_cml/pwr_em.png) |
| **IR drop.** IR drop along the VDD and VSS wiring from an operating-point simulation of the extracted netlist (rail resistance included), at the extracted R-network nodes. Dark is close to the pin; the circle marks the worst device connection. A few mV is fine for bias and logic; current mirrors want their reference and outputs at the same drop. | ![pwr_ir](modules/layout/tx_cml/pwr_ir.png) |
| **Matched groups.** Each matched group zoomed: member gate fingers in their colour, member centroids (X), the common centroid (★), source→drain arrows and hatched dummies. Good is X marks on top of the ★, equal arrow patterns and dummies at the row ends; the title gives the mismatch a 1 %/100 µm gradient would cause. | ![match_groups](modules/layout/tx_cml/match_groups.png) |

### 12.9 RX limiting amplifier (rx_la)

**PASS**: 18 specifications met, 0 failed (simulated 2026-12-10 08:32).

AC-coupled three-stage NMOS differential-pair limiting amplifier (stages derived from ook-asic-radio's `amp_dp`), DC offset cancellation from the output back to stage 1, and a CML-to-CMOS converter feeding the CDR phase samplers. Input: RXP/RXN through the TT pad path, with the 100 Ω termination on the board. Schematic: [`analog/xschem/rx_la.sch`](../analog/xschem/rx_la.sch), generator [`serdes_rx.py`](../analog/xschem/gen/serdes_rx.py).

| Parameter | Condition | Measured | Spec | Check |
|:-----|:----|:---|:---|:-|
| mid-band gain (min over corners) | 15 corners | 36.8 dB | ≥ 35.0 dB | pass |
| upper −3 dB frequency (min over corners) | 15 corners | 674 MHz | ≥ 300 MHz | pass |
| lower −3 dB frequency (max over corners) | 15 corners | 4.61 MHz | ≤ 15.00 MHz | pass |
| chip errors at 25 mV p-p | tt, 92 chips | 0 | ≤ 0 | pass |
| edge jitter p-p at 25 mV | tt | 0.088 UI | ≤ 0.200 UI | pass |
| edge jitter p-p at 800 mV | tt | 0.072 UI | ≤ 0.200 UI | pass |
| latency pin → out | tt, 200 mV | 0.70 ns | — |  |
| supply current | tt, incl. iref | 0.87 mA | ≤ 3.00 mA | pass |
| smallest error-free input | tt | 5 mV p-p | ≤ 25 mV p-p | pass |
| chip errors at 25 mV, worst corner | 15 corners | 0 | ≤ 0 | pass |
| edge jitter p-p at 25 mV, worst corner | 15 corners | 0.106 UI | ≤ 0.250 UI | pass |
| mid-band gain, iref 6 µA (bias ×0.6) | tt | 38.7 dB | ≥ 35.0 dB | pass |
| upper −3 dB frequency, iref 6 µA (bias ×0.6) | tt | 806 MHz | ≥ 300 MHz | pass |
| mid-band gain, iref 14 µA (bias ×1.4) | tt | 44.0 dB | ≥ 35.0 dB | pass |
| upper −3 dB frequency, iref 14 µA (bias ×1.4) | tt | 841 MHz | ≥ 300 MHz | pass |
| chip errors at 25 mV, iref 6 µA (bias ×0.6) | tt | 0 | ≤ 0 | pass |
| edge jitter p-p at 25 mV, iref 6 µA (bias ×0.6) | tt | 0.086 UI | ≤ 0.250 UI | pass |
| chip errors at 25 mV, iref 14 µA (bias ×1.4) | tt | 0 | ≤ 0 | pass |
| edge jitter p-p at 25 mV, iref 14 µA (bias ×1.4) | tt | 0.106 UI | ≤ 0.250 UI | pass |

| Analysis | Result |
|:----|:--------|
| **Limiting amplifier small-signal gain (incl. pad path).** Differential gain from the pins to the last stage output at every corner. The pass band must cover the Manchester spectrum; the low corner comes from the AC coupling and the offset loop. | ![la_ac](modules/rx_la/la_ac.png) |
| **Output edge jitter vs. input (tt).** Left: chip errors (labels) and output edge jitter for Manchester PRBS-7 at 240 Mbps at several input amplitudes. Right: the waveform at the 25 mV sensitivity target. | ![la_sensitivity](modules/rx_la/la_sensitivity.png) |

**Extracted layout (PEX): PASS**: 18 specifications met, 0 failed (simulated 2026-12-11 02:00; blocks simulated from their R + C extraction: `rx_la`; PVT sweeps at nominal and the four extremes). Page: [modules/pex/rx_la.md](modules/pex/rx_la.md).

| Metric | Schematic | Extracted | Change | Spec | |
|:--|--:|--:|--:|:--|:-:|
| mid-band gain (min over corners) | 36.8 dB | 38.8 dB | +5.5 % | ≥ 35.0 | pass |
| upper −3 dB frequency (min over corners) | 674 MHz | 346 MHz | -48.7 % | ≥ 300 | pass |
| lower −3 dB frequency (max over corners) | 4.61 MHz | 4.08 MHz | -11.5 % | ≤ 15.00 | pass |
| chip errors at 25 mV p-p | 0  | 0  |  | ≤ 0 | pass |
| edge jitter p-p at 25 mV | 0.088 UI | 0.107 UI | +21.4 % | ≤ 0.200 | pass |
| edge jitter p-p at 800 mV | 0.072 UI | 0.078 UI | +8.5 % | ≤ 0.200 | pass |
| latency pin → out | 0.70 ns | 0.98 ns | +40.0 % |  |  |
| supply current | 0.87 mA | 0.94 mA | +7.7 % | ≤ 3.00 | pass |
| smallest error-free input | 5 mV p-p | 5 mV p-p | +0.0 % | ≤ 25 | pass |
| chip errors at 25 mV, worst corner | 0  | 0  |  | ≤ 0 | pass |
| edge jitter p-p at 25 mV, worst corner | 0.106 UI | 0.144 UI | +35.4 % | ≤ 0.250 | pass |
| mid-band gain, iref 6 µA (bias ×0.6) | 38.7 dB | 40.0 dB | +3.4 % | ≥ 35.0 | pass |
| upper −3 dB frequency, iref 6 µA (bias ×0.6) | 806 MHz | 426 MHz | -47.1 % | ≥ 300 | pass |
| mid-band gain, iref 14 µA (bias ×1.4) | 44.0 dB | 43.7 dB | -0.7 % | ≥ 35.0 | pass |
| upper −3 dB frequency, iref 14 µA (bias ×1.4) | 841 MHz | 438 MHz | -47.9 % | ≥ 300 | pass |
| chip errors at 25 mV, iref 6 µA (bias ×0.6) | 0  | 0  |  | ≤ 0 | pass |
| edge jitter p-p at 25 mV, iref 6 µA (bias ×0.6) | 0.086 UI | 0.112 UI | +30.3 % | ≤ 0.250 | pass |
| chip errors at 25 mV, iref 14 µA (bias ×1.4) | 0  | 0  |  | ≤ 0 | pass |
| edge jitter p-p at 25 mV, iref 14 µA (bias ×1.4) | 0.106 UI | 0.146 UI | +37.4 % | ≤ 0.250 | pass |

| Analysis (extracted layout) | Result |
|:----|:--------|
| **Limiting amplifier small-signal gain (incl. pad path).** Differential gain from the pins to the last stage output at every corner. The pass band must cover the Manchester spectrum; the low corner comes from the AC coupling and the offset loop. | ![la_ac](modules/pex/rx_la/la_ac.png) |
| **Output edge jitter vs. input (tt).** Left: chip errors (labels) and output edge jitter for Manchester PRBS-7 at 240 Mbps at several input amplitudes. Right: the waveform at the 25 mV sensitivity target. | ![la_sensitivity](modules/pex/rx_la/la_sensitivity.png) |

**Layout quality (rx_la, `4c244b4+wt`)**: worst clock-to-high-Z coupling 0.412 fF; worst differential ΔC 42.8 %; worst gradient-induced mismatch 0.349 %; worst centroid offset 18.58 µm; worst IR drop VDD 3.22 mV. Full report: [modules/layout/rx_la.md](modules/layout/rx_la.md).

| Layout analysis | Result |
|:----|:--------|
| **Simplified layout.** Simplified view (diffusion, poly, met1–met4, MIM in flat colours) for reading the floorplan at datasheet size. | ![render_simple](modules/layout/rx_la/render_simple.png) |
| **Floorplan and flylines.** Parts (or blocks) with their size and device-area utilisation, and each net's flylines (minimum spanning tree of its device terminals) coloured by class, thicker for the critical nets. Short thick lines and few long clock lines across high-Z areas mean a good placement; the number in the title is the weighted half-perimeter cost. | ![fp_flylines](modules/layout/rx_la/fp_flylines.png) |
| **Differential ΔC.** Capacitance imbalance of each differential (or up / down) net pair from the extraction, as % of the positive side. Bars inside the dotted ±5 % lines are balanced. | ![match_dc](modules/layout/rx_la/match_dc.png) |

### 12.10 CDR phase samplers (rx_samplers)

**PASS**: 6 specifications met, 0 failed (simulated 2026-12-08 00:41).

Ten `dfxtp_1` flip-flops sample the limiting amplifier output on the PLL's ten phases; the complements of the five VCO taps come from std-cell inverters. The test finds each flop's effective sampling instant by sweeping a data edge across the period, giving the CDR's actual sampling grid. Schematic: [`analog/xschem/rx_samplers.sch`](../analog/xschem/rx_samplers.sch), generator [`serdes_cdr.py`](../analog/xschem/gen/serdes_cdr.py).

| Parameter | Condition | Measured | Spec | Check |
|:-----|:----|:---|:---|:-|
| sampling-grid error max \|·\|, tt | tt 27°C 1.80 V | 0.006 UI | ≤ 0.050 UI | pass |
| phases in order, tt | tt 27°C 1.80 V | 1 | ≥ 1 | pass |
| sampling-grid error max \|·\|, ss | ss 85°C 1.62 V | 0.009 UI | ≤ 0.050 UI | pass |
| phases in order, ss | ss 85°C 1.62 V | 1 | ≥ 1 | pass |
| sampling-grid error max \|·\|, ff | ff -40°C 1.98 V | 0.006 UI | ≤ 0.050 UI | pass |
| phases in order, ff | ff -40°C 1.98 V | 1 | ≥ 1 | pass |
| complement vs true phase skew | tt | 50 ps | — |  |
| common clock-to-sample delay | tt | 55 ps | — |  |

**Notes**
- Phases are ideal here; the VCO's measured phase-position error (0.028 UI, from its 52.8 % tap duty) adds to the grid error above.
- The common delay only shifts the whole grid; the CDR picks the phase, so it does not matter.

| Analysis | Result |
|:----|:--------|
| **Effective sampling instant of each phase.** Top: when each flip-flop actually samples, relative to the PH0 tap edge. Bottom: deviation from an even T/10 grid after removing the common clock-path delay. Complement phases run one inverter late; that and the VCO's own phase error (pll_vco) make up the CDR's sampling-grid error. | ![samplers_instants](modules/rx_samplers/samplers_instants.png) |

**Extracted layout (PEX): PASS**: 2 specifications met, 0 failed (simulated 2026-12-10 23:53; blocks simulated from their R + C extraction: `rx_samplers`; PVT sweeps at nominal and the four extremes). Page: [modules/pex/rx_samplers.md](modules/pex/rx_samplers.md).

| Metric | Schematic | Extracted | Change | Spec | |
|:--|--:|--:|--:|:--|:-:|
| sampling-grid error max \|·\|, tt | 0.006 UI | 0.010 UI | +61.4 % | ≤ 0.050 | pass |
| phases in order, tt | 1  | 1  | +0.0 % | ≥ 1 | pass |
| complement vs true phase skew | 50 ps | 74 ps | +47.1 % |  |  |
| common clock-to-sample delay | 55 ps | 81 ps | +45.8 % |  |  |

| Analysis (extracted layout) | Result |
|:----|:--------|
| **Effective sampling instant of each phase.** Top: when each flip-flop actually samples, relative to the PH0 tap edge. Bottom: deviation from an even T/10 grid after removing the common clock-path delay. Complement phases run one inverter late; that and the VCO's own phase error (pll_vco) make up the CDR's sampling-grid error. | ![samplers_instants](modules/pex/rx_samplers/samplers_instants.png) |

**Layout quality (rx_samplers, `d0d0d5c+wt`)**: m3 window density max 9 %; worst latch-up distance 6.3 µm; worst antenna ratio / limit 0.07; extracted specs met 100 %; worst extracted spec margin 80.1 %. Full report: [modules/layout/rx_samplers.md](modules/layout/rx_samplers.md).

| Layout analysis | Result |
|:----|:--------|
| **Simplified layout.** Simplified view (diffusion, poly, met1–met4, MIM in flat colours) for reading the floorplan at datasheet size. | ![render_simple](modules/layout/rx_samplers/render_simple.png) |
| **Net capacitance (extracted).** Extracted capacitance of the block's main nets, split into C to supply / substrate (blue) and coupling to other signal nets (orange); ★ marks the nets that set performance. Shorter bars are better; a dashed line is the wiring C the schematic already assumes. | ![pex_cbars](modules/layout/rx_samplers/pex_cbars.png) |

### 12.11 Analog debug multiplexer (dbg_mux)

**PASS**: 10 specifications met, 0 failed (simulated 2026-12-08 02:03).

Five ook-asic-radio `dbg_tg` transmission gates connect one internal node at a time to DBG_ANA (`ua[4]`), selected by `ANA_CONFIG.DBG_ANA_SEL`. The sources include the PLL's vctrl, so the mux must not disturb it: its off leakage and the charge it injects when switching are checked against the loop filter. A 220 kΩ isolation resistor in front of the pin limits what a probe can draw from the selected node (a 15 pF scope at 0 V would otherwise share charge with the loop filter's 1.1 pF vctrl node and add 15 pF to it). Schematic: [`analog/xschem/dbg_mux.sch`](../analog/xschem/dbg_mux.sch), generator [`serdes_misc.py`](../analog/xschem/gen/serdes_misc.py).

| Parameter | Condition | Measured | Spec | Check |
|:-----|:----|:---|:---|:-|
| gate on-resistance, max over 0–1.8 V (in series with the 220 kΩ isolation resistor) | tt | 5.70 kΩ | ≤ 10.00 kΩ | pass |
| gate on-resistance, worst corner | ss 85 °C / ff −40 °C | 10.71 kΩ | ≤ 20.00 kΩ | pass |
| channel resistance in → pin, tt | gate + isolation resistor | 221 kΩ | 180 … 280 kΩ | pass |
| channel resistance range over corners | tt / ss 85 °C / ff −40 °C | 220 … 230 kΩ | — |  |
| off leakage into vctrl, tt 27 °C | pin at 0 or 1.8 V | 39.76 pA | ≤ 100.00 pA | pass |
| off leakage into vctrl, ff 85 °C | pin at 0 or 1.8 V | 0.388 nA | ≤ 10.000 nA | pass |
| leakage / charge-pump current (40 µA) | ff 85 °C: static phase shift | 9.7 ppm | ≤ 250.0 ppm | pass |
| current drawn from vctrl after select (idle pin), max (≤ I_cp / 8 (pin at 0 V: 0.9 V / 230 kΩ ≈ 3.9 µA): < 45° transient phase error in lock) | tt, 15 pF probe | 3.09 µA | ≤ 5.00 µA | pass |
| vctrl step on select (charge injection, probe settled at vctrl) | tt | 1.54 mV | ≤ 5.00 mV | pass |
| vctrl step on deselect (charge injection) | tt | 1.87 mV | ≤ 5.00 mV | pass |
| bandwidth to a probed pin (DC and slow trends (bias, vctrl after lock); not the loop transient) | tt, 18 kΩ source, 15 pF probe | 40 kHz | ≥ 20 kHz | pass |

| Analysis | Result |
|:----|:--------|
| **Transmission-gate on-resistance vs. signal level.** On-resistance of a selected gate across the rail-to-rail signal range (NMOS conducts low, PMOS high). It is small next to the 220 kΩ isolation resistor that follows it. | ![mux_ron](modules/debug_mux/mux_ron.png) |
| **Selecting vctrl onto DBG_ANA, idle pin with a 15 pF probe (tt, no PLL).** The loop filter node when the mux connects it to an idle probed pin (rests at ~0.2 V) and later disconnects it. The isolation resistor limits the current drawn from vctrl to a few µA, a small fraction of the 40 µA charge-pump current, so in the running PLL the loop supplies it with a small, temporary phase shift. Here no PLL holds vctrl, so it drifts as the probe charges. | ![mux_inject](modules/debug_mux/mux_inject.png) |
| **Source (18 kΩ) → mux → pad → 1 MΩ ∥ 15 pF probe.** Bandwidth from a node with the loop filter's source resistance to a scope: enough to watch DC levels and slow trends (vctrl drift with temperature, the bias), not the lock transient or the 24 MHz ripple. | ![mux_bw](modules/debug_mux/mux_bw.png) |

**Extracted layout (PEX): PASS**: 10 specifications met, 0 failed (simulated 2026-12-10 20:39; blocks simulated from their R + C extraction: `dbg_mux`; PVT sweeps at nominal and the four extremes). Page: [modules/pex/debug_mux.md](modules/pex/debug_mux.md).

| Metric | Schematic | Extracted | Change | Spec | |
|:--|--:|--:|--:|:--|:-:|
| gate on-resistance, max over 0–1.8 V | 5.70 kΩ | 5.67 kΩ | -0.6 % | ≤ 10.00 | pass |
| gate on-resistance, worst corner | 10.71 kΩ | 10.69 kΩ | -0.1 % | ≤ 20.00 | pass |
| channel resistance in → pin, tt | 221 kΩ | 220 kΩ | -0.6 % | 180 … 280 | pass |
| channel resistance range over corners | 220 … 230 kΩ | 219 … 229 kΩ |  |  |  |
| off leakage into vctrl, tt 27 °C | 39.76 pA | 39.76 pA | +0.0 % | ≤ 100.00 | pass |
| off leakage into vctrl, ff 85 °C | 0.388 nA | 0.388 nA | +0.0 % | ≤ 10.000 | pass |
| leakage / charge-pump current (40 µA) | 9.7 ppm | 9.7 ppm | +0.0 % | ≤ 250.0 | pass |
| current drawn from vctrl after select (idle pin), max | 3.09 µA | 3.05 µA | -1.0 % | ≤ 5.00 | pass |
| vctrl step on select (charge injection, probe settled at vctrl) | 1.54 mV | 1.83 mV | +18.9 % | ≤ 5.00 | pass |
| vctrl step on deselect (charge injection) | 1.87 mV | 2.23 mV | +19.2 % | ≤ 5.00 | pass |
| bandwidth to a probed pin | 40 kHz | 40 kHz | +0.0 % | ≥ 20 | pass |

| Analysis (extracted layout) | Result |
|:----|:--------|
| **Transmission-gate on-resistance vs. signal level.** On-resistance of a selected gate across the rail-to-rail signal range (NMOS conducts low, PMOS high). It is small next to the 220 kΩ isolation resistor that follows it. | ![mux_ron](modules/pex/debug_mux/mux_ron.png) |
| **Selecting vctrl onto DBG_ANA, idle pin with a 15 pF probe (tt, no PLL).** The loop filter node when the mux connects it to an idle probed pin (rests at ~0.2 V) and later disconnects it. The isolation resistor limits the current drawn from vctrl to a few µA, a small fraction of the 40 µA charge-pump current, so in the running PLL the loop supplies it with a small, temporary phase shift. Here no PLL holds vctrl, so it drifts as the probe charges. | ![mux_inject](modules/pex/debug_mux/mux_inject.png) |
| **Source (18 kΩ) → mux → pad → 1 MΩ ∥ 15 pF probe.** Bandwidth from a node with the loop filter's source resistance to a scope: enough to watch DC levels and slow trends (vctrl drift with temperature, the bias), not the lock transient or the 24 MHz ripple. | ![mux_bw](modules/pex/debug_mux/mux_bw.png) |

**Layout quality (dbg_mux, `6aad21e+wt`)**: m3 window density max 30 %; worst latch-up distance 1.2 µm; worst antenna ratio / limit 0.05; extracted specs met 100 %; worst extracted spec margin 38.9 %. Full report: [modules/layout/dbg_mux.md](modules/layout/dbg_mux.md).

| Layout analysis | Result |
|:----|:--------|
| **Simplified layout.** Simplified view (diffusion, poly, met1–met4, MIM in flat colours) for reading the floorplan at datasheet size. | ![render_simple](modules/layout/dbg_mux/render_simple.png) |

**Layout quality (dbg_tg, `01b4d6b`)**: m3 window density max 19 %; worst latch-up distance 1.2 µm; worst antenna ratio / limit 0.05; extracted specs met 100 %; worst extracted spec margin 38.9 %. Full report: [modules/layout/dbg_tg.md](modules/layout/dbg_tg.md).

### 12.12 PLL random jitter (VCO device noise)

**PASS**: 1 specifications met, 0 failed (simulated 2026-12-09 09:05).

Thermal noise of the ring's current-starving devices, injected as transient noise sources sized from their operating-point transconductance, gives the free-running VCO's period jitter; the loop bandwidth from [pll_lf](modules/pll_lf.md) turns it into the locked PLL's RMS jitter (datasheet: 50 ps typ, 100 ps max).

| Parameter | Condition | Measured | Spec | Check |
|:-----|:----|:---|:---|:-|
| VCO period jitter (RMS) | free-running, 481 periods | 0.64 ps | — |  |
| VCO cycle-to-cycle jitter (RMS) | free-running | 0.62 ps | — |  |
| simulation floor (noise off) | free-running | 0.001 ps | — |  |
| PLL absolute jitter (RMS), VCO noise | loop bandwidth 1.66 MHz | 1.5 ps | ≤ 50.0 ps | pass |

**Notes**
- Noise sources: channel thermal noise (γ = 1) of the ten current-starving devices, which set each stage's delay; the inverter devices switch fully and add little. Flicker noise is not included (it is suppressed inside the loop bandwidth).
- Reference, charge-pump and loop-filter resistor noise are not included.

| Analysis | Result |
|:----|:--------|
| **Free-running VCO period jitter (241.0 MHz, tt).** Left: VCO period spread with the devices' thermal noise injected, against the noise-free run (numerical floor). Right: the locked PLL's absolute jitter vs. loop bandwidth for white-FM VCO noise; the star is the designed bandwidth. | ![jitter](modules/pll_jitter/jitter.png) |

### 12.13 Device mismatch, Monte Carlo (rx_la, pll_cp)

**PASS**: 3 specifications met, 0 failed (simulated 2026-12-08 02:13).

Transistor mismatch from the sky130 `tt_mm` models (one random sample per seed): the limiting amplifier's residual offset after its offset-cancellation loop and, more to the point, whether every sample still receives the 25 mV Manchester stream without errors; and the charge pump's up/down current mismatch. Pages of the blocks: [rx_la](modules/rx_la.md), [pll_cp](modules/pll_cp.md).

| Parameter | Condition | Measured | Spec | Check |
|:-----|:----|:---|:---|:-|
| samples with chip errors at 25 mV | tt_mm | 0 of 30 | ≤ 0 of 30 | pass |
| worst edge jitter p-p at 25 mV | 30 samples | 0.122 UI | ≤ 0.250 UI | pass |
| residual output offset, σ | 30 samples | 39.6 mV | — |  |
| residual output offset, max \|·\| | 30 samples | 101.9 mV | — |  |
| CP mismatch \|mean\| + 3σ | 30 samples, code 2 | 5.6 % | ≤ 12.0 % | pass |

| Analysis | Result |
|:----|:--------|
| **RX amplifier offset after cancellation (30 samples).** Left: spread of the limiting amplifier's residual offset across mismatch samples. Right: edge jitter of the received 240 Mbps Manchester stream at the 25 mV sensitivity target for each sample (green: no chip errors). Offset turns into duty-cycle distortion, so larger offsets show more jitter. | ![mc_rx_la](modules/mismatch/mc_rx_la.png) |
| **Charge-pump current mismatch, 40 µA setting (30 samples).** Up/down current mismatch across mismatch samples. In lock the loop cancels it with a small static phase offset; it also sets the reference-spur ripple on vctrl. | ![mc_cp](modules/mismatch/mc_cp.png) |

<!-- AUTO:analog-status END -->

<!-- AUTO:layout-quality BEGIN -->

### 12.14 Layout quality

_Generated by `tools/layout_report` from the block layouts (`analog/layout/viz/`). Every block's full report: [modules/layout.md](modules/layout.md); each block's layout figures are also under its module above._

| Analysis | Result |
|:----|:--------|
| **Tile layout.** The tile: digital macro (grey) west, analog blocks east. | ![render_simple](modules/layout/tile/render_simple.png) |
| **Tile zoning and substrate noise.** Aggressor blocks (red) and victim blocks (blue) on the tile, the distance from each victim to its nearest aggressor, and a substrate resistive-mesh proxy (taps tie the substrate to ground): the colour is the noise potential all aggressors together leave in the substrate. Victims should sit in dark areas. | ![iso_tile](modules/layout/tile/iso_tile.png) |
| **Tile floorplan and inter-block nets.** Parts (or blocks) with their size and device-area utilisation, and each net's flylines (minimum spanning tree of its device terminals) coloured by class, thicker for the critical nets. Short thick lines and few long clock lines across high-Z areas mean a good placement; the number in the title is the weighted half-perimeter cost. | ![fp_flylines](modules/layout/tile/fp_flylines.png) |
| **Layout scorecard, every block.** Each block's layout metrics (columns) against their limits: green within, amber within twice, red beyond, grey no limit; the text is the value. | ![scorecard](modules/layout/scorecard.png) |
| **Optimisation trend.** Key layout metrics of each block over the layout commits, as % of the first analysed revision (lower is better for all of them). | ![trend](modules/layout/trend.png) |

<!-- AUTO:layout-quality END -->
