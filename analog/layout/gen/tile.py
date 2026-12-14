# Tile: the Tiny Tapeout analog 4x2 tile (tt_um_raybello_serdesphy_top), placed from
# layout/floorplan/floorplan.json and routed with route.py (OOK's grid router).
#   - TT template pins from layout/floorplan/tt_analog_4x2.def (met4).
#   - The digital macro (macros/serdesphy_digital/serdesphy_digital.gds) at the west edge; its N-edge pins sit
#     straight under the TT digital pins (openlane/serdesphy_digital/mkdef.py): joined by met4 stubs.
#   - Power: two pairs of full-height met4 straps (the tile's VDPWR / VGND pins), one in the 6 um gap east of
#     the macro and one at the east edge. The macro's PDN stripes run down out of it onto two met3 bars
#     under it, which end on the west straps. Each analog block's VDD / VSS is routed to the straps.
#   - Nets: layout/gen/tile_nets.py (connectivity of xschem/serdesphy_tile.sch).
# Run: tools/osic klayout -b -r layout/gen/tile.py   (from analog/; the block GDS and the macro must exist)
# Writes build/tile/tt_um_raybello_serdesphy_top.gds and build/tile/route.json (per-net report).
import json
import os
import re
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pya                                                   # noqa: E402
from lay import REPO, Block, box, snap                       # noqa: E402
from compose import GdsPart, cell_pins, fill_notches         # noqa: E402
from route import Router, DBU                                # noqa: E402
import tile_nets                                             # noqa: E402

TOP = 'tt_um_raybello_serdesphy_top'
ROOT = os.path.dirname(REPO)
FP = json.load(open(os.path.join(REPO, 'layout', 'floorplan', 'floorplan.json')))
DEF = os.path.join(REPO, 'layout', 'floorplan', FP['template'])
MACRO_GDS = os.path.join(ROOT, 'macros', 'serdesphy_digital', 'serdesphy_digital.gds')
OUT = os.path.join(REPO, 'build', 'tile')
W, H = FP['tile']['w'], FP['tile']['h']
STRAPS = FP['straps']                     # [{net, x, w}]: full height met4
BARS = FP['bars']                         # {net: [y0, y1]}: met3 under the macro


def template_pins():
    txt = open(DEF).read()
    pins = []
    for m in re.finditer(r'- (\S+) \+ NET .*?LAYER (\S+) \( (-?\d+) (-?\d+) \) \( (-?\d+) (-?\d+) \)'
                         r'.*?PLACED \( (-?\d+) (-?\d+) \)', txt, re.S):
        x0, y0, x1, y1, px, py = (int(v) / 1000 for v in m.groups()[2:])
        pins.append((m.group(1), m.group(2), pya.DBox(px + x0, py + y0, px + x1, py + y1)))
    return pins


