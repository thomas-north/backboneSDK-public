from fastapi.testclient import TestClient

from backbonesdk.api.app import app

client = TestClient(app)


def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


# --- runs routes ---

def test_list_runs_empty():
    response = client.get("/runs")
    assert response.status_code == 200
    assert response.json() == []


def test_get_run_placeholder():
    response = client.get("/runs/run-42")
    assert response.status_code == 200
    data = response.json()
    assert data["run_id"] == "run-42"
    assert "status" in data


# --- workflows routes ---

def test_list_workflows():
    response = client.get("/workflows")
    assert response.status_code == 200
    workflows = response.json()
    assert isinstance(workflows, list)
    assert any(w["name"] == "code_patch" for w in workflows)


def test_submit_code_patch_minimal():
    """Minimal valid TaskRequest for code_patch — no constraints or context needed."""
    payload = {
        "task_id": "t-001",
        "repo_path": "/tmp/repo",
        "user_goal": "Fix the failing test",
    }
    response = client.post("/workflows/code_patch", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["task_id"] == "t-001"
    assert data["workflow"] == "code_patch"
    assert data["status"] == "accepted"


def test_submit_code_patch_with_full_task_request_fields():
    """All TaskRequest fields are preserved and accepted."""
    payload = {
        "task_id": "t-002",
        "repo_path": "/tmp/repo",
        "user_goal": "Add type hints",
        "constraints": ["do not change public API"],
        "context": {"branch": "main"},
    }
    response = client.post("/workflows/code_patch", json=payload)
    assert response.status_code == 200
    assert response.json()["task_id"] == "t-002"


def test_submit_code_patch_missing_required_field():
    """Missing user_goal must return 422."""
    response = client.post("/workflows/code_patch", json={"task_id": "t-001"})
    assert response.status_code == 422


def test_submit_code_patch_rejects_extra_fields():
    """Extra fields not in TaskRequest must be rejected with 422."""
    payload = {
        "task_id": "t-003",
        "repo_path": "/tmp/repo",
        "user_goal": "Fix it",
        "model": "qwen2.5-coder:7b",  # not a TaskRequest field
    }
    response = client.post("/workflows/code_patch", json=payload)
    assert response.status_code == 422


def test_submit_code_patch_workflow_field_defaults_to_code_patch():
    """workflow field is optional in the request and defaults to code_patch."""
    payload = {
        "task_id": "t-004",
        "repo_path": "/tmp/repo",
        "user_goal": "Fix it",
    }
    response = client.post("/workflows/code_patch", json=payload)
    assert response.status_code == 200
    assert response.json()["workflow"] == "code_patch"


def test_submit_code_patch_rejects_wrong_workflow():
    """Supplying a non-code_patch workflow must be rejected."""
    payload = {
        "task_id": "t-005",
        "repo_path": "/tmp/repo",
        "user_goal": "Fix it",
        "workflow": "document_extract",  # not valid for this endpoint
    }
    response = client.post("/workflows/code_patch", json=payload)
    assert response.status_code == 422
