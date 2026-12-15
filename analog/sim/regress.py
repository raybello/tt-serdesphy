"""Run analog module tests and refresh their documentation (inside the tools image).

    tools/regress                 every module
    tools/regress pll_vco cp      just these
    tools/regress --list
    tools/regress --pex [module ...]   the same tests on the extracted layouts (analog/layout/pex/*.spice,
                                  layout/pex.sh): pages in docs/modules/pex/, and docs/modules/pex.md
                                  compares every metric with the schematic run; docs/info.md section 12 gets
                                  each module's extracted results and plots under its schematic ones
    tools/regress --fast [--pex] m    nominal corner only (layout / design iteration: minutes, not hours);
                                  results in analog/build/regress_fast/{sch,pex}/, docs/ and info.md untouched
                                  (SIM_FAST=1 does the same). Sign off with a full run.
    tools/regress --reuse [...]   keep the decks under analog/build/sim_reuse/{sch,pex,fast_sch,fast_pex}/ and
                                  skip every deck that is byte-identical to a finished one there (SIM_REUSE=1):
                                  resume a run that died, or re-analyse after a test-code change. Results are
                                  the same as a fresh run's; the page notes how many decks were reused.

For each module: analog/sim/<m>/test_<m>.py run(report) -> docs/modules/<m>.md + figures +
metrics.json; then the status table between the AUTO markers in docs/info.md is rebuilt
from all modules' metrics.json (so a partial run keeps the others' last results).
Exit status 1 if any spec of a module run now failed.
"""
import glob
import importlib.util
import json
import os
import re
import sys
import time
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import simkit  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
INFO = os.path.join(simkit.REPO, 'docs', 'info.md')
BEGIN, END = '<!-- AUTO:analog-status BEGIN -->', '<!-- AUTO:analog-status END -->'
SCH_DOCS = simkit.DOCS                               # docs/modules (schematic runs)
PEX_DOCS = os.path.join(SCH_DOCS, 'pex')             # docs/modules/pex (tools/regress --pex)


def load_pex(m):
    p = os.path.join(PEX_DOCS, m, 'metrics.json')
    return json.load(open(p)) if os.path.exists(p) else None


def compare_rows(ds, dp):
    """Markdown table: every extracted-layout metric beside its schematic value, the change and the spec."""
    sm = {x['name']: x for x in ds['metrics']}
    L = ['| Metric | Schematic | Extracted | Change | Spec | |', '|:--|--:|--:|--:|:--|:-:|']
    for x in dp['metrics']:
        s0 = sm.get(x['name'])
        f = x.get('fmt', '{:.3g}')
        vs, vp = (s0['value'] if s0 else None), x['value']
        ch = ''
        if isinstance(vs, (int, float)) and isinstance(vp, (int, float)) and not isinstance(vs, bool) and vs:
            ch = f'{100 * (vp - vs) / abs(vs):+.1f} %'
        spec = ('≥ ' + simkit.fmtv(x['lo'], f) if x['lo'] is not None and x['hi'] is None else
                '≤ ' + simkit.fmtv(x['hi'], f) if x['hi'] is not None and x['lo'] is None else
                f"{simkit.fmtv(x['lo'], f)} … {simkit.fmtv(x['hi'], f)}" if x['lo'] is not None else '')
        mark = {True: 'pass', False: '**FAIL**', None: ''}[x['ok']]
        name = x['name'].replace('|', '\\|')
        L.append(f"| {name} | {simkit.fmtv(vs, f) if s0 else '–'} {x['unit']} | "
                 f"{simkit.fmtv(vp, f)} {x['unit']} | {ch} | {spec} | {mark} |")
    return L


def pex_blocks(dp):
    used = next((n for n in dp.get('notes', []) if n.startswith('**Extracted views')), '')
    return re.sub(r'\*\*Extracted views[^:]*:\*\* ', '', used).split('. Schematic')[0]

# documentation order (signal flow); modules not listed sort after these
ORDER = ['bias', 'pll_vco', 'pll_pfd', 'pll_cp', 'pll_lf', 'pll_div', 'pll_loop', 'tx_cml', 'rx_la', 'rx_samplers',
         'debug_mux', 'pll_jitter', 'mismatch']


