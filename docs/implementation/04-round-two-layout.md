# Round-Two Analog Layout Optimization Plan: Area Compaction, Differential/Complementary Routing Matching & Kit Upgrades

**Target:** `tt-serdesphy` (Tiny Tapeout sky130A 4×2 analog tile, `682.64 × 225.76 µm`, 1.8 V thin-oxide)  
**Starting Baseline:** Post-Round-1 (`main` after `0b2cea9` + Loop E `pll` + Loop F `tile`)  
**Audience:** Future analog layout agent / engineer executing Round-2 optimization loops

---

## 1. Executive Summary & Round-1 State

Round 1 focused on coarse-to-medium area compaction, folding unfolded multi-finger devices, tightening LibreLane std-cell macros, removing gross aggressor-to-victim coupling, and opening a large contiguous east-side tile region for a future RISC-V core + SRAM — all with **zero PEX spec degradation** and **100% extracted specs met** across every block.

### 1.1 Round-1 Ledger (Baseline `eec5be2` → End of Round 1)

| Block | Baseline BBox (µm) | Round-1 BBox (µm) | Area Δ | Util (%) | HPWL Δ | Headline / Key PEX Result |
|---|---:|---:|---:|---:|---:|---|
| `pll_pfd` | `32.0 × 30.0` (960) | **`16.0 × 14.0`** (224) | **−76.7%** | 10.2 | — | Reset pulse max `757 → 748.3 ps` (≤ 800 ps) |
| `rx_samplers` | `50.0 × 46.0` (2,300) | **`24.0 × 28.0`** (672) | **−70.8%** | 15.6 | — | Grid error `0.00997 UI` (≤ 0.05 UI, 80.1% margin) |
| `pll_div` | `36.0 × 30.0` (1,080) | **`24.0 × 17.0`** (408) | **−62.2%** | 9.9 | — | `f_max = 800 MHz` at ss (≥ 300 MHz), duty `50.01%` |
| `rx_la` | `137.0 × 82.0` (11,234) | **`78.4 × 62.4`** (4,889) | **−56.5%** | 29.0 | **−51%** | 18/18 PASS; worst margin `9.7 → 10.8%` (green), `f_H 345.7 MHz` |
| `tx_cml` | `112.4 × 66.7` (7,500) | **`75.5 × 54.4`** (4,110) | **−45.2%** | 23.6 | **−34%** | 17/17 PASS; eye `322 → 365.5 mV`, dip `5.7 → 3.63%`, `db–iref 4.36 → 0.53 fF` |
| `pll_vco` | `146.5 × 46.2` (6,768) | **`109.2 × 34.2`** (3,738) | **−44.8%** | 8.6 | **−16%** | 17/17 PASS; phase error `0.0215 → 0.0143 UI`, 7/7 PVT+iref corners |
| `pll` (asm) | `248.2 × 100.3` (24,894) | **`145.3 × 127.3`** (18,505) | **−25.7%** | 21.8 | −8% | `vctrl C 143 → 128 fF`, antenna `0.59 → 0.35`, `pll_div` 34 µm from `pll_lf` |
| `dbg_mux` | `46.4 × 19.1` (886) | **`43.8 × 19.1`** (838) | **−5.4%** | 4.6 | — | ALL PASS, 38.9% margin |
| `serdes_bias` | `84.2 × 72.3` (6,082) | `84.2 × 72.3` (6,082) | 0% | 43.4 | **−52%** | Grad mismatch `0.742 → 0.050%` (−93%), centroid `51.4 → 5.0 µm` |
| `bias_gen` | `80.2 × 49.1` (3,936) | `80.2 × 49.1` (3,936) | 0% | 64.0 | — | ABBA mirror `0.021%` grad mismatch, `2.14 µm` centroid |
| `pll_cp` | `119.2 × 42.1` (5,016) | `119.2 × 42.1` (5,016) | 0% | 24.5 | — | Untouched in Round 1 per scope |
| `pll_lf` | `86.8 × 41.8` (3,626) | `86.8 × 41.8` (3,626) | 0% | 66.6 | — | Untouched in Round 1 per scope |
| `dbg_tg` | `5.7 × 16.3` (93) | `5.7 × 16.3` (93) | 0% | 6.1 | — | Minimal single TG |
| `serdesphy_digital` | `320 × 202` (64,640) | **`220 × 202`** (44,440) | **−31.3%** | 69.9 | — | 32/32 RTL UVM + 9/9 gate-level UVM PASS |
| **`tile` free east** | `~95 × 224` (~21.3k) | **`~207 × 224`** (~46.3k) | **+117% free** | — | **−39%** | 54/54 routed, DRC/antenna 0, LVS PASS, precheck PASS |

### 1.2 What Round 2 Must Solve

Round 1 cleared **every** red `clock-to-high-Z coupling` cell and **every** `EM > 1.0` cell, and doubled contiguous east free space. The remaining red/amber cells on `docs/modules/layout/scorecard.png` fall into **four distinct engineering themes**:

