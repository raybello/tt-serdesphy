"""Matching and symmetry of the matched groups a generator declares (lay.Block.meta['groups']).

A group: dict(name, type ('pair' | 'mirror' | 'ratio' | 'array'), members={label: [device / resistor names, or
'net:<n>' = every finger next to a drain strip on net n]}). The first member of a 'mirror' / 'ratio' group is the
reference. Per group:
  centroid offset   pair / mirror: distance between the members' centroids; ratio / array: worst distance of a
                    member centroid from the group's common centroid
  gradient mismatch the mismatch a linear gradient of GRAD (1 % per 100 um, in Vth or sheet R, worst direction)
                    produces between a member and the reference (pair: between the two): GRAD x distance
  dummies           a dummy device (or a ring) at both ends of every row the group occupies, within DUMMY_REACH
  orientation       every member's fingers have the same source -> drain direction mix
  well-edge spread  difference between the members' mean distances from the nearest nwell edge (WPE)
Pair symmetry image: the metal round a pair mirrored about the axis between the two members' centroids and XORed
with itself; the residual area is what is not mirror-symmetric.
"""
import math

import numpy as np

import klayout.db as db

import common as C

GRAD = 1.0 / 100.0          # % per um
DUMMY_REACH = 2.5           # um, diffusion to diffusion


def fingers(d):
    """Gate-finger centres (x, y), weights (W x L per finger), orientation (+1 source left, -1 right, 0 both),
    drain net per finger."""
    x0, y0, x1, y1 = d['diff']
    st = d['strips']
    sd = d.get('sd') or [None] * len(st)
    out = []
    for k in range(len(st) - 1):
        a, b = sd[k], sd[k + 1]
        out.append(dict(x=(st[k] + st[k + 1]) / 2, y=(y0 + y1) / 2, w=d['w'] * d['L'], left=a, right=b))
    return out


def resolve(lay, items):
    """Gate fingers / resistor segments of a member: [dict(x, y, w, dev, orient, box)]."""
    out = []
    for it in items:
        if it.startswith('net:'):
            net = it[4:]
            for d in lay.devices:
                for f in fingers(d):
                    if net in (f['left'], f['right']):
                        o = 1 if f['right'] == net else -1
                        out.append(dict(f, dev=d['name'], orient=o, box=d['diff']))
            continue
        ds = lay.device(it)
        for d in ds:
            sd = d.get('sd') or []
            src = sd[0] if sd else None          # strip 0 is the source (autorows / power_dev_part)
            for f in fingers(d):
                o = 0 if f['left'] == f['right'] else (1 if f['left'] == src else -1)
                out.append(dict(f, dev=d['name'], orient=o, box=d['diff']))
        for r in lay.resistors:
            if r.get('name') == it:
                for s in r['segs']:
                    out.append(dict(x=(s[0] + s[2]) / 2, y=(s[1] + s[3]) / 2, w=(s[2] - s[0]) * (s[3] - s[1]),
                                    dev=it, orient=0, box=s))
    return out


def centroid(fs):
    w = np.array([f['w'] for f in fs])
    return np.array([np.dot(w, [f['x'] for f in fs]), np.dot(w, [f['y'] for f in fs])]) / w.sum()


def well_distance(lay, box):
    """Distance (um) from a diffusion box to the nearest nwell edge."""
    nw = lay.region('nwell')
    if nw.is_empty():
        return None
    b = db.Box(*[int(round(v / lay.dbu)) for v in box])
    # grow until an nwell edge is hit (binary search on the sizing)
    edges = nw.edges()
    lo, hi = 0, 50000
    while hi - lo > 50:
        mid = (lo + hi) // 2
        if edges.interacting(db.Region(b.enlarged(mid, mid))).is_empty():
            lo = mid
        else:
            hi = mid
    return hi * lay.dbu if hi < 50000 else None


