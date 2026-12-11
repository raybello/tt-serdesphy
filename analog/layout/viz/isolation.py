"""Noise isolation.

Block level: distance transform from every clock-class (aggressor) net's shapes, the bias / high-Z (victim)
nets drawn on top; per victim the nearest aggressor and its distance.
Tile level: aggressor blocks (digital macro, tx_cml, the PLL's PFD / divider / VCO, the samplers) and victim
blocks (loop filter, rx_la, bias); the distance between each victim and its nearest aggressor, the tap rows
crossed on the straight line between them, and a substrate resistive-mesh proxy: the substrate as a coarse grid of
equal conductances, every tap pixel tied to ground through its tap coverage, 1 A injected over each aggressor's
area; the mean potential over each victim is the relative noise transfer (dB, normalised to the worst pair).
"""
import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as spl
from scipy import ndimage

import klayout.db as db

import common as C

AGG_BLOCKS = {'digital macro': None, 'tx_cml': None, 'pll_pfd': None, 'pll_div': None, 'pll_vco': None,
              'rx_samplers': None}
VIC_BLOCKS = {'pll_lf': None, 'rx_la': None, 'serdes_bias': None, 'pll_cp': None}


def block_dist(lay, nets, block, rev, outdir):
    """Same-layer distance from victims to clock-class metal (a crossing one layer apart is a right-angle crossing,
    allowed; its coupling is in the PEX coupling matrix)."""
    plt = C.plt_setup()
    step = 0.25 if lay.bbox.width() < 200 else 0.5
    LS = ('li', 'm1', 'm2', 'm3', 'm4')
    agg = {L: db.Region() for L in LS}
    for n, sh in nets.items():
        if C.net_class(block, n) == 'clock':
            for L in LS:
                if L in sh:
                    agg[L] += sh[L]
    vic = {n: sh for n, sh in nets.items() if C.net_class(block, n) in C.VICTIM}
    if all(r.is_empty() for r in agg.values()) or not vic:
        return None, {}
    dist, ext = {}, None
    for L in LS:
        a, ext = C.raster(agg[L].merged(), lay, step)
        dist[L] = ndimage.distance_transform_edt(~(a > 0.2)) * step if (a > 0.2).any() else np.full(a.shape, 1e3)
    dall = np.minimum.reduce([dist[L] for L in LS])
    res = {}
    fig, ax = plt.subplots(figsize=C.figsize(lay))
    im = ax.imshow(np.minimum(dall, 10), origin='lower', extent=ext, cmap='viridis', vmin=0, vmax=10, zorder=1)
    for n, sh in vic.items():
        best = None
        for L in LS:
            if L not in sh:
                continue
            v, _ = C.raster(sh[L], lay, step)
            m = v > 0.2
            if not m.any():
                continue
            d = float(dist[L][m].min())
            best = d if best is None else min(best, d)
            ys, xs = np.nonzero(m)
            ax.scatter(ext[0] + (xs + 0.5) * step, ext[2] + (ys + 0.5) * step, s=0.6,
                       c=C.CLASS_COLOR[C.net_class(block, n)], marker='s', lw=0, alpha=0.6, zorder=3)
        if best is not None:
            res[n] = best
    C.outline(ax, lay, devices=False, color='white', alpha=0.5)
    C.layout_axes(ax, lay)
    C.scalebar(ax, lay)
    cb = fig.colorbar(im, ax=ax, shrink=0.8, pad=0.01, extend='max')
    cb.set_label('distance to the nearest clock-class metal, any layer (µm)')
    worst = sorted(res.items(), key=lambda t: t[1])[:4]
    C.title(fig, 'Distance from clock-class nets (dark = close), victims on top; closest on the same layer: ' +
            ', '.join(f'{n} {d:.1f} µm' for n, d in worst), block, rev)
    return fig, res


