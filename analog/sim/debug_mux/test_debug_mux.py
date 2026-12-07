"""Analog debug multiplexer (dbg_mux): on-resistance, off leakage, charge injection into vctrl, bandwidth."""
import os

import numpy as np

import simkit as sk

TITLE = 'Analog debug multiplexer (dbg_mux)'
SUMMARY = ('Five ook-asic-radio `dbg_tg` transmission gates connect one internal node at a time to DBG_ANA (`ua[4]`), '
           'selected by `ANA_CONFIG.DBG_ANA_SEL`. The sources include the PLL\'s vctrl, so the mux must not disturb it: '
           'its off leakage and the charge it injects when switching are checked against the loop filter. Schematic: '
           '[`analog/xschem/dbg_mux.sch`](../../analog/xschem/dbg_mux.sch), generator '
           '[`serdes_misc.py`](../../analog/xschem/gen/serdes_misc.py).')


def base(corner, en1=0.0, out_src=None):
    p, temp, vdd = corner
    ens = '\n'.join(f'Ve{i} en{i} 0 {en1 if i == 1 else 0}' for i in range(1, 6))
    ins = '\n'.join(f'Vi{i} in{i} 0 0.9' for i in range(2, 6))
    return f"""{sk.MODELS.format(corner=p)}
{sk.netlist('dbg_mux')}
.temp {temp}
VD VDD 0 {vdd}
{ens}
{ins}
{sk.inst('X1', 'dbg_mux', VSS='0')}
"""


def ron_deck(corner):
    p, temp, vdd = corner
    return f"""* dbg_mux on-resistance
{base(corner, en1=vdd)}
Vin in1 0 0.9
Vout out 0 0.9
.control
foreach v 0 0.2 0.4 0.6 0.8 0.9 1.0 1.2 1.4 1.6 1.8
  alter Vin dc=$v
  let vo = $v - 0.01
  alter Vout dc=$&vo
  op
  echo RESULT v $v i $&i(Vout)
  destroy all
end
.endc
.end
"""


def leak_deck(corner, vpin):
    return f"""* dbg_mux off leakage into in1 (vctrl)
{base(corner, en1=0.0)}
Vin in1 0 0.9
Vout out 0 {vpin}
.control
op
echo RESULT vpin {vpin} ileak $&i(Vin)
.endc
.end
"""


def inject_deck(corner):
    p, temp, vdd = corner
    # in1 = vctrl modelled by the loop filter (C2 1.1 pF on the node; 18 k + 17 pF to ground), out = pad + scope
    return f"""* dbg_mux charge injection into vctrl
{sk.MODELS.format(corner=p)}
{sk.netlist('dbg_mux')}
{sk.netlist('pad_model')}
.temp {temp}
VD VDD 0 {vdd}
Ve1 en1 0 pwl(0 0 200n 0 202n {vdd} 600n {vdd} 602n 0)
{chr(10).join(f'Ve{i} en{i} 0 0' for i in range(2, 6))}
{chr(10).join(f'Vi{i} in{i} 0 0.9' for i in range(2, 6))}
C2 in1 0 1.1p
R1 in1 vz 18k
C1 vz 0 17p
{sk.inst('X1', 'dbg_mux', VSS='0')}
{sk.inst('Xp', 'pad_model', pin='pin', mod='out', VGND='0')}
Rscope pin 0 1Meg
Cscope pin 0 15p
.ic v(in1)=0.9 v(vz)=0.9 v(pin)=0 v(out)=0
.options method=gear
.control
tran 1n 1u uic
wrdata inj.txt v(in1) v(pin)
.endc
.end
"""


def bw_deck(corner):
    p, temp, vdd = corner
    return f"""* dbg_mux bandwidth to the pin with a scope probe
{sk.MODELS.format(corner=p)}
{sk.netlist('dbg_mux')}
{sk.netlist('pad_model')}
.temp {temp}
VD VDD 0 {vdd}
Ve1 en1 0 {vdd}
{chr(10).join(f'Ve{i} en{i} 0 0' for i in range(2, 6))}
{chr(10).join(f'Vi{i} in{i} 0 0.9' for i in range(2, 6))}
Vs src 0 dc 0.9 ac 1
Rs src in1 18k
{sk.inst('X1', 'dbg_mux', VSS='0')}
{sk.inst('Xp', 'pad_model', pin='pin', mod='out', VGND='0')}
Rscope pin 0 1Meg
Cscope pin 0 15p
.control
ac dec 20 1k 1g
wrdata bw.txt vdb(pin)
.endc
.end
"""