1. **Differential & Complementary Signal Matching (`worst differential ΔC` & wirelength skew `ΔL`):**
   - **Every differential block is still RED on `worst differential ΔC`:** `pll_cp` (`197%`), `pll` (`76.8%`), `rx_la` (`42.8%`), `pll_pfd` (`42.0%`), `tx_cml` (`23.6%`).
   - At the **tile level**, `tile_nets.py` routes differential pairs (`txp/txn`, `rxp/rxn`, `tx_d/tx_db`) and the 5-phase clock bus (`ph0..4`) as **independent single-ended A* nets**, producing `ΔL = 17 µm` on `txp/txn`, `11 µm` on `rxp/rxn`, `22 µm` (275%!) on `tx_d/tx_db`, and `93 µm` spread (`120..213 µm`) on `ph0..4`!
2. **Second-Order Area Compaction (Passive-Limited & Multi-Row Blocks):**
   - `serdes_bias` / `bias_gen` (`6,082 µm²`) is now the **largest standalone analog block** after `pll`! Its footprint is dominated by 5 single-layer `capm` (met3–met4) MIM caps. Switching to **stacked `capm + cap2m` (met3–met4 + met4–met5, ~4 fF/µm²)** — or re-tiling `bias_gen` + `rx_la` + `tx_cml` MIMs — unlocks another **25–40% analog area reduction**.
   - `pll_vco` (`109.2 × 34.2 µm`, 8.6% util), `rx_la` (`78.4 × 62.4 µm`), `tx_cml` (`75.5 × 54.4 µm`), and `dbg_mux` (`43.8 × 19.1 µm`, 4.6% util) still have measurable whitespace and aspect-ratio slack.
3. **Device Matching & Gradient Sensitivity (`worst centroid offset` / `gradient-induced mismatch`):**
   - `pll_vco` (`28.73 µm` / `0.561%` on `ring heads Mh0..4`), `pll_cp` (`27.53 µm` / `0.275%`), `rx_la` (`18.58 µm` / `0.349%` on `tail mirror`), `tx_cml` (`18.00 µm` / `0.180%` on `loads outn/outp`).
4. **Power Integrity & Tile Isolation:**
   - `tx_cml` VSS IR drop is `19.57 mV` (amber, > 10 mV limit) and `J / J_max = 0.79` (amber, > 0.70 target on `VDD m2 3.00 µm`).
   - `tile` `min victim–aggressor distance` dropped to `4.6 µm` (red) solely from `pll_lf – pll_vco` (`ROWGAP = 4.6 µm` inside `pll.py`).

---

## 2. Differential & Complementary Signal Matching Plan

### 2.1 Complete Audit of Every Differential / Complementary Pair

