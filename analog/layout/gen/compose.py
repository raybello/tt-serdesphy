"""Block assembly from parts: place cells, route the nets between their pins (route.Router).

For blocks that are more than one rows.py block (resistors, MIM / MOS caps beside the transistor rows):
the generator makes each part as its own cell in one layout, places them (all coordinates >= 0: the
router's grid starts at the origin), and routes every net that joins two or more parts. Which part pin is
on which net comes from the schematic: a part pin is named after its net, so the terminal list of a net is
every part that has a pin of that name.

Parts:
    rows_part(blk, P, N, nets)          rows.py block (devices made in blk); every channel track is a pin (its label), so the
                                        router may land on a track anywhere along it from met4
    res_part(ly, name, a, b, R, typ)    poly resistor (serpentine) with met2 pads on its ends, pins a / b
    mim_part(ly, name, top, bot, C)     cap_mim_m3_1: met4 strip on the top plate (pin top), plate (pin bot)
    moscap_part(ly, name, g, W, L, m)   thin nfet MOS cap rows with p-tap stripes (gate g, the rest VSS)
Pins are found from the pin / label texts on met1..met4 (cell_pins).
"""
import math
import os
import sys

import pya

from lay import REPO, Block, Fet, box, snap, tap_stripe, ring, PIN, LBL
from passives import PolyRes, mim, CAPM_ENC_M3
from rows import build
import route
from route import Router, LAYERS, GDSL, DBU

POLY_R = {   # sky130 poly resistor fits as xsch.POLY: (ohm/um, end resistance)
    'sky130_fd_pr__res_xhigh_po_0p35': (7379.0, 0.0),
    'sky130_fd_pr__res_high_po_0p35': (995.0, 963.0),
    'sky130_fd_pr__res_high_po_1p41': (230.3, 278.0),
}
MIM_F = 2.06e-15
BRANCH_W = 0.6         # Compose.route branch parts (MIM plates on a wide net)


def cell_pins(cell):
    """{net: [(layer, [x0, y0, x1, y1])]} in the cell's coordinates: a small box at every pin / label
    text on met1..met4 that lies on that layer's metal (Router.add_cell_inst tags the whole polygon
    touching it)."""
    ly = cell.layout()
    out = {}
    for L in LAYERS:
        mli = ly.find_layer(*GDSL[L])
        if mli is None:
            continue
        metal = pya.Region(cell.begin_shapes_rec(mli)).merged()
        for lay in (PIN[L], LBL[L]):
            li = ly.find_layer(*lay)
            if li is None:
                continue
            for s in cell.shapes(li).each():
                if not s.is_text():
                    continue
                x, y = s.dtext.x, s.dtext.y
                pt = pya.Region(pya.Box(int(round(x / DBU)) - 20, int(round(y / DBU)) - 20,
                                        int(round(x / DBU)) + 20, int(round(y / DBU)) + 20))
                if metal.interacting(pt).is_empty():
                    continue
                out.setdefault(s.text_string, []).append((L, [x - 0.02, y - 0.02, x + 0.02, y + 0.02]))
    return out


# ---------------------------------------------------------------- parts
def rows_part(b, P, N, nets, rail_h=2.0, tight=False, pairs=None, center_pairs=False, **kw):
    """b: the Block the devices were made in (Block(name, ly)). tight: rows.build tight (sparse rows span only
    their devices; b.rows['free'] is the region freed over the channel). pairs: [(net_a, net_b), ...] for
    symmetric adjacent channel tracks."""
    build(b, P, N, nets, rail_h=rail_h, tight=tight, pairs=pairs, center_pairs=center_pairs, **kw)
    b.dedupe_cuts()                      # two stubs of one net side by side: one via array is enough
    x0 = b.rows['vdd_x']
    b.label('m3', box(x0 + 1.0, b.rows['ytop'], x0 + 3.0, b.rows['ytop'] + rail_h), 'VDD')
    b.label('m3', box(1.0, b.rows['ybot'] - rail_h, 3.0, b.rows['ybot']), 'VSS')
    return b


