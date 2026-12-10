**Layout quality (rx_samplers, `7845ec6+wt`)**: m3 window density max 12 %; worst latch-up distance 6.4 µm; worst antenna ratio / limit 0.19; extracted specs met 100 %; worst extracted spec margin 81.9 %. Full report: [modules/layout/rx_samplers.md](modules/layout/rx_samplers.md).

| Layout analysis | Result |
|:----|:--------|
| **Simplified layout.** Simplified view (diffusion, poly, met1–met4, MIM in flat colours) for reading the floorplan at datasheet size. | ![render_simple](modules/layout/rx_samplers/render_simple.png) |
| **Net capacitance (extracted).** Extracted capacitance of the block's main nets, split into C to supply / substrate (blue) and coupling to other signal nets (orange); ★ marks the nets that set performance. Shorter bars are better; a dashed line is the wiring C the schematic already assumes. | ![pex_cbars](modules/layout/rx_samplers/pex_cbars.png) |