# headline metrics per module for the docs/info.md table (first three spec'd metrics otherwise)
KEYS = {
    'pll_vco': ['corners lockable at 240 MHz', 'Kvco at lock point', 'phase position error (max |·|)'],
    'pll_pfd': ['small-signal gain around 0 (normalised)', 'reset pulse min over corners'],
    'pll_cp': ['max |mismatch| in 0.5–1.3 V, all codes', 'worst |mismatch| over PVT, code 2',
               'static phase offset from CP (max |·|)'],
    'pll_lf': ['crossover, code 2 (default)', 'phase margin, code 2',
               'worst phase margin, code 2, filter corners × Kvco ±30 % × I_cp (bias ×0.6 … ×1.4)'],
    'pll_div': ['division ratio at 240 MHz', 'max clock with ÷10 correct (worst corner)'],
    'pll_loop': ['lock time (±0.1 %) after reset, tt', 'lock time (±0.1 %) after reset, ss',
                 'period jitter (deterministic) RMS, tt'],
    'tx_cml': ['far-end eye height, TX_SWING 2', 'worst far-end eye height over corners, TX_SWING 2',
               'supply current, TX_SWING 2'],
    'rx_la': ['mid-band gain (min over corners)', 'smallest error-free input', 'chip errors at 25 mV, worst corner'],
}


def discover():
    mods = [os.path.basename(os.path.dirname(p)) for p in glob.glob(os.path.join(HERE, '*', 'test_*.py'))]
    return sorted(mods, key=lambda m: (ORDER.index(m) if m in ORDER else len(ORDER), m))


def load(m):
    path = os.path.join(HERE, m, f'test_{m}.py')
    spec = importlib.util.spec_from_file_location(f'test_{m}', path)
    mod = importlib.util.module_from_spec(spec)
    sys.path.insert(0, os.path.dirname(path))
    spec.loader.exec_module(mod)
    return mod


def _for_info(md):
    """Module-page markdown (docs/modules/) -> docs/info.md: repo links one directory up, sibling module
    pages under modules/, and ### headings as bold lines (info.md keeps its own section numbering)."""
    md = md.replace('](../../', '](../')
    md = re.sub(r'\]\(([A-Za-z0-9_]+\.md)\)', r'](modules/\1)', md)
    return re.sub(r'^### (.+)$', r'**\1**', md, flags=re.M)


def info_table():
    """docs/info.md section 12: per module the summary, results and every plot beside its description."""
    mods = []
    for m in discover():
        p = os.path.join(SCH_DOCS, m, 'metrics.json')
        if os.path.exists(p):
            mods.append((m, json.load(open(p))))
    L = [BEGIN, '', '_Generated by `tools/regress` from the module tests in `analog/sim/`. Each plot is the '
         'simulation it describes; module pages with the same content: [modules/](modules/)._', '',
         '| Module | Status | Extracted layout | Key results |', '|:---|:--|:--|:------|']
    for m, d in mods:
        named = {x['name']: x for x in d['metrics']}
        key = [named[k] for k in KEYS.get(m, []) if k in named] or \
            [x for x in d['metrics'] if x.get('ok') is not None][:3]
        txt = '; '.join(f"{x['name']}: {simkit.fmtv(x['value'], x.get('fmt', '{:.3g}'))} {x['unit']}".strip()
                        for x in key).replace('|', '\\|')
        dp = load_pex(m)
        px = '–' if dp is None else 'pass' if dp['passed'] else '**FAIL**'
        L.append(f"| {d['title']} | {'pass' if d['passed'] else '**FAIL**'} | {px} | {txt} |")
    for i, (m, d) in enumerate(mods, 1):
        n_ok = sum(x['ok'] is True for x in d['metrics'])
        n_bad = sum(x['ok'] is False for x in d['metrics'])
        L += ['', f"### 12.{i} {d['title']}", '',
              f"**{'PASS' if d['passed'] else 'FAIL'}**: {n_ok} specifications met, {n_bad} failed "
              f"(simulated {d['run']}).", '']
        if d.get('summary'):
            L += [_for_info(d['summary']), '']
        L += results_table_for(d) + ['']
        for note in d.get('notes', []):
            L += [_for_info(note), '']
        if d.get('figures'):
            L += ['| Analysis | Result |', '|:----|:--------|']
            for f in d['figures']:
                title = f['title'].rstrip('.')
                desc = f"**{title}.** {f['caption']}".replace('|', '\\|').replace('\n', ' ')
                L.append(f"| {desc} | ![{f['name']}](modules/{m}/{f['name']}.png) |")
        dp = load_pex(m)
        if dp is None:
            L += layout_snippets(m)
            continue
        n_ok = sum(x['ok'] is True for x in dp['metrics'])
        n_bad = sum(x['ok'] is False for x in dp['metrics'])
        L += ['', f"**Extracted layout (PEX): {'PASS' if dp['passed'] else 'FAIL'}**: {n_ok} specifications met, "
              f"{n_bad} failed (simulated {dp['run']}; blocks simulated from their R + C extraction: "
              f"{pex_blocks(dp) or 'none'}; PVT sweeps at nominal and the four extremes). "
              f"Page: [modules/pex/{m}.md](modules/pex/{m}.md).", '']
        L += compare_rows(d, dp) + ['']
        if dp.get('figures'):
            L += ['| Analysis (extracted layout) | Result |', '|:----|:--------|']
            for f in dp['figures']:
                title = f['title'].rstrip('.')
                desc = f"**{title}.** {f['caption']}".replace('|', '\\|').replace('\n', ' ')
                L.append(f"| {desc} | ![{f['name']}](modules/pex/{m}/{f['name']}.png) |")
        L += layout_snippets(m)
    L += ['', END]
    return '\n'.join(L)