| Scope | Net Pair / Bus | Current Measured Imbalance | Root Cause | Target |
|---|---|---:|---|---|
| **Tile** | `txp` / `txn` (`ua[0]`/`ua[1]`) | `185` vs `202 µm` (**ΔL = 17 µm**, 9.2%) | Routed independently in `tile_nets.py`; `txp` takes inner bend under macro, `txn` takes outer bend | **ΔL ≤ 2 µm** (≤ 1%), matched via count & layer sequence |
| **Tile** | `rxp` / `rxn` (`ua[2]`/`ua[3]`) | `298` vs `287 µm` (**ΔL = 11 µm**, 3.8%) | Routed independently; `Cip` sits east of `Cin` in `rx_la` while `ua[2]` is west of `ua[3]` | **ΔL ≤ 2 µm** (≤ 1%), swap `Cin`/`Cip` pin order or trombone match |
| **Tile** | `tx_d` / `tx_db` (`macro → xtx`) | `8` vs `30 µm` (**ΔL = 22 µm**, 275%!) | `tx_d` is 2 µm above `tx_db` on macro east edge, while `tx_cml` west channel tracks land at different y; `tx_db` detours around `tx_en` | **ΔL ≤ 2 µm**, matched layer/via count (eliminates DCD at 240 Mbps!) |
| **Tile** | `ph0..ph4` (`xpll → xsmp`) | `213, 151, 120, 128, 155 µm` (**spread 93 µm**!) | `ph0` fans out to `macro.clk_240m`/`clk_240m_rx` + `xsmp.ph0`; `ph1..4` take different bends from folded VCO stage order `(0,4,1,3,2)` | Match `ph1..4` to within **≤ 10 µm** (`< 1 ps` RC skew) and balance `ph0` branch into `xsmp` |
| **`tx_cml`** | `d` / `db` | **ΔC = −3.65 fF (23.6%)** (`12.3` vs `13.2 fF` port + internal) | `rows.py` packs `xa0`/`xb0` and `xa1`/`xb1` sequentially on one horizontal channel; `db` track runs further to `xa1` than `d` to `xa0` | **ΔC ≤ 5%** (`≤ 0.6 fF`): interleave/mirror `xa0/xa1` & `xb0/xb1` or match channel track lengths |
| **`tx_cml`** | `gp` / `gn` | ~5–10% | `gp` goes to `XM1` (west), `gn` goes to `XM2` (east, +11 µm further!) | **ΔC ≤ 5%**, **ΔL ≤ 2 µm**: route `gp`/`gn` as a `follow` pair with a small meander on `gp` |
| **`tx_cml`** | `outp` / `outn` | `49.1` vs `45.8 fF` (**ΔC = 7.2%**) | `Co0` (outn top) sits west of `Co1` (outp top); `outp` branch to `Co0` bottom plate is longer than `outn` branch to `Co1` | **ΔC ≤ 3%**: interdigitate `Rload` (`n,p,n,p,...`) and mirror `Co0/Co1` connections symmetrically about the pair axis |
| **`rx_la`** | `o1p` / `o1n` | **ΔC = −4.85 fF (42.8%!)** | Single-ended `rows.py` channel packing places `o1p` and `o1n` on different track heights with asymmetric vertical stubs to `XM1a/b`, `XMfa/b`, `XM2a/b`, and `XR1p/n` | **ΔC ≤ 5%**: pair `o1p/o1n` on adjacent symmetric tracks, center `XR1n/XR1p` over `XM1a/XM1b` + `XMfa/XMfb`, match `o1p/o1n` via counts |
| **`rx_la`** | `o2p` / `o2n`, `o3p` / `o3n` | ~15–25% | Same `rows.py` channel-track asymmetry + `XRfp`/`XRfn` stacked vertically in east column (`XRfp` closer to `o3p` than `XRfn` to `o3n`) | **ΔC ≤ 5%**: match `o2p/o2n` and `o3p/o3n` stub/route lengths; route `o3p`/`o3n` to `XRfp`/`XRfn` as a `follow` pair |
| **`rx_la`** | `g1p` / `g1n`, `inp` / `inn` | `28.9` vs `29.5 fF` (2.1% port; internal `g1p/g1n` larger) | `Cip` sits east of `Cin` while `XM1a/b` sit west of `Cip` | **ΔC ≤ 3%**: center `Cin`/`Cip` symmetrically over `XM1a`/`XM1b` (`g1p`/`g1n` vertical drops equal length) |
| **`rx_la`** | `lfp` / `lfn` | ~8–12% | `XMcfp` west of `XMcfn`, `XRfp` above `XRfn` | Route `lfp`/`lfn` with matched length (less critical for BW, matters for offset-loop CMRR) |
| **`pll_vco`** | `n0..n4` (5-stage ring) | **C spread = 18.4%** (`20.7 .. 24.9 fF`) | Folded order `(0, 4, 1, 3, 2)` makes `n0`/`n3` 1-slot hops and `n1`/`n2`/`n4` 2-slot hops | **Target spread ≤ 5–8%**: add controlled length-matched serpentine on `n0` & `n3` (verify `I_dd ≤ 300 µA` — current `I_dd` is `286.6 µA`, so budget is `+13 µA` max!) OR test 2-row circular ring `(0,1,2)` top / `(4,3)` bottom where ALL 5 hops are equal length! |
| **`pll_vco`** | `ph0..ph4` (tap outputs) | **C spread = 45.3%** (`4.6 .. 7.4 fF`) | `xp0..4` output tracks & stage pin positions differ | Match `xt<j> → xp<j> → ph<j>` identical per stage (same template cell!) |
| **`pll_pfd`** | `up`/`dn` & `upb`/`dnb` | **ΔC = 42%** (internal macro) | LibreLane auto-placement is unconstrained | **Option A:** Hand-placed symmetric `rows.py` PFD (~`16 × 14 µm`, **0% ΔC** by mirror symmetry!). **Option B:** Keep LibreLane macro and match at `pll` assembly level (see `pll` below) |
| **`pll_cp` / `pll`** | `up`/`dn` & `upb`/`dnb` | **`pll_cp` 197%**, **`pll` 76.8%** (`-5.47 fF`) | `pll_cp` has `up/upb` switches near west edge and `dn/dnb` switches further east (remember `pll_cp` was frozen in Round 1) | If `pll_cp` is unlocked in Round 2: mirror-symmetric up/down switch placement about horizontal axis cuts `up/dn` ΔC from `197% → < 5%` and slashes static phase offset (SPO `32 → < 15 ps`). Even if `pll_cp` stays frozen, `pll.py` can match `up/dn` & `upb/dnb` externally via `follow` + length matching |

---

### 2.2 Required Layout Kit Upgrades (Build These FIRST in Round 2!)

Do **not** hand-hack wire lengths block by block. Upgrade the shared kit so every block and the tile get DRC-clean differential matching automatically:

1. **Expose `follow` and add `match_length` / `diff_pair` to `analog/layout/gen/route.py` and `compose.py`:**
   - `route.py` **already implements `follow`** (prefers grid cells adjacent to a reference net), but `Compose.route(...)` in `compose.py` does not expose `follow` and `tile_nets.py` never passes `follow`!
   - **Add `follow={net: ref_net}` parameter** to `Compose.route(...)` and `tile_nets.py` (`txn` follows `txp`, `rxn` follows `rxp`, `tx_db` follows `tx_d`, `gn` follows `gp`, `o1n` follows `o1p`, `o2n` follows `o2p`, `o3n` follows `o3p`, `dn` follows `up`, `dnb` follows `upb`).
   - **Add `Router.match_length(net_a, net_b, tol=1.0, layer='m3')` (post-route trombone / serpentine matcher):**
     - After routing both nets of a pair (with `net_b` following `net_a`), measure their exact routed path lengths `L_a`, `L_b` and via counts `V_a`, `V_b` (from `self.report[net]`).
     - If `|L_a - L_b| > tol`, locate a clear straight segment of the shorter net (checking `self.S` obstacle regions with full `SPACE`/`WIDE_SP` bloat) and replace a straight span with a DRC-clean U-shaped trombone detour of length `|L_a - L_b| / 2` per leg (snapped to the `0.2 µm` grid!).
     - Also support **bus length matching** (`match_bus(['ph1', 'ph2', 'ph3', 'ph4'], tol=4.0)`) for the 5-phase VCO-to-sampler clock bus and the VCO ring nodes `n0..n4`.
