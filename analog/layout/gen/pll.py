# pll layout: the five PLL blocks (xschem/gen/pll.py:pll) placed and routed with compose.py.
# Bottom row: pll_pfd, pll_cp (its control pins face the PFD's up / dn outputs), pll_div at the east end.
# Top row: pll_lf over the PFD and the charge pump's west half, pll_vco east of it (vctrl between the
# two: the charge pump's output comes up the gap east of the pump), so vctrl stays short; the divider
# sits under the VCO's east end (ph0 down the east side to its clock), fb back west under the rows.
# Pins on the block pins they join: iref_vco / en / trim* / vctrl / ph* (pll_vco), ref / rst_n / fb
# (pll_pfd), VDD / VSS (pll_cp's rails); iref_cp / isel* on the west edge (routed out from pll_cp).
# Run: tools/osic klayout -b -r layout/gen/pll.py   (from analog/; the five block GDS must exist)
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lay import REPO, Block, box, write_ref    # noqa: E402
from compose import Compose, GdsPart           # noqa: E402

M = 6.0          # margin round the blocks (routes pass under the bottom row and round the sides)
GAP = 10.0       # between blocks in a row (pin escapes)
ROWGAP = 12.0    # between the rows (vctrl, ph0, the VCO's west pins)
POWER = {'VDD': 'VDD', 'VSS': 'VSS'}
PINS = {
    'pfd': dict(POWER, ref='ref', rst_n='rst_n', fb='fb', up='up', upb='upb', dn='dn', dnb='dnb'),
    'cp': dict(POWER, iref='iref_cp', isel0='isel0', isel1='isel1', isel2='isel2', up='up', upb='upb',
               dn='dn', dnb='dnb', out='vctrl'),
    'lf': dict(VSS='VSS', vctrl='vctrl'),
    'vco': dict(POWER, iref='iref_vco', vctrl='vctrl', en='en', **{f'trim{i}': f'trim{i}' for i in range(4)},
                **{f'ph{i}': f'ph{i}' for i in range(5)}),
    'div': dict(POWER, clk='ph0', rst_n='rst_n', fb='fb'),
}
# the charge pump's bias / select pins are mid-block (its west channel ends, between the PFD's up / dn
# wires): routed out to pins on the PLL's west edge, in the row gap, so the tile can reach them
ESCAPE = ['iref_cp', 'isel1', 'isel2', 'isel0']          # top to bottom, as on pll_cp's west edge
NETS = ESCAPE + ['up', 'upb', 'dn', 'dnb', 'vctrl', 'ph0', 'fb', 'rst_n', 'VSS', 'VDD']


def make():
    write_ref('pll', 'pll', {}, drop=r'^Cw')                    # (the VCO's wiring-estimate caps)
    C = Compose('pll')
    p = {k: GdsPart(C.ly, os.path.join(REPO, 'layout', f'pll_{k}.gds')) for k in PINS}
    bb = {k: v.cell.dbbox() for k, v in p.items()}
    # bottom row
    y0 = M
    pfd = C.place('pfd', p['pfd'], M, y0 + (bb['cp'].height() - bb['pfd'].height()) / 2, PINS['pfd'])
    # +0.05: pll_cp's west channel tracks (0.8 um pitch, 0.3 um apart) then sit centred on the router's
    # 0.2 um grid, so a via pad as wide as a track can land on the middle ones
    cp = C.place('cp', p['cp'], pfd.right + GAP, y0 + 0.05, PINS['cp'])
    # top row
    y1 = cp.top + ROWGAP
    lf = C.place('lf', p['lf'], M, y1, PINS['lf'])
    vco = C.place('vco', p['vco'], max(lf.right + GAP, cp.right + GAP - bb['vco'].width() + 40), y1, PINS['vco'])
    div = C.place('div', p['div'], vco.right - bb['div'].width(), y0, PINS['div'])
    assert div.left > cp.right + GAP - 1e-6, (div, cp)
    io = Block('pll_io', C.ly)
    for k, n in enumerate(ESCAPE):
        bx = box(0, 1.6 * (len(ESCAPE) - 1 - k), 1.0, 1.6 * (len(ESCAPE) - 1 - k) + 0.6)
        io.rect('m3', bx)
        io.label('m3', bx, n)
    C.place('io', io, 0.4, pfd.top + 2.0, {n: n for n in ESCAPE})
    C.route(NETS, w={'VDD': 0.8, 'VSS': 0.8, 'vctrl': 0.6}, margin=12)
    for inst, m in PINS.items():
        for pin, net in m.items():
            if net in ('up', 'upb', 'dn', 'dnb') or (inst, pin) in (('div', 'clk'), ('div', 'rst_n'), ('div', 'fb'),
                                                                     ('lf', 'vctrl'), ('cp', 'out')):
                continue
            if net in POWER and inst != 'cp' or net in ESCAPE:
                continue
            C.pin(inst, pin, net)
    for n in ESCAPE:
        C.pin('io', n)
    b = C.b.cell.dbbox()
    print(f'pll: block {b.width():.2f} x {b.height():.2f} um')
    return C.b


if __name__ == '__main__':
    b = make()
    b.dedupe_cuts()
    b.write(os.path.join(REPO, 'layout', 'pll.gds'))
