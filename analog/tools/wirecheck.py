"""
Wiring lint for xschem sheets: a schematic must be drawn, not a grid of net-labelled devices.

    python3 analog/tools/wirecheck.py [sheet.sch ...]     (no args: every block sheet in analog/xschem/)

xsch.Sch.write() runs the same check on every generated sheet and refuses to write one that fails,
so a generator cannot produce a label-only sheet. The rules (analog/xschem/gen/README.md):

  W0  no floating pin: every (non-body) pin is on a wire or carries a net label;
  W1  every device / cell / block has at least one (non-body) pin on a drawn wire;
  W2  a pin may carry a bare net label (label sitting on the pin, no wire) only for a rail
      (VDD / VSS / GND) or a declared label net;
  W3  every other net is ONE wired island: all its pins and its port are joined by wires, so a
      current mirror, a gate bus, a feedback path is visible as copper on the sheet;
  W4  declared label nets (control lines fanned out across the sheet, e.g. en) are listed on the
      sheet itself, in a text starting 'label-connected nets:', at most MAX_LABEL_NETS of them.

Body pins (B) and std-cell supplies (instance properties) are exempt. Connectivity follows xschem:
pins and wire ends join when a point lies on a wire (end or interior).
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from xsch import Inst, LIB_PINS, XSCHEM_DIR  # noqa: E402

RAILS = {'VDD', 'VSS', 'GND', '0', 'VAPWR', 'VDPWR', 'VGND'}
MAX_LABEL_NETS = 4
LABEL_NOTE = 'label-connected nets:'
NET_SYMS = {'devices/lab_pin.sym', 'devices/lab_wire.sym', 'devices/iopin.sym', 'devices/ipin.sym',
            'devices/opin.sym', 'devices/gnd.sym', 'devices/vdd.sym'}
PORT_SYMS = {'devices/iopin.sym', 'devices/ipin.sym', 'devices/opin.sym'}
# sheets that are not blocks (testbenches) or were brought in unchanged from ook-asic-radio before
# this rule existed; every other sheet must pass
EXEMPT = {'tb_', 'pad_model', 'vgnd_loc', 'vpwr_loc'}
# ook-asic-radio blocks reused as they are (a few label-joined bias / enable lines): reported, not fatal
LEGACY = {'amp_dpc', 'avg_sc', 'bias_gen', 'comp_ct', 'dbg_tg', 'lna_chain', 'tx_drv', 'tx_ls', 'tx_top'}


def parse(text):
    """(instances [(sym, x, y, rot, flip, props)], wires [((x1, y1), (x2, y2))], texts [str])."""
    insts, wires, texts = [], [], []
    for m in re.finditer(r'^N (\S+) (\S+) (\S+) (\S+) \{', text, re.M):
        x1, y1, x2, y2 = map(float, m.groups())
        wires.append(((x1, y1), (x2, y2)))
    for m in re.finditer(r'^C \{([^}]*)\} (\S+) (\S+) (\S+) (\S+) \{(.*?)\}\s*$', text, re.M | re.S):
        sym, x, y, rot, flip, body = m.groups()
        props = dict(re.findall(r'(\w+)=("[^"]*"|\S+)', body))
        insts.append((sym, float(x), float(y), int(rot), int(flip), props))
    for m in re.finditer(r'^T \{(.*?)\} ', text, re.M | re.S):
        texts.append(m.group(1))
    return insts, wires, texts


def declared(texts):
    """Label nets declared on the sheet: 'label-connected nets: en, enb - why'."""
    for t in texts:
        for line in t.split('\n'):
            if line.strip().lower().startswith(LABEL_NOTE):
                names = line.strip()[len(LABEL_NOTE):].split(' - ')[0]
                return {n.strip() for n in names.split(',') if n.strip()}
    return set()


def _on(p, a, b):
    """p on the axis-aligned (or general) segment a-b."""
    (x, y), (x1, y1), (x2, y2) = p, a, b
    if abs((x2 - x1) * (y - y1) - (y2 - y1) * (x - x1)) > 1e-6:
        return False
    return min(x1, x2) - 1e-6 <= x <= max(x1, x2) + 1e-6 and min(y1, y2) - 1e-6 <= y <= max(y1, y2) + 1e-6


def check(text, name='sheet'):
    """List of rule violations (empty = the sheet passes)."""
    insts, wires, texts = parse(text)
    parent = {}

    def find(k):
        parent.setdefault(k, k)
        while parent[k] != k:
            parent[k] = parent[parent[k]]
            k = parent[k]
        return k

    def union(a, b):
        parent[find(a)] = find(b)

    for i, w in enumerate(wires):
        find(('w', i))
    for i, (a, b) in enumerate(wires):          # wire ends on other wires
        for j, (c, d) in enumerate(wires):
            if i != j and (_on(a, c, d) or _on(b, c, d)):
                union(('w', i), ('w', j))

    def wire_at(p):
        return [('w', i) for i, (a, b) in enumerate(wires) if _on(p, a, b)]

    labels = {}                                  # point -> net (labels and ports)
    ports = {}
    pins = []                                    # (inst name, pin, point)
    unknown = set()
    for sym, x, y, rot, flip, props in insts:
        if sym in NET_SYMS:
            net = props.get('lab', 'GND' if sym == 'devices/gnd.sym' else '').strip('"')
            labels[(x, y)] = net
            if sym in PORT_SYMS:
                ports[net] = (x, y)
            continue
        try:
            inst = Inst(sym, x, y, rot, flip, props)
        except (OSError, KeyError):
            unknown.add(sym)
            continue
        for pin in inst.pins:
            pins.append((props.get('name', '?'), pin, inst.pin(pin)))

    # each point (pin / label) joins the wires under it
    def node(p):
        k = ('p', p)
        for w in wire_at(p):
            union(k, w)
        return find(k)

    for p in labels:
        node(p)
    for _, _, p in pins:
        node(p)
    for p in labels:                             # labels and pins at the same point coincide
        for _, _, q in pins:
            if p == q:
                union(('p', p), ('p', q))
    net_of = {}
    for p, n in labels.items():
        net_of.setdefault(find(('p', p)), set()).add(n)

    decl = declared(texts)
    errs = []
    if len(decl) > MAX_LABEL_NETS:
        errs.append(f'W4 {len(decl)} declared label nets (max {MAX_LABEL_NETS}): {sorted(decl)}')
    wired_inst = {}
    islands = {}                                 # net -> set of components holding its pins / port
    for iname, pin, p in pins:
        if pin == 'B':
            continue
        wired = bool(wire_at(p))
        wired_inst[iname] = wired_inst.get(iname, False) or wired
        comp = find(('p', p))
        nets = net_of.get(comp, set())
        if len(nets) > 1:
            errs.append(f'short: {iname}.{pin} joins {sorted(nets)}')
        if not wired and not nets:
            errs.append(f'W0 {iname}.{pin}: floating pin (no wire, no label)')
        for n in nets:
            if not wired and n not in RAILS and n not in decl:
                errs.append(f'W2 {iname}.{pin}: bare label "{n}" on the pin (draw the wire)')
            islands.setdefault(n, set()).add(comp)
    for n, p in ports.items():
        islands.setdefault(n, set()).add(find(('p', p)))
    for iname, w in wired_inst.items():
        if not w:
            errs.append(f'W1 {iname}: no pin on a wire (device only connected by labels)')
    for n, comps in sorted(islands.items()):
        if n in RAILS or n in decl:
            continue
        if len(comps) > 1:
            errs.append(f'W3 net "{n}" is {len(comps)} separate islands joined only by labels (wire them)')
    if unknown:
        errs.append(f'note: pins unknown for {sorted(unknown)} (add them to xsch.LIB_PINS)')
    return errs


def exempt(path):
    base = os.path.basename(path)
    return any(base.startswith(e) for e in EXEMPT)


def legacy(path):
    return os.path.basename(path)[:-4] in LEGACY


def main(paths):
    if not paths:
        paths = sorted(os.path.join(XSCHEM_DIR, f) for f in os.listdir(XSCHEM_DIR) if f.endswith('.sch'))
        paths = [p for p in paths if not exempt(p)]
    bad = 0
    for p in paths:
        errs = check(open(p).read(), p)
        hard = [e for e in errs if not e.startswith('note')]
        tag = 'ok  ' if not hard else 'warn' if legacy(p) else 'FAIL'
        print(f'{tag} {os.path.relpath(p)}' + (f'  ({len(hard)} issues)' if hard else ''))
        for e in errs:
            print('     ' + e)
        bad += bool(hard) and not legacy(p)
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