2. **Add symmetric track pairing to `analog/layout/gen/rows.py`:**
   - Today `rows.py` assigns channel tracks using greedy left-edge packing in arbitrary net order, which is why differential pairs (`o1p/o1n`, `o2p/o2n`, `o3p/o3n`, `d/db`) land on different tracks with wildly different stub lengths and neighbor coupling.
   - Add an optional `pairs=[('o1p', 'o1n'), ...]` argument to `rows.build(...)` that:
     - Assigns paired nets to **adjacent channel tracks** (`y_p`, `y_n` separated by 1 track pitch, or symmetric around the channel centerline).
     - Extends both tracks to the **same `[x_min, x_max]` span** so both sides have identical horizontal wirelength and identical crossing count (trading ~1–2 fF of extra C on the shorter side for **< 5% ΔC**!).
3. **Add `lay.cc_array(...)` (generalized common-centroid generator) in `analog/layout/gen/lay.py`:**
   - Support 1-D ABBA / interleaved unit-cell arrays with automatic end dummies (tied off to VDD/VSS) and identical source/drain orientation.
   - Use it for:
     - `tx_cml` loads (`XRn0..5` / `XRp0..5` interleaved `n,p,p,n,n,p,p,n,n,p,p,n` → centroid offset **`18.0 µm → 0.0 µm`**!).
     - `tx_cml` tail mirrors (`Mt0 : Mtb : Mt1 = 1:3:2` → interleaved `b,1,b,0,b,1` → centroid offset **`→ < 2 µm`**!).
     - `rx_la` tail mirrors (`Mr : Mt1..3 : Mta : Mtc`) and differential pairs (`XM1a/b`, `XM2a/b`, `XM3a/b`).
     - `pll_vco` trim DAC (`Mr : Mb : Mt0..3`).
4. **Add `cap2m` (stacked MIM: `capm` met3–met4 + `cap2m` met4–met5) helper in `analog/layout/gen/passives.py` & `compose.py`:**
   - First verify sky130A PDK rules & magic/netgen extraction for `sky130_fd_pr__cap_mim_m3_2` (stacked `capm` + `cap2m` gives **~4.0 fF/µm²**, **2× capacitance per unit area**!) inside the container (`$PDK_ROOT/sky130A/libs.tech/{magic,klayout,ngspice}`).
   - Note: check TT top-level met5 power grid keepouts before using met5 (`cap2m`) inside blocks — TT's met5 stripes only run at the tile edges (`x = 220..225` and `x = 676..680`), so the analog interior (`x = 226..675`) has **met5 completely free**!
   - **Important:** Check whether schematic (`xschem`) netlists must also instantiate `cap_mim_m3_2` (or parallel `cap_mim_m3_1` + `cap_mim_m3_2`) for LVS to match! If `cap_mim_m3_1` and `cap_mim_m3_2` are distinct SPICE subckts in sky130A, either update the xschem generator (`analog/xschem/gen/`) or prove LVS equivalence before adopting `cap2m`.
5. **Add `ΔL` (routed wirelength difference) to `analog/layout/viz/pexmap.py` and `scorecard.py`:**
   - Today `scorecard.png` reports `worst differential ΔC (%)` from the extracted netlist, but does not report **routed wirelength ΔL (µm and %)** per differential pair (especially at the tile level, where there is no full-tile PEX netlist!).
   - Add a `match_dl` metric and bar chart for `tile` (`txp/txn`, `rxp/rxn`, `tx_d/tx_db`, `ph0..4` spread) and every block with differential pairs.

---

## 3. Block-by-Block Round-2 Compaction & Optimization Plan

### 3.1 `serdes_bias` + `bias_gen` (`84.2 × 72.3 µm`, `6,082 µm²`) — Highest Standalone Area Win!
- **Current state:** Largest non-PLL analog block (`6,082 µm²`). `bias_gen` (`80.2 × 49.1 µm`, `64.0%` util) dominates width and height solely due to **5 large `capm` MIM capacitors** (`3` across the top `y = -35..-13`, `2` across the bottom `y = -59..-37`). Above it, `serdes_bias` rows only use `x = 0..28 µm` — the entire top-right (`x = 28..80 µm, y = -10..+12`, **~1,140 µm²**) is empty except 5 horizontal output wires!
- **Round-2 Opportunities:**
  1. **Stacked `capm + cap2m` MIMs in `bias_gen` (if LVS + TT met5 rules permit):** Cuts MIM area by **~50%**, shrinking `bias_gen` from `80.2 × 49.1` (`3,936 µm²`) → **`~56 × 42 µm` (`~2,350 µm²`, −40%)** and `serdes_bias` from `84.2 × 72.3` (`6,082 µm²`) → **`~58 × 64 µm` (`~3,710 µm²`, −39%!!)** — saving **~26 µm of tile width** (since `serdes_bias` sets the rightmost analog edge on the tile at `x = 468.2 µm`!).
  2. **Without `cap2m` (zero schematic change):** Re-tile `serdes_bias`'s output cluster (`28 × 22 µm`) into the empty space or rotate/repack `bias_gen`'s 5 MIMs into a narrower taller aspect (`~64 × 62 µm` instead of `80 × 49`), pulling the tile's rightmost analog edge west by `~16 µm`!
