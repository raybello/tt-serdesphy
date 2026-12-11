"""Monte-Carlo mismatch (sky130 *_mm models, one random sample per seed): RX limiting amplifier offset and its
effect on reception at the 25 mV sensitivity target; charge-pump up/down current mismatch."""
import os
import sys

import numpy as np

import simkit as sk

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'rx_la'))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'pll_cp'))
import test_pll_cp as cp  # noqa: E402
import test_rx_la as la   # noqa: E402

TITLE = 'Device mismatch, Monte Carlo (rx_la, pll_cp)'
SUMMARY = ('Transistor mismatch from the sky130 `tt_mm` models (one random sample per seed): the limiting amplifier\'s '
           'residual offset after its offset-cancellation loop and, more to the point, whether every sample still '
           'receives the 25 mV Manchester stream without errors; and the charge pump\'s up/down current mismatch. '
           'Pages of the blocks: [rx_la](rx_la.md), [pll_cp](pll_cp.md).')

N = 30
MM = ('tt_mm', 27, 1.8)


def with_seed(text, seed):
    return text.replace('.control', f'.options seed={seed}\n.control', 1)


def la_dc(seed):
    return with_seed(la.ac_deck(MM), seed).replace(
        'ac dec 20 100k 5g\nwrdata ac.txt vdb(x1.o3p,x1.o3n)',
        'echo RESULT o3p $&v(x1.o3p) o3n $&v(x1.o3n) o1p $&v(x1.o1p) o1n $&v(x1.o1n)')


def run(r):
    plt = sk.style()
    seeds = list(range(1, N + 1))
    # ---- RX amplifier: residual DC offset and reception at 25 mV for every sample
    runs = sk.run_decks('mismatch/la_dc', [sk.Deck(f's{s}', la_dc(s), s) for s in seeds])
    off = {d.tag: (lambda q: (q['o3p'] - q['o3n']) * 1e3)(sk.results(log)[0]) for d, wd, log in runs}
    decks = []
    for s in seeds:
        txt, chips = la.tr_deck(MM, 25e-3)
        decks.append(sk.Deck(f't{s}', with_seed(txt, s), s))
    runs = sk.run_decks('mismatch/la_tr', decks)
    rx = {d.tag: la.check(wd, chips, 1.8) for d, wd, log in runs}
    errs = np.array([rx[s][0] for s in seeds])
    jpp = np.array([rx[s][3] for s in seeds]) * 240e6
    offs = np.array([off[s] for s in seeds])
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(11, 4.4))
    a1.hist(offs, bins=12, color='tab:blue', alpha=0.8)
    a1.set(xlabel='residual output offset, last stage (mV)', ylabel='samples',
           title=f'RX amplifier offset after cancellation ({N} samples)')
    sk.annotate(a1, offs[np.argmax(np.abs(offs))], 1, f'worst {offs[np.argmax(np.abs(offs))]:.0f} mV\n(≈{abs(offs).max() / 70:.1f} mV at the input)',
                dx=-40 if offs[np.argmax(np.abs(offs))] > 0 else 20, dy=40)
    a2.scatter(np.abs(offs), jpp, c=['tab:red' if e else 'tab:green' for e in errs])
    a2.axhline(0.25, color='tab:red', ls='--', lw=1, label='0.25 UI jitter limit')
    a2.set(xlabel='|residual offset| (mV)', ylabel='edge jitter p-p (UI)', title='Reception at 25 mV p-p: every sample')
    a2.legend(fontsize=7)
    r.figure(fig, 'mc_rx_la', 'Left: spread of the limiting amplifier\'s residual offset across mismatch samples. Right: '
             'edge jitter of the received 240 Mbps Manchester stream at the 25 mV sensitivity target for each sample '
             '(green: no chip errors). Offset turns into duty-cycle distortion, so larger offsets show more jitter.',
             headline=True)
    r.metric('samples with chip errors at 25 mV', int((errs > 0).sum()), f'of {N}', None, 0, 'tt_mm', fmt='{:.0f}')
    r.metric('worst edge jitter p-p at 25 mV', float(jpp.max()), 'UI', None, 0.25, f'{N} samples', fmt='{:.3f}')
    r.metric('residual output offset, σ', float(np.std(offs)), 'mV', cond=f'{N} samples', fmt='{:.1f}')
    r.metric('residual output offset, max |·|', float(np.abs(offs).max()), 'mV', cond=f'{N} samples', fmt='{:.1f}')

    # ---- charge pump up/down mismatch, code 2
    runs = sk.run_decks('mismatch/cp', [sk.Deck(f'c{s}', with_seed(cp.dc_deck(MM, 2), s), s) for s in seeds])
    mmv = []
    for d, wd, log in runs:
        dc = cp.load_dc(wd)
        v, iu = dc['up']
        _, idn = dc['dn']
        u, n = np.interp(0.9, v, iu), np.interp(0.9, v, idn)
        mmv.append(200 * (u - n) / (u + n))
    mmv = np.array(mmv)
    fig, ax = plt.subplots()
    ax.hist(mmv, bins=12, color='tab:purple', alpha=0.8)
    for k in (-3, 3):
        ax.axvline(np.mean(mmv) + k * np.std(mmv), color='k', ls=':', lw=1)
    sk.annotate(ax, np.mean(mmv) + 3 * np.std(mmv), 1, f'mean {np.mean(mmv):.1f} %\n3σ {3 * np.std(mmv):.1f} %', dx=-10, dy=40)
    ax.set(xlabel='(I_up − I_dn) / I_avg at vctrl 0.9 V (%)', ylabel='samples',
           title=f'Charge-pump current mismatch, 40 µA setting ({N} samples)')
    r.figure(fig, 'mc_cp', 'Up/down current mismatch across mismatch samples. In lock the loop cancels it with a small '
             'static phase offset; it also sets the reference-spur ripple on vctrl.')
    r.metric('CP mismatch |mean| + 3σ', float(abs(np.mean(mmv)) + 3 * np.std(mmv)), '%', None, 12, f'{N} samples, code 2',
             fmt='{:.1f}')
