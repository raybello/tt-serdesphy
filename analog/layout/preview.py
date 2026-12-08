"""Preview GDS for the 3D viewer: the digital tile next to every analog block layout so far.

Until the analog tile is assembled (phase 5), the published viewer shows this instead of the
digital-only tile: the hardened digital design (the TT flow's GDS) on the west, and on the east an
outline the size of the 3x2 analog tile with the block layouts (analog/layout/<block>.gds) grouped by
function (PLL, RX, TX, bias / debug), the same digital | analog split as ook-asic-radio's tile.
Blocks without a layout yet are left out; the outline shows the room the tile will have.

    python3 analog/layout/preview.py [--digital tt.gds] [-o build/preview/serdesphy_preview]
    (plain python with the klayout module: CI pip-installs it; the tools image has it)

Writes <out>.gds and <out>.oas (the TT viewer loads OASIS).
"""
import argparse
import os

import klayout.db as db

HERE = os.path.dirname(os.path.abspath(__file__))
TILE_W, TILE_H = 493.0, 226.0            # 3x2 analog tile (docs/implementation/03-ook-integration-plan.md D1)
GAP, GROUP_GAP, DIGITAL_GAP = 4.0, 12.0, 30.0
GROUPS = [
    ('PLL', ['pll_vco', 'pll_cp', 'pll_lf', 'pll_pfd', 'pll_div']),
    ('RX', ['rx_la', 'rx_samplers']),
    ('TX', ['tx_cml']),
    ('bias / debug', ['serdes_bias', 'dbg_mux']),
]
BOUNDARY = (235, 4)                      # prBoundary: the outlines


def copy_cell(dst, path):
    src = db.Layout()
    src.read(path)
    top = src.top_cell()
    c = dst.create_cell(top.name)
    c.copy_tree(top)
    return c


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--digital', help='GDS of the digital tile (the TT flow output)')
    ap.add_argument('-o', default=os.path.join(HERE, '..', 'build', 'preview', 'serdesphy_preview'))
    a = ap.parse_args()
    ly = db.Layout()
    ly.dbu = 0.001
    top = ly.create_cell('serdesphy_preview')
    bnd = ly.layer(*BOUNDARY)
    x0 = 0.0
    if a.digital:
        d = copy_cell(ly, a.digital)
        bb = d.dbbox()
        top.insert(db.DCellInstArray(d.cell_index(), db.DTrans(db.DVector(-bb.left, -bb.bottom))))
        x0 = bb.width() + DIGITAL_GAP
    top.shapes(bnd).insert(db.DBox(x0, 0, x0 + TILE_W, TILE_H))
    # shelf packing, group by group, left to right in rows from the top of the analog outline down
    x, y_top, row_h = x0 + GAP, TILE_H - GAP, 0.0
    placed, missing = [], []
    for name, blocks in GROUPS:
        cells = []
        for blk in blocks:
            p = os.path.join(HERE, f'{blk}.gds')
            (cells.append(copy_cell(ly, p)) if os.path.exists(p) else missing.append(blk))
        if not cells:
            continue
        for c in cells:
            bb = c.dbbox()
            if x + bb.width() > x0 + TILE_W - GAP and x > x0 + GAP:
                x, y_top, row_h = x0 + GAP, y_top - row_h - GAP, 0.0
            top.insert(db.DCellInstArray(c.cell_index(), db.DTrans(db.DVector(x - bb.left, y_top - bb.height() - bb.bottom))))
            placed.append((name, c.name, round(bb.width(), 1), round(bb.height(), 1)))
            x += bb.width() + GAP
            row_h = max(row_h, bb.height())
        x += GROUP_GAP - GAP
    os.makedirs(os.path.dirname(os.path.abspath(a.o)), exist_ok=True)
    ly.write(a.o + '.gds')
    ly.write(a.o + '.oas')
    area = sum(w * h for _, _, w, h in placed)
    print(f'preview: {len(placed)} analog blocks ({area:.0f} um2 of {TILE_W * TILE_H:.0f}), '
          f'missing {missing or "none"}; digital {"yes" if a.digital else "no"} -> {a.o}.oas')
    for g, c, w, h in placed:
        print(f'  {g:13s} {c:13s} {w} x {h} um')
    if y_top - row_h < 0:
        print('  WARNING: the blocks overflow the 3x2 outline')


if __name__ == '__main__':
    main()
