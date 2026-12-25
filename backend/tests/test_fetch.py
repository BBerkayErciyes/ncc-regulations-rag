import httpx
import pytest

from app.ingest.fetch import Fetcher, FetchError

ROBOTS = "User-agent: *\nCrawl-delay: 10\nDisallow: /admin/\n"


class FakeTime:
    def __init__(self):
        self.now = 0.0
        self.sleeps = []

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.now += seconds


def make_fetcher(handler, time):
    def with_robots(request):
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text=ROBOTS)
        return handler(request)

    return Fetcher(
        "test-agent",
        1,
        "ncc.example.edu",
        transport=httpx.MockTransport(with_robots),
        sleep=time.sleep,
        clock=lambda: time.now,
    )


def test_crawl_delay_from_robots_is_respected():
    time = FakeTime()
    with make_fetcher(lambda request: httpx.Response(200, text="ok"), time) as fetcher:
        fetcher.get("https://ncc.example.edu/a")
        fetcher.get("https://ncc.example.edu/b")

    assert time.sleeps == [10, 10]


def test_disallowed_and_foreign_urls_are_not_requested():
    requested = []

    def handler(request):
        requested.append(request.url)
        return httpx.Response(302, headers={"location": "https://other.example.org/"})

    with make_fetcher(handler, FakeTime()) as fetcher:
        with pytest.raises(FetchError, match="robots"):
            fetcher.get("https://ncc.example.edu/admin/x")
        with pytest.raises(FetchError, match="outside"):
            fetcher.get("https://ncc.example.edu/redirect")

    assert requested == [httpx.URL("https://ncc.example.edu/redirect")]


def test_temporary_errors_are_retried_and_missing_pages_are_not():
    statuses = iter([503, 200, 404])
    with make_fetcher(lambda request: httpx.Response(next(statuses)), FakeTime()) as fetcher:
        fetcher.get("https://ncc.example.edu/a")
        with pytest.raises(FetchError, match="404"):
            fetcher.get("https://ncc.example.edu/b")


def test_gives_up_after_three_attempts():
    calls = []

    def handler(request):
        calls.append(request)
        raise httpx.ReadTimeout("slow")

    with (
        make_fetcher(handler, FakeTime()) as fetcher,
        pytest.raises(FetchError, match="after 3 attempts"),
    ):
        fetcher.get("https://ncc.example.edu/a")
    assert len(calls) == 3