def res_part(ly, name, a, bnet, R, typ='sky130_fd_pr__res_xhigh_po_0p35', seg=9.0, dev=None):
    """Resistor R (ohm) a -- b as a serpentine of segments <= seg um. Pads: via1 + met2 on both ends."""
    blk = Block(name, ly)
    k, e = POLY_R[typ]
    L = max((R - e) / k, 0.5)
    nseg = max(1, int(math.ceil(L / seg)))
    w = {'0p35': 0.35, '1p41': 1.41}[typ[-4:]]
    r = PolyRes(blk, L, nseg, typ=typ, w=w, pitch=max(1.0, w + 0.65))
    r.place(0, 0)
    r.meta.update(name=dev or name, nets=[a, bnet], typ=typ)
    for h, net in zip(r.ends, (a, bnet)):
        c = box(h.left, h.bottom, h.right, h.top)
        blk.via('via1', c, enc=(0.055, 0.085))
        pad = box(h.center().x - 0.3, h.bottom, h.center().x + 0.3, h.top)
        blk.rect('m2', pad)
        blk.label('m2', pad, net)
    for i, ln in enumerate(r.links, 1):
        blk.label('m1', ln, f'{name}_{i}')
    blk.res = r
    return blk


def mim_part(ly, name, top, bot, C):
    """MIM cap C (F): top plate (met4 strip over it, pin top), bottom plate (met3, pin bot)."""
    blk = Block(name, ly)
    side = snap(math.sqrt(C / MIM_F))
    e = CAPM_ENC_M3
    capm = box(e, e, e + side, e + side)
    strip = box(capm.left + 0.5, capm.top - 2.0, capm.right - 0.5, capm.top - 0.5)
    plate = mim(blk, capm, strip)
    blk.rect('m4', strip)
    blk.label('m4', strip, top)
    blk.label('m3', box(plate.left, plate.bottom, plate.left + 0.5, plate.bottom + 0.5), bot)
    return blk


def moscap_part(ly, name, g, W, L, m, nf_row=6):
    """MOS cap: m thin nfet units W x L (gate g, source / drain / body VSS) as rows of nf_row fingers,
    each row over a p-tap stripe (its VSS bar); gate straps joined by a met2 spine on the east (pin g)."""
    blk = Block(name, ly)
    nrows = int(math.ceil(m / nf_row))
    rows, y = [], 1.2
    left = m
    for _ in range(nrows):
        nf = min(nf_row, left)
        left -= nf
        f = Fet(blk, 'n', W * nf, L, nf=nf, gate='top', vt='', bulk='None')
        f.place(0.6, y)
        f.commit()
        rows.append(f)
        y = max(p.top for p in f.pads) + 1.8
    xr = max(f.diff.right for f in rows)
    lastp = rows[-1].pads
    spine = box(xr + 0.6, rows[0].pads[0].bottom, xr + 1.0,
                max(max(p.top for p in lastp), min(p.bottom for p in lastp) + 0.45))   # covers the straps
    blk.rect('m2', spine)
    blk.label('m2', spine, g)
    for f in rows:
        yb = f.diff.bottom - 0.6
        tp = box(0.0, yb - 0.5, xr + 1.6, yb)
        blk.rect('m1', tp)
        tap_stripe(blk, tp)
        for s in f.strips:
            blk.rect('m1', box(s.left, yb - 0.1, s.right, s.top))
        p0, p1 = min(p.bottom for p in f.pads), max(p.top for p in f.pads)
        p1 = max(p1, p0 + 0.45)                  # one finger: a single 0.23 pad row, too short for via1
        blk.rect('m1', box(f.pads[0].left, p0, spine.right, p1))
        blk.via('via1', box(spine.left, p0, spine.right, p1), enc=(0.055, 0.085))
    # the VSS bars joined on the west by a met1 column (a met2 pad on it is the pin)
    col = box(0.0, rows[0].diff.bottom - 1.1, 0.5, rows[-1].diff.bottom - 0.6)
    blk.rect('m1', col)
    pad = box(0.0, col.bottom, 0.5, col.bottom + 0.6)
    blk.via('via1', pad, enc=(0.055, 0.085))
    blk.rect('m2', pad)
    blk.label('m2', pad, 'VSS')
    return blk