def run(r):
    plt = sk.style()
    nom = sk.NOMINAL
    corners = [nom, ('ss', 85, 1.62), ('ff', -40, 1.98)]
    runs = sk.run_decks('debug_mux/ron', [sk.Deck(sk.ctag(c), ron_deck(c), c) for c in corners])
    fig, ax = plt.subplots()
    worst = 0
    for i, (d, wd, log) in enumerate(runs):
        rows = sk.results(log)
        v = np.array([q['v'] for q in rows]); ron = 0.01 / np.abs(np.array([q['i'] for q in rows]))
        ax.plot(v, ron / 1e3, 'o-', color=f'C{i}', label=sk.clabel(d.tag))
        worst = max(worst, ron.max())
        if d.tag == nom:
            r.metric('on-resistance, max over 0–1.8 V', ron.max() / 1e3, 'kΩ', None, 5, 'tt', fmt='{:.2f}')
    ax.set(xlabel='signal voltage (V)', ylabel='R_on (kΩ)', title='Transmission-gate on-resistance vs. signal level')
    ax.legend(fontsize=7)
    r.figure(fig, 'mux_ron', 'On-resistance of a selected channel across the rail-to-rail signal range (NMOS conducts low, '
             'PMOS high). It forms a low-pass filter with the pad and probe capacitance.')
    r.metric('on-resistance, worst corner', worst / 1e3, 'kΩ', None, 10, 'ss 85 °C / ff −40 °C', fmt='{:.2f}')

    # off leakage into vctrl, pin at 0 and 1.8 V, hot
    hot = ('ff', 85, 1.98)
    runs = sk.run_decks('debug_mux/leak', [sk.Deck(f'{sk.ctag(c)}_{vp}', leak_deck(c, vp), (c, vp))
                                           for c in (nom, hot) for vp in (0.0, 1.8)])
    leaks = {d.tag: abs(sk.results(log)[0]['ileak']) for d, wd, log in runs}
    lk_nom = max(leaks[(nom, 0.0)], leaks[(nom, 1.8)])
    lk_hot = max(leaks[(hot, 0.0)], leaks[(hot, 1.8)])
    r.metric('off leakage into vctrl, tt 27 °C', lk_nom * 1e12, 'pA', None, 100, 'pin at 0 or 1.8 V', fmt='{:.2f}')
    r.metric('off leakage into vctrl, ff 85 °C', lk_hot * 1e9, 'nA', None, 10, 'pin at 0 or 1.8 V', fmt='{:.3f}')
    r.metric('leakage / charge-pump current (40 µA)', lk_hot / 40e-6 * 1e6, 'ppm', None, 250, 'ff 85 °C: static phase shift',
             fmt='{:.1f}')

    # charge injection
    (_, wd, _), = sk.run_decks('debug_mux/inject', [sk.Deck('inject', inject_deck(nom))])
    a = sk.wrdata(os.path.join(wd, 'inj.txt'))
    t, vc, vp = a[:, 0], a[:, 1], a[:, 3]
    g_on = np.ptp(vc[(t > 195e-9) & (t < 400e-9)]) * 1e3
    g_off = np.ptp(vc[(t > 595e-9) & (t < 800e-9)]) * 1e3
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(8.5, 6), sharex=True)
    a1.plot(t * 1e9, (vc - 0.9) * 1e3)
    a1.axvline(200, color='tab:red', ls=':', lw=1); a1.axvline(600, color='tab:red', ls=':', lw=1)
    sk.annotate(a1, 220, (np.interp(220e-9, t, vc) - 0.9) * 1e3, f'select: {g_on:.1f} mV p-p', dx=30, dy=20)
    sk.annotate(a1, 620, (np.interp(620e-9, t, vc) - 0.9) * 1e3, f'deselect: {g_off:.1f} mV p-p', dx=30, dy=20)
    a1.set(ylabel='vctrl − 0.9 V (mV)', title='Selecting and deselecting vctrl onto DBG_ANA (pin with scope probe, tt)')
    a2.plot(t * 1e9, vp, color='tab:orange')
    a2.set(xlabel='time (ns)', ylabel='pin (V)')
    r.figure(fig, 'mux_inject', 'The loop filter node while the mux connects it to a probed pin at 0 V and later '
             'disconnects it. The disturbance is the pin capacitance charging through the gate; the PLL corrects it '
             'within its bandwidth.', headline=True)
    r.metric('vctrl disturbance on select (pin initially at 0 V)', g_on, 'mV', None, 100, 'tt, 15 pF probe', fmt='{:.1f}')
    r.metric('vctrl disturbance on deselect', g_off, 'mV', None, 5, 'tt', fmt='{:.2f}')

    # bandwidth
    (_, wd, _), = sk.run_decks('debug_mux/bw', [sk.Deck('bw', bw_deck(nom))])
    a = sk.wrdata(os.path.join(wd, 'bw.txt'))
    f, g = a[:, 0], a[:, 1]
    f3 = f[np.where(g < g[0] - 3)[0][0]]
    fig, ax = plt.subplots()
    ax.semilogx(f, g - g[0])
    ax.axhline(-3, color='k', ls=':', lw=0.8)
    sk.annotate(ax, f3, -3, f'−3 dB at {f3 / 1e3:.0f} kHz', dx=20, dy=20)
    ax.set(xlabel='frequency (Hz)', ylabel='gain (dB)', ylim=(-40, 3), title='Source (18 kΩ) → mux → pad → 1 MΩ ∥ 15 pF probe')
    r.figure(fig, 'mux_bw', 'Bandwidth from a node with the loop filter\'s source resistance to a scope: enough to watch '
             'vctrl settle during lock (µs scale), not the 24 MHz ripple.')
    r.metric('bandwidth to a probed pin', f3 / 1e3, 'kHz', 100, None, 'tt, 18 kΩ source', fmt='{:.0f}')
