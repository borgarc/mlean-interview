import pytest

from access.factories import make_user
from organization.factories import make_facility, make_perimeter


@pytest.fixture
def perimeter_tree():
    """Loncheados → Ibéricos → Corte, inside one Facility."""
    facility = make_facility(name="Campofrío Burgos")
    loncheados = make_perimeter(facility=facility, name="Loncheados")
    ibericos = make_perimeter(facility=facility, name="Ibéricos", parent=loncheados)
    corte = make_perimeter(facility=facility, name="Corte", parent=ibericos)
    return {"facility": facility, "loncheados": loncheados, "corte": corte}


@pytest.fixture
def administrator(perimeter_tree):
    return make_user(facility=perimeter_tree["facility"], is_facility_admin=True)