# ---------------------------------------------------------------- assembly
class GdsPart:
    """A finished block's GDS (layout/<name>.gds) as a part: its hierarchy copied into ly. Standard cells
    (sky130_fd_sc_* / sky130_ef_sc_*) are shared by name with what ly already holds (so LVS sees library
    cells, not renamed copies); any other cell whose name is taken gets the file's name as a prefix."""
    SHARED = ('sky130_fd_sc_', 'sky130_ef_sc_')

    def __init__(self, ly, path):
        src = pya.Layout()
        src.read(path)
        assert abs(src.dbu - ly.dbu) < 1e-9, (path, src.dbu, ly.dbu)
        top = src.top_cell()
        tag = os.path.splitext(os.path.basename(path))[0]
        tree = set(top.called_cells()) | {top.cell_index()}
        lmap = {li: ly.layer(src.get_info(li)) for li in src.layer_indexes()}
        cmap = {}
        for ci in src.each_cell_bottom_up():
            if ci not in tree:
                continue
            c = src.cell(ci)
            n = c.name
            if n.startswith(self.SHARED) and ly.has_cell(n):
                cmap[ci] = ly.cell(n).cell_index()
                continue
            name, k = n, 0
            while ly.has_cell(name):
                k += 1
                name = f'{tag}__{n}' if k == 1 else f'{tag}__{n}_{k}'
            nc = ly.create_cell(name)
            for li, lt in lmap.items():
                if not c.shapes(li).is_empty():
                    nc.shapes(lt).insert(c.shapes(li))
            for inst in c.each_inst():
                ia = inst.cell_inst.dup()
                ia.cell_index = cmap[ia.cell_index]
                nc.insert(ia)
            cmap[ci] = nc.cell_index()
        self.cell = ly.cell(cmap[top.cell_index()])
        mp = os.path.join(os.path.dirname(path), 'meta', tag + '.json')
        import json
        self.meta = json.load(open(mp)) if os.path.exists(mp) else None

    def meta_dict(self, dx=0.0, dy=0.0):
        """The block's own metadata (layout/meta/<name>.json, from its generator) moved by (dx, dy); for a
        block without it (a LibreLane macro) just its name and outline."""
        bb = self.cell.dbbox()
        m = self.meta or dict(name=self.cell.name, devices=[], resistors=[], parts=[], meta={},
                              bbox=[bb.left, bb.bottom, bb.right, bb.top])

        def mv(b):
            return [round(b[0] + dx, 3), round(b[1] + dy, 3), round(b[2] + dx, 3), round(b[3] + dy, 3)]
        return dict(name=m['name'], bbox=mv(m['bbox']),
                    devices=[dict(d, diff=mv(d['diff']), strips=[round(x + dx, 3) for x in d['strips']])
                             for d in m['devices']],
                    resistors=[dict(r, segs=[mv(s) for s in r['segs']]) for r in m['resistors']],
                    parts=[dict(p, bbox=mv(p['bbox'])) for p in m['parts']], meta=m.get('meta', {}))


def fill_notches(R, blk, order, terms, with_terms=False):
    """Same-net notches (a wire and a via pad offset diagonally leave a 0.1 um step: met4.1): close each
    routed net's own shapes (grow / shrink 0.15) and add the fill where it keeps clear of the rest; a
    diagonal neck (two pads one grid step apart) gets a square over both concave corners. terms: {net:
    [terminal tags]} (their shapes are the net's own). with_terms: also close the notches between a routed
    wire and its terminals' metal (a pad landing next to a macro's pin stub)."""
    for L in LAYERS:
        sp = int(round(route.SPACE[L] / DBU))
        for n in order:
            if n not in R.S.r[L]:
                continue
            reg = R.S.r[L][n].merged()
            for t in (terms.get(n, []) if with_terms else []):
                if t in R.S.r[L]:
                    reg = (reg + R.S.r[L][t]).merged()
            fill = reg.sized(150).sized(-150) - reg
            wmin = int(round({'m1': 0.14, 'm2': 0.14, 'm3': 0.3, 'm4': 0.3}[L] / DBU))
            for ep in reg.width_check(wmin).each():
                fill += pya.Region(ep.bbox().enlarged(150, 150)) - reg
            if fill.is_empty():
                continue
            other = pya.Region()
            for t, r in R.S.r[L].items():
                if t != n and not t.startswith('?h') and t not in terms.get(n, []):
                    other += r
            fill = (fill - other.sized(sp)).merged().snapped(5, 5)     # (the sizing cuts corners: back on the 5 nm grid)
            fill = fill - other.sized(sp)
            for poly in fill.merged().each():
                blk.cell.shapes(blk.li(L)).insert(poly)


