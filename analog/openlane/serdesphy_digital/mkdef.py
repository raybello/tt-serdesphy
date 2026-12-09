"""Pin template DEF for the digital macro (LibreLane FP_DEF_TEMPLATE): the macro sits at the tile's
west edge (x 0) with its top MACRO_TOP um below the tile's top, so each Tiny Tapeout pin of the template
(layout/floorplan/tt_analog_4x2.def) gets a macro pin at the same x on the macro's N edge (met4): the tile
joins them with straight met4 stubs. The analog interface is on the E edge (met3), at the heights of the
blocks it serves (layout/floorplan/floorplan.json 'macro_pins').

    python3 openlane/serdesphy_digital/mkdef.py      (from analog/)
"""
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
ANA = os.path.dirname(os.path.dirname(HERE))
FP = json.load(open(os.path.join(ANA, 'layout', 'floorplan', 'floorplan.json')))
TT = os.path.join(ANA, 'layout', 'floorplan', FP['template'])
M = FP['macro']
W, H = M['w'], M['h']
X0, Y0 = M['x'], M['y']


def tt_pins():
    t = open(TT).read()
    out = {}
    for m in re.finditer(r'- (\S+) \+ NET .*?LAYER (\S+) \( (-?\d+) (-?\d+) \) \( (-?\d+) (-?\d+) \).*?PLACED \( (-?\d+) (-?\d+) \)', t, re.S):
        x0, y0, x1, y1, px, py = (int(v) for v in m.groups()[2:])
        out[m.group(1)] = (px + x0, px + x1)
    return out


def main():
    tt = tt_pins()
    N = [n for n in tt if re.match(r'(ui_in|uo_out|uio_in|uio_out|uio_oe)\[|ena$', n)]
    pins = []
    um = lambda v: int(round(v * 1000))
    for n in sorted(N, key=lambda n: tt[n][0]):
        xa, xb = tt[n]
        xc = (xa + xb) // 2 - um(X0)
        d = 'INPUT' if n.startswith(('ui_in', 'uio_in', 'ena')) else 'OUTPUT'
        pins.append((n, d, 'met4', (-150, -1000, 150, 1000), (xc, um(H) - 1000)))
    for n, y in M['east_pins'].items():
        d = 'INPUT' if n in M['inputs'] or n.split('[')[0] in M['inputs'] else 'OUTPUT'
        pins.append((n, d, 'met3', (-1000, -150, 1000, 150), (um(W) - 1000, um(y - Y0))))
    L = ['VERSION 5.8 ;', 'DIVIDERCHAR "/" ;', 'BUSBITCHARS "[]" ;', 'DESIGN serdesphy_digital ;',
         'UNITS DISTANCE MICRONS 1000 ;', f'DIEAREA ( 0 0 ) ( {um(W)} {um(H)} ) ;', f'PINS {len(pins)} ;']
    for n, d, lay, (a, b, c, e), (x, y) in pins:
        L += [f'    - {n} + NET {n} + DIRECTION {d} + USE SIGNAL', '      + PORT',
              f'        + LAYER {lay} ( {a} {b} ) ( {c} {e} )', f'        + PLACED ( {x} {y} ) N ;']
    L += ['END PINS', 'END DESIGN', '']
    open(os.path.join(HERE, 'template.def'), 'w').write('\n'.join(L))
    print(f'template.def: {len(pins)} pins, die {W} x {H}')


if __name__ == '__main__':
    main()
