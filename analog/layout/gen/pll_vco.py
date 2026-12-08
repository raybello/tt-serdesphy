# pll_vco layout: current-starved 5-stage ring VCO with trim DAC (xschem/gen/pll_vco.py), one rows.py block
# from the schematic's devices (autorows; the tc_ inverters are drawn as their transistors) plus Rdeg.
# PMOS row (VDD rail): the bias mirror (Mpd diode, Mpu enable pull-up, Mpm to vbn), enb's inverter, then the
#   five stages in ring order: tail Mh, inverter Mip, the park pull-up Mk (stages 1, 3), the output buffers
#   (xt inv_1, xp inv_2).
# NMOS row (VSS rail): the trim / enable switches first, by their west control pins (antenna: W 1 / L 0.15
#   gates), then the reference and trim mirrors (Mr, Mb, Mt0-3), the vctrl leg Mv, vbn's diode Mnd and
#   pull-down Mpd0, enb's inverter, then the five stages (inverter Min, tail Mf, the park pull-down Mk on
#   stages 0, 2, 4, the buffers) under their PMOS halves.
# Rdeg (50 k, high_po, 7 segments) in a p-tap ring under the VSS rail: its VSS end to the ring, its sdeg end
# up to the sdeg channel track on a met4 drop (met4 crosses the rail and the NMOS row).
# Pins: iref, vctrl, en, trim0..3 west (met3); ph0..ph4 east (met3); VDD / VSS rails.
# Run: tools/osic klayout -b -r layout/gen/pll_vco.py   (from analog/)
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lay import Block, REPO, box, ring, write_ref   # noqa: E402
from rows import Net, build                         # noqa: E402
from autorows import mosfets, make_devs             # noqa: E402
from passives import PolyRes                        # noqa: E402

NST = 5
P_ORDER = ['XMpd', 'XMpu', 'XMpm', 'xenb.XMp'] + [n for j in range(NST) for n in
           [f'XMh{j}', f'XMip{j}'] + ([f'XMk{j}'] if j % 2 else []) + [f'xt{j}.XMp', f'xp{j}.XMp']]
N_ORDER = ['XSt0', 'XSt1', 'XSt2', 'XSt3', 'XSte', 'XSb', 'XSv', 'XMt0', 'XMt1', 'XMt2', 'XMt3', 'XMb', 'XMr',
           'XMv', 'XMnd', 'XMpd0', 'xenb.XMn'] + [n for j in range(NST) for n in
           [f'XMin{j}', f'XMf{j}'] + ([] if j % 2 else [f'XMk{j}']) + [f'xt{j}.XMn', f'xp{j}.XMn']]
WEST = ['iref', 'vctrl', 'en', 'trim0', 'trim1', 'trim2', 'trim3']
EAST = [f'ph{j}' for j in range(NST)]
RAIL_H = 2.0
RDEG = 50e3
NSEG = 7


def make():
    write_ref('pll_vco', 'pll_vco', {})
    devs = mosfets(os.path.join(REPO, 'layout', 'ref', 'pll_vco.spice'), 'pll_vco')
    assert set(devs) == set(P_ORDER) | set(N_ORDER), sorted(set(devs) ^ (set(P_ORDER) | set(N_ORDER)))
    b = Block('pll_vco')
    P = [d for n in P_ORDER for d in make_devs(b, devs[n])]
    for d in P:
        d.xmin = 0                      # rows pack independently
    N = [d for n in N_ORDER for d in make_devs(b, devs[n])]
    nets = {}
    for d in P + N:
        for r in d.roles:
            if r not in ('R', 'D', None):
                nets.setdefault(r, Net())
        if d.drain:
            nets.setdefault(d.drain, Net())
        for g, _ in d.gates:
            nets.setdefault(g, Net())
    for n in WEST:
        nets[n] = Net(io='L')
    for n in EAST:
        nets[n] = Net(io='R')
    build(b, P, N, nets, rail_h=RAIL_H)
    rw = b.rows

    # Rdeg under the VSS rail, centred under the sdeg track
    t = rw['tracks']['sdeg']
    x0, x1 = rw['xs']['sdeg']
    xd = (x0 + x1) / 2
    r = PolyRes(b, (RDEG - 963.0) / 995.0, NSEG, typ='sky130_fd_pr__res_high_po_0p35')
    m, grw = 0.6, 0.4
    yrail = rw['ybot'] - RAIL_H
    width = (NSEG - 1) * r.pitch + r._bbox.width()
    height = r._bbox.height()
    inner = box(xd - width / 2 - m, yrail - 0.05 - (height + 2 * m), xd + width / 2 + m, yrail + 0.05)
    r.place(inner.left + m + (r._poly.left - r._bbox.left), inner.bottom + m + (r._poly.bottom - r._bbox.bottom))
    ring(b, inner, 'p', grw)
    hv, hs = r.ends                                  # bottom of segment 0 (VSS), top of the last (sdeg)
    b.rect('m1', box(hv.left, inner.bottom - grw / 2, hv.right, hv.top))     # VSS end into the ring
    # sdeg: head -> via1/2/3 -> met4 up to the track
    hx = hs.center().x
    col = box(hx - 0.25, hs.bottom, hx + 0.25, hs.top)
    b.rect('m1', col)
    b.via('via1', col, enc=(0.055, 0.085))
    b.rect('m2', col)
    b.via('via2', col, enc=(0.04, 0.085))
    b.rect('m3', col)
    b.via('via3', col, enc=(0.065, 0.065))
    xm = min(max(hx, x0 + 0.25), x1 - 0.25)
    b.rect('m4', box(min(hx, xm) - 0.25, col.bottom, max(hx, xm) + 0.25, col.top))
    b.rect('m4', box(xm - 0.25, col.bottom, xm + 0.25, t['y1']))
    b.via('via3', box(xm - 0.25, t['y0'], xm + 0.25, t['y1']), enc=(0.065, 0.065))
    for k, ln in enumerate(r.links, 1):
        b.label('m1', ln, f'rdeg{k}')
    bb = b.cell.dbbox()
    print(f'pll_vco: {len(P)} P / {len(N)} N devices, {len(rw["tracks"])} channel nets; '
          f'block {bb.width():.2f} x {bb.height():.2f} um')
    return b


if __name__ == '__main__':
    b = make()
    b.flare()
    b.dedupe_cuts()
    b.write(os.path.join(REPO, 'layout', 'pll_vco.gds'))
