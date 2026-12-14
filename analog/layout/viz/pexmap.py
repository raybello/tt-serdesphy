"""Parasitics of a block from its magic R + C extraction (analog/layout/pex/<block>.spice) and its geometry.

    caps(block)            per net: total C, C to supply / substrate, coupling to each other net (fF)
    resist(block)          per net: driver-to-load effective R and Elmore delay over the extracted R network
    figures: C bar chart (top nets, schematic reference lines), coupling matrix (clustered by net class,
    clock-to-high-Z couplings flagged), C-density map (signal nets, from geometry and the PDK's area / fringe C),
    coupling-site map (where clock-class shapes run next to victim nets), R / Elmore bars.
"""
import json
import os
import re
from collections import defaultdict

import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as spl

import klayout.db as db

import common as C

SUFFIX = re.compile(r'\.(t|n)\d+$')
CD_MAX = 0.15          # fF / um^2: the C-density colour scale, fixed for every block and revision


def base(node):
    return SUFFIX.sub('', node)


def _val(s):
    m = re.match(r'([0-9.eE+-]+)\s*([a-zA-Z]*)', s)
    x = float(m.group(1))
    u = m.group(2).lower()
    return x * {'f': 1e-15, 'p': 1e-12, 'n': 1e-9, 'u': 1e-6, 'm': 1e-3, 'k': 1e3, 'a': 1e-18, '': 1}.get(u[:1], 1)


def parse(path):
    """Caps [(a, b, F)], resistors [(a, b, ohm)], ports from a magic / pexfix netlist."""
    caps, res, ports = [], [], []
    for ln in open(path):
        t = ln.split()
        if not t:
            continue
        if t[0].lower() == '.subckt':
            ports = [p for p in t[2:] if '=' not in p]
        elif t[0][0] in 'Cc' and len(t) >= 4:
            caps.append((t[1], t[2], _val(t[3])))
        elif t[0][0] in 'Rr' and len(t) >= 4:
            res.append((t[1], t[2], _val(t[3])))
    return caps, res, ports


def caps(path):
    """{net: dict(total, supply, coupling: {other: fF})} with nets by base name (.tN / .nN merged); unnamed
    magic nodes (a_x_y#) become 'unnamed'."""
    cl, _, _ = parse(path)
    out = defaultdict(lambda: dict(total=0.0, supply=0.0, coupling=defaultdict(float)))
    for a, b, c in cl:
        a, b = base(a), base(b)
        a = 'unnamed' if '#' in a else a
        b = 'unnamed' if '#' in b else b
        f = c * 1e15
        if a == b:
            continue
        for x, y in ((a, b), (b, a)):
            out[x]['total'] += f
            if C.SUPPLY.match(y) or y == '0':
                out[x]['supply'] += f
            else:
                out[x]['coupling'][y] += f
    return {k: dict(v, coupling=dict(v['coupling'])) for k, v in out.items()}


def resist(path):
    """{net: dict(rmax, rmean, elmore_ps (max), n_term, root)}: the net's R network from the root (the node named
    exactly as the net, else its first terminal) to every device terminal (.tN); the net's total C spread evenly
    over its R-network nodes for the Elmore delay."""
    cl, rl, ports = parse(path)
    ctot = defaultdict(float)
    for a, b, c in cl:
        if base(a) != base(b):
            ctot[base(a)] += c
            ctot[base(b)] += c
    by = defaultdict(list)
    for a, b, r in rl:
        if base(a) == base(b):
            by[base(a)].append((a, b, r))
    out = {}
    for net, rs in by.items():
        nodes = sorted({x for a, b, _ in rs for x in (a, b)})
        idx = {n: i for i, n in enumerate(nodes)}
        n = len(nodes)
        rows, cols, vals = [], [], []
        for a, b, r in rs:
            g = 1.0 / max(r, 1e-3)
            i, j = idx[a], idx[b]
            rows += [i, j, i, j]
            cols += [i, j, j, i]
            vals += [g, g, -g, -g]
        G = sp.csr_matrix((vals, (rows, cols)), shape=(n, n))
        terms = [x for x in nodes if re.search(r'\.t\d+$', x)]
        root = net if net in idx else (terms[0] if terms else nodes[0])
        keep = [i for i in range(n) if i != idx[root]]
        Gr = G[keep][:, keep].tocsc()
        try:
            lu = spl.splu(Gr + sp.identity(len(keep)) * 1e-12)
        except Exception:
            continue
        pos = {k: i for i, k in enumerate(keep)}
        cnode = np.full(len(keep), ctot.get(net, 0.0) / max(n, 1))
        tau = lu.solve(cnode)                                 # Elmore: (G^-1 c)
        rt = []
        for t in terms:
            if t == root:
                continue
            e = np.zeros(len(keep))
            e[pos[idx[t]]] = 1.0
            rt.append(lu.solve(e)[pos[idx[t]]])
        if not rt:
            continue
        out[net] = dict(rmax=float(max(rt)), rmean=float(np.mean(rt)), n_term=len(terms), root=root,
                        elmore_ps=float(max(tau[pos[idx[t]]] for t in terms if t != root) * 1e12))
    return out


