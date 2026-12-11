"""Self-checks of the layout-analysis toolkit on tiny synthetic layouts: each analysis must flag the defect built
into its case (and pass the clean twin where there is one).

    tools/osic python3 -m pytest analog/layout/viz/tests
"""
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import klayout.db as db      # noqa: E402

import common as C           # noqa: E402
import density as D          # noqa: E402
import isolation as ISO      # noqa: E402
import matching as M         # noqa: E402
import pexmap as P           # noqa: E402


def gds(tmp_path, name, shapes, texts=()):
    """shapes: [(layer name, (x0, y0, x1, y1) um)]; texts: [(layer, text, x, y)] -> path."""
    ly = db.Layout()
    ly.dbu = 0.001
    top = ly.create_cell(name)
    for L, b in shapes:
        top.shapes(ly.layer(*C.LAYERS[L])).insert(db.DBox(*b))
    for L, t, x, y in texts:
        top.shapes(ly.layer(*C.LABELS[L][0])).insert(db.DText(t, db.DTrans(x, y)))
    p = str(tmp_path / f'{name}.gds')
    ly.write(p)
    return p


def fet(name, x, y, w=2.0, sd=('s', 'd'), g='g', dummy=False):
    return dict(name=name, kind='n', vt='', W=w, L=0.5, nf=1, w=w, diff=[x, y, x + 1.0, y + w],
                strips=[x + 0.2, x + 0.8], sd=list(sd), g=g, dummy=dummy)


def lay_with(tmp_path, name, shapes, devices=(), groups=(), texts=()):
    p = gds(tmp_path, name, shapes, texts)
    meta = dict(name=name, bbox=[0, 0, 1, 1], devices=list(devices), resistors=[], parts=[],
                meta=dict(groups=list(groups)))
    return C.Lay(name, gds=p, meta=meta)


# ---------------------------------------------------------------- matching
def test_asymmetric_pair_flagged(tmp_path):
    g = dict(name='pair', type='pair', members={'A': ['XA'], 'B': ['XB']})
    far = lay_with(tmp_path, 'far', [('diff', (0, 0, 60, 2))], [fet('XA', 0, 0), fet('XB', 50, 0)], [g])
    near = lay_with(tmp_path, 'near', [('diff', (0, 0, 60, 2))], [fet('XA', 0, 0), fet('XB', 1.5, 0)], [g])
    rf, rn = M.analyse_group(far, g), M.analyse_group(near, g)
    assert rf['offset'] == pytest.approx(50.0, abs=0.01)
    assert rf['mismatch'] > 0.05 >= rn['mismatch']


def test_common_centroid_abba_is_zero(tmp_path):
    g = dict(name='abba', type='pair', members={'A': ['XA1', 'XA2'], 'B': ['XB1', 'XB2']})
    devs = [fet('XA1', 0, 0), fet('XB1', 2, 0), fet('XB2', 4, 0), fet('XA2', 6, 0)]
    r = M.analyse_group(lay_with(tmp_path, 'abba', [('diff', (0, 0, 8, 2))], devs, [g]), g)
    assert r['offset'] == pytest.approx(0.0, abs=1e-6)


def test_dummies_and_orientation(tmp_path):
    g = dict(name='pair', type='pair', members={'A': ['XA'], 'B': ['XB']})
    devs = [fet('XD0', -1.5, 0, sd=('VSS', 'VSS'), g='VSS', dummy=True), fet('XA', 0, 0),
            fet('XB', 1.5, 0, sd=('db', 's')), fet('XD1', 3.0, 0, sd=('VSS', 'VSS'), g='VSS', dummy=True)]
    r = M.analyse_group(lay_with(tmp_path, 'dm', [('diff', (-2, 0, 5, 2))], devs, [g]), g)
    assert r['dummies'] is True
    assert r['orient_ok'] is False            # B's source is on the other side


# ---------------------------------------------------------------- antenna
def test_long_met3_antenna_flagged(tmp_path):
    # a 0.15 x 0.5 gate whose poly rises through li / m1 / m2 to a 300 um met3 line, no diffusion on the net
    sh = [('diff', (0, 0, 0.5, 1.0)), ('poly', (0.2, -0.5, 0.35, 1.5)), ('poly', (0.0, 1.5, 0.6, 2.1)),
          ('licon', (0.215, 1.715, 0.385, 1.885)), ('li', (0.0, 1.5, 0.6, 2.1)), ('mcon', (0.215, 1.715, 0.385, 1.885)),
          ('m1', (0.0, 1.5, 0.6, 2.1)), ('via1', (0.225, 1.725, 0.375, 1.875)), ('m2', (0.0, 1.5, 0.6, 2.1)),
          ('via2', (0.2, 1.7, 0.4, 1.9)), ('m3', (0.0, 1.5, 300.0, 2.1))]
    lay = C.Lay('ant', gds=gds(tmp_path, 'ant', sh))
    a = D.antenna(lay)
    w = max(a, key=lambda x: x['frac'])
    assert w['layer'] == 'm3' and w['frac'] > 1.0
    # the same with the met3 line 2 um long passes
    sh[-1] = ('m3', (0.0, 1.5, 2.0, 2.1))
    a = D.antenna(C.Lay('ant2', gds=gds(tmp_path, 'ant2', sh)))
    assert max(x['frac'] for x in a) < 1.0


