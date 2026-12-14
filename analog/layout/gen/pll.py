# pll layout: the five PLL blocks (xschem/gen/pll.py:pll) placed and routed with compose.py.
# Compact 3-row stack (~154 x 136 um, -94 um narrower in X than the old 248 x 100 um 2-row layout,
# freeing contiguous east-side tile area while keeping all five blocks' signal paths short):
#   Row 1 (bottom): pll_pfd (west) + pll_cp (east of PFD, up/dn 6 um hops); width ~145 um.
#   Row 2 (middle): pll_lf (west, over PFD + CP west) + pll_div (east, 20 um from LF, under VCO ph0).
#   Row 3 (top):    pll_vco (full width ~146 um; west pins face the digital macro, ph0 above div).
# Routing: vctrl routed before clocks with avoid against ph0/fb/rst_n/up/dn; supplies 0.8 um.
# Pins on the block pins they join: iref_vco / en / trim* / vctrl / ph* (pll_vco), ref / rst_n / fb
# (pll_pfd), VDD / VSS (pll_cp's rails); iref_cp / isel* on the west edge (routed out from pll_cp).
# Run: tools/osic klayout -b -r layout/gen/pll.py   (from analog/; the five block GDS must exist)
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lay import REPO, Block, box, write_ref    # noqa: E402
from compose import Compose, GdsPart           # noqa: E402

M = 2.6          # margin round the blocks (even 0.2 um grid so cp's west tracks stay centred on grid)
GAP = 8.0        # between PFD and CP (short up / dn + CP west-edge escapes)
ROWGAP = 4.6     # between Row 1 (PFD+CP) and Row 2 (LF+DIV)
ROWGAP_LF_VCO = 10.2  # >= 10 um isolation between pll_lf (high-Z vctrl/vz) and pll_vco (240 MHz ring)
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
# wires): routed out to pins on the PLL's west edge, in the gap above PFD, so the tile can reach them
ESCAPE = ['iref_cp', 'isel1', 'isel2', 'isel0']          # top to bottom, as on pll_cp's west edge
CLOCKS = ['ph0', 'fb', 'rst_n']
NETS = ['up', 'dn', 'upb', 'dnb'] + ESCAPE + ['vctrl'] + CLOCKS + ['VSS', 'VDD']


def make():
    write_ref('pll', 'pll', {}, drop=r'^C[whf]')                # (the VCO's wiring-estimate caps: ring, rails)
    C = Compose('pll')
    p = {k: GdsPart(C.ly, os.path.join(REPO, 'layout', f'pll_{k}.gds')) for k in PINS}
    bb = {k: v.cell.dbbox() for k, v in p.items()}
    # Row 1 (bottom): PFD + CP
    y0 = M
    pfd = C.place('pfd', p['pfd'], M, y0 + (bb['cp'].height() - bb['pfd'].height()) / 2, PINS['pfd'])
    # +0.05: pll_cp's west channel tracks (0.8 um pitch, 0.3 um apart) then sit centred on the router's
    # 0.2 um grid, so a via pad as wide as a track can land on the middle ones
    cp = C.place('cp', p['cp'], pfd.right + GAP, y0 + 0.05, PINS['cp'])
    # Row 2 (middle): LF (west) + DIV (east, well clear of LF, under VCO ph0)
    y1 = cp.top + ROWGAP
    lf = C.place('lf', p['lf'], M, y1, PINS['lf'])
    div = C.place('div', p['div'], max(lf.right + 16.0, cp.right - bb['div'].width()),
                  y1 + (bb['lf'].height() - bb['div'].height()) / 2, PINS['div'])
    # Row 3 (top): VCO (full width, aligned west so its control pins face the digital macro)
    y2 = lf.top + ROWGAP_LF_VCO
    C.place('vco', p['vco'], M, y2, PINS['vco'])
    io = Block('pll_io', C.ly)
    for k, n in enumerate(ESCAPE):
        bx = box(0, 1.6 * (len(ESCAPE) - 1 - k), 1.0, 1.6 * (len(ESCAPE) - 1 - k) + 0.6)
        io.rect('m3', bx)
        io.label('m3', bx, n)
    C.place('io', io, 0.4, pfd.top + 2.0, {n: n for n in ESCAPE})
    # Keep digital clocks (fb, rst_n, ph0) completely off the loop filter (vz MOS-cap array)
    lf_zone = [(lf.left - 1.0, lf.bottom - 1.0, lf.right + 1.0, lf.top + 1.0, None, 50.0)]
    C.route(NETS, w={'VDD': 0.8, 'VSS': 0.8, 'vctrl': 0.6},
            avoid={n: ['vctrl'] for n in CLOCKS}, avoid_dist=2.0,
            zones={n: lf_zone for n in CLOCKS},
            follow={'dn': 'up', 'dnb': 'upb'},
            match=[('up', 'dn', 1.0), ('upb', 'dnb', 1.0)], margin=10)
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
