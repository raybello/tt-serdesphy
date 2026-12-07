# XOR two GDS files layer by layer (all hierarchy flattened). klayout -b -r tools/xor_gds.py -rd a=<gds> -rd b=<gds>
import pya, sys
# a, b from -rd
la, lb = pya.Layout(), pya.Layout(); la.read(a); lb.read(b)
ta, tb = la.top_cell(), lb.top_cell()
diff = 0
idx = {(i.layer, i.datatype): li for li, i in zip(lb.layer_indexes(), lb.layer_infos())}
for li, info in zip(la.layer_indexes(), la.layer_infos()):
    ra = pya.Region(ta.begin_shapes_rec(li))
    lj = idx.get((info.layer, info.datatype))
    rb = pya.Region(tb.begin_shapes_rec(lj)) if lj is not None else pya.Region()
    x = ra ^ rb
    if not x.is_empty(): diff += x.count(); print('  layer', info, 'xor shapes', x.count())
for li, info in zip(lb.layer_indexes(), lb.layer_infos()):
    if la.find_layer(info.layer, info.datatype) is None and not pya.Region(tb.begin_shapes_rec(li)).is_empty():
        diff += 1; print('  layer only in ref', info)
print('XOR', a.split('/')[-1], 'diff', diff)
