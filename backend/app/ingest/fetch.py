"""Polite HTTP client: one request at a time, robots.txt rules and crawl delay, few retries."""

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser

import httpx

log = logging.getLogger(__name__)

MAX_BYTES = 30 * 1024 * 1024
MAX_ATTEMPTS = 3
MAX_REDIRECTS = 5
RETRY_STATUSES = {429, 500, 502, 503, 504}


class FetchError(Exception):
    pass


@dataclass(frozen=True)
class Response:
    url: str
    content: bytes
    content_type: str


class Fetcher:
    def __init__(
        self,
        user_agent: str,
        min_delay: float,
        allowed_host: str,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._client = httpx.Client(
            headers={"User-Agent": user_agent}, timeout=60, transport=transport
        )
        self._user_agent = user_agent
        self._delay = min_delay
        self._allowed_host = allowed_host
        self._sleep = sleep
        self._clock = clock
        self._last_request: float | None = None
        self._robots: RobotFileParser | None = None

    def __enter__(self) -> "Fetcher":
        return self

    def __exit__(self, *_: object) -> None:
        self._client.close()

    def get(self, url: str) -> Response:
        self._check_host(url)
        robots = self._load_robots(url)
        for _ in range(MAX_REDIRECTS + 1):
            self._check_host(url)
            if not robots.can_fetch(self._user_agent, url):
                raise FetchError(f"disallowed by robots.txt: {url}")
            status, headers, content = self._request(url)
            if status in (301, 302, 303, 307, 308) and "location" in headers:
                url = urljoin(url, headers["location"])
                continue
            if status != 200:
                raise FetchError(f"HTTP {status} for {url}")
            return Response(url, content, headers.get("content-type", ""))
        raise FetchError(f"too many redirects: {url}")

    def _check_host(self, url: str) -> None:
        parts = urlsplit(url)
        if parts.scheme not in ("http", "https") or parts.hostname != self._allowed_host:
            raise FetchError(f"outside {self._allowed_host}: {url}")

    def _load_robots(self, url: str) -> RobotFileParser:
        if self._robots is None:
            status, _, content = self._request(urljoin(url, "/robots.txt"))
            robots = RobotFileParser()
            if status == 200:
                robots.parse(content.decode("utf-8", errors="replace").splitlines())
            elif status in (404, 410):
                robots.parse([])
            else:
                raise FetchError(f"could not read robots.txt (HTTP {status})")
            self._delay = max(self._delay, float(robots.crawl_delay(self._user_agent) or 0))
            log.info("waiting %.0f s between requests", self._delay)
            self._robots = robots
        return self._robots

    def _request(self, url: str) -> tuple[int, httpx.Headers, bytes]:
        for attempt in range(1, MAX_ATTEMPTS + 1):
            self._wait()
            retry_after = 0.0
            try:
                with self._client.stream("GET", url) as response:
                    if response.status_code not in RETRY_STATUSES:
                        return response.status_code, response.headers, self._read(response)
                    problem = f"HTTP {response.status_code}"
                    header = response.headers.get("retry-after", "")
                    retry_after = min(float(header), 120.0) if header.isdigit() else 0.0
            except httpx.TransportError as exc:
                problem = f"{type(exc).__name__}: {exc}"
            finally:
                self._last_request = self._clock()
            if attempt < MAX_ATTEMPTS:
                log.warning("%s for %s, retrying", problem, url)
                self._sleep(max(retry_after, self._delay * attempt))
        raise FetchError(f"{problem} for {url} after {MAX_ATTEMPTS} attempts")

    def _read(self, response: httpx.Response) -> bytes:
        body = bytearray()
        for block in response.iter_bytes():
            body += block
            if len(body) > MAX_BYTES:
                raise FetchError(f"larger than {MAX_BYTES} bytes: {response.url}")
        return bytes(body)

    def _wait(self) -> None:
        if self._last_request is not None:
            remaining = self._last_request + self._delay - self._clock()
            if remaining > 0:
                self._sleep(remaining)
