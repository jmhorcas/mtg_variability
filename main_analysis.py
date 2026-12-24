from flamapy.metamodels.fm_metamodel.transformations import UVLReader
from flamapy.metamodels.bdd_metamodel.transformations import FmToBDD
from flamapy.metamodels.bdd_metamodel.operations import BDDConfigurationsNumber


fm = UVLReader("uvl_models/generated/0001-LEA.uvl").transform()
print(fm)

bdd = FmToBDD(fm).transform()
configs = BDDConfigurationsNumber().execute(bdd).get_result()

print(f"Number of configurations: {configs}")