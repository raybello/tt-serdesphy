# CDR implementation plan: phase picking on the PLL's ten phases

> **Architecture decision (D5, 2026-12-07):** the receiver has no VCO of its own. It
> oversamples the data with the ten phases of the PLL's 5-stage ring and selects the sample
> nearest the eye centre digitally. This replaces the earlier plan (Alexander bang-bang
> phase detector + charge pump + a second ring VCO). Reasons: two ring oscillators at nearly
> the same 240 MHz on one substrate and supply pull and injection-lock each other; a second
> VCO doubles the analog risk and area; and a digital picker is fully verifiable in the UVM
> regression. Datasheet: [`docs/info.md`](../../info.md) §4.1, §4.3, §5.6.

## 1. Requirements

| Parameter | Value | Source |
|---|---|---|
| Line rate | 240 Mbps Manchester chips (UI = 4.167 ns) | §1 |
| Phase resolution | T/10 = 0.1 UI (417 ps) | ring with 5 stages, both edges |
| Frequency tracking | ≥ ±2000 ppm | §4.3 |
| Lock time | ≤ 5 µs from CDR_RST release | §4.3 |
| Update interval | 8 / 16 / 32 / 64 bits (`CDR_GAIN` 3–6) | §5.6 |
| `CDR_LOCK` | picked phase moved by ≤ ±1 step over 16 consecutive update intervals | §5.7 |
| Clocking | only the ten samplers see PH\[9:0\]; everything after runs on CLK_240M = PH0 | §4.1 |

## 2. Architecture

```
 RXP/RXN ─► term + limiting amp ─► CML→CMOS ─► d ──┬─► DFF @PH0 ─┐
                                                   ├─► DFF @PH1 ─┤   two-stage retimer   10-bit snapshot S[9:0]
                                                   │    ...      ├─► (PHk → PH(k+5) → PH0) ─────────────────────► CDR logic @ CLK_240M
                                                   └─► DFF @PH9 ─┘
 PLL ring taps ph0..ph4 (+ complements) ─► PH[9:0] in rising-edge order:
   PH0=ph0, PH1=~ph1, PH2=ph2, PH3=~ph3, PH4=ph4, PH5=~ph0, PH6=ph1, PH7=~ph2, PH8=ph3, PH9=~ph4
```

**Analog-side std cells (laid out with the analog generators, plan D6):** the ten samplers
(`dfxtp`), the phase-complement inverters, and the first retiming stage. Their clock-to-Q and
setup/hold at each phase are checked at transistor level (module `rx_samplers`), because the
phase spacing is only 417 ps.

**Digital macro (CLK_240M):**

1. **Edge detector:** `e[k] = S[k] ^ S[k+1]` (and `S[9] ^ S_prev[0]` across the snapshot
   boundary). Manchester guarantees at least one transition per bit, so every snapshot has
   an edge position.
2. **Phase error:** for each detected edge at position *k*, the ideal sampling phase is
   *k + 5 (mod 10)*. The error against the current pick *p* is
   `err = ((k + 5 − p + 5) mod 10) − 5` in −5…+4. `err > 0` votes *late*, `err < 0` *early*.
3. **Vote accumulator:** each edge adds its vote; when the net count reaches K the pick moves one
   step toward it and the count restarts. K = 2 << (`CDR_GAIN` − 3) with `CDR_GAIN` clamped to 3…6
   (2, 4, 8, 16); `CDR_FAST_LOCK` uses K = 2 until the first lock. Tracking scales with edges, not
   time, so sparse (bursty) traffic still tracks and an idle line simply holds the phase.
   *Re-acquire:* after ≥ 16 periods without an edge the next 8 edges use K = 1.
4. **Bit selection and slip:** the bit is `S[p]`. When *p* wraps 9→0 the next sample would repeat a
   chip, so that cycle delivers no bit; when it wraps 0→9 last cycle's `S[9]` would be skipped, so
   that cycle delivers two (`nbits` = 2: last `S[9]`, then this `S[9]`). `rx_top` shifts in 0, 1 or
   2 bits per cycle and checks the Manchester word window after each bit.
