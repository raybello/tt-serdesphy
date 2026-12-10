# dbg_mux layout: DBG_ANA (ua[4]) multiplexer (xschem/gen/serdes_misc.py:dbg_mux):
#   five dbg_tg transmission gates in<i> -> mx (one-hot en<i>), Rs (220 k xhigh_po) mx -> out.
# Floorplan, left to right: the five dbg_tg cells (layout/dbg_tg.gds, unchanged) at a 7 um pitch,
# their VDD rails joined on met1-3 and their VSS rails on met1 (each cell's 'a' column and the en
# jog use the rail's met2/met3); then Rs, a 7-segment serpentine in a p-tap ring that sits on the
# VSS rail. Under the cells a routing strip carries mx (met1 bus) from each cell's 'b' (met2 drop)
# to Rs's first head (met2 up across the VSS rail).
# Pins: in<i> (met3) and en<i> (met2) on the south edge under cell i, in signal order; out on the
# east edge (met3); VDD (met3) and VSS (met1) rails.
# Currents are uA (at most 4 uA through Rs): minimum widths.
# Run: tools/osic klayout -b -r layout/gen/dbg_mux.py   (from analog/)
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pya                                       # noqa: E402
from lay import Block, REPO, box, ring, write_ref   # noqa: E402
from passives import PolyRes                     # noqa: E402

N = 5
PX = 6.65                   # cell pitch: 5.7 um cell + en column (met2 >= 0.14, met3 >= 0.30)
RS = 220e3
RS_L = RS / 7379.0          # xhigh_po 0.35: 7379 ohm/um (xsch.POLY), as the schematic's L expression
NSEG = 7                    # odd segment count keeps h1 (out) at top edge, fits cleanly under VDD rail
# dbg_tg geometry (layout/gen/dbg_tg.py; cell origin = its own)
TG_L, TG_R = -0.75, 4.95
VSS_Y = (-7.15, -5.15)
VDD_Y = (7.15, 9.15)
A_X = (-0.75, -0.25)        # 'a' pin column (met3), south edge
B_X = (4.65, 4.95)          # 'b' pin (met2), south edge
EN_Y = (-1.05, -0.55)       # 'en' pin (met3), east edge
EN_X = (5.15, 5.55)         # en's met2 column in the gap east of each cell
BUS_Y = (-8.6, -8.2)        # mx bus (met1)
Y_B = -10.0                 # south edge


