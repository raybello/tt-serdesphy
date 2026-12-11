# pll_cp layout: charge pump (xschem/gen/pll.py:pll_cp), one rows.py block from the schematic's devices
# (autorows: folded to <= 8 um fingers, strip roles from the nets).
# PMOS row (VDD rail, top), in signal order: the P-side tracking buffer's tail bias Mbpd / Mbpt and pair
#   Mbp1 / Mbp2; the up mirror Mpd (diode, pr) next to its output Mpo (pu); the up switches Msu / Msud;
#   the N-side buffer's low-Vt loads Mbn3 / Mbn4.
# NMOS row (VSS rail, bottom): the code switches (Srb / Sr0-2 into pr, Sdb / Sd0-2 into pdn) and the down
#   switches Msd / Msdd at the west end, by the control pins (antenna); the P-buffer's bias leg Mbpl and
#   loads Mbp3 / Mbp4; the up-reference legs Mrb / Mr0-2; the iref diode Mnr; the down legs Md2..Mdb; the
#   N-side buffer pair Mbn1 / Mbn2 and its tail Mbnt; the vdum MOS cap Mcdum.
# Channel: every signal net on met3 tracks; inputs (iref, isel*, up/upb/dn/dnb) to the west edge, out to
# the east edge. The always-on code switches (Srb, Sdb) have their gates on VDD: a channel net 'VDD' that
# leaves the west end and climbs to the VDD rail on met3.
# Layout notes (layout/viz, docs/modules/layout/pll_cp.md). The sensitivity tornado (extracted, tt, out 0.9 V):
# the static phase offset moves most with the switch-side nodes pu / pdn (their C removed: 16.7 -> 4.8 ps) and
# the control nets (up+dn, upb+dnb: tens of ps, in opposite directions). pu is 36 fF (Mpo at the east end, its
# switches at the west) against pdn's 13 fF. Tried and rejected:
#   - Mpo / Mpd moved west next to Msu / Msud: pu 36 -> 23 fF, out 74 -> 64 fF; the offset at 0.9 V 16.7 -> 0.6 ps,
#     but the whole offset-vs-vctrl curve only shifts (its slope is the circuit's: 18 ps even in the schematic),
#     so the spec's worst case over 0.5-1.3 V got worse: 31.7 -> 34.9 ps (at 0.5 V).
#   - the same plus C on pdn (6 / 12 fF, to balance pu): the wrong way, 37.5 / 40.1 ps.
#   - Mpo / Mpd mid-row (after Mbpd / Mbpt): pu still 35 fF (beside the ld* tracks), out-pr 10 fF: no gain.
# Placing the up mirror trims the curve's centre, not its slope; the order below stays.
# Run: tools/osic klayout -b -r layout/gen/pll_cp.py   (from analog/)
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lay import Block, REPO, box, write_ref     # noqa: E402
from rows import Net, build                     # noqa: E402
from autorows import mosfets, make_devs         # noqa: E402

P_ORDER = ['XMsu', 'XMsud', 'XMbpd', 'XMbpt', 'XMbp1', 'XMbp2', 'XMpd', 'XMpo', 'XMbn3', 'XMbn4']
# the code / up-down switches first, next to the west control pins: their gates are tiny (W 1 / L 0.15),
# so long control tracks would break the antenna ratio (met3 400:1); their source / drain nets (diffusion
# both ends) may run any length
# Down switches Msd / Msdd at the west edge (with Msu / Msud at xmin=3.90) so up/dn and upb/dnb have short,
# matched tracks; code switches follow; up-ref (Mr*) and down (Md*) DAC legs interleaved symmetrically around Mnr.
N_ORDER = ['XMsd', 'XMsdd', 'XSrb', 'XSr0', 'XSr1', 'XSr2', 'XSdb', 'XSd0', 'XSd1', 'XSd2',
           'XMbpl', 'XMbp3', 'XMbp4',
           'XMrb', 'XMdb', 'XMr1', 'XMd2', 'XMnr', 'XMr2', 'XMd1', 'XMd0', 'XMr0',
           'XMbn1', 'XMbn2', 'XMbnt', 'XMcdum']
