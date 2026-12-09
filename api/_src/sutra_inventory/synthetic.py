from dataclasses import dataclass


@dataclass(frozen=True)
class SyntheticProvider:
    """Seeded synthetic inventory. Every result built on it must be labelled synthetic."""

    seed: int

    def describe(self) -> dict[str, object]:
        return {"provider": "synthetic", "seed": self.seed, "synthetic": True}
