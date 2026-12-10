"""Netlist-driven rows.py blocks: the MOSFETs of a schematic as rows.py devices.

    devs = mosfets(spice_path, cell)      # {name: dict(kind, vt, d, g, s, W, L, m)} from the xschem
                                          # LVS netlist (layout/ref/<cell>.spice or build/lay/ref)
    ds = make_devs(b, devs['XMpo'], nfmax=8)   # rows.py Devs: fingers folded to <= nfmax um, strip
                                               # roles from the nets (rail strips 'R', the drain 'D', a
                                               # signal source by name), gate on every finger

Folding: a device of total width W*m is drawn as nf fingers of W*m/nf (nf >= m, each finger
<= nfmax tall); strips alternate source / drain starting with the source, so an even nf puts
the source at both ends (inverter_roles when the source is the rail). A pass device (signal
nets on both sides) is not folded: rows.py gives each run of one net's strips its own met2 bar on
one band, and with three or more runs those bars meet. It becomes k parallel single-finger devices
side by side instead. netgen merges parallel devices, so the schematic's W / m compare by total
width either way.
"""
import re

from lay import Fet
from rows import Dev

MODEL = {'nfet_01v8': ('n', ''), 'pfet_01v8': ('p', ''), 'nfet_01v8_lvt': ('n', 'lvt'),
         'pfet_01v8_lvt': ('p', 'lvt'), 'pfet_01v8_hvt': ('p', 'hvt')}


def mosfets(path, cell):
    """MOSFETs of subckt cell, subcircuit instances (tc_* gates, ...) flattened: name 'xinst.XMn',
    nets mapped through the instance's ports (internal nets 'xinst.net')."""
    txt = open(path).read().replace('\n+', ' ')
    subs, cur = {}, None
    for ln in txt.splitlines():
        t = ln.split()
        if not t:
            continue
        if t[0] == '.subckt':
            cur = t[1]
            subs[cur] = ([p for p in t[2:] if '=' not in p], [])
        elif t[0] == '.ends':
            cur = None
        elif cur and t[0][0] in 'xX':
            subs[cur][1].append(ln)
    out = {}

    def walk(c, prefix, netmap):
        ports, lines = subs[c]
        for ln in lines:
            t = ln.split()
            pos = [x for x in t[1:] if '=' not in x]
            model = pos[-1]
            net = [netmap.get(n, (prefix + n) if prefix else n) for n in pos[:-1]]
            name = prefix + t[0]
            m = model.replace('sky130_fd_pr__', '')
            if m in MODEL:
                kv = dict(re.findall(r'(\w+)=([^\s]+)', ln))
                kind, vt = MODEL[m]
                out[name] = dict(name=name, kind=kind, vt=vt, d=net[0], g=net[1], s=net[2], b=net[3],
                                 W=float(kv['W']), L=float(kv['L']), m=int(float(kv.get('m', kv.get('mult', 1)))))
            elif model in subs:
                walk(model, name + '.', dict(zip(subs[model][0], net)))
    walk(cell, '', {})
    return out


def make_devs(b, dv, nfmax=8.0, rail=None, gate=None, xmin=None, compact=False):
    """List of rows.py Devs for netlist device dv (one, or k parallel ones for a wide pass device).
    compact: the fewest fingers (each <= nfmax tall) whatever the multiplier: a rail device folds into
    ceil(W*m / nfmax) fingers, a pass device becomes that many parallel single fingers (short wiring: the
    VCO's ring nodes)."""
    rail_ = rail or ('VDD' if dv['kind'] == 'p' else 'VSS')
    wt = dv['W'] * dv['m']
    k = max(1, int(-(-wt // nfmax)))
    if dv['s'] != rail_ and dv['d'] != rail_ and (wt > nfmax + 1e-9 or (compact and dv['m'] > 1)):
        part = dict(dv, W=wt / k, m=1)
        ds = [make_dev(b, part, nfmax, rail, gate, nf=1, xmin=xmin if i == 0 else None) for i in range(k)]
        for i, d in enumerate(ds):
            d.f.name = f"{dv['name']}#{i}"          # parallel pieces of one schematic device
        return ds
    if compact and dv['m'] > 1:
        return [make_dev(b, dict(dv, W=wt, m=1), nfmax, rail, gate, nf=k, xmin=xmin)]
    return [make_dev(b, dv, nfmax, rail, gate, xmin=xmin)]


def make_dev(b, dv, nfmax=8.0, rail=None, gate=None, nf=None, xmin=None):
    """rows.py Dev for netlist device dv. rail: the row's supply (VDD for P, VSS for N by default)."""
    rail = rail or ('VDD' if dv['kind'] == 'p' else 'VSS')
    wt = dv['W'] * dv['m']
    if nf is None:
        nf = dv['m']
        while wt / nf > nfmax + 1e-9:
            nf += dv['m'] if dv['m'] > 1 else 1
    f = Fet(b, dv['kind'], wt, dv['L'], nf=nf, gate=gate or ('bottom' if dv['kind'] == 'p' else 'top'),
            vt=dv['vt'], bulk='None')
    s, d = dv['s'], dv['d']
    if d == rail and s != rail:          # drawn the other way round: the rail side is the 'source'
        s, d = d, s

    def role(net):
        return 'R' if net == rail else ('D' if net == d else net)
    roles = [role(s) if k % 2 == 0 else role(d) for k in range(nf + 1)]
    drain = None if d == rail else d
    g = [] if dv['g'] == rail and d == rail and s == rail else [(dv['g'], list(range(nf)))]
    f.name = dv.get('name')
    return Dev(f, roles, g, drain, rail=rail, xmin=xmin)
