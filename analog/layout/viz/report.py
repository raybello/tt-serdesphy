"""Layout report: every analysis of analog/layout/viz on each block, figures + metrics + docs.

    tools/layout_report [block ...]                    all blocks + tile by default
    tools/layout_report --compare <rev> [block ...]    also analyse <rev>'s layout: before / after figures and a
                                                       delta table on each block page, trend.json updated
    tools/layout_report --sens [block ...]             also the sensitivity tornado (re-simulates; minutes)
    tools/layout_report --docs                         only rebuild docs/modules/layout.md and docs/info.md
    tools/layout_report --docs --tracked-only          the same from committed PEX results only (for a commit
                                                       while another run's results are still uncommitted)

Writes docs/modules/layout/<block>/*.png + metrics.json, docs/modules/layout/<block>.md, docs/modules/layout.md,
docs/modules/layout/<block>/info.md (the selection analog/sim/regress.py puts into docs/info.md under the block's
module), and the section between <!-- AUTO:layout-quality BEGIN/END --> in docs/info.md.
"""
import json
import os
import re
import shutil
import sys
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import common as C          # noqa: E402
import density              # noqa: E402
import floorplan            # noqa: E402
import isolation            # noqa: E402
import matching             # noqa: E402
import pexmap               # noqa: E402
import power                # noqa: E402
import render               # noqa: E402
import scorecard            # noqa: E402
import sensitivity          # noqa: E402

INFO = os.path.join(C.ROOT, 'docs', 'info.md')
QBEGIN, QEND = '<!-- AUTO:layout-quality BEGIN -->', '<!-- AUTO:layout-quality END -->'
TREND = os.path.join(C.DOCS, 'trend.json')
HEADINGS = {
    'render': 'Layout', 'render_simple': 'Simplified layout', 'render_nets': 'Critical nets',
    'fp_flylines': 'Floorplan and flylines', 'pex_cbars': 'Net capacitance (extracted)',
    'pex_coupling': 'Coupling matrix (extracted)', 'pex_cdensity': 'Signal-net capacitance density',
    'pex_sites': 'Clock-to-victim coupling sites', 'pex_resist': 'Net resistance and Elmore delay',
    'match_groups': 'Matched groups', 'match_xor': 'Pair symmetry (mirror XOR)', 'match_dc': 'Differential ΔC',
    'pwr_ir': 'IR drop', 'pwr_em': 'Current density (EM)', 'hyg_density': 'Layer density and routing utilisation',
    'hyg_density_hist': 'Window density distribution', 'hyg_latchup': 'Latch-up distance', 'hyg_antenna': 'Antenna ratios',
    'iso_dist': 'Distance from clock nets', 'iso_tile': 'Tile zoning and substrate noise',
    'iso_transfer': 'Substrate noise transfer', 'sens_tornado': 'Layout sensitivity', 'scorecard': 'Scorecard',
}
# per block: the figures docs/info.md shows (the rest are on the block's page)
SELECT = {
    'pll_cp': ['render_simple', 'pex_coupling', 'match_groups', 'sens_tornado'],
    'pll_vco': ['render_simple', 'pex_cbars', 'match_groups', 'sens_tornado'],
    'rx_la': ['render_simple', 'fp_flylines', 'match_dc', 'sens_tornado'],
    'pll_lf': ['render_simple', 'hyg_latchup'],
    'tx_cml': ['render_simple', 'pwr_em', 'pwr_ir', 'match_groups'],
    'serdes_bias': ['render_simple', 'match_groups'],
    'bias_gen': ['render_simple', 'match_groups'],
    'pll_pfd': ['render_simple', 'pex_cbars'],
    'pll_div': ['render_simple'],
    'pll': ['render_simple', 'fp_flylines', 'pex_cbars'],
    'rx_samplers': ['render_simple', 'pex_cbars'],
    'dbg_mux': ['render_simple'],
    'dbg_tg': [],
    'tile': [],
}
BEFORE_AFTER = ['render_simple', 'fp_flylines', 'pex_cbars', 'match_groups', 'pwr_ir', 'pwr_em', 'iso_tile']


