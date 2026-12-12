# tx_cml layout: CML TX driver (xschem/gen/serdes_tx.py:tx_cml), assembled from parts (compose.py).
# The current path (up to 8 mA) is one column, each part over the one it feeds:
#   loads   12 x 1.2 k high_po 1p41 in parallel (6 to outn, 6 to outp) under a VDD bar
#   M1, M2  the output pair (W 40 each, 5 fingers): drains (outn / outp) on wide bands, sources on cs
#   St0, Stb, St1   the tail switches (sw0e, en, sw1e) from cs to their legs tl0 / tlb / tl1
#   Mt0, Mtb, Mt1   the tail mirrors (vbt; 1 : 3 : 2 units) from the legs to VSS
# Each is a power device (compose.power_dev_part): multi-finger, drain and source strips landing on
# separate met2 + met3 bands. West of the column one rows block holds the rest: the predrivers
# (tc inv_2 -> inv_8 each side), the enable gates (tc and2_1 x 2) and the tail bias (Mr, Mx, Sx, Mpx / Mpy
# low-Vt, Mnt). The router joins the parts: the high-current nets 2 - 2.5 um wide.
#   Co0, Co1   the 1 pF edge cap across outp / outn (xschem/gen/serdes_tx.py COUT): two 0.5 pF MIMs in
#              anti-parallel (Co0 top plate outn, Co1 top plate outp) side by side west of the loads, above the
#              rows block (free area: the block keeps its outline); joined to outp / outn as 0.6 um branches off the
#              2 um load-to-drain trunks (compose.Compose.route branch)
# Pins: d, db, en, sw0, sw1, iref west (the rows); outp / outn (the load bars); VDD / VSS.
# Output pair: 10 fingers of 4 um each side (was 5 of 8). Each S/D strip carries the current of the two fingers
# next to it on a 0.3 um met1 strip (the pcell's pitch limits its width): with 5 fingers the whole 8 mA tail
# (TX_SWING 3, the pair switched to one side) put 1.56 mA on one strip, 1.86 x the met1 DC EM limit (2.8 mA / um at
# 90 C, sky130_facts); with 10 the strips stay under it and the worst segment in the block is the VDD bar
# (layout/viz power.py: an .op of the extraction, docs/modules/layout/tx_cml.md).
# Run: tools/osic klayout -b -r layout/gen/tx_cml.py   (from analog/)
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lay import Block, REPO, write_ref             # noqa: E402
from rows import Net                               # noqa: E402
from autorows import mosfets, make_devs            # noqa: E402
from compose import Compose, rows_part, power_dev_part, load_part, mim_part   # noqa: E402

# Common-centroid split power devices: (orig_inst, nf, total_nf, column_row)
# Row 0 (mirrors): Mt1a(5) | Mtba(7) | Mt0(5) | Mtbb(8) | Mt1b(5) -> centroid & well-edge matched
# Row 1 (switches): St1a(2) | Stba(4) | St0(3) | Stbb(4) | St1b(3)
# Row 2 (pair, ABBA): M1a(5) | M2a(5) | M2b(5) | M1b(5)
POWER_SPEC = [
    ('XMtba', 'XMtb', 7, 14, 0), ('XMt1a', 'XMt1', 5, 10, 0), ('XMt0', 'XMt0', 5, 5, 0),
    ('XMt1b', 'XMt1', 5, 10, 0), ('XMtbb', 'XMtb', 7, 14, 0),
    ('XSt1a', 'XSt1', 2, 4, 1), ('XStba', 'XStb', 4, 8, 1), ('XSt0', 'XSt0', 3, 3, 1),
    ('XStbb', 'XStb', 4, 8, 1), ('XSt1b', 'XSt1', 2, 4, 1),
    ('XM1a', 'XM1', 5, 10, 2), ('XM2a', 'XM2', 5, 10, 2),
    ('XM2b', 'XM2', 5, 10, 2), ('XM1b', 'XM1', 5, 10, 2),
]
POWER_ORIG = {orig for _, orig, _, _, _ in POWER_SPEC}
# Common-centroid interdigitated load pattern: n,p,p,n,n,p,p,n,n,p,p,n (0.0 um centroid offset, 2nd-order gradient cancellation)
LOAD_PAT = ['outn', 'outp', 'outp', 'outn', 'outn', 'outp', 'outp', 'outn', 'outn', 'outp', 'outp', 'outn']
LOADS = ['XRn0', 'XRp0', 'XRp1', 'XRn1', 'XRn2', 'XRp2', 'XRp3', 'XRn3', 'XRn4', 'XRp4', 'XRp5', 'XRn5']
GATES = [f'x{c}{k}' for c in 'ab' for k in (0, 1)] + ['xe0', 'xe1']
# Interleave predriver stages (xa0/xa1 adjacent, xb0/xb1 adjacent) so d/db and gp/gn have matched x-spans
P_ORDER = ['XMpx', 'XMpy'] + [f'{e}.{d}' for e in ('xe0', 'xe1') for d in ('XMpa', 'XMpb', 'XMpx')] + \
          [f'{c}.XMp' for c in ('xa0', 'xa1', 'xb0', 'xb1')]
