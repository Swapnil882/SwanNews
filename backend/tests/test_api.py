from __future__ import annotations

from datetime import datetime, timezone

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app.api.v1 import channels as channels_router
from app.models.orm import Article, Channel, VerificationReport


def _insert_sample_articles(session_factory: sessionmaker) -> list[int]:
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    with session_factory() as db:
        hindu = db.scalar(select(Channel).where(Channel.region == "India"))
        bbc = db.scalar(select(Channel).where(Channel.region == "Global"))
        assert hindu is not None and bbc is not None

        a1 = Article(
            channel_id=hindu.id,
            title="Parliament Passes Digital Infrastructure Bill",
            url="https://example.in/digital-bill",
            url_hash="hash_a1",
            normalized_title="parliament passes digital infrastructure bill",
            summary="Lawmakers approved funding to expand rural fiber connectivity.",
            full_text="Lawmakers approved new funding to expand rural fiber connectivity across states.",
            published_at=now,
            scraped_at=now,
            ml_label="credible",
            ml_credibility_score=0.71,
            ml_confidence="high",
            verdict=None,
        )
        a2 = Article(
            channel_id=bbc.id,
            title="Global Trade Talks Conclude With Tariff Agreement",
            url="https://example.co.uk/trade-talks",
            url_hash="hash_a2",
            normalized_title="global trade talks conclude with tariff agreement",
            summary="Envoys agreed to lower duties on medical equipment.",
            full_text="Envoys agreed to lower duties on essential medical equipment starting next quarter.",
            published_at=now,
            scraped_at=now,
            ml_label="misleading",
            ml_credibility_score=0.38,
            ml_confidence="medium",
            verdict="mixed_or_unverified",
            verdict_confidence=55,
        )
        db.add_all([a1, a2])
        db.commit()
        db.refresh(a1)
        db.refresh(a2)
        return [a1.id, a2.id]


def test_root_and_health(api_client: TestClient) -> None:
    root_resp = api_client.get("/")
    assert root_resp.status_code == 200
    assert root_resp.json()["docs"] == "/docs"

    health_resp = api_client.get("/api/v1/health")
    assert health_resp.status_code == 200
    data = health_resp.json()
    assert data["status"] == "ok"
    assert data["db_dialect"] in {"sqlite", "postgresql"}
    assert data["db_channels"] == 10
    assert data["db_articles"] == 0
    assert data["llm_provider"] in {"fallback_extractive", "fallback", "gemini", "openai", "ollama"}


