**Layout quality (rx_la, `7845ec6+wt`)**: worst clock-to-high-Z coupling 0.00901 fF; worst differential ΔC 29.7 %; worst gradient-induced mismatch 0.817 %; worst centroid offset 42.27 µm; worst IR drop VDD 2.87 mV. Full report: [modules/layout/rx_la.md](modules/layout/rx_la.md).

| Layout analysis | Result |
|:----|:--------|
| **Simplified layout.** Simplified view (diffusion, poly, met1–met4, MIM in flat colours) for reading the floorplan at datasheet size. | ![render_simple](modules/layout/rx_la/render_simple.png) |
| **Floorplan and flylines.** Parts (or blocks) with their size and device-area utilisation, and each net's flylines (minimum spanning tree of its device terminals) coloured by class, thicker for the critical nets. Short thick lines and few long clock lines across high-Z areas mean a good placement; the number in the title is the weighted half-perimeter cost. | ![fp_flylines](modules/layout/rx_la/fp_flylines.png) |
| **Differential ΔC.** Capacitance imbalance of each differential (or up / down) net pair from the extraction, as % of the positive side. Bars inside the dotted ±5 % lines are balanced. | ![match_dc](modules/layout/rx_la/match_dc.png) |
