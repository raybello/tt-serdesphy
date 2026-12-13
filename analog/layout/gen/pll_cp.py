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
# Round 3 (matching, SERDESPHY-8): the up mirror as ABBA halves (Mpd : Mpo offset 15 -> 0 um), now right after the
#   up switches (pu 36 -> 28 fF); the DAC legs as a unit array symmetric about Mnr (20 / 23 -> 6.6 um); the
#   current-steering pairs Msu / Msud and Msd / Msdd as the matched groups (the old 'Msu vs Msd' paired a PMOS
#   with an NMOS). Channel: up / dn / upb / dnb nested and centred (each control net's stub as long as its twin's:
#   ΔC up / dn 34 -> < 6 %), pdn on the bottom track next to its row (it sat on the top one: 125 um of stubs), then
#   run on east (PDN_EXT) to pu's length and within 10 % of its C (ΔL 13.7 -> 2 um). Static phase offset: equal
#   pu / pdn C is not the optimum (pu and pdn swing on opposite rails): pdn 33 fF gave 56 ps, 11.6 fF 26 ps, so the
#   run-on stops at the 10 % C band (pdn ~25 fF).
# Run: tools/osic klayout -b -r layout/gen/pll_cp.py   (from analog/)
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lay import Block, REPO, box, write_ref     # noqa: E402
from rows import Net, build                     # noqa: E402
from autorows import mosfets, make_devs         # noqa: E402

# split devices: (schematic device) -> its two parallel halves (LVS merges them back). The up mirror as ABBA
# (Mpo Mpd Mpd Mpo: one centroid, was 15 um apart; Mpd Mpo Mpd leaves the channel no track order); the multi-unit DAC legs (W 4 / L 2 units) mirror-symmetric
# about the reference Mnr, the single-unit legs right beside it (was: one leg per slot, up to 23 um off Mnr)
SPLIT = {'XMpo': ('XMpoa', 'XMpob'), 'XMpd': ('XMpda', 'XMpdb'),
         'XMd1': ('XMd1a', 'XMd1b'), 'XMd2': ('XMd2a', 'XMd2b'), 'XMr1': ('XMr1a', 'XMr1b'), 'XMr2': ('XMr2a', 'XMr2b')}
P_ORDER = ['XMsu', 'XMsud', 'XMpoa', 'XMpda', 'XMpdb', 'XMpob', 'XMbpd', 'XMbpt', 'XMbp1', 'XMbp2', 'XMbn3', 'XMbn4']
# the code / up-down switches first, next to the west control pins: their gates are tiny (W 1 / L 0.15),
# so long control tracks would break the antenna ratio (met3 400:1); their source / drain nets (diffusion
# both ends) may run any length
# Down switches Msd / Msdd at the west edge (with Msu / Msud at xmin=3.90) so up/dn and upb/dnb have short,
# matched tracks; code switches follow; up-ref (Mr*) and down (Md*) DAC legs interleaved symmetrically around Mnr.
N_ORDER = ['XMsd', 'XMsdd', 'XSrb', 'XSr0', 'XSr1', 'XSr2', 'XSdb', 'XSd0', 'XSd1', 'XSd2',
           'XMbpl', 'XMbp3', 'XMbp4',
           'XMd2a', 'XMr2a', 'XMd1a', 'XMr1a', 'XMr0', 'XMdb', 'XMnr', 'XMrb', 'XMd0', 'XMr1b', 'XMd1b', 'XMr2b',
           'XMd2b',
           'XMbn1', 'XMbn2', 'XMbnt', 'XMcdum']
DAC_LEGS = {'XMnr', 'XMrb', 'XMr0', 'XMr1a', 'XMr1b', 'XMr2a', 'XMr2b', 'XMdb', 'XMd0', 'XMd1a', 'XMd1b', 'XMd2a',
            'XMd2b'}
