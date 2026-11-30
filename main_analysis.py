from flamapy.metamodels.fm_metamodel.transformations import UVLReader


fm = UVLReader("uvl_models/generated/0001-LEA.uvl").transform()
print(fm)