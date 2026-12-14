# pll_vco layout: current-starved 5-stage ring VCO with trim DAC (xschem/gen/pll_vco.py), assembled from parts
# with compose.py (the gates are drawn as their transistors: tc_ cells).
#   bias   one rows.py part: PMOS row (VDD) the bias mirror Mpd / Mpu / Mpm and enb's inverter; NMOS row (VSS)
#          the trim / enable switches first, by their west control pins (antenna: W 1 / L 0.15 gates), the
#          reference and trim mirrors, the vctrl leg Mv, vbn's diode Mnd / pull-down Mpd0, enb's inverter.
#   st<j>  one rows.py part per ring stage, the devices in the fewest <= 8 um fingers (autorows compact): head
#          Mh (16/0.5 as 2 fingers, gate isum), inverter Mip (2 x 8/0.15) / Min (8/0.15: signal nets both
#          sides, so parallel single fingers), foot Mf (8/0.5, gate vbn), the park device Mk, the tap buffers
#          xt (inv_1) / xp (inv_2) -> ph<j>.
#   Rdeg   43 k high_po (the V-to-I degeneration, sdeg -- VSS).
# The stages sit side by side in folded order (0, 4, 1, 3, 2) east of the bias part, so every ring node
# (stage j's output n<j+1> to stage j+1's input) joins two stages at most two slots apart: short, equal
# wiring (the ring-node capacitance sets the frequency; the first layout, one row pair with the stage
# halves misaligned, had ~40 fF per node and ran at 34 MHz).
# Routing: supplies, then the bias / static nets (QUIET), then the ring nodes, each paying extra cost within
# RING_AVOID um of the QUIET nets (compose.Compose.route avoid). Alphabetical order used to route n0..n4 before
# vbn / vctrl existed, and n1 picked up 2.8 fF to en, n2 2.2 fF to isum: ring-node C spread 20.7 % (20.5 .. 25.3 fF),
# now 15.8 % (n1-en 1.0, n2-isum 1.4 fF; layout/viz, docs/modules/layout/pll_vco.md). The rest of the spread is the
# folded order: n0 / n3 join stages one slot apart, n1 / n2 / n4 two; padding the short ones would cost supply
# current, the VCO's tightest spec.
# Floorplan (compact, -28 % area: 147 x 33 um vs 146 x 46 um): bias part built tight (rows.build tight: its
# 4 PMOS sit at the west end, freeing x = 12..78 over the channel), Rdeg placed in that freed space right over
# the bias channel (keeping sdeg short and completely off the 5 ring stages), and the 5 folded stages east of
# bias, all bottom-aligned.
# Round 3 (matching, SERDESPHY-9): the stage current sources (heads Mh, feet Mf) left the stages for one 'bank'
# part between bias and stages, each as two halves mirrored about the bank's middle (common centroid: offset
# 28.7 -> 0 um); the virtual rails h / f are routed to the stages (quiet nets, length-matched). The trim DAC on one
# centroid line about Mr at the bias part's west end, under its PMOS (one well-distance regime: 3.8 -> 0 um). The
# stages on fixed device columns (one outline whatever row the park device is in: ph C 4.6 .. 7.4 -> 5.0 .. 5.4 fF
# with the taps ending at their buffer and width trims on the lightest), ring nodes steered onto met4 over the
# other stages (n C spread 18 -> 8 %). The ring inverters Mip / Min carry no matching group (decision 2026-12-12:
# switches in a current-starved ring; phase spacing is checked by the extracted regression). The bank's rail C
# (h 18-29 fF, f 13-21 fF) stiffens the stages: f(trim 8, 0.9 V) 231 -> 263 MHz, so Rdeg 43 -> 50 k (244.5 MHz) and
# the schematic carries the rails' C as Ch / Cf (like Cw). Area 109 x 31 -> 122 x 30.5 um (parts at the nwell gap).
# Pins: iref, vctrl, en, trim0..3 west (bias part); ph0..ph4 (the stage parts); VDD / VSS.
# Run: tools/osic klayout -b -r layout/gen/pll_vco.py   (from analog/)
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lay import Block, REPO, write_ref                 # noqa: E402
from rows import Net, DGAP                             # noqa: E402
from autorows import mosfets, make_devs                # noqa: E402
from compose import Compose, rows_part, res_part       # noqa: E402

