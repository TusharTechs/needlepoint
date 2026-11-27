from fastapi.testclient import TestClient

from needlepoint.server import app

c = TestClient(app)


def test_health_and_meta():
    assert c.get("/api/health").json()["status"] == "ok"
    m = c.get("/api/meta").json()
    assert "instruments" in m["families"] and len(m["gates"]) >= 8


def test_generate_inspect_proof_export():
    g = c.post("/api/generate", json={"family": "instruments", "n": 4, "seed": 11, "difficulty": [1, 2]}).json()
    assert len(g["tasks"]) == 4
    t = g["tasks"][0]
    d = c.get(f"/api/tasks/{t['run_id']}/{t['task_id']}?reveal=true").json()
    assert "answer" in d and all(v["pass"] for v in d["certificate"]["gates"].values())
    assert "answer" not in c.get(f"/api/tasks/{t['run_id']}/{t['task_id']}").json()      # hidden by default
    pr = c.get(f"/api/tasks/{t['run_id']}/{t['task_id']}/proof").json()
    assert pr["verdicts"] and all(v["agree"] for v in pr["verdicts"])
    z = c.get(f"/api/export/{t['run_id']}?format=jsonl")
    assert z.status_code == 200 and z.headers["content-type"] == "application/zip"


def test_fault_lab_catches_defect():
    f = c.post("/api/faults/inject", json={"kind": "leak", "seed": 1}).json()
    assert f["caught"] and f["intended_gate"] in f["caught_by"]


def test_path_traversal_rejected():
    assert c.get("/api/tasks/..%2F..%2Fetc/passwd").status_code in (400, 404)
    assert c.get("/api/runs/../../etc").status_code in (400, 404)