class Compose:
    def __init__(self, name):
        self.b = Block(name)
        self.ly = self.b.ly
        self.parts = {}                  # inst -> (Block, x, y)

    def place(self, inst, part, x, y, nets=None):
        """Lower left of the part's bbox at (x, y). nets: {part pin: net} when the part's pins are not
        named after the nets they join (a placed block: its own port names, its internal labels); a pin
        not in it is left out (the router sees its metal as an obstacle)."""
        bb = part.cell.dbbox()
        dx, dy = snap(x - bb.left), snap(y - bb.bottom)
        self.b.place(part.cell, dx, dy)
        self.parts[inst] = (part, dx, dy)
        self.b._kids.append((inst, part, dx, dy))
        self.netmap = getattr(self, 'netmap', {})
        self.netmap[inst] = nets
        return pya.DBox(x, y, x + bb.width(), y + bb.height())

    def route(self, nets, skip=(), w=None, layers=None, margin=12, avoid=None, avoid_dist=2.0, avoid_cost=3.0,
              branch=(), zones=None, follow=None, match=None, match_bus=None, with_terms=False, pad=None,
              layer_cost=None, match_total=False):
        """Route every net that has a pin on two or more parts (except skip). w / layers: per-net
        overrides {net: value}. avoid: {net: [other nets]}: the route of net pays avoid_cost (falling to 0 at
        avoid_dist um) next to those nets' pins and already-routed wires (route the victims first: a clock-class net
        listing the bias / high-Z nets keeps away from them). branch: part instances whose pins join a wide net
        as branches after its trunk (a MIM plate on a high-current net: the trunk runs between the current-carrying
        parts, the plate hangs off it). Returns the router's report."""
        bb = self.b.cell.dbbox()
        assert bb.left >= -1e-6 and bb.bottom >= -1e-6, bb
        # match_total: each matched net's metal already in the parts (channel tracks, stubs), measured exactly as
        # the scorecard measures differential dL (layout/viz pexmap.wire_lengths), so the router equalises totals
        mnets = sorted({n for m in (match or ()) for n in m[:2]})
        base = self.metal_lengths(mnets, 'pre') if match_total and mnets else {}
        R = Router(self.ly, self.b.cell, bb.right + 5, bb.top + 5)
        R.out = self.b.cell
        terms = {}
        for inst, (part, dx, dy) in self.parts.items():
            pins = cell_pins(part.cell)
            nm = self.netmap.get(inst)
            if nm is not None:
                pins = {nm[n]: v for n, v in pins.items() if n in nm}
            moved = {n: [(L, [b[0] + dx, b[1] + dy, b[2] + dx, b[3] + dy]) for L, b in v] for n, v in pins.items()}
            R.add_cell_inst(part.cell, pya.DCplxTrans(1, 0, False, dx, dy).to_itrans(DBU), moved, inst)
            for n in moved:
                terms.setdefault(n, []).append(f'{inst}.{n}')
        w, layers = w or {}, layers or {}
        order = [n for n in nets if n in terms and len(terms[n]) > 1 and n not in skip]
        ok = {}
        for n in order:
            wn, lays = w.get(n, 0.3), layers.get(n, ['m2', 'm3', 'm4'])
            # a wide net: the terminals that can take its width get it; the small ones (tap pads) then
            # join the drawn net with a 0.4 um branch (anchors = the net's own shapes)
            big, small = [], []
            for t in terms[n]:
                fits = any(t in R.S.r[L] and not R.S.r[L][t].merged().sized(-int(round(wn / 2 / DBU))).is_empty()
                           for L in lays)
                (big if fits and t.split('.')[0] not in branch else small).append(t)
            if not big or wn <= 0.4:
                big, small = terms[n], []
            own = sorted(terms[n])
            if small:
                print(f'  {n}: {wn} um to {big}; narrower branches to {small}')
            job = dict(name=n, terms=[[x] for x in big], own=own, label=n, w=wn, layers=lays, margin=margin,
                       wide=wn > 1.0)
            if avoid and avoid.get(n):
                tags = [m for m in avoid[n]] + [t for m in avoid[n] for t in terms.get(m, [])]
                job['avoid'] = [(tags, avoid_dist, avoid_cost)]
            if zones and zones.get(n):
                job['zones'] = zones[n]
            if layer_cost and layer_cost.get(n):     # {layer: cost}: steer a net onto a layer (route.py's default 1)
                job['layer_cost'] = dict({'m1': 4.0, 'm2': 1.0, 'm3': 1.0, 'm4': 1.0}, **layer_cost[n])
            if follow and follow.get(n):
                ref = follow[n]
                if isinstance(ref, str):
                    ref_net, pitch = ref, round(wn + route.SPACE['m3'] + 0.3, 2)
                else:
                    ref_net, pitch = ref
                job['follow'] = [(ref_net, pitch)]
            ok[n] = R.route(job)
            for t in small:
                if not ok[n]:
                    break
                # to the net drawn so far (its own tag) or, if one wide terminal drew nothing, to those;
                # as wide as the terminal takes (a rail: 1.5 um; a tap pad: 0.4 um)
                anchor = [n] + big if any(n in R.S.r[L] for L in LAYERS) else big
                wb = next((c for c in (1.5, 1.2, 1.0, 0.8, 0.6) if c < wn and any(
                    t in R.S.r[L] and not R.S.r[L][t].merged().sized(-int(round(c / 2 / DBU))).is_empty()
                    for L in ('m2', 'm3', 'm4'))), 0.4)
                if t.split('.')[0] in branch:
                    wb = BRANCH_W       # a MIM plate: displacement current only, and a narrow wire fits its keep-out
                ok[n] = R.route(dict(name=n, terms=[[t], anchor], own=own, w=wb,
                                     layers=['m2', 'm3', 'm4'], margin=margin, wide=wb > 1.0))
        for m in (match or ()):
            a, b = m[0], m[1]
            tol = m[2] if len(m) > 2 else 1.0
            R.match_length(a, b, tol=tol, base=(base.get(a, 0.0), base.get(b, 0.0)))
        for mb in (match_bus or ()):
            bus, tol = mb if isinstance(mb, tuple) else (mb, 4.0)
            R.match_bus(bus, tol=tol)
        for n, um in (pad or {}).items():       # a fixed extra length (trombone) on a net: C balance within a bus
            if R.report.get(n, {}).get('ok'):
                added = R._elongate(n, um, tol=1.0, layers=('m3', 'm4', 'm2'))
                print(f'  pad {n}: +{added:.1f} um (asked {um:.1f})')
        fill_notches(R, self.b, order, terms, with_terms=with_terms)
        if match_total and mnets:                   # what the scorecard will see: total dL of every matched pair
            post = self.metal_lengths(mnets, 'post')
            for m in (match or ()):
                print(f'  match_total {m[0]}/{m[1]}: {post.get(m[0], 0):.1f} vs {post.get(m[1], 0):.1f} um '
                      f'(dL {abs(post.get(m[0], 0) - post.get(m[1], 0)):.1f})')

        floating = [n for n in order if ok[n] and not R.label_ok(n)]
        if floating:          # every label-based tool (LVS naming, the layout scorecard) would lose these nets
            print(f'ERROR: {self.b.name}: label off its own metal: {floating}')
        bad = [n for n in order if not ok[n]]
        print(f'{self.b.name}: routed {len(order) - len(bad)} / {len(order)}' + (f', FAILED {bad}' if bad else ''))
        self.report = R.report
        return R.report

    def metal_lengths(self, names, tag):
        """{net: metal length (um)} of the block as drawn so far, by the scorecard's own measure (layout/viz:
        connectivity from the labels, m1..m4 perimeter / 2 per net). Written to a scratch GDS per call (the viz
        net extraction caches by path)."""
        import importlib
        path = os.path.join(REPO, 'build', 'match_total', f'{self.b.name}_{tag}.gds')
        os.makedirs(os.path.dirname(path), exist_ok=True)
        opt = pya.SaveLayoutOptions()
        opt.select_cell(self.b.cell.cell_index())
        opt.write_context_info = False
        self.ly.write(path, opt)
        viz = os.path.join(REPO, 'layout', 'viz')
        if viz not in sys.path:
            sys.path.insert(0, viz)
        VC, VP = importlib.import_module('common'), importlib.import_module('pexmap')
        lay = VC.Lay(self.b.name, gds=path, meta={})
        lens = VP.wire_lengths(self.b.name, lay, nets=VC.nets(lay))
        return {n: lens.get(n, 0.0) for n in names}

    def pin(self, inst, net, name=None):
        """A block pin on a part's pin (the part's metal under its label), named name or net."""
        part, dx, dy = self.parts[inst]
        for L, b in cell_pins(part.cell)[net]:
            x, y = (b[0] + b[2]) / 2 + dx, (b[1] + b[3]) / 2 + dy
            pb = box(x - 0.1, y - 0.1, x + 0.1, y + 0.1)
            self.b.rect(L, pb)                   # magic attaches a label only to paint in its own cell
            self.b.pin(L, pb, name or net)
            return


