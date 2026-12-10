"""Annotated layout renders.

  full        KLayout's render with the sky130 layer properties, on µm axes, device names at their centres, pin
              names, a scale bar (and at the tile the block outlines)
  simplified  diff, poly, met1-met4 and MIM only, flat colours: reads at datasheet size
  nets        one small panel per critical net: that net's metal in colour, everything else grey
"""
import os

import numpy as np

import klayout.db as db

import common as C

LYP = os.path.join(os.environ.get('PDK_ROOT', '/foss/pdks'), 'sky130A', 'libs.tech', 'klayout', 'tech', 'sky130A.lyp')
SIMPLE = [('diff', '#9fd49f', 0.9), ('poly', '#e8907a', 0.85), ('m1', '#2a78d6', 0.45), ('m2', '#6250d6', 0.40),
          ('m3', '#1baf7a', 0.38), ('m4', '#eda100', 0.38), ('capm', '#e87ba4', 0.35)]


def klayout_png(lay, path, w=2000, hide=()):
    import klayout.lay as kl
    lv = kl.LayoutView()
    lv.set_config('background-color', '#ffffff')
    lv.set_config('grid-visible', 'false')
    lv.set_config('text-visible', 'false')
    lv.load_layout(lay.path, 0)
    if os.path.exists(LYP):
        lv.load_layer_props(LYP)
    it = lv.begin_layers()
    while not it.at_end():
        lp = it.current()
        if (lp.source_layer, lp.source_datatype) in hide:
            lp.visible = False
            lv.set_layer_properties(it, lp)
        it.next()
    lv.max_hier()
    bb = lay.bbox
    lv.zoom_box(bb)
    h = max(100, int(w * bb.height() / bb.width()))
    lv.save_image(path, w, h)
    return path


def polys(region, lay, maxn=60000):
    out = []
    for k, p in enumerate(region.each()):
        if k > maxn:
            break
        pts = [(q.x * lay.dbu, q.y * lay.dbu) for q in p.each_point_hull()]
        out.append(pts)
    return out


def fig_full(lay, block, rev, outdir):
    plt = C.plt_setup()
    tmp = os.path.join(C.CACHE, 'render', f'{block}_{rev}.png')
    os.makedirs(os.path.dirname(tmp), exist_ok=True)
    klayout_png(lay, tmp, w=2400 if block == 'tile' else 2000)
    import matplotlib.image as mpimg
    img = mpimg.imread(tmp)
    bb = lay.bbox
    fig, ax = plt.subplots(figsize=C.figsize(lay, width=11))
    ax.imshow(img, extent=(bb.left, bb.right, bb.bottom, bb.top), interpolation='lanczos', zorder=1)
    if block == 'tile':
        from matplotlib.patches import Rectangle
        for inst in lay.top.each_inst():
            b = inst.dbbox()
            if b.width() < 5:
                continue
            n = 'digital macro' if inst.cell.name.startswith(C.DIGITAL) else inst.cell.name
            ax.add_patch(Rectangle((b.left, b.bottom), b.width(), b.height(), fill=False, ec=C.INK, lw=0.8, zorder=3))
            ax.text(b.left + 1, b.top - 1, n, fontsize=7, va='top', color='white', zorder=4,
                    bbox=dict(boxstyle='square,pad=0.15', fc=C.INK, ec='none', alpha=0.7))
    else:
        # device names at their centres (one label per schematic device), small, on a light backing
        seen = {}
        for d in lay.devices:
            if not d['name']:
                continue
            n = d['name'].split('#')[0].lstrip('X')
            b = d['diff']
            seen.setdefault(n, []).append(((b[0] + b[2]) / 2, (b[1] + b[3]) / 2))
        for r in lay.resistors:
            if r.get('name'):
                s = r['segs']
                seen.setdefault(r['name'].lstrip('X'), []).append((np.mean([q[0] for q in s] + [q[2] for q in s]),
                                                                   np.mean([q[1] for q in s] + [q[3] for q in s])))
        fs = 5.5 if len(seen) > 40 else 6.5
        for n, pts in seen.items():
            x, y = np.mean(pts, axis=0)
            ax.text(x, y, n, fontsize=fs, ha='center', va='center', color=C.INK, zorder=5, rotation=90 if len(seen) > 25 else 0,
                    bbox=dict(boxstyle='square,pad=0.1', fc='white', ec='none', alpha=0.65))
    # pins: the top cell's pin texts
    for L, lst in C.LABELS.items():
        li = lay.ly.find_layer(*lst[1])
        if li is None:
            continue
        done = set()
        for s in lay.top.shapes(li).each():
            if s.is_text() and s.text_string not in done:
                done.add(s.text_string)
                ax.annotate(s.text_string, (s.dtext.x, s.dtext.y), xytext=(0, -9), textcoords='offset points',
                            fontsize=6.5, ha='center', color=C.STATUS['critical'], zorder=6,
                            arrowprops=dict(arrowstyle='-', color=C.STATUS['critical'], lw=0.5))
    C.layout_axes(ax, lay, pad=0.03)
    C.scalebar(ax, lay)
    C.title(fig, f'Layout ({bb.width():.1f} × {bb.height():.1f} µm); device names black, pins red', block, rev)
    return fig