# ------------------------------------------------------------------ figures
def fig_cbars(block, cp, rev, top=16):
    plt = C.plt_setup()
    crit = C.CRITICAL.get(block, {})
    names = [n for n in cp if n != 'unnamed' and not C.SUPPLY.match(n)]
    names.sort(key=lambda n: (-(n in crit), -cp[n]['total']))
    names = sorted(names[:top], key=lambda n: -cp[n]['total'])
    if not names:
        return None
    sup = np.array([cp[n]['supply'] for n in names])
    cpl = np.array([cp[n]['total'] - cp[n]['supply'] for n in names])
    fig, ax = plt.subplots(figsize=(10, 0.32 * len(names) + 1.6))
    y = np.arange(len(names))[::-1]
    ax.barh(y, sup, color=C.SERIES[0], height=0.62, label='to supply / substrate')
    ax.barh(y, cpl, left=sup, color=C.SERIES[1], height=0.62, label='coupling to signal nets', ec=C.SURFACE, lw=1)
    ax.set_yticks(y)
    ax.set_yticklabels([f'{n}' + (' ★' if n in crit else '') for n in names])
    for k, n in enumerate(names):
        cls = C.net_class(block, n)
        ax.get_yticklabels()[k].set_color(C.CLASS_COLOR[cls] if cls != 'signal' else C.INK)
        ax.text(sup[k] + cpl[k], y[k], f'  {cp[n]["total"]:.1f}', va='center', fontsize=7.5, color=C.INK2)
    ref = C.REF_C.get(block, {})
    for n, v in ref.items():
        if n in names:
            k = names.index(n)
            ax.plot([v, v], [y[k] - 0.42, y[k] + 0.42], color=C.INK, lw=1.4, ls='--')
    if ref:
        ax.plot([], [], color=C.INK, ls='--', label='schematic wiring C (Cw)')
    ax.set_xlim(0, 1.15 * max(sup + cpl))
    ax.set_xlabel('capacitance (fF)')
    fig.legend(loc='outside lower center', ncol=3, fontsize=8)
    C.title(ax, 'Extracted net capacitance (★ critical; label colour = net class)', block, rev)
    return fig


def fig_matrix(block, cp, rev, top=18, flag=0.2):
    plt = C.plt_setup()
    from matplotlib.colors import LogNorm
    names = [n for n in cp if n != 'unnamed' and not C.SUPPLY.match(n)]
    crit = C.CRITICAL.get(block, {})
    names.sort(key=lambda n: (-(n in crit), -sum(cp[n]['coupling'].values())))
    names = names[:top]
    if len(names) < 2:
        return None, []
    order = ['clock', 'signal', 'bias', 'highz']
    names.sort(key=lambda n: (order.index(C.net_class(block, n)), n))
    k = len(names)
    M = np.zeros((k, k))
    for i, a in enumerate(names):
        for j, b in enumerate(names):
            M[i, j] = cp[a]['coupling'].get(b, 0.0)
    vmax = max(M.max(), 1.0)
    fig, ax = plt.subplots(figsize=(8.6, 7.6))
    im = ax.imshow(np.where(M > 0, M, np.nan), cmap='magma_r', norm=LogNorm(vmin=0.01, vmax=vmax))
    ax.set_xticks(range(k))
    ax.set_yticks(range(k))
    ax.set_xticklabels(names, rotation=90, fontsize=7.5)
    ax.set_yticklabels(names, fontsize=7.5)
    for lab in ax.get_xticklabels() + ax.get_yticklabels():
        cls = C.net_class(block, lab.get_text())
        lab.set_color(C.CLASS_COLOR[cls] if cls != 'signal' else C.INK)
    flagged = []
    for i, a in enumerate(names):
        for j, b in enumerate(names):
            ca, cb = C.net_class(block, a), C.net_class(block, b)
            if i < j and M[i, j] >= flag and ((ca == 'clock' and cb in C.VICTIM) or (cb == 'clock' and ca in C.VICTIM)):
                flagged.append((a, b, M[i, j]))
                for (u, v) in ((i, j), (j, i)):
                    ax.add_patch(plt.Rectangle((v - 0.5, u - 0.5), 1, 1, fill=False, ec=C.STATUS['critical'], lw=1.8))
    cb = fig.colorbar(im, ax=ax, shrink=0.8)
    cb.set_label('coupling capacitance (fF, log)')
    ax.set_xlim(-0.5, k - 0.5)
    ax.set_ylim(k - 0.5, -0.5)
    C.title(ax, f'Net-to-net coupling (red box: clock to high-Z / bias ≥ {flag} fF)', block, rev)
    return fig, sorted(flagged, key=lambda t: -t[2])