def power_dev_part(ly, name, kind, W, L, nf, d, g, s, vt='', band=None, dev=None):
    """A high-current MOSFET: nf fingers of W / nf, strips alternating s / d. The drain strips land (via1)
    on a met2 + met3 band over the top part of the diffusion, the source strips on one over the bottom
    part: the bands cross the other net's strips on met2 / met3 only. Gate pads on top, a met1 strap, a
    met2 pad at its east end (pin g). An s on the rail (VSS / VDD) is still a band: the router joins it.
    For an NMOS a p-tap stripe under the device (VSS, latch-up)."""
    blk = Block(name, ly)
    f = Fet(blk, kind, W, L, nf=nf, gate='top', vt=vt, bulk='None')
    f.place(0, 1.6)
    f.commit()
    f.name, f.gnet = dev or name, g
    f.sd = [s if k % 2 == 0 else d for k in range(nf + 1)]
    wf = f.w
    hb = band or max(0.6, (wf - 1.0) / 2)                  # band height, a gap between the two
    stop, sbot = min(st.top for st in f.strips), max(st.bottom for st in f.strips)
    yd = (stop - 0.05 - hb, stop - 0.05)                   # inside the strips' metal (via1 enclosure)
    ys = (sbot + 0.05, sbot + 0.05 + hb)
    pitch = f.strips[1].center().x - f.strips[0].center().x
    sw = max(0.26, min(0.4, pitch - 0.15))          # widened strips: via1 needs 0.26; met1 spacing 0.14
    x0 = f.strips[0].center().x - sw / 2 - 0.06     # the bands cover the widened end strips' via1
    x1 = f.strips[-1].center().x + sw / 2 + 0.06
    for k, st in enumerate(f.strips):
        xc = st.center().x
        blk.rect('m1', box(xc - sw / 2, st.bottom, xc + sw / 2, st.top))
        y0, y1 = ys if k % 2 == 0 else yd
        blk.via('via1', box(xc - sw / 2, y0, xc + sw / 2, y1), enc=((sw - 0.15) / 2, 0.085))
    for (y0, y1), net in ((yd, d), (ys, s)):
        bb = box(x0, y0, x1, y1)
        blk.rect('m2', bb)
        blk.via('via2', bb)
        blk.rect('m3', bb)
        blk.label('m3', bb, net)
    p0, p1 = min(p.bottom for p in f.pads), max(p.top for p in f.pads)
    p1 = max(p1, p0 + 0.45)
    gx = x1 + 0.6
    blk.rect('m1', box(f.pads[0].left, p0, gx + 0.6, p1))
    gp = box(gx, p0, gx + 0.6, p1)
    blk.via('via1', gp, enc=(0.055, 0.085))
    blk.rect('m2', box(gx, p0, gx + 0.6, p1 + 0.3))
    blk.label('m2', gp, g)
    if kind == 'n':
        tp = box(x0, 0.3, x1, 0.9)
        blk.rect('m1', tp)
        tap_stripe(blk, tp)
        pad = box(x0, 0.3, x0 + 0.6, 0.9)
        blk.via('via1', pad, enc=(0.055, 0.085))
        blk.rect('m2', pad)
        blk.label('m2', pad, 'VSS')
    return blk


