<!---

This file is used to generate your project datasheet. Please fill in the information below and delete any unused
sections.

You can also include images in this folder and reference them in the markdown. Each image must be less than
512 kb in size, and the combined size of all images must be less than 1 MB.

(Analog module plots live on the pages in docs/modules/ and are linked, not embedded, to stay within that limit.)
-->

## 1\. DEVICE OVERVIEW

The SKY130 SerDes PHY is a single-lane serial transceiver implementing Manchester-encoded differential signalling at 240 Mbps. The device integrates a transmit PLL whose multi-phase ring VCO also clocks a phase-picking receive clock/data recovery circuit, CML transmit driver, limiting receive amplifier, dual FIFOs, and a pseudorandom bit sequence (PRBS) test pattern generator/checker. Configuration and monitoring are provided through an I²C slave interface.

It is a Tiny Tapeout **analog** project: a 3×2 tile on sky130 with a hardened digital macro and transistor-level analog blocks. Design flow, commands and per-block results: [README](../README.md), [analog module pages](modules/), [implementation plan](implementation/03-ook-integration-plan.md).

### 1.1 Key Features

* Single-lane differential TX/RX at 240 Mbps on dedicated analog pins
* Manchester line coding for DC balance
* 24 MHz reference clock input
* Ring-oscillator transmit PLL with 10× multiplication, 4-bit coarse VCO trim
* **Phase-picking CDR**: the PLL's 5-stage ring provides 10 clock phases (T/10 = 417 ps); the receiver samples the data on all phases and digitally selects the centre phase — no second VCO
* CML transmit driver (100 Ω differential, programmable swing)
* Limiting receive amplifier with a high-impedance input (100 Ω termination on the board at the RX pins)
* 8-word deep TX and RX FIFOs with 4-bit external interface
* PRBS-7 pattern generation and verification
* I²C register-based configuration (slave address 0x42)
* Internal loopback (TX driver to RX amplifier) and analog debug multiplexer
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
| ui\[0\] | CLK_REF | 24 MHz reference clock | CMOS, 50% duty |
| ui\[1\] | RST_N | Active-low reset | CMOS, async |
| ui\[2\] | TXD\[0\] | Transmit data bit 0 | CMOS |
| ui\[3\] | TXD\[1\] | Transmit data bit 1 | CMOS |
| ui\[4\] | TXD\[2\] | Transmit data bit 2 | CMOS |
| ui\[5\] | TXD\[3\] | Transmit data bit 3 | CMOS |
| ui\[6\] | TX_VALID | TX data valid strobe | CMOS |
| ui\[7\] | TEST_MODE | Test mode enable | CMOS |

**OUTPUTS (`uo_out`):**

| Pin | Symbol | Description | Electrical |
| -- | -- | -- | -- |
| uo\[0\] | RXD\[0\] | Receive data bit 0 | CMOS |
| uo\[1\] | RXD\[1\] | Receive data bit 1 | CMOS |
| uo\[2\] | RXD\[2\] | Receive data bit 2 | CMOS |
| uo\[3\] | RXD\[3\] | Receive data bit 3 | CMOS |
| uo\[4\] | PLL_LOCK | PLL lock indicator | CMOS |
| uo\[5\] | CDR_LOCK | CDR lock indicator | CMOS |
| uo\[6\] | PRBS_ERR | PRBS error flag | CMOS |
| uo\[7\] | RX_VALID | RX data valid strobe | CMOS |

**BIDIRECTIONAL (`uio`):**