def make():
    b = Block('dbg_mux')
    lib = pya.Layout()
    lib.read(os.path.join(REPO, 'layout', 'dbg_tg.gds'))
    tg = b.ly.create_cell('dbg_tg')
    tg.copy_tree(lib.cell('dbg_tg'))

    for i in range(N):
        x = i * PX
        b.place(tg, x, 0)
        # en: met3 from the pin east over the gap, via2 down, met2 column to the south edge
        b.rect('m3', box(x + 4.45, EN_Y[0], x + EN_X[1], EN_Y[1]))
        col = box(x + EN_X[0], Y_B, x + EN_X[1], EN_Y[1])
        b.rect('m2', col)
        b.via('via2', box(x + EN_X[0], EN_Y[0], x + EN_X[1], EN_Y[1]), enc=(0.1, 0.1))
        b.pin('m2', box(col.left, Y_B, col.right, Y_B + 0.5), f'en{i + 1}')
        # in: the 'a' column (met3) on down to the south edge
        a = box(x + A_X[0], Y_B, x + A_X[1], VSS_Y[0] + 0.5)
        b.rect('m3', a)
        b.pin('m3', box(a.left, Y_B, a.right, Y_B + 0.5), f'in{i + 1}')
        # b: met2 down to the mx bus, via1
        bd = box(x + B_X[0], BUS_Y[0], x + B_X[1], VSS_Y[0] + 0.5)
        b.rect('m2', bd)
        b.via('via1', box(bd.left, BUS_Y[0], bd.right, BUS_Y[1]), enc=(0.055, 0.085))
        # rails across the gap to the next cell (or on to Rs): VDD met1-3, VSS met1
        if i < N - 1:
            g = box(x + TG_R - 0.1, VDD_Y[0], x + PX + 0.1, VDD_Y[1])
            b.stack(g, 'm1', 'm3')
            b.rect('m1', box(x + TG_R - 0.1, VSS_Y[0], x + PX - 0.15, VSS_Y[1]))

    # Rs: serpentine of NSEG segments in a p-tap ring standing on the VSS rail
    r = PolyRes(b, RS_L, NSEG)
    m, grw = 0.6, 0.4
    rx = (N - 1) * PX + EN_X[1] + 0.8 + grw + m        # ring clear of the last en column / nwell
    inner_y0 = VSS_Y[1] - 0.05                          # ring bottom overlaps the rail's met1
    r.place(rx + (r._poly.left - r._bbox.left), inner_y0 + m + (r._poly.bottom - r._bbox.bottom))
    inner = box(r.bbox.left - m, inner_y0, r.bbox.right + m, r.bbox.top + m)
    assert inner.top + grw < VDD_Y[0] - 0.5, inner
    outer = ring(b, inner, 'p', grw)
    X_R = outer.right + 0.8

    # rails from the last cell to the east edge
    x4 = (N - 1) * PX
    b.stack(box(x4 + TG_R - 0.1, VDD_Y[0], X_R, VDD_Y[1]), 'm1', 'm3')
    b.rect('m1', box(x4 + TG_R - 0.1, VSS_Y[0], X_R, VSS_Y[1]))

    # mx: bus from cell 1's b to under Rs's first head, met2 up across the rail into the ring
    h0, h1 = r.ends
    hx = h0.center().x
    bus = box(B_X[0], BUS_Y[0], hx + 0.2, BUS_Y[1])
    b.rect('m1', bus)
    b.label('m1', bus, 'mx')
    up = box(hx - 0.15, BUS_Y[0], hx + 0.15, h0.top)
    b.rect('m2', up)
    b.via('via1', box(up.left, BUS_Y[0], up.right, BUS_Y[1]), enc=(0.055, 0.085))
    b.via('via1', box(h0.left, h0.bottom, h0.right, h0.top), enc=(0.055, 0.085))

    # out: Rs's last head (top), via1, met2 up, via2, met3 east to the pin
    ox = h1.center().x
    oy = h1.top + 0.8
    b.via('via1', box(h1.left, h1.bottom, h1.right, h1.top), enc=(0.055, 0.085))
    b.rect('m2', box(ox - 0.2, h1.bottom, ox + 0.2, oy + 0.5))
    b.via('via2', box(ox - 0.2, oy, ox + 0.2, oy + 0.5), enc=(0.1, 0.1))
    o = box(ox - 0.2, oy, X_R, oy + 0.5)
    b.rect('m3', o)
    b.pin('m3', box(X_R - 0.5, oy, X_R, oy + 0.5), 'out')

    b.pin('m3', box(TG_L + 0.75, VDD_Y[0], TG_L + 1.75, VDD_Y[1]), 'VDD')
    b.pin('m1', box(X_R - 1.0, VSS_Y[0], X_R, VSS_Y[1]), 'VSS')
    for k, ln in enumerate(r.links, 1):
        b.label('m1', ln, f'rs{k}')
    print(f'dbg_mux: {N} x dbg_tg at {PX} um; Rs {NSEG} x {r.lseg} um (L {RS_L:.2f}); block '
          f'{X_R - TG_L:.2f} x {VDD_Y[1] - Y_B:.2f} um')
    return b


if __name__ == '__main__':
    b = make()
    b.flare(small=True)
    b.write(os.path.join(REPO, 'layout', 'dbg_mux.gds'))
    write_ref('dbg_mux', 'dbg_mux', dict(wn=2, wp=4))
