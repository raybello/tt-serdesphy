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
N_EXTRA = ['XSt0', 'XSt1', 'XSt2', 'XSt3', 'XSte', 'XSb', 'XSv', 'XMt0', 'XMt1', 'XMt2', 'XMt3', 'XMb', 'XMr',
           'XMv', 'XMnd', 'XMpd0', 'xenb.XMn']
WEST = ['iref', 'vctrl', 'en', 'trim0', 'trim1', 'trim2', 'trim3']
RDEG = 43e3                 # as xschem/gen/pll_vco.py P['rdeg']
GAP = 2.0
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


def part(ly, name, devs, pn, nn, west=(), east=(), compact=False):
    blk = Block(name, ly)
    P = [d for n in pn for d in make_devs(blk, devs[n], compact=compact)]
    if not compact:
        for d in P:
            d.xmin = 0                  # the bias part: rows pack independently
    # (a stage: N device i under P device i, so the two rows' stubs line up instead of landing 0.1 apart)
    N = [d for n in nn for d in make_devs(blk, devs[n], compact=compact)]
    nets = {}
    for d in P + N:
        for r in [x for x in d.roles if x not in ('R', 'D', None)] + ([d.drain] if d.drain else []) + [g for g, _ in d.gates]:
            # a stage's nets that leave it (ring nodes, bias, enables) get 0.8 um tracks: router landings
            out = compact and (r.startswith('n') and r[1:].isdigit() or r in ('isum', 'vbn', 'en', 'enb'))
            nets.setdefault(r, Net(track=0.8) if out else Net())
    for n in west:
        nets[n] = Net(io='L')
    for n in east:
        nets[n] = Net(io='R')
    return rows_part(blk, P, N, nets)


def make():
    write_ref('pll_vco', 'pll_vco', {}, drop=r'^Cw')            # (wiring-estimate caps)
    devs = mosfets(os.path.join(REPO, 'layout', 'ref', 'pll_vco.spice'), 'pll_vco')
    stages = [n for j in range(NST) for n in p_stage(j) + n_stage(j)]
    assert set(devs) == set(P_EXTRA) | set(N_EXTRA) | set(stages), sorted(set(devs) ^ (set(P_EXTRA) | set(N_EXTRA) | set(stages)))
    C = Compose('pll_vco')
    ly = C.ly
    bias = part(ly, 'pll_vco_bias', devs, P_EXTRA, N_EXTRA, west=WEST)
    st = {j: part(ly, f'pll_vco_st{j}', devs, p_stage(j), n_stage(j), east=[f'ph{j}'], compact=True) for j in range(NST)}
    rdeg = res_part(ly, 'pll_vco_rdeg', 'sdeg', 'VSS', RDEG, 'sky130_fd_pr__res_high_po_0p35', dev='XRdeg')
    # placement: bias at the west, Rdeg under it, the stages east in folded order, bottoms aligned
    y0 = 2.0 + rdeg.cell.dbbox().height() + GAP
    bb = C.place('bias', bias, 2.0, y0)
    C.place('rdeg', rdeg, 2.0, 2.0)
    x = bb.right + GAP
    for j in FOLD:
        sb = C.place(f'st{j}', st[j], x, y0)
        x = sb.right + GAP
    nets = sorted({n for p in [bias, rdeg] + list(st.values()) for n in __import__('compose').cell_pins(p.cell)})
    # en / enb (the park devices' 0.42 um gates in every stage) on met2 / met3 only: a met4 hop would leave a
    # long met3 piece on one small gate (antenna); on two layers the whole net is one island with all its gates
    C.route(nets, w={'VDD': 0.8, 'VSS': 0.8}, layers={'en': ['m2', 'm3'], 'enb': ['m2', 'm3']})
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
