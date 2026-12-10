"""A tiny CP-SAT solve that proves OR-Tools is installed and working on this machine."""

from ortools.sat.python import cp_model


def run_smoke_solve() -> dict[str, str | int]:
    """Maximise 2x + y with x + y <= 5 and x <= 3; the optimum is x=3, y=2, objective 8."""
    model = cp_model.CpModel()
    x = model.new_int_var(0, 3, "x")
    y = model.new_int_var(0, 5, "y")
    model.add(x + y <= 5)
    model.maximize(2 * x + y)

    solver = cp_model.CpSolver()
    status = solver.solve(model)
    return {"status": solver.status_name(status), "objective": int(solver.objective_value)}