- **Guardrail:** Must preserve `bias_gen` ABBA matching (`0.021%` grad mismatch) and `serdes_bias` CC output mirror (`0.050%` grad mismatch) and `bias` PEX (`1.6%` PVT min-current margin is circuit-limited, must not regress).

### 3.2 `rx_la` (`78.4 × 62.4 µm`, `4,889 µm²`, 29.0% util) — Differential ΔC & Bandwidth Recovery
- **Current state:** Round 1 cut area by −56.5% vs baseline and raised worst spec margin `9.7 → 10.8%` (green), but left:
  - `o1p / o1n` ΔC = **42.8%** (`−4.85 fF`, red)
  - `tail mirror` centroid offset = `18.58 µm` / grad mismatch `0.349%` (red)
  - `f_H min` = `345.7 MHz` (vs `392 MHz` before tail folding; spec ≥ 300 MHz)
  - Empty `~16 × 18 µm` pocket at bottom-east above `XMcv` (`x = 64..80, y = 14..33`).
- **Round-2 Opportunities:**
  1. **Symmetric differential routing (`rows.py` `pairs` + `compose.py` `follow` + `match_length`)** on `(o1p, o1n)`, `(o2p, o2n)`, `(o3p, o3n)`, `(g1p, g1n)`, `(lfp, lfn)`: target `worst differential ΔC`: **`42.8% → < 5%`**.
  2. **Recover `f_H` toward `380–400 MHz`:** Investigate `XMt1/2/3` folding (`nfmax=4` vs `nfmax=8` — narrow-width effect reduced `I_tail` from `0.98 → 0.94 mA`), and place `XR1n/p`, `XR2n/p`, `XR3n/p` centered directly over their exact stage diff-pair drains with zero horizontal detour.
  3. **Area compaction (with `cap2m` on `Cin`/`Cip`):** `Cin`/`Cip` (`22.6 × 22.6 µm` each) currently stick `8.5 µm` above `XMcfp`/`XMcfn` (`y = 54..64.4`). Stacked `cap2m` shrinks each MIM to `16 × 16 µm`, sitting **100% inside** `XMcfp`/`XMcfn` (`y = 42..54`), cutting `rx_la` height from `62.4 → ~53 µm` (**−15% MORE area**, `~4,150 µm²`!).
  4. **Swap `Cin`/`Cip` (`inn`/`inp`) horizontal order** if `rxp`/`rxn` tile routing crosses them (check `tile` `rxp/rxn` crossing!).

### 3.3 `tx_cml` (`75.5 × 54.4 µm`, `4,110 µm²`, 23.6% util) — Matching, IR Drop & Compactness
- **Current state:** Round 1 cut area by −45.2% vs baseline, slashed `db–iref` coupling `4.36 → 0.533 fF` (green), cut VDD IR drop `12.93 → 5.68 mV` (green), and boosted eye height `322 → 365.5 mV`. Remaining amber/red items:
  - `d / db` ΔC = **23.6%** (`−3.65 fF`, red)
  - `loads outn / outp` centroid offset = **`18.0 µm`** / grad mismatch `0.180%` (red — 6 `XRn` sit west, 6 `XRp` sit east!)
  - `worst IR drop VSS` = **`19.57 mV`** (amber, at `(14, 7) µm` — the `tx_cml_rows` VSS rail feeds 8 mA tail mirrors via a single narrow hop!)
  - `worst J / J_max` = **`0.79`** (amber, `VDD: 6.62 mA, m2 3.00 µm` — just above the `0.70` green threshold)
  - Empty `~32 × 10 µm` band between `tx_cml_rows` (`y = 2..30`) and `Co0`/`Co1` (`y = 40..56`).
- **Round-2 Opportunities:**
  1. **Interdigitated `Rload` (`n, p, p, n, n, p, p, n, n, p, p, n`):** Cuts load centroid offset from **`18.0 µm → 0.0 µm`** and gradient mismatch **`0.180% → 0.000%`** (red → green!) AND naturally balances `outp`/`outn` routing capacitance!
  2. **Symmetric `d/db` & `gp/gn` paired routing (`rows.py` `pairs` + `follow` + `match_length`):** Cuts `d/db` ΔC from **`23.6% → < 5%`** and balances `gp/gn` to `XM1`/`XM2` (further reducing TX duty-cycle distortion!).
  3. **Fix VSS IR drop (`19.57 → < 8 mV`) and EM (`0.79 → < 0.60`):**
     - Place `tx_cml`'s `VSS` tile pin directly on the **power column's `Mtb` VSS rail** (instead of `rows` VSS rail at the far west!), or run a `3.0 µm` met3+met4 dual-layer VSS strap directly from `Mtb/Mt0/Mt1` to the pin.
     - Widen the `VDD` load bar / met2→met3 via array from `3.0 → 4.0 µm` (or add parallel met3+met4 strap) to drop `J / J_max` from `0.79 → ~0.55` (green!).
  4. **Area compaction:** Tightening vertical `GAP = 3.5 → 2.8 µm` in the power column + dropping `Co0/Co1` down to `y = 33..49` saves `~5 µm` height (`75.5 × 49 µm = 3,700 µm²`, **−10% more area**). With stacked `cap2m` (`11.2 × 11.2 µm` per MIM), `Co0`+`Co1` shrink to `26 µm` wide, allowing `tx_cml` to drop to `~68 × 49 µm` (`3,330 µm²`, −19% more!).

