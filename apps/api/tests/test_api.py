import os

from fastapi.testclient import TestClient

os.environ["OPENAI_API_KEY"] = ""

from app.main import app
from app.services.content_fetcher import FetchedContent


client = TestClient(app)


def test_health_endpoint_reports_backend():
    response = client.get("/api/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["model_backend"] in {"mock", "openai"}
    assert payload["embedding_backend"] in {"hash", "openai"}
    assert payload["storage_backend"] in {"memory", "postgres"}
    assert payload["cache_backend"] in {"none", "redis"}


def test_dashboard_endpoint_returns_seeded_snapshot():
    response = client.get("/api/dashboard")
    assert response.status_code == 200
    payload = response.json()
    assert payload["learner_id"] == "demo-learner"
    assert payload["theme_id"] == "python_foundations"
    assert "loops" in payload["mastery_map"]


def test_generate_recommendations_returns_items():
    response = client.post("/api/recommendations/generate", json={"learner_id": "demo-learner"})
    assert response.status_code == 200
    payload = response.json()
    assert payload["target_nodes"]
    assert payload["items"]
    assert "discovered_resource_count" in payload
    assert "discovered_resource_titles" in payload
    assert "discovery_message" in payload


def test_generate_and_submit_exercise_updates_mastery():
    create_response = client.post(
        "/api/exercises/generate",
        json={"learner_id": "demo-learner", "theme_id": "python_foundations", "target_node_id": "loops"},
    )
    assert create_response.status_code == 200
    exercise = create_response.json()

    answers = {question["id"]: "循环会重复执行语句，并逐步改变状态。" for question in exercise["questions"]}
    submit_response = client.post(
        f"/api/exercises/{exercise['id']}/submit",
        json={"learner_id": "demo-learner", "theme_id": "python_foundations", "answers": answers},
    )
    assert submit_response.status_code == 200
    payload = submit_response.json()
    assert payload["theme_id"] == "python_foundations"
    assert payload["updated_mastery"]["node_id"] == "loops"
    assert payload["next_resources"]


def test_content_upload_tags_and_stores_resource():
    response = client.post(
        "/api/content/upload",
        json={
            "source_type": "markdown",
            "theme_id": "python_foundations",
            "title": "循环总结",
            "content": "循环可以帮助我们重复执行任务，并且常和列表一起使用。",
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "completed"
    assert "loops" in payload["tag_result"]


def test_link_upload_fetches_remote_content(monkeypatch):
    def fake_fetch(url: str):
        assert url == "https://example.com/recursion"
        return FetchedContent(
            title="递归最小示例",
            content="递归 的关键是终止条件。递归 常用来处理树和嵌套结构。",
            url=url,
        )

    monkeypatch.setattr("app.graphs.workflows.fetch_remote_content", fake_fetch)

    response = client.post(
        "/api/content/upload",
        json={
            "source_type": "link",
            "theme_id": "algorithms",
            "url": "https://example.com/recursion",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "completed"
    assert payload["theme_id"] == "algorithms"
    assert "recursion" in payload["tag_result"]
