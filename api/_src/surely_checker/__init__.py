"""Independent H1-H12 checker, implemented in Phase 1 from the constraint table.

May import surely_models only. It must never import surely_solver (decision D-005),
otherwise "0 invalid plans" would be a self-check rather than evidence.
"""

from surely_checker.checker import Checker

__all__ = ["Checker"]