def main():
    b = Block(TOP)
    ly, top = b.ly, b.cell
    b.rect((235, 4), box(0, 0, W, H))
    R = Router(ly, top, W, H)
    tpins = {n: bx for n, lay, bx in template_pins()}
    for n, bx in tpins.items():
        b.rect('m4', bx)
        b.pin('m4', bx, n)

    # ---- the macro and its N-edge stubs
    M = FP['macro']
    mac = GdsPart(ly, MACRO_GDS)
    mx, my = M['x'], M['y']
    top.insert(pya.DCellInstArray(mac.cell.cell_index(), pya.DTrans(pya.DVector(mx, my))))
    mp = cell_pins(mac.cell)
    mtop = my + M['h']
    for n, bx in tpins.items():
        if n in mp:
            xc = (bx.left + bx.right) / 2
            b.rect('m4', box(xc - 0.15, mtop - 1.0, xc + 0.15, bx.top))
    # router view of the macro: its core solid, its E-edge pins as tagged metal
    east = {n: n for n in M['east_pins']}
    solid = {L: pya.Box(int(mx / DBU), int(my / DBU), int((mx + M['w']) / DBU), int(mtop / DBU))
             for L in ('m1', 'm2', 'm3', 'm4')}
    pins = {tile_nets.MACRO_NET.get(n, n): [(L, [r[0] + mx, r[1] + my, r[2] + mx, r[3] + my]) for L, r in v]
            for n, v in mp.items() if n in east}
    # the macro is solid to the router; each E-edge pin (met3, 0.3 um tall) continues 0.8 um out of the macro
    # at its own height, and the router lands there: outside the macro, clear of its wiring
    for n, v in list(pins.items()):
        ext = []
        for L, r in v:
            yc = (r[1] + r[3]) / 2
            e = box(mx + M['w'] - 0.1, yc - 0.15, mx + M['w'] + 0.8, yc + 0.15)
            b.rect('m3', e)
            ext.append(('m3', [e.left, e.bottom, e.right, e.top]))
        pins[n] = ext
    R.add_cell_inst(mac.cell, pya.DCplxTrans(1, 0, False, mx, my).to_itrans(DBU), pins, 'macro', solid=solid)

    # ---- power: straps (tile pins), bars under the macro, the macro's stripes down onto them
    for s in STRAPS:
        bx = box(s['x'], 0.0, s['x'] + s['w'], H)
        b.rect('m4', bx)
        b.pin('m4', bx, s['net'])
        R.add_box('m4', s['net'], [bx.left, bx.bottom, bx.right, bx.top])
    # the two VDPWR straps joined inside the tile: a met3 bar along the top edge, over the analog blocks
    # (the chip's PDN joins them too, but LVS and the IR drop want it here)
    jb = FP['join_bar']
    xs_v = sorted(s['x'] for s in STRAPS if s['net'] == jb['net'])
    sw = [s['w'] for s in STRAPS if s['net'] == jb['net']][0]
    bar = box(xs_v[0], jb['y0'], xs_v[-1] + sw, jb['y1'])
    b.rect('m3', bar)
    b.label('m3', box(xs_v[0], jb['y0'], xs_v[0] + sw, jb['y1']), jb['net'])
    R.add_box('m3', jb['net'], [bar.left, bar.bottom, bar.right, bar.top])
    for x in xs_v:
        b.via('via3', box(x, jb['y0'], x + sw, jb['y1']))
    m4 = pya.Region(mac.cell.begin_shapes_rec(ly.layer(71, 20))).transformed(pya.DCplxTrans(1, 0, False, mx, my).to_itrans(DBU)).merged()
    stripes = {'VDPWR': [], 'VGND': []}
    for pn, net in (('VPWR', 'VDPWR'), ('VGND', 'VGND')):
        for L, r in mp.get(pn, []):
            if L != 'm4':
                continue
            x = r[0] + mx
            st = [p for p in m4.each() if p.bbox().left <= x / DBU <= p.bbox().right and p.bbox().height() * DBU > 100]
            if st:
                sb = st[0].bbox()
                stripes[net].append((sb.left * DBU, sb.right * DBU, sb.bottom * DBU))
    xw = min(s['x'] for s in STRAPS if s['x'] < W / 2)
    for net, (y0, y1) in BARS.items():
        xs = sorted(set(stripes[net]))
        own = [s for s in STRAPS if s['net'] == net and s['x'] < W / 2][0]
        bar = box(min(x0 for x0, _, _ in xs), y0, own['x'] + own['w'], y1)
        b.rect('m3', bar)
        R.add_box('m3', net, [bar.left, bar.bottom, bar.right, bar.top])
        b.via('via3', box(own['x'], y0, own['x'] + own['w'], y1))
        for x0, x1, yb in xs:
            ext = box(x0, y0, x1, yb + 0.5)
            clash = (m4 & pya.Region(pya.Box(int(x0 / DBU) - 300, int(y0 / DBU), int(x1 / DBU) + 300, int(yb / DBU)))).is_empty()
            assert clash, f'{net} stripe at x {x0}: macro met4 in the way below it'
            b.rect('m4', ext)
            R.add_box('m4', net, [ext.left, ext.bottom, ext.right, ext.top])
            b.via('via3', box(x0, y0, x1, y1))
        print(f'{net}: {len(xs)} macro stripes onto the bar at y {y0}-{y1}')
    for n in ('VDPWR', 'VGND'):
        b.label('m3', box(xw, BARS[n][0], xw + 0.5, BARS[n][1]), n)

    # ---- analog blocks
    insts, allpins = {}, {}
    for blk in FP['blocks']:
        part = GdsPart(ly, os.path.join(REPO, 'layout', f"{blk['cell']}.gds"))
        bb = part.cell.dbbox()
        dx, dy = snap(blk['x'] - bb.left), snap(blk['y'] - bb.bottom)
        top.insert(pya.DCellInstArray(part.cell.cell_index(), pya.DTrans(pya.DVector(dx, dy))))
        nm = tile_nets.PINS[blk['inst']]
        cp = cell_pins(part.cell)
        pins = {}
        for n, v in cp.items():
            if n in nm:
                pins.setdefault(nm[n], []).extend((L, [r[0] + dx, r[1] + dy, r[2] + dx, r[3] + dy]) for L, r in v)
        solid = None
        if blk.get('macro'):
            # a LibreLane block (edge pins, wiring right behind them): solid on met1-3 to the router, each edge
            # signal pin continued 0.8 um outward at its own height, the router lands there (met4: its supplies)
            x0, y0, x1, y1 = bb.left + dx, bb.bottom + dy, bb.right + dx, bb.top + dy
            solid = {L: pya.Box(int(x0 / DBU), int(y0 / DBU), int(x1 / DBU), int(y1 / DBU)) for L in ('m1', 'm2', 'm3')}
            for n, v in list(pins.items()):
                if n in ('VDD', 'VSS'):
                    continue
                ext = []
                for L, r in v:
                    xc, yc = (r[0] + r[2]) / 2, (r[1] + r[3]) / 2
                    if xc - x0 < 2.5:
                        e = box(x0 - 0.8, yc - 0.15, x0 + 0.1, yc + 0.15)
                    elif x1 - xc < 2.5:
                        e = box(x1 - 0.1, yc - 0.15, x1 + 0.8, yc + 0.15)
                    elif yc - y0 < 2.5:
                        e = box(xc - 0.15, y0 - 0.8, xc + 0.15, y0 + 0.1)
                    else:
                        e = box(xc - 0.15, y1 - 0.1, xc + 0.15, y1 + 0.8)
                    b.rect(L, e)
                    ext.append((L, [e.left, e.bottom, e.right, e.top]))
                pins[n] = ext
        R.add_cell_inst(part.cell, pya.DCplxTrans(1, 0, False, dx, dy).to_itrans(DBU), pins, blk['inst'], solid=solid)
        allpins[blk['inst']] = pins
        insts[blk['inst']] = [round(v, 3) for v in (bb.left + dx, bb.bottom + dy, bb.right + dx, bb.top + dy)]
        missing = set(nm) - set(cp)
        assert not missing, f"{blk['inst']} ({blk['cell']}): no pin(s) {sorted(missing)}"
    for n, bx in tpins.items():
        R.add_box('m4', n, [bx.left, bx.bottom, bx.right, bx.top])

    # ---- route
    ok = {}
    for net in tile_nets.nets():
        if net['name'] in tile_nets.GATE_NETS or net['name'] in tile_nets.GATE_TERM:
            inst, pin = tile_nets.GATE_TERM.get(net['name'], net['terms'][-1][0]).split('.', 1)
            L, r = allpins[inst][pin][0]
            xc, yc = (r[0] + r[2]) / 2, (r[1] + r[3]) / 2
            # antenna: on met2 / met3 only the whole route is one island with the macro's driver (its pins are
            # met3) by the time met3 is etched; failing that, land on the gate's pin from met4 (the long met3
            # then stays on the driver's side)
            r0 = R.route(dict(net, layers=['m2', 'm3']))
            for dx, dy in ([] if r0 else [(0, 0)] + [(a, b) for d in (0.2, 0.4, 0.6, 0.8, 1.2) for a, b in
                                      ((d, 0), (-d, 0), (0, d), (0, -d), (d, d), (-d, d), (d, -d), (-d, -d))]):
                r0 = R.route(dict(net, via=[(xc + dx, yc + dy, 'm4')]))
                if r0:
                    break
            if not r0:
                print(f"  {net['name']}: no met4 landing on {inst}.{pin}, routed without it (antenna)")
                r0 = R.route(net)
            ok[net['name']] = ok.get(net['name'], True) and r0
            continue
        ok[net['name']] = ok.get(net['name'], True) and R.route(net)
    # differential pair & 5-phase clock bus length matching (DRC-clean U-trombones on straight spans)
    for a, b_n, tol in (('txp', 'txn', 2.0), ('rxp', 'rxn', 2.0), ('tx_d', 'tx_db', 2.0)):
        R.match_length(a, b_n, tol=tol)
    R.match_bus(['ph1', 'ph2', 'ph3', 'ph4'], tol=6.0)
    terms = {}
    for j in tile_nets.nets():
        terms.setdefault(j['name'], set()).update(t for tt in j['terms'] for t in tt)
    fill_notches(R, b, list(terms), {n: sorted(v) for n, v in terms.items()})
    bad = [n for n, v in ok.items() if not v]
    floating = [n for n, v in ok.items() if v and not R.label_ok(n)]
    if floating:              # a net whose label floats is unnamed for LVS naming and the layout scorecard
        print(f'ERROR: tile: label off its own metal: {floating}')
        bad += floating
    print(f'tile: routed {len(ok) - len(bad)} / {len(ok)}' + (f', FAILED {bad}' if bad else ''))
    os.makedirs(OUT, exist_ok=True)
    json.dump({'insts': insts, 'report': R.report, 'failed': bad}, open(os.path.join(OUT, 'route.json'), 'w'), indent=1,
              default=str)
    # nothing of the tile's own drawing outside the tile (wide pad wires landing on the ua[] pins at its edge)
    tile_box = pya.Region(pya.Box(0, 0, int(round(W / DBU)), int(round(H / DBU))))
    for li in ly.layer_indexes():
        sh = top.shapes(li)
        reg = pya.Region(sh)
        if reg.is_empty() or (reg - tile_box).is_empty():
            continue
        texts = [t.dup() for t in sh.each() if t.is_text()]
        sh.clear()
        sh.insert((reg & tile_box).merged())
        for t in texts:
            sh.insert(t)
    b.dedupe_cuts()
    b.write(os.path.join(OUT, TOP + '.gds'))
    return bad


bad = main()
if bad:
    # the GDS and route.json are written (for debugging), but an unrouted net is a broken tile: stop tools/tile
    # here instead of checking and exporting it (it used to go on and fail only at LVS)
    print(f'ERROR: tile: {len(bad)} net(s) not routed: {bad} (build/tile/route.json has each reason)', flush=True)
    os._exit(1)