def tile_blocks(lay):
    out = {}
    for inst in lay.top.each_inst():
        n = inst.cell.name
        if n.startswith(C.DIGITAL):
            n = 'digital macro'
        bb = inst.dbbox()
        if bb.width() > 5:
            out[n] = bb
    # the PLL's own parts (pll_vco, pll_lf, ...) from its metadata, moved to where the pll sits
    pll = out.pop('pll', None)
    if pll is not None:
        import json
        mp = C.fetch(C.rel_meta('pll'), lay.rev)
        if mp:
            m = json.load(open(mp))
            ox, oy = pll.left - m['bbox'][0], pll.bottom - m['bbox'][1]
            for p in m['parts']:
                if '/' in p['inst'] or p['inst'] == 'io':
                    continue
                b = p['bbox']
                out[f"pll_{p['inst']}"] = db.DBox(b[0] + ox, b[1] + oy, b[2] + ox, b[3] + oy)
    return out


def substrate(lay, blocks, aggs, vics, step=2.0):
    bb = lay.bbox
    tap, ext = C.raster(lay.region('tap', all_cells=True) - lay.region('nwell', all_cells=True), lay, step)
    ny, nx = tap.shape
    N = nx * ny
    g = 1.0
    gt = 50.0 * tap.ravel()                       # tap coverage -> conductance to ground
    idx = np.arange(N).reshape(ny, nx)
    rows, cols, vals = [], [], []
    for a, b in ((idx[:, :-1], idx[:, 1:]), (idx[:-1, :], idx[1:, :])):
        a, b = a.ravel(), b.ravel()
        rows += [a, b, a, b]
        cols += [a, b, b, a]
        vals += [np.full(a.size, g)] * 2 + [np.full(a.size, -g)] * 2
    G = sp.csr_matrix((np.concatenate(vals), (np.concatenate(rows), np.concatenate(cols))), shape=(N, N))
    G = G + sp.diags(gt + 1e-4)
    lu = spl.splu(G.tocsc())

    def mask(b):
        m = np.zeros((ny, nx), bool)
        i0, i1 = int((b.left - ext[0]) / step), int(np.ceil((b.right - ext[0]) / step))
        j0, j1 = int((b.bottom - ext[2]) / step), int(np.ceil((b.top - ext[2]) / step))
        m[max(j0, 0):max(j1, 1), max(i0, 0):max(i1, 1)] = True
        return m
    T = np.zeros((len(aggs), len(vics)))
    maps = {}
    for i, a in enumerate(aggs):
        m = mask(blocks[a])
        inj = m.ravel() / max(m.sum(), 1)
        v = lu.solve(inj).reshape(ny, nx)
        maps[a] = v
        for j, w in enumerate(vics):
            T[i, j] = v[mask(blocks[w])].mean()
    return T, maps, ext, tap


def taps_between(lay, b1, b2):
    """Tap stripes / ring sides crossed by the straight line between the nearest points of two boxes."""
    cx = (max(b1.left, b2.left) + min(b1.right, b2.right)) / 2 if b1.right > b2.left and b2.right > b1.left else None
    cy = (max(b1.bottom, b2.bottom) + min(b1.top, b2.top)) / 2 if b1.top > b2.bottom and b2.top > b1.bottom else None
    p1 = (cx if cx is not None else (b1.right if b1.right < b2.left else b1.left),
          cy if cy is not None else (b1.top if b1.top < b2.bottom else b1.bottom))
    p2 = (cx if cx is not None else (b2.left if b1.right < b2.left else b2.right),
          cy if cy is not None else (b2.bottom if b1.top < b2.bottom else b2.top))
    I = lambda v: int(round(v / lay.dbu))          # noqa: E731
    e = db.Edges([db.Edge(I(p1[0]), I(p1[1]), I(p2[0]), I(p2[1]))])
    hits = lay.region('tap').interacting(e)
    return hits.count(), p1, p2


