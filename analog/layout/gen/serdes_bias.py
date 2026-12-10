# serdes_bias layout: bias distribution (xschem/gen/serdes_misc.py:serdes_bias):
#   bias_gen (layout/bias_gen.gds) 60 uA on ib_chain -> NMOS diode Mnd (6 units) : Mnm (6) -> low-Vt
#   PMOS diode Mpd (6 units) : Mo0..Mo4 (1 unit each) = one 10 uA iref per block; the unused bias_gen
#   outputs ib_det / ib_comp sink into small NMOS diodes Mdd / Mdc.
# Floorplan: bias_gen at the bottom; above it one rows.py block (NMOS row over the VSS rail, the
# channel, the PMOS row under the VDD rail) as wide as bias_gen, so each bias_gen output
# (ib_chain, ib_det, ib_comp on its top edge) lies under its channel track and joins it with a
# met2 riser into the gap above bias_gen and a straight met4 drop (met4 crosses the VSS rail and
# the NMOS row; nothing else uses met4 there).
# The output mirror is one common-centroid cluster in the PMOS row: dummy | Mpd (3 units) | Mo0 .. Mo4 | Mpd
# (3 units) | dummy, each output's track running to the east edge (its pin); a last dummy at the east end keeps the
# rows as wide as bias_gen's pins need. The NMOS mirror Mnd : Mnm is ABBA (3-unit halves).
# Before (layout/viz, docs/modules/layout/serdes_bias.md): the outputs spread 12 .. 60 um east of Mpd, a 51 um
# centroid offset, 0.74 % output mismatch under a 1 %/100 um gradient, no dummies; now 5 um, 0.05 %.
# vcm: bias_gen's met4 pin, carried straight up to the north edge on met4.
# VSS: bias_gen's top-left VSS corner up into the rows' VSS rail (met3); VDD: bias_gen's VDD rail
# (met3) west out of bias_gen, then up its west side on met4 to the rows' VDD rail.
# Pins: en (bias_gen's met2, south edge), vcm (met4, north edge), iref_* (met3, east edge),
# VDD / VSS (met3 rails).
# Run: tools/osic klayout -b -r layout/gen/serdes_bias.py   (from analog/)
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pya                                        # noqa: E402
from lay import Block, Fet, REPO, box, write_ref  # noqa: E402
from rows import Dev, Net, build, inverter_roles, dummy  # noqa: E402
from bias_gen import PARAMS as BG_PARAMS           # noqa: E402

OUTS = ['iref_vco', 'iref_cp', 'iref_la', 'iref_tx', 'iref_spare']
NETS = dict({'pd': Net(), 'ib60': Net(io='L', pin=False), 'nc_det': Net(io='R', pin=False),
             'nc_comp': Net(io='R', pin=False)}, **{o: Net(io='R') for o in OUTS})
# bias_gen pins (layout/bias_gen.gds, its own origin)
BG_TOP = 37.02
BG_IB_CHAIN = (26.18, 26.58)      # met2, top edge
BG_IB_DET = (77.22, 77.62)        # met2, top edge
BG_IB_COMP = (78.02, 78.42, 35.82, 36.22)   # met2, east edge near the top
BG_VCM = (29.22, 29.82)           # met4, top edge
BG_EN = (0.0, 0.4, -12.05, -11.55)          # met2, south edge
BG_VSS = (-1.8, -0.8, 35.52, 37.02)         # met3, top-left
BG_VDD = (0.0, 26.75, 10.25, 11.75)         # met3 rail
GAP = 1.5                         # bias_gen top to the rows' VSS rail
RAIL_H = 2.0
CLUSTER_END = 78.0                # the last dummy's x: the rows reach past bias_gen's ib_comp pin