### 3.4 `pll_vco` (`109.2 × 34.2 µm`, `3,738 µm²`, 8.6% util) — Ring Symmetry & Compactness
- **Current state:** Round 1 cut area by −44.8% vs baseline and improved phase position error `0.0215 → 0.0143 UI`, with 7/7 PVT+iref corners lockable. Remaining issues:
  - `C spread n0..n4` = **`18.4%`** (`20.7 .. 24.9 fF`, red)
  - `C spread ph0..ph4` = **`45.3%`** (`4.6 .. 7.4 fF`, red)
  - `ring heads Mh0..4` centroid offset = **`28.73 µm`** / grad mismatch `0.561%` (red — inherent to 5 linear stages spanning `65 µm`)
  - `Rdeg` (`x = 27..31.5`) sticks `3.5 µm` above the stages (`y = 33..36.2`), adding `3.5 × 109 = 380 µm²` of empty bounding-box strip across the entire top!
  - `I_dd = 286.6 µA` (4.5% margin to `300 µA` spec — **tightest PEX margin**!).
- **Round-2 Opportunities:**
  1. **Fold `Rdeg` into 6 shorter segments (`seg=7.5` instead of `9.0`)** in `pll_vco.py`: `Rdeg` height drops from `13.0 → ~9.5 µm`, fitting **100% below `y = 33.0 µm`**! Instantly shaves `3.5 µm` of height (`109.2 × 30.8 µm = 3,363 µm²`, **−10% area** with ZERO electrical change!).
  2. **2-Row Circular Ring Topology (Worth Prototyping!):**
     - Place stages `(0, 1, 2)` on top row and `(4, 3)` + `Rdeg` on bottom row (or stages east in a `2 × 3` grid next to `bias`):
     - **Every single ring node `n0..n4` becomes a 1-slot hop** (no 2-slot hops!), slashing `C spread n0..n4` from **`18.4% → < 5%`**, cutting `ring heads` centroid span in HALF (`28.7 → ~14 µm`), AND **lowering average ring-node C** (which *reduces* `I_dd` at 240 MHz, increasing the tight `4.5%` `I_dd` spec margin!!).
     - Test carefully with `tools/regress --pex pll_vco`: ensure `isum`/`vbn` stay away from ring nodes (`RING_AVOID = 2.0 µm`) and `ph0..ph4` tap buffers have identical output loads.
  3. **Match `ph0..ph4` tap loading:** Standardize the `ph<j>` pin landing inside `pll_vco_st<j>` so all 5 stages have identical `xt → xp → ph` capacitance (`45.3% → < 5%`).

### 3.5 `pll_pfd` (`16.0 × 14.0 µm`), `pll_div` (`24.0 × 17.0 µm`), `rx_samplers` (`24.0 × 28.0 µm`)
- **Area:** Already at **−77%, −62%, −71%** vs baseline — essentially at the LibreLane floor for sky130 `unithd` rows + PDN stripes. Do **not** chase another 20 µm² here.
- **Matching (High Value for `pll_pfd`):**
  - `pll_pfd` has `42%` internal `up/dn` ΔC because LibreLane places the 2 DFFs + AND/NOR reset tree asymmetrically.
  - **Proposal:** Replace `pll_pfd` LibreLane macro with a **mirror-symmetric custom `rows.py` generator** (`analog/layout/gen/pll_pfd.py`, ~`16 × 14 µm`) where the `ref → up/upb` path is the exact mirror image of `fb → dn/dnb` about the horizontal axis, with the reset NAND/delay centered on the axis. That drops `pll_pfd` internal ΔC from **`42% → < 2%`** and improves reset-pulse symmetry!

### 3.6 `pll_cp` (`119.2 × 42.1 µm`) & `pll_lf` (`86.8 × 41.8 µm`) — Currently Frozen
- **Note:** Both were explicitly kept untouched in Round 1 per user instruction. **Ask the user before unlocking either in Round 2.**
- If unlocked in Round 2:
  - **`pll_cp`:** Biggest matching win on the entire chip (`upb/dnb ΔC = 197%`, `dnb – vdum = 1.82 fF`, `up/down switches` centroid offset `27.5 µm`). Folding `pll_cp` with `compact=True` + mirror-symmetric up/down switch placement + common-centroid up/down mirrors can cut `pll_cp` width from `119 → ~75 µm` (−37% area!), cut `up/dn` ΔC `197% → < 5%`, and drop `pll` assembly width from `145 → ~105 µm`!
  - **`pll_lf`:** Already `66.6%` utilized (MOS-cap C1 + MIM C2 + poly R1). Only `cap2m` on C2 (if applicable) would save minor area; leave untouched unless needed.

### 3.7 `dbg_mux` (`43.8 × 19.1 µm`, 4.6% util) & `dbg_tg` (`5.7 × 16.3 µm`)
- `dbg_mux` is 5 transmission gates + 5 inverters in a single wide row (`43.8 × 19.1 µm`). Folding into a 2-row stack (`~24 × 24 µm` = `576 µm²`, −31% area) makes it pack neatly under `serdes_bias` beside `rx_samplers`. Low priority unless tile packing needs the width.

