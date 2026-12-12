"""Minimal HTTP layer. Callers take an `HttpFn`, so tests inject fakes and never touch a network."""

import urllib.error
import urllib.request
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from urllib.parse import urlparse

_LOCAL_HOSTS = {"localhost", "127.0.0.1"}


@dataclass(frozen=True)
class HttpResponse:
    status: int
    headers: Mapping[str, str]  # keys lower-cased
    body: str


# (method, url, headers, body) -> response
HttpFn = Callable[[str, str, Mapping[str, str], bytes | None], HttpResponse]


def check_url(url: str) -> None:
    """Allow https anywhere and http only for localhost; refuse everything else."""
    parts = urlparse(url)
    if parts.scheme == "https" and parts.hostname:
        return
    if parts.scheme == "http" and parts.hostname in _LOCAL_HOSTS:
        return
    raise ValueError(f"refusing to use {url!r}: need https, or http on localhost")


def _lower(pairs: Iterable[tuple[str, str]]) -> dict[str, str]:
    return {key.lower(): value for key, value in pairs}


def urllib_http(
    method: str,
    url: str,
    headers: Mapping[str, str],
    body: bytes | None,
    timeout: float = 30.0,
) -> HttpResponse:
    """The real transport. HTTP error statuses come back as responses, not exceptions."""
    check_url(url)
    request = urllib.request.Request(url, data=body, headers=dict(headers), method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            text = response.read().decode("utf-8")
            return HttpResponse(response.status, _lower(response.headers.items()), text)
    except urllib.error.HTTPError as err:
        return HttpResponse(err.code, _lower(err.headers.items()), err.read().decode("utf-8"))