def dummies_ok(lay, fs):
    """Every row of the group has a dummy device (or the end of a guard-ring hole) next to its first and last
    device."""
    devs = {f['dev'] for f in fs}
    boxes = [d['diff'] for d in lay.devices if d['name'] in devs]
    if not boxes:
        return None
    dmy = [d['diff'] for d in lay.devices if d.get('dummy')]
    rows = {}
    for b in boxes:
        rows.setdefault(round((b[1] + b[3]) / 2, 1), []).append(b)
    for yc, bs in rows.items():
        x0, x1 = min(b[0] for b in bs), max(b[2] for b in bs)
        ok_l = any(abs((d[1] + d[3]) / 2 - yc) < 1 and 0 <= x0 - d[2] <= DUMMY_REACH for d in dmy)
        ok_r = any(abs((d[1] + d[3]) / 2 - yc) < 1 and 0 <= d[0] - x1 <= DUMMY_REACH for d in dmy)
        if not (ok_l and ok_r):
            return False
    return True


def analyse_group(lay, g):
    mem = {k: resolve(lay, v) for k, v in g['members'].items()}
    mem = {k: v for k, v in mem.items() if v}
    if len(mem) < 2:
        return None
    # source = the strip net every member shares (a pair's tail, a mirror's rail): orientation is source -> drain
    shared = None
    for v in mem.values():
        ns = {f.get(s) for f in v for s in ('left', 'right') if f.get(s)}
        shared = ns if shared is None else shared & ns
    if shared:
        src = sorted(shared, key=lambda n: (not C.SUPPLY.match(n), n))[0]
        for v in mem.values():
            for f in v:
                if f['dev'] and f['dev'].startswith('XR'):
                    continue
                f['orient'] = 1 if f.get('left') == src and f.get('right') != src else \
                    -1 if f.get('right') == src and f.get('left') != src else 0
    cs = {k: centroid(v) for k, v in mem.items()}
    allf = [f for v in mem.values() for f in v]
    cc = centroid(allf)
    keys = list(mem)
    if g['type'] in ('pair',):
        off = float(np.linalg.norm(cs[keys[0]] - cs[keys[1]]))
        mism = GRAD * off
    elif g['type'] == 'mirror':
        off = float(np.linalg.norm(cs[keys[0]] - cs[keys[1]]))
        mism = GRAD * off
    elif g['type'] == 'ratio':
        off = max(float(np.linalg.norm(cs[k] - cc)) for k in keys)
        mism = max(GRAD * float(np.linalg.norm(cs[k] - cs[keys[0]])) for k in keys[1:])
    else:                                            # array: every member against the array's mean
        off = max(float(np.linalg.norm(cs[k] - cc)) for k in keys)
        mism = max(GRAD * float(np.linalg.norm(cs[k] - cs[j])) for k in keys for j in keys)
    oris = {k: sorted({f['orient'] for f in v}) for k, v in mem.items()}
    is_res = all(f['dev'] and f['dev'].startswith('XR') for f in allf)
    ori_ok = None if is_res else len({tuple(o) for o in oris.values()}) == 1
    wd = {}
    if not is_res:
        for k, v in mem.items():
            ds = [well_distance(lay, f['box']) for f in v]
            ds = [x for x in ds if x is not None]
            wd[k] = float(np.mean(ds)) if ds else None
    wspread = (max(wd.values()) - min(wd.values())) if wd and None not in wd.values() else None
    dm = None if is_res else dummies_ok(lay, allf)
    return dict(name=g['name'], type=g['type'], members={k: [round(float(c), 2) for c in cs[k]] for k in keys},
                common=[round(float(c), 2) for c in cc], offset=off, mismatch=mism, orient_ok=ori_ok,
                well=wd, well_spread=wspread, dummies=dm, nf={k: len(v) for k, v in mem.items()}, _mem=mem)


