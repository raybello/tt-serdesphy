"""Shared helpers for the tt-serdesphy schematic generators (label-connected sheets).

Every device pin gets a net label, so a sheet is a readable grid of devices whose
connectivity is checked by netlisting (simkit.netlist) and, later, LVS.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'tools'))
from xsch import Inst, Sch, mim, mos, poly_r, stdcell, write_symbol  # noqa: E402,F401

XDIR = os.path.normpath(os.path.join(HERE, '..'))


def dev(s, kind, x, y, W, L, D, G, S, mult=1, name=None, body=None, vt=''):
    """sky130 1.8 V MOS with every terminal labelled; body defaults to the rail."""
    m = mos(s, kind, x, y, W=W, L=L, mult=mult, name=name, vt=vt,
            body=body or ('VSS' if kind == 'n' else 'VDD'))
    s.connect(m, D=D, G=G, S=S)
    return m


def cell(s, name, x, y, iname=None, vdd='VDD', vss='VSS', **pins):
    """sky130_fd_sc_hd cell with its pins labelled: cell(s, 'inv_1', x, y, A='a', Y='b')."""
    c = stdcell(s, name, x, y, vdd=vdd, vss=vss, name=iname)
    s.connect(c, **pins)
    return c


def block(s, sym, x, y, iname, **pins):
    """Instance of one of this repo's symbols (analog/xschem/<sym>.sym), pins labelled."""
    b = s.place(f'{sym}.sym', x, y, name=iname)
    s.connect(b, **pins)
    return b


def header(s, pins, title, x=-400, y=-300):
    """Title text + one port per pin (stacked at x, y), each labelled with its own net."""
    s.pin_order = pins
    s.text(x + 340, y - 120, title, 0.4)
    for i, p in enumerate(pins):
        s.port((x, y + 30 * i), p)
        s.label((x, y + 30 * i), p, right=True)


def save(s, name, left, right, top=('VDD',), bottom=('VSS',), width=200):
    s.write(os.path.join(XDIR, f'{name}.sch'))
    write_symbol(os.path.join(XDIR, f'{name}.sym'), left=list(left), right=list(right), top=list(top),
                 bottom=list(bottom), width=width)
