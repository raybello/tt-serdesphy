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