def fig_simple(lay, block, rev):
    plt = C.plt_setup()
    from matplotlib.collections import PolyCollection
    fig, ax = plt.subplots(figsize=C.figsize(lay, width=11))
    for L, col, a in SIMPLE:
        r = lay.region(L)
        if r.is_empty():
            continue
        if L == 'm2' or L == 'm3' or L == 'm1':
            pass
        pc = PolyCollection(polys(r, lay), facecolors=col, edgecolors='none', alpha=a, zorder=SIMPLE.index((L, col, a)))
        ax.add_collection(pc)
        ax.plot([], [], 's', color=col, alpha=min(1, a + 0.3), label=L)
    if block == 'tile' and lay.macro_box() is not None:
        mb = lay.macro_box()
        ax.add_patch(plt.Rectangle((mb.left, mb.bottom), mb.width(), mb.height(), fc='#d9d8d4', ec=C.INK2, lw=0.8))
        ax.text((mb.left + mb.right) / 2, (mb.bottom + mb.top) / 2, 'digital macro', ha='center', va='center',
                fontsize=9, color=C.INK2)
    C.outline(ax, lay, devices=False, alpha=0.5)
    C.layout_axes(ax, lay, pad=0.03)
    C.scalebar(ax, lay)
    fig.legend(loc='outside lower center', ncol=7, fontsize=8)
    C.title(fig, 'Simplified layout: diffusion, poly, met1–met4, MIM', block, rev)
    return fig


def fig_nets(lay, block, nets, rev, maxn=8):
    plt = C.plt_setup()
    from matplotlib.collections import PolyCollection
    crit = C.CRITICAL.get(block, {})
    names = [n for n in sorted(crit, key=lambda n: -crit[n]) if n in nets][:maxn]
    if not names:
        return None
    cols = 2
    rows = int(np.ceil(len(names) / cols))
    asp = lay.bbox.height() / lay.bbox.width()
    fig, axs = plt.subplots(rows, cols, figsize=(11, rows * (5.3 * asp + 0.7) + 0.7), squeeze=False)
    grey = []
    for L in ('m1', 'm2', 'm3', 'm4'):
        grey += polys(lay.region(L), lay, 20000)
    lc = {'sd': '#1baf7a', 'poly': '#e8907a', 'li': '#8a8984', 'm1': '#2a78d6', 'm2': '#6250d6', 'm3': '#008300',
          'm4': '#eda100', 'm5': '#e34948', 'capm': '#e87ba4', 'tap': '#8a8984'}
    for ax, n in zip(axs.flat, names):
        ax.add_collection(PolyCollection(grey, facecolors='#e4e3df', edgecolors='none', zorder=1))
        area = 0.0
        for L, r in nets[n].items():
            if L not in lc:
                continue
            ax.add_collection(PolyCollection(polys(r, lay), facecolors=lc[L], edgecolors='none', alpha=0.85, zorder=3))
            if L in ('m1', 'm2', 'm3', 'm4'):
                area += r.area() * lay.dbu ** 2
        ax.set_xlim(lay.bbox.left, lay.bbox.right)
        ax.set_ylim(lay.bbox.bottom, lay.bbox.top)
        ax.set_aspect('equal')
        ax.tick_params(labelsize=7)
        ax.set_title(f'{n} ({C.net_class(block, n)}): {area:.0f} µm² of met1–4', loc='left', fontsize=8.5)
    for ax in list(axs.flat)[len(names):]:
        ax.axis('off')
    for L in ('m1', 'm2', 'm3', 'm4', 'poly', 'sd'):
        fig.axes[0].plot([], [], 's', color=lc[L], label=L)
    fig.legend(loc='outside lower center', ncol=6, fontsize=8)
    C.title(fig, 'Critical nets highlighted (everything else grey)', block, rev)
    return fig


def analyse(block, lay, rev, outdir, nets=None):
    mets, figs, data = [], [], {}
    bb = lay.bbox
    figs.append(('render', C.save(fig_full(lay, block, rev, outdir), f'{outdir}/render.png', width=1600),
                 'The layout as KLayout draws it (sky130 layer colours) on µm axes, with device names and pins. '
                 'Use it to find the devices the heatmaps point at.'))
    figs.append(('render_simple', C.save(fig_simple(lay, block, rev), f'{outdir}/render_simple.png'),
                 'Simplified view (diffusion, poly, met1–met4, MIM in flat colours) for reading the floorplan at '
                 'datasheet size.'))
    if nets is not None:
        f = fig_nets(lay, block, nets, rev)
        if f is not None:
            figs.append(('render_nets', C.save(f, f'{outdir}/render_nets.png'),
                         'Each critical net\'s geometry in colour by layer over the rest of the metal in grey. Short, '
                         'direct shapes are good; long runs beside other nets show where the C in the PEX chart '
                         'comes from.'))
    dev_area = (lay.region('diff') + lay.region('poly_res') + lay.region('capm')).merged().area() * lay.dbu ** 2
    A = bb.width() * bb.height()
    mets.append(C.metric('bounding box', f'{bb.width():.1f} × {bb.height():.1f}', 'µm', area='Size'))
    mets.append(C.metric('area', A, 'µm²', area='Size', fmt='{:.0f}'))
    mets.append(C.metric('device-area utilisation', 100 * dev_area / A, '%', area='Size', fmt='{:.1f}'))
    wl = {}
    for L, w in (('m1', 0.14), ('m2', 0.14), ('m3', 0.3), ('m4', 0.3)):
        r = lay.region(L)
        wl[L] = r.perimeter() * lay.dbu / 2          # ~ length of the wires on the layer (half their perimeter)
    data['wirelength'] = wl
    mets.append(C.metric('wirelength met1–met4 (half perimeter)', sum(wl.values()), 'µm', area='Wiring', fmt='{:.0f}',
                         note=', '.join(f'{k} {v:.0f}' for k, v in wl.items())))
    nv = sum(lay.region(c).count() for c in ('via1', 'via2', 'via3')) if block != 'tile' else None
    if nv is not None:
        mets.append(C.metric('via1–via3 cuts', nv, '', area='Wiring', fmt='{:.0f}'))
    return mets, figs, data
