from fastapi.testclient import TestClient

from surely_solver.app import app

client = TestClient(app)


def test_health_reports_service_and_ortools_version():
    response = client.get("/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["service"] == "solver"
    assert body["ortools"].startswith("9.15")


def test_health_runs_a_cpsat_smoke_solve_to_proven_optimality():
    body = client.get("/health").json()

    smoke = body["cpsat_smoke"]
    # maximise 2x + y with x + y <= 5, x <= 3  ->  x=3, y=2, objective 8
    assert smoke["status"] == "OPTIMAL"
    assert smoke["objective"] == 8
