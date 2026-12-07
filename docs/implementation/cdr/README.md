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
3. **Vote integrator:** signed counter over the update interval set by `CDR_GAIN`
   (8 · 2^(CDR_GAIN−3) bits, clamped to 8…64). At the end of the interval: if
   `|votes| ≥ interval/4`, move *p* one step toward the votes. `CDR_FAST_LOCK` forces the
   8-bit interval until the first `CDR_LOCK`.
4. **Bit selection and slip:** the bit is `S[p]`. When *p* wraps 9→0 the same bit would be
   taken twice (output 0 bits that cycle); when it wraps 0→9 one bit would be missed (output
   2 bits: `S[9]` of the previous snapshot and `S[0]`). A 2-bit elastic buffer turns this into
   the steady 1-bit stream for the deserializer, plus `bit_valid`.
5. **Lock detector:** a history of the last 16 update decisions. `CDR_LOCK` when the net
   movement over them is ≤ 1 step; it clears on 4 consecutive moves in one direction.
6. **Debug:** `CDR_STEP` (uio\[5\]) toggles on every move;
   `DEBUG_ENABLE.DBG_PD` puts the raw early/late votes on DBG_DIG.

Tracking limit: one step (0.1 UI) per update interval → 0.1/interval UI per bit. At the
default 16-bit interval that is 6250 ppm; at 64 bits 1560 ppm. So `CDR_GAIN = 0x6` does **not**
meet ±2000 ppm: the datasheet recommends 0x3–0x5 for links between two boards.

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
- `serdesphy_ana_cdr.v` becomes the samplers + retimer model (10 × flops on `ph[k]`),
  `serdesphy_cdr_picker.v` (new, digital, in `src/digital/rx/`) the logic above.
- `clk_240m_cdr` disappears: the RX digital runs on `clk_240m` with `bit_valid`.
- `CDR_FREQ_OFFSET_PPM` moves from the CDR VCO to a remote-transmitter model in the test
  harness (`docs/cdr-frequency-offset-testing.md` to be updated with the RTL change).

## 5. Milestones

- [x] Architecture decided and datasheet updated (§4.1, §4.3, §5.6, §5.7)
- [x] VCO with 10 ordered phases within ±0.05 UI of k·T/10 (module `pll_vco`: 0.028 UI; the complements carry the 52.8 % tap duty)
- [ ] Picker RTL + UVM tests (offset, jitter, lock time)
- [ ] Sampler/retimer schematic + transistor-level timing sims
- [ ] Mixed-signal loopback BER
- [ ] Sampler layout (std-cell row in the analog generator flow), LVS, PEX re-sim
