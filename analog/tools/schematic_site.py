"""Build the interactive schematic viewer for the GitHub Pages site (runs inside the tools image).

    python3 analog/tools/schematic_site.py <outdir>        (from the repo root; CI: the gds workflow)

For every schematic in analog/xschem/: an SVG (xschem under Xvfb, light colour scheme, whole sheet),
its SPICE netlist (xschem, top cell as a subcircuit), ports, device count and the cells it instantiates.
Writes <outdir>/index.html (the viewer), <outdir>/cells.json and <outdir>/svg/*.svg, <outdir>/spice/*.spice.
Locally: tools/schematics (builds into build/site/schematics and prints how to open it).
"""
import json
import os
import re
import subprocess
import sys

ANA = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.dirname(ANA)
XDIR = os.path.join(ANA, 'xschem')

# cells designed for this project, in signal-flow order, and the module test page that covers each
OURS = ['pll', 'pll_pfd', 'pll_cp', 'pll_lf', 'pll_vco', 'pll_div', 'tx_cml', 'rx_la', 'rx_samplers', 'serdes_bias',
        'dbg_mux']
MODULE = {'pll': 'pll_loop', 'pll_pfd': 'pll_pfd', 'pll_cp': 'pll_cp', 'pll_lf': 'pll_lf', 'pll_vco': 'pll_vco',
          'pll_div': 'pll_div', 'tx_cml': 'tx_cml', 'rx_la': 'rx_la', 'serdes_bias': 'bias'}
GENERATOR = {'pll': 'pll.py', 'pll_pfd': 'pll.py', 'pll_cp': 'pll.py', 'pll_lf': 'pll.py', 'pll_div': 'pll.py',
             'pll_vco': 'pll_vco.py', 'tx_cml': 'serdes_tx.py', 'rx_la': 'serdes_rx.py', 'rx_samplers': 'serdes_cdr.py',
             'serdes_bias': 'serdes_misc.py', 'dbg_mux': 'serdes_misc.py'}
GROUPS = ['SerDes PHY', 'Reused blocks (ook-asic-radio)', 'Models', 'Testbenches (ook-asic-radio)']


def group(name):
    if name in OURS:
        return GROUPS[0]
    if name.startswith('tb_'):
        return GROUPS[3]
    if name == 'pad_model':
        return GROUPS[2]
    return GROUPS[1]


def repo_slug():
    slug = os.environ.get('GITHUB_REPOSITORY')
    if slug:
        return slug
    try:
        url = subprocess.run(['git', '-c', 'safe.directory=*', 'remote', 'get-url', 'origin'], cwd=REPO,
                             capture_output=True, text=True).stdout.strip()
        m = re.search(r'github\.com[:/](.+?)(\.git)?$', url)
        if m:
            return m.group(1)
    except OSError:
        pass
    return 'raybello/tt-serdesphy'


def export_svgs(cells, svgdir):
    """One xschem session (Xvfb) loads each sheet and prints it whole, so text is real <text>."""
    tcl = ['update']
    for c in cells:
        src = os.path.join(XDIR, c + '.sch')
        out = os.path.join(svgdir, c + '.svg')
        tcl.append(f'xschem load {{{src}}}; update; lassign [xschem get bbox] x1 y1 x2 y2; set m 40; '
                   f'xschem print svg {{{out}}} [expr {{int($x2-$x1+2*$m)}}] [expr {{int($y2-$y1+2*$m)}}] '
                   f'[expr {{$x1-$m}}] [expr {{$y1-$m}}] [expr {{$x2+$m}}] [expr {{$y2+$m}}]')
    tcl.append('exit')
    # a fixed script path, overwritten each run (tools never delete files)
    script = os.path.join(ANA, 'build', 'schematic_site_svg.tcl')
    os.makedirs(os.path.dirname(script), exist_ok=True)
    open(script, 'w').write('\n'.join(tcl) + '\n')
    subprocess.run(['timeout', '600', 'xvfb-run', '-a', '-s', '-screen 0 2400x1600x24', 'xschem',
                    '--preinit', 'set dark_colorscheme 0', '--script', script],
                   cwd=ANA, capture_output=True, text=True)


def netlist(cell, spicedir):
    subprocess.run(['xschem', '-n', '-s', '-q', '-x', '--tcl', 'set top_subckt 1', '-o', spicedir,
                    f'xschem/{cell}.sch'], cwd=ANA, capture_output=True, text=True)
    p = os.path.join(spicedir, cell + '.spice')
    if not os.path.exists(p):
        return ''
    text = open(p).read().replace(REPO + '/', '')        # repo-relative paths in the published netlist
    with open(p, 'w') as fh:
        fh.write(text)
    return text


def sheet_title(sch):
    m = re.search(r'^T \{(.*?)\}', sch, re.M | re.S)
    if not m:
        return ''
    first = m.group(1).strip().split('\n')[0]
    return re.sub(r'^\S+:\s*', '', first)


def describe(cell, sch, spice, cells):
    m = re.search(rf'^\**\.subckt {cell} ([^\n]*)', spice, re.M)
    ports = [t for t in m.group(1).split() if '=' not in t] if m else []
    top = re.search(rf'^\**\.subckt {cell} .*?^\**\.ends', spice, re.S | re.M)
    body = top.group(0) if top else spice
    devices = len(re.findall(r'^[XxMmRrCcLlVvIiEeBb]\S*\s', body, re.M))
    kids = sorted({k for k in re.findall(r'^C \{([^}/]+)\.sym\}', sch, re.M) if k in cells and k != cell})
    return dict(name=cell, group=group(cell), title=sheet_title(sch), ports=ports, devices=devices, children=kids,
                module=MODULE.get(cell), generator=GENERATOR.get(cell))


def main(out):
    out = os.path.abspath(out)        # xschem runs from analog/
    os.makedirs(os.path.join(out, 'svg'), exist_ok=True)
    os.makedirs(os.path.join(out, 'spice'), exist_ok=True)
    cells = sorted(f[:-4] for f in os.listdir(XDIR) if f.endswith('.sch'))
    export_svgs(cells, os.path.join(out, 'svg'))
    info = []
    for c in cells:
        sch = open(os.path.join(XDIR, c + '.sch')).read()
        spice = netlist(c, os.path.join(out, 'spice'))
        d = describe(c, sch, spice, cells)
        d['svg'] = os.path.exists(os.path.join(out, 'svg', c + '.svg'))
        info.append(d)
    order = {g: i for i, g in enumerate(GROUPS)}
    info.sort(key=lambda d: (order[d['group']], OURS.index(d['name']) if d['name'] in OURS else 0, d['name']))
    parents = {d['name']: [p['name'] for p in info if d['name'] in p['children']] for d in info}
    for d in info:
        d['parents'] = parents[d['name']]
    meta = dict(repo=repo_slug(), branch=os.environ.get('GITHUB_REF_NAME', 'main'), cells=info,
                tools=os.environ.get('IIC_OSIC_TOOLS_VERSION', ''))
    with open(os.path.join(out, 'cells.json'), 'w') as fh:
        json.dump(meta, fh, indent=1)
    page = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'schematic_viewer.html')).read()
    page = page.replace('/*CELLS_JSON*/null', json.dumps(meta))
    with open(os.path.join(out, 'index.html'), 'w') as fh:
        fh.write(page)
    missing = [d['name'] for d in info if not d['svg']]
    print(f'{len(info)} schematics -> {out}' + (f'; no SVG for: {", ".join(missing)}' if missing else ''))
    return 1 if missing else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else os.path.join(REPO, 'build', 'site', 'schematics')))