NST = 5
FOLD = [0, 4, 1, 3, 2]
# the stage current sources (heads Mh<j>, 16 / 0.5, gate isum; feet Mf<j>, 8 / 0.5, gate vbn) live in the bias part,
# each as two halves mirror-symmetric about its reference (Mpd / Mpm for the heads, Mnd for the feet): every
# stage's source shares one centroid (they sat one per stage, 56 um apart: 0.56 % gradient mismatch), and the
# stages keep only their inverter, park device and tap buffers. The virtual rails h<j> / f<j> are routed to the
# stages, length-matched (match_bus) so every stage sees the same rail C.
SPLIT = {f'XM{k}{j}': (f'XM{k}{j}a', f'XM{k}{j}b') for k in 'hf' for j in range(NST)}
# the trim DAC (reference Mr, Mb, binary legs Mt0..3) as one centroid line about Mr: the big ones (Mb, Mt3) as
# mirrored halves, the small legs right beside Mr (was one device per slot: 10 um centroid offset). The part's
# only PMOS sit right over it (p_over): every unit sees the same, vertical, well distance (beside the nwell some
# saw its corner: 3.8 um spread). The trim / enable switches stay first, at their west pins: with the DAC
# between, the trim tracks crossed it (Elmore 0.8-1.5 -> 3.4-3.8 ps)
SPLIT.update({n: (n + 'a', n + 'b') for n in ('XMb', 'XMt3')})
DAC = ['XMba', 'XMt3a', 'XMt2', 'XMt1', 'XMr', 'XMt0', 'XMt3b', 'XMbb']
# One 'bank' part between the bias part and the stages: heads over feet, each as halves mirrored about the middle
# (its own short channel: the rails, isum, vbn; merged into the bias part the shared channel grew 30 tracks tall)
P_EXTRA = ['xenb.XMp', 'XMpu', 'XMpd', 'XMpm']
N_EXTRA = ['XSt0', 'XSt1', 'XSt2', 'XSt3', 'XSte', 'XSb', 'XSv'] + DAC + ['XMv', 'XMnd', 'XMpd0', 'xenb.XMn']
BANK_P = [f'XMh{j}a' for j in range(NST)] + [f'XMh{j}b' for j in reversed(range(NST))]
BANK_N = [f'XMf{j}a' for j in range(NST)] + [f'XMf{j}b' for j in reversed(range(NST))]
WEST = ['iref', 'vctrl', 'en', 'trim0', 'trim1', 'trim2', 'trim3']
RDEG = 50e3                 # as xschem/gen/pll_vco.py P['rdeg']
GAP = 1.3                   # between parts (their nwells: nwell.2a 1.27 um)
RDEG_SEG = 2.5              # Rdeg low and wide: within the bias part's height in its free PMOS-row area
QUIET = ['en', 'enb', 'iref', 'isum', 'vbn', 'vctrl', 'sdeg']    # bias / static nets: ring nodes keep away
# the folded order's one-slot ring nodes (n0: 4 -> 0, n3: 2 -> 3) against the two-slot ones (n1, n2, n4): padded
# by part of the difference, as far as the C spread needs (each fF of ring C is supply current at lock)
SHORT = ['n0', 'n3']
RING_PAD = 12.0
WIDE_TRACK = {'n3': 1.6,    # n3 (the lightest: stages 2 -> 3 sit side by side) on wider tracks in both its stages
              'ph2': 2.2, 'ph1': 0.9, 'ph3': 0.9}   # and the taps with the fewest rails overhead (st2 at the east end)
RAILS = [f'{k}{j}' for k in 'hf' for j in range(NST)]       # the stage virtual rails: routed with the quiet nets,
# the ring nodes keep away from them too, and they keep off the ph taps (else they set the ring / ph C spread)
RING_AVOID = 2.0
# matched groups (layout/viz/matching.py): the five stages are one array (equal delays); the trim DAC is a ratio
GROUPS = [
    dict(name='ring heads Mh0..4', type='array', members={f'Mh{j}': [f'XMh{j}a', f'XMh{j}b'] for j in range(NST)}),
    dict(name='ring feet Mf0..4', type='array', members={f'Mf{j}': [f'XMf{j}a', f'XMf{j}b'] for j in range(NST)}),
    # (no array groups for the ring inverters Mip / Min: switches in a current-starved ring, their mismatch is
    # second-order, and matching them would mean splitting every stage, i.e. longer ring nodes and more supply
    # current; phase spacing is checked directly in the extracted regression ('phase position error'))
    dict(name='trim DAC Mr : Mb : Mt0..3', type='ratio',
         members={'Mr (ref)': ['XMr'], 'Mb': ['XMba', 'XMbb'], 'Mt0': ['XMt0'], 'Mt1': ['XMt1'], 'Mt2': ['XMt2'],
                  'Mt3': ['XMt3a', 'XMt3b']}),
]