def make():
    b = Block('serdes_bias')

    def dev(kind, W, L, nf, gnet, drain, vt='', xmin=None, name=None):
        f = Fet(b, kind, W, L, nf=nf, gate='bottom' if kind == 'p' else 'top', vt=vt, bulk='None')
        f.name = name
        return Dev(f, inverter_roles(f), [(gnet, list(range(nf)))], drain,
                   rail='VDD' if kind == 'p' else 'VSS', xmin=xmin)
    # the output mirror as one common-centroid cluster: dummy | Mpd half | Mo0 .. Mo4 | Mpd half | dummy, so every
    # output's centroid is within two unit pitches of the reference's (was 12 .. 60 um east of it); a dummy at
    # x >= CLUSTER_END keeps the rows as wide as bias_gen's pins need
    def dmy(xmin=None):
        f = Fet(b, 'p', 4, 1, nf=1, gate='bottom', vt='lvt', bulk='None')
        f.name = 'dummy'
        d = dummy(f, 'VDD')
        d.xmin = xmin
        return d
    P = [dmy(), dev('p', 12, 1, 3, 'pd', 'pd', 'lvt', name='XMpd#0')] + \
        [dev('p', 4, 1, 1, 'pd', o, 'lvt', name=f'XMo{k}') for k, o in enumerate(OUTS)] + \
        [dev('p', 12, 1, 3, 'pd', 'pd', 'lvt', name='XMpd#1'), dmy(), dmy(xmin=CLUSTER_END)]
    # the NMOS mirror as ABBA halves (Mnd : Mnm 6 : 6 units)
    N = [dev('n', 6, 1, 3, 'ib60', 'ib60', name='XMnd#0'), dev('n', 6, 1, 3, 'ib60', 'pd', name='XMnm#0'),
         dev('n', 6, 1, 3, 'ib60', 'pd', name='XMnm#1'), dev('n', 6, 1, 3, 'ib60', 'ib60', name='XMnd#1'),
         dev('n', 1, 1, 1, 'nc_det', 'nc_det', name='XMdd'), dev('n', 1, 1, 1, 'nc_comp', 'nc_comp', name='XMdc')]
    build(b, P, N, NETS, rail_h=RAIL_H)
    b.meta['groups'] = [
        dict(name='output mirror Mpd : Mo0..4 (6 : 1 each)', type='ratio',
             members={'Mpd (ref)': ['XMpd'], **{f'Mo{k} ({o})': [f'XMo{k}'] for k, o in enumerate(OUTS)}}),
        dict(name='NMOS mirror Mnd : Mnm', type='mirror', members={'Mnd (ref)': ['XMnd'], 'Mnm': ['XMnm']})]
    rw = b.rows
    t = rw['tracks']
    xmax = rw['xmax']
    assert xmax > BG_IB_COMP[1] + 0.5, xmax
    yrail0 = rw['ybot'] - RAIL_H                      # bottom of the rows' VSS rail

    # bias_gen under the rows
    lib = pya.Layout()
    lib.read(os.path.join(REPO, 'layout', 'bias_gen.gds'))
    bg = b.ly.create_cell('bias_gen')
    bg.copy_tree(lib.cell('bias_gen'))
    dy = yrail0 - GAP - BG_TOP
    b.place(bg, 0, dy)

    ygap = BG_TOP + dy                                # bias_gen's top edge
    # bias_gen's top is a met2 VSS bar under its MIM plates (met3 VSS, met4 top plates); the output
    # pins come up through gaps in the bar on met2, so they climb on met2 into the gap above it first
    pad_y = (ygap + 0.4, ygap + 1.0)                  # 0.4 from bias_gen's wide met3 plate (met3.3d)

    def drop(x0, x1, net):
        """bias_gen met2 pin column (x0..x1) -> met2 into the gap -> via2/via3 -> met4 up to the track.
        The track may share its height with another net's segment (left-edge packing): if the pin is
        outside the net's own segment, met4 first runs along the gap to over the segment's end."""
        tr = t[net]
        b.rect('m2', box(x0, ygap - 0.5, x1, pad_y[1]))
        pad = box(x0, pad_y[0], x1, pad_y[1])
        b.via('via2', pad, enc=(0.1, 0.1))
        b.rect('m3', pad)
        b.via('via3', pad, enc=(0.1, 0.1))
        lo, hi = rw['xs'][net]
        lo = 0 if NETS[net].io == 'L' else lo
        hi = xmax if NETS[net].io == 'R' else hi
        if x0 < lo or x1 > hi:
            xt = min(max(x0, lo + 0.2), hi - 0.6)
            b.rect('m4', box(min(xt, x0), pad_y[0], max(xt + 0.4, x1), pad_y[1]))
            x0, x1 = xt, xt + 0.4
        b.rect('m4', box(x0, pad_y[0], x1, tr['y1']))
        b.via('via3', box(x0, tr['y0'], x1, tr['y1']), enc=(0.1, 0.1))
    assert pad_y[1] + 0.3 <= yrail0
    drop(*BG_IB_CHAIN, 'ib60')
    drop(*BG_IB_DET, 'nc_det')
    # ib_comp's pin is on bias_gen's east edge: met2 up past the top edge
    xc0, xc1, yc0, yc1 = BG_IB_COMP
    b.rect('m2', box(xc0, yc0 + dy, xc1, ygap))
    drop(xc0, xc1, 'nc_comp')

    # vcm: met4 straight up to the north edge
    ytop = rw['ytop'] + RAIL_H
    v = box(BG_VCM[0], BG_TOP + dy - 0.5, BG_VCM[1], ytop)
    b.rect('m4', v)
    b.pin('m4', box(v.left, ytop - 0.5, v.right, ytop), 'vcm')

    # VSS: bias_gen's top-left corner (met2 bar / met3 plate, VSS) up into the rail, extended west
    # (metal only: a second via array over the rail's own breaks via spacing)
    x0, x1, y0, y1 = BG_VSS
    for lay in ('m1', 'm2', 'm3'):
        b.rect(lay, box(x0, yrail0, 0.5, yrail0 + RAIL_H))
    b.rect('m3', box(x0, ygap - 0.5, x1, yrail0 + 0.5))
    # VDD: bias_gen's rail (met3) west out of bias_gen (its west side is a met4 cap plate), via3, met4
    # up outside bias_gen to the rows' VDD rail, extended west
    x0, x1, y0, y1 = BG_VDD
    XS = (-3.2, -2.5)
    b.rect('m3', box(XS[0], y0 + dy, x0 + 0.5, y1 + dy))
    b.via('via3', box(XS[0], y0 + dy, XS[1], y1 + dy), enc=(0.1, 0.1))
    b.rect('m4', box(XS[0], y0 + dy, XS[1], ytop))
    for lay in ('m1', 'm2', 'm3'):
        b.rect(lay, box(XS[0], rw['ytop'], 0.5, ytop))
    b.via('via3', box(XS[0], rw['ytop'], XS[1], ytop), enc=(0.1, 0.1))

    # en: bias_gen's pin is on the south edge already
    x0, x1, y0, y1 = BG_EN
    b.pin('m2', box(x0, y0 + dy, x1, y1 + dy), 'en')
    b.pin('m3', box(2.0, rw['ytop'], 4.0, ytop), 'VDD')
    b.pin('m3', box(2.0, yrail0, 4.0, yrail0 + RAIL_H), 'VSS')
    bb = b.cell.dbbox()
    print(f'serdes_bias: block {bb.width():.2f} x {bb.height():.2f} um')
    return b


if __name__ == '__main__':
    b = make()
    b.flare()
    b.write(os.path.join(REPO, 'layout', 'serdes_bias.gds'))
    write_ref('serdes_bias', 'serdes_bias', BG_PARAMS)
