# rx_la layout: RX limiting amplifier (xschem/gen/serdes_rx.py:rx_la), assembled from parts (compose.py):
#   rows   every MOSFET but the MOS caps (autorows; the tc_ output inverters as their transistors): the
#          three gain stages' pairs, tails and enable switches, the offset loop's pair, the converter
#          (Mc1-4) and the output inverters; nets that leave the rows get 0.8 um tracks (router landings)
#   R*     the poly resistors: vcm divider (Rd0-2, 60 k), input bias (Rbn / Rbp, 50 k), stage loads
#          (R1-3 n / p, 5 k high_po, pairs side by side), offset-loop filters (Rfp / Rfn, 1 M)
#   Cin / Cip   the 1 pF input coupling MIMs (top plate = the pin inn / inp)
#   Ccv, Ccfp, Ccfn   MOS caps (vcm; the offset filters lfp / lfn)
# The router (route.py) joins every net that spans parts; supplies 0.8 um.
# Floorplan (compact, -32 % area: 137 x 82 -> 117 x 65 um): the rows at the bottom built tight (rows.build tight: the
# PMOS row holds only the output converter's four PMOS, so its ring / well / VDD rail span only those at the east
# end); the resistors in the freed PMOS-row area over the channel, each stage's two loads (R<k>n / R<k>p, 3 um
# apart) straight over that stage's pair, the divider and input-bias resistors west of them; one top row: the MOS
# caps (Mcv, Mcfp, Mcfn), the 1 pF input MIMs over the offset-filter MOS caps (MIM is met3 / met4, the MOS caps poly /
# met1 / met2), the 1 M filters east of them. The input MIMs are turned over (schematic too): the bottom plate on
# the pin, which is driven, the top plate on g1, so the plate's parasitic to substrate loads the pin and not the
# amplifier input (g1 31 -> 18 fF); over the lf MOS caps the plate couples ~6 fF into lfp / lfn, which those caps
# hold at AC ground. Extracted AC (layout/viz, docs/modules/layout/rx_la.md): f_H tt 482 -> 525 MHz, ss 85 C
# 364 -> 396 MHz, stage nodes 12-19 fF.
# History: the loads first moved from a west-end line to over their pairs (o1n-o2p 4.6 fF gone, o3n-o3p 6.6 -> 2.2 fF,
# f_H at ss 85 C 349 -> 364 MHz). Tried and rejected: the tails grouped west with Mr and the pairs side by side
# (M1 Mf M2 M3): o2 47.6 -> 22 fF, tail mismatch 0.82 -> 0.34 %, but f_H tt 475 -> 393 MHz: the offset loop's
# lfp / lfn then ran beside both o1 and o3, a capacitive path from stage 3 back to stage 1 around two gain stages.
# Round 3 (matching, SERDESPHY-7): the tails left their stages for one common-centroid cluster about Mr between
# stages 2 and 3 (each output tail as two mirror-symmetric halves): tail-mirror centroid offset 18.6 -> 2.3 um,
# gradient mismatch 0.35 -> 0.03 %, well-edge spread 21.9 -> 1.9 um. A cluster at the west end left stages 2 and 3
# 3.3 um apart (their loads collided); one ending within 12.4 um of the converter's nwell mixed the halves'
# well-distance regimes (2.5 um spread). The offset filters as a cross-quad of 500 k halves (15.6 -> 0 um), over
# the rows' east end (side by side whole they cost +28 um of width). o1..o3 on paired centred channel tracks
# (ΔL 6.7 -> 3.7 um, ΔC 16.6 -> 9.5 %). Cost: 78 x 64 -> 82 x 66 um, f_H min over corners 334 -> 324 MHz.
# Pins: iref, en (west of the rows), out (east), inp / inn (the MIM top plates), VDD / VSS (the rows' rails).
# Run: tools/osic klayout -b -r layout/gen/rx_la.py   (from analog/)
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lay import REPO, write_ref                    # noqa: E402
from rows import Net, DGAP                         # noqa: E402
from autorows import mosfets, make_devs            # noqa: E402
from compose import Compose, rows_part, res_part, mim_part, moscap_part   # noqa: E402

