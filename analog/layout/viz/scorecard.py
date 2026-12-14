"""Per-block scorecard: the toolkit's metrics plus the extracted-layout results (docs/modules/pex/<module>/
metrics.json), each with a level (pass / warn / fail / info) from its limit; one table figure per block, a
cross-block table and the trend over revisions (docs/modules/layout/trend.json, filled by --compare runs).
"""
import json
import os

import numpy as np

import common as C

MODULE = {'pll_cp': 'pll_cp', 'pll_vco': 'pll_vco', 'rx_la': 'rx_la', 'pll_lf': 'pll_lf', 'tx_cml': 'tx_cml',
          'serdes_bias': 'bias', 'bias_gen': 'bias', 'pll_pfd': 'pll_pfd', 'pll_div': 'pll_div', 'pll': 'pll_loop',
          'rx_samplers': 'rx_samplers', 'dbg_mux': 'debug_mux', 'dbg_tg': 'debug_mux'}
HEADLINE = {'pll_cp': 'static phase offset from CP (max |·|)', 'pll_vco': 'supply current at lock (incl. iref)',
            'rx_la': 'upper −3 dB frequency (min over corners)', 'pll_lf': 'crossover, code 2 (default)',
            'tx_cml': 'far-end eye height, TX_SWING 2', 'serdes_bias': 'output-to-output spread',
            'bias_gen': 'output-to-output spread', 'pll_pfd': 'reset pulse max over corners',
            'pll_div': 'max clock with ÷10 correct (worst corner)', 'dbg_mux': 'vctrl step on deselect (charge injection)',
            'dbg_tg': 'vctrl step on deselect (charge injection)'}
# the rows every block gets in the cross-block table (where they apply)
ROWS = ['area', 'device-area utilisation', 'weighted placement cost (HPWL)', 'worst critical-net C',
        'worst clock-to-high-Z coupling', 'worst differential ΔC', 'worst differential ΔL', 'matched nets missing',
        'worst gradient-induced mismatch',
        'worst centroid offset', 'worst IR drop VDD', 'worst IR drop VSS', 'worst J / J_max', 'worst latch-up distance',
        'worst antenna ratio / limit', 'm3 window density max', 'min victim-net to clock-net distance',
        'min victim–aggressor distance', 'extracted specs met', 'worst extracted spec margin', 'headline degradation']
LEVEL_COLOR = {'pass': '#cfe9cf', 'warn': '#fde7b0', 'fail': '#f6c4c4', 'info': '#f0efec'}


def level(m):
    """pass within the limit, warn within twice it (or half a minimum), fail beyond, info without a limit."""
    v, lo, hi = m.get('value'), m.get('lo'), m.get('hi')
    if not isinstance(v, (int, float)) or isinstance(v, bool) or (lo is None and hi is None):
        return 'info'
    if m.get('ok'):
        return 'pass'
    if hi is not None and v > hi:
        return 'warn' if v <= 2 * hi else 'fail'
    if lo is not None and v < lo:
        return 'warn' if v >= lo / 2 else 'fail'
    return 'pass'