def cdensity(lay, nets, step):
    """fF per um^2 of signal-net capacitance to substrate, from geometry and the PDK area / fringe C."""
    tot = None
    for name, shapes in nets.items():
        if C.SUPPLY.match(name):
            continue
        for L, reg in shapes.items():
            if L not in C.F.AREA_C:
                continue
            a, ext = C.raster(reg, lay, step)
            e = reg.edges().extended_in(10)
            p, _ = C.raster(e, lay, step)
            v = C.F.AREA_C[L] * a + C.F.FRINGE_C[L] * p / 0.01
            tot = v if tot is None else tot + v
    return tot, ext


def coupling_sites(lay, nets, block, step, reach=0.6):
    """Where clock-class shapes come within reach um of a victim net (same layer) or overlap it on the next
    layer: overlap area per window (um^2 per um^2)."""
    vic = [n for n in nets if C.net_class(block, n) in C.VICTIM]
    agg = [n for n in nets if C.net_class(block, n) == 'clock']
    if not vic or not agg:
        return None, None
    d = int(round(reach / lay.dbu))
    hit = db.Region()
    ML = ['li', 'm1', 'm2', 'm3', 'm4', 'm5']
    A = {L: db.Region() for L in ML}
    for n in agg:
        for L in ML:
            if L in nets[n]:
                A[L] += nets[n][L]
    for n in vic:
        for L, r in nets[n].items():
            if L not in ML:
                continue
            k = ML.index(L)
            hit += r.sized(d) & A[L]
            for kk in (k - 1, k + 1):
                if 0 <= kk < len(ML):
                    hit += r & A[ML[kk]]
    a, ext = C.raster(hit.merged(), lay, step)
    return a, ext


def fig_maps(block, lay, nets, rev):
    plt = C.plt_setup()
    step = max(0.5, round(max(lay.bbox.width(), lay.bbox.height()) / 120, 1))
    cd, ext = cdensity(lay, nets, step)
    cs, _ = coupling_sites(lay, nets, block, step)
    figs = {}
    if cd is not None:
        fig, ax = plt.subplots(figsize=C.figsize(lay))
        im = ax.imshow(np.ma.masked_less_equal(cd, 0), origin='lower', extent=ext, cmap='viridis',
                       vmin=0, vmax=CD_MAX, zorder=1)                # fixed scale: before / after comparable
        C.outline(ax, lay)
        C.layout_axes(ax, lay)
        C.scalebar(ax, lay)
        cb = fig.colorbar(im, ax=ax, shrink=0.8, pad=0.01)
        cb.set_label('signal-net C to substrate (fF / µm²)')
        C.title(ax, 'Where the signal-net capacitance is (geometry × PDK area / fringe C)', block, rev)
        figs['cdensity'] = fig
    if cs is not None:
        fig, ax = plt.subplots(figsize=C.figsize(lay))
        tot = cs.sum() * step * step
        im = ax.imshow(np.ma.masked_less_equal(cs, 0), origin='lower', extent=ext, cmap='magma_r', vmin=0,
                       vmax=1.0, zorder=2)
        for n, shapes in nets.items():
            cls = C.net_class(block, n)
            if cls in ('clock',) or cls in C.VICTIM:
                for L in ('m1', 'm2', 'm3', 'm4'):
                    if L in shapes:
                        for p in shapes[L].each():
                            b = p.bbox()
                            ax.add_patch(plt.Rectangle((b.left * lay.dbu, b.bottom * lay.dbu), b.width() * lay.dbu,
                                                       b.height() * lay.dbu, color=C.CLASS_COLOR[cls], alpha=0.18,
                                                       lw=0, zorder=1))
        C.outline(ax, lay, devices=False)
        C.layout_axes(ax, lay)
        C.scalebar(ax, lay)
        cb = fig.colorbar(im, ax=ax, shrink=0.8, pad=0.01)
        cb.set_label('clock / victim proximity (µm² per µm²)')
        ax.plot([], [], 's', color=C.CLASS_COLOR['clock'], alpha=0.5, label='clock-class metal')
        ax.plot([], [], 's', color=C.CLASS_COLOR['highz'], alpha=0.5, label='high-Z / bias metal')
        fig.legend(loc='outside lower center', fontsize=7.5, ncol=2)
        C.title(ax, f'Clock-to-victim coupling sites (within 0.6 µm, or overlapping one layer apart): '
                    f'{tot:.1f} µm²', block, rev)
        figs['coupling_sites'] = (fig, tot)
    return figs


