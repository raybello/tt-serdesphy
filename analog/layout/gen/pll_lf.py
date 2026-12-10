# pll_lf layout: PLL loop filter (xschem/gen/pll.py:pll_lf): vctrl -- R1 (18 k, xhigh_po) -- vz --
# C1 (MOS cap: 54 thin nfet units W 10 / L 4, gate vz, source/drain/body VSS) and C2 (1.1 pF MIM,
# top plate vctrl, bottom plate VSS).
# Floorplan: C1 as ROWS rows of one NF-finger nfet each (gate pads on top), stacked; each row's
# source/drain strips run down into a met1 VSS bar under it (over a p-tap stripe: latch-up) that reaches the p-tap guard ring
# around everything; the gate straps (met1 over each row's pads) join a met2 spine on the east
# side, which runs to R1's vz head. R1 (one segment) stands east of the spine inside the ring.
# C2 sits over the C1 rows (MIM is met3/met4): its met3 bottom plate reaches over the ring's west
# side and is tied to it (via1/via2 along the side); its top plate is contacted by a met4 strip
# that runs east to R1's vctrl head (via1-3 stack) and is the vctrl pin (east edge).
# Pins: vctrl (met4, east edge), VSS (met1 ring / bars; a met3 pin on the plate tie).
# Run: tools/osic klayout -b -r layout/gen/pll_lf.py   (from analog/)
import math
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lay import Block, Fet, REPO, box, snap, ring, tap_stripe, write_ref   # noqa: E402
from passives import PolyRes, mim, CAPM_ENC_M3                 # noqa: E402

R = 18e3
C2 = 1.1e-12
UNITS, UW, UL = 54, 10.0, 4.0      # as xschem/gen/pll.py (lf_c1_units, C1_W, C1_L)
ROWS = 3
NF = UNITS // ROWS
assert ROWS * NF == UNITS
MIM_F = 2.06e-15                   # xsch.MIM_F_PER_UM2
BAR_H = 0.5                        # VSS bar under each row (met1)
ROW_GAP = 0.6                      # gate strap of a row to the VSS bar of the next
GRW = 0.4


