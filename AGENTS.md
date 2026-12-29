# AGENTS.md — working on tt-serdesphy

Guide for agents (and humans) changing this repo: what each tool does, every flag, the regeneration
flows, the quality bar, and the lessons learned the hard way. Read it before touching `analog/`.

Project: single-lane 240 Mbps SerDes PHY for Tiny Tapeout (sky130A, 4×2 analog tile). Digital RTL in
`src/digital`, UVM testbench in `uvm_tb/` (the active regression; cocotb under `test/` is unused), analog
blocks in `analog/` (generated xschem schematics, KLayout layout generators, magic/netgen checks, ngspice
regressions). Datasheet: `docs/info.md`. Every figure, table and metric under `docs/` is **generated**.

---

## 0. Non-negotiable rules

1. **Never delete analysis results.** Everything under `docs/` (module pages, PNGs, `metrics.json`,
   `trim_map.json`, `trend.json`, …) is referenced from other documents (`docs/info.md`, the datasheet,
   module pages). Tools only **overwrite or create**, never delete, never `rmtree` an output dir.
   - `tools/hooks/pre-commit` (install: `cp tools/hooks/pre-commit "$(git rev-parse --git-common-dir)/hooks/"`)
     refuses a commit that deletes anything under `docs/`; a deliberate removal needs `ALLOW_DOC_DELETE=1`.
   - CI job `no_doc_deletions` (`.github/workflows/docs.yaml`) fails a branch that deletes under `docs/`.
   - Before every commit: `git ls-files --deleted` must be empty; restore with `git checkout HEAD -- <paths>`.
     An interrupted run must never land as deletions.