def pair_xor(lay, a, b, layers=('diff', 'poly', 'li', 'm1', 'm2', 'm3')):
    """Residual of mirroring the box round members a and b about the vertical (or horizontal) axis between their
    centroids: (residual area / total area, axis, window, residual region per layer)."""
    ca, cb = centroid(a), centroid(b)
    boxes = [f['box'] for f in a + b]
    x0, y0 = min(bx[0] for bx in boxes) - 0.5, min(bx[1] for bx in boxes) - 0.5
    x1, y1 = max(bx[2] for bx in boxes) + 0.5, max(bx[3] for bx in boxes) + 0.5
    vert = abs(ca[0] - cb[0]) >= abs(ca[1] - cb[1])
    ax = (ca[0] + cb[0]) / 2 if vert else (ca[1] + cb[1]) / 2
    if vert:
        h = max(ax - x0, x1 - ax)
        x0, x1 = ax - h, ax + h
    else:
        h = max(ax - y0, y1 - ax)
        y0, y1 = ax - h, ax + h
    I = lambda v: int(round(v / lay.dbu))          # noqa: E731
    win = db.Region(db.Box(I(x0), I(y0), I(x1), I(y1)))
    t = db.Trans(db.Trans.M90, I(2 * ax), 0) if vert else db.Trans(db.Trans.M0, 0, I(2 * ax))
    res, tot, regs = 0.0, 0.0, {}
    for L in layers:
        r = lay.region(L) & win
        m = r.transformed(t)
        x = (r ^ m).merged()
        regs[L] = x
        res += x.area()
        tot += r.area() * 2
    return (res / tot if tot else 0.0), ('x' if vert else 'y', ax), (x0, y0, x1, y1), regs


def fig_groups(lay, block, res, rev):
    plt = C.plt_setup()
    from matplotlib.patches import Rectangle
    gs = [r for r in res if r]
    if not gs:
        return None
    n = len(gs)
    cols = 2 if n > 1 else 1
    rows = int(math.ceil(n / cols))
    fig, axs = plt.subplots(rows, cols, figsize=(11, 4.0 * rows + 0.8), squeeze=False)
    for ax, g in zip(axs.flat, gs):
        mem = g['_mem']
        boxes = [f['box'] for v in mem.values() for f in v]
        x0, y0 = min(b[0] for b in boxes), min(b[1] for b in boxes)
        x1, y1 = max(b[2] for b in boxes), max(b[3] for b in boxes)
        pad = max(2.0, 0.08 * max(x1 - x0, y1 - y0))
        for d in lay.devices:
            b = d['diff']
            if b[2] < x0 - pad or b[0] > x1 + pad or b[3] < y0 - pad or b[1] > y1 + pad:
                continue
            ax.add_patch(Rectangle((b[0], b[1]), b[2] - b[0], b[3] - b[1], fill=d.get('dummy', False),
                                   fc='#d9d8d4', ec=C.MUTED, lw=0.4, hatch='///' if d.get('dummy') else None))
        for r in lay.resistors:
            for b in r['segs']:
                if b[2] < x0 - pad or b[0] > x1 + pad or b[3] < y0 - pad or b[1] > y1 + pad:
                    continue
                ax.add_patch(Rectangle((b[0], b[1]), b[2] - b[0], b[3] - b[1], fill=False, ec=C.MUTED, lw=0.4))
        for k, (lab, fs) in enumerate(mem.items()):
            col = C.SERIES[k % len(C.SERIES)]
            seen = set()
            for f in fs:
                bx = tuple(f['box'])
                if f['dev'] and f['dev'].startswith('XR'):
                    if bx not in seen:
                        ax.add_patch(Rectangle((bx[0], bx[1]), bx[2] - bx[0], bx[3] - bx[1], fc=col, alpha=0.45,
                                               ec=col, lw=0.6))
                        seen.add(bx)
                    continue
                hw = 0.25 * max(0.3, min(1.2, (bx[2] - bx[0])))
                ax.add_patch(Rectangle((f['x'] - hw, bx[1]), 2 * hw, bx[3] - bx[1], fc=col, alpha=0.5, ec='none'))
                if f['orient']:
                    L = 0.6 * hw * 2
                    ax.annotate('', (f['x'] + f['orient'] * L, f['y']), (f['x'] - f['orient'] * L, f['y']),
                                arrowprops=dict(arrowstyle='->', color=C.INK, lw=0.7))
            c = g['members'][lab]
            ax.plot(c[0], c[1], 'X', ms=10, color=col, mec=C.SURFACE, mew=1.2, zorder=10, label=lab)
        ax.plot(*g['common'], '*', ms=13, color=C.INK, mec=C.SURFACE, zorder=11, label='common centroid')
        ax.set_xlim(x0 - pad, x1 + pad)
        ax.set_ylim(y0 - pad, y1 + pad)
        ax.set_aspect('equal')
        bad = g['mismatch'] > 0.05
        ax.set_title(f"{g['name']}\noffset {g['offset']:.2f} µm · mismatch {g['mismatch']:.3f} %\n"
                     f"dummies {C.fmtv(g['dummies'])} · orientation {C.fmtv(g['orient_ok'])}",
                     loc='left', fontsize=8.5, color=C.STATUS['critical'] if bad else C.INK)
        ax.legend(fontsize=7, loc='upper center', bbox_to_anchor=(0.5, -0.14), ncol=min(4, len(mem) + 1),
                  handletextpad=0.2, columnspacing=0.8)
        ax.tick_params(labelsize=7)
    for ax in list(axs.flat)[n:]:
        ax.axis('off')
    C.title(fig, 'Matched groups: member centroids (X), common centroid (★), S→D arrows, hatched dummies', block, rev)
    return fig


