**Layout quality (rx_samplers, `49de825+wt`)**: m3 window density max 9 %; worst latch-up distance 6.3 µm; worst antenna ratio / limit 0.07; extracted specs met 100 %; worst extracted spec margin 79.9 %. Full report: [modules/layout/rx_samplers.md](modules/layout/rx_samplers.md).

| Layout analysis | Result |
|:----|:--------|
| **Simplified layout.** Simplified view (diffusion, poly, met1–met4, MIM in flat colours) for reading the floorplan at datasheet size. | ![render_simple](modules/layout/rx_samplers/render_simple.png) |
| **Net capacitance (extracted).** Extracted capacitance of the block's main nets, split into C to supply / substrate (blue) and coupling to other signal nets (orange); ★ marks the nets that set performance. Shorter bars are better; a dashed line is the wiring C the schematic already assumes. | ![pex_cbars](modules/layout/rx_samplers/pex_cbars.png) |