def p_stage(j):
    return [f'XMip{j}'] + ([f'XMk{j}'] if j % 2 else []) + [f'xt{j}.XMp', f'xp{j}.XMp']


def n_stage(j):
    return [f'XMin{j}'] + ([] if j % 2 else [f'XMk{j}']) + [f'xt{j}.XMn', f'xp{j}.XMn']


def slot_of(n):
    """A stage device's column: inverter | park device | tap buffer xt | tap buffer xp."""
    return 0 if n.startswith(('XMip', 'XMin')) else 1 if n.startswith('XMk') else 2 if n.startswith('xt') else 3


def part(ly, name, devs, pn, nn, west=(), east=(), compact=False, nfmax=8.0, tight=False, p_over=None, slots=False,
         bank=False):
    blk = Block(name, ly)
    Pn = [(n, d) for n in pn for d in make_devs(blk, devs[n], nfmax=nfmax, compact=compact)]
    P = [d for _, d in Pn]
    if tight:
        for d in P:
            d.xmin = 0                  # the bias part: rows pack independently
    # (a stage: N device i under P device i, so the two rows' stubs line up instead of landing 0.1 apart)
    Nn = [(n, d) for n in nn for d in make_devs(blk, devs[n], nfmax=nfmax, compact=compact)]
    N = [d for _, d in Nn]
    if slots:     # a stage: fixed columns in both rows, so every stage has one outline whatever row its park device is in
        width = {}
        for row in (Pn, Nn):
            for k in range(4):
                ws = [d.f.diff.right - d.f.diff.left for n, d in row if slot_of(n) == k]
                width[k] = max(width.get(k, 0), sum(ws) + DGAP * max(len(ws) - 1, 0))
        width[1] = max(width[1], max(d.f.diff.right - d.f.diff.left for n, d in Pn + Nn if slot_of(n) == 1))
        x0 = {k: 0.6 + sum(width[i] + DGAP for i in range(k)) for k in range(4)}
        for row in (Pn, Nn):
            for k in range(4):
                first = next((d for n, d in row if slot_of(n) == k), None)
                if first is not None:
                    first.xmin = x0[k]
    if p_over:                          # the PMOS row starts over N device p_over (as rows.build packs the N row)
        xx = 0.6
        for n, d in Nn:
            if n == p_over:
                break
            d.f.place(0, 0)
            xx += d.f.diff.right - d.f.diff.left + DGAP
        P[0].xmin = xx
    nets = {}
    for d in P + N:
        for r in [x for x in d.roles if x not in ('R', 'D', None)] + ([d.drain] if d.drain else []) + [g for g, _ in d.gates]:
            # a stage's nets that leave it (ring nodes, bias, enables) get 0.8 um tracks: router landings
            out = (r[0] in 'hf' and r[1:].isdigit() and not bank) or \
                (not tight and not bank and (r.startswith('n') and r[1:].isdigit() or r in ('isum', 'vbn', 'en', 'enb')))
            nets.setdefault(r, Net(track=WIDE_TRACK.get(r, 0.8)) if out else
                            Net(track=WIDE_TRACK[r]) if r in WIDE_TRACK else Net())
    for n in west:
        nets[n] = Net(io='L')
    for n in east:
        nets[n] = Net(io='R')
    return rows_part(blk, P, N, nets, tight=tight)      # bias part: its 4 PMOS span only their own ring


