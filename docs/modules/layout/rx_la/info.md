**Layout quality (rx_la, `656e41d+wt`)**: worst clock-to-high-Z coupling 0.434 fF; worst differential ΔC 27.2 %; worst gradient-induced mismatch 0.817 %; worst centroid offset 42.27 µm; worst IR drop VDD 3.10 mV. Full report: [modules/layout/rx_la.md](modules/layout/rx_la.md).

| Layout metric | eec5be2 | 656e41d+wt |
|:--|--:|--:|
| weighted placement cost (HPWL) (µm) | 4589 | 3449 |
| worst critical-net C (fF) | 41.6 | 38.9 |
| worst clock-to-high-Z coupling (fF) | 0.00901 | 0.434 |
| worst differential ΔC (%) | 24 | 27.2 |
| worst antenna ratio / limit () | 0.20 | 0.16 |
| min victim-net to clock-net distance (µm) | 7.04 | 0.50 |
| worst extracted spec margin (%) | 8.8 | 9.5 |

| Layout analysis | Result |
|:----|:--------|
| **Simplified layout, before / after.** Simplified view (diffusion, poly, met1–met4, MIM in flat colours) for reading the floorplan at datasheet size. | ![ba_render_simple](modules/layout/rx_la/ba_render_simple.png) |
| **Floorplan and flylines, before / after.** Parts (or blocks) with their size and device-area utilisation, and each net's flylines (minimum spanning tree of its device terminals) coloured by class, thicker for the critical nets. Short thick lines and few long clock lines across high-Z areas mean a good placement; the number in the title is the weighted half-perimeter cost. | ![ba_fp_flylines](modules/layout/rx_la/ba_fp_flylines.png) |
| **Differential ΔC.** Capacitance imbalance of each differential (or up / down) net pair from the extraction, as % of the positive side. Bars inside the dotted ±5 % lines are balanced. | ![match_dc](modules/layout/rx_la/match_dc.png) |