N_ORDER = ['XMr', 'XMx', 'XSx', 'XMnt'] + [f'{e}.{d}' for e in ('xe0', 'xe1') for d in ('XMna', 'XMnb', 'XMnx')] + \
          [f'{c}.XMn' for c in ('xa0', 'xa1', 'xb0', 'xb1')]
WEST = ['d', 'db', 'en', 'sw0', 'sw1', 'iref']
WIDE = {'cs': 2.0, 'outp': 2.0, 'outn': 2.0, 'tl0': 1.5, 'tlb': 2.0, 'tl1': 1.5, 'VDD': 3.0, 'VSS': 3.0}
GAP = 3.0
COL_GAP = 6.0                      # rows to power column (wide enough for VDD/VSS/gp/gn/vbt)
COUT = 1e-12                       # xschem/gen/serdes_tx.py P['cout'], split in two MIMs
# matched groups (layout/viz/matching.py)
GROUPS = [
    dict(name='output pair M1 / M2', type='pair', members={'M1': ['XM1a', 'XM1b'], 'M2': ['XM2a', 'XM2b']}),
    dict(name='tail mirror Mt0 : Mtb : Mt1 (1 : 3 : 2)', type='ratio',
         members={'Mtb': ['XMtba', 'XMtbb'], 'Mt0': ['XMt0'], 'Mt1': ['XMt1a', 'XMt1b']}),
    dict(name='tail switches St0 : Stb : St1', type='ratio',
         members={'Stb': ['XStba', 'XStbb'], 'St0': ['XSt0'], 'St1': ['XSt1a', 'XSt1b']}),
    dict(name='loads outn / outp (6 + 6 x 1.2 k)', type='pair',
         members={'Rn0..5 (outn)': [f'XRn{k}' for k in range(6)], 'Rp0..5 (outp)': [f'XRp{k}' for k in range(6)]}),
]