DAC_LEGS = {'XMnr', 'XMrb', 'XMr0', 'XMr1', 'XMr2', 'XMdb', 'XMd0', 'XMd1', 'XMd2'}
WEST = ['iref', 'isel0', 'isel1', 'isel2', 'up', 'upb', 'dn', 'dnb']
EAST = ['out']
RAIL_H = 2.0
# matched groups (layout/viz/matching.py): the up / down current paths must match for a small static phase offset
GROUPS = [
    dict(name='up mirror Mpd : Mpo', type='mirror', members={'Mpd (ref)': ['XMpd'], 'Mpo': ['XMpo']}),
    dict(name='iref mirror: down legs', type='ratio',
         members={'Mnr (ref)': ['XMnr'], 'Mdb': ['XMdb'], 'Md0': ['XMd0'], 'Md1': ['XMd1'], 'Md2': ['XMd2']}),
    dict(name='iref mirror: up-reference legs', type='ratio',
         members={'Mnr (ref)': ['XMnr'], 'Mrb': ['XMrb'], 'Mr0': ['XMr0'], 'Mr1': ['XMr1'], 'Mr2': ['XMr2']}),
    dict(name='down vs up-reference legs', type='pair',
         members={'down Md*': ['XMdb', 'XMd0', 'XMd1', 'XMd2'], 'up-ref Mr*': ['XMrb', 'XMr0', 'XMr1', 'XMr2']}),
    dict(name='up / down switches', type='pair', members={'Msu': ['XMsu'], 'Msd': ['XMsd']}),
    dict(name='P-buffer pair Mbp1 / Mbp2', type='pair', members={'Mbp1': ['XMbp1'], 'Mbp2': ['XMbp2']}),
    dict(name='N-buffer pair Mbn1 / Mbn2', type='pair', members={'Mbn1': ['XMbn1'], 'Mbn2': ['XMbn2']}),
]


def make():
    write_ref('pll_cp', 'pll_cp', {})
    devs = mosfets(os.path.join(REPO, 'layout', 'ref', 'pll_cp.spice'), 'pll_cp')
    assert set(devs) == set(P_ORDER) | set(N_ORDER), set(devs) ^ (set(P_ORDER) | set(N_ORDER))
    b = Block('pll_cp')
    # Fold non-DAC-leg bias/buffer devices (nfmax=12.0, compact=True) to compact width while keeping DAC_LEGS at
    # exact w=4 um (protects 7.0% min-current PVT margin). Offset XMsu to xmin=3.90 past XMsd/XMsdd to avoid
    # vertical stub cycles when pairing ('up','dn') and ('upb','dnb').
    P = [d for n in P_ORDER for d in make_devs(b, devs[n], nfmax=12.0, compact=True, xmin=0)]
    for i, d in enumerate(P):
        d.xmin = 3.90 if i == 0 else 0
    N = [d for n in N_ORDER for d in make_devs(b, devs[n], nfmax=8.0 if n in DAC_LEGS else 12.0,
                                               compact=n not in DAC_LEGS)]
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
    nets['VDD'] = Net(io='L', pin=False)
    build(b, P, N, nets, rail_h=RAIL_H, pairs=[('up', 'dn'), ('upb', 'dnb')], center_pairs=True)
    b.meta['groups'] = GROUPS
    rw = b.rows
    # 'VDD' gate track: west past the rings, up to the VDD rail on met3
    t = rw['tracks']['VDD']
    x0, x1 = -1.2, -0.7
    b.rect('m3', box(x0, t['y0'], 0.1, t['y1']))
    b.rect('m3', box(x0, t['y0'], x1, rw['ytop'] + RAIL_H))
    b.rect('m3', box(x0, rw['ytop'], 0.1, rw['ytop'] + RAIL_H))
    bb = b.cell.dbbox()
    print(f'pll_cp: {len(P)} P / {len(N)} N devices, {len(rw["tracks"])} channel nets; '
          f'block {bb.width():.2f} x {bb.height():.2f} um')
    return b


if __name__ == '__main__':
    b = make()
    b.flare()
    b.write(os.path.join(REPO, 'layout', 'pll_cp.gds'))
