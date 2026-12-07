"""FR-05: optional limit/offset on the public event list, and large id lists in one query."""

from app.services import events as event_service


def _titles(response):
    return [e["title"] for e in response.json()]


def _make_events(create_event, organizer, count):
    for i in range(count):
        create_event(organizer, title=f"Event {i:02d}")


def test_without_limit_every_event_is_returned(client, make_organizer, create_event):
    _make_events(create_event, make_organizer("org@newuu.uz"), 7)

    response = client.get("/api/events")

    assert response.status_code == 200
    assert len(response.json()) == 7


def test_limit_returns_only_that_many_events(client, make_organizer, create_event):
    _make_events(create_event, make_organizer("org@newuu.uz"), 7)

    response = client.get("/api/events", params={"limit": 3})

    assert len(response.json()) == 3


def test_offset_skips_events_and_pages_do_not_overlap(client, make_organizer, create_event):
    _make_events(create_event, make_organizer("org@newuu.uz"), 7)

    everything = _titles(client.get("/api/events"))
    page1 = _titles(client.get("/api/events", params={"limit": 3, "offset": 0}))
    page2 = _titles(client.get("/api/events", params={"limit": 3, "offset": 3}))
    page3 = _titles(client.get("/api/events", params={"limit": 3, "offset": 6}))

    assert page1 + page2 + page3 == everything
    assert len(page3) == 1


def test_offset_without_limit_returns_the_rest(client, make_organizer, create_event):
    _make_events(create_event, make_organizer("org@newuu.uz"), 5)

    everything = _titles(client.get("/api/events"))

    assert _titles(client.get("/api/events", params={"offset": 2})) == everything[2:]


def test_offset_past_the_end_returns_an_empty_list(client, make_organizer, create_event):
    _make_events(create_event, make_organizer("org@newuu.uz"), 3)

    response = client.get("/api/events", params={"limit": 5, "offset": 50})

    assert response.status_code == 200
    assert response.json() == []


def test_invalid_limit_and_offset_are_rejected(client):
    for params in ({"limit": 0}, {"limit": 101}, {"limit": -1}, {"offset": -1}, {"limit": "x"}):
        assert client.get("/api/events", params=params).status_code == 422


def test_limit_works_together_with_search_and_category(client, make_organizer, create_event):
    organizer = make_organizer("org@newuu.uz")
    _make_events(create_event, organizer, 4)

    response = client.get("/api/events", params={"q": "event", "category": "academic", "limit": 2})

    assert len(response.json()) == 2


def test_counts_are_correct_when_the_id_list_is_split_into_chunks(
    client, make_user, make_organizer, create_event, monkeypatch
):
    """With a chunk size of 2, five events need three queries; every count must still match."""
    monkeypatch.setattr(event_service, "_ACTIVE_COUNT_CHUNK", 2)
    organizer = make_organizer("org@newuu.uz")
    events = [create_event(organizer, title=f"E{i}") for i in range(5)]
    student = make_user("s@newuu.uz")
    # Register for the 1st, 3rd and 5th event (different chunks).
    for index in (0, 2, 4):
        response = client.post(f"/api/events/{events[index]['id']}/registration", headers=student)
        assert response.status_code == 201

    counts = {e["id"]: e["active_registrations"] for e in client.get("/api/events").json()}

    assert counts == {
        events[0]["id"]: 1,
        events[1]["id"]: 0,
        events[2]["id"]: 1,
        events[3]["id"]: 0,
        events[4]["id"]: 1,
    }
