"""Bias distribution (serdes_bias): output currents over PVT incl. resistor corners, matching, compliance,
power-up and disable."""
import os

import numpy as np

import simkit as sk

TITLE = 'Bias generator and distribution (serdes_bias)'
SUMMARY = ('ook-asic-radio\'s `bias_gen` (I = VDD/3 / R with an OTA and a high_po poly reference, enable-gated) '
           'supplies 60 µA, which an NMOS/PMOS mirror pair splits into five 10 µA outputs: VCO, charge pump, '
           'RX amplifier, TX driver and a spare. Because the reference is a poly resistor, the corners here combine '
           'MOS and resistor corners (`hh`/`ll`). Schematic: '
           '[`analog/xschem/serdes_bias.sch`](../../analog/xschem/serdes_bias.sch), generator '
           '[`serdes_misc.py`](../../analog/xschem/gen/serdes_misc.py).')

OUTS = ['iref_vco', 'iref_cp', 'iref_la', 'iref_tx', 'iref_spare']
PROC = ['tt', 'll', 'hh', 'ss_hh', 'ss_ll', 'sf_hh', 'fs_ll']
VOUT = 0.7          # the blocks' iref inputs are NMOS diodes at about this voltage


def head(corner):
    p, temp, vdd = corner
    return f"""{sk.MODELS.format(corner=p)}
{sk.netlist('serdes_bias')}
.temp {temp}
VD VDD 0 {vdd}
"""


def dc_deck(corner, en=True):
    p, temp, vdd = corner
    srcs = '\n'.join(f'Vo{i} {o} 0 {VOUT}' for i, o in enumerate(OUTS))
    return f"""* serdes_bias dc
{head(corner)}
Ven en 0 {vdd if en else 0}
{srcs}
{sk.inst('X1', 'serdes_bias', VSS='0')}
.control
op
echo RESULT {' '.join(f'{o} $&i(Vo{i})' for i, o in enumerate(OUTS))} idd $&i(VD) vcm $&v(vcm)
dc Vo0 0 {vdd} 0.02
wrdata comp.txt i(Vo0)
.endc
.end
"""


def ramp_deck(corner):
    p, temp, vdd = corner
    return f"""* serdes_bias power-up
{sk.MODELS.format(corner=p)}
{sk.netlist('serdes_bias')}
.temp {temp}
VD VDD 0 pwl(0 0 10u {vdd})
Ven en 0 pwl(0 0 10u {vdd})
Vo0 iref_vco 0 {VOUT}
{chr(10).join(f'Vo{i} {o} 0 {VOUT}' for i, o in enumerate(OUTS) if i)}
{sk.inst('X1', 'serdes_bias', VSS='0')}
.options method=gear
.control
tran 20n 40u
wrdata ramp.txt i(Vo0) v(VDD)
.endc
.end
"""


