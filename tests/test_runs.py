from fastapi.testclient import TestClient


def test_list_runs(client: TestClient) -> None:
    response = client.get("/runs/")
    assert response.status_code == 200
    assert response.json() == {"items": []}


def test_get_run_not_found(client: TestClient) -> None:
    response = client.get("/runs/non-existent-id")
    assert response.status_code == 404
    assert response.json() == {"detail": "Run not found"}