2. **Visual verification is part of every change.** Numbers alone are not sign-off. After any layout or
   circuit change, *look* at the generated figures (see §4) and compare against the previous revision:
   `render_simple.png` (does the floorplan make sense, any wasted space, anything sticking out?),
   `fp_flylines.png` (placement cost, long critical nets), `match_groups.png`, `match_dc.png` /
   `match_dl.png`, `pex_cbars.png`, `pex_resist.png` (R **and** Elmore delay per net), `hyg_*.png`,
   `scorecard.png`. Reviewers diff these PNGs between branches; a regression visible in a plot (e.g. trim
   nets' Elmore delay tripling) is a bug even if no metric turns red.
3. **The scorecard: red is not allowed, yellow is the minimum, green is the goal.** See §5.
4. **Spec over metric.** A layout metric must never be "fixed" by breaking an extracted spec. Always
   re-run the extracted regression (`tools/regress --pex <module>`) before calling a block done.
5. **Schematics are drawn, not label-connected** (`analog/xschem/gen/README.md`). Edit the generator
   script, never the `.sch`. `wirecheck` enforces W0–W4 and `tools/regress` refuses to run on a violation.
6. **Area matters.** Keep layouts compact; free contiguous area in the tile is reserved for a future
   RISC-V + SRAM. Every layout change reports its area delta.
7. **No AI attribution** in commits or PRs (no `Co-Authored-By`, no "Generated with…").
8. **Never hand-edit generated files** (`docs/modules/**`, `analog/layout/*.gds`, `analog/layout/pex/*`,
   `analog/layout/ref/*`, `analog/layout/meta/*`, `analog/xschem/*.sch` of generated cells, `gds/`, `lef/`).

---

## 1. Environment

All EDA runs in the IIC-OSIC-TOOLS image `hpretl/iic-osic-tools:2026.11` (pinned in `tools/osic.conf`
and the `third_party/iic-osic-tools` submodule). On the Mac it is Docker under **Colima** (10 CPU / 12 GiB,
aarch64) with **sshfs** mounts; the repo is mounted at `/foss/designs`, the repo-root `.designinit` selects
sky130A. Details: `docs/analog_env.md`.

**Set up / pick up / tear down: `tools/osic-setup`** (SERDESPHY-20). Run it first in a new session. It is
idempotent: it starts Colima, checks out the submodule, pulls the image and builds the missing caches below,
then smoke-tests the tool versions, ending with `READY` or `MISS` lines. `--check` reports only. `--teardown`
removes the GUI container and the image (~17 GB) and keeps the repo, its caches and the VM; the container
holds no data, since it has no volume and only bind-mounts the repo. After a teardown, `tools/osic-setup`
(about one 4 GB pull) and, for the GUI, `tools/osic-x start` bring everything back. Details:
`docs/analog_env.md`.

One-time, per checkout (gitignored caches the flows need; `tools/osic-setup` builds them):

| Command (from `analog/`) | Why |
|---|---|
| `../tools/osic bash tools/kpcell_setup.sh` | gdsfactory 8.5.0 in `analog/build/pyold` — layout generators need it |
| `../tools/osic bash tools/magic642_setup.sh` | magic 8.3.642 in `analog/build/magic642` — the image's magic drops node-to-substrate C in PEX |

### Git worktrees (parallel work on several blocks)

- `git worktree add -b <branch> ../tt-serdesphy-wt-<name> origin/main`
- Tools work there as-is (SERDESPHY-15). `tools/osic` execs into the persistent GUI container
  `tt-serdesphy-osic` **only if that container mounts this checkout** (it checks the `/foss/designs` mount
  source); from a worktree it falls back to a throwaway `docker run` that mounts the worktree.
  `tools/osic-x` refuses to drive a container that mounts another checkout.
- A worktree has no gitignored tool caches: `tools/osic` mounts the main checkout's `analog/build/pyold` and
  `analog/build/magic642` read-only in their place (only while the worktree has no built copy of its own;
  `OSIC_CACHES` in `tools/osic.conf`). `OSIC_VERBOSE=1` prints which container and caches a run uses.
- The pre-commit hook lives in the shared git dir, so it covers every worktree.

### Pitfalls of this environment

- sshfs: after editing on the Mac the container can see a stale/partial file for ~30 s; deleting dirs from
  the Mac while the container uses them leaves stale entries.
- A missing `analog/build/pyold` makes the generator exit early. `tools/layout` reports it as
  `GENERATE FAILED (exit status …, layout/<b>.gds not rewritten …)`: it checks the generator's exit status, its
  log, and that the GDS was rewritten during the run (SERDESPHY-12). It never checks a stale GDS as new.
- The user's zsh has a `cmp` function (runs cmake): use `/usr/bin/cmp`.
- ngspice instance names are case-insensitive (`VD` vs `Vd` collide).
- Restarting Colima kills running simulations.
- Concurrency: several `tools/regress` runs in parallel share the 10 CPUs; the **12 GiB VM (no swap) is the
  real limit**. Extracted decks take up to ~3.5 GB each (`PEX_WORKERS` caps tx_cml / rx_la at 4 parallel decks).
  When memory runs out the kernel kills an ngspice deck silently and the test fails later with
  `FileNotFoundError: …/<deck>/w.txt` (seen on a pll_loop run next to 4 other jobs). Run at most ~2 extracted
  regressions at once, never next to an rx_la / tx_cml PEX run; check `colima ssh -- free -m`.

---

## 2. Tools (`tools/`) — every command and flag

| Command | What it does |
|---|---|
| `tools/osic-setup [--check\|--teardown]` | Environment bring-up (Colima, submodule, image pull, tool caches) and smoke test, idempotent; `--check` reports only (exit 1 if not ready); `--teardown` removes the GUI container and the image only. |
| `tools/osic <cmd…>` | Run a command in the tools image (cwd mapped into `/foss/designs`). Exits with the command's status. |
| `tools/osic-x start\|shell\|status\|stop\|rm\|<gui cmd…>` | Persistent GUI container `tt-serdesphy-osic` with X11 via XQuartz (`xschem`, `klayout -e`, `magic`, …). `rm` removes the container. |
| `tools/layout [block…]` | Regenerate block layouts (`analog/layout/gen/<block>.py`, or LibreLane for `openlane/<block>`) and check each: magic DRC, KLayout DRC, antenna, netgen LVS vs the xschem schematic. One summary line per block (`analog/build/lvs/summary.txt`, logs `analog/build/lvs/<block>.{gen,check}.log`). |
| `tools/layout_report [block…]` | Layout analysis → `docs/modules/layout/<block>/*.png`, `metrics.json`, `<block>.md`, the cross-block `docs/modules/layout/scorecard.png`, `docs/modules/layout.md`, `docs/info.md` layout sections. Reads the GDS and `analog/layout/pex/<block>.spice` — **re-extract first** or ΔC / R numbers are stale. |
| `tools/regress [module…]` | ngspice regressions (`analog/sim/<m>/test_<m>.py`) → `docs/modules/<m>.md` + figures + `metrics.json`, then the status table in `docs/info.md`. Runs `wirecheck` on all schematics first. |
| `tools/tile [check\|macro]` | Tiny Tapeout tile: place + route (`analog/layout/gen/tile.py`, floorplan `analog/layout/floorplan/floorplan.json`), check (stale block copies, precheck, DRC, antenna, LVS: `analog/layout/check_tile.sh`, last line `TILE CHECK PASS\|FAIL`, exit 1 on any failure), export `gds/` + `lef/` (`analog/layout/export_tt.sh`). Stops at routing if any net is unrouted. `check`: check only. `macro`: harden the digital macro with LibreLane first. ~15–20 min. |
| `tools/iterate [--sim] <block>` | One layout iteration: `tools/layout` + `layout/pex.sh` + `tools/layout_report` + print non-green metrics. `--sim`: also the nominal-corner extracted regression (`tools/regress --fast --pex`). |
| `tools/merge_docs` | After `git merge origin/main` on a block branch: resolve conflicts in generated aggregate docs (`trend.json` = union of both sides; other `docs/` files = this branch's copy), rebuild them (`tools/layout_report --docs`), stage without deletions. |
| `tools/schematics` | Build the interactive schematic viewer locally (`build/site/schematics/`). |
| `tools/check_datasheet` | Build the TT datasheet PDF exactly as CI does (`build/tt/datasheet.pdf`): tt-support-tools main (refreshed every run), pandoc 3.1.3, Typst 0.13.1. Check `docs/info.md` changes before pushing. |
| `tools/hooks/pre-commit` | Refuses commits deleting under `docs/` (see §0). |

### Flags

`tools/regress` (`analog/sim/regress.py`)

| Flag | Meaning |
|---|---|
| *(no module)* | every module (`--list` prints them) |
| `--list` | list modules and exit |
| `--pex` | same tests on the **extracted** layouts (`analog/layout/pex/*.spice` swapped in for their schematics); pages in `docs/modules/pex/`, comparison `docs/modules/pex.md`. PVT lists shrink to `PVT_PEX` (nominal + 4 extremes). |
| `--fast` | **nominal corner only** (every corner list, incl. `sk.corners(...)`); results go to `analog/build/regress_fast/{sch,pex}/`, **`docs/` and `info.md` untouched**. For iteration — never sign-off. |
| `--reuse` | keep the decks under `analog/build/sim_reuse/{sch,pex,fast_sch,fast_pex}/` and skip every deck byte-identical to one that finished there (`done` stamp). Resumes a run that died (OOM, Colima restart) or re-analyses finished decks after a test-code fix; the page notes how many decks were reused |

`tools/layout_report` (`analog/layout/viz/report.py`)

| Flag | Meaning |
|---|---|
| `<block…>` | only these (blocks: `C.BLOCKS` in `analog/layout/viz/common.py`, plus `tile`) |
| `--compare <rev>` | also analyse `<rev>`'s layouts: before/after figures, delta tables, a trend point |
| `--sens` | also the layout-sensitivity tornado (re-simulates the extraction; slow) |
| `--docs` | only rebuild `docs/modules/layout.md`, the cross-block scorecard/trend and `docs/info.md` sections |
| `--tracked-only` | with `--docs`: use only committed PEX results (when another run's results are uncommitted) |

`analog/openlane/mkmacro.py <block> [--no-run]` — std-cell macros (pll_pfd, pll_div, rx_samplers) via
LibreLane; `--no-run` writes the config/netlist only.

### Environment variables

| Variable | Used by | Meaning |
|---|---|---|
| `OSIC_CONTAINER` | `tools/osic` | container to exec into (only when it mounts this checkout); `none` → always a throwaway `docker run` |
| `OSIC_VERBOSE` | `tools/osic` | `1` = say which container and which borrowed caches a run uses |
| `OSIC_IMAGE`, `OSIC_TAG` | `tools/osic.conf` | image and tag |
| `SIM_WORKERS` | simkit | parallel ngspice decks (default: container CPUs; PEX: `PEX_WORKERS` per module, else 8) |
| `SIM_THREADS` | simkit | ngspice threads per deck (PEX raises it when workers are capped) |
| `SIM_BUILD` | simkit | sim work dir (default `/tmp/tt_sim` in the container) |
| `SIMKIT_PEX` | simkit | `all` or comma list of cells simulated as extracted (what `--pex` sets) |
| `SIM_FAST` | simkit | `1` = `--fast` |
| `SIM_REUSE` | simkit | `1` = `--reuse` (with a persistent `SIM_BUILD`) |
| `SIM_NO_KLU` | simkit | don't switch extracted decks to the KLU solver |
| `CHECK_ONLY` | `tools/layout` | check the committed GDS without regenerating |
| `LAYOUT_JOBS` | `layout/all.sh` | blocks generated in parallel (default 3) |
| `PEX_CTHRESH` | `layout/pex.sh` | ext2spice coupling-cap threshold in fF (default 0 = keep all). Benchmarked on rx_la (SERDESPHY-18): 0.01 drops 978 → 515 caps, every spec within 0.02 %, but `--fast --pex rx_la` runs only 1330 → 1308 s on an idle machine (KLU already handles the RC mesh), so the default stays 0 |
| `PEX_TMP`, `LVS_TMP` | `pex.sh`, `check.sh` | container-local scratch (avoids thousands of sshfs writes) |
| `MAGIC` | `pex.sh` | magic binary (`magic` forces the image's — low substrate C) |
| `RDEBUG=<net>` | `route.py` | dump the router's free/terminal masks for one net to `build/top/rdebug.npz` |
| `RWHO`, `RDUMP` | `route.py` | router blockage diagnostics |
| `NOFLARE=1` | `route.py` | skip via-array flaring at junctions |
| `DPC_TAPS`, `DPC_W`, `DPC_SHIELD` | `amp_dp*_tall.py` | legacy OOK amp generator knobs |
| `BIAS_TEST=mirror\|small` | `bias_gen.py` | write a test structure instead of the block |
| `ALLOW_DOC_DELETE=1` | pre-commit | allow a deliberate deletion under `docs/` |

---

## 3. Regeneration flows

### Block layout change (the standard loop)

```
edit analog/layout/gen/<block>.py
tools/iterate <block>                 # layout + DRC/antenna/LVS + PEX + report, prints non-green metrics
  … look at docs/modules/layout/<block>/*.png (render_simple, fp_flylines, match_*, pex_*) …
tools/iterate --sim <block>           # + nominal extracted specs, minutes
tools/regress --pex <module>          # SIGN-OFF: all extracted corners, writes docs/modules/pex/<m>.md
tools/layout_report <block>           # re-run: picks up the new extracted spec margin
tools/tile                            # if the block is in the tile: LVS PASS, antenna 0 required
```

Then on the branch: `git merge origin/main && tools/merge_docs`, `git ls-files --deleted` empty, commit,
push, PR. Composite blocks: **pll** contains pll_cp / pll_vco / pll_pfd / pll_div / pll_lf — after changing
any of them run `tools/layout pll`, `pex.sh pll`, and `tools/regress --pex pll_loop` (closed loop, ~7 h).

### Schematic / circuit change

Edit `analog/xschem/gen/<gen>.py`, run it (`tools/osic python3 analog/xschem/gen/<gen>.py`), check
`tools/osic python3 analog/tools/wirecheck.py`, then `tools/regress <module>` **and** `--pex <module>`.
If the layout carries the device, rerun `tools/layout <block>` (LVS vs the new schematic).

Wiring-estimate capacitors in schematics (`Cw*` ring nodes, `Ch*`/`Cf*` VCO rails) model layout parasitics
for schematic sims; layout LVS references drop them (`write_ref(..., drop=r'^C[whf]')` in `pll_vco.py` and
`pll.py`). Keep their values in step with the extraction, or schematic and PEX results diverge.

### Tile

Any block GDS change must be followed by `tools/tile` before the PR (and `tools/layout pll` / `serdes_bias` first
when the block lives inside them): the committed tile in `gds/` embeds copies of the blocks. CI's `tile_check`
fails on a stale copy (`check_tile.sh` stage `stale`), on any DRC / antenna error, LVS or precheck failure
(`TILE CHECK PASS` is required). `tile.py` exits 1 if any net is unrouted (route.json has each reason).

### Typical run times (Mac, 10 CPUs, single job)

| Job | Time |
|---|---|
| `tools/layout <block>` | 0.5–2 min |
| `pex.sh <block>` | seconds–1 min |
| `tools/layout_report <block>` | ~30 s |
| `tools/regress --fast …` | minutes |
| `tools/regress --pex pll_cp` / `rx_la` | ~35–45 min |
| `tools/regress rx_samplers` | ~22 min (joint bisection, idle machine) |
| `tools/regress --fast --pex rx_la` | ~22 min |
| `tools/regress --pex pll_vco` | 1.3–3 h |
| `tools/regress --pex pll_loop` | ~7 h |
| `tools/tile` | 15–20 min |

---

## 4. Visual verification — what to look at

Every `tools/layout_report` run writes these per block (`docs/modules/layout/<block>/`); every
`tools/regress` run writes the circuit plots (`docs/modules/<m>/`, `docs/modules/pex/<m>/`). Open them —
and diff them against `origin/main` — before claiming a change is done.

| Figure | Check |
|---|---|
| `render_simple.png` | floorplan sanity: parts aligned, nothing protruding above the common height, no large empty regions, symmetric structures look symmetric |
| `fp_flylines.png` | placement cost (title), short thick critical nets, no long clock lines over high-Z areas; per-part utilisation |
| `match_groups.png` | member centroids (X) on the common centroid (★), equal S→D arrow patterns, dummies at row ends |
| `match_dc.png`, `match_dl.png` | differential ΔC / ΔL bars inside the green band |
| `match_xor.png` | pair symmetry residual |
| `pex_cbars.png`, `pex_coupling.png`, `pex_cdensity.png` | which nets carry C, and to whom |
| `pex_resist.png` | worst root-to-terminal R **and the Elmore delay** per net — moving a device away from its pin shows up here first |
| `hyg_density*.png`, `hyg_antenna.png`, `hyg_latchup.png` | metal density windows, antenna ratio per gate, tap distance |
| `iso_dist.png`, `pwr_ir.png`, `pwr_em.png` | clock-to-victim distance, IR drop, current density |
| `scorecard.png` (per block) and `docs/modules/layout/scorecard.png` (cross-block) | the colour summary of everything above |
| circuit plots (`vco_*.png`, `cp_*.png`, `la_*.png`, `pll_lock.png` …) | spec curves and margins at every corner |

---

## 5. The scorecard: green / yellow / red

`analog/layout/viz/scorecard.py: level()` colours every metric from its limit:

- **green (pass)**: within the limit (`v ≤ hi`, or `v ≥ lo`)
- **yellow (warn)**: within **2×** of the limit (`v ≤ 2·hi`, or `v ≥ lo/2`)
- **red (fail)**: beyond that

**Red is never acceptable. Yellow is the minimum. Strive for green.** Main metrics and limits (green / yellow):

| Metric | Green | Yellow | Notes |
|---|---|---|---|
| worst differential ΔC | ≤ 5 % | ≤ 10 % | pairs in `DIFF` (`viz/common.py`), from the extraction |
| worst differential ΔL | ≤ 2 µm | ≤ 4 µm | total m1–m4 metal per net (perimeter/2), *not* only routed wire |
| matched nets missing | 0 | — | any declared pair / bus net the extraction can't name is red |
| C spread of a bus (`EQUAL`, e.g. VCO n0..n4, ph0..ph4) | ≤ 5 % | ≤ 10 % | |
| worst gradient-induced mismatch | ≤ 0.05 % | ≤ 0.1 % | 1 %/100 µm × centroid distance (≈ 5 / 10 µm) |
| worst centroid offset | ≤ 5 µm | ≤ 10 µm | pair/mirror: centroid distance; ratio/array: worst member vs common centroid |
| worst well-edge distance difference | ≤ 1 µm | ≤ 2 µm | WPE: members' mean distance to the nearest nwell edge |
| pair asymmetry (mirror XOR) | ≤ 30 % | ≤ 60 % | |
| worst extracted spec margin | ≥ 10 % | ≥ 5 % | margin = distance to the spec limit / the limit, from `docs/modules/pex/<m>/metrics.json` |
| clock-to-high-Z coupling | ≤ 1 fF | ≤ 2 fF | |
| clock-net Elmore delay | ≤ 10 ps | ≤ 20 ps | |
| min victim-net to clock-net distance | ≥ 0.5 µm | ≥ 0.25 µm | |
| worst IR drop VDD / VSS | ≤ 10 mV | ≤ 20 mV | |
| worst J / J_max (EM) | ≤ 0.7 | ≤ 1.4 | |
| worst antenna ratio / limit | ≤ 1.0 | ≤ 2.0 | the DRC antenna check must still be 0 |
| worst latch-up (tap) distance | ≤ 15 µm | | |
| metal window density (m1–m4) | ≤ 60 % | ≤ 120 % | MIM plates excluded on m3 |
| extracted specs met | 100 % | | any failing extracted spec is a failure regardless of colour |

Matched groups are declared per generator in `b.meta['groups']` (`type` pair / mirror / ratio / array;
`members` → device or resistor names; `layout/viz/matching.py`). A group must be physically meaningful —
never pair a PMOS with an NMOS, never group switches whose matching does not set a spec. Changing a group
or a `DIFF` pair definition is a design decision for the owner (record it in the work item).

---

## 6. Layout generator toolkit (`analog/layout/gen/`)

- `rows.py: build(b, P, N, nets, …)` — a P row over an N row with a met3 channel between.
  - `pairs=[(a, b)]` dedicated adjacent tracks, equal spans; `center_pairs=True` puts them mid-channel;
    `nest_pairs=True` nests several pairs (a1 a2 … b2 b1) so every pair straddles one line (equal stubs);
    `center_frac` (default 0.5) shifts that line; `last=(nets…)` holds N-only nets for the bottom tracks;
    `extend={net: µm}` runs a dedicated track on past its last stub (length matching, clamped at the out riser);
    `tight=True` rows span only their own devices; `b.rows['free']` is the wider free region beside the P ring.
  - `Dev.xmin` pins a device's x; N devices align under P devices **by index** unless the P device has
    `xmin`. `channel: cyclic stub constraints` = a P stub and an N stub of two nets overlap both ways — move a
    device or offset it with `xmin` (stubs landing ~0.1 µm apart also cause via2 spacing errors: call
    `b.dedupe_cuts()`).
  - `DGAP` 0.9 µm between devices.
- `autorows.py: mosfets()` reads `layout/ref/<cell>.spice`; `make_devs(…, nfmax, compact)` folds devices.
  **Splitting a device into parallel halves** (common centroid) is done in the generator by replacing
  `devs[n]` with two copies of `m/2` (or `W/2`); netgen merges parallel devices and **series resistors**
  (`series enable` in the sky130 setup), so a 1 MΩ resistor can be two 500 k halves in a cross-quad.
- `compose.py: Compose` places parts (`rows_part`, `res_part(seg=…)`, `mim_part`, `moscap_part`,
  `power_dev_part`, `load_part(pattern=…)`) and routes them (`route.py`, 0.2 µm grid).
  `C.route(nets, w, layers, avoid, follow, match, match_bus, pad, layer_cost, zones, branch, match_total)`:
  `match=[(a, b, tol)]` trombones the shorter net; with **`match_total=True`** it equalises the *total* metal
  (parts' channel tracks and stubs + route), measured by the scorecard's own `pexmap.wire_lengths`, and prints
  `match_total a/b: … (dL …)` after routing (what the scorecard will report). Use it for new work (rx_la does);
  without it only routed metal is matched. `match_bus` / `pad={net: µm}` add trombones;
  `layer_cost={net: {'m3': 4}}` steers a net to another layer.
- Router labels: a net's label sits on its own metal; `_elongate` re-anchors it after cutting a trombone into
  the segment under it, and `compose.route` / `tile.py` print `ERROR … label off its own metal` otherwise (a net
  whose label floats is unnamed for LVS naming and the scorecard). The scorecard row **`matched nets missing`**
  is red unless every `DIFF` / `EQUAL` net is found, so a pair can no longer drop out of ΔL / ΔC silently
  (main's rx_la had been skipping o2p / o2n).
- Part spacing: nwell-to-nwell ≥ 1.27 µm (`nwell.2a`), so ≥ 1.3 µm between parts with PMOS rows.
- Tile router (`tile.py`, `tile_nets.py`): pins are reached on a 0.2 µm grid sampled at cell centres; a block
  placed off-grid by 0.1 µm can leave a pin at minimum-pitch with **no free cell** — fix in `floorplan.json`.
  Nets ending on gates are landed from met4 (`GATE_NETS`; multi-terminal nets via `GATE_TERM`) for antenna.
- Every generator keeps a header comment: floorplan, what was tried and rejected, round notes with
  before → after numbers. Add yours.

---

## 7. Simulation framework (`analog/sim/`)

`simkit.py`: `Report` (metrics with spec limits, figures, markdown), `run_decks` (parallel ngspice),
corner lists `NOMINAL`, `PVT_FULL` (45), `PVT_EDGES`, `PVT_PEX`, `IREF_RANGE` (×0.6…×1.4: every block is
verified over the bias spread), `corners(list)` (nominal only in fast mode). A test module defines
`TITLE`, `SUMMARY`, `run(r)`. Spec margins come from `r.metric(name, value, unit, lo, hi)`.
Probing inside a block (`.ic`, `.save`, `.nodeset`): use `sk.node(cell, 'xvco.n0')`. It returns the node's name in
the netlist being simulated: the schematic path, or the flat extraction's `pll_vco_0.n0` under `--pex`, and raises
if the node is missing. `run_decks` fails a deck whose log says `IC on non-existent node` (ngspice only warns and
then simulates without the IC; pll_loop's ring kick had been ignored in every extracted run, SERDESPHY-17).
`rx_samplers` finds sampling instants by a joint bisection of all ten flops (4 ps, ~10 rounds).

CI (`.github/workflows/gds.yaml`): gds, precheck, tile_check (tile DRC/antenna/LVS on the committed
`gds/`), viewer, schematics, **regression = the UVM digital regression** (not the analog sims — analog
sign-off is local: `tools/regress --pex`), publish; `docs.yaml`: docs, no_doc_deletions.

---

## 8. Work tracking and PRs

- Work items: Plane, workspace `voltpak`, project **SERDESPHY**
  (https://plane.raybello.com/voltpak/projects/3831e7ba-adca-495d-ae7f-bf4fb83352a7/issues/).
  The Plane MCP server here is bound to another workspace — use the REST API
  (`/api/v1/workspaces/voltpak/projects/<id>/issues/`, header `X-API-Key`, plus a normal User-Agent).
- One branch and PR per block / item; title and body cite `[SERDESPHY-n]`; the body lists changes,
  before → after metrics (all red/yellow), verification (DRC/antenna/LVS, PEX regression, tile).
- Keep the work item current: progress comments with numbers, In Progress → Done on merge. File
  out-of-scope problems found along the way as their own well-documented items.
- Merge (squash) only when CI is fully green.

---

## 9. Design decisions on record (round 3, 2026-12)

- **pll_vco**: no matching groups for the ring inverters Mip/Min (switches in a current-starved ring;
  phase spacing is checked by the extracted 'phase position error' spec). Heads/feet in a common-centroid
  bank part; Rdeg 50 k; schematic carries rail C estimates `Ch*`/`Cf*`. Ring-node C sets supply current
  at lock (spec ≤ 300 µA) — every fF added to a ring node costs current.
- **pll_cp**: (pu, pdn) stay a ΔC/ΔL pair but the *static phase offset* (≤ 50 ps) decides: equal pu/pdn C in
  the mid-channel gave 56 ps; pdn on the bottom track, run on to pu's length within the 10 % C band, gives
  29 ps. Matched groups are the current-steering pairs Msu/Msud and Msd/Msdd (not Msu vs Msd).
- **rx_la**: tail mirror as one common-centroid cluster between stages 2 and 3; offset filters as a cross-quad.
- **bias**: Mn lvt, rref 11.1 k.

## 10. Lessons learned (short list)

- **GDS files carry no PCell context** (`lay.Block.write`: `write_context_info = False`). With context, any reader
  that has the sky130 PCell library loaded (KLayout in the tools image, or `lay.py`) silently *regenerates* each PCell
  variant from its parameters and drops whatever was drawn into it afterwards (`flare()` via arrays, edited
  contacts): pll held a pll_cp 2844 shapes off the signed-off block, the tile a tx_cml 1704 off, serdes_bias a
  bias_gen 254 off — all still DRC / LVS clean, so nothing else noticed. Compare geometry with the plain
  `klayout.db` Python module (no PCell library), never inside `klayout -b`. `check_tile.sh` stage `stale` does
  exactly that for every block copy in the tile, nested ones included.
- Moving a device away from its pin raises that net's C and Elmore delay — check `pex_resist.png`.
- Well-edge (WPE) spread comes from members seeing different regimes of the nearest nwell (vertical vs a
  corner): put a matched group fully under/over one well or far from all of them.
- Splitting rail-referenced devices into halves costs fingers/width; keep small single-unit legs next to the
  reference instead of splitting them (offset stays ≤ 2 pitches).
- In a ring VCO the virtual-rail C (separately routed heads/feet) stiffens each stage and raises frequency
  by ~10 %+ — re-centre with the V-to-I resistor and model it in the schematic.
- Channel stubs dominate ΔL in rows-based blocks: balance them in the channel (pairs / nesting / extend) and let
  `match_total=True` trombone the remainder against the true totals.
- `pll_loop` takes each corner's VCO trim code from `docs/modules/<pex/>pll_vco/trim_map.json` of the checkout it
  runs in: after a VCO change, re-run `tools/regress --pex pll_vco` (it rewrites the trim map) **before** pll_loop,
  and never reuse pll_loop decks built in another worktree without checking the `trim N` in each deck's title.
- A long regression that dies (OOM, a VM restart) does not need re-simulating the finished decks: rerun it with
  `tools/regress --reuse …` (and use `--reuse` from the start for multi-hour runs). A deck is reused only if its
  `deck.spice` and `.spiceinit` match byte for byte and ngspice finished it. Say so in the PR; the page notes it too.
  The waveform loader is not the memory problem (numpy's `loadtxt` peaks at about the array size): OOM kills come
  from VM-wide pressure, so run fewer jobs at once.
- **The datasheet CI follows upstream main.** `docs` uses `tt-support-tools@main` and Ubuntu's pandoc 3.1.3, so it can
  break with no change here. Since 2026-12-28 every heading becomes a Typst label: keep headings in `docs/info.md` to
  ASCII letters, digits and punctuation pandoc drops (`I²C` in a heading broke every branch, SERDESPHY-21; `°`, `÷`
  are dropped and fine). A newer local pandoc does not show this, so check with `tools/check_datasheet`.
- Run the long extracted regressions in parallel worktrees and watch them with a
  background until-loop; never let a half-finished run's output state be committed.