def box_dist(a, b):
    dx = max(0, max(a.left, b.left) - min(a.right, b.right))
    dy = max(0, max(a.bottom, b.bottom) - min(a.top, b.top))
    return float(np.hypot(dx, dy))


def tile(lay, rev, outdir):
    plt = C.plt_setup()
    from matplotlib.patches import Rectangle
    mets, figs, data = [], [], {}
    blocks = tile_blocks(lay)
    aggs = [n for n in blocks if n in AGG_BLOCKS or n in ('pll_pfd', 'pll_div', 'pll_vco') or
            n.replace('pll_', '') in ('pfd', 'div', 'vco')]
    vics = [n for n in blocks if n in VIC_BLOCKS or n in ('pll_lf', 'pll_cp') or n.replace('pll_', '') in ('lf', 'cp')]
    pairs = []
    for v in vics:
        best = min(((box_dist(blocks[v], blocks[a]), a) for a in aggs), default=None)
        if best:
            nt, p1, p2 = taps_between(lay, blocks[v], blocks[best[1]])
            pairs.append(dict(victim=v, aggressor=best[1], dist=best[0], taps=nt, p1=p1, p2=p2))
    data['pairs'] = pairs
    T, maps, ext, tap = substrate(lay, blocks, aggs, vics)
    data['transfer'] = dict(aggs=aggs, vics=vics, T=T.tolist())
    fig, ax = plt.subplots(figsize=(11, 4.9))
    tot = sum(maps.values())
    im = ax.imshow(20 * np.log10(tot / tot.max() + 1e-6), origin='lower', extent=ext, cmap='magma', vmin=-60, vmax=0,
                   zorder=1)
    ax.set_xlim(lay.bbox.left, lay.bbox.right)
    ax.set_ylim(lay.bbox.bottom, lay.bbox.top)
    ax.set_aspect('equal')
    ax.set_xlabel('x (µm)')
    ax.set_ylabel('y (µm)')
    cb = fig.colorbar(im, ax=ax, shrink=0.8, pad=0.01)
    cb.set_label('substrate potential from all aggressors (dB, relative)')
    ax.plot([], [], 's', mfc='none', mec=C.STATUS['critical'], label='aggressor')
    ax.plot([], [], 's', mfc='none', mec=C.SERIES[0], label='victim')
    fig.legend(loc='outside lower center', ncol=2, fontsize=8)
    C.title(fig, 'Tile zoning: aggressor (red) and victim (blue) blocks, nearest-aggressor distance, substrate '
                 'noise proxy (taps as ground ties)', 'tile', rev)
    # labels last, once limits, colour bar, legend and title have fixed the layout: their extents are final
    fig.canvas.draw()
    fig.set_layout_engine('none')                         # freeze it, so the placement checked here is what is saved
    rend = fig.canvas.get_renderer()
    taken = []                                            # display-space boxes of the block labels
    for n, b in blocks.items():
        col = C.STATUS['critical'] if n in aggs else C.SERIES[0] if n in vics else C.INK2
        ax.add_patch(Rectangle((b.left, b.bottom), b.width(), b.height(), fill=False, ec=col, lw=1.4 if col != C.INK2 else 0.6,
                               zorder=4))
        t = ax.text(b.left + 1, b.top - 1, n, fontsize=6.5, va='top', color='white', zorder=5,
                    bbox=dict(boxstyle='square,pad=0.15', fc=C.INK, ec='none', alpha=0.6))
        taken.append(t.get_window_extent(rend).expanded(1.05, 1.15))
    for p in pairs:
        ax.annotate('', p['p2'], p['p1'], arrowprops=dict(arrowstyle='<->', color='white', lw=1.0), zorder=6)
        mx, my = (p['p1'][0] + p['p2'][0]) / 2, (p['p1'][1] + p['p2'][1]) / 2
        # the distance label goes above the arrow, else below / left / right of it: wherever it covers no block
        # label and no other distance label
        for dx, dy, ha, va in ((0, 4, 'center', 'bottom'), (0, -4, 'center', 'top'), (-6, 0, 'right', 'center'),
                               (6, 0, 'left', 'center')):
            t = ax.annotate(f"{p['dist']:.0f} µm", (mx, my), xytext=(dx, dy), textcoords='offset points',
                            color='white', fontsize=7, zorder=7, ha=ha, va=va,
                            bbox=dict(boxstyle='square,pad=0.15', fc=C.INK, ec='none', alpha=0.6))
            e = t.get_window_extent(rend)
            if not any(e.overlaps(o) for o in taken):
                break
            t.remove()
        else:
            t = ax.annotate(f"{p['dist']:.0f} µm", (mx, my), xytext=(0, 4), textcoords='offset points',
                            color='white', fontsize=7, zorder=7, ha='center', va='bottom',
                            bbox=dict(boxstyle='square,pad=0.15', fc=C.INK, ec='none', alpha=0.6))
        taken.append(t.get_window_extent(rend))
    figs.append(('iso_tile', C.save(fig, f'{outdir}/iso_tile.png'),
                 'Aggressor blocks (red) and victim blocks (blue) on the tile, the distance from each victim to its '
                 'nearest aggressor, and a substrate resistive-mesh proxy (taps tie the substrate to ground): the '
                 'colour is the noise potential all aggressors together leave in the substrate. Victims should sit '
                 'in dark areas.'))
    if T.size:
        Tn = 20 * np.log10(T / T.max())
        fig, ax = plt.subplots(figsize=(7.5, 0.5 * len(aggs) + 1.8))
        im = ax.imshow(Tn, cmap='magma', vmin=-40, vmax=0, aspect='auto')     # fill the width the title sets
        ax.set_xticks(range(len(vics)))
        ax.set_xticklabels(vics, rotation=30, ha='right')
        ax.set_yticks(range(len(aggs)))
        ax.set_yticklabels(aggs)
        for i in range(len(aggs)):
            for j in range(len(vics)):
                ax.text(j, i, f'{Tn[i, j]:.0f}', ha='center', va='center', fontsize=7.5,
                        color='white' if Tn[i, j] < -20 else C.INK)
        cb = fig.colorbar(im, ax=ax, shrink=0.8)
        cb.set_label('relative substrate transfer (dB)')
        C.title(fig, 'Substrate noise transfer, aggressor → victim (0 dB = worst pair)', 'tile', rev)
        figs.append(('iso_transfer', C.save(fig, f'{outdir}/iso_transfer.png'),
                     'Relative substrate noise transfer from each aggressor block to each victim block from the '
                     'resistive-mesh proxy, normalised to the worst pair. More negative is better isolated.'))
    if pairs:
        w = min(pairs, key=lambda p: p['dist'])
        mets.append(C.metric('min victim–aggressor distance', w['dist'], 'µm', lo=10, area='Isolation', fmt='{:.1f}',
                             note=f"{w['victim']} – {w['aggressor']} ({w['taps']} tap rows between)"))
    return mets, figs, data


def analyse(block, lay, rev, outdir, nets=None):
    if block == 'tile':
        return tile(lay, rev, outdir)
    mets, figs, data = [], [], {}
    if nets is None:
        return mets, figs, data
    fig, res = block_dist(lay, nets, block, rev, outdir)
    data['victims'] = res
    if fig is not None:
        figs.append(('iso_dist', C.save(fig, f'{outdir}/iso_dist.png'),
                     'Distance from the nearest clock-class metal (switching nets) across the block, with the bias and '
                     'high-impedance nets drawn on top (purple / blue). Victims in bright (far) areas are well '
                     'isolated; the title lists the closest.'))
        if res:
            n, d = min(res.items(), key=lambda t: t[1])
            mets.append(C.metric('min victim-net to clock-net distance', d, 'µm', lo=0.5, area='Isolation', fmt='{:.2f}',
                                 note=n))
    return mets, figs, data
