**Layout quality (pll_vco, `7845ec6+wt`)**: worst clock-to-high-Z coupling 1.43 fF; worst gradient-induced mismatch 0.561 %; worst centroid offset 28.73 µm; worst IR drop VDD 6.92 mV; worst IR drop VSS 6.41 mV. Full report: [modules/layout/pll_vco.md](modules/layout/pll_vco.md).

| Layout analysis | Result |
|:----|:--------|
| **Simplified layout.** Simplified view (diffusion, poly, met1–met4, MIM in flat colours) for reading the floorplan at datasheet size. | ![render_simple](modules/layout/pll_vco/render_simple.png) |
| **Net capacitance (extracted).** Extracted capacitance of the block's main nets, split into C to supply / substrate (blue) and coupling to other signal nets (orange); ★ marks the nets that set performance. Shorter bars are better; a dashed line is the wiring C the schematic already assumes. | ![pex_cbars](modules/layout/pll_vco/pex_cbars.png) |
| **Matched groups.** Each matched group zoomed: member gate fingers in their colour, member centroids (X), the common centroid (★), source→drain arrows and hatched dummies. Good is X marks on top of the ★, equal arrow patterns and dummies at the row ends; the title gives the mismatch a 1 %/100 µm gradient would cause. | ![match_groups](modules/layout/pll_vco/match_groups.png) |
