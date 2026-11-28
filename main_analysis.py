from flamapy.metamodels.fm_metamodel.transformations import UVLReader


fm = UVLReader("data/cards/0001-LEA-Limited Edition Alpha.csv").transform()
print(fm)