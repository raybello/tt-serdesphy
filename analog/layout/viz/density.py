"""DRC-adjacent hygiene from the geometry:

  density      windowed density per layer (WIN x WIN um windows on a STEP grid) against sky130_facts.DENSITY_MAX
  latch-up     distance from every diffusion point to the nearest tap of the right type (n-diff outside nwell ->
               p-tap outside nwell; p-diff in nwell -> n-tap in nwell), against LATCHUP_UM
  antenna      per gate island, the partial (per-layer, magic's model) side-wall ratio of each metal it reaches
               before any diffusion does, against the PDK limit (sky130_facts.ANTENNA)
  utilisation  the same density maps read as routing congestion (met1..met4)
"""
import numpy as np
from scipy import ndimage

import klayout.db as db

import common as C

WIN, STEP = 10.0, 5.0
DENS_LAYERS = ['diff', 'poly', 'li', 'm1', 'm2', 'm3', 'm4', 'capm']


def windows(lay, name):
    a, ext = C.raster(lay.region(name), lay, STEP)
    k = int(round(WIN / STEP))
    if a.shape[0] < k or a.shape[1] < k:
        return np.array([[a.mean()]]), ext, a
    cs = ndimage.uniform_filter(a, size=k, mode='constant')[k // 2 - 0: a.shape[0] - (k - 1) // 2,
                                                             k // 2 - 0: a.shape[1] - (k - 1) // 2]
    return cs, ext, a


def fig_density(lay, block, rev):
    plt = C.plt_setup()
    lays = [L for L in DENS_LAYERS if not lay.region(L).is_empty()]
    n = len(lays)
    cols = 4 if n > 4 else n
    rows = int(np.ceil(n / cols))
    asp = lay.bbox.height() / max(lay.bbox.width(), 1e-6)
    fig, axs = plt.subplots(rows, cols, figsize=(11, rows * (10.0 / cols * asp + 0.75) + 0.9), squeeze=False,
                            constrained_layout=True)
    stats = {}
    im = None
    for ax, L in zip(axs.flat, lays):
        cs, ext, a = windows(lay, L)
        stats[L] = dict(min=float(cs.min()), max=float(cs.max()), mean=float(lay.area(L) / (lay.bbox.width() * lay.bbox.height())))
        im = ax.imshow(a, origin='lower', extent=ext, cmap='cividis', vmin=0, vmax=1, zorder=1)
        lim = C.F.DENSITY_MAX.get(L)
        if lim is not None and a.max() > lim:
            # window density over the limit: red contour on the windowed map
            k = int(round(WIN / STEP))
            sm = ndimage.uniform_filter(a, size=k, mode='nearest')
            ax.contour(sm, levels=[lim], origin='lower', extent=ext, colors=[C.STATUS['critical']], linewidths=1.0,
                       zorder=3)
        ax.set_title(f'{L}\nmean {100 * stats[L]["mean"]:.0f} % · window max {100 * stats[L]["max"]:.0f} %',
                     loc='left', fontsize=8.5,
                     color=C.STATUS['critical'] if lim and stats[L]['max'] > lim else C.INK)
        ax.set_aspect('equal')
        ax.tick_params(labelsize=7)
    for ax in list(axs.flat)[n:]:
        ax.axis('off')
    cb = fig.colorbar(im, ax=axs.ravel().tolist(), shrink=0.8, pad=0.01)
    cb.set_label('coverage (5 µm pixels)')
    C.title(fig, f'Layer density and routing utilisation (red contour: {WIN:.0f} µm window over 60 %)', block, rev)
    return fig, stats


def fig_density_hist(lay, block, rev):
    plt = C.plt_setup()
    fig, ax = plt.subplots(figsize=(9, 3.2))
    data, labs = [], []
    for L in DENS_LAYERS:
        if lay.region(L).is_empty():
            continue
        cs, _, _ = windows(lay, L)
        data.append(100 * cs.ravel())
        labs.append(L)
    bp = ax.boxplot(data, vert=True, patch_artist=True, widths=0.55, showfliers=False)
    for p in bp['boxes']:
        p.set_facecolor('#9cc0ee')
        p.set_edgecolor(C.INK2)
    for med in bp['medians']:
        med.set_color(C.INK)
    for k, d in enumerate(data, 1):
        ax.plot([k], [d.max()], 'v', color=C.STATUS['critical'] if d.max() > 60 else C.INK2, ms=5)
    ax.set_xticks(range(1, len(labs) + 1))
    ax.set_xticklabels(labs)
    ax.axhline(60, color=C.STATUS['critical'], ls=':', lw=1)
    ax.text(len(labs) + 0.45, 61, '60 %', color=C.STATUS['critical'], fontsize=8, ha='right', va='bottom')
    ax.set_ylabel(f'{WIN:.0f} µm window density (%)')
    ax.set_ylim(0, 105)
    C.title(ax, 'Window density per layer (box: quartiles, whiskers 5–95 %; ▼ max)', block, rev)
    return fig


def latchup(lay, step=0.25):
    """Distance map (um) from the nearest correct tap, sampled on diffusion; returns (dist on diff pixels as a
    masked array, ext, worst distance, worst point)."""
    nw = lay.region('nwell')
    diff = lay.region('diff') - lay.region('tap')
    tap = lay.region('tap')
    ndiff, pdiff = diff - nw, diff & nw
    ptap, ntap = tap - nw, tap & nw
    out, ext = None, None
    worst, wpt = 0.0, None
    for d, t in ((ndiff, ptap), (pdiff, ntap)):
        if d.is_empty():
            continue
        dm, ext = C.raster(d, lay, step)
        tm, _ = C.raster(t, lay, step)
        if (tm > 0.25).any():
            dist = ndimage.distance_transform_edt(~(tm > 0.25)) * step
        else:
            dist = np.full(dm.shape, 1e3)
        m = np.where(dm > 0.25, dist, np.nan)
        out = m if out is None else np.fmax(out, m)
    if out is None:
        return None, None, 0.0, None
    if np.isfinite(out).any():
        j, i = np.unravel_index(np.nanargmax(out), out.shape)
        worst = float(out[j, i])
        wpt = (ext[0] + (i + 0.5) * step, ext[2] + (j + 0.5) * step)
    return np.ma.masked_invalid(out), ext, worst, wpt


def fig_latchup(lay, block, rev):
    plt = C.plt_setup()
    from matplotlib.colors import LinearSegmentedColormap
    m, ext, worst, wpt = latchup(lay, step=0.25 if lay.bbox.width() < 300 else 0.5)
    if m is None:
        return None, 0.0
    fig, ax = plt.subplots(figsize=C.figsize(lay))
    lim = C.F.LATCHUP_UM
    cmap = LinearSegmentedColormap.from_list('lu', ['#0ca30c', '#b9d98c', '#fab219', '#ec835a', '#d03b3b'])
    im = ax.imshow(m, origin='lower', extent=ext, cmap=cmap, vmin=0, vmax=lim, zorder=2, interpolation='nearest')
    tap = lay.region('tap')
    for p in tap.each():
        b = p.bbox()
        ax.add_patch(plt.Rectangle((b.left * lay.dbu, b.bottom * lay.dbu), b.width() * lay.dbu, b.height() * lay.dbu,
                                   fc=C.INK2, ec='none', alpha=0.35, zorder=1))
    if wpt:
        ax.plot(*wpt, 'o', mfc='none', mec=C.STATUS['critical'] if worst > lim else C.INK, ms=12, mew=1.5, zorder=6)
        ax.annotate(f'worst {worst:.1f} µm', wpt, xytext=(9, 9), textcoords='offset points', fontsize=8, color=C.INK,
                    zorder=7, bbox=C.LABEL_BOX)
    C.outline(ax, lay, devices=False)
    C.layout_axes(ax, lay)
    C.scalebar(ax, lay)
    cb = fig.colorbar(im, ax=ax, shrink=0.8, pad=0.01, extend='max')
    cb.set_label(f'diffusion to nearest tap (µm); red at the {lim:.0f} µm limit')
    C.title(ax, 'Latch-up: distance from each diffusion to its well / substrate tap (grey: taps)', block, rev)
    return fig, worst


def antenna(lay):
    """[(x, y, layer, ratio, limit)] per gate island and layer (worst per island), magic's partial side-wall
    model; islands that reach diffusion at that layer are protected."""
    ly = lay.ly
    order = ['poly', 'li', 'm1', 'm2', 'm3', 'm4']
    cuts = {'li': ['licon'], 'm1': ['mcon'], 'm2': ['via1'], 'm3': ['via2'], 'm4': ['via3']}
    gates = lay.gates() - lay.region('poly_res')
    if gates.is_empty():
        return []
    best = {}                    # gate polygon bbox key -> (ratio/limit, layer, ratio, x, y)
    for k, top in enumerate(order):
        l2n = db.LayoutToNetlist(lay.it(ly.find_layer(*C.LAYERS['poly'])))
        Lr = {}

        def mk(n):
            li = ly.find_layer(*C.LAYERS[n])
            return l2n.make_layer(li if li is not None else ly.layer(*C.LAYERS[n]), n)
        poly = mk('poly') - mk('poly_res')
        l2n.register(poly, 'pc')
        Lr['poly'] = poly
        diff = mk('diff')
        sd = diff - poly
        l2n.register(sd, 'sd')
        tap = mk('tap')
        l2n.connect(poly)
        l2n.connect(sd)
        l2n.connect(tap)
        prev = poly
        for j in range(1, k + 1):
            L = order[j]
            cut = mk(cuts[L][0])
            m = mk(L)
            Lr[L] = m
            l2n.connect(m)
            l2n.connect(cut)
            if L == 'li':
                l2n.connect(poly, cut)
                l2n.connect(sd, cut)
                l2n.connect(tap, cut)
            else:
                l2n.connect(prev, cut)
            l2n.connect(cut, m)
            prev = m
        l2n.extract_netlist()
        circ = next(iter(l2n.netlist().each_circuit_top_down()), None)
        lim_kind, lim = C.F.ANTENNA[top]
        th = C.F.THICK.get(top, 0.18)                     # poly thickness ~0.18 um
        for net in circ.each_net():
            ps = l2n.shapes_of_net(net, poly, True)
            if ps.is_empty():
                continue
            if not l2n.shapes_of_net(net, sd, True).is_empty() or not l2n.shapes_of_net(net, tap, True).is_empty():
                continue
            g = ps & gates
            if g.is_empty():
                continue
            ga = g.area() * lay.dbu ** 2
            ms = l2n.shapes_of_net(net, Lr[top], True).merged()
            side = ms.perimeter() * lay.dbu * th
            r = side / ga
            c = g.bbox().center()
            key = (g.bbox().left, g.bbox().bottom)
            v = (r / lim, top, r, c.x * lay.dbu, c.y * lay.dbu, ga)
            if key not in best or v[0] > best[key][0]:
                best[key] = v
    return [dict(x=v[3], y=v[4], layer=v[1], ratio=v[2], frac=v[0], gate=v[5]) for v in best.values()]


def fig_antenna(lay, block, rev, ant):
    plt = C.plt_setup()
    if not ant:
        return None
    fig, ax = plt.subplots(figsize=C.figsize(lay))
    C.outline(ax, lay)
    fr = np.array([a['frac'] for a in ant])
    sc = ax.scatter([a['x'] for a in ant], [a['y'] for a in ant], c=fr, cmap='magma_r', vmin=0, vmax=1.0,
                    s=[18 + 40 * min(f, 1.5) for f in fr], edgecolors=C.INK2, linewidths=0.3, zorder=6)
    bad = [a for a in ant if a['frac'] > 1]
    for a in bad:
        ax.plot(a['x'], a['y'], 'o', mfc='none', mec=C.STATUS['critical'], ms=14, mew=1.6, zorder=7)
    for a in sorted(ant, key=lambda a: -a['frac'])[:3]:
        ax.annotate(f"{a['layer']} {a['ratio']:.0f}:1", (a['x'], a['y']), xytext=(6, 6), textcoords='offset points',
                    fontsize=7.5, color=C.INK, zorder=8, bbox=C.LABEL_BOX)
    C.layout_axes(ax, lay)
    C.scalebar(ax, lay)
    cb = fig.colorbar(sc, ax=ax, shrink=0.8, pad=0.01, extend='max')
    cb.set_label('worst antenna ratio / PDK limit (1 = limit)')
    C.title(ax, 'Antenna: each gate island\'s worst per-layer side-wall ratio (red ring: over the limit)', block, rev)
    return fig


def analyse(block, lay, rev, outdir):
    mets, figs, data = [], [], {}
    f, stats = fig_density(lay, block, rev)
    data['density'] = stats
    figs.append(('hyg_density', C.save(f, f'{outdir}/hyg_density.png'),
                 'Coverage of each layer on 5 µm pixels (the routing utilisation for met1–met4); a red contour '
                 'marks 10 µm windows over 60 %. Dark is free room for shields and later rework.'))
    f = fig_density_hist(lay, block, rev)
    figs.append(('hyg_density_hist', C.save(f, f'{outdir}/hyg_density_hist.png'),
                 'Distribution of 10 µm window densities per layer. Boxes under the dotted 60 % line leave the '
                 'clear area the PDK asks for.'))
    for L in ('m1', 'm2', 'm3', 'm4'):
        if L in stats:
            v, note = stats[L]['max'], ''
            if L == 'm3' and not lay.region('capm').is_empty():     # routing only: MIM bottom plates left out
                plates = lay.region('m3').interacting(lay.region('capm'))
                a, _ = C.raster(lay.region('m3') - plates, lay, STEP)
                k = int(round(WIN / STEP))
                v, note = float(ndimage.uniform_filter(a, size=k, mode='constant').max()), 'MIM plates excluded'
            mets.append(C.metric(f'{L} window density max', 100 * v, '%', hi=60, area='Hygiene', fmt='{:.0f}',
                                 note=note))
    f, worst = fig_latchup(lay, block, rev)
    if f:
        figs.append(('hyg_latchup', C.save(f, f'{outdir}/hyg_latchup.png'),
                     'Distance from every diffusion pixel to the nearest tap of its own well or substrate. Green is '
                     'close; the colour reaches red at the 15 µm latch-up limit; the circle is the worst point.'))
        mets.append(C.metric('worst latch-up distance', worst, 'µm', hi=C.F.LATCHUP_UM, area='Hygiene',
                             fmt='{:.1f}'))
    if block != 'tile':
        ant = antenna(lay)
        data['antenna'] = ant
        f = fig_antenna(lay, block, rev, ant)
        if f:
            figs.append(('hyg_antenna', C.save(f, f'{outdir}/hyg_antenna.png'),
                         'Every gate island at its centroid, coloured by its worst per-layer antenna ratio as a '
                         'fraction of the PDK limit (side-wall area of the metal reached before any diffusion over '
                         'the gate area). Pale is safe; red rings exceed the limit.'))
            w = max(ant, key=lambda a: a['frac'])
            mets.append(C.metric('worst antenna ratio / limit', w['frac'], '', hi=1.0, area='Hygiene', fmt='{:.2f}',
                                 note=f"{w['layer']} {w['ratio']:.0f}:1"))
    return mets, figs, data