def fig_resist(block, rr, rev):
    plt = C.plt_setup()
    crit = C.CRITICAL.get(block, {})
    names = [n for n in rr if not C.SUPPLY.match(n) and '#' not in n]
    names.sort(key=lambda n: (-(n in crit), -rr[n]['rmax']))
    names = sorted(names[:14], key=lambda n: -rr[n]['rmax'])
    if not names:
        return None
    fig, axs = plt.subplots(1, 2, figsize=(10, 0.3 * len(names) + 1.8), sharey=True)
    y = np.arange(len(names))[::-1]
    axs[0].barh(y, [rr[n]['rmax'] for n in names], color=C.SERIES[0], height=0.62)
    axs[1].barh(y, [rr[n]['elmore_ps'] for n in names], color=C.SERIES[6], height=0.62)
    axs[0].set_yticks(y)
    axs[0].set_yticklabels([n + (' ★' if n in crit else '') for n in names])
    axs[0].set_xlabel('worst root-to-terminal R (Ω)')
    axs[1].set_xlabel('Elmore delay, net C spread on its R network (ps)')
    axs[0].set_xlim(0, 1.2 * max(rr[n]['rmax'] for n in names))
    axs[1].set_xlim(0, 1.2 * max(rr[n]['elmore_ps'] for n in names))
    for k, n in enumerate(names):
        axs[0].text(rr[n]['rmax'], y[k], f" {rr[n]['rmax']:.0f}", va='center', fontsize=7.5, color=C.INK2)
        axs[1].text(rr[n]['elmore_ps'], y[k], f" {rr[n]['elmore_ps']:.2f}", va='center', fontsize=7.5, color=C.INK2)
    C.title(fig, 'Wiring resistance of each net (extracted R network)', block, rev)
    return fig


