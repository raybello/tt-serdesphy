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
# Pins: iref, vctrl, en, trim0..3 west (bias part); ph0..ph4 (the stage parts); VDD / VSS.
# Run: tools/osic klayout -b -r layout/gen/pll_vco.py   (from analog/)
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lay import Block, REPO, write_ref                 # noqa: E402
from rows import Net                                   # noqa: E402
from autorows import mosfets, make_devs                # noqa: E402
from compose import Compose, rows_part, res_part       # noqa: E402

NST = 5
FOLD = [0, 4, 1, 3, 2]
P_EXTRA = ['XMpd', 'XMpu', 'XMpm', 'xenb.XMp']
N_EXTRA = ['XSt0', 'XSt1', 'XSt2', 'XSt3', 'XSte', 'XSb', 'XSv', 'XMt0', 'XMt1', 'XMt2', 'XMr', 'XMb', 'XMt3',
           'XMv', 'XMnd', 'XMpd0', 'xenb.XMn']
WEST = ['iref', 'vctrl', 'en', 'trim0', 'trim1', 'trim2', 'trim3']
RDEG = 43e3                 # as xschem/gen/pll_vco.py P['rdeg']
GAP = 2.0
QUIET = ['en', 'enb', 'iref', 'isum', 'vbn', 'vctrl', 'sdeg']    # bias / static nets: ring nodes keep away
RING_AVOID = 2.0
# matched groups (layout/viz/matching.py): the five stages are one array (equal delays); the trim DAC is a ratio
GROUPS = [
    dict(name='ring heads Mh0..4', type='array', members={f'Mh{j}': [f'XMh{j}'] for j in range(NST)}),
    dict(name='ring PMOS Mip0..4', type='array', members={f'Mip{j}': [f'XMip{j}'] for j in range(NST)}),
    dict(name='ring NMOS Min0..4', type='array', members={f'Min{j}': [f'XMin{j}'] for j in range(NST)}),
    dict(name='ring feet Mf0..4', type='array', members={f'Mf{j}': [f'XMf{j}'] for j in range(NST)}),
    dict(name='trim DAC Mr : Mb : Mt0..3', type='ratio',
         members={'Mr (ref)': ['XMr'], 'Mb': ['XMb'], **{f'Mt{k}': [f'XMt{k}'] for k in range(4)}}),
]


def p_stage(j):
    return [f'XMh{j}', f'XMip{j}'] + ([f'XMk{j}'] if j % 2 else []) + [f'xt{j}.XMp', f'xp{j}.XMp']


def n_stage(j):
    return [f'XMf{j}', f'XMin{j}'] + ([] if j % 2 else [f'XMk{j}']) + [f'xt{j}.XMn', f'xp{j}.XMn']


def part(ly, name, devs, pn, nn, west=(), east=(), compact=False, nfmax=8.0, tight=False):
    blk = Block(name, ly)
    P = [d for n in pn for d in make_devs(blk, devs[n], nfmax=nfmax, compact=compact)]
    if tight:
        for d in P:
            d.xmin = 0                  # the bias part: rows pack independently
    # (a stage: N device i under P device i, so the two rows' stubs line up instead of landing 0.1 apart)
    N = [d for n in nn for d in make_devs(blk, devs[n], nfmax=nfmax, compact=compact)]
    nets = {}
    for d in P + N:
        for r in [x for x in d.roles if x not in ('R', 'D', None)] + ([d.drain] if d.drain else []) + [g for g, _ in d.gates]:
            # a stage's nets that leave it (ring nodes, bias, enables) get 0.8 um tracks: router landings
            out = not tight and (r.startswith('n') and r[1:].isdigit() or r in ('isum', 'vbn', 'en', 'enb'))
            nets.setdefault(r, Net(track=0.8) if out else Net())
    for n in west:
        nets[n] = Net(io='L')
    for n in east:
        nets[n] = Net(io='R')
    return rows_part(blk, P, N, nets, tight=tight)      # bias part: its 4 PMOS span only their own ring


def make():
    write_ref('pll_vco', 'pll_vco', {}, drop=r'^Cw')            # (wiring-estimate caps)
    devs = mosfets(os.path.join(REPO, 'layout', 'ref', 'pll_vco.spice'), 'pll_vco')
    stages = [n for j in range(NST) for n in p_stage(j) + n_stage(j)]
    assert set(devs) == set(P_EXTRA) | set(N_EXTRA) | set(stages), sorted(set(devs) ^ (set(P_EXTRA) | set(N_EXTRA) | set(stages)))
    C = Compose('pll_vco')
    ly = C.ly
    bias = part(ly, 'pll_vco_bias', devs, P_EXTRA, N_EXTRA, west=WEST, compact=True, nfmax=6.0, tight=True)
    st = {j: part(ly, f'pll_vco_st{j}', devs, p_stage(j), n_stage(j), east=[f'ph{j}'], compact=True) for j in range(NST)}
    rdeg = res_part(ly, 'pll_vco_rdeg', 'sdeg', 'VSS', RDEG, 'sky130_fd_pr__res_high_po_0p35', seg=5.5, dev='XRdeg')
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
    x = bb.right + GAP
    for j in FOLD:
        sb = C.place(f'st{j}', st[j], x, y0)
        x = sb.right + GAP
    nets = sorted({n for p in [bias, rdeg] + list(st.values()) for n in __import__('compose').cell_pins(p.cell)})
    # en / enb (the park devices' 0.42 um gates in every stage) on met2 / met3 only: a met4 hop would leave a
    # long met3 piece on one small gate (antenna); on two layers the whole net is one island with all its gates
    # supplies, then the bias / static nets, then the ring nodes keeping RING_AVOID um away from those
    quiet = [n for n in nets if n in QUIET]
    ring = [f'n{k}' for k in range(NST) if f'n{k}' in nets]
    order = [n for n in nets if n in ('VDD', 'VSS')] + quiet + ring + \
        [n for n in nets if n not in quiet + ring + ['VDD', 'VSS']]
    C.route(order, w={'VDD': 0.8, 'VSS': 0.8}, layers={'en': ['m2', 'm3'], 'enb': ['m2', 'm3']},
            avoid={n: quiet for n in ring}, avoid_dist=RING_AVOID)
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
