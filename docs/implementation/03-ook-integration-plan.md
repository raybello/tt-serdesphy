# Integration plan: bringing the ook-asic-radio analog flow into tt-serdesphy

Source reviewed: [mattvenn/ook-asic-radio](https://github.com/mattvenn/ook-asic-radio) @ `70033c5`
(2026-11-29), Apache-2.0 like this repo. It is a 3×2 analog Tiny Tapeout tile on sky130
(ttsky26d), signed off with DRC 0 (magic + KLayout), LVS match, TT precheck pass, and a
documented PEX and mixed-signal verification campaign. Tool environment:
[../analog_env.md](../analog_env.md).

This plan says what to take, what to adapt, what to design new, and in what order, so that
the submitted GDS contains real circuits instead of the behavioral stand-ins.

---

## 0. Progress (updated 2026-12-07)

**Decisions D1–D8 accepted as recommended** (3×2 analog tile; TX/RX/debug on `ua[5:0]`; 1.8 V only;
CML TX; phase-picking CDR on the single PLL — the datasheet and CDR plan are updated; 240 MHz logic
split as D6; OOK-style flat analog tree; sign-off on the D8 corner set once results are in).

| Item | State | Where |
|---|---|---|
| Tools container + X11 (XQuartz/Colima), sky130A | done, tested (xschem, KLayout, magic GUIs; ngspice batch) | [analog_env.md](../analog_env.md) |
| Phase 0: OOK kit port | done: 33 schematics regenerate byte-identical; 6 block layouts XOR = 0; DRC 0 (magic + KLayout), antenna 0, LVS match on all; magic 8.3.642 built for PEX (the image's 8.3.706 loses ~40 % of substrate C), `tx_ring` extraction identical to OOK's | `analog/` |
| Test/doc framework | done: `tools/regress [module]` runs a module's sims at PVT, writes `docs/modules/<m>.md` with annotated plots and a pass/fail table, and refreshes `docs/info.md` §12 | `analog/sim/simkit.py`, `regress.py` |
| `pll_vco` | **pass**: 110–327 MHz over trim; all 47 PVT/bias corners lock at 240 MHz with ≥ 0.13 V vctrl margin; Kvco 155 MHz/V; 10 phases within 0.029 UI; 245 µA. Redesigned after the first extraction (ring stages ×8, 22 fF ring-node wiring in the schematic, compact part-based layout): extracted trim 8 = 235.8 MHz vs 236.1 MHz in schematic | [modules/pll_vco.md](../modules/pll_vco.md) |
| `pll_cp` | **pass**: mismatch ≤ 3.6 % (tt), ≤ 6.7 % (45 corners); compliance 0.22–1.60 V; static offset ≤ 18 ps (redesigned from the results: 2 µm mirrors; tracking dummy-node buffer with low-Vt loads) | [modules/pll_cp.md](../modules/pll_cp.md) |
| `pll_pfd`, `pll_div`, `pll_lf` | **pass**: PFD gain 1.01, no dead zone, reset pulse 318–723 ps; ÷10 works to ≥ 1.5 GHz at every corner; loop fc 1.69 MHz, PM 61° (≥ 58° over corners × Kvco ±30 %) | [modules/](../modules/) |
| `pll` closed loop | **pass**: transistor-level lock in 1.1–2.1 µs at tt / ss 85 °C 1.62 V / ff −40 °C 1.98 V, ≤ 2.5 ppm, vctrl 0.87–0.93 V, ripple ≤ 7.7 mV, deterministic jitter ≤ 0.21 ps RMS, random 1.5 ps RMS | [modules/pll_loop.md](../modules/pll_loop.md) |
| `tx_cml` | **pass**: far-end eye 324 mV × 0.97 UI (TX_SWING 2, 6.5 mA), worst corner 258 mV × 0.96 UI, through both TT pad paths + 5 cm | [modules/tx_cml.md](../modules/tx_cml.md) |
| `rx_la` | **pass**: ≥ 37.5 dB, ≥ 434 MHz over corners (6.5 kΩ loads); ≥ 36 dB at iref ×0.6; error-free from 5 mV p-p; 0 errors and ≤ 0.125 UI jitter at 25 mV at every corner; 0.67 mA | [modules/rx_la.md](../modules/rx_la.md) |
| `rx_samplers` | **pass**: 10 phase samplers sample within 0.009 UI of k·T/10 and in order at tt / ss 85 °C 1.62 V / ff −40 °C 1.98 V | [modules/rx_samplers.md](../modules/rx_samplers.md) |
| `serdes_bias` | **pass**: 8.9 µA per output (tt), 6.1–13.3 µA over 63 corners incl. resistor corners (the VDD/3 ÷ R_poly reference); every consumer is verified over iref ×0.6 … ×1.4 (VCO lock, loop PM ≥ 50°, TX eye ≥ 207 mV, RX error-free at 25 mV) | [modules/bias.md](../modules/bias.md) |
| `dbg_mux` | **pass** after adding a 220 kΩ isolation resistor: a probe draws ≤ 3.1 µA from vctrl (was a 660 mV charge-sharing dip); injection ≤ 1.9 mV; leakage ≤ 0.39 nA hot; 40 kHz to a scope | [modules/debug_mux.md](../modules/debug_mux.md) |
| PLL random jitter, Monte-Carlo mismatch | **pass**: VCO device noise 2.0 ps RMS period jitter, 4.7 ps RMS absolute in the closed loop; 30 mismatch samples: RX 0 chip errors at 25 mV (residual offset σ 39 mV), CP mismatch \|mean\| + 3σ 5.6 % | [modules/pll_jitter.md](../modules/pll_jitter.md), [modules/mismatch.md](../modules/mismatch.md) |
| CDR picker RTL + UVM; pin move in RTL; `ANA_CONFIG` register | **done**: UVM 32/32, CDR unit 10/10 (±2000 ppm), TT gds/fpga/test/docs CI green | [cdr/README.md](cdr/README.md) |
| Block layouts (phase 4) | **all 11 done** (plus `bias_gen` updated to low-Vt), every one DRC 0 (magic + KLayout), antenna 0, LVS match (`tools/layout`, 12 blocks): `pll_vco` 116×46 µm, `pll_cp` 119×41, `pll_lf` 87×41, `pll_pfd` 32×30, `pll_div` 36×30, `rx_la` 141×86, `rx_samplers` 50×46, `tx_cml` 112×66, `serdes_bias` 84×72, `dbg_mux` 46×19: about 45k of the tile's 111k µm². Netlist-driven rows (`autorows.py`); std-cell logic as LibreLane macros (`openlane/mkmacro.py`); blocks with passives / high-current devices assembled from parts and routed with OOK's grid router (`compose.py`, `route.py`). The gates inside pll_vco / tx_cml / rx_la are drawn as their transistors (`tc_*` cells, the hd cells' devices; sims unchanged to < 0.2 %). The `pll` assembly (`layout/gen/pll.py`): the five blocks placed and routed with compose (218×100 µm), DRC 0, antenna 0, LVS against `pll.sch` | `analog/layout/` |
| PEX re-sims (phase 4 gate) | `tools/regress --pex`: every module test with every laid-out block simulated from its magic R + C extraction (`layout/pex/*.spice`; the PLL loop on the extracted `pll`), PVT sweeps at nominal + the four extremes; [modules/pex.md](../modules/pex.md) compares every metric with the schematic run | `analog/sim/`, `docs/modules/pex/` |
| Digital macro (phase 3) | `serdesphy_digital` (`src/digital/serdesphy_digital.v`): the RTL with the behavioral analog removed, plus the CDR sampler retimer, the PLL lock detector (from the behavioral PLL), the analog block controls and a `PLL_BYPASS` clock mux. The CDR picker and the RX accumulator were pipelined for 240 MHz. UVM runs the same RTL inside a tile model (`src/serdesphy_tile_model.v`): all tests pass. LibreLane: 320 × 202 µm, 72 % utilization, DRC / LVS / antenna clean, setup + hold met at tt and ff (ss 100 °C 1.60 V misses 240 MHz by 3.8 ns; repair targets tt / ff) | `macros/serdesphy_digital/` |
| Tile (phase 5) | **4×2** analog tile (D1 revised: the macro alone is ~65k µm² with routing, the analog ~50k; 3×2 is 111k). Macro at the west edge under the TT digital pins, analog blocks east of it, `ua[]` wires in a strip under the macro; routed with OOK's router from `tile_nets.py`; `check_tile.sh` (DRC, antenna, LVS, TT pin rules); CI: `custom_gds` + precheck + tile check | `analog/layout/gen/tile.py`, `gds/`, `lef/` |

**Learned from simulation so far** (each changes a spec or the architecture):
- The TT analog pin path (~125 Ω series, ~5 pF) means the RX termination must be **on the board at
  the RX pins**; an on-chip 100 Ω termination behind the pad path divided the far-end eye by ~6. The
  TX needs no separate back-termination (the path is the source termination); loads are 200 Ω.
- sky130's standard PMOS (|Vt| ≈ 1 V) starves PMOS mirrors and OTA loads at 1.8 V: use low-Vt PMOS
  for bias mirrors and loads (charge-pump buffer, TX bias chain).
- The VCO's complement phases inherit the tap duty error (52.8 %), so phase spacing alternates by
  ±0.028 UI: the CDR spec is "ordered, within ±0.05 UI of k·T/10", not uniform spacing.
- The loop filter's MOS capacitor loses capacitance below ~0.6 V; the auto-trim keeps the lock point
  in 0.7–1.1 V.
- The PLL settles with a −75 to −174 ps reference-to-feedback offset (PFD/divider path delays, not the
  charge pump, which contributes ≤ 18 ps). Nothing in this system aligns to the reference phase, so it
  is reported, not specified.
- The bias reference (VDD/3 across a poly resistor) spreads 6.1–13.3 µA over PVT; rather than a
  bandgap, every block is verified over iref ×0.6 … ×1.4 (`simkit.IREF_RANGE`). The RX amplifier
  needed 6.5 kΩ loads (was 6 kΩ) to keep ≥ 35 dB at the low end.
- A scope on an internal node is a 15 pF load: switched straight onto vctrl it would dump charge into
  the 1.1 pF filter node and add a pole near the loop crossover. DBG_ANA has a 220 kΩ series resistor.
- Layout: rows.py's per-group drain bars short a folded pass device (wide ones become parallel
  single fingers); long control tracks to W 1 / L 0.15 switch gates break the antenna ratio (switches
  go next to their pins); mA devices need separate source / drain bands (`power_dev_part`); a router
  landing needs a track ≥ 0.8 um wide.
- `CP_CURRENT` = 3 (80 µA) puts the loop crossover at 3.1 MHz ≈ f_ref/8: fine for acquisition, not as
  the default (datasheet updated).

---

## 1. Where this project stands vs. what would tape out today

| Topic | Today | Consequence |
|---|---|---|
| Flow | Digital TT flow (`info.yaml` `tiles: 1x2`, LibreLane hardens `tt_um_raybello_serdesphy_top`) | All `src/analog/**/*.v` go through synthesis. |
| Analog blocks | Behavioral Verilog. `serdesphy_ana_pll_vco.v` is a **constant 0** under `SYNTHESIS`; charge pump and loop filter are placeholders | The current GDS has no oscillator, no PLL and no CDR. TX would never toggle on silicon. |
| TX/RX pins | `uio[2..5]` (digital GPIO pads) | Digital pads and the CML spec (100 Ω diff, 400–800 mVpp, 240 Mbps) don't mix. Real differential I/O has to use the analog pins `ua[]`. |
| Area | Yosys: 29.7k µm² of std cells (62 % flops) | At ~60 % placement density that is ~50k µm², already more than a 1×2 tile (~36k µm²) before any analog. |
| Analog views | `02-analog-digital-dual-flow-framework.md` describes the intended flow; nothing exists yet | OOK provides a working version of almost all of it. |

So the move is from a **digital TT project with behavioral analog** to an **analog TT project
(custom GDS)**. The digital part becomes a hardened macro, placed and routed together with
transistor-level analog blocks in a TT analog template, which is exactly OOK's architecture.

---

## 2. What OOK gives us

### 2.1 Flow and infrastructure (high value, mostly copy and adapt)

| OOK path | What it is | Action here |
|---|---|---|
| `tools/osic`, `osic-mac`, `osic-inimage` | Headless runner for the tools image | **Done:** rewritten as `tools/osic` + `tools/osic-x` (X11) for this repo. |
| `.spiceinit`, `xschemrc` | ngspice flags, xschem setup | **Done:** adapted (`analog/xschem` on the symbol path). |
| `tools/xsch.py` | Python writer for xschem `.sch`/`.sym` (net-label connectivity, sky130 device and std-cell helpers, testbench code blocks) | **Copy as-is.** All schematics and testbenches are generated from `analog/xschem/gen/*.py`, as in OOK. |
| `layout/gen/lay.py` | KLayout layout kit: `Block`, `Fet` (wraps PDK pcells, reads terminals), DRC-safe via arrays, metal stacks, pins, `write_ref` | **Copy as-is.** Needs gdsfactory 8.5 (`tools/kpcell_setup.sh`). |
| `layout/gen/rows.py` | Row builder for P/N device rows plus routing tracks | **Copy as-is.** |
| `layout/gen/passives.py` | Poly resistors, MIM caps | **Copy.** Loop filter, terminations, CML loads. |
| `layout/gen/top.py`, `top_nets.py`, `route.py` | Tile placement from `floorplan.json`, TT template pins from the DEF, A* grid router (met1–met4, DRC-clean by construction, diff-pair "follow") | **Adapt.** Swap the block list, netlist and floorplan; the router is generic. |
| `layout/floorplan/tt_analog_3x2_3v3.def`, `tile.json`, `tools/floorplan_*.py` | TT analog template and floorplan helpers | **Copy.** Pick the DEF for the chosen tile size (D1). |
| `layout/check.sh` | Per-block magic DRC, KLayout DRC (`sky130A_mr.drc`, TT precheck deck), antenna, density, netgen LVS (with std-cell-aware path and property-error fail) | **Copy as-is.** |
| `layout/check_top.sh`, `lvs_top_src.py` | Tile DRC/antenna/LVS + local TT precheck (met5, power pins, analog pin ring rule) | **Adapt** (top name, pins). |
| `layout/pex.sh`, `pexfix.py`, `tools/pexswap.py`, `layout/pex_tile.sh` | Magic R+C extraction, port-order fix, swap extracted subckts into decks, tile extraction | **Copy.** Check the magic version first (phase 0). |
| `layout/export_tt.sh` | Copies the routed tile to `gds/` and writes `lef/` with `USE POWER/GROUND` fixed | **Adapt** (top name). |
| `tools/check_pinout.py` | Checks that info.yaml, the top schematic and the digital macro agree | **Adapt.** |
| `tools/gds_links.py`, `render_gds.py` | Block table with TT GDS-viewer links, PNG renders | **Copy.** |
| `openlane/radio_digital/` + `signoff/repro` | LibreLane v3 macro config (absolute die area, pin order cfg, met4 max, decap cells), STA/DRC/LVS repro | **Adapt** for `serdesphy_digital`. |
| `formal/eqy/`, `.github/workflows/eqy.yaml` | RTL vs gate-level equivalence of the macro | **Adapt.** |
| `sim/mixed/` (`build_so.sh`, `gen_mixed.py`) | **Verilator RTL inside ngspice** (XSPICE `d_cosim`) next to transistor-level blocks | **Adapt.** The backbone of PLL/CDR lock verification (§6.3). |
| `sim/rerun/sched.py`, `durations.py`, `watch.py`, `xor_gds.py` | Job scheduler for long corner/PEX campaigns (thread budget), GDS XOR for regenerations | **Copy.** |
| `.github/workflows/gds.yaml` (`custom_gds@ttsky26d`), `lvs.yaml`, `docs.yaml` | TT custom-GDS action + precheck + viewer; tile LVS in CI | **Adapt and replace** the current digital `gds.yaml`. |
| `docs/layout.md`, `docs/sim_learnings.md`, `docs/learnings.md`, `docs/verification.md` | Hard-won rules: EM/IR limits, pcell facts, PDN, ngspice/xschem traps | **Keep as references** (link, don't copy wholesale); copy the checklists into our docs. |

### 2.2 Analog blocks and how they map

OOK is a 433 MHz OOK radio, so no block drops in unchanged as a SerDes block. Several are
close relatives, though, and all come with generator + testbench + layout + LVS reference.

| OOK block | What it is | SerDes use | Reuse level |
|---|---|---|---|
| `bias_gen` | I = V/R reference (OTA + xhigh poly, 60 µA), mirrored outputs, `vcm` = 2/3 VDD, enable | Master bias for CP, VCO, RX LA, TX CML tail | **Near as-is**: change mirror ratios/outputs. |
| `amp_dp` / `amp_dpc` / `lna_chain` | NMOS diff pair + poly loads; capacitively degenerated variant; DC-coupled chain with on-chip input coupling and CM bias | **RX limiting amplifier** (240 Mbps Manchester is DC-balanced, so the AC-coupled, offset-immune chain fits). Same topology is a **CML TX driver** with 50 Ω loads. | **Adapt**: retune W/L/RL/tail for ≥ 400 MHz BW and the required gain. |
| `tx_ring` (+ `sim/ring/*`, `docs/archive/plan_ring_tune.md`) | Std-cell ring (nand2 enable + 22 × inv_2), two-row layout generator, calibrated wiring C; a parked plan comparing taps+varactor / starved legs / analog current-starved tuning | **PLL VCO** and (if kept) CDR VCO | **Adapt**: needs tuning (current-starved + coarse legs) and retargeting to 240 MHz. The tuning plan's phase-1 test list is the right VCO characterisation plan. |
| `tx_ls` / `tx_ls_en` | 1.8 → 3.3 V level shifter | Only if a block runs from VAPWR (D3) | Optional. |
| `tx_drv` | Thick-oxide NAND + inverter taper into the pad | Reference for driving the pad/EM sizing; not CML | Reference. |
| `comp_ct` | Continuous-time comparator with trim (slow, ~100 kHz pole) | Too slow as the data slicer; useful as a **VCO-ok / CP-ok / lock-voltage window** comparator | Adapt for status monitors. |
| `r2r` | 8-bit R-2R ladder (poly) | LA offset trim, or a fine VCO/CP trim DAC | Optional. |
| `lpf_rc` | Poly R + MIM RC | Pattern for the **PLL loop filter** | Adapt (values and caps type). |
| `dbg_tg` | Thin-oxide transmission gate with local inverter | **DBG_ANA analog mux** (Vctrl, CP out, bias, LA CM) to a `ua` pin | **As-is**, instantiated N times. |
| `decap_vdpwr` / `decap_vapwr` | MOS + MIM decap groups, LVS-friendly | Supply decap around VCO/CP/TX | **As-is.** |
| `pad_model` | TT analog pad: ESD clamps, ~5 pF, bond-wire L | In every TX/RX/DBG testbench | **As-is.** |
| `avg_sc`, `log_det`, `det_cell`, `cdet`, `ctrim` | RSSI / averaging specific to OOK | — | Not used. |

---

## 3. Decisions (all accepted 2026-12-07)

Each was accepted as recommended; they set the rest of the plan.

**D1. Tile size: 3×2 analog (recommended; revised to 4×2 at tile integration: the hardened macro needs 320 × 202 µm and the analog blocks ~50k µm², more than a 3×2 holds).** 493 × 226 µm ≈ 111k µm². Budget: digital macro
~45–50k µm² (less if the FIFOs move to latches or shrink), PLL ~12–18k (the loop-filter cap
dominates), RX ~8k, TX CML ~4–6k (EM-sized wiring), bias + debug ~5k, routing channel and
decap the rest. 2×2 (~73k µm²) only works if the digital shrinks a lot. Analog tiles cost
more on TT; that is your call.

**D2. Pins.** Move the high-speed and analog signals to `ua[]`. Proposed:
`ua[0]` TXP, `ua[1]` TXN, `ua[2]` RXP, `ua[3]` RXN, `ua[4]` DBG_ANA (`dbg_tg` mux),
`ua[5]` VCTRL_FORCE/sense (for open-loop VCO characterisation at bring-up; very useful).
This frees `uio[2..5,7]`: use them for **digital bring-up taps**: PLL clock ÷16, recovered
clock ÷16, VCO ÷N, lock flags. The TT demo board's RP2040 can count those frequencies.
`docs/info.md`, `info.yaml` (`analog_pins: 6`, `language: Analog`) and the UVM pin map follow.

**D3. Supplies: 1.8 V only (`uses_vapwr: false`) recommended.** A CML driver at 1.8 V
gives 400–800 mVpp diff with a 4–8 mA tail. Use VAPWR only if the TX swing or RX input
common-mode range demands it, which brings in `tx_ls`.

**D4. TX driver: CML (spec) recommended over voltage-mode.** It reuses the `amp_dp` diff-pair
generator, draws constant supply current (fewer PLL spurs, less RX interference), and matches
the datasheet. Programmable tail (2 bits) for swing.

**D5. CDR architecture: phase-picking CDR from the PLL's multiphase ring (recommended for
the first tapeout), not a second VCO.** Two ring oscillators running at almost the same
240 MHz on one substrate and supply will pull and injection-lock each other. Phases from
the PLL ring (a 5- or 7-stage ring gives 10 or 14 phases, ~0.3–0.4 ns apart) are sampled by
std-cell flops and a digital phase picker follows the data. ±ppm offsets between boards are
tracked by rotating the picked phase. This changes the datasheet's CDR section (`CDR_GAIN`
and `CDR_VCO` become picker loop settings). Keep the spec's bang-bang CDR + VCO only if the
analog CDR itself is a goal.

**D6. Where the 240 MHz logic lives.**
- `serdesphy_digital` (LibreLane macro): CSR, I²C, POR, PCS, FIFOs, PRBS, lock detect,
  phase-picker FSM, and the 16-bit serializer/deserializer with a 240 MHz clock domain and
  its own SDC, signed off at ss/1.60 V/100 °C (OOK's `signoff/sta` corner set).
- Analog-side std-cell cells (xschem with std cells, laid out with the KLayout generators
  like `tx_ring`): **PFD**, **÷10 prescaler**, **data samplers** and the final TX retimer,
  so the loop-critical and phase-critical timing isn't left to P&R.

**D7. Directory layout: OOK-style flat tree under `analog/` (recommended) instead of the
per-cell packages in doc 02.** All the OOK scripts assume `xschem/`, `layout/`, `sim/`
siblings. Porting is cheap if we keep that, and doc 02's intent (status per view) moves into
one `analog/views.json` checked by CI. Verilog stays under `src/` as TT requires.

**D8. Operating range for sign-off.** The datasheet says −40…85 °C and AVDD 3.0–3.6 V; OOK
signed off 10–50 °C and 1.71–1.89 V. Recommend tt/ss/ff/sf/fs × {−40, 27, 85 °C} ×
{1.62, 1.8, 1.98 V} for the PLL/VCO tuning range (range is what fails), and a reduced set for
long PEX transients.

---

## 4. Target repository layout

```
analog/              an OOK-shaped root, so the ported scripts run unchanged
  xschemrc           sky130A + analog/xschem on the symbol path (the repo-root xschemrc sources it)
  tools/             xsch.py (schematic writer), xor_gds.py, pexswap.py, gds_links.py, kpcell/magic setup
  xschem/            *.sch, *.sym (generated) + gen/*.py (generators, using tools/xsch.py)
  layout/            <block>.gds (generated, committed) + gen/*.py (lay.py, rows.py, passives.py, top.py, route.py)
    ref/             LVS reference netlists written by the generators
    pex/             extracted netlists (committed, for re-sim)
    floorplan/       TT template DEF, floorplan.json, tile.json
    check.sh  check_top.sh  pex.sh  pexfix.py  export_tt.sh
  sim/<block>/       testbench drivers (python) + analysis; outputs in build/
  sim/mixed/         Verilator-in-ngspice decks (PLL/CDR loop, servo-type loops)
  sim/rerun/         scheduler for corner/PEX campaigns
  views.json         per-block status: schematic / sim / layout / DRC / LVS / PEX / model-calibrated
openlane/serdesphy_digital/   LibreLane config, pin_order.cfg, signoff repro
macros/serdesphy_digital/     hardened views (gds, lef, nl.v, pnl.v, def)
gds/  lef/                    the submitted tile (TT custom_gds action reads these)
src/project.v                 LVS stub of the tile (instances = layout)
src/digital/**  src/analog/** behavioral RTL: still the UVM golden model, no longer synthesized
tools/                        osic, osic-x, xsch.py, check_pinout.py, gds_links.py, kpcell_setup.sh, ...
build/                        all generated work (git-ignored)
```

---

## 5. Block-by-block design plan

Targets come from `docs/info.md` and the per-block plans (`pll/`, `tx_driver/`, `rx_receiver/`,
`cdr_vco/`). The numbers below are first-cut sizing to be confirmed in phase 2 sims.

### 5.1 Bias (`bias_gen`, from OOK)
Keep the I = V/R core (process-tracking with the poly loads used in LA/CML, so gains and
swings are resistor ratios). Outputs: CP reference (to be ×1/2/4/8 for `CP_CURRENT`), VCO
starve reference, LA tail, CML tail (2-bit programmable), comparator bias. Enable from CSR
(`analog_iso_n`). Testbench: OOK's `tb_bias` corners plus start-up from 0 V supply ramp.

### 5.2 PLL (24 → 240 MHz)
- **VCO**: ring of current-starved inverters (odd N, 5 or 7, giving the multiphase taps for
  D5), fine control from `vctrl`, coarse `VCO_TRIM[3:0]` as binary-weighted starve legs
  (OOK ring-tune candidate B + C). Target 200–400 MHz across trim at all corners, Kvco
  ≤ ~300 MHz/V per trim code, overlap ≥ 1.3× the coarse step. Output buffered to full swing
  for the ÷10 and the serializer clock. Start from `tx_ring.py` (std-cell two-row layout
  style) and `sim/ring/*`; follow `plan_ring_tune.md` phase 1 tests 1–3 and 6 (tuning
  curves, df/dVDD, transient-noise jitter, divider margin).
- **PFD**: std-cell tri-state PFD (2 × DFFR + AND2 + reset delay chain, ~150–300 ps reset
  pulse to kill the dead zone).
- **Charge pump**: current-steering, switched mirror legs for 10/20/40/80 µA, optional
  unity-gain buffer for charge sharing; up/down mismatch < 5 % over vctrl 0.4–1.4 V.
- **Loop filter** (passive 3rd order, `lpf_rc`/`passives.py`): with Icp 20 µA,
  Kvco ≈ 200 MHz/V, N = 10 and a 2 MHz loop bandwidth (Fref/12, consistent with the
  8–10 µs lock spec), first-cut **R ≈ 31 kΩ, C1 ≈ 10 pF, C2 ≈ 1 pF**. C1 as thin-oxide MOS
  cap (~7.9 fF/µm² → ~1.3k µm²; MIM would be ~5k µm²). Halving the bandwidth quadruples C1,
  so the bandwidth choice is an area decision.
- **Lock detect**: keep the existing digital 200 ppm counter (in the macro). `VCO_OK`/
  `CP_OK` from window comparators (`comp_ct` derivative) on vctrl.
- Bypass mux (`PLL_BYPASS`) in the analog-side std-cell area.

### 5.3 TX
Serializer output (240 Mbps, CMOS, retimed on the PLL clock in the analog-side std cells)
→ CMOS-to-CML pre-driver (1–2 tapered `amp_dp`-style stages) → CML output stage: NMOS pair,
50 Ω poly loads to VDPWR (back-termination), tail 4–8 mA (2-bit swing control) → `ua[0/1]`.
Verify with `pad_model` + 100 Ω differential far-end load + package/board trace: eye at
240 Mbps, swing 400–800 mVpp across corners, rise/fall, duty distortion, supply current.
EM: size the tail and output wiring with OOK's EM table (`docs/layout.md` "Current
limits").

### 5.4 RX
`ua[2/3]` → `pad_model` → on-chip 100 Ω diff termination (poly) with CM set from `bias_gen`
`vcm` (AC coupling as in `lna_chain`'s input) → **limiting amp**: 3–4 stages derived from
`amp_dp`/`amp_dpc` (capacitive degeneration for offset rejection; low corner well below
the Manchester spectrum, ~5–10 MHz), ≥ 400 MHz BW, gain to reach CMOS levels from ~25 mVpp
diff → CML-to-CMOS converter → samplers (D5). Loopback (`LPBK_EN`): a 2:1 diff-pair input
mux (TX pre-driver ↔ pad) in front of the LA instead of transmission gates on CML nodes.
Optional R-2R offset trim if MC shows LA offset matters.

### 5.5 CDR (per D5)
Phase-picker: N PLL phases → N std-cell samplers → digital early/late vote → phase-select
FSM with a programmable loop gain (replaces `CDR_GAIN`), `CDR_LOCK` from vote statistics.
Behavioral RTL gets rewritten to this structure first (UVM proves the algorithm with
jitter + ±200 ppm frequency offset), then the samplers are checked at transistor level for
setup/hold and metastability.

### 5.6 Debug and support
- `DBG_ANA` (`ua[4]`): `dbg_tg` analog mux (vctrl, CP out, bias ref, LA output CM, VDD/2),
  select from CSR. Thin oxide: pin must stay within 0–1.8 V (document it in `info.md`).
- `ua[5]`: vctrl force/sense through a `dbg_tg` (PLL open-loop mode for Kvco measurement).
- Decap (`decap_vdpwr`) around VCO, CP and the CML tail.

---

## 6. Verification plan

### 6.1 Per block (every block, OOK's "Done" definition)
1. Schematic sims at corners (D8) with `pad_model` where it touches a pin.
2. Layout: magic DRC 0, KLayout DRC 0 (TT deck), antenna 0, LVS "match uniquely" with **no
   property errors** (`analog/layout/check.sh <block>`).
3. PEX (`pex.sh`) and the same testbench on the extracted view (`--pex`), compared with
   schematic on what the block must do.
4. Monte Carlo where mismatch matters (CP up/down, LA offset, VCO phase spacing).
5. Row in `analog/views.json` + short results section in the block's doc.

### 6.2 Behavioral ⇄ circuit consistency (closes doc 02's open loop)
- **Port check**: `tools/check_pinout.py` extended to compare every behavioral module's port
  list with its xschem symbol and the tile LVS stub. Runs in CI.
- **Model calibration**: sims export tables (VCO f(vctrl, trim, corner), CP current vs code,
  LA delay/swing) to JSON. A generator writes them into the behavioral Verilog parameters,
  so the UVM regression runs on silicon-derived numbers (replaces the hand-picked 240 MHz /
  312.5 kHz-per-step in today's VCO model).

### 6.3 Mixed-signal (OOK `sim/mixed` approach)
Verilator-compiled RTL inside ngspice (`d_cosim`) next to transistor-level blocks:
- **PLL lock**: PFD/÷10 (digital or transistor) + CP + LF + VCO at transistor level, from
  reset to lock: lock time, vctrl settling, reference spur, lock detector behaviour, all
  `CP_CURRENT` and `VCO_TRIM` codes at corners.
- **TX → RX loopback**: serializer RTL → CML driver → pad models + channel → LA → samplers →
  phase-picker RTL: BER on PRBS7 with transient noise and ±200 ppm offset.
- **Power-up / reset**: POR + bias start-up + PLL from supply ramp (OOK `tb_powerup.py`).

### 6.4 Digital
- Existing UVM regression stays the functional golden reference (RTL).
- Gate-level sim of the hardened macro (UVM or cocotb with the `nl.v`), eqy equivalence
  RTL ↔ gates (OOK `formal/eqy`), STA sign-off at 9 corners with both clock domains.

### 6.5 Tile
- Tile DRC/antenna/LVS (`check_top.sh`), local TT precheck, then the GitHub `gds` action
  (TT precheck) on every push, `lvs.yaml` in CI.
- Extracted-tile sims (OOK `tb_tile.py` pattern): supply current, PLL lock on the extracted
  tile (C-only first, RC for the final), TX eye at the pad, and TX → PLL/RX supply coupling
  (OOK `sim/power` IR/EM/|Z| method).

---

## 7. Phases and gates

Each phase ends with a review gate. `main` keeps the current digital design until phase 5
passes the TT precheck on the analog tile.

| Phase | Work | Deliverable / gate |
|---|---|---|
| **0. Environment and flow port** (started) | Docker/X11 setup ✔ (`tools/osic`, `tools/osic-x`, `.designinit`, `xschemrc`, `.spiceinit`). Next: copy `xsch.py`, `lay.py`, `rows.py`, `passives.py`, `check.sh`, `pex.sh`, `pexfix.py`, `pexswap.py`, `kpcell_setup.sh`, `gds_links.py`; run `kpcell_setup.sh`. **Regression of the port**: regenerate OOK's `tx_ring`, `bias_gen`, `amp_dp_t` in our tree and XOR against OOK's committed GDS (must be 0), `check.sh` on each (DRC 0, LVS match). **Magic PEX check**: extract `tx_ring` with 8.3.706 and compare node-to-substrate C with OOK's committed `layout/pex/tx_ring.spice`; if it is missing, build magic 8.3.642 (`pod_setup.sh` recipe) into `build/`. | Gate 0: flow reproduces OOK bit-exactly; PEX trustworthy. |
| **1. Architecture freeze** | Decide D1–D8. Update `info.yaml` (analog, tiles, `analog_pins`), `docs/info.md` pinout, `src/project.v` LVS stub, CSR map for the new controls (CML swing, DBG mux select, phase-picker gain). Area budget from `sim/area_estimate.py` style. Floorplan v0 (block outlines) in `floorplan.json`. | Gate 1: frozen pin map, CSR map, block specs, floorplan v0. |
| **2. Block schematics + sims** | Order by risk: VCO (tuning range/jitter) → CP + LF + PFD → PLL lock (mixed) → RX LA + converter → TX CML → samplers/phase-picker → bias/debug/decap. Rewrite the behavioral RTL for D5 and calibrate models (6.2). | Gate 2: every block meets spec at corners in schematic; PLL locks in mixed sim; loopback BER clean on schematic. |
| **3. Digital macro** | Split `serdesphy_digital` out of the top; LibreLane config with die area from the floorplan, pin order facing the analog; STA both domains; gate-level regression; eqy. Remove behavioral analog files from the synthesized list. | Gate 3: macro DRC/LVS clean, STA met at ss, GL regression pass. |
| **4. Block layouts** | Generators per block, `check.sh` clean, PEX re-sims (6.1). Same order as phase 2. | Gate 4: all blocks DRC/LVS clean, PEX within margin. |
| **5. Tile integration** | `top.py`/`route.py` adapted; tile DRC/antenna/LVS; `export_tt.sh`; CI `gds` (custom_gds + precheck) and `lvs`. | Gate 5: TT precheck pass on CI. Merge to `main`. |
| **6. Sign-off** | Extracted-tile sims (6.5), full corner/MC campaign via `sim/rerun`, `verify_*.md` report, bring-up plan (`docs/bringup.md` like OOK's: stage by stage with expected values and the `uio` debug taps). | Gate 6: submission. |

---

## 8. Risks

| Risk | Mitigation |
|---|---|
| `ua[]` path bandwidth at 240 Mbps (pad + ESD + TT analog routing C) | First thing in phase 2: TX CML + `pad_model` + board model eye. If closed, drop to 120 Mbps or use the `uio` digital pads for a CMOS-level fallback mode. |
| Ring VCO range across PVT (OOK saw ×0.866 silicon vs extracted on their ring) | Coarse trim with ≥ 30 % overlap margin, auto-trim FSM in digital (sweep `VCO_TRIM` until vctrl is mid-range), `ua[5]` force mode for bring-up. |
| Loop-filter area | MOS caps, bandwidth choice in gate 1; consider a sampled-loop-filter or digital-trim-assisted PLL if area is short. |
| Two rings pulling each other | D5 (single ring). |
| Supply coupling TX CML / digital → VCO | Constant-current CML, separate VCO supply strap and decap, OOK's power-coupling sims. |
| Tool drift (OOK pinned 2026.05/2026.09; we're on 2026.11) | Phase 0 XOR and PEX check; pin `OSIC_TAG`; record versions in each `verify_*.md`. |
| 240 MHz digital at ss corner | Serializer/deserializer as short shift paths with retiming in analog-side std cells (D6). |

---

## 9. Immediate next steps

1. Phase 0 port of the generator kit and check scripts, with the OOK-XOR regression.
2. Decide D1–D8 (most can be confirmed or changed in one review).
3. VCO exploration (phase 2 first item) can start in parallel with phase 0 using
   schematic-only decks; it is the biggest feasibility risk.
