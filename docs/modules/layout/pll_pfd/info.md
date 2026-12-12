**Layout quality (pll_pfd, `49de825+wt`)**: worst differential ΔC 3.91 %; worst differential ΔL 0.1 µm; m3 window density max 6 %; worst latch-up distance 6.3 µm; worst antenna ratio / limit 0.07. Full report: [modules/layout/pll_pfd.md](modules/layout/pll_pfd.md).

| Layout analysis | Result |
|:----|:--------|
| **Simplified layout.** Simplified view (diffusion, poly, met1–met4, MIM in flat colours) for reading the floorplan at datasheet size. | ![render_simple](modules/layout/pll_pfd/render_simple.png) |
| **Net capacitance (extracted).** Extracted capacitance of the block's main nets, split into C to supply / substrate (blue) and coupling to other signal nets (orange); ★ marks the nets that set performance. Shorter bars are better; a dashed line is the wiring C the schematic already assumes. | ![pex_cbars](modules/layout/pll_pfd/pex_cbars.png) |