def extracted(block, rev=None):
    """Rows from the block's extracted-layout regression: specs met, worst margin, headline degradation."""
    mod = MODULE.get(block)
    if not mod:
        return []
    pp = C.fetch(f'docs/modules/pex/{mod}/metrics.json', rev)
    sp = C.fetch(f'docs/modules/{mod}/metrics.json', rev)
    if not pp:
        return []
    dp = json.load(open(pp))
    ds = json.load(open(sp)) if sp else {'metrics': []}
    n_sp = sum(x['ok'] is not None for x in dp['metrics'])
    n_ok = sum(x['ok'] is True for x in dp['metrics'])
    out = [C.metric('extracted specs met', 100.0 * n_ok / max(n_sp, 1), '%', lo=100, area='Result', fmt='{:.0f}',
                    note=f"{n_ok} of {n_sp}; docs/modules/pex/{mod}.md, run {dp.get('run', '?')}")]
    worst = None
    for x in dp['metrics']:
        v = x['value']
        if not isinstance(v, (int, float)) or isinstance(v, bool) or x['ok'] is None:
            continue
        lo, hi = x['lo'], x['hi']
        if float(v).is_integer() and v in (lo, hi):
            continue                              # a count spec met exactly by design (7 of 7 corners, monotonic = 1)
        ms = []
        if lo is not None and hi is not None and hi > lo:     # a window: margin to the nearer edge / window width
            ms.append(100 * min(v - lo, hi - v) / (hi - lo))
        elif hi is not None and hi:
            ms.append(100 * (hi - v) / abs(hi))
        elif lo is not None and lo:
            ms.append(100 * (v - lo) / abs(lo))
        if ms and (worst is None or min(ms) < worst[0]):
            worst = (min(ms), x['name'])
    if worst:
        out.append(C.metric('worst extracted spec margin', worst[0], '%', lo=10, area='Result', fmt='{:.1f}',
                            note=worst[1]))
    h = HEADLINE.get(block)
    sm = {x['name']: x for x in ds['metrics']}
    pm = {x['name']: x for x in dp['metrics']}
    if h in pm and h in sm and isinstance(sm[h]['value'], (int, float)) and sm[h]['value']:
        d = 100 * (pm[h]['value'] - sm[h]['value']) / abs(sm[h]['value'])
        out.append(C.metric('headline degradation', d, '%', area='Result', fmt='{:+.1f}',
                            note=f"{h}: {C.fmtv(sm[h]['value'], sm[h].get('fmt', '{:.3g}'))} → "
                                 f"{C.fmtv(pm[h]['value'], pm[h].get('fmt', '{:.3g}'))} {pm[h]['unit']}"))
        out.append(C.metric(f'{h} (extracted)', pm[h]['value'], pm[h]['unit'], lo=pm[h]['lo'], hi=pm[h]['hi'],
                            area='Result', fmt=pm[h].get('fmt', '{:.3g}')))
    return out


def fig_table(block, mets, rev, before=None):
    """The block's scorecard as a coloured table (a figure, for the docs)."""
    plt = C.plt_setup()
    rows = [m for m in mets if m['name'] not in ('bounding box',)]
    fig, ax = plt.subplots(figsize=(11, 0.27 * len(rows) + 1.0))
    ax.axis('off')
    bm = {m['name']: m for m in before} if before else {}
    head = ['area', 'metric', 'value', 'limit'] + (['before', 'Δ'] if before else []) + ['note']
    cells, colors = [], []
    for m in rows:
        lim = ('≤ ' + C.fmtv(m['hi'], m['fmt']) if m['hi'] is not None and m['lo'] is None else
               '≥ ' + C.fmtv(m['lo'], m['fmt']) if m['lo'] is not None and m['hi'] is None else
               f"{C.fmtv(m['lo'], m['fmt'])} … {C.fmtv(m['hi'], m['fmt'])}" if m['lo'] is not None else '')
        row = [m['area'], m['name'], f"{C.fmtv(m['value'], m['fmt'])} {m['unit']}".strip(), lim]
        if before:
            b = bm.get(m['name'])
            bv = b['value'] if b else None
            row.append(f"{C.fmtv(bv, m['fmt'])}" if b else '–')
            d = ''
            if isinstance(bv, (int, float)) and isinstance(m['value'], (int, float)) and not isinstance(bv, bool):
                d = f"{m['value'] - bv:+.3g}"
            row.append(d)
        note = m.get('note') or ''                    # long notes end in an ellipsis, cut at a word, not mid-token
        row.append(note if len(note) <= 56 else note[:55].rsplit(' ', 1)[0].rstrip(' :,;→') + ' …')
        cells.append(row)
        lv = level(m)
        colors.append(['#ffffff'] * (len(row) - 1) + ['#ffffff'])
        colors[-1][2] = LEVEL_COLOR[lv]
    t = ax.table(cellText=cells, colLabels=head, cellColours=colors, loc='upper left', cellLoc='left',
                 colLoc='left')
    t.auto_set_font_size(False)
    t.set_fontsize(7.5)
    t.auto_set_column_width(list(range(len(head))))
    for (r, c), cell in t.get_celld().items():
        cell.set_edgecolor('#d9d8d4')
        cell.set_height(1.0 / (len(rows) + 1.6))
        if r == 0:
            cell.set_text_props(weight='bold', color=C.INK)
    C.title(fig, 'Layout scorecard (value cell: green pass, amber within 2× of the limit, red beyond, grey no limit)',
            block, rev)
    return fig


