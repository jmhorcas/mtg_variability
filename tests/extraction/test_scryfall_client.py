"""Scryfall client: headers, rate limits, 429 lock-out, pagination."""

import pytest

from mtg_variability.extraction.scryfall.client import (
    API, ScryfallClient, ScryfallError, ScryfallNotFound,
)
from mtg_variability.extraction.scryfall.options import ScryfallOptions


class Response:
    def __init__(self, status=200, payload=None, headers=None):
        self.status_code, self._payload, self.headers = status, payload or {}, headers or {}
        self.text = str(self._payload)

    def json(self):
        return self._payload


class FakeSession:
    def __init__(self, responses):
        self.responses, self.calls, self.headers = list(responses), [], {}

    def get(self, url, params=None, timeout=None, stream=False):
        self.calls.append((url, params))
        return self.responses.pop(0)


class Clock:
    """Fake time: sleeping advances it, so throttling is deterministic."""

    def __init__(self):
        self.now, self.sleeps = 0.0, []

    def time(self):
        return self.now

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.now += seconds


def client(responses, **options):
    clock, session = Clock(), FakeSession(responses)
    return ScryfallClient(ScryfallOptions(**options), session, sleep=clock.sleep, clock=clock.time), session, clock


def test_every_request_identifies_the_application():
    _, session, _ = client([], user_agent="MTGVariability/1.0", contact="me@example.org")

    assert session.headers["User-Agent"] == "MTGVariability/1.0 me@example.org"
    assert session.headers["Accept"].startswith("application/json")


def test_search_is_limited_to_two_requests_per_second_and_others_to_ten():
    c, _, clock = client([Response(payload={})] * 4)

    c.get(f"{API}/cards/search", {"q": "e:lea"})
    c.get(f"{API}/cards/search", {"q": "e:leb"})      # must wait 0.5 s
    c.get(f"{API}/sets")
    c.get(f"{API}/sets")                               # must wait 0.1 s

    assert clock.sleeps == [pytest.approx(0.5), pytest.approx(0.1)]


def test_rate_limit_settings_below_scryfall_limits_are_rejected():
    with pytest.raises(ValueError):
        ScryfallOptions(search_delay=0.2)
    with pytest.raises(ValueError):
        ScryfallOptions(request_delay=0.05)
    with pytest.raises(ValueError):
        ScryfallOptions(source="unknown")


def test_http_429_waits_the_lockout_and_retries():
    c, session, clock = client([Response(429), Response(payload={"ok": 1})])

    assert c.get(f"{API}/sets") == {"ok": 1}
    assert len(session.calls) == 2 and max(clock.sleeps) >= 30


def test_server_errors_are_retried_with_backoff_then_give_up():
    c, session, _ = client([Response(503)] * 5, )

    with pytest.raises(ScryfallError):
        c.get(f"{API}/sets")
    assert len(session.calls) == 5


def test_not_found_is_a_distinct_error():
    c, _, _ = client([Response(404, {"details": "no cards"})])

    with pytest.raises(ScryfallNotFound):
        c.get(f"{API}/cards/search", {"q": "e:zzz"})


def test_pagination_follows_next_page_until_has_more_is_false():
    pages = [
        Response(payload={"data": [1, 2], "has_more": True, "next_page": f"{API}/cards/search?page=2"}),
        Response(payload={"data": [3], "has_more": False}),
    ]
    c, session, _ = client(pages)

    assert list(c.paginate(f"{API}/cards/search", {"q": "e:lea"})) == [1, 2, 3]
    assert session.calls[1] == (f"{API}/cards/search?page=2", None)   # next_page carries the query