### 3.8 `pll` Assembly (`145.3 × 127.3 µm`, `18,505 µm²`)
- **Current issue flagged on `scorecard.png`:** Tightening `ROWGAP = 6.0 → 4.6 µm` dropped `tile` `min victim–aggressor distance` from `6.0 µm` (amber) to **`4.6 µm` (red)** at `pll_lf – pll_vco`!
- **Round-2 Fix:**
  1. Restore `ROWGAP_LF_VCO >= 10.0 µm` (or insert a grounded p-tap guard stripe between `pll_lf` and `pll_vco` — note `viz/isolation.py` counts tap rows between blocks AND distance!) so `pll_lf – pll_vco` is **`>= 10 µm`** (green!) while keeping `pll_vco`'s shorter height (`30.8 µm` after folding `Rdeg`) so total `pll` height stays `<= 129 µm`!
  2. Use `Compose.route(..., follow=..., match_length=...)` on `up`/`dn` and `upb`/`dnb` between `pll_pfd` and `pll_cp` to drive `pll` assembly `worst differential ΔC` from **`76.8% → < 10%`** (or `< 5%` if `pll_cp` is also symmetrized).
  3. Keep `lf_zone` clock keepout (`50.0` cost over `pll_lf` for `ph0`, `fb`, `rst_n`).

### 3.9 `tile` Floorplan & Routing (`682.64 × 225.76 µm`)
- **Current state:** Rightmost analog edge = `468.2 µm` → **`~207 × 224 µm` (`~46.3k µm²`)** contiguous east free region; tile HPWL = `7,476 µm` (−39% vs baseline); inter-block victim–aggressor distances are all `>= 12 µm` (`rx_la–tx_cml = 20 µm`, `serdes_bias–rx_samplers = 12 µm`, `serdes_bias–pll = 12.7 µm`), with only internal `pll_lf–pll_vco = 4.6 µm` below 10 µm.
- **Round-2 Tile Goals:**
  1. **Differential & clock-bus routing in `tile_nets.py`:**
     - Route `txn` with `follow='txp'` + `match_length('txp', 'txn', tol=2.0)` → `185 vs 202 µm` → **`~190 vs 190 µm` (`ΔL ≤ 2 µm`)**.
     - Route `rxn` with `follow='rxp'` + `match_length('rxp', 'rxn', tol=2.0)` → `298 vs 287 µm` → **`~290 vs 290 µm` (`ΔL ≤ 2 µm`)**.
     - Route `tx_db` with `follow='tx_d'` + `match_length('tx_d', 'tx_db', tol=2.0)` → `8 vs 30 µm` → **`~14 vs 14 µm` (`ΔL ≤ 2 µm`)**!
     - Length-match `ph1..ph4` (`120..155 µm` → `~155 ± 5 µm`) and shield/keep `ph0..4` away from `vctrl` and `iref_*`.
  2. **Push contiguous east free space to `~230–250 × 224 µm` (`~52–56k µm²`):**
     - With `serdes_bias` narrowed by ~20–26 µm (Section 3.1) and `pll` narrowed by ~15–35 µm (if `pll_cp` unlocked or `pll` repacked), the rightmost analog edge moves from `468.2 µm` → **`~430–445 µm`**, freeing **`~52–56k µm²`** contiguous east space while keeping **`min victim–aggressor distance >= 10 µm` (GREEN!)** everywhere!
  3. **Verify `serdesphy_digital` compatibility:** Note another session may shrink `serdesphy_digital` further (`run_dig1`). Check `macros/serdesphy_digital/` bbox and east-pin Y coordinates before finalizing `floorplan.json`.

---

## 4. Recommended Round-2 Execution Order

Execute in this exact sequence so kit improvements pay dividends across every block, and every loop is independently verified, committed, and pushed:

1. **Loop 2.0 — Kit & Viz Upgrades (no GDS changes yet):**
   - Expose `follow` + add `match_length` / `match_bus` in `route.py` & `compose.py`.
   - Add `pairs` symmetric track assignment in `rows.py`.
   - Add `lay.cc_array` in `lay.py`.
   - Add differential wirelength `ΔL` metrics/plot to `viz/pexmap.py` & `scorecard.py` + unit tests in `analog/layout/viz/tests/` (`tools/osic python3 -m pytest analog/layout/viz/tests`).
   - Verify sky130A `cap_mim_m3_2` (`cap2m`) DRC/LVS/PEX rules in container (decision gate before Loop 2.4).
2. **Loop 2.1 — `tx_cml` (highest bang-for-buck: matching + IR/EM + ΔC + area):**
   - Interdigitated `Rload` (`18 µm → 0 µm` centroid), `d/db` & `gp/gn` paired/length-matched routing (`ΔC 23.6% → < 5%`), `VSS` strap/pin fix (`19.57 → < 8 mV`), `VDD` bar widen (`J/J_max 0.79 → < 0.65`), optional vertical compaction.
   - Gate: `tools/layout tx_cml`, `pex.sh tx_cml`, `tools/regress --pex tx_cml` (17/17 PASS, no degradation), `tools/layout_report tx_cml`, visual inspect, commit.
