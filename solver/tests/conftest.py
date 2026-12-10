import pytest
from surely_inventory.tools import load_default
from surely_solver.engine import Engine


@pytest.fixture(scope="session")
def inv():
    return load_default()


@pytest.fixture(scope="session")
def engine(inv):
    return Engine(inv)
