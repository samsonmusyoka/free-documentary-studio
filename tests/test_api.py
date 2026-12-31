from unittest.mock import patch

from fastapi.testclient import TestClient

from app.schemas import Candidate, SearchResponse
from app.services.media_probe import MediaProbe


def test_health_policy_and_paid_refusal(client: TestClient):
    assert client.get("/health").json()["mode"] == "FREE_ONLY"
    assert client.get("/api/policy").json()["automatic_billing"] is False
    response = client.post("/api/paid/request?service=cloud-render")
    assert response.status_code == 402
    assert "PAID SERVICE REQUIRED — FREE ALTERNATIVE UNAVAILABLE" in response.json()["detail"]


def test_project_scene_dashboard_and_credits(client: TestClient):
    project = client.post(
        "/api/projects",
        json={"title": "API Test", "aspect_ratio": "9:16", "fps": 30},
    )
    assert project.status_code == 201
    payload = project.json()
    assert payload["target_width"] == 2160
    assert payload["target_height"] == 3840
    project_id = payload["id"]

    scene = client.post(
        f"/api/projects/{project_id}/scenes",
        json={
            "position": 0,
            "title": "Opening",
            "narration": "Test narration",
            "search_queries": ["Juba city aerial"],
            "duration_seconds": 6,
            "transition": "fade",
        },
    )
    assert scene.status_code == 201

    dashboard = client.get("/api/dashboard").json()
    assert dashboard["estimated_monetary_cost_usd"] == 0.0
    assert dashboard["paid_services_used"] is False
    assert dashboard["projects"][0]["title"] == "API Test"

    credits = client.get(f"/api/projects/{project_id}/credits")
    assert credits.status_code == 200
    assert credits.json()["software_and_media_cost_usd"] == 0.0


def test_local_import_requires_license_and_stores_provenance(client: TestClient, tmp_path):
    project = client.post("/api/projects", json={"title": "Import Test"}).json()
    media = tmp_path / "clip.mp4"
    media.write_bytes(b"fake")
    payload = {
        "local_path": str(media),
        "source_website": "https://mixkit.co/",
        "title": "Local clip",
        "creator": "Creator",
        "license_name": "Mixkit Free License",
        "license_url": "https://mixkit.co/license/",
        "confirm_license": True,
    }
    with patch(
        "app.services.local_assets.probe_media",
        return_value=MediaProbe(1920, 1080, 5, "h264", "aac"),
    ):
        response = client.post(
            f"/api/projects/{project['id']}/assets/import-local", json=payload
        )
    assert response.status_code == 201
    asset = response.json()
    assert asset["license_verified"] is True
    assert asset["original_width"] == 1920
    assert asset["source_website"] == "https://mixkit.co/"

    denied = client.post(
        f"/api/projects/{project['id']}/assets/import-local",
        json={**payload, "confirm_license": False},
    )
    assert denied.status_code == 409


def test_search_records_free_provider_usage(client: TestClient, monkeypatch):
    project = client.post("/api/projects", json={"title": "Search Test"}).json()

    async def fake_search(request):
        return SearchResponse(
            query=request.query,
            candidates=[
                Candidate(
                    provider="wikimedia",
                    source_website="https://commons.wikimedia.org/",
                    original_media_url="https://example.org/video.webm",
                    license_name="CC BY 4.0",
                    license_verified=True,
                )
            ],
            provider_status={"wikimedia": "ok (1 candidates)"},
        )

    monkeypatch.setattr("app.api.discovery_engine.search", fake_search)
    response = client.post(
        f"/api/projects/{project['id']}/search",
        json={"query": "test scene", "per_provider": 5},
    )
    assert response.status_code == 200
    assert len(response.json()["candidates"]) == 1
    dashboard = client.get("/api/dashboard").json()
    assert any(item["service"] == "wikimedia" for item in dashboard["usage_by_service"])


def test_stepfun_quota_validation(client: TestClient):
    assert client.post("/api/stepfun/quota", json={"used": 5, "limit": 10}).status_code == 200
    assert client.post("/api/stepfun/quota", json={"used": 11, "limit": 10}).status_code == 400


def test_automation_job_can_be_queued(client: TestClient, monkeypatch):
    from app.models import AutomationJob

    def fake_enqueue(db, payload):
        job = AutomationJob(
            topic=payload.topic,
            target_minutes=payload.target_minutes,
            privacy_status=payload.privacy_status,
            auto_publish=payload.auto_publish,
        )
        db.add(job)
        db.commit()
        db.refresh(job)
        return job

    monkeypatch.setattr("app.api.automation_queue.enqueue", fake_enqueue)
    response = client.post(
        "/api/automation",
        json={
            "topic": "South Sudan history",
            "target_minutes": 10,
            "privacy_status": "public",
            "auto_publish": True,
        },
    )
    assert response.status_code == 202
    assert response.json()["topic"] == "South Sudan history"
    assert client.get("/api/automation").json()[0]["target_minutes"] == 10
