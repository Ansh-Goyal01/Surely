"""Independent H1-H12 checker, implemented in Phase 1 from the constraint table.

May import sutra_models only. It must never import sutra_solver (decision D-005),
otherwise "0 invalid plans" would be a self-check rather than evidence.
"""

from sutra_checker.checker import Checker

__all__ = ["Checker"]
