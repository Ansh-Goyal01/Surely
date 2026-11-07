import pytest
from sutra_inventory.tools import load_default
from sutra_solver.engine import Engine


@pytest.fixture(scope="session")
def inv():
    return load_default()


@pytest.fixture(scope="session")
def engine(inv):
    return Engine(inv)