XH, H = 'sky130_fd_pr__res_xhigh_po_0p35', 'sky130_fd_pr__res_high_po_0p35'
RES = [  # inst, a, b, R, type: in placement order
    ('XR1n', 'o1n', 'VDD', 5.0e3, H), ('XR1p', 'o1p', 'VDD', 5.0e3, H),
    ('XR2n', 'o2n', 'VDD', 5.0e3, H), ('XR2p', 'o2p', 'VDD', 5.0e3, H),
    ('XR3n', 'o3n', 'VDD', 5.0e3, H), ('XR3p', 'o3p', 'VDD', 5.0e3, H),
    ('XRd0', 'vcm', 'VDD', 60e3, XH), ('XRd1', 'vdx', 'vcm', 60e3, XH), ('XRd2', 'vds', 'vdx', 60e3, XH),
    ('XRbn', 'vcm', 'g1n', 50e3, XH), ('XRbp', 'vcm', 'g1p', 50e3, XH),
    # offset filters: each 1 M as two 500 k halves in series (netgen merges them back) in a cross-quad
    # (Rfpa Rfna over Rfnb Rfpb): both centroids at the quad's centre (stacked whole: 15.6 um apart)
    ('XRfpa', 'lfp', 'rfpm', 0.5e6, XH), ('XRfna', 'lfn', 'rfnm', 0.5e6, XH),
    ('XRfnb', 'rfnm', 'o3n', 0.5e6, XH), ('XRfpb', 'rfpm', 'o3p', 0.5e6, XH),
]
RF = ('XRfpa', 'XRfna', 'XRfnb', 'XRfpb')
RF_SEG = float(os.environ.get('RF_SEG', 9.0))     # their serpentine segment length (um)
CAPS = ['XMcv', 'XMcfp', 'XMcfn']
P_ORDER = ['XMc3', 'XMc4', 'xo1.XMp', 'xo2.XMp']
# the offset loop's aux pair (Mfa / Mfb, tail Mta) right after stage 1, whose loads it shares: stage 1's outputs
# (o1) then stay local instead of running past stages 2 and 3 to the far end (their coupling to o2 / o3 cost
# bandwidth at ss and made the response peak at ff in the extracted layout); only the slow lf nets travel
# tail mirror: every output tail split in two halves (m/2 each) placed mirror-symmetric about the reference Mr, one
# common-centroid cluster between stages 2 and 3 with the enable switches (each tail's tl net stays local; the switched t nets run to the
# pairs as before): all member centroids on Mr's, equal well-edge distances (was: each tail beside its stage, 18.6 um
# centroid offset, 0.35 % gradient mismatch)
TAIL_SPLIT = {'XMt1': ('XMt1a', 'XMt1b'), 'XMt2': ('XMt2a', 'XMt2b'), 'XMt3': ('XMt3a', 'XMt3b'),
              'XMta': ('XMtaa', 'XMtab'), 'XMtc': ('XMtca', 'XMtcb')}
TAIL_CC = ['XMt1a', 'XMt2a', 'XMtca', 'XMt3a', 'XMtaa', 'XMr', 'XMtab', 'XMt3b', 'XMtcb', 'XMt2b', 'XMt1b']
# (St2, Sta, Sdv east of the cluster: the cluster then sits > 12.4 um (the PMOS nwell's height over the row) west of
# the converter's nwell, so every half's well-edge distance is its horizontal one and the halves average to Mr's)
N_ORDER = ['XM1b', 'XM1a', 'XMfa', 'XMfb', 'XM2a', 'XM2b', 'XSt1'] + TAIL_CC + \
          ['XSt2', 'XSta', 'XSdv', 'XM3a', 'XM3b', 'XSt3', 'XStc', 'XMc1', 'XMc2', 'xo1.XMn', 'xo2.XMn']
DIFF_PAIRS = [('o1p', 'o1n'), ('o2p', 'o2n'), ('o3p', 'o3n')]
WEST, EAST = ['iref', 'en'], ['out']
GAP = 2.5
VGAP = 2.0
RES_DY = 0.8            # resistor row above the free area's bottom (the channel's top track)
RGAP = 2.0              # between resistors in the row
LOAD_GAP = 2.5          # between the two loads of a stage (a matched pair, side by side)
# matched groups (layout/viz/matching.py): the differential pairs and their loads; the tails off one reference
GROUPS = [
    dict(name='stage-1 pair M1a / M1b', type='pair', members={'M1a': ['XM1a'], 'M1b': ['XM1b']}),
    dict(name='stage-2 pair M2a / M2b', type='pair', members={'M2a': ['XM2a'], 'M2b': ['XM2b']}),
    dict(name='stage-3 pair M3a / M3b', type='pair', members={'M3a': ['XM3a'], 'M3b': ['XM3b']}),
    dict(name='offset pair Mfa / Mfb', type='pair', members={'Mfa': ['XMfa'], 'Mfb': ['XMfb']}),
    dict(name='stage-1 loads R1n / R1p', type='pair', members={'R1n': ['XR1n'], 'R1p': ['XR1p']}),
    dict(name='stage-2 loads R2n / R2p', type='pair', members={'R2n': ['XR2n'], 'R2p': ['XR2p']}),
    dict(name='stage-3 loads R3n / R3p', type='pair', members={'R3n': ['XR3n'], 'R3p': ['XR3p']}),
    dict(name='input bias Rbn / Rbp', type='pair', members={'Rbn': ['XRbn'], 'Rbp': ['XRbp']}),
    dict(name='offset filters Rfn / Rfp', type='pair', members={'Rfn': ['XRfna', 'XRfnb'], 'Rfp': ['XRfpa', 'XRfpb']}),
    dict(name='tail mirror Mr : Mt1..3, Mta, Mtc', type='ratio',
         members={'Mr (ref)': ['XMr'], **{k[2:]: list(v) for k, v in TAIL_SPLIT.items()}}),
]
XOFF = 1.35


