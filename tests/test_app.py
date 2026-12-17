"""The app through HTTP: pages, form, actions."""

import httpx
import pytest

from app.reports import MAX_PHOTO_BYTES

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 20
FORM = {"property": "ALDER/300", "unit_id": "1", "description": "The tap drips."}


def send(client, **changes):
    return client.post("/reports", data=FORM | changes)


def test_home_leads_to_the_worklist(client):
    assert client.get("/").url.path == "/worklist"


def test_properties_and_detail(client):
    page = client.get("/properties").text
    assert "Total: 3 properties" in page and "€1,300.50" in page
    detail = client.get("/properties/ALDER/300").text
    assert "A02" in detail and "A03" not in detail, "A03 does not exist yet"
    assert "€500.00" in detail and "€800.50" not in detail


@pytest.mark.parametrize("path", ["/properties/ALDER/1", "/reports/99", "/reports/99/photo"])
def test_unknown_pages_are_404(client, path):
    assert client.get(path).status_code == 404


def test_form_offers_only_existing_units(client):
    page = client.get("/reports/new?property=ALDER/300&unit_id=2").text
    assert '<option value="2" selected>' in page
    assert '<option value="4"' not in page


def test_report_is_saved_with_the_suggestion(client):
    response = send(client)
    assert response.url.path == "/reports/1" and "AI: Because." in response.text
    page = client.get("/worklist").text
    assert "The tap drips." in page and "Accept" in page


@pytest.mark.parametrize("changes", [
    {"unit_id": "4"},                                 # does not exist yet
    {"unit_id": "5"},                                 # belongs to another property
    {"unit_id": "77"}, {"unit_id": ""}, {"unit_id": "x"},
    {"description": "   "}, {"description": "x" * 4001},
    {"property": ""}, {"property": "ALDER/1"},
])
def test_invalid_report_is_rejected_before_the_model_is_asked(client, fake_model, changes):
    calls = fake_model("unused")
    assert send(client, **changes).status_code == 400
    assert calls == []
    assert "No reports match" in client.get("/worklist?status=all").text


@pytest.mark.parametrize("answer", [httpx.ConnectError("down"), '{"trade": "gardening"}'])
def test_report_is_saved_when_the_model_fails(client, fake_model, answer):
    fake_model(answer)
    assert "no usable answer" in send(client).text
    assert "unsorted (1)" in client.get("/worklist").text


def test_emergency_is_recognised_when_the_model_fails(client, fake_model):
    fake_model(httpx.ConnectError("down"))
    send(client, description="It smells of gas.")
    page = client.get("/worklist").text
    assert "emergency (1)" in page and "unsorted (0)" in page and "Safety rule: gas" in page


def test_photo_is_stored_and_shown(client):
    client.post("/reports", data=FORM, files={"photo": ("my.exe", PNG)})
    response = client.get("/reports/1/photo")
    assert response.content == PNG and response.headers["content-type"] == "image/png"


@pytest.mark.parametrize("content", [b"<script>", PNG + b"0" * MAX_PHOTO_BYTES])
def test_wrong_photo_is_rejected(client, content):
    assert client.post("/reports", data=FORM, files={"photo": ("a.png", content)}).status_code == 400


def test_text_is_escaped(client):
    send(client, description="<script>alert(1)</script>")
    client.post("/worklist/1/close", data={"note": "<b>done</b>"})
    page = client.get("/worklist?status=all").text
    assert "<script>alert" not in page and "<b>done</b>" not in page


def test_done_shows_a_note_field_and_the_note_stays_visible(client):
    send(client)
    page = client.get("/worklist").text
    assert "Done</summary>" in page and 'name="note"' in page
    response = client.post("/worklist/1/close", data={"note": "Washer replaced.", "f_trade": "plumbing"})
    assert str(response.url).endswith("/worklist?trade=plumbing&closed=1")
    assert "Report 1 is closed." in response.text and "Washer replaced." in response.text
    assert "Washer replaced." in client.get("/worklist?status=closed").text
    reopened = client.post("/worklist/1/reopen").text
    assert "Earlier note:" in reopened and "Report 1 is closed." not in reopened


def test_accept_and_correct_return_to_the_same_list(client):
    send(client)
    response = client.post("/worklist/1/accept", data={"f_status": "all"})
    assert response.url.query == b"status=all" and "<strong>accepted</strong>" in response.text
    page = client.post("/worklist/1/classify", data={"trade": "heating", "urgency": "urgent"}).text
    assert "<strong>corrected</strong>" in page and "suggested: plumbing" in page


@pytest.mark.parametrize("query", ["urgency=high", "trade=magic", "status=gone", "property=X", "property=ALDER/1"])
def test_invalid_filter_is_400(client, query):
    assert client.get(f"/worklist?{query}").status_code == 400


def test_invalid_actions(client):
    send(client)
    assert client.post("/worklist/1/classify", data={"trade": "magic", "urgency": "urgent"}).status_code == 400
    assert client.post("/worklist/1/close", data={"note": "x" * 1001}).status_code == 400
    assert client.post("/worklist/9/close").status_code == 404


def test_message_after_closing_only_for_closed_reports(client):
    send(client)
    assert "is closed." not in client.get("/worklist?closed=1").text
    assert client.get("/worklist?closed=99").status_code == 404
