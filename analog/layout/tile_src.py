"""Schematic side of the tile LVS: build/tile/lvs/tt_um_raybello_serdesphy_top_src.spice.

The tile subckt (Tiny Tapeout ports) instantiates the digital macro (its gate-level netlist,
macros/serdesphy_digital/serdesphy_digital.pnl.v, read by netgen as verilog; instance pins in the module's
port order) and the analog blocks (their xschem LVS netlists: layout/ref/<cell>.spice, the same references
the block-level LVS uses), wired as layout/gen/tile_nets.py says. A net that touches a tile pin takes the
pin's name. Unconnected block pins get their own nc_ nets.

    python3 layout/tile_src.py      (from analog/)
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ANA = os.path.dirname(HERE)
ROOT = os.path.dirname(ANA)
sys.path.insert(0, os.path.join(HERE, 'gen'))
import tile_nets  # noqa: E402

TOP = 'tt_um_raybello_serdesphy_top'
OUT = os.path.join(ANA, 'build', 'tile', 'lvs')
PNL = os.path.join(ROOT, 'macros', 'serdesphy_digital', 'serdesphy_digital.pnl.v')
CELLS = {'xtx': 'tx_cml', 'xla': 'rx_la', 'xbias': 'serdes_bias', 'xpll': 'pll', 'xsmp': 'rx_samplers',
         'xdbg': 'dbg_mux', 'xvext': 'dbg_tg'}
TT_PORTS = (['VGND', 'VDPWR'] + [f'ui_in[{i}]' for i in range(8)] + [f'uo_out[{i}]' for i in range(8)] +
            [f'uio_in[{i}]' for i in range(8)] + [f'uio_out[{i}]' for i in range(8)] + [f'uio_oe[{i}]' for i in range(8)] +
            [f'ua[{i}]' for i in range(8)] + ['ena', 'clk', 'rst_n'])


def subckt_ports(path, cell):
    txt = open(path).read().replace('\n+', ' ')
    m = re.search(rf'^\.subckt\s+{cell}\s+([^\n]*)', txt, re.M | re.I)
    return [p for p in m.group(1).split() if '=' not in p]


def macro_ports():
    """Port names of serdesphy_digital in the pnl.v module's order, buses expanded (msb first, as declared)."""
    txt = open(PNL).read()
    hdr = re.search(r'module\s+serdesphy_digital\s*\((.*?)\);', txt, re.S).group(1)
    names = [n.strip() for n in hdr.replace('\n', ' ').split(',') if n.strip()]
    rng = {}
    for m in re.finditer(r'^\s*(?:input|output|inout)\s+(?:wire\s+)?(?:\[(\d+):(\d+)\]\s+)?(\w+)\s*;', txt, re.M):
        rng[m.group(3)] = (int(m.group(1)), int(m.group(2))) if m.group(1) else None
    out = []
    for n in names:
        r = rng.get(n)
        if r is None:
            out.append(n)
        else:
            a, b = r
            step = -1 if a >= b else 1
            out += [f'{n}[{i}]' for i in range(a, b + step, step)]
    return out


def main():
    os.makedirs(OUT, exist_ok=True)
    net_of = {}                      # 'inst.pin' / tile pin -> net name
    for net, terms in tile_nets.edges():
        pin = next((t for t in terms if '.' not in t), None)
        name = pin or net
        for t in terms:
            if '.' in t:
                net_of[t] = name
    # the digital pins of the macro go straight to the tile pins of the same name
    mports = macro_ports()
    lines = [f'* {TOP}: tile LVS source (layout/tile_src.py from layout/gen/tile_nets.py)',
             f'.subckt {TOP} ' + ' '.join(TT_PORTS)]
    conn = []
    for p in mports:
        if re.match(r'(ui_in|uo_out|uio_in|uio_out|uio_oe)\[\d+\]$|ena$', p):
            conn.append(p)
        elif p in ('VPWR', 'VDPWR'):
            conn.append('VDPWR')
        elif p == 'VGND':
            conn.append('VGND')
        else:
            conn.append(net_of.get(f'macro.{p}', f'nc_macro_{re.sub(r"[^A-Za-z0-9_]", "_", p)}'))
    lines.append('xmacro ' + ' '.join(conn) + ' serdesphy_digital')
    incs = []
    for inst, cell in CELLS.items():
        ref = os.path.join(ANA, 'layout', 'ref', f'{cell}.spice')
        if not os.path.exists(ref):                  # std-cell blocks: their xschem netlist, as check.sh
            import subprocess
            subprocess.run(['xschem', '-n', '-s', '-q', '--tcl', 'set top_subckt 1; set lvs_netlist 1', '-o', OUT,
                            f'xschem/{cell}.sch'], cwd=ANA, capture_output=True)
            ref = os.path.join(OUT, f'{cell}.spice')
        ports = subckt_ports(ref, cell)
        c = []
        for p in ports:
            if p == 'VDD':
                c.append('VDPWR')
            elif p == 'VSS':
                c.append('VGND')
            else:
                c.append(net_of.get(f'{inst}.{p}', f'nc_{inst}_{p}'))
        lines.append(f'{inst} ' + ' '.join(c) + f' {cell}')
        incs.append(ref)
    lines.append('.ends')
    # block netlists (each once; later files may repeat subckts a block already brought: drop repeats)
    seen, body = set(), []
    for ref in incs:
        txt = open(ref).read().replace('\n+', ' ')
        for blk in re.findall(r'^\.subckt.*?^\.ends[^\n]*', txt, re.S | re.M | re.I):
            name = blk.split()[1]
            if name in seen:
                continue
            seen.add(name)
            body.append(blk)
    path = os.path.join(OUT, f'{TOP}_src.spice')
    open(path, 'w').write('\n'.join(lines) + '\n\n' + '\n\n'.join(body) + '\n')
    print(f'{path}: {len(CELLS)} blocks + macro ({len(mports)} ports), {len(seen)} subckts')


if __name__ == '__main__':
    main()