def fig_cross(cards, rev):
    """Cross-block table: rows = ROWS, columns = blocks; colour = level, text = value."""
    plt = C.plt_setup()
    blocks = [b for b in C.BLOCKS if b in cards]
    rows = [r for r in ROWS if any(r in {m['name'] for m in cards[b]} for b in blocks)]
    fig, ax = plt.subplots(figsize=(11.5, 0.36 * len(rows) + 1.8))
    lv_num = {'pass': 0, 'warn': 1, 'fail': 2, 'info': -1}
    M = np.full((len(rows), len(blocks)), np.nan)
    from matplotlib.colors import ListedColormap
    cmap = ListedColormap([LEVEL_COLOR['info'], LEVEL_COLOR['pass'], LEVEL_COLOR['warn'], LEVEL_COLOR['fail']])
    for j, b in enumerate(blocks):
        mm = {m['name']: m for m in cards[b]}
        for i, r in enumerate(rows):
            if r in mm:
                M[i, j] = lv_num[level(mm[r])]
                v = mm[r]['value']
                ax.text(j, i, C.fmtv(v, mm[r]['fmt']), ha='center', va='center', fontsize=6.6, color=C.INK)
    ax.imshow(np.ma.masked_invalid(M), cmap=cmap, vmin=-1.5, vmax=2.5, aspect='auto')
    ax.set_xticks(range(len(blocks)))
    ax.set_xticklabels(blocks, rotation=35, ha='right', fontsize=8)
    ax.set_yticks(range(len(rows)))
    units = {}
    for b in blocks:
        for m in cards[b]:
            units.setdefault(m['name'], m['unit'])
    ax.set_yticklabels([f"{r} ({units.get(r, '')})".replace(' ()', '') for r in rows], fontsize=7.8)
    ax.set_xticks(np.arange(-0.5, len(blocks)), minor=True)
    ax.set_yticks(np.arange(-0.5, len(rows)), minor=True)
    ax.grid(which='minor', color='white', lw=1.5)
    ax.tick_params(which='minor', length=0)
    for s in ax.spines.values():
        s.set_visible(False)
    for k, (lab, col) in enumerate((('pass', 'pass'), ('within 2× of limit', 'warn'), ('beyond', 'fail'),
                                     ('no limit', 'info'))):
        ax.plot([], [], 's', color=LEVEL_COLOR[col], ms=10, label=lab)
    fig.legend(loc='outside lower center', ncol=4, fontsize=8)
    C.title(fig, 'Layout scorecard, every block', 'all blocks', rev)
    return fig


TREND_ROWS = ['area', 'weighted placement cost (HPWL)', 'worst critical-net C',
              'worst clock-to-high-Z coupling', 'worst gradient-induced mismatch', 'worst J / J_max']
# Metrics plotted in their native units rather than % of baseline (avoids tiny-baseline blowup)
TREND_ABS = {
    'worst clock-to-high-Z coupling': ('fF', 1.0),
    'worst J / J_max': ('× lim', 1.0),
    'headline degradation': ('%', None),
}


