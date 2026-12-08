# print a GDS top cell's size: klayout -b -rd gds=<file> -r layout/bbox.py
import pya
ly = pya.Layout()
ly.read(gds)
b = ly.top_cell().dbbox()
print(f'{b.width():.1f} x {b.height():.1f} um')