def fig_xor(lay, block, pairs, rev):
    plt = C.plt_setup()
    from matplotlib.patches import Rectangle
    if not pairs:
        return None
    n = len(pairs)
    cols = min(3, n)
    rows = int(math.ceil(n / cols))
    fig, axs = plt.subplots(rows, cols, figsize=(11, 3.4 * rows + 0.8), squeeze=False)
    for ax, (name, frac, axis, win, regs) in zip(axs.flat, pairs):
        I = lay.dbu
        wb = db.Box(*[int(round(v / I)) for v in win])
        for L, col in (('m1', '#9cc0ee'), ('m2', '#c7bff2'), ('m3', '#bfe6d6'), ('poly', '#f4c7a6'), ('diff', '#d9d8d4')):
            for p in (lay.region(L) & db.Region(wb)).each():
                b = p.bbox()
                ax.add_patch(Rectangle((b.left * I, b.bottom * I), b.width() * I, b.height() * I, fc=col, ec='none',
                                       alpha=0.55))
        for L, r in regs.items():
            for p in r.each():
                b = p.bbox()
                ax.add_patch(Rectangle((b.left * I, b.bottom * I), b.width() * I, b.height() * I,
                                       fc=C.STATUS['critical'], ec='none', alpha=0.75))
        if axis[0] == 'x':
            ax.axvline(axis[1], color=C.INK, ls='--', lw=0.8)
        else:
            ax.axhline(axis[1], color=C.INK, ls='--', lw=0.8)
        ax.set_xlim(win[0], win[2])
        ax.set_ylim(win[1], win[3])
        ax.set_aspect('equal')
        ax.set_title(f'{name}\n{100 * frac:.0f} % not mirrored', loc='left', fontsize=8.5,
                     color=C.STATUS['critical'] if frac > 0.3 else C.INK)
        ax.tick_params(labelsize=7)
    for ax in list(axs.flat)[n:]:
        ax.axis('off')
    C.title(fig, 'Pair symmetry: geometry mirrored about the axis between the two halves (red = not mirrored)',
            block, rev)
    return fig


def fig_dc(block, dc, rev):
    plt = C.plt_setup()
    if not dc:
        return None
    fig, ax = plt.subplots(figsize=(9, 0.42 * len(dc) + 1.5))
    y = np.arange(len(dc))[::-1]
    v = [t[3] for t in dc]
    cols = [C.STATUS['critical'] if abs(x) > 5 else C.SERIES[0] for x in v]
    ax.barh(y, v, color=cols, height=0.6)
    ax.axvline(0, color=C.INK2, lw=0.8)
    for s in (-5, 5):
        ax.axvline(s, color=C.STATUS['critical'], ls=':', lw=1)
    ax.axvspan(5, max(6, max(v) + 2), color=C.STATUS['critical'], alpha=0.06)
    ax.axvspan(min(-6, min(v) - 2), -5, color=C.STATUS['critical'], alpha=0.06)
    ax.set_yticks(y)
    ax.set_yticklabels([f'{p} − {n}' for p, n, _, _ in dc])
    for k, t in enumerate(dc):
        ax.annotate(f'{t[2]:+.2f} fF', (t[3], y[k]), xytext=(4 if t[3] >= 0 else -4, 0), textcoords='offset points',
                    va='center', ha='left' if t[3] >= 0 else 'right', fontsize=7.5, color=C.INK2, zorder=5,
                    bbox=C.LABEL_BOX)
    lo, hi = min(min(v), -6), max(max(v), 6)
    ax.set_xlim(lo - 0.25 * (hi - lo), hi + 0.25 * (hi - lo))
    ax.set_xlabel('C(p) − C(n), % of C(p)   (dotted: ±5 %)')
    C.title(ax, 'Differential capacitance imbalance (extracted)', block, rev)
    return fig


