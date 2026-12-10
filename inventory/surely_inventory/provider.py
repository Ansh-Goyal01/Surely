from typing import Protocol, runtime_checkable


@runtime_checkable
class InventoryProvider(Protocol):
    """Source of flights, hotels, transfers and activities.

    Phase 0 defines only `describe`. Search methods are added in Phase 1 with the
    domain model; nothing is added speculatively before then.
    """

    def describe(self) -> dict[str, object]: ...
