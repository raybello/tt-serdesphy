"""Floorplan and connectivity: parts (or tile blocks) with name, size and device-area utilisation, and flylines
(the ratsnest: a minimum spanning tree of each net's terminals) with width by criticality and colour by net class.

Placement cost (printed on the figure, a number to compare floorplans): sum over signal nets of
weight x half-perimeter wirelength of the net's terminals (weight from common.CRITICAL, 1 otherwise); terminals
are the devices / resistors on the net (generator metadata), so it measures placement, not routing.
At the tile: the blocks (instances of the tile GDS) and the inter-block nets of layout/gen/tile_nets.py.
"""
import os
import sys

import numpy as np
from scipy.sparse.csgraph import minimum_spanning_tree

import common as C


def terminals(lay):
    """{net: [(x, y)]}: device centres for every net on a device's S/D strips or gate, resistor heads."""
    out = {}
    for d in lay.devices:
        b = d['diff']
        c = ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2)
        for n in set((d.get('sd') or []) + [d.get('g')]):
            if n:
                out.setdefault(n, []).append(c)
    for r in lay.resistors:
        segs = r['segs']
        if not r.get('nets'):
            continue
        a, b = r['nets']
        s0, s1 = segs[0], segs[-1]
        out.setdefault(a, []).append(((s0[0] + s0[2]) / 2, s0[1]))
        out.setdefault(b, []).append(((s1[0] + s1[2]) / 2, s1[1] if r.get('nseg', 1) % 2 == 0 else s1[3]))
    return out


def tile_terminals(lay):
    sys.path.insert(0, os.path.join(C.ANA, 'layout', 'gen'))
    import tile_nets
    import json
    fp = json.load(open(os.path.join(C.ANA, 'layout', 'floorplan', 'floorplan.json')))
    cell_of = {b['inst']: b['cell'] for b in fp['blocks']}
    boxes = {}
    for inst in lay.top.each_inst():
        boxes.setdefault(inst.cell.name, inst.dbbox())
    mb = lay.macro_box()
    out = {}
    for net, terms in tile_nets.edges():
        if net in ('VDPWR', 'VGND'):
            continue
        for t in terms:
            inst = t.split('.')[0]
            if inst == 'macro' and mb is not None:
                p = (mb.right, (mb.bottom + mb.top) / 2)
            elif inst in cell_of:
                cn = next((n for n in boxes if n == cell_of[inst] or n.endswith('__' + cell_of[inst])), None)
                if cn is None:
                    continue
                bb = boxes[cn]
                p = ((bb.left + bb.right) / 2, (bb.bottom + bb.top) / 2)
            else:
                continue                                  # a tile pin
            out.setdefault(net, []).append(p)
    return out


def parts_of(lay):
    if lay.block == 'tile':
        out = []
        for inst in lay.top.each_inst():
            n = inst.cell.name
            if n.startswith(C.DIGITAL):
                n = 'digital macro'
            bb = inst.dbbox()
            if bb.width() < 5:
                continue
            out.append(dict(inst=n, bbox=[bb.left, bb.bottom, bb.right, bb.top]))
        return out
    return lay.parts


def cost(lay, terms):
    crit = C.CRITICAL.get(lay.block, {})
    tot, rows = 0.0, []
    for n, pts in terms.items():
        if C.SUPPLY.match(n) or len(pts) < 2:
            continue
        P = np.array(pts)
        hp = float(np.ptp(P[:, 0]) + np.ptp(P[:, 1]))
        w = crit.get(n, 1)
        tot += w * hp
        rows.append((n, w, hp))
    return tot, sorted(rows, key=lambda r: -r[1] * r[2])


def mst(pts):
    P = np.array(pts)
    D = np.hypot(P[:, None, 0] - P[None, :, 0], P[:, None, 1] - P[None, :, 1])
    T = minimum_spanning_tree(D).tocoo()
    return [((P[i, 0], P[i, 1]), (P[j, 0], P[j, 1])) for i, j in zip(T.row, T.col)]


