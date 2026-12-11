**Layout quality (pll, `90cbfa9+wt`)**: worst clock-to-high-Z coupling 1.63 fF; worst differential ΔC 14 %; worst gradient-induced mismatch 0.561 %; worst centroid offset 28.73 µm; worst differential ΔL 13.3 µm. Full report: [modules/layout/pll.md](modules/layout/pll.md).

| Layout analysis | Result |
|:----|:--------|
| **Simplified layout.** Simplified view (diffusion, poly, met1–met4, MIM in flat colours) for reading the floorplan at datasheet size. | ![render_simple](modules/layout/pll/render_simple.png) |
| **Floorplan and flylines.** Parts (or blocks) with their size and device-area utilisation, and each net's flylines (minimum spanning tree of its device terminals) coloured by class, thicker for the critical nets. Short thick lines and few long clock lines across high-Z areas mean a good placement; the number in the title is the weighted half-perimeter cost. | ![fp_flylines](modules/layout/pll/fp_flylines.png) |
| **Net capacitance (extracted).** Extracted capacitance of the block's main nets, split into C to supply / substrate (blue) and coupling to other signal nets (orange); ★ marks the nets that set performance. Shorter bars are better; a dashed line is the wiring C the schematic already assumes. | ![pex_cbars](modules/layout/pll/pex_cbars.png) |