def analyse(block, lay, rev, outdir, nets=None):
    """Figures and metrics for one block. Returns (metrics, figures[(name, caption)], data)."""
    path = C.fetch(C.rel_pex(block), lay.rev)
    mets, figs, data = [], [], {}
    if path is None:
        return mets, figs, data
    cp = caps(path)
    rr = resist(path)
    data['caps'] = {k: dict(total=v['total'], supply=v['supply']) for k, v in cp.items()}
    data['resist'] = rr
    crit = C.CRITICAL.get(block, {})
    cc = [(n, cp[n]['total']) for n in crit if n in cp]
    if cc:
        n, v = max(cc, key=lambda t: t[1])
        mets.append(C.metric('worst critical-net C', v, 'fF', area='Parasitics', note=n))
        mets.append(C.metric('critical-net C, weighted sum', sum(crit[n] * cp[n]['total'] for n in crit if n in cp),
                             'fF', area='Parasitics', fmt='{:.0f}'))
    f = fig_cbars(block, cp, rev)
    if f:
        figs.append(('pex_cbars', C.save(f, f'{outdir}/pex_cbars.png'),
                     'Extracted capacitance of the block\'s main nets, split into C to supply / substrate (blue) '
                     'and coupling to other signal nets (orange); ★ marks the nets that set performance. '
                     'Shorter bars are better; a dashed line is the wiring C the schematic already assumes.'))
    f, flagged = fig_matrix(block, cp, rev)
    worst = 0.0
    for a, b, v in flagged:
        worst = max(worst, v)
    allc = [(a, b, cp[a]['coupling'].get(b, 0)) for a in cp for b in cp
            if a < b and ((C.net_class(block, a) == 'clock' and C.net_class(block, b) in C.VICTIM) or
                          (C.net_class(block, b) == 'clock' and C.net_class(block, a) in C.VICTIM))]
    if allc:
        a, b, v = max(allc, key=lambda t: t[2])
        mets.append(C.metric('worst clock-to-high-Z coupling', v, 'fF', hi=1.0, area='Parasitics',
                             note=f'{a} – {b}'))
    data['flagged'] = flagged
    if f:
        figs.append(('pex_coupling', C.save(f, f'{outdir}/pex_coupling.png'),
                     'Coupling capacitance between every pair of the block\'s main nets (log colour), nets grouped '
                     'by class (label colour: red clock, purple bias, blue high-Z). Red boxes mark a clock-class '
                     'net coupling to a bias or high-impedance net: good is no red box.'))
    pairs = C.DIFF.get(block, [])
    dc = []
    for p, n in pairs:
        if p in cp and n in cp and cp[p]['total'] > 0:
            dc.append((p, n, cp[p]['total'] - cp[n]['total'], 100 * (cp[p]['total'] - cp[n]['total']) / cp[p]['total']))
    data['dc'] = dc
    if dc:
        w = max(dc, key=lambda t: abs(t[3]))
        mets.append(C.metric('worst differential ΔC', abs(w[3]), '%', hi=5.0, area='Parasitics',
                             note=f'{w[0]} / {w[1]}: {w[2]:+.2f} fF'))
    for grp in C.EQUAL.get(block, []):
        v = [cp[n]['total'] for n in grp if n in cp]
        if len(v) == len(grp):
            spread = 100 * (max(v) - min(v)) / np.mean(v)
            mets.append(C.metric(f'C spread {grp[0]}..{grp[-1]}', spread, '%', hi=5.0, area='Parasitics',
                                 note=f'{min(v):.1f} … {max(v):.1f} fF'))
    if nets is not None:
        maps = fig_maps(block, lay, nets, rev)
        if 'cdensity' in maps:
            figs.append(('pex_cdensity', C.save(maps['cdensity'], f'{outdir}/pex_cdensity.png'),
                         'Signal-net capacitance to substrate per µm² (from the geometry and the PDK\'s area and '
                         'fringe C per layer; supplies left out), over the device and part outlines. Bright '
                         'areas are where wiring C is concentrated.'))
        if 'coupling_sites' in maps:
            fig, tot = maps['coupling_sites']
            figs.append(('pex_sites', C.save(fig, f'{outdir}/pex_sites.png'),
                         'Where clock-class metal (red tint) runs within 0.6 µm of a bias or high-impedance net '
                         '(blue tint) on the same layer, or crosses it one layer apart. Dark spots are coupling '
                         'sites; good is few and small.'))
            mets.append(C.metric('clock-to-victim proximity area', tot, 'µm²', area='Isolation', fmt='{:.1f}'))
    f = fig_resist(block, rr, rev)
    if f:
        figs.append(('pex_resist', C.save(f, f'{outdir}/pex_resist.png'),
                     'Worst resistance from each net\'s root to its device terminals and the Elmore delay with the '
                     'net\'s own C spread over its R network (extracted). Clock and bias nets should stay '
                     'in the tens of ohms and well under a picosecond.'))
    clk = [(n, v['elmore_ps']) for n, v in rr.items() if C.net_class(block, n) == 'clock']
    if clk:
        n, v = max(clk, key=lambda t: t[1])
        mets.append(C.metric('worst clock-net Elmore delay', v, 'ps', hi=10.0, area='Parasitics', note=n,
                             fmt='{:.2f}'))
    return mets, figs, data


def wire_lengths(block, lay, nets=None, route_report=None):
    """Estimated or routed wirelength (um) per net. For tile with route.json / route_report.json, uses exact
    routed len; otherwise estimates centerline length from metal perimeter / 2 on m1..m4."""
    lens = {}
    if route_report and os.path.exists(route_report):
        rr = json.load(open(route_report))
        if isinstance(rr, dict) and 'report' in rr:
            rr = rr['report']
        for n, r in rr.items():
            if isinstance(r, dict) and r.get('ok') and 'len' in r:
                lens[n] = float(r['len'])
        if lens:
            return lens
    if nets is None:
        return lens
    for n, shapes in nets.items():
        tot = 0.0
        for L in ('m1', 'm2', 'm3', 'm4'):
            if L in shapes:
                for p in shapes[L].each():
                    tot += 0.5 * p.perimeter() * lay.dbu
        if tot > 0:
            lens[n] = round(tot, 2)
    return lens