def analyse(block, lay, rev, outdir, dc=None):
    mets, figs, data = [], [], {}
    groups = lay.declared.get('groups', [])
    res = [analyse_group(lay, g) for g in groups]
    res = [r for r in res if r]
    data['groups'] = [{k: v for k, v in r.items() if k != '_mem'} for r in res]
    if res:
        w = max(res, key=lambda r: r['mismatch'])
        mets.append(C.metric('worst gradient-induced mismatch', w['mismatch'], '%', hi=0.05, area='Matching',
                             note=w['name'], fmt='{:.3f}'))
        w = max(res, key=lambda r: r['offset'])
        mets.append(C.metric('worst centroid offset', w['offset'], 'µm', hi=5.0, area='Matching', note=w['name'],
                             fmt='{:.2f}'))
        dm = [r['dummies'] for r in res if r['dummies'] is not None]
        if dm:
            mets.append(C.metric('groups with end dummies', sum(dm), f'of {len(dm)}', area='Matching', fmt='{:.0f}'))
        ws = [r for r in res if r['well_spread'] is not None]
        if ws:
            w = max(ws, key=lambda r: r['well_spread'])
            mets.append(C.metric('worst well-edge distance difference', w['well_spread'], 'µm', hi=1.0,
                                 area='Matching', note=w['name'], fmt='{:.2f}'))
        oo = [r['orient_ok'] for r in res if r['orient_ok'] is not None]
        if oo:
            mets.append(C.metric('groups with matched orientation', sum(oo), f'of {len(oo)}', area='Matching',
                                 fmt='{:.0f}'))
        f = fig_groups(lay, block, res, rev)
        figs.append(('match_groups', C.save(f, f'{outdir}/match_groups.png'),
                     'Each matched group zoomed: member gate fingers in their colour, member centroids (X), the '
                     'common centroid (★), source→drain arrows and hatched dummies. Good is X marks on top of the ★, '
                     'equal arrow patterns and dummies at the row ends; the title gives the mismatch a 1 %/100 µm '
                     'gradient would cause.'))
        pairs = []
        for r in res:
            if r['type'] in ('pair', 'mirror') and len(r['_mem']) == 2:
                a, b = list(r['_mem'].values())
                frac, axis, win, regs = pair_xor(lay, a, b)
                pairs.append((r['name'].split(':')[0], frac, axis, win, regs))
                r['xor'] = frac
        data['xor'] = [(p[0], p[1]) for p in pairs]
        if pairs:
            f = fig_xor(lay, block, pairs[:9], rev)
            figs.append(('match_xor', C.save(f, f'{outdir}/match_xor.png'),
                         'Each matched pair\'s neighbourhood mirrored about the axis between its two halves (dashed) '
                         'and compared with itself: red is geometry (diffusion, poly, li, met1-3) without a mirror '
                         'image. Less red is a more symmetric pair.'))
            w = max(pairs, key=lambda p: p[1])
            mets.append(C.metric('worst pair asymmetry (mirror XOR)', 100 * w[1], '%', hi=30, area='Matching',
                                 note=w[0], fmt='{:.0f}'))
    if dc:
        f = fig_dc(block, dc, rev)
        figs.append(('match_dc', C.save(f, f'{outdir}/match_dc.png'),
                     'Capacitance imbalance of each differential (or up / down) net pair from the extraction, as '
                     '% of the positive side. Bars inside the dotted ±5 % lines are balanced.'))
    return mets, figs, data