| Pin | Symbol | Dir | Description | Electrical |
| -- | -- | -- | -- | -- |
| uio\[0\] | SDA | I/O | I²C data | Open-drain |
| uio\[1\] | SCL | I | I²C clock | CMOS |
| uio\[2\] | PLL_DIV16 | O | PLL output ÷ 16 (15 MHz when locked) — bring-up frequency counter | CMOS |
| uio\[3\] | RXBIT_DIV16 | O | Received-bit strobe ÷ 16 (15 MHz nominal; differs from PLL_DIV16 by the link's frequency offset) | CMOS |
| uio\[4\] | FB_DIV | O | PLL feedback divider output (24 MHz when locked; compare with CLK_REF) | CMOS |
| uio\[5\] | CDR_STEP | O | Toggles each time the CDR moves to the next/previous phase | CMOS |
| uio\[6\] | LPBK_EN | I | Internal loopback enable (TX driver → RX amplifier) | CMOS |
| uio\[7\] | DBG_DIG | O | Digital debug output (selected by DEBUG_ENABLE) | CMOS |

**ANALOG (`ua`, `analog_pins: 6`):**

| Pin | Symbol | Dir | Description | Electrical |
| -- | -- | -- | -- | -- |
| ua\[0\] | TXP | O | TX differential (+) | CML, 200 Ω load to VDPWR on chip |
| ua\[1\] | TXN | O | TX differential (−) | CML, 200 Ω load to VDPWR on chip |
| ua\[2\] | RXP | I | RX differential (+) | High impedance; 100 Ω differential termination **on the board** at the pins |
| ua\[3\] | RXN | I | RX differential (−) | High impedance; 100 Ω differential termination **on the board** at the pins |
| ua\[4\] | DBG_ANA | O | Analog debug multiplexer output (ANA_CONFIG.DBG_ANA_SEL) | Analog, 0–1.8 V, high impedance when off |
| ua\[5\] | VCTRL_EXT | I/O | VCO control voltage: sense, or force when ANA_CONFIG.VCTRL_EXT_EN = 1 (open-loop VCO test) | Analog, 0–1.8 V |

All analog pins are thin-oxide (1.8 V) circuits: keep them within 0–1.8 V. Each TT analog pin path adds about 125 Ω in series (a 3.3 V-gated transmission gate and 50 Ω) and about 5 pF. That is why the receiver termination belongs on the board at the RX pins (a termination inside the chip would sit behind the path's resistance and divide the signal), and why the transmitter needs no separate back-termination: the path's series resistance is the source termination.

---

## 4\. DETAILED FUNCTIONAL DESCRIPTION

### 4.1 Clock Architecture

The device operates from a single 24 MHz reference clock (CLK_REF). One PLL generates every high-speed clock.

**Clock Domains:**

* **CLK_24M:** Reference clock domain (all CSRs, FIFO control, word assembly)
* **CLK_240M:** PLL phase 0 (10× reference). Clocks the TX serializer and the whole RX path after the samplers.
* **PH\[9:0\]:** the ten PLL phases. They only clock the ten RX phase samplers; no clock is ever multiplexed between phases. The CDR selects *which sample* is the bit and issues a bit-valid strobe in the CLK_240M domain, so a frequency offset between two chips is followed by the selection rotating, never by a clock switch.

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

Simulated values for every PLL block are in the [analog status table](#12-analog-implementation-status) (transistor-level VCO: 97–341 MHz over all trim codes). The behavioral RTL model used by the UVM regression spans about 160–315 MHz (see §5.5).

### 4.2 Transmit Datapath

The transmit path accepts 4-bit parallel data at 12 MHz effective rate (TX_VALID gating) and serializes to 240 Mbps differential output.

**TX Signal Flow:**

1. **Word Assembler:** Combines two 4-bit nibbles into 8-bit words over two CLK_24M cycles
2. **TX FIFO:** 8-deep × 8-bit buffer clocked at 24 MHz
3. **Data Multiplexer:** Selects between FIFO output or PRBS generator
4. **Manchester Encoder:** Converts 8-bit parallel to 16-bit biphase code
5. **Serializer:** Shifts out 16 bits at 240 MHz (4.17 ns/bit), retimed on PLL phase 0 next to the driver
6. **CML Driver:** NMOS differential pair switched rail-to-rail by std-cell pre-drivers, 200 Ω on-chip loads to VDPWR, programmable tail current (ANA_CONFIG.TX_SWING); the TT pad path's ~125 Ω series resistance acts as source termination

**PRBS Generator:**

* Polynomial: x⁷ + x⁶ + 1
* Output width: 8 bits parallel
* Update rate: 24 MHz
* Bypasses FIFO when enabled via CSR

**FIFO Characteristics:**

| Parameter | Value |
| -- | -- |
| Depth | 8 words |
| Width (internal) | 8 bits |
| Width (external) | 4 bits |
| Write clock | 24 MHz |
| Effective write rate | 12 MHz (gated by TX_VALID) |
| Full threshold | 7 words |
| Empty threshold | 0 words |
| Overflow action | Assert FIFO_ERR, discard data |

### 4.3 Receive Datapath

The receive path recovers 240 Mbps differential signal and presents 4-bit parallel data at 12 MHz effective rate.

**RX Signal Flow:**

1. **Limiting Amplifier:** high-impedance input (100 Ω termination on the board), AC-coupled multi-stage NMOS differential-pair limiting amplifier with offset cancellation, CML-to-CMOS converter
2. **Phase Samplers:** ten flip-flops sample the amplified data on the ten PLL phases (0.1 UI apart) every bit period; a two-stage retimer brings the ten samples into the CLK_240M domain (10× oversampling)
3. **Phase Picker (CDR):** finds the data transitions among the ten samples, votes early/late over a window of bits, and moves the selected sampling phase one step (T/10) toward the eye centre. Wrapping from phase 9 to phase 0 (or back) slips one bit, which the deserializer absorbs, so any frequency offset within the tracking range is followed indefinitely.
4. **Elastic bit buffer and Deserializer:** the picker delivers 1 bit per CLK_240M cycle (0 or 2 when the selection wraps between phase 9 and phase 0); a 2-bit elastic buffer feeds the 16-bit shift register
5. **Manchester Decoder:** Biphase to 8-bit parallel conversion
6. **RX FIFO:** 8-deep × 8-bit buffer with clock domain crossing
7. **Word Disassembler:** 8-bit to dual 4-bit output over two cycles

**CDR Specifications:**

| Parameter | Min | Typ | Max | Unit |
| -- | -- | -- | -- | -- |
| Phase resolution | — | 0.1 | — | UI |
| Frequency tracking range | ±2000 | — | — | ppm |
| Lock time (from CDR_RST release, PRBS-7) | — | 2 | 5 | µs |
| Phase update interval | 8 | — | 64 | bits (CDR_GAIN) |
| Sampling phase error after lock | — | ±0.1 | ±0.2 | UI |

Tracking range: one T/10 step per update interval; at the default 16-bit interval that is 1/160 UI per bit (6250 ppm), so ±2000 ppm leaves 3× margin.

**PRBS Checker:**

* Compares decoded data against expected PRBS-7 sequence
* Single-bit error detection per 8-bit word
* Error counter saturates at 255
* Counter reset via RX_ALIGN_RST

### 4.4 Manchester Encoding

Manchester encoding ensures DC balance and embedded clock recovery. Each data bit is encoded as a transition:

* Logic 0: High-to-Low transition at bit center
* Logic 1: Low-to-High transition at bit center

**Encoding Properties:**

* Doubles symbol rate (1 bit → 2 symbols)
* Guaranteed transition density: 100%
* DC balance: ±0 over any two symbols
* Run length: Maximum 1 symbol

---

## 5\. REGISTER DESCRIPTION

All configuration and status registers (CSRs) are accessible via I²C slave interface at address 0x42 (7-bit). All registers are 8 bits wide with byte-level addressing.

### 5.1 PHY_ENABLE (Address 0x00)

| Bit | Name | R/W | Default | Description |
| -- | -- | -- | -- | -- |
| 0 | PHY_EN | R/W | 0 | PHY global enable (0=off, 1=on) |
| 1 | ISO_EN | R/W | 1 | Analog isolation (0=connected, 1=isolated): bias generator off when set |
| 7:2 | — | — | 0 | Reserved |

**Functional Description:**

PHY_EN gates all internal clocks and holds PLL/CDR in reset. ISO_EN disables the analog bias generator (and so every analog block) when set. During power-up, PHY_EN must remain 0 until supply voltages stabilize.

### 5.2 TX_CONFIG (Address 0x01)

| Bit | Name | R/W | Default | Description |
| -- | -- | -- | -- | -- |
| 0 | TX_EN | R/W | 0 | Enable transmit datapath and CML driver |
| 1 | TX_FIFO_EN | R/W | 0 | Enable TX FIFO |
| 2 | TX_PRBS_EN | R/W | 0 | Enable PRBS generator |
| 3 | TX_IDLE | R/W | 0 | Force idle pattern (all zeros) |
| 7:4 | — | — | 0 | Reserved |

**Register Interactions:**

* TX_PRBS_EN = 1  enables PRBS generator output 
* TX_FIFO_EN = 1 enables FIFO data output.
* TX_IDLE overrides all data sources
* TX_EN must be 0 when changing data source via DATA_SELECT register

### 5.3 RX_CONFIG (Address 0x02)

| Bit | Name | R/W | Default | Description |
| -- | -- | -- | -- | -- |
| 0 | RX_EN | R/W | 0 | Enable receive datapath and limiting amplifier |
| 1 | RX_FIFO_EN | R/W | 0 | Enable RX FIFO |
| 2 | RX_PRBS_CHK_EN | R/W | 0 | Enable PRBS checker |
| 3 | RX_ALIGN_RST | R/W | 0 | Reset alignment FSM and error counter |
| 7:4 | — | — | 0 | Reserved |

**Functional Description:**

RX_ALIGN_RST is self-clearing and triggers a single-cycle reset pulse. RX_PRBS_CHK_EN requires PRBS data on the serial input.

### 5.4 DATA_SELECT (Address 0x03)

| Bit | Name | R/W | Default | Description |
| -- | -- | -- | -- | -- |
| 0 | TX_DATA_SEL | R/W | 0 | TX source: 0=PRBS, 1=FIFO |
| 1 | RX_DATA_SEL | R/W | 0 | RX output: 0=FIFO, 1=PRBS status |
| 7:2 | — | — | 0 | Reserved |

**Constraint:**

Changing TX_DATA_SEL while TX_EN=1 results in undefined transmit data.

### 5.5 PLL_CONFIG (Address 0x04)

| Bit | Name | R/W | Default | Description |
| -- | -- | -- | -- | -- |
| 3:0 | VCO_TRIM | R/W | 0x8 | VCO frequency coarse trim (current DAC: base + code × iref/12) |
| 5:4 | CP_CURRENT | R/W | 0x2 | Charge pump current select |
| 6 | PLL_RST | R/W | 1 | PLL reset (active high) |
| 7 | PLL_BYPASS | R/W | 0 | Bypass PLL (test mode) |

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
| 2:0 | CDR_GAIN | R/W | 0x4 | Phase-update interval in bits (see below) |
| 3 | CDR_FAST_LOCK | R/W | 0 | Acquisition mode: update every 8 bits until first lock, then CDR_GAIN |
| 4 | CDR_RST | R/W | 1 | CDR reset (active high): phase picker to phase 0, counters cleared |
| 7:5 | — | — | 0 | Reserved |

**CDR_GAIN:** sets how many bits of early/late votes are collected before the picked phase may move one step. 0x3 = 8 bits, 0x4 = 16 bits (default), 0x5 = 32 bits, 0x6 = 64 bits; 0x0–0x2 behave as 0x3, 0x7 as 0x6. Shorter intervals track larger frequency offsets and lock faster; longer intervals filter more noise. Recommended range: 0x3–0x6.

### 5.7 STATUS (Address 0x06, Read-Only)

| Bit | Name | R | Description |
| -- | -- | -- | -- |
| 0 | PLL_LOCK | R | PLL frequency lock indicator |
| 1 | CDR_LOCK | R | CDR phase lock indicator |
| 2 | TX_FIFO_FULL | R | TX FIFO full flag |
| 3 | TX_FIFO_EMPTY | R | TX FIFO empty flag |
| 4 | RX_FIFO_FULL | R | RX FIFO full flag |
| 5 | RX_FIFO_EMPTY | R | RX FIFO empty flag |
| 6 | PRBS_ERR | R | PRBS error detected (latched) |
| 7 | FIFO_ERR | R | FIFO overflow/underflow (latched) |

**Status Flags:**

* PLL_LOCK asserts when the feedback clock is within ±200 ppm of CLK_REF over the lock-detect window
* CDR_LOCK asserts when the picked phase has moved by at most ±1 step over 16 consecutive update intervals
* PRBS_ERR and FIFO_ERR are sticky and clear on read

### 5.8 DEBUG_ENABLE (Address 0x07)

| Bit | Name | R/W | Default | Description |
| -- | -- | -- | -- | -- |
| 0 | DBG_VCTRL | R/W | 0 | Shortcut: route VCO control voltage to DBG_ANA (same as DBG_ANA_SEL = 1) |
| 1 | DBG_PD | R/W | 0 | Route CDR early/late votes to DBG_DIG (uio\[7\]) |
| 2 | DBG_FIFO | R/W | 0 | Route FIFO status to DBG_DIG (uio\[7\]) |
| 7:3 | — | — | 0 | Reserved |

**Note:** Only one debug source may be active at a time.

### 5.9 ANA_CONFIG (Address 0x08) — *planned: the RTL register file decodes 0x00–0x07 today*

| Bit | Name | R/W | Default | Description |
| -- | -- | -- | -- | -- |
| 1:0 | TX_SWING | R/W | 0x2 | CML tail current: 0=4 mA, 1=5.3 mA, 2=6.7 mA, 3=8 mA (simulated far-end eye height through both pad paths and 5 cm of board: ≈200 / – / 330 / 390 mV, see the [TX page](modules/tx_cml.md)) |
| 4:2 | DBG_ANA_SEL | R/W | 0 | DBG_ANA source: 0=off (high-Z), 1=vctrl, 2=charge-pump output, 3=bias reference, 4=RX amplifier output common mode, 5=VDPWR/2 |
| 5 | VCTRL_EXT_EN | R/W | 0 | Connect VCTRL_EXT (ua\[5\]) to the VCO control node (with PLL_RST = 1: open-loop VCO) |
| 6 | VCO_AUTOTRIM | R/W | 1 | After PLL_RST release, step VCO_TRIM until vctrl settles mid-range |
| 7 | — | — | 0 | Reserved |

---

## 6\. I²C INTERFACE TIMING

### 6.1 AC Characteristics

| Parameter | Symbol | Min | Max | Unit |
| -- | -- | -- | -- | -- |
| SCL clock frequency | f_SCL | 10 | 24,000 | kHz |
| SCL low period | t_LOW | 0.5 | — | µs |
| SCL high period | t_HIGH | 0.5 | — | µs |
| SDA setup time | t_SU | 100 | — | ns |
| SDA hold time | t_HD | 0 | — | ns |
| Start condition hold | t_HD:STA | 0.6 | — | µs |
| Stop condition setup | t_SU:STO | 0.6 | — | µs |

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
 4. Write 0x00 to PLL_CONFIG\[6\] (release PLL reset)
 5. Poll STATUS\[0\] until PLL_LOCK asserts
 6. Write 0x05 to TX_CONFIG (enable TX with PRBS)
 7. Write 0x00 to DATA_SELECT (select PRBS source)
 8. Write 0x00 to CDR_CONFIG\[4\] (release CDR reset)
 9. Write 0x05 to RX_CONFIG (enable RX with PRBS check)
10. Poll STATUS\[1\] until CDR_LOCK asserts
11. Monitor STATUS\[6\] (PRBS_ERR should remain low)

For an external loop, wire TXP→RXP and TXN→RXN on the board with a 100 Ω resistor across RXP/RXN at the pins. For an on-chip loop without external wiring, set LPBK_EN (uio\[6\]) high.

### 8.2 Bring-up aids

* Count PLL_DIV16 (uio\[2\]) and FB_DIV (uio\[4\]) with the demo board's RP2040: 15 MHz and 24 MHz when locked.
* Open-loop VCO: PLL_RST = 1, ANA_CONFIG.VCTRL_EXT_EN = 1, sweep a voltage on VCTRL_EXT (ua\[5\]) and count PLL_DIV16 for each VCO_TRIM code; compare with the tuning curves on the [VCO page](modules/pll_vco.md).
* Observe vctrl / bias / CP output on DBG_ANA (ua\[4\]) with a high-impedance probe.

---

## 9\. MECHANICAL DATA

### 9.1 Package Information

Tiny Tapeout chip: the design occupies a 3×2 analog tile (≈ 493 × 226 µm) on the shared die; pins are reached through the TT carrier board.

---

## 10\. ORDERING INFORMATION

Not applicable (Tiny Tapeout shuttle project).

---

## 11\. REVISION HISTORY

| Rev | Date | Description | Author |
| -- | -- | -- | -- |
| v0.0.1 | 17/12/25 | Initial Draft | Ray Bello |
| v0.1.0 | 07/12/26 | Analog tile: TX/RX/debug on ua\[5:0\], 1.8 V only, CML TX, phase-picking CDR on the PLL phases, ANA_CONFIG register, analog status section | Ray Bello |

---

## 12\. ANALOG IMPLEMENTATION STATUS

Each analog module has a page with its schematic, every simulation (corners, waveforms, annotated plots) and a pass/fail table against its specification. One command reruns a module's tests and rewrites its page and this table: `tools/regress <module>` (all modules: `tools/regress`).

<!-- AUTO:analog-status BEGIN -->

_Generated by `tools/regress`; per-module pages in [modules/](modules/)._

| Module | Status | Key results | Last run |
|---|---|---|---|
| [PLL VCO (pll_vco)](modules/pll_vco.md) | ✅ pass | corners lockable at 240 MHz: 47 of 47; Kvco at lock point: 157 MHz/V; phase position error (max \|·\|): 0.0278 UI | 2026-12-07 21:11 |
| [PLL phase-frequency detector (pll_pfd)](modules/pll_pfd.md) | ✅ pass | small-signal gain around 0 (normalised): 1.01; reset pulse min over corners: 318 ps | 2026-12-07 21:18 |
| [PLL charge pump (pll_cp)](modules/pll_cp.md) | ✅ pass | max \|mismatch\| in 0.5–1.3 V, all codes: 3.61 %; worst \|mismatch\| over PVT, code 2: 6.67 %; static phase offset from CP (max \|·\|): 18.4 ps | 2026-12-07 21:21 |
| [PLL loop filter and loop dynamics (pll_lf)](modules/pll_lf.md) | ✅ pass | crossover, code 2 (default): 1.69 MHz; phase margin, code 2: 61.1 °; worst phase margin, code 2, filter corners × Kvco ±30 %: 57.8 ° | 2026-12-07 21:24 |
| [PLL feedback divider ÷10 (pll_div)](modules/pll_div.md) | ✅ pass | division ratio at 240 MHz: 10; max clock with ÷10 correct (worst corner): 1.5e+03 MHz | 2026-12-07 21:26 |
| [PLL closed loop (pll)](modules/pll_loop.md) | ✅ pass | lock time (±0.1 %) after reset, tt: 1.12 µs; lock time (±0.1 %) after reset, ss: 1.66 µs; period jitter (deterministic) RMS, tt: 0.255 ps | 2026-12-07 21:37 |
| [TX CML driver (tx_cml)](modules/tx_cml.md) | ✅ pass | far-end eye height, TX_SWING 2: 324 mV; worst far-end eye height over corners, TX_SWING 2: 258 mV; supply current, TX_SWING 2: 6.46 mA | 2026-12-07 21:39 |
| [RX limiting amplifier (rx_la)](modules/rx_la.md) | ✅ pass | mid-band gain (min over corners): 37.3 dB; smallest error-free input: 5 mV p-p; chip errors at 25 mV, worst corner: 0 | 2026-12-07 21:41 |

[PLL VCO (pll_vco): key plot](modules/pll_vco/vco_tuning.png) · [PLL phase-frequency detector (pll_pfd): key plot](modules/pll_pfd/pfd_transfer.png) · [PLL charge pump (pll_cp): key plot](modules/pll_cp/cp_currents.png) · [PLL loop filter and loop dynamics (pll_lf): key plot](modules/pll_lf/lf_bode.png) · [PLL feedback divider ÷10 (pll_div): key plot](modules/pll_div/div_waveform.png) · [PLL closed loop (pll): key plot](modules/pll_loop/pll_lock.png) · [TX CML driver (tx_cml): key plot](modules/tx_cml/tx_eyes.png) · [RX limiting amplifier (rx_la): key plot](modules/rx_la/la_sensitivity.png)

<!-- AUTO:analog-status END -->