def fig_dl(block, dl, bus, rev):
    """Bar chart of differential pair wirelength skew |ΔL| (um) and bus spread."""
    items = [(f'{p} / {n}', abs(d), f'{lp:.1f} vs {ln:.1f} µm ({pct:+.1f}%)') for p, n, lp, ln, d, pct in dl]
    items += [(f'{g[0]}..{g[-1]} spread', sp, f'{lo:.1f}…{hi:.1f} µm') for g, sp, lo, hi in bus]
    if not items:
        return None
    plt = C.plt_setup()
    fig, ax = plt.subplots(figsize=(9.5, 0.38 * len(items) + 1.6))
    y = np.arange(len(items))[::-1]
    vals = [t[1] for t in items]
    cols = [C.STATUS['good'] if v <= 2.0 else (C.STATUS['warning'] if v <= 5.0 else C.STATUS['critical']) for v in vals]
    ax.barh(y, vals, color=cols, height=0.6)
    ax.axvline(2.0, color='#444', ls='--', lw=0.9, label='2 µm target')
    ax.set_yticks(y)
    ax.set_yticklabels([t[0] for t in items])
    ax.set_xlabel('|ΔL| / wirelength spread (µm)')
    ax.set_xlim(0, max(max(vals) * 1.35, 3.0))
    for k, (_, v, note) in enumerate(items):
        ax.text(v, y[k], f'  {v:.1f} µm  ({note})', va='center', fontsize=7.5, color=C.INK2)
    ax.legend(loc='lower right', fontsize=7.5)
    C.title(ax, 'Differential pair wirelength mismatch |ΔL| and bus spread', block, rev)
    return fig


def analyse_dl(block, lay, rev, outdir, nets=None):
    """Differential pair wirelength matching |ΔL| (um and %) and bus length spread."""
    mets, figs, data = [], [], {}
    pairs = C.DIFF.get(block, [])
    eqs = C.EQUAL.get(block, [])
    if not pairs and not eqs:
        return mets, figs, data
    rr_path = None
    if block == 'tile' and lay.rev is None:
        for cand in (os.path.join(C.ANA, 'build', 'tile', 'route.json'),
                     os.path.join(C.ROOT, 'build', 'top', 'route_report.json')):
            if os.path.exists(cand):
                rr_path = cand
                break
    lens = wire_lengths(block, lay, nets=nets, route_report=rr_path)
    dl = []
    for p, n in pairs:
        if p in lens and n in lens:
            lp, ln = lens[p], lens[n]
            d = lp - ln
            pct = 100.0 * d / max(lp, ln, 1e-6)
            dl.append((p, n, lp, ln, d, pct))
    bus = []
    for g in eqs:
        vs = [lens[n] for n in g if n in lens]
        if len(vs) == len(g):
            bus.append((g, max(vs) - min(vs), min(vs), max(vs)))
    data['dl'] = dl
    data['bus'] = bus
    # a declared pair / bus net the extraction can't name (no label on its metal: e.g. a router trombone cut the
    # segment under it) would silently drop out of the dL / dC checks: count it, red unless 0 (SERDESPHY-14)
    want = sorted({n for p in pairs for n in p} | {n for g in eqs for n in g})
    missing = [n for n in want if n not in lens]
    if block != 'tile':
        mets.append(C.metric('matched nets missing', len(missing), '', hi=0, area='Matching', fmt='{:.0f}',
                             note=(', '.join(missing) + ' (unnamed: label off its metal)') if missing else
                             f'all {len(want)} found'))
    if dl:
        w = max(dl, key=lambda t: abs(t[4]))
        mets.append(C.metric('worst differential ΔL', abs(w[4]), 'µm', hi=2.0, area='Matching', fmt='{:.1f}',
                             note=f'{w[0]} / {w[1]}: {w[2]:.1f} vs {w[3]:.1f} µm ({w[5]:+.1f}%)'))
    for g, sp, lo, hi in bus:
        if block == 'tile':
            mets.append(C.metric(f'bus spread {g[0]}..{g[-1]}', sp, 'µm', hi=10.0, area='Matching', fmt='{:.1f}',
                                 note=f'{lo:.1f} … {hi:.1f} µm'))
    f = fig_dl(block, dl, bus, rev)
    if f and outdir:
        figs.append(('match_dl', C.save(f, f'{outdir}/match_dl.png'),
                     'Routed / geometric wirelength mismatch |ΔL| for each differential pair (and spread for '
                     'equal-length buses). Green ≤ 2 µm, amber ≤ 5 µm, red > 5 µm.'))
    return mets, figs, data