def fig_trend(trend):
    """trend: {'revs': [rev...], 'labels': [...], 'data': {rev: {block: {metric: value}}}}: each block's key
    metrics against the first revision (100 %), with end-of-line annotations for significant movers."""
    plt = C.plt_setup()
    revs = trend['revs']
    if len(revs) < 2:
        return None
    blocks = [b for b in C.BLOCKS if any(b in trend['data'].get(r, {}) for r in revs)]
    rows = [r for r in TREND_ROWS if any(r in trend['data'].get(v, {}).get(b, {}) for v in revs for b in blocks)]
    # panels wrap onto rows of three, so each is wide enough for the commit ticks and the end-of-line labels
    ncol = min(3, len(rows))
    nrow = -(-len(rows) // ncol)
    fig, axs = plt.subplots(nrow, ncol, figsize=(13.2, 3.3 * nrow + 0.9), sharex=True, squeeze=False)
    for ax in axs.flat[len(rows):]:
        ax.set_visible(False)
    n = len(revs)
    gutter = n - 1 + 0.35                         # end-of-line labels sit right of the last commit, off the lines
    for ax, r in zip(axs.flat, rows):
        is_abs = r in TREND_ABS
        ann = []
        for k, b in enumerate(blocks):
            ys = [trend['data'].get(v, {}).get(b, {}).get(r) for v in revs]
            if sum(y is not None for y in ys) < 2:
                continue
            y0 = next(y for y in ys if y is not None)
            if is_abs:
                vals = ys
            else:
                vals = [100 * y / y0 if (y is not None and y0) else None for y in ys]
            xs = [i for i, y in enumerate(vals) if y is not None]
            yv = [vals[i] for i in xs]
            if len(yv) < 2:
                continue
            col = C.SERIES[k % 8]
            ax.plot(xs, yv, '-o', ms=4, lw=1.6, color=col, label=b)
            # Annotate blocks that moved by >= 10 % (or >= 0.3 in native units)
            delta = yv[-1] - yv[0]
            if (is_abs and abs(delta) >= 0.3) or (not is_abs and abs(delta) >= 10.0):
                tag = f'{b} {yv[-1]:.2g}' if is_abs else f'{b} {delta:+.0f}%'
                ann.append((yv[-1], xs[-1], tag, col))
        if is_abs:
            unit, lim = TREND_ABS[r]
            if lim is not None:
                ax.axhline(lim, color='#c0392b', ls='--', lw=0.9, alpha=0.7)
            ax.set_title(f'{r}\n({unit})', fontsize=7.8, loc='left')
        else:
            ax.axhline(100, color='#666666', ls=':', lw=0.8, alpha=0.7)
            ax.set_title(f'{r}\n(% of baseline)', fontsize=7.8, loc='left')
        # end-of-line labels in a gutter right of the last commit, stacked at least 11 pt apart (a leader line
        # back to each series' last point), the y range grown to hold the stack
        ymin, ymax = ax.get_ylim()
        if ann:
            ann.sort(key=lambda t: t[0])
            span = max(ymax - ymin, 1e-6)
            h_pt = ax.get_window_extent().height * 72 / fig.dpi
            sep = span * 11.0 / max(h_pt, 1.0)
            ys, last_y = [], -1e18
            for yval, _, _, _ in ann:
                last_y = max(yval, last_y + sep)
                ys.append(last_y)
            over = ys[-1] - (ymax - 0.5 * sep)
            if over > 0:                          # push the stack down into free space before growing the axis
                ys = [max(y - over, lo) for y, lo in zip(ys, [ymin + 0.5 * sep + k * sep for k in range(len(ys))])]
            ymax = max(ymax, ys[-1] + 0.6 * sep)
            for (yval, xval, tag, col), yplot in zip(ann, ys):
                ax.annotate(tag, xy=(xval, yval), xytext=(gutter, yplot), fontsize=6.4, color=col,
                            fontweight='bold', va='center', ha='left', annotation_clip=False,
                            arrowprops=dict(arrowstyle='-', color=col, lw=0.5, alpha=0.5, shrinkA=1, shrinkB=2))
        ax.set_ylim(ymin, ymax)
        ax.set_xlim(-0.3, n - 1 + 0.3 * n)
        ax.set_xticks(range(n))
        # short tick labels (the commit hash; '*' = working tree on top of it), every one readable at 60°
        labs = [lb.replace('+wt', '*').replace(' (baseline)', '\n(base)') for lb in trend.get('labels', revs)]
        ax.set_xticklabels(labs, rotation=60, ha='right', rotation_mode='anchor', fontsize=6.5)
        ax.tick_params(axis='y', labelsize=6.8)
    h, lab = [], []
    for ax in axs.flat:
        for hh, ll in zip(*ax.get_legend_handles_labels()):
            if ll not in lab:
                h.append(hh)
                lab.append(ll)
    if not lab:                                  # nothing with two points yet
        import matplotlib.pyplot as plt2
        plt2.close(fig)
        return None
    fig.legend(h, lab, loc='outside lower center', ncol=min(7, len(lab)), fontsize=7.5,
               title='commit ticks: * = working tree on top of that commit', title_fontsize=7)
    C.title(fig, 'Layout optimisation trend: key metrics per block over the commits', 'all blocks', revs[-1])
    return fig