def analyse(block, rev, outdir, sens=False):
    """Every analysis of one block at git revision rev (None: working tree) into outdir."""
    t0 = time.time()
    # never delete a block's analysis files (referenced from other documents): overwrite in place
    os.makedirs(outdir, exist_ok=True)
    lay = C.Lay(block, rev)
    label = C.rev_label(rev, block)
    nets = C.nets(lay) if block != 'tile' else None
    mets, figs, data = [], [], {}

    def step(name, fn, *a, **kw):
        try:
            m, f, d = fn(*a, **kw)
            mets.extend(m)
            figs.extend(f)
            data[name] = d
        except Exception:
            print(f'  {block} {name}: FAILED\n' + traceback.format_exc())
            data[name] = {'error': traceback.format_exc()[-800:]}
    step('render', render.analyse, block, lay, label, outdir, nets)
    step('floorplan', floorplan.analyse, block, lay, label, outdir)
    if block != 'tile':
        step('pex', pexmap.analyse, block, lay, label, outdir, nets)
        step('matching', matching.analyse, block, lay, label, outdir, data.get('pex', {}).get('dc'))
        step('power', power.analyse, block, lay, label, outdir, nets)
    step('match_dl', pexmap.analyse_dl, block, lay, label, outdir, nets)
    step('hygiene', density.analyse, block, lay, label, outdir)
    step('isolation', isolation.analyse, block, lay, label, outdir, nets)
    if sens and rev is None:
        pp = C.fetch(C.rel_pex(block))
        step('sensitivity', sensitivity.analyse, block, lay, label, outdir, pexmap.caps(pp) if pp else None)
    mets += scorecard.extracted(block, rev)
    for m in mets:
        m['level'] = scorecard.level(m)
    res = dict(block=block, rev=label, run=time.strftime('%Y-%m-%d %H:%M'), elapsed_s=round(time.time() - t0, 1),
               metrics=mets, figures=[dict(name=n, caption=c) for n, _, c in figs])
    C.write_json(os.path.join(outdir, 'metrics.json'), res)
    # the raw analysis data (big): build/, not docs/
    C.write_json(os.path.join(C.CACHE, 'data', os.path.basename(os.path.dirname(outdir + '/')) + '_' + label + '.json'),
                 _jsonable(data))
    print(f'  {block} @ {label}: {len(mets)} metrics, {len(figs)} figures, {res["elapsed_s"]:.0f} s', flush=True)
    return res