def make():
    write_ref('tx_cml', 'tx_cml', {})
    devs = mosfets(os.path.join(REPO, 'layout', 'ref', 'tx_cml.spice'), 'tx_cml')
    assert set(devs) == set(P_ORDER) | set(N_ORDER) | POWER_ORIG, sorted(set(devs) ^ (set(P_ORDER) | set(N_ORDER) | POWER_ORIG))
    C = Compose('tx_cml')
    ly = C.ly
    pw = {nm: power_dev_part(ly, f'tx_cml_{nm[1:]}', devs[orig]['kind'],
                             devs[orig]['W'] * devs[orig]['m'] * nf / tot, devs[orig]['L'],
                             nf, devs[orig]['d'], devs[orig]['g'], devs[orig]['s'], dev=nm)
          for nm, orig, nf, tot, _ in POWER_SPEC}
    loads = load_part(ly, 'tx_cml_loads', None, 'VDD', 1200.0, bar=2.2, names=LOADS,
                      pattern=LOAD_PAT, top_bar=4.0, top_m4=True)
    outside = {'gp', 'gn', 'sw0e', 'sw1e', 'en', 'vbt'}
    rb = Block('tx_cml_rows', ly)
    P = [d for n in P_ORDER for d in make_devs(rb, devs[n], nfmax=6.0, compact=True)]
    for d in P:
        d.xmin = 0
    N = [d for n in N_ORDER for d in make_devs(rb, devs[n], nfmax=6.0, compact=True)]
    nets = {}
    for d in P + N:
        for r in [x for x in d.roles if x not in ('R', 'D', None)] + ([d.drain] if d.drain else []) + [g for g, _ in d.gates]:
            nets.setdefault(r, Net(track=0.8) if r in outside else Net())
    for n in WEST:
        nets[n] = Net(io='L', track=0.8) if n in outside else Net(io='L')
    rows = rows_part(rb, P, N, nets, pairs=[('d', 'db'), ('gp', 'gn')], center_pairs=True)
    r0 = C.place('rows', rows, 2.0, 2.0)
    co0 = mim_part(ly, 'tx_cml_Co0', 'outn', 'outp', COUT / 2)
    co1 = mim_part(ly, 'tx_cml_Co1', 'outp', 'outn', COUT / 2)
    wc, hc = co0.cell.dbbox().width(), co0.cell.dbbox().height()
    # the current column east of the rows / edge-cap pair, bottom up (tighter GAP = 3.5 um shortens high-current trunks)
    x0 = max(r0.right + COL_GAP, 2.0 + 2 * wc + 2 * GAP)
    y = 2.0
    colw = 0
    for row in range(3):
        x, h = x0, 0
        for nm, _, _, _, rr in POWER_SPEC:
            if rr != row:
                continue
            bb = C.place(nm, pw[nm], x, y)
            x, h = bb.right + (1.6 if row == 0 else GAP), max(h, bb.height())
        colw = max(colw, x - x0)
        y += h + GAP
    lb = C.place('loads', loads, x0, y)
    # the edge cap west of the loads, over the (empty) area above the rows block, top-aligned with the loads so the
    # block keeps its outline: Co0 (top plate outn), Co1 (top plate outp), anti-parallel, each output seeing one top
    # and one bottom plate
    assert lb.top - hc > r0.top + 2.0, (lb.top - hc, r0.top)
    C.place('Co1', co1, x0 - GAP - wc, lb.top - hc)
    C.place('Co0', co0, x0 - 2 * GAP - 2 * wc, lb.top - hc)
    # Route bias (vbt) before fast predriver outputs (gp / gn), and keep gp / gn away from vbt / iref
    order = ['cs', 'outp', 'outn', 'tl0', 'tlb', 'tl1', 'vbt', 'gp', 'gn', 'sw0e', 'sw1e', 'en', 'VSS', 'VDD']
    C.route(order, w=WIDE, layers={n: ['m3', 'm4'] for n in WIDE}, branch=('Co0', 'Co1'),
            avoid={'gp': ['vbt', 'iref'], 'gn': ['vbt', 'iref']}, avoid_dist=2.0,
            follow={'gn': 'gp'}, match=[('gp', 'gn', 1.0), ('outp', 'outn', 1.0)])
    for n in WEST:
        C.pin('rows', n)
    C.pin('loads', 'outp')
    C.pin('loads', 'outn')
    C.pin('loads', 'VDD')
    C.pin('XMt0', 'VSS')
    C.b.meta['groups'] = GROUPS
    bb = C.b.cell.dbbox()
    print(f'tx_cml: block {bb.width():.2f} x {bb.height():.2f} um')
    return C.b


if __name__ == '__main__':
    b = make()
    b.dedupe_cuts()
    b.write(os.path.join(REPO, 'layout', 'tx_cml.gds'))
