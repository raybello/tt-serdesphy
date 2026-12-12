**Layout quality (bias_gen, `c7b9bd0+wt`)**: worst gradient-induced mismatch 0.021 %; worst centroid offset 2.14 µm; worst IR drop VDD 0.57 mV; worst IR drop VSS 0.65 mV; worst J / J_max 0.05. Full report: [modules/layout/bias_gen.md](modules/layout/bias_gen.md).

| Layout analysis | Result |
|:----|:--------|
| **Simplified layout.** Simplified view (diffusion, poly, met1–met4, MIM in flat colours) for reading the floorplan at datasheet size. | ![render_simple](modules/layout/bias_gen/render_simple.png) |
| **Matched groups.** Each matched group zoomed: member gate fingers in their colour, member centroids (X), the common centroid (★), source→drain arrows and hatched dummies. Good is X marks on top of the ★, equal arrow patterns and dummies at the row ends; the title gives the mismatch a 1 %/100 µm gradient would cause. | ![match_groups](modules/layout/bias_gen/match_groups.png) |
