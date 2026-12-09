import sqlite3
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.app import main


@pytest.fixture
def client():
    main.datasets.clear()
    main.jobs.clear()
    with TestClient(main.app) as test_client:
        yield test_client


def load(client, data=b"x,y\n0,4\n1,6\n2,9\n"):
    response = client.post("/datasets/csv", files={"file": ("sample.csv", data)})
    assert response.status_code == 200
    return response.json()["id"]


def wait(client, job_id):
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        job = client.get(f"/jobs/{job_id}").json()
        if job["status"] not in {"queued", "running"}:
            return job
        time.sleep(0.03)
    pytest.fail("Job did not reach a terminal state")


def test_csv_comparison_runs_real_java(client):
    dataset = load(client)
    response = client.post(
        f"/datasets/{dataset}/jobs",
        json={
            "methods": ["fips", "hfips", "cfips", "fips_rejection"],
            "attributes": ["x", "y"],
            "normalize": True,
            "sample_count": 8,
            "seed": 21,
            "constraints": [{"attribute": "x", "operator": "GT", "value": 0}],
        },
    )
    assert response.status_code == 202
    job = wait(client, response.json()["id"])
    assert job["status"] == "succeeded", job
    methods = job["result"]["methods"]
    assert methods["fips_rejection"]["rejections"] > 0
    for method, result in methods.items():
        assert result["complete"], method
        assert len(result["patterns"]) == 8
    for pattern in methods["cfips"]["patterns"]:
        assert pattern["bounds"][0] in {1, 2}
        assert set(pattern["bounds"][2:]) <= {4, 6, 9}


def test_missing_values_and_malformed_file(client):
    dataset = load(client, b"x,y\n0,\n")
    response = client.post(
        f"/datasets/{dataset}/jobs",
        json={"methods": ["fips"], "attributes": ["y"]},
    )
    assert response.status_code == 422
    assert "column y" in response.json()["detail"]
    assert client.post("/datasets/csv", files={"file": ("x.csv", b"x,y\n1\n")}).status_code == 422


def test_sqlite_table_selection(client, tmp_path: Path):
    path = tmp_path / "input.sqlite"
    with sqlite3.connect(path) as connection:
        connection.executescript(
            "CREATE TABLE sensors (id INTEGER PRIMARY KEY, temperature REAL);"
            "INSERT INTO sensors VALUES (2, 15.0), (1, 12.0);"
        )
    files = {"file": (path.name, path.read_bytes())}
    assert client.post("/sql/tables", files=files).json() == ["sensors"]
    response = client.post("/datasets/sql", files=files, data={"table": "sensors"})
    assert response.status_code == 200
    assert main.datasets[response.json()["id"]].rows == [["1", "12.0"], ["2", "15.0"]]


def test_timeout_stops_job(client, monkeypatch):
    dataset = load(client)
    monkeypatch.setattr(main, "TIMEOUT", 0.00001)
    response = client.post(
        f"/datasets/{dataset}/jobs",
        json={"methods": ["fips"], "attributes": ["x"]},
    )
    assert wait(client, response.json()["id"])["status"] == "timed_out"