# ---------------------------------------------------------------- latch-up
def test_latchup_far_diffusion_flagged(tmp_path):
    sh = [('tap', (0, 0, 1, 1)), ('psdm', (0, 0, 1, 1)), ('diff', (2, 0, 3, 1)), ('diff', (31, 0, 32, 1)),
          ('nsdm', (2, 0, 32, 1))]
    lay = C.Lay('lu', gds=gds(tmp_path, 'lu', sh))
    _, _, worst, pt = D.latchup(lay, step=0.25)
    assert worst > C.F.LATCHUP_UM and pt[0] > 30
    sh.append(('tap', (33, 0, 34, 1)))
    _, _, worst, _ = D.latchup(C.Lay('lu2', gds=gds(tmp_path, 'lu2', sh)), step=0.25)
    assert worst < C.F.LATCHUP_UM


# ---------------------------------------------------------------- density
def test_density_full_window(tmp_path):
    lay = C.Lay('den', gds=gds(tmp_path, 'den', [('m1', (0, 0, 20, 20)), ('m2', (0, 0, 2, 20))]))
    cs, _, _ = D.windows(lay, 'm1')
    assert cs.max() == pytest.approx(1.0, abs=0.01)
    cs2, _, _ = D.windows(lay, 'm2')
    assert cs2.max() < 0.3


# ---------------------------------------------------------------- coupling
def test_parallel_lines_coupling_site(tmp_path):
    # a clock line ('up') 0.3 um from a bias line ('pr'), 50 um parallel: flagged; the same 5 um apart: not
    def case(name, gap):
        sh = [('m3', (0, 0, 50, 0.3)), ('m3', (0, 0.3 + gap, 50, 0.6 + gap))]
        tx = [('m3', 'up', 1, 0.15), ('m3', 'pr', 1, 0.45 + gap)]
        lay = C.Lay(name, gds=gds(tmp_path, name, sh, tx))
        nets = C.nets(lay)
        assert {'up', 'pr'} <= set(nets)
        a, _ = P.coupling_sites(lay, nets, 'pll_cp', 0.5)
        return a.sum() * 0.25
    assert case('cpl', 0.3) > 10
    assert case('cpl2', 5.0) == pytest.approx(0.0, abs=1e-6)


def test_caps_parse_and_split(tmp_path):
    p = tmp_path / 'x.spice'
    p.write_text('.subckt x up pr VDD VSS\nC0 up pr 2f\nC1 up.t3 VSS 3f\nC2 pr.n1 VDD 1.5f\nC3 a_1_2# up 0.5f\n'
                 'R0 up up.t3 10\n.ends\n')
    cp = P.caps(str(p))
    assert cp['up']['total'] == pytest.approx(5.5)
    assert cp['up']['supply'] == pytest.approx(3.0)
    assert cp['up']['coupling']['pr'] == pytest.approx(2.0)
    rr = P.resist(str(p))
    assert rr['up']['rmax'] == pytest.approx(10.0, rel=1e-3)


# ---------------------------------------------------------------- isolation
def test_isolation_distance(tmp_path):
    sh = [('m2', (0, 0, 40, 0.3)), ('m2', (0, 6.3, 40, 6.6))]
    tx = [('m2', 'up', 1, 0.15), ('m2', 'pr', 1, 6.45)]
    lay = C.Lay('iso', gds=gds(tmp_path, 'iso', sh, tx))
    fig, res = ISO.block_dist(lay, C.nets(lay), 'pll_cp', 'test', str(tmp_path))
    assert res['pr'] == pytest.approx(6.0, abs=0.4)


# ---------------------------------------------------------------- EM: which resistors are metal
def test_em_width_rejects_contact_resistance(tmp_path):
    import power as W
    lay = C.Lay('em', gds=gds(tmp_path, 'em', [('m1', (0, 0, 10, 0.3)), ('m3', (0, -1, 10, 1.5))]))
    sh = {'m1': lay.region('m1'), 'm3': lay.region('m3')}
    # 1 um of met3 2.5 um wide is 0.047 * 1 / 2.5 = 0.019 ohm: the met3 band, not the met1 under it
    w = W.width_at(lay, sh, 5, 0.15, True, length=1.0, r=0.047 / 2.5)
    assert w[1] == 'm3' and w[0] == pytest.approx(2.5, abs=0.01)
    # 1 um of met1 0.3 um wide is 0.42 ohm
    w = W.width_at(lay, sh, 5, 0.15, True, length=1.0, r=0.125 / 0.3)
    assert w[1] == 'm1'
    # 27 ohm over 0.36 um is a contact / diffusion resistance: not rated as metal
    assert W.width_at(lay, sh, 5, 0.15, True, length=0.36, r=27.0) is None


# ---------------------------------------------------------------- differential ΔL
def test_diff_dl_flagged(tmp_path):
    # tx_cml pair outp (40 um) vs outn (20 um) -> |ΔL| ≈ 20 um flagged; matched 40 vs 40 -> passes
    sh = [('m3', (0, 0, 40, 0.3)), ('m3', (0, 1.0, 20, 1.3))]
    tx = [('m3', 'outp', 1, 0.15), ('m3', 'outn', 1, 1.15)]
    lay = C.Lay('tx_cml', gds=gds(tmp_path, 'dl_bad', sh, tx))
    mets, _, data = P.analyse_dl('tx_cml', lay, 'test', str(tmp_path), C.nets(lay))
    assert any(m['name'] == 'worst differential ΔL' and not m['ok'] and m['value'] > 15.0 for m in mets)
    sh2 = [('m3', (0, 0, 40, 0.3)), ('m3', (0, 1.0, 40, 1.3))]
    lay2 = C.Lay('tx_cml', gds=gds(tmp_path, 'dl_ok', sh2, tx))
    mets2, _, _ = P.analyse_dl('tx_cml', lay2, 'test', str(tmp_path), C.nets(lay2))
    assert any(m['name'] == 'worst differential ΔL' and m['ok'] and m['value'] < 0.5 for m in mets2)