def make():
    b = Block('pll_lf')
    rows = []
    y = 0.0
    for k in range(ROWS):
        f = Fet(b, 'n', UW * NF, UL, nf=NF, gate='top', vt='', bulk='None')
        f.place(0, y + BAR_H + 0.6)
        f.commit()
        f.name, f.gnet, f.sd = f'XC1#{k}', 'vz', ['VSS'] * (NF + 1)
        rows.append(f)
        y = max(p.top for p in f.pads) + ROW_GAP
    xr = rows[0].diff.right
    inner = box(-1.2, -0.6, xr + 6.0, y + 0.4)          # ring hole: rows, the spine and R1
    outer = ring(b, inner, 'p', GRW)

    spine = box(xr + 0.6, rows[0].pads[0].bottom, xr + 1.0, max(p.top for p in rows[-1].pads))
    b.rect('m2', spine)
    b.label('m2', spine, 'vz')
    for f in rows:
        # VSS: every S/D strip down into the bar, the bar west into the ring
        yb = f.diff.bottom - 0.6
        bar = box(inner.left - GRW / 2, yb - BAR_H, f.diff.right, yb)
        b.rect('m1', bar)
        # the bar is a p-tap stripe too: no NMOS diffusion further than ~1 um from a tap (LU.2)
        tp = box(inner.left, yb - BAR_H, f.diff.right, yb)
        tap_stripe(b, tp)
        if f is rows[0]:            # p+ implant gap to the ring under it < psdm.1 (0.38): fill it
            b.rect('psdm', box(tp.left - 0.13, inner.bottom - GRW, tp.right + 0.13, tp.bottom))
        for s in f.strips:
            b.rect('m1', box(s.left, yb - 0.1, s.right, s.top))
        # gate strap over the (staggered) pads, east to the spine
        p0, p1 = min(p.bottom for p in f.pads), max(p.top for p in f.pads)
        strap = box(f.pads[0].left, p0, spine.right, p1)
        b.rect('m1', strap)
        b.via('via1', box(spine.left, p0, spine.right, p1), enc=(0.055, 0.085))

    # R1: one segment east of the spine; vz head (bottom) to the spine, vctrl head (top) up to met4
    r = PolyRes(b, R / 7379.0, 1)
    r.place(spine.right + 1.6, rows[0].diff.bottom + 1.0)
    r.meta.update(name='XR1', nets=['vz', 'vctrl'])
    hz, hv = r.heads[0]
    b.rect('m1', box(spine.left, hz.bottom, hz.right, hz.bottom + 0.4))
    b.via('via1', box(spine.left, hz.bottom, spine.right, hz.bottom + 0.4), enc=(0.055, 0.085))
    b.rect('m2', box(spine.left, hz.bottom, spine.right, spine.top))
    assert r.bbox.right < inner.right - 0.6 and r.bbox.top < inner.top, (r.bbox, inner)

    # C2 over the rows: bottom plate (met3) from over the ring's west side, tied to it
    side = snap(math.sqrt(C2 / MIM_F))
    e = CAPM_ENC_M3
    tie = box(outer.left, inner.top - 2.0 - side, outer.left + GRW, inner.top - 2.0)
    capm = box(tie.right + 0.6, tie.bottom, tie.right + 0.6 + side, tie.top)    # vias clear of capm (capm.8)
    plate = mim(b, capm)
    b.rect('m3', box(tie.left, tie.bottom, plate.left + 0.1, tie.top))          # plate over the tie
    b.rect('m2', tie)
    b.via('via1', tie, enc=(0.055, 0.085))
    b.via('via2', tie, enc=(0.04, 0.085))
    b.pin('m3', box(plate.left, plate.bottom, plate.left + 1.0, plate.bottom + 1.0), 'VSS')
    # top plate: met4 strip along the cap's top, east past the ring to the vctrl drop over R1's head
    st = box(capm.left + 0.5, capm.top - 2.0, outer.right + 1.0, capm.top - 0.5)
    b.via('via3', st & capm, enc=(0.14, 0.14))
    b.rect('m4', st)
    # vctrl head -> via1 -> met2 -> via2 -> met3 -> via3 -> the strip (a column up from the head)
    hx = hv.center().x
    col = box(hx - 0.25, hv.bottom, hx + 0.25, st.top)
    b.via('via1', box(col.left, hv.bottom, col.right, hv.top), enc=(0.055, 0.085))
    b.rect('m1', box(col.left, hv.bottom, col.right, hv.top))
    b.rect('m2', col)
    b.rect('m3', box(col.left, st.bottom, col.right, st.top))
    b.via('via2', box(col.left, st.bottom, col.right, st.top), enc=(0.04, 0.085))
    b.via('via3', box(col.left, st.bottom, col.right, st.top), enc=(0.065, 0.065))
    b.pin('m4', box(st.right - 0.6, st.bottom, st.right, st.top), 'vctrl')
    # a second VSS pin, clear of the MIM: a met2 pad hanging below the ring's south side (west end), for
    # an assembly's router (the plate pin can only be reached on met3, inside the plate's halo)
    pad = box(outer.left + 1.0, outer.bottom, outer.left + 3.0, outer.bottom + GRW)
    b.rect('m1', pad)
    b.via('via1', pad, enc=(0.085, 0.055))
    mp = box(pad.left, outer.bottom - 1.2, pad.right, pad.top)
    b.rect('m2', mp)
    b.pin('m2', box(mp.left, mp.bottom, mp.right, mp.bottom + 0.8), 'VSS')
    bb = b.cell.dbbox()
    print(f'pll_lf: C1 {ROWS} x {NF} fingers W {UW} L {UL}; C2 {side} um square; R1 {r.lseg} um; '
          f'block {bb.width():.2f} x {bb.height():.2f} um')
    return b


if __name__ == '__main__':
    b = make()
    b.flare(small=True)
    b.write(os.path.join(REPO, 'layout', 'pll_lf.gds'))
    write_ref('pll_lf', 'pll_lf', {})
