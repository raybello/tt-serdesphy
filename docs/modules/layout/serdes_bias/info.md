**Layout quality (serdes_bias, `c7b9bd0+wt`)**: worst gradient-induced mismatch 0.050 %; worst centroid offset 5.00 µm; worst IR drop VDD 1.28 mV; worst IR drop VSS 1.06 mV; worst J / J_max 0.05. Full report: [modules/layout/serdes_bias.md](modules/layout/serdes_bias.md).

| Layout analysis | Result |
|:----|:--------|
| **Simplified layout.** Simplified view (diffusion, poly, met1–met4, MIM in flat colours) for reading the floorplan at datasheet size. | ![render_simple](modules/layout/serdes_bias/render_simple.png) |
| **Matched groups.** Each matched group zoomed: member gate fingers in their colour, member centroids (X), the common centroid (★), source→drain arrows and hatched dummies. Good is X marks on top of the ★, equal arrow patterns and dummies at the row ends; the title gives the mismatch a 1 %/100 µm gradient would cause. | ![match_groups](modules/layout/serdes_bias/match_groups.png) |