# layout blocks of each module: their layout-quality selection (tools/layout_report writes
# docs/modules/layout/<block>/info.md) goes under the module's extracted results
LAYOUT_BLOCKS = {'bias': ['bias_gen', 'serdes_bias'], 'pll_vco': ['pll_vco'], 'pll_pfd': ['pll_pfd'],
                 'pll_cp': ['pll_cp'], 'pll_lf': ['pll_lf'], 'pll_div': ['pll_div'], 'pll_loop': ['pll'],
                 'tx_cml': ['tx_cml'], 'rx_la': ['rx_la'], 'rx_samplers': ['rx_samplers'],
                 'debug_mux': ['dbg_mux', 'dbg_tg']}


def layout_snippets(m):
    L = []
    for b in LAYOUT_BLOCKS.get(m, []):
        p = os.path.join(SCH_DOCS, 'layout', b, 'info.md')
        if os.path.exists(p):
            L += [''] + open(p).read().rstrip().splitlines()
    return L


def results_table_for(d):
    return simkit.results_table(d['metrics'], marks=('pass', '**FAIL**'))


def update_info():
    s = open(INFO).read()
    if BEGIN not in s:
        print(f'regress: no {BEGIN} marker in docs/info.md; status table not written')
        return
    s = re.sub(re.escape(BEGIN) + '.*?' + re.escape(END), lambda _: info_table(), s, flags=re.S)
    open(INFO, 'w').write(s)


# not re-run on extracted views: mismatch is Monte Carlo on schematic device parameters
PEX_SKIP = {'mismatch'}
PEX_WORKERS = {'tx_cml': 4, 'rx_la': 4}     # (decks save only top-level vectors: simkit.save_top)


def pex_compare():
    """docs/modules/pex.md: every metric, schematic vs extracted layout, from the two metrics.json sets."""
    sch_dir = SCH_DOCS
    L = ['# Extracted-layout (PEX) results', '',
         '<!-- Generated by `tools/regress --pex`. Do not edit. -->', '',
         'Each module test re-run with every block that has a layout simulated from its magic R + C '
         'extraction (`analog/layout/pex.sh`, magic 8.3.642) in place of the schematic. Same specs; the '
         'schematic value is from the last schematic run. Plan gate 4: every spec still met. The PVT sweeps '
         'run at nominal and the four extremes (`simkit.PVT_PEX`) instead of all 45 corners.', '',
         '| Module | Status | Specs met (extracted) | Extracted blocks |', '|:--|:--|:--|:--|']
    detail = []
    for m in discover():
        dp = load_pex(m)
        if dp is None:
            continue
        sp = os.path.join(SCH_DOCS, m, 'metrics.json')
        ds = json.load(open(sp)) if os.path.exists(sp) else {'metrics': []}
        n_ok = sum(x['ok'] is True for x in dp['metrics'])
        n_sp = sum(x['ok'] is not None for x in dp['metrics'])
        L.append(f"| [{ds.get('title', m)}](pex/{m}.md) | {'pass' if dp['passed'] else '**FAIL**'} | "
                 f"{n_ok} / {n_sp} | {pex_blocks(dp)} |")
        detail += ['', f"## {ds.get('title', m)}", ''] + compare_rows(ds, dp)
    open(os.path.join(sch_dir, 'pex.md'), 'w').write('\n'.join(L + detail) + '\n')
    print(f'regress: wrote {os.path.relpath(os.path.join(sch_dir, "pex.md"), simkit.REPO)}')