def make():
    write_ref('pll_vco', 'pll_vco', {}, drop=r'^C[whf]')        # (wiring-estimate caps)
    devs = mosfets(os.path.join(REPO, 'layout', 'ref', 'pll_vco.spice'), 'pll_vco')
    for n, halves in SPLIT.items():                 # parallel halves (LVS merges them back)
        dv = devs.pop(n)
        for h in halves:
            devs[h] = dict(dv, name=h, m=dv['m'] // 2)
    stages = [n for j in range(NST) for n in p_stage(j) + n_stage(j)] + BANK_P + BANK_N
    assert set(devs) == set(P_EXTRA) | set(N_EXTRA) | set(stages), sorted(set(devs) ^ (set(P_EXTRA) | set(N_EXTRA) | set(stages)))
    C = Compose('pll_vco')
    ly = C.ly
    bias = part(ly, 'pll_vco_bias', devs, P_EXTRA, N_EXTRA, west=WEST, compact=True, nfmax=6.0, tight=True,
                p_over=DAC[0])
    bank = part(ly, 'pll_vco_bank', devs, BANK_P, BANK_N, compact=True, bank=True)   # (0.5 um tracks: 4 um lower)
    st = {j: part(ly, f'pll_vco_st{j}', devs, p_stage(j), n_stage(j), compact=True, slots=True)
          for j in range(NST)}
    rdeg = res_part(ly, 'pll_vco_rdeg', 'sdeg', 'VSS', RDEG, 'sky130_fd_pr__res_high_po_0p35', seg=RDEG_SEG, dev='XRdeg')
    # placement: bias west (tight rows), Rdeg in the freed PMOS-row space above bias's channel (short sdeg,
    # never crossing under the ring stages), and the 5 folded stages east of bias, all bottom-aligned.
    y0 = 2.0
    bb = C.place('bias', bias, 2.0, y0)
    _, bdx, bdy = C.parts['bias']
    fx0, fy0, fx1, _ = bias.rows['free']
    # place Rdeg near XMv (east side of bias's free zone) so sdeg is minimal and stays away from west control pins
    rw = rdeg.cell.dbbox().width()
    rx = min(fx1 + bdx - rw - 1.0, max(fx0 + bdx + 1.0, (fx0 + fx1) / 2 + bdx))
    C.place('rdeg', rdeg, rx, fy0 + bdy + 0.8)
    kb = C.place('bank', bank, bb.right + GAP, y0)
    x = kb.right + GAP
    for j in FOLD:
        sb = C.place(f'st{j}', st[j], x, y0)
        x = sb.right + GAP
    nets = sorted({n for p in [bias, rdeg, bank] + list(st.values()) for n in __import__('compose').cell_pins(p.cell)})
    # en / enb (the park devices' 0.42 um gates in every stage) on met2 / met3 only: a met4 hop would leave a
    # long met3 piece on one small gate (antenna); on two layers the whole net is one island with all its gates
    # supplies, then the bias / static nets, then the ring nodes keeping RING_AVOID um away from those
    quiet = [n for n in nets if n in QUIET] + [n for n in RAILS if n in nets]
    ring = [f'n{k}' for k in range(NST) if f'n{k}' in nets]
    order = [n for n in nets if n in ('VDD', 'VSS')] + quiet + ring + \
        [n for n in nets if n not in quiet + ring + ['VDD', 'VSS']]
    C.route(order, w={'VDD': 0.8, 'VSS': 0.8}, layers={'en': ['m2', 'm3'], 'enb': ['m2', 'm3'], **{n: ['m3', 'm4'] for n in ring}},
            avoid={**{n: quiet for n in ring}, **{n: [f'ph{j}' for j in range(NST)] for n in RAILS}},
            avoid_dist=RING_AVOID,
            match_bus=[([f'h{j}' for j in range(NST)], 2.0), ([f'f{j}' for j in range(NST)], 2.0)],
            pad={n: RING_PAD for n in SHORT},
            layer_cost={n: {'m3': 4.0} for n in ring})   # ring nodes over the other stages on met4, not met3
    for n in WEST:
        C.pin('bias', n)
    for j in range(NST):
        C.pin(f'st{j}', f'ph{j}')
    C.pin('bias', 'VDD')
    C.pin('bias', 'VSS')
    C.b.meta['groups'] = GROUPS
    b = C.b.cell.dbbox()
    print(f'pll_vco: block {b.width():.2f} x {b.height():.2f} um')
    return C.b


if __name__ == '__main__':
    b = make()
    b.dedupe_cuts()
    b.write(os.path.join(REPO, 'layout', 'pll_vco.gds'))
