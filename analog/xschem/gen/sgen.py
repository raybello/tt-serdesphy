"""Shared helpers for the tt-serdesphy schematic generators.

Sheets are DRAWN: devices joined by wires so mirrors, buses and feedback paths are visible
(README.md in this directory). xsch.Sch.write() refuses a sheet that breaks the wiring rules
(analog/tools/wirecheck.py); connectivity is checked by netlisting (simkit.netlist) and LVS.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'tools'))
from xsch import Inst, Sch, mim, mos, poly_r, stdcell, write_symbol  # noqa: E402,F401

XDIR = os.path.normpath(os.path.join(HERE, '..'))


# --- drawn-schematic helpers (README.md: devices are wired, not label-connected) -----------------
def fet(s, kind, xc, y, W, L, name, flip=False, mult=1, vt='', nf=1):
    """MOS placed by its channel column: D / S pins at x = xc (n: D at y-30, S at y+30; p: S above,
    D below), gate at y facing left (flip=True: facing right, at xc+40). Body tied to its rail."""
    return mos(s, kind, xc + 20 if flip else xc - 20, y, W=W, L=L, nf=nf, mult=mult, name=name,
               flip=int(flip), vt=vt, body='VSS' if kind == 'n' else 'VDD')


def gate_bus(s, devs, y, diode=None, x_end=None):
    """Mirror gate line: each gate gets a stub out (away from its channel) and a drop to a horizontal
    bus at y, so a mirror reads as one copper line. diode: the diode-connected device, whose gate is
    also tied to its drain over the stub. Returns the bus points (x sorted)."""
    pts = []
    for m in devs:
        gx, gy = m.pin('G')
        sx = gx - 20 if m.flip == 0 else gx + 20
        s.route((gx, gy), (sx, gy), (sx, y), vfirst=False)
        pts.append((sx, y))
    if diode is not None:
        gx, gy = diode.pin('G')
        sx = gx - 20 if diode.flip == 0 else gx + 20
        dx, dy = diode.pin('D')
        ytie = dy - 20 if dy < gy else dy + 20
        s.route((dx, dy), (dx, ytie), (sx, ytie), (sx, gy))
    pts.sort()
    end = [(x_end, y)] if x_end is not None else []
    allp = sorted(set(pts + end))
    s.bus(allp[0], allp[-1], allp[1:-1])
    return allp


def moscap_tie(s, m, dx=110, dy=20):
    """MOS capacitor: drain wired round to the source (both on the rail below). Returns the source-side
    junction for the caller's rail tap."""
    (x, dy), (_, sy) = m.pin('D'), m.pin('S')
    j = (x, sy + dy)
    s.route((x, dy), (x + dx, dy), (x + dx, j[1]), j)
    s.route((x, sy), j)
    return j