def main(argv):
    if '--list' in argv:
        print('\n'.join(discover()))
        return 0
    pex = '--pex' in argv
    fast = '--fast' in argv or simkit.FAST
    if pex:
        simkit.PEX = {f[:-6] for f in os.listdir(simkit.PEX_DIR) if f.endswith('.spice')}
        simkit.DOCS = os.path.join(simkit.DOCS, 'pex')
        # extracted decks run ~10-50x slower: the PVT sweeps use the extremes only
        simkit.PVT_FULL = simkit.PVT_EDGES = simkit.PVT_PEX
    if fast:
        # nominal corner only, results under analog/build/regress_fast/ (docs/ keeps the signed-off full runs)
        simkit.set_fast()
        simkit.DOCS = os.path.join(simkit.ANA, 'build', 'regress_fast', 'pex' if pex else 'sch')
    if '--reuse' in argv or simkit.REUSE:
        simkit.REUSE = True
        if not os.environ.get('SIM_BUILD'):
            simkit.BUILD = os.path.join(simkit.ANA, 'build', 'sim_reuse',
                                        ('fast_' if fast else '') + ('pex' if pex else 'sch'))
        print(f'regress: reusing finished decks in {os.path.relpath(simkit.BUILD, simkit.REPO)}/', flush=True)
    mods = [a for a in argv if not a.startswith('-')] or [m for m in discover() if not (pex and m in PEX_SKIP)]
    unknown = set(mods) - set(discover())
    if unknown:
        print('unknown module(s):', ', '.join(sorted(unknown)), '\navailable:', ', '.join(discover()))
        return 2
    os.makedirs(simkit.DOCS, exist_ok=True)
    # schematics must be drawn (wired), not label-connected: analog/xschem/gen/README.md
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools'))
    import wirecheck
    if wirecheck.main([]):
        print('wirecheck: schematic wiring rules violated (see above); fix the generator first')
        return 1
    bad = []
    for m in mods:
        mod = load(m)
        if pex:
            # an extracted deck holds every R-network node: ~3.5 GB for a 0.5 us transient (tx_cml, rx_la)
            simkit.WORKERS = int(os.environ.get('SIM_WORKERS', PEX_WORKERS.get(m, 8)))
            # fewer parallel decks for memory: more ngspice threads each, so the run still uses >= 8 CPUs
            simkit.THREADS = int(os.environ.get('SIM_THREADS', max(1, -(-8 // simkit.WORKERS))))
        simkit.PEX_USED.clear()
        simkit._netlist_cache.clear()
        title, summary = getattr(mod, 'TITLE', m), getattr(mod, 'SUMMARY', '')
        if pex:
            title += ' (extracted layout)'
        r = simkit.Report(m, title, summary)
        t0 = time.time()
        reused0 = simkit.REUSED[0]
        print(f'== {m}: {r.title}', flush=True)
        try:
            mod.run(r)
        except Exception:
            tb = traceback.format_exc()
            print(tb)
            r.metric('test ran to completion', None, lo=1)
            r.text('```\n' + tb[-3000:] + '\n```')
        if pex:
            used = sorted(simkit.PEX_USED)
            r.text(f'**Extracted views (R + C, `analog/layout/pex/`):** {", ".join(f"`{b}`" for b in used) or "none"}. '
                   f'Schematic results: [../{m}.md](../{m}.md).')
        if simkit.REUSED[0] > reused0:
            r.text(f'*{simkit.REUSED[0] - reused0} simulation deck(s) reused from an earlier identical run '
                   f'(`tools/regress --reuse`); the run time covers this run only.*')
        d = r.write(time.time() - t0)
        for x in d['metrics']:
            mark = {True: 'ok  ', False: 'FAIL', None: '    '}[x['ok']]
            v = x['value']
            print(f"   {mark} {x['name']:<44} {v if not isinstance(v, float) else f'{v:.4g}'} {x['unit']}  {x['cond']}")
        page = os.path.relpath(os.path.join(simkit.DOCS, f'{m}.md'), simkit.REPO)
        print(f"   -> {page}  {'PASS' if d['passed'] else 'FAIL'}  ({d['elapsed_s']:.0f} s)", flush=True)
        if not d['passed']:
            bad.append(m)
    if fast:
        print(f'fast mode (nominal corner only): results in {os.path.relpath(simkit.DOCS, simkit.REPO)}/, docs/ untouched')
    else:
        if pex:
            pex_compare()
        update_info()
    print('ALL PASS' if not bad else 'FAILED: ' + ', '.join(bad))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
