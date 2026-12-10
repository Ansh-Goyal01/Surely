import pytest

from surely_inventory import InventoryProvider, SyntheticProvider, TBOProvider


def test_synthetic_provider_labels_itself_synthetic_and_seeded():
    provider = SyntheticProvider(seed=1)

    assert provider.describe() == {"provider": "synthetic", "seed": 1, "synthetic": True}


def test_synthetic_provider_satisfies_the_provider_protocol():
    assert isinstance(SyntheticProvider(seed=1), InventoryProvider)


def test_tbo_provider_is_a_stub_that_refuses_to_run():
    with pytest.raises(NotImplementedError, match="no real TBO API docs"):
        TBOProvider().describe()
