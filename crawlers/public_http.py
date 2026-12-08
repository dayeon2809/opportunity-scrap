import ipaddress
import socket
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import urljoin, urlsplit

import requests
from protego import Protego

from core.config import CRAWLER_USER_AGENT
from crawlers.common import session

MAX_BYTES = 5_000_000
USER_AGENT = CRAWLER_USER_AGENT.split("/", 1)[0]


class CrawlError(RuntimeError):
    pass


def public_url(value, base=""):
    if not value or value.startswith("#"):
        return None
    try:
        url = urljoin(base, value or "").split("#", 1)[0]
        parsed = urlsplit(url)
        if (parsed.scheme in {"http", "https"} and parsed.hostname
                and "." in parsed.hostname and not parsed.username and not parsed.password
                and not parsed.port and not any(c.isspace() for c in url)
                and not parsed.hostname.endswith((".local", ".localhost"))):
            return url
    except ValueError:
        pass
    return None


def site(url):
    return urlsplit(url).hostname.removeprefix("www.")


@dataclass
class Document:
    url: str
    content: bytes
    content_type: str


class PublicHTTP:
    def __init__(self, delay, client=None, blocked_sites=()):
        self.delay = delay
        self.client = client or session()
        self.client.trust_env = False
        self.last_request = {}
        self.policies = {}
        self.checked_hosts = set()
        self.documents = {}
        self.cooldowns = {}
        self.blocked_sites = frozenset(blocked_sites)

    def close(self):
        self.client.close()

    def _guard(self, url):
        if not public_url(url):
            raise CrawlError("unsupported URL")
        parsed = urlsplit(url)
        if site(url) in self.blocked_sites:
            raise CrawlError(f"source terms restrict collection from {parsed.hostname}")
        if parsed.hostname not in self.checked_hosts:
            try:
                addresses = socket.getaddrinfo(parsed.hostname, None, type=socket.SOCK_STREAM)
            except OSError as error:
                raise CrawlError(f"DNS lookup failed for {parsed.hostname}") from error
            if not addresses or any(not ipaddress.ip_address(item[4][0]).is_global for item in addresses):
                raise CrawlError("non-public address")
            self.checked_hosts.add(parsed.hostname)
        return parsed

    @staticmethod
    def _retry_after(value):
        try:
            return max(0, int(value)) if value.isdigit() else max(
                0, (parsedate_to_datetime(value) - datetime.now(timezone.utc)).total_seconds()
            )
        except (ValueError, TypeError, OverflowError):
            return 0

    def _request(self, url, delay):
        host = site(url)
        for attempt in range(2):
            now = time.monotonic()
            if self.cooldowns.get(host, 0) > now:
                raise CrawlError(f"rate limited by {host}")
            time.sleep(max(0, self.last_request.get(host, 0) + delay - now))
            self.last_request[host] = time.monotonic()
            try:
                response = self.client.get(url, timeout=(6, 12), allow_redirects=False, stream=True)
            except (requests.ConnectionError, requests.Timeout) as error:
                if attempt:
                    raise CrawlError(f"{type(error).__name__} for {host}") from error
                continue
            if response.status_code not in {429, 500, 502, 503, 504}:
                return response
            retry_after = self._retry_after(response.headers.get("Retry-After", ""))
            if attempt or retry_after > 15:
                if response.status_code == 429 or retry_after:
                    self.cooldowns[host] = time.monotonic() + max(30, retry_after)
                return response
            response.close()
            time.sleep(max(1, retry_after))
        raise AssertionError("unreachable")

    def _read(self, url, robots=False):
        for _ in range(6):
            parsed = self._guard(url)
            origin = f"{parsed.scheme}://{parsed.netloc}"
            policy = None if robots else self._policy(origin)
            if policy and not policy.can_fetch(url, USER_AGENT):
                raise CrawlError(f"robots.txt disallows {parsed.hostname}{parsed.path}")
            wait = policy.crawl_delay(USER_AGENT) if policy else None
            rate = policy.request_rate(USER_AGENT) if policy else None
            delay = max(self.delay, wait or 0, rate.seconds / rate.requests if rate and rate.requests else 0)
            if delay > 60:
                raise CrawlError(f"robots.txt requests a long crawl interval for {parsed.hostname}")
            with self._request(url, delay) as response:
                if response.is_redirect:
                    url = public_url(response.headers.get("Location"), url)
                    if not url:
                        raise CrawlError("unsupported redirect")
                    continue
                status = response.status_code
                if robots and status in {404, 410}:
                    return Document(url, b"", "")
                if status < 200 or status >= 300:
                    raise CrawlError(f"HTTP {status} from {parsed.hostname}{parsed.path}")
                content_type = response.headers.get("Content-Type", "")
                if not robots and not any(kind in content_type.lower() for kind in (
                    "text/", "xml", "pdf", "json", "octet-stream",
                )):
                    raise CrawlError(f"unsupported content type from {parsed.hostname}")
                content = bytearray()
                for chunk in response.iter_content(chunk_size=32_768):
                    content.extend(chunk)
                    if len(content) > (512_000 if robots else MAX_BYTES):
                        raise CrawlError(f"response too large from {parsed.hostname}")
                return Document(url, bytes(content), content_type)
        raise CrawlError("too many redirects")

    def _policy(self, origin):
        if origin not in self.policies:
            document = self._read(f"{origin}/robots.txt", robots=True)
            prefix = document.content[:500].lower()
            if b"<html" in prefix or b"<!doctype html" in prefix:
                raise CrawlError(f"unreadable robots.txt for {origin}")
            self.policies[origin] = Protego.parse(document.content.decode("utf-8-sig", errors="replace"))
        return self.policies[origin]

    def get(self, url):
        if url not in self.documents:
            self.documents[url] = self._read(url)
        return self.documents[url]