3. **Loop 2.2 — `rx_la` (differential ΔC `42.8% → < 5%` + `f_H` recovery + optional `cap2m`):**
   - Symmetric `rows.py` `pairs` on `o1/o2/o3/g1`, `follow` + `match_length` on `o3p/o3n` & `lfp/lfn`, test `XMt1..3` folding vs `f_H`, optional `cap2m` on `Cin/Cip`.
   - Gate: `tools/layout rx_la`, `pex.sh rx_la`, `tools/regress --pex rx_la` (18/18 PASS, `f_H >= 360 MHz`, margin `>= 10%`), `tools/layout_report rx_la`, visual inspect, commit.
4. **Loop 2.3 — `pll_vco` (`Rdeg` height fold + ring-node C spread `18.4% → < 8%` + `ph0..4` match):**
   - Fold `Rdeg` (`seg=7.5`) to shave `3.5 µm` height immediately; prototype 2-row circular ring or balanced serpentine on `n0`/`n3` (watch `I_dd ≤ 300 µA`!).
   - Gate: `tools/layout pll_vco`, `pex.sh pll_vco`, `tools/regress --pex pll_vco` (17/17 PASS, 7/7 corners, `I_dd <= 290 µA`), `tools/layout_report pll_vco`, visual inspect, commit.
5. **Loop 2.4 — `serdes_bias` / `bias_gen` (area compaction via `cap2m` or narrower MIM tiling):**
   - Shrink width from `84.2 µm` → `~58–66 µm` while holding `0.021%`/`0.050%` gradient mismatch and `bias` PEX PASS.
6. **Loop 2.5 — `pll_pfd` (optional custom symmetric `rows.py` PFD) & `pll_cp` (only if user unlocks):**
   - Cut `up/dn` ΔC from `42%`/`197%` → `< 5%`.
7. **Loop 2.6 — `pll` Assembly:**
   - Restore `pll_lf – pll_vco` isolation `>= 10 µm` (green!), match `up/dn` & `upb/dnb` with `follow` + `match_length`, keep `lf_zone` keepout.
   - Gate: `tools/layout pll`, `pex.sh pll`, `tools/regress --pex pll_loop` (15/15 PASS — budget ~4–6 hours for 3 corners!), `tools/layout_report pll`, visual inspect, commit.
8. **Loop 2.7 — `tile` Repack, Differential Tile Routing & Datasheet:**
   - Apply `follow` + `match_length` to `txp/txn`, `rxp/rxn`, `tx_d/tx_db`, and `match_bus` to `ph1..4` in `tile_nets.py` / `tile.py`.
   - Repack `floorplan.json` for `>= 10 µm` victim–aggressor isolation everywhere + maximum contiguous east free space (`~52–56k µm²`).
   - Gate: `tools/tile` (routed 54/54, precheck PASS, KLayout/magic DRC 0, antenna 0, LVS PASS, `gds/` & `lef/` exported), `tools/layout_report tile`, `tools/check_datasheet` (verify PDF pages visually!), commit.

---

## 5. Playbook & Hard-Won Pitfalls for the Next Agent

1. **Colima `sshfs` Sync Rule (MANDATORY):** After editing any file on macOS, wait until `docker exec tt-serdesphy-osic md5sum /foss/designs/<path>` matches `md5 -q <path>` before running container tools — otherwise the container reads a stale file for up to 30 s!
2. **Router `0.2 µm` Grid Snapping:** `pll_cp`'s west channel tracks (`0.8 µm` pitch) require `y0` in `pll.py` to be an **even multiple of `0.2 µm`** (e.g., `M = 2.6`, `ROWGAP = 4.6`, NOT `2.5`/`4.5`), or pins land halfway between grid lines and fail with `terminal has no free cell`.
3. **Run `tools/layout_report <block>` AFTER `tools/regress --pex <module>`:** That updates `scorecard.png`, `trend.png`, `trend.json`, `docs/modules/layout.md`, and `docs/info.md` with BOTH the new geometry AND the freshly measured PEX margins. Always visually inspect `render_simple.png`, `scorecard.png`, and `trend.png` with `read_file` before committing.
4. **Never Hand-Edit Generated Docs:** Never edit `docs/modules/**` or between `<!-- AUTO:... -->` markers in `docs/info.md`. Always regenerate via `tools/layout_report` / `tools/regress`.
5. **Parallel Container Execution:** `check.sh`, `pex.sh`, and `simkit.py` already run in container-local `/tmp/tt_lvs`, `/tmp/tt_pex`, `/tmp/tt_sim` with `option klu` auto-enabled on R+C netlists. Remember `cd analog; cmd1 & cmd2 & wait` (semicolon, NOT `&&`, because `&` binds lower than `&&`).
6. **Zero-Degradation Gate:** Every block must pass `magic DRC 0`, `KLayout DRC 0`, `antenna 0`, `LVS PASS`, and `tools/regress --pex <module>` (`100%` specs met, no regression on headline metrics). If a compaction degrades PEX (e.g. `I_dd > 300 µA` on `pll_vco`, or `f_H` / jitter regression on `rx_la`), back off or revert and record the finding in `analog/layout/viz/report.py` (`OUTCOMES`).
7. **Concurrent Sessions & Git Hygiene:** Always check `git log -n 5` and `git status` before committing, stage **only** your own files, never add AI/tool attribution in commits, and use `/usr/bin/cmp` (macOS zsh aliases `cmp` to cmake).
