**Layout quality (pll_cp, `8a44dfa+wt`)**: worst clock-to-high-Z coupling 1.61 fF; worst differential ΔC 34.1 %; worst gradient-induced mismatch 0.252 %; worst centroid offset 25.18 µm; worst IR drop VDD 1.49 mV. Full report: [modules/layout/pll_cp.md](modules/layout/pll_cp.md).

| Layout analysis | Result |
|:----|:--------|
| **Simplified layout.** Simplified view (diffusion, poly, met1–met4, MIM in flat colours) for reading the floorplan at datasheet size. | ![render_simple](modules/layout/pll_cp/render_simple.png) |
| **Coupling matrix (extracted).** Coupling capacitance between every pair of the block's main nets (log colour), nets grouped by class (label colour: red clock, purple bias, blue high-Z). Red boxes mark a clock-class net coupling to a bias or high-impedance net: good is no red box. | ![pex_coupling](modules/layout/pll_cp/pex_coupling.png) |
| **Matched groups.** Each matched group zoomed: member gate fingers in their colour, member centroids (X), the common centroid (★), source→drain arrows and hatched dummies. Good is X marks on top of the ★, equal arrow patterns and dummies at the row ends; the title gives the mismatch a 1 %/100 µm gradient would cause. | ![match_groups](modules/layout/pll_cp/match_groups.png) |