def make():
    write_ref('rx_la', 'rx_la', {})
    devs = mosfets(os.path.join(REPO, 'layout', 'ref', 'rx_la.spice'), 'rx_la')
    for n, halves in TAIL_SPLIT.items():          # parallel halves (LVS merges them back into the schematic's one)
        dv = devs.pop(n)
        assert dv['m'] % 2 == 0, n
        for h in halves:
            devs[h] = dict(dv, name=h, m=dv['m'] // 2)
    assert set(devs) == set(P_ORDER) | set(N_ORDER) | set(CAPS), sorted(set(devs) ^ (set(P_ORDER) | set(N_ORDER) | set(CAPS)))
    C = Compose('rx_la')
    ly = C.ly
    # passives first (their nets decide which row tracks need router landings)
    res = [res_part(ly, f'rx_la_{n[1:]}', a, b, r, t, dev=n, **({'seg': RF_SEG} if n in RF else {}))
           for n, a, b, r, t in RES]
    # bottom plate on the pin (driven: the plate's parasitic to substrate loads the pin, not the amplifier input)
    mims = [mim_part(ly, 'rx_la_Cin', 'g1n', 'inn', 1e-12), mim_part(ly, 'rx_la_Cip', 'g1p', 'inp', 1e-12)]
    caps = [moscap_part(ly, f'rx_la_{n[2:]}', devs[n]['g'], devs[n]['W'], devs[n]['L'], devs[n]['m'])
            for n in CAPS]
    outside = {a for _, a, b, _, _ in RES} | {b for _, a, b, _, _ in RES} | {'g1n', 'g1p'} | \
              {devs[n]['g'] for n in CAPS}
    from lay import Block
    tmp = Block('rx_la_rows', ly)
    P = [d for n in P_ORDER for d in make_devs(tmp, devs[n], compact=True)]
    for d in P:
        d.xmin = 0
    Nn = [(n, d) for n in N_ORDER for d in make_devs(tmp, devs[n], compact=True)]
    N = [d for _, d in Nn]
    # the converter's PMOS (the only PMOS) over its NMOS at the east end: its rail-to-rail nets (co, cob, cd)
    # then stay local instead of spanning the channel past stage 1's input tracks (g1p / g1n): a few fF from
    # them to g1, times the amplifier's gain, cost 8 dB of mid-band gain in the extracted layout
    xx = 0.6
    for n, d in Nn:
        if n == 'XMc1':
            break
        d.f.place(0, 0)
        xx += d.f.diff.right - d.f.diff.left + DGAP
    P[0].xmin = xx + XOFF                 # (XOFF: keeps P and N stubs from landing 0.1 um apart)
    nets = {}
    for d in P + N:
        for r in [x for x in d.roles if x not in ('R', 'D', None)] + ([d.drain] if d.drain else []) + [g for g, _ in d.gates]:
            nets.setdefault(r, Net(track=0.8) if r in outside else Net())
    for n in WEST:
        nets[n] = Net(io='L')
    for n in EAST:
        nets[n] = Net(io='R')
    rows = rows_part(tmp, P, N, nets, tight=True, pairs=DIFF_PAIRS, center_pairs=True)
    # placement: rows at the bottom; the resistors in the rows' free PMOS-row area (tight rows: only the converter's
    # PMOS at the east end), each stage's loads over its pair; one top row of MOS caps with the input MIMs over the
    # offset-filter MOS caps (MIM is met3 / met4, the MOS caps poly / met1 / met2) and the 1 M filters east of them
    r0 = C.place('rows', rows, 2.0, 2.0)
    _, rdx, rdy = C.parts['rows']
    fx0, fy0, fx1, fy1 = rows.rows['free']
    yr = fy0 + rdy + RES_DY                      # resistor row bottom, over the channel
    cx = {d.f.name: d.f.diff.center().x + rdx for d in N}
    want = {}
    edge = -1e9
    for k in (1, 2, 3):
        xc = (cx[f'XM{k}a'] + cx[f'XM{k}b']) / 2
        # stage 1: XM1b (d=o1p) sits west of XM1a (d=o1n), so place XR1p west of XR1n to avoid crossover
        left_r, right_r = (f'XR{k}p', f'XR{k}n') if k == 1 else (f'XR{k}n', f'XR{k}p')
        wl = res[[r[0] for r in RES].index(left_r)].cell.dbbox().width()
        wr = res[[r[0] for r in RES].index(right_r)].cell.dbbox().width()
        x0 = max(xc - LOAD_GAP / 2 - wl, edge + LOAD_GAP)
        want[left_r] = x0
        want[right_r] = x0 + wl + LOAD_GAP
        edge = want[right_r] + wr
    taken = [(want[n], want[n] + part.cell.dbbox().width()) for (n, *_), part in zip(RES, res) if n in want]
    top = r0.top
    rest = []
    for (n, *_), part in zip(RES, res):
        w = part.cell.dbbox().width()
        if n in RF:
            rest.append((n, part))
            continue
        if n in want:
            x = want[n]
        else:
            x = 2.0 + rdx
            while any(x < b + RGAP and x + w > a - RGAP for a, b in taken):
                x = min(b for a, b in taken if x < b + RGAP and x + w > a - RGAP) + RGAP
            taken.append((x, x + w))
        assert x + w < fx1 + rdx, (n, x)
        bb = C.place(n, part, x, yr)
        top = max(top, bb.top)
    # top row over rows: XMcfp (+ Cin) and XMcfn (+ Cip); XMcv east of the rows; the filters' quad east of XMcfn
    y = top + VGAP
    capd = dict(zip(CAPS, caps))
    x = 2.0
    bfp = C.place('XMcfp', capd['XMcfp'], x, y)
    bfn = C.place('XMcfn', capd['XMcfn'], bfp.right + GAP, y)
    C.place('Cin', mims[0], bfp.left + (bfp.width() - mims[0].cell.dbbox().width()) / 2, y)
    C.place('Cip', mims[1], bfn.left + (bfn.width() - mims[1].cell.dbbox().width()) / 2, y)
    xe = max(r0.right, bfn.right) + GAP
    # XMcv at bottom-east, the filters' quad at top-east beside XMcfp / XMcfn so lfp / lfn stay off rows (cd / out)
    C.place('XMcv', capd['XMcv'], xe, 2.0)
    # the filters' cross-quad over the rows' east end (the converter's PMOS ring), beside XMcfn
    rd = dict(rest)
    xq, yq = bfn.right + GAP, r0.top + VGAP
    ba = C.place('XRfnb', rd['XRfnb'], xq, yq)
    C.place('XRfpb', rd['XRfpb'], ba.right + LOAD_GAP, yq)
    bt = C.place('XRfpa', rd['XRfpa'], xq, ba.top + GAP)
    C.place('XRfna', rd['XRfna'], bt.right + LOAD_GAP, ba.top + GAP)
    prio = ['o1p', 'o1n', 'o2p', 'o2n', 'o3p', 'o3n', 'g1p', 'g1n', 'lfp', 'lfn']
    rest_nets = sorted((set(nets) | outside | {'VSS'}) - set(prio), key=lambda n: (n in ('VDD', 'VSS'), n))
    allnets = [n for n in prio if n in (set(nets) | outside)] + rest_nets
    C.route(allnets, w={'VDD': 0.8, 'VSS': 0.8},
            follow={'o1n': 'o1p', 'o2n': 'o2p', 'o3n': 'o3p', 'g1n': 'g1p', 'lfn': 'lfp'},
            match=[('o1p', 'o1n', 1.0), ('o2p', 'o2n', 1.0), ('o3p', 'o3n', 1.0), ('g1p', 'g1n', 1.0)],
            match_total=True)        # equalise total metal (channel + parts + route), as the scorecard measures dL
    for n in WEST + EAST:
        C.pin('rows', n)
    C.pin('Cin', 'inn')
    C.pin('Cip', 'inp')
    C.pin('rows', 'VDD')
    C.pin('rows', 'VSS')
    C.b.meta['groups'] = GROUPS
    bb = C.b.cell.dbbox()
    print(f'rx_la: block {bb.width():.2f} x {bb.height():.2f} um')
    return C.b


if __name__ == '__main__':
    b = make()
    b.dedupe_cuts()
    b.write(os.path.join(REPO, 'layout', 'rx_la.gds'))