def run(r):
    plt = sk.style()
    nom = sk.NOMINAL
    corners = [(p, t, v) for p in PROC for t in sk.TEMPS for v in sk.SUPPLIES]
    runs = sk.run_decks('bias/pvt', [sk.Deck(sk.ctag(c), dc_deck(c), c) for c in corners])
    res = {d.tag: (sk.results(log)[0], wd) for d, wd, log in runs}
    # output current = the bias sourcing into the probe source's + terminal: i(Vo) > 0
    cur = {c: np.array([res[c][0][o] for o in OUTS]) for c in corners}
    i_nom = cur[nom]
    r.metric('output current (tt, 27 °C, 1.80 V)', float(np.mean(i_nom)) * 1e6, 'µA', 8.5, 11, 'mean of 5 outputs', fmt='{:.2f}',
             note='VDD/3 reference')
    mm = (i_nom.max() - i_nom.min()) / i_nom.mean() * 100
    r.metric('output-to-output spread', mm, '%', None, 2, 'tt, systematic', fmt='{:.2f}')
    allc = np.array([cur[c].mean() for c in corners]) * 1e6
    r.metric('output current min over PVT', float(allc.min()), 'µA', 10 * sk.IREF_RANGE[0], None, f'{len(corners)} corners incl. hh/ll', fmt='{:.2f}',
             note='every block is verified down to this iref')
    r.metric('output current max over PVT', float(allc.max()), 'µA', None, 10 * sk.IREF_RANGE[1], f'{len(corners)} corners incl. hh/ll', fmt='{:.2f}',
             note='every block is verified up to this iref')
    idd = -res[nom][0]['idd'] * 1e6
    r.metric('supply current incl. 5 × 10 µA outputs', idd, 'µA', None, 250, 'tt', fmt='{:.0f}')
    r.metric('vcm output', res[nom][0]['vcm'], 'V', 1.15, 1.25, 'tt (2/3 VDD)', fmt='{:.3f}')

    fig, ax = plt.subplots(figsize=(11, 4.5))
    labels = [f'{c[0]} {c[1]}° {c[2]:.2f}' for c in corners]
    ax.bar(range(len(corners)), allc, color=['tab:green' if 7 <= v <= 13 else 'tab:red' for v in allc])
    sk.spec_band(ax, 7, 13, label='10 µA ± 30 % (the VCO trim and CP settings absorb this)')
    ax.axhline(10, color='k', lw=0.8)
    ax.set_xticks(range(len(corners)), labels, rotation=90, fontsize=6)
    ax.set(ylabel='output current (µA)', title='Bias output current across process (MOS + resistor) / temperature / supply')
    k = int(np.argmin(allc)); sk.annotate(ax, k, allc[k], f'min {allc[k]:.2f} µA\n{labels[k]}', dx=20, dy=-40)
    sk.headroom(ax, 0.22)                                      # max callout and legend above the bars, under the title
    k = int(np.argmax(allc)); left = k < len(allc) / 2         # callout toward the middle, legend on the other side
    sk.annotate(ax, k, allc[k], f'max {allc[k]:.2f} µA\n{labels[k]}', dx=20 if left else -20, dy=6)
    ax.legend(fontsize=7, loc='upper right' if left else 'upper left')
    r.figure(fig, 'bias_pvt', 'Mean output current at every corner. The reference is VDD/3 across a poly resistor, so '
             'the resistor corners (hh/ll) and the supply move it; the VCO trim calibration and the PLL loop absorb '
             'this spread.', headline=True)

    # compliance
    a = sk.wrdata(os.path.join(res[nom][1], 'comp.txt'))
    v, i = a[:, 0], a[:, 1] * 1e6
    ok = np.abs(i - i_nom[0] * 1e6) <= 0.05 * i_nom[0] * 1e6
    vmax = v[ok].max() if ok.any() else np.nan
    fig, ax = plt.subplots()
    ax.plot(v, i)
    ax.axvspan(0.5, 0.9, color='tab:blue', alpha=0.08, label='iref input voltages of the blocks')
    sk.annotate(ax, vmax, np.interp(vmax, v, i), f'within 5 % up to {vmax:.2f} V', dx=-120, dy=-40)
    ax.set(xlabel='output voltage (V)', ylabel='output current (µA)', ylim=(0, 14), title='Output compliance (iref_vco, tt)')
    ax.legend(fontsize=7)
    r.figure(fig, 'bias_compliance', 'One output\'s current vs. the voltage at its load. The blocks\' NMOS diode inputs '
             'sit at 0.5–0.9 V, well inside the flat region.')
    r.metric('compliance (within 5 %) up to', vmax, 'V', 1.0, None, 'tt', fmt='{:.2f}')

    # power-up
    (_, wd, _), = sk.run_decks('bias/ramp', [sk.Deck('ramp', ramp_deck(nom))])
    a = sk.wrdata(os.path.join(wd, 'ramp.txt'))
    t, i, vdd = a[:, 0], a[:, 1] * 1e6, a[:, 3]
    settle = t[np.where(np.abs(i - i_nom[0] * 1e6) > 0.02 * i_nom[0] * 1e6)[0][-1]] if np.any(np.abs(i - i_nom[0] * 1e6) > 0.02 * i_nom[0] * 1e6) else 0
    fig, ax = plt.subplots()
    ax.plot(t * 1e6, i, label='iref_vco (µA)')
    ax2 = ax.twinx(); ax2.plot(t * 1e6, vdd, color='tab:gray', ls='--', label='VDD (V)'); ax2.set_ylabel('VDD (V)')
    ax2.spines['right'].set_visible(True)
    sk.annotate(ax, settle * 1e6, np.interp(settle, t, i), f'within 2 % after {settle * 1e6:.1f} µs', dx=20, dy=-40)
    ax.set(xlabel='time (µs)', ylabel='current (µA)', title='Power-up: VDD and en ramp 0 → 1.8 V in 10 µs (tt)')
    r.figure(fig, 'bias_powerup', 'The reference has no zero-current state to get stuck in: the output follows the supply '
             'ramp and settles as soon as VDD is up.')
    r.metric('settled (±2 %) after supply ramp start', settle * 1e6, 'µs', None, 15, 'tt, 10 µs ramp', fmt='{:.1f}')

    # disabled
    (_, wd, log), = sk.run_decks('bias/off', [sk.Deck('off', dc_deck(nom, en=False))])
    row = sk.results(log)[0]
    r.metric('supply current, en = 0', -row['idd'] * 1e6, 'µA', None, 1, 'tt', fmt='{:.3f}')