def util(lay, box):
    from klayout import db
    I = lambda v: int(round(v / lay.dbu))          # noqa: E731
    r = db.Region(db.Box(I(box[0]), I(box[1]), I(box[2]), I(box[3])))
    dev = (lay.region('diff') + lay.region('poly_res') + lay.region('capm')).merged() & r
    return dev.area() / max(r.area(), 1)


def analyse(block, lay, rev, outdir):
    plt = C.plt_setup()
    from matplotlib.patches import Rectangle
    mets, figs, data = [], [], {}
    terms = tile_terminals(lay) if block == 'tile' else terminals(lay)
    tot, rows = cost(lay, terms)
    data['cost'] = tot
    data['nets'] = rows[:30]
    crit = C.CRITICAL.get(block, {})
    fig, ax = plt.subplots(figsize=C.figsize(lay, extra_h=2.0))
    parts = parts_of(lay)
    for k, p in enumerate(parts):
        b = p['bbox']
        u = util(lay, b) if block != 'tile' or 'macro' not in p['inst'] else None
        ax.add_patch(Rectangle((b[0], b[1]), b[2] - b[0], b[3] - b[1], fc='#f0efec', ec=C.INK2, lw=0.8, zorder=1))
        lab = p['inst'].split('/')[-1]
        wide = (b[2] - b[0]) > 0.08 * lay.bbox.width()
        if wide:          # name, size and utilisation inside the part
            txt = f"{lab}\n{b[2] - b[0]:.0f}×{b[3] - b[1]:.0f}" + (f"\n{100 * u:.0f} % dev" if u is not None else '')
            ax.text((b[0] + b[2]) / 2, (b[1] + b[3]) / 2, txt, ha='center', va='center', fontsize=7, color=C.INK2,
                    zorder=2)
        else:             # a narrow part: its name only, rotated along it, above it (no label collisions)
            ax.text((b[0] + b[2]) / 2, b[3] + 0.01 * lay.bbox.height(), lab, ha='center', va='bottom',
                    rotation=90, fontsize=6, color=C.INK2, zorder=2)
    if not parts:
        C.outline(ax, lay)
    else:
        C.outline(ax, lay, parts=False, alpha=0.35)
    drawn = set()
    for n, w, hp in rows[:40]:
        pts = terms[n]
        cls = C.net_class(block, n)
        lw = 0.6 + 0.5 * crit.get(n, 1)
        for (a, b) in mst(pts):
            ax.plot([a[0], b[0]], [a[1], b[1]], color=C.CLASS_COLOR[cls], lw=lw, alpha=0.75, zorder=4,
                    solid_capstyle='round')
        if cls not in drawn:
            ax.plot([], [], color=C.CLASS_COLOR[cls], lw=2, label=cls)
            drawn.add(cls)
    C.layout_axes(ax, lay)
    C.scalebar(ax, lay)
    fig.legend(loc='outside lower center', ncol=5, fontsize=8, title='flylines by net class (width = criticality)',
               title_fontsize=8)
    C.title(fig, f'Floorplan and flylines: weighted placement cost {tot:.0f} µm', block, rev)
    figs.append(('fp_flylines', C.save(fig, f'{outdir}/fp_flylines.png'),
                 'Parts (or blocks) with their size and device-area utilisation, and each net\'s flylines (minimum '
                 'spanning tree of its device terminals) coloured by class, thicker for the critical nets. Short '
                 'thick lines and few long clock lines across high-Z areas mean a good placement; the number in the '
                 'title is the weighted half-perimeter cost.'))
    mets.append(C.metric('weighted placement cost (HPWL)', tot, 'µm', area='Wiring', fmt='{:.0f}'))
    cr = [(n, hp) for n, w, hp in rows if n in crit]
    if cr:
        mets.append(C.metric('critical-net HPWL sum', sum(hp * crit[n] for n, hp in cr), 'µm', area='Wiring',
                             fmt='{:.0f}'))
    return mets, figs, data