def _jsonable(o):
    import numpy as np
    if isinstance(o, dict):
        return {str(k): _jsonable(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_jsonable(v) for v in o]
    if isinstance(o, (np.floating, np.integer)):
        return o.item()
    if isinstance(o, (str, int, float, bool)) or o is None:
        return o
    return str(o)


def side_by_side(a, b, la, lb, out):
    """Before / after composite of two PNGs (stacked for wide images), each with a header."""
    from PIL import Image, ImageDraw, ImageFont
    A, B = Image.open(a).convert('RGB'), Image.open(b).convert('RGB')
    try:
        font = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf', 26)
    except Exception:
        font = ImageFont.load_default()
    wide = A.width > 1.3 * A.height
    hh = 40
    if wide:
        W = max(A.width, B.width)
        im = Image.new('RGB', (W, A.height + B.height + 2 * hh), C.SURFACE)
        im.paste(A, (0, hh))
        im.paste(B, (0, A.height + 2 * hh))
        d = ImageDraw.Draw(im)
        d.text((10, 6), f'BEFORE  ({la})', fill=C.INK2, font=font)
        d.text((10, A.height + hh + 6), f'AFTER  ({lb})', fill=C.INK, font=font)
    else:
        H = max(A.height, B.height)
        im = Image.new('RGB', (A.width + B.width + 20, H + hh), C.SURFACE)
        im.paste(A, (0, hh))
        im.paste(B, (A.width + 20, hh))
        d = ImageDraw.Draw(im)
        d.text((10, 6), f'BEFORE  ({la})', fill=C.INK2, font=font)
        d.text((A.width + 30, 6), f'AFTER  ({lb})', fill=C.INK, font=font)
    w = 1600
    if im.width > w:
        im = im.resize((w, round(im.height * w / im.width)), Image.LANCZOS)
    im.quantize(colors=128, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE).save(out, optimize=True)
    return out


def md_table(mets, before=None):
    bm = {m['name']: m for m in before} if before else {}
    head = '| Area | Metric | Value | Limit | ' + ('Before | Change | ' if before else '') + 'Status | Note |'
    L = [head, '|:--|:--|--:|:--|' + ('--:|--:|' if before else '') + ':-:|:--|']
    for m in mets:
        f = m.get('fmt', '{:.3g}')
        lim = ('≤ ' + C.fmtv(m['hi'], f) if m['hi'] is not None and m['lo'] is None else
               '≥ ' + C.fmtv(m['lo'], f) if m['lo'] is not None and m['hi'] is None else
               f"{C.fmtv(m['lo'], f)} … {C.fmtv(m['hi'], f)}" if m['lo'] is not None else '')
        row = f"| {m['area']} | {m['name']} | {C.fmtv(m['value'], f)} {m['unit']} | {lim} | "
        if before:
            b = bm.get(m['name'])
            bv = b['value'] if b else None
            ch = ''
            if isinstance(bv, (int, float)) and isinstance(m['value'], (int, float)) and not isinstance(bv, bool):
                ch = f"{m['value'] - bv:+.3g}" + (f" ({100 * (m['value'] - bv) / abs(bv):+.0f} %)" if bv else '')
            row += f"{C.fmtv(bv, f) if b else '–'} | {ch} | "
        st = {'pass': 'pass', 'warn': 'warn', 'fail': '**over**', 'info': ''}[m.get('level', 'info')]
        row += f"{st} | {(m.get('note') or '').replace('|', '/')} |"
        L.append(row.replace('\n', ' '))
    return L


def block_page(block, res, before=None, ba=()):
    title = C.TITLES.get(block, block)
    L = [f'# Layout quality: {title} ({block})', '',
         f'<!-- Generated by `tools/layout_report {block}` ({res["run"]}). Do not edit: change analog/layout/viz/ '
         'or the block generator and rerun. -->', '',
         f'Layout `{C.rel_gds(block)}` at `{res["rev"]}`' +
         (f', compared with `{before["rev"]}`' if before else '') + f'. Toolkit: `analog/layout/viz/` '
         '(how each number is computed is in the docstring of the module named in the figure).', '',
         '## Scorecard', ''] + md_table(res['metrics'], before['metrics'] if before else None) + ['']
    if ba:
        L += ['## Before / after', '']
        for name, cap in ba:
            L += [f'### {HEADINGS.get(name, name)}', '', f'![{name}]({block}/ba_{name}.png)', '', f'*{cap}*', '']
    L += ['## Figures', '']
    for f in res['figures']:
        L += [f"### {HEADINGS.get(f['name'], f['name'])}", '', f"![{f['name']}]({block}/{f['name']}.png)", '',
              f"*{f['caption']}*", '']
    open(os.path.join(C.DOCS, f'{block}.md'), 'w').write('\n'.join(L))


def info_snippet(block, res, before=None, ba=()):
    """The part of a block's layout report docs/info.md shows (via regress.py, under the block's module)."""
    figs = {f['name']: f for f in res['figures']}
    sel = [n for n in SELECT.get(block, []) if n in figs]
    key = [m for m in res['metrics'] if m['name'] in scorecard.ROWS and m.get('level') != 'info'][:8]
    L = [f"**Layout quality ({block}, `{res['rev']}`)**: " +
         '; '.join(f"{m['name']} {C.fmtv(m['value'], m['fmt'])} {m['unit']}".strip() for m in key[:5]) +
         f". Full report: [modules/layout/{block}.md](modules/layout/{block}.md).", '']
    if before:
        bm = {m['name']: m for m in before['metrics']}
        rows = [m for m in res['metrics'] if m['name'] in bm and isinstance(m['value'], (int, float))
                and isinstance(bm[m['name']]['value'], (int, float)) and m['value'] != bm[m['name']]['value']
                and m['name'] in scorecard.ROWS]
        if rows:
            L += [f"| Layout metric | {before['rev']} | {res['rev']} |", '|:--|--:|--:|']
            for m in rows:
                L.append(f"| {m['name']} ({m['unit']}) | {C.fmtv(bm[m['name']]['value'], m['fmt'])} | "
                         f"{C.fmtv(m['value'], m['fmt'])} |")
            L.append('')
    if sel or ba:
        L += ['| Layout analysis | Result |', '|:----|:--------|']
        for name, cap in ba:
            if name in SELECT.get(block, []):
                L.append(f"| **{HEADINGS.get(name, name)}, before / after.** {cap} | "
                         f"![ba_{name}](modules/layout/{block}/ba_{name}.png) |")
        shown = {n for n, _ in ba}
        for n in sel:
            if n in shown:
                continue
            f = figs[n]
            L.append(f"| **{HEADINGS.get(n, n)}.** {f['caption']} | ![{n}](modules/layout/{block}/{n}.png) |")
    open(os.path.join(C.DOCS, block, 'info.md'), 'w').write('\n'.join(L).replace('\n\n\n', '\n\n') + '\n')


def load(block):
    p = os.path.join(C.DOCS, block, 'metrics.json')
    return json.load(open(p)) if os.path.exists(p) else None


def scratch_inventory():
    """docs/modules/layout.md: what happened to each scratch analysis script in analog/build/."""
    return [
        '| Script (analog/build/, git-ignored) | Now |', '|:--|:--|',
        '| `cp_sens.py`, `la_bisect.py`, `cp_bisect.py` | `viz/sensitivity.py`: C ×0 / ×2 per net, tornado chart (pll_cp, rx_la, pll_vco) |',
        '| `capsum.py`, `vco_nets.py`, `vco_pexchk.py` | `viz/pexmap.py`: per-net C split, coupling matrix, R / Elmore |',
        '| `cp_tracks.py`, `la_tracks.py`, `near.py` … `near4.py` | `viz/pexmap.py` coupling sites, `viz/isolation.py` distance maps |',
        '| `pfd_sym.py`, `pfd_pulse.py`, `pfd_stages.py`, `pfd_var.py` | reset-pulse symmetry is the PEX regression\'s `pll_pfd` test; '
        'its up / dn ΔC is `viz/pexmap.py` (DIFF pairs) |',
        '| `cp_spo.py` | the static phase offset is `test_pll_cp.py`\'s pulse deck, also the pll_cp sensitivity metric |',
        '| `la_ac.py`, `la_ac_pvt.py` | `test_rx_la.py` (AC over corners) and the rx_la sensitivity metric |',
        '| `cutsat.py` | `viz/power.py` (current density per segment; cuts per array: `lay.cuts_needed` report in rows.py) |',
        '| `fetgeo.py`, `pins.py`, `pins_dump.py`, `findcell.py`, `cellnames.py`, `outside.py`, `inv.py` | obsolete: '
        'geometry queries now come from the generator metadata (`layout/meta/*.json`) and `viz/common.py` |',
        '| `render.py`, `render_box.py`, `lays.py` | `viz/render.py` |',
        '| `vco_exp.py`, `pex_all.sh`, `pex_conly.sh` | obsolete: one-off VCO redesign exploration (kept in git history of '
        'the VCO commit message) and PEX batch helpers replaced by `tools/regress --pex` |',
    ]


# what was tried per block, and what it did (the layout-notes record; numbers from the layout report / PEX runs)
OUTCOMES = [
    ('rx_la', 'helped', 'stage loads placed straight over their pairs', 'stage nodes 20-27 -> 14-21 fF, o1n-o2p 4.6 fF gone, '
     'o3n-o3p 6.6 -> 2.2 fF, placement cost 4589 -> 3449 um; extracted 18/18, edge jitter 0.110 -> 0.103 UI (tt), '
     '0.144 -> 0.127 UI (worst corner); f_H at ss 85 C 349 -> 364 MHz (interpolated AC)'),
    ('rx_la', 'rejected', 'tails grouped west, pairs side by side', 'o2 47.6 -> 22 fF and tail mismatch 0.82 -> 0.34 %, but f_H '
     '475 -> 393 MHz (tt): lfp / lfn beside o1 and o3 couple stage 3 back to stage 1'),
    ('tx_cml', 'helped', 'output pair 10 fingers instead of 5', 'worst DC current density 1.86 -> 0.77 of the met1 EM limit at 8 mA'),
    ('tx_cml', 'helped', '1 pF across outp / outn (two MIMs, west of the loads, block outline unchanged)', 'post-edge dip at the '
     'receiver 16.8 -> 3.6 % (tt), worst corner 17.9 -> 4.2 %; settling 3.05 -> 2.90 ns (corners: up to 7.5 -> 2.9 ns); '
     'eye 324 -> 320 mV (tt)'),
    ('tx_cml', 'rejected', 'slower pre-driver edges (0.6 pF on the pair gates)', 'best at tt (dip 1.0 %, window ripple 18 %) '
     'but at ss 85 C the window eye falls to 225 mV and the width to 0.92 UI'),
    ('serdes_bias', 'helped', 'output mirror as one common-centroid cluster with dummies, NMOS mirror ABBA',
     'centroid offset 51.4 -> 5.0 um, gradient mismatch 0.742 -> 0.050 %, dummies added (also in the schematic)'),
    ('pll_vco', 'helped', 'bias / static nets routed first, ring nodes keep 2 um from them (router avoid, kit feature)',
     'ring-node C spread 20.7 -> 15.8 %, n1-en 2.8 -> 1.0 fF, n2-isum 2.2 -> 1.4 fF'),
    ('pll_cp', 'rejected', 'up mirror next to its switches (pu 36 -> 23 fF)', 'offset at 0.9 V 16.7 -> 0.6 ps but the worst '
     'over 0.5-1.3 V 31.7 -> 34.9 ps: placement shifts the offset curve, its slope is the circuit\'s'),
    ('pll_cp', 'rejected', 'C on pdn to balance pu (6 / 12 fF)', 'worst offset 37.5 / 40.1 ps'),
    ('pll_lf', 'no change', 'measured only', 'clean: latch-up 6.5 um, antenna 0.00, no clock coupling; its tight extracted '
     'margin (phase margin at code 0, 3.5 %) is the loop design, vz 198 fF is C1 itself'),
    ('bias_gen', 'no change', 'measured only', 'mirror already ABBA: centroid offset 2.1 um, gradient mismatch 0.021 %; its '
     'margin (output current min over PVT, 1.6 %) is the reference circuit'),
    ('pll_pfd', 'left to do', 'LibreLane macro: placement not constrained', 'inside the macro up carries 1.66 fF (21 %) more '
     'than dn, but in the PLL the charge pump loads dn more (13.5 vs 4.9 fF), so up / dn as assembled are 12.8 / 19.8 fF: '
     'balancing the macro alone would widen that. The fix is a PLL-level up / dn balance (the pump\'s dn / dnb tracks); '
     'the reset pulse max has 5.3 % margin (757 / 800 ps)'),
    ('rx_samplers', 'left to do', 'LibreLane macro', 'ph0..ph4 loads 6.6 .. 7.5 fF (13 % spread); sampling-grid error 0.010 UI '
     'against 0.05 UI: no action needed now'),
    ('pll_div / dbg_mux / dbg_tg', 'no change', 'measured only', 'nothing flagged'),
    ('tile', 'helped', 'rx_la 16 um further from tx_cml', 'rx_la - tx_cml 3.6 -> 19.6 um (the closest victim-aggressor pair '
     'is now serdes_bias - pll_div, 7.8 um, unchanged)'),
]


def overview(cards, trend):
    L = ['# Layout quality', '', '<!-- Generated by `tools/layout_report`. Do not edit. -->', '',
         'Every analog block\'s layout measured from its GDS, its magic R + C extraction and an operating-point '
         'simulation of the extraction, by `analog/layout/viz/` (`tools/layout_report`). One page per block; the '
         'numbers below are the latest run of each. Limits: sky130 numbers in `analog/layout/gen/sky130_facts.py`; '
         'matching assumes a 1 %/100 µm linear gradient.', '',
         '![scorecard](layout/scorecard.png)', '']
    if os.path.exists(os.path.join(C.DOCS, 'trend.png')):
        L += ['![trend](layout/trend.png)', '']
    L += ['| Block | Revision | ' + ' | '.join(scorecard.ROWS[3:13]) + ' |', '|:--|:--|' + '--:|' * 10]
    for b in C.BLOCKS:
        if b not in cards:
            continue
        mm = {m['name']: m for m in cards[b]['metrics']}
        L.append(f"| [{b}](layout/{b}.md) | `{cards[b]['rev']}` | " +
                 ' | '.join(C.fmtv(mm[r]['value'], mm[r]['fmt']) if r in mm else '–' for r in scorecard.ROWS[3:13]) + ' |')
    if trend and len(trend['revs']) >= 2:
        L += ['', '## Before → after (first and last revision in the trend)', '',
              '| Block | Metric | ' + f"`{trend['labels'][0]}` | `{trend['labels'][-1]}` |", '|:--|:--|--:|--:|']
        first, last = trend['data'][trend['revs'][0]], trend['data'][trend['revs'][-1]]
        rows = scorecard.TREND_ROWS + ['worst J / J_max', 'worst centroid offset', 'C spread n0..n4',
                                       'worst differential ΔC', 'min victim–aggressor distance', 'extracted specs met',
                                       'worst extracted spec margin']
        for b in C.BLOCKS:
            for r in rows:
                a, z = first.get(b, {}).get(r), last.get(b, {}).get(r)
                if a is not None and z is not None and abs(a - z) > 1e-3 * max(abs(a), abs(z), 1e-9):
                    L.append(f'| {b} | {r} | {a:.4g} | {z:.4g} |')
    L += ['', '## What was tried', '', '| Block | Outcome | Change | Measured |', '|:--|:--|:--|:--|']
    L += [f'| {b} | {o} | {c} | {m} |' for b, o, c, m in OUTCOMES]
    L += ['', '## Scratch analyses (analog/build/) and where they went', ''] + scratch_inventory()
    L += ['', '## Notes', '', '- Layout notes per block (what was tried, what helped, what did not) are in the '
          'header comment of each generator, `analog/layout/gen/<block>.py`.']
    open(os.path.join(C.ROOT, 'docs', 'modules', 'layout.md'), 'w').write('\n'.join(L) + '\n')


def update_trend(rev_label, block, metrics, order_hint=None):
    t = json.load(open(TREND)) if os.path.exists(TREND) else dict(revs=[], labels=[], data={})
    if rev_label not in t['revs']:
        if order_hint is not None and order_hint in t['revs']:
            t['revs'].insert(t['revs'].index(order_hint), rev_label)
            t['labels'].insert(t['revs'].index(rev_label), rev_label)
        else:
            t['revs'].append(rev_label)
            t['labels'].append(rev_label)
    t['data'].setdefault(rev_label, {})[block] = {m['name']: m['value'] for m in metrics
                                                  if isinstance(m['value'], (int, float)) and not isinstance(m['value'], bool)}
    C.write_json(TREND, t)
    return t


def info_quality(cards):
    """docs/info.md section 12.x Layout quality (between its AUTO markers)."""
    s = open(INFO).read()
    n = len(re.findall(r'^### 12\.(\d+) ', s.split(QBEGIN)[0], re.M))
    L = [QBEGIN, '', f'### 12.{n + 1} Layout quality', '',
         '_Generated by `tools/layout_report` from the block layouts (`analog/layout/viz/`). Every block\'s full '
         'report: [modules/layout.md](modules/layout.md); each block\'s layout figures are also under its module '
         'above._', '']
    tile = cards.get('tile')
    figs = {f['name'] for f in tile['figures']} if tile else set()
    rows = []
    if os.path.exists(os.path.join(C.DOCS, 'tile', 'ba_render_simple.png')):
        rows.append(('Tile layout, before / after', 'The tile\'s blocks and wiring at the first and the latest analysed '
                     'revision.', 'modules/layout/tile/ba_render_simple.png'))
    elif 'render_simple' in figs:
        rows.append(('Tile layout', 'The tile: digital macro (grey) west, analog blocks east.',
                     'modules/layout/tile/render_simple.png'))
    if 'iso_tile' in figs:
        rows.append(('Tile zoning and substrate noise', next(f['caption'] for f in tile['figures'] if f['name'] == 'iso_tile'),
                     'modules/layout/tile/iso_tile.png'))
    if 'fp_flylines' in figs:
        rows.append(('Tile floorplan and inter-block nets', next(f['caption'] for f in tile['figures']
                                                                if f['name'] == 'fp_flylines'),
                     'modules/layout/tile/fp_flylines.png'))
    rows.append(('Layout scorecard, every block', 'Each block\'s layout metrics (columns) against their limits: green '
                 'within, amber within twice, red beyond, grey no limit; the text is the value.',
                 'modules/layout/scorecard.png'))
    if os.path.exists(os.path.join(C.DOCS, 'trend.png')):
        rows.append(('Optimisation trend', 'Key layout metrics of each block over the layout commits, as % of the '
                     'first analysed revision (lower is better for all of them).', 'modules/layout/trend.png'))
    L += ['| Analysis | Result |', '|:----|:--------|']
    for t, c, p in rows:
        L.append(f'| **{t}.** {c} | ![{os.path.basename(p)[:-4]}]({p}) |')
    L += ['', QEND]
    block = '\n'.join(L)
    if QBEGIN in s:
        s = re.sub(re.escape(QBEGIN) + '.*?' + re.escape(QEND), lambda _: block, s, flags=re.S)
    else:
        end = '<!-- AUTO:analog-status END -->'
        s = s.replace(end, end + '\n\n' + block, 1)
    open(INFO, 'w').write(s)


def docs(tracked_only=False):
    cards = {b: load(b) for b in C.BLOCKS if load(b)}
    if not cards:
        return
    plt = C.plt_setup()
    C.save(scorecard.fig_cross({b: c['metrics'] for b, c in cards.items()},
                               C.git_rev()), os.path.join(C.DOCS, 'scorecard.png'))
    trend = json.load(open(TREND)) if os.path.exists(TREND) else None
    if trend:
        f = scorecard.fig_trend(trend)
        if f:
            C.save(f, os.path.join(C.DOCS, 'trend.png'))
    overview(cards, trend)
    info_quality(cards)
    # docs/info.md section 12 per module: regress.py inserts each block's info.md under its module
    sys.path.insert(0, os.path.join(C.ANA, 'sim'))
    import regress
    if tracked_only:
        # only results that are committed (another session's uncommitted PEX runs stay out of a commit)
        import subprocess
        tracked = set(subprocess.run(['git', '-c', 'safe.directory=*', 'ls-files', 'docs/modules'], cwd=C.ROOT,
                                     capture_output=True, text=True).stdout.split())
        load0 = regress.load_pex
        regress.load_pex = lambda m: load0(m) if f'docs/modules/pex/{m}/metrics.json' in tracked else None
    regress.update_info()
    del plt


def main(argv):
    sens = '--sens' in argv
    rev = None
    if '--compare' in argv:
        rev = argv[argv.index('--compare') + 1]
    only_docs = '--docs' in argv
    tracked_only = '--tracked-only' in argv
    blocks = [a for a in argv if not a.startswith('--') and a != rev] or C.BLOCKS
    bad = set(blocks) - set(C.BLOCKS)
    if bad:
        print('unknown block(s):', ', '.join(sorted(bad)), '\navailable:', ', '.join(C.BLOCKS))
        return 2
    os.makedirs(C.DOCS, exist_ok=True)
    if not only_docs:
        for b in blocks:
            print(f'== {b}', flush=True)
            out = os.path.join(C.DOCS, b)
            res = analyse(b, None, out, sens=sens)
            before, ba = None, []
            if rev:
                bdir = os.path.join(C.CACHE, 'compare', C.git_rev(rev), b)
                try:
                    before = analyse(b, rev, bdir)
                except FileNotFoundError as e:
                    print(f'  {b}: no layout at {rev} ({e})')
                if before:
                    bf = {f['name']: f['caption'] for f in before['figures']}
                    for f in res['figures']:
                        if f['name'] in BEFORE_AFTER and f['name'] in bf:
                            side_by_side(os.path.join(bdir, f['name'] + '.png'), os.path.join(out, f['name'] + '.png'),
                                         before['rev'], res['rev'], os.path.join(out, f"ba_{f['name']}.png"))
                            ba.append((f['name'], f['caption']))
                    update_trend(before['rev'], b, before['metrics'])
            update_trend(res['rev'], b, res['metrics'])
            plt = C.plt_setup()
            C.save(scorecard.fig_table(b, res['metrics'], res['rev'], before['metrics'] if before else None),
                   os.path.join(out, 'scorecard.png'))
            del plt
            res['figures'].insert(0, dict(name='scorecard', caption='The scorecard as a table: value cells green '
                                          'within the limit, amber within twice it, red beyond it.'))
            C.write_json(os.path.join(out, 'metrics.json'), res)
            if b == 'tile':             # docs/tile.png (info.md 3.2) is the tile's KLayout render, from this run
                shutil.copy(os.path.join(out, 'render.png'), os.path.join(C.ROOT, 'docs', 'tile.png'))
            block_page(b, res, before, ba)
            info_snippet(b, res, before, ba)
    docs(tracked_only)
    print('layout_report: docs/modules/layout.md, docs/modules/layout/, docs/info.md (layout sections)')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
