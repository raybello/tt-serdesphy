# analog/

The analog design tree. It is laid out like [mattvenn/ook-asic-radio](https://github.com/mattvenn/ook-asic-radio)'s
repository root, so its generator kit and check scripts run unchanged (Apache-2.0; files taken from it keep
their content, additions are marked "added for tt-serdesphy").

| Path | Contents |
|---|---|
| `xschem/gen/` | Schematic generators. This project: `pll_vco.py`, `pll.py` (PFD, CP, LF, ÷10, PLL top), `serdes_tx.py` (`tx_cml`), `serdes_rx.py` (`rx_la`), shared `sgen.py`. From OOK, reused or for reference: `tx.py` (ring, level shifters), `bias.py`, `chain.py` (`amp_dp`/`amp_dpc`), `dbg.py`, `decap.py`, `lpf.py`, `comp.py`, `frontend.py` (`pad_model` testbench front end) |
| `xschem/` | Generated `.sch` / `.sym` (do not edit by hand), plus OOK's hand-drawn `pad_model.sch` (TT analog pad path) |
| `layout/gen/` | KLayout layout generators and the kit (`lay.py`, `rows.py`, `passives.py`) |
| `layout/` | Block GDS, `check.sh` (DRC/antenna/LVS), `pex.sh` + `pexfix.py` (extraction), `ref/` (LVS references), `pex/` (extracted netlists) |
| `layout/viz/` | Layout-analysis toolkit (`tools/layout_report`): one module per analysis (`render`, `floorplan`, `pexmap`, `matching`, `power`, `density`, `isolation`, `sensitivity`, `scorecard`), `tests/`; sky130 numbers in `layout/gen/sky130_facts.py` |
| `layout/meta/` | Per-block layout metadata written by the generators (`lay.Block.write`): device / resistor / part positions and nets, declared matched groups |
| `sim/` | `simkit.py`, `regress.py`, and one `test_<module>.py` per module (`tools/regress`) |
| `tools/` | `xsch.py`, `xor_gds.py`, `pexswap.py`, `gds_links.py`, `render_gds.py`, `rawread.py`, `kpcell_setup.sh`, `magic642_setup.sh` |
| `build/` | All generated work (git-ignored): netlists, sim runs, the pinned magic and gdsfactory installs |

Commands: see the [README](../README.md#commands). Environment: [docs/analog_env.md](../docs/analog_env.md).
