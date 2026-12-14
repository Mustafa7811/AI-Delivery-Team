from conftest import csrf_from


def test_pages_load(client):
    for url in ["/", "/teams", "/accessibility", "/new/discovery", "/new/defect_triage?example=1"]:
        assert client.get(url).status_code == 200, url


def test_unknown_pages_return_404(client):
    assert client.get("/runs/999").status_code == 404
    assert client.get("/new/not-a-team").status_code == 404


def test_post_without_csrf_token_is_refused(client):
    response = client.post("/runs", data={"team_id": "discovery", "title": "x", "brief": "y"})
    assert response.status_code == 400


def test_security_headers_are_set(client):
    headers = client.get("/").headers
    assert "default-src 'self'" in headers["Content-Security-Policy"]
    assert headers["X-Frame-Options"] == "DENY"
    assert headers["X-Content-Type-Options"] == "nosniff"


def test_missing_brief_shows_an_error_summary(client):
    token = csrf_from(client.get("/new/discovery"))
    response = client.post("/runs", data={"csrf_token": token, "team_id": "discovery", "title": "T", "brief": ""})
    assert response.status_code == 400
    page = response.get_data(as_text=True)
    assert "There is a problem" in page
    assert "<title>Error:" in page


def test_full_run_through_the_web_pages(client):
    token = csrf_from(client.get("/new/defect_triage?example=1"))
    response = client.post("/runs", data={
        "csrf_token": token, "team_id": "defect_triage", "title": "Bug triage", "brief": "1. Typo on start page",
    })
    assert response.status_code == 302
    run_url = response.headers["Location"]

    page = client.get(run_url).get_data(as_text=True)
    assert "Waiting for your review" in page
    assert "Defect Triage agent" in page

    client.post(f"{run_url}/approve", data={"csrf_token": token})
    client.post(f"{run_url}/approve", data={"csrf_token": token})
    page = client.get(run_url).get_data(as_text=True)
    assert "Run complete" in page
    assert "Hold" in page

    export = client.get(f"{run_url}/export.md")
    assert export.status_code == 200
    assert "## Release Advisor agent" in export.get_data(as_text=True)
    assert "## Audit log" in export.get_data(as_text=True)


def test_stopped_run_shows_stopped_in_the_progress_list(client):
    token = csrf_from(client.get("/new/defect_triage?example=1"))
    run_url = client.post("/runs", data={
        "csrf_token": token, "team_id": "defect_triage", "title": "Bug triage", "brief": "1. Typo on start page",
    }).headers["Location"]
    client.post(f"{run_url}/stop", data={"csrf_token": token})
    page = client.get(run_url).get_data(as_text=True)
    assert "Waiting for your review" not in page
    assert '<span class="steps__status">Stopped</span>' in page


def test_agent_output_is_html_escaped(client):
    token = csrf_from(client.get("/new/discovery"))
    response = client.post("/runs", data={
        "csrf_token": token, "team_id": "discovery", "title": "<script>alert(1)</script>", "brief": "A brief",
    })
    page = client.get(response.headers["Location"]).get_data(as_text=True)
    assert "<script>alert(1)</script>" not in page
    assert "&lt;script&gt;" in page


def test_health_check(client):
    assert client.get("/healthz").get_json()["status"] == "ok"