def load_part(ly, name, groups, top, R, typ='sky130_fd_pr__res_high_po_1p41', pitch=3.0, bar=3.0, names=None,
              pattern=None, top_bar=None, top_m4=False):
    """Parallel load resistors: groups = [(net, count), ...] left to right (or `pattern` = [net, ...] for
    interdigitated / common-centroid placement); every resistor R from its net's bottom bar to top (a bar over it).
    When `pattern` is given, each unique net gets a full-span met3 bottom bar stacked below the resistors, with
    resistor heads dropping down in met2 and landing on their net's met3 bar via via2. top_bar: optional width
    override for the top supply bar; top_m4: add parallel met4 strap + via3 array on top bar for EM headroom."""
    blk = Block(name, ly)
    k, e = POLY_R[typ]
    L = max((R - e) / k, 0.5)
    nets = list(pattern) if pattern is not None else [net for net, c in groups for _ in range(c)]
    n = len(nets)
    rs = []
    for i in range(n):
        r = PolyRes(blk, L, 1, typ=typ, w=1.41, pad_w=1.2)
        r.place(i * pitch, 0)
        rs.append(r)
    for i, r in enumerate(rs):
        r.meta.update(name=names[i] if names else f'{name}_{i}', nets=[nets[i], top], typ=typ)
    lo = min(h.bottom for r in rs for h in r.heads[0])
    hi = max(h.top for r in rs for h in r.heads[0])
    if pattern is not None:
        uniq = list(dict.fromkeys(nets))
        x0, x1 = rs[0].heads[0][0].left, rs[-1].heads[0][0].right
        gap = 0.5
        for bi, net in enumerate(uniq):
            y1 = lo - 0.4 - bi * (bar + gap)
            y0 = y1 - bar
            bb = box(x0, y0, x1, y1)
            blk.rect('m3', bb)
            blk.label('m3', bb, net)
            for r, rn in zip(rs, nets):
                if rn != net:
                    continue
                h = r.heads[0][0]
                blk.rect('m2', box(h.left, y0, h.right, h.top))
                blk.via('via1', h, enc=(0.055, 0.085))
                blk.via('via2', box(h.left, y0, h.right, y1))
    else:
        i = 0
        for net, c in groups:
            sub = rs[i:i + c]
            bb = box(sub[0].heads[0][0].left, lo - 0.4 - bar, sub[-1].heads[0][0].right, lo - 0.4)
            for r in sub:
                h = r.heads[0][0]
                blk.rect('m2', box(h.left, bb.bottom, h.right, h.top))
                blk.via('via1', h, enc=(0.055, 0.085))
            blk.rect('m2', bb)
            blk.via('via2', bb)
            blk.rect('m3', bb)
            blk.label('m3', bb, net)
            i += c
    tbar = top_bar if top_bar is not None else bar
    tb = box(rs[0].heads[0][1].left, hi + 0.4, rs[-1].heads[0][1].right, hi + 0.4 + tbar)
    for r in rs:
        h = r.heads[0][1]
        blk.rect('m2', box(h.left, h.bottom, h.right, tb.top))
        blk.via('via1', h, enc=(0.055, 0.085))
    blk.rect('m2', tb)
    blk.via('via2', tb)
    blk.rect('m3', tb)
    if top_m4:
        blk.via('via3', tb)
        blk.rect('m4', tb)
    blk.label('m3', tb, top)
    return blk