WEST = ['iref', 'isel0', 'isel1', 'isel2', 'up', 'upb', 'dn', 'dnb']
EAST = ['out']
RAIL_H = 2.0
# pdn's bottom track runs on this far east past its last stub: length (Mpo's 10.7 um drain strips give pu ~70 um
# more metal) and C matched to pu within the 10 % band, no further (more pdn C shifts the static phase offset up)
PDN_EXT = 74.0
MPO_X = 10.0        # the up mirror's west edge: just past Msu / Msud
OUT_W = 1.5         # the out riser (CP output, uA): narrower than the 3 um default, room for pdn's track
# matched groups (layout/viz/matching.py): the up / down current paths must match for a small static phase offset
GROUPS = [
    dict(name='up mirror Mpd : Mpo', type='mirror', members={'Mpd (ref)': ['XMpda', 'XMpdb'], 'Mpo': ['XMpoa', 'XMpob']}),
    dict(name='iref mirror: down legs', type='ratio',
         members={'Mnr (ref)': ['XMnr'], 'Mdb': ['XMdb'], 'Md0': ['XMd0'], 'Md1': ['XMd1a', 'XMd1b'],
                  'Md2': ['XMd2a', 'XMd2b']}),
    dict(name='iref mirror: up-reference legs', type='ratio',
         members={'Mnr (ref)': ['XMnr'], 'Mrb': ['XMrb'], 'Mr0': ['XMr0'], 'Mr1': ['XMr1a', 'XMr1b'],
                  'Mr2': ['XMr2a', 'XMr2b']}),
    dict(name='down vs up-reference legs', type='pair',
         members={'down Md*': ['XMdb', 'XMd0', 'XMd1a', 'XMd1b', 'XMd2a', 'XMd2b'],
                  'up-ref Mr*': ['XMrb', 'XMr0', 'XMr1a', 'XMr1b', 'XMr2a', 'XMr2b']}),
    # the current-steering pairs (each switch against its dummy-side twin, same type and row): the old
    # 'up / down switches' group paired the PMOS Msu with the NMOS Msd, which no placement can match (different
    # rows, wells and Vt gradients)
    dict(name='up steering pair Msu / Msud', type='pair', members={'Msu': ['XMsu'], 'Msud': ['XMsud']}),
    dict(name='down steering pair Msd / Msdd', type='pair', members={'Msd': ['XMsd'], 'Msdd': ['XMsdd']}),
    dict(name='P-buffer pair Mbp1 / Mbp2', type='pair', members={'Mbp1': ['XMbp1'], 'Mbp2': ['XMbp2']}),
    dict(name='N-buffer pair Mbn1 / Mbn2', type='pair', members={'Mbn1': ['XMbn1'], 'Mbn2': ['XMbn2']}),
]


def make():
    write_ref('pll_cp', 'pll_cp', {})
    devs = mosfets(os.path.join(REPO, 'layout', 'ref', 'pll_cp.spice'), 'pll_cp')
    for n, halves in SPLIT.items():
        dv = devs.pop(n)
        part = dict(m=dv['m'] // 2) if dv['m'] % 2 == 0 else dict(W=dv['W'] / 2)
        for h in halves:
            devs[h] = dict(dv, name=h, **part)
    assert set(devs) == set(P_ORDER) | set(N_ORDER), set(devs) ^ (set(P_ORDER) | set(N_ORDER))
    b = Block('pll_cp')
    # Fold non-DAC-leg bias/buffer devices (nfmax=12.0, compact=True) to compact width while keeping DAC_LEGS at
    # exact w=4 um (protects 7.0% min-current PVT margin). Offset XMsu to xmin=3.90 past XMsd/XMsdd to avoid
    # vertical stub cycles when pairing ('up','dn') and ('upb','dnb').
    P = [d for n in P_ORDER for d in make_devs(b, devs[n], nfmax=12.0, compact=True, xmin=0)]
    for i, d in enumerate(P):
        d.xmin = 3.90 if i == 0 else (MPO_X if d.f.name == 'XMpoa' else 0)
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
    build(b, P, N, nets, rail_h=RAIL_H, out_w=OUT_W, pairs=[('up', 'dn'), ('upb', 'dnb')], center_pairs=True, last=('pdn',),
          nest_pairs=True, center_frac=0.55,
          extend={'pdn': PDN_EXT})   # pu / upb / up / dn / dnb / pdn: each net's stub as long as its twin's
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
    b.dedupe_cuts()                      # a P and an N stub of one net side by side: one via array is enough
    b.flare()
    b.write(os.path.join(REPO, 'layout', 'pll_cp.gds'))
