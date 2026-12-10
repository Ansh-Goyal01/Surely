"""Structural guard for decision D-005: the checker is independent of the solver.

surely_checker may import surely_models only. surely_models imports nothing from its siblings.
"""

import ast
from pathlib import Path

SOLVER_ROOT = Path(__file__).resolve().parents[1]


def imported_top_level_packages(package_dir: Path) -> set[str]:
    found: set[str] = set()
    for source in package_dir.rglob("*.py"):
        tree = ast.parse(source.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                found.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                found.add(node.module.split(".")[0])
    return found


def test_checker_never_imports_the_solver():
    assert "surely_solver" not in imported_top_level_packages(SOLVER_ROOT / "surely_checker")


def test_models_import_neither_solver_nor_checker():
    imports = imported_top_level_packages(SOLVER_ROOT.parent / "models" / "surely_models")
    assert imports.isdisjoint({"surely_solver", "surely_checker"})