5. **Lock detector:** per 256-cycle window, an edge is *good* when it lands within ±1.5 phases of
   where the current pick expects it. `CDR_LOCK` when ≥ 16 edges were seen and ≥ 7/8 were good;
   cleared when < 3/4 were good or the window held < 4 edges (an idle line never reads as locked).
   Steady steps while following a frequency offset don't affect it.
6. **Debug:** `CDR_STEP` (uio\[5\]) toggles on every move;
   `DEBUG_ENABLE.DBG_PD` puts the raw early/late votes on DBG_DIG.

Tracking limits (measured, `uvm_tb/unit/run_cdr_unit.sh`, 60 ps edge jitter): continuous traffic
error-free at ±5000 ppm; bursty traffic (16-chip words between idle gaps) error-free while
longest gap × offset ≤ ~0.25 UI (120-chip gaps at ±2000 ppm, 40 at ±5000 ppm). During an idle gap
there are no edges, so the phase cannot be corrected and drifts by gap × offset.

## 3. Verification

| Level | What | Where |
|---|---|---|
| Algorithm (behavioral RTL) | Rewrite `serdesphy_ana_cdr.v` as the picker above; replace `serdesphy_ana_cdr_vco.v` by the 10-phase output of the PLL VCO model. UVM: lock from every initial phase; ±0, ±500, ±2000, ±5000 ppm offset of the *far-end* transmitter (a remote-TX model in the harness, not a CDR VCO offset); random jitter up to 0.15 UI RMS; BER on PRBS-7; lock time vs `CDR_GAIN`. | `uvm_tb/` |
| Samplers (transistor) | 10 × dfxtp on the extracted VCO phases: setup/hold windows, metastability resolution within one PH-to-PH0 retime, sample-to-sample skew | `analog/sim/rx_samplers` → [`docs/modules/rx_samplers.md`](../../modules/) |
| Phase spacing | from the VCO: spacing error and duty at every corner | [`docs/modules/pll_vco.md`](../../modules/pll_vco.md) |
| Mixed signal | Verilator picker RTL in ngspice (`d_cosim`) with transistor VCO + samplers + limiting amp; loopback BER with transient noise | `analog/sim/mixed` (plan §6.3) |
| Gate level | 240 MHz domain STA at ss/1.60 V/100 °C and a GL run of the picker | `openlane/serdesphy_digital` |

## 4. Migration from the current RTL

- Remove `serdesphy_ana_cdr_vco.v`; `serdesphy_ana_pll_vco.v` gains a `ph[9:0]` output
  (ideal phases derived from its period).
- `serdesphy_ana_cdr.v` (Alexander) is removed; `src/analog/ana_rx/serdesphy_ana_cdr_samplers.v`
  models the ten samplers (sample k at k·T/10 after each clock edge) and
  `src/digital/rx/serdesphy_cdr_picker.v` is the synthesizable logic above, instantiated in the PMA
  model for now (it moves into the hardened digital macro at tile integration).
- `clk_240m_cdr` disappears: the RX digital runs on `clk_240m` with `bit_valid`.
- `CDR_FREQ_OFFSET_PPM`: the old CDR VCO model now stands in for the *receiving chip's* own PLL
  (free-running at 240 MHz × (1 + ppm)) and clocks the samplers and RX logic, so the single-chip UVM
  harness sees the frequency difference of a two-board link. `cdr_freq_offset_test` runs at ±2000 ppm
  in the nightly regression.

## 5. Milestones

- [x] Architecture decided and datasheet updated (§4.1, §4.3, §5.6, §5.7)
- [x] VCO with 10 ordered phases within ±0.05 UI of k·T/10 (module `pll_vco`: 0.028 UI; the complements carry the 52.8 % tap duty)
- [x] Picker RTL + unit regression (offsets to ±5000 ppm, jitter, bursty traffic) + UVM (loopback, PRBS, FIFO, ±2000 ppm offset)
- [ ] Sampler/retimer schematic + transistor-level timing sims
- [ ] Mixed-signal loopback BER
- [ ] Sampler layout (std-cell row in the analog generator flow), LVS, PEX re-sim