def test_channels_crud_ssrf_and_scrape(
    api_client: TestClient, monkeypatch
) -> None:
    list_resp = api_client.get("/api/v1/channels")
    assert list_resp.status_code == 200
    channels = list_resp.json()
    assert len(channels) == 10
    assert all(ch["article_count"] == 0 for ch in channels)

    # SSRF rejection on POST
    ssrf_resp = api_client.post(
        "/api/v1/channels",
        json={
            "name": "Evil Local Feed",
            "region": "Global",
            "category": "Tech",
            "rss_url": "http://127.0.0.1:8080/internal-rss",
        },
    )
    assert ssrf_resp.status_code == 400

    # Valid channel creation using literal public IP (no DNS dependency)
    create_resp = api_client.post(
        "/api/v1/channels",
        json={
            "name": "Custom Public Wire",
            "region": "Global",
            "category": "Science",
            "rss_url": "https://93.184.216.34/science.xml",
        },
    )
    assert create_resp.status_code == 201
    created = create_resp.json()
    assert created["slug"] == "custom-public-wire"
    assert created["reliability_tier"] == "user_added"

    # Duplicate returns 409
    dup_resp = api_client.post(
        "/api/v1/channels",
        json={
            "name": "Custom Public Wire",
            "region": "Global",
            "category": "Science",
            "rss_url": "https://93.184.216.34/science.xml",
        },
    )
    assert dup_resp.status_code == 409

    # PATCH channel
    patch_resp = api_client.patch(
        f"/api/v1/channels/{created['id']}",
        json={"enabled": False, "category": "Research"},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["enabled"] is False
    assert patch_resp.json()["category"] == "Research"

    assert api_client.patch("/api/v1/channels/99999", json={"enabled": False}).status_code == 404

    # Mocked scrape endpoint
    async def fake_scrape_one(db, channel, predictor_fn=None, on_new_articles=None):
        return {
            "channel_id": channel.id,
            "channel_name": channel.name,
            "new_articles": 2,
            "skipped": 1,
            "error": None,
        }

    monkeypatch.setattr(channels_router, "scrape_channel_async", fake_scrape_one)
    scrape_resp = api_client.post(f"/api/v1/channels/scrape?channel_id={created['id']}")
    assert scrape_resp.status_code == 200
    assert scrape_resp.json() == {"channels_scraped": 1, "new_articles": 2, "errors": []}


def test_articles_filter_search_pagination_detail_and_analyze(
    api_client: TestClient,
    temp_db_session,
) -> None:
    _session, TestingSessionLocal, _engine = temp_db_session
    art_ids = _insert_sample_articles(TestingSessionLocal)

    all_resp = api_client.get("/api/v1/articles?page=1&page_size=10")
    assert all_resp.status_code == 200
    payload = all_resp.json()
    assert payload["total"] == 2
    assert len(payload["items"]) == 2

    # Region filter
    india_resp = api_client.get("/api/v1/articles?region=India")
    assert india_resp.status_code == 200
    assert india_resp.json()["total"] == 1
    assert india_resp.json()["items"][0]["region"] == "India"

    # Verdict filter
    mixed_resp = api_client.get("/api/v1/articles?verdict=mixed_or_unverified")
    assert mixed_resp.status_code == 200
    assert mixed_resp.json()["total"] == 1

    # Search filter
    q_resp = api_client.get("/api/v1/articles?q=tariff")
    assert q_resp.status_code == 200
    assert q_resp.json()["total"] == 1
    assert "Tariff" in q_resp.json()["items"][0]["title"]

    # Sort credibility_asc
    sort_resp = api_client.get("/api/v1/articles?sort=credibility_asc")
    assert sort_resp.status_code == 200
    scores = [item["ml_credibility_score"] for item in sort_resp.json()["items"]]
    assert scores == sorted(scores)

    # Pagination
    page_resp = api_client.get("/api/v1/articles?page=1&page_size=1")
    assert page_resp.status_code == 200
    assert page_resp.json()["pages"] == 2
    assert len(page_resp.json()["items"]) == 1

    # Detail + 404
    assert api_client.get("/api/v1/articles/99999").status_code == 404
    detail_resp = api_client.get(f"/api/v1/articles/{art_ids[0]}")
    assert detail_resp.status_code == 200
    detail = detail_resp.json()
    assert detail["full_text"]
    assert detail["analysis"] is None

    # Analyze endpoint persists verdict & analysis_json
    analyze_resp = api_client.post(f"/api/v1/articles/{art_ids[0]}/analyze")
    assert analyze_resp.status_code == 200
    analyzed = analyze_resp.json()
    assert analyzed["verdict"] is not None
    assert analyzed["analysis"] is not None
    assert analyzed["analysis"]["ml_result"] is not None
    assert analyzed["analyzed_at"] is not None


def test_verify_text_and_ssrf_url_reject(
    api_client: TestClient,
    temp_db_session,
) -> None:
    _session, TestingSessionLocal, _engine = temp_db_session

    # Empty request rejected by Pydantic validator (422)
    assert api_client.post("/api/v1/verify", json={}).status_code == 422

    # SSRF URL rejected with 400
    ssrf_resp = api_client.post("/api/v1/verify", json={"url": "http://169.254.169.254/latest/"})
    assert ssrf_resp.status_code == 400

    # Valid text verification persisted to VerificationReport table
    ok_resp = api_client.post(
        "/api/v1/verify",
        json={"text": "Officials announced a new clean water infrastructure investment plan today."},
    )
    assert ok_resp.status_code == 200
    body = ok_resp.json()
    assert body["verdict"] in {
        "likely_credible",
        "mixed_or_unverified",
        "likely_misleading",
        "insufficient_evidence",
    }
    assert 0 <= body["confidence"] <= 100
    assert body["ml_result"] is not None

    with TestingSessionLocal() as db:
        reports = db.scalars(select(VerificationReport)).all()
        assert len(reports) == 1
        assert reports[0].verdict == body["verdict"]


def test_models_endpoint(api_client: TestClient) -> None:
    resp = api_client.get("/api/v1/models")
    assert resp.status_code == 200
    data = resp.json()
    assert data["active_model"]
    assert isinstance(data["benchmarks"], list)
    assert len(data["benchmarks"]) >= 5
    assert "splits" in data["dataset_report"]
