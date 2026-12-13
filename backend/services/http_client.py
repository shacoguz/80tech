"""Shared async HTTPX client and upstream error types."""

from __future__ import annotations

from typing import Any

import httpx
from fastapi import Request

USER_AGENT = "EcoTwinAI-Backend/0.1"


class UpstreamError(Exception):
    """An external data source failed or returned unusable data."""

    def __init__(
        self,
        source: str,
        message: str,
        *,
        status_code: int = 502,
        details: Any = None,
        code: str | None = None,
        upstream_status: int | None = None,
    ):
        super().__init__(message)
        self.source = source
        self.message = message
        self.status_code = status_code
        self.details = details
        self.upstream_status = upstream_status
        if code is None:
            code = "upstream_timeout" if status_code == 504 else "upstream_error"
        self.code = code


def create_http_client(timeout_s: float) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        timeout=httpx.Timeout(timeout_s, connect=min(5.0, timeout_s)),
        headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
        transport=httpx.AsyncHTTPTransport(retries=1),  # retries connection errors only
        follow_redirects=True,
    )


async def get_http_client(request: Request) -> httpx.AsyncClient:
    """FastAPI dependency: the app-wide client created in the lifespan handler."""
    return request.app.state.http_client


async def get_json(
    client: httpx.AsyncClient,
    source: str,
    url: str,
    params: dict[str, Any],
    headers: dict[str, str] | None = None,
    timeout_s: float | None = None,
) -> dict[str, Any]:
    """GET a JSON document, translating transport/HTTP problems into UpstreamError."""
    try:
        extra = {"timeout": timeout_s} if timeout_s else {}
        response = await client.get(url, params=params, headers=headers, **extra)
    except httpx.TimeoutException as exc:
        raise UpstreamError(source, f"{source} request timed out", status_code=504) from exc
    except httpx.HTTPError as exc:
        raise UpstreamError(source, f"{source} is unreachable: {type(exc).__name__}") from exc

    try:
        payload = response.json()
    except ValueError:
        payload = None

    if response.status_code == 429:
        raise UpstreamError(
            source,
            f"{source} rate limit exceeded",
            status_code=503,
            code="upstream_rate_limited",
            details={"retry_after_s": response.headers.get("retry-after")
                     or response.headers.get("x-ratelimit-reset")},
        )
    if response.status_code in (401, 403):
        raise UpstreamError(
            source,
            f"{source} rejected the credentials (HTTP {response.status_code})",
            code="upstream_unauthorized",
        )
    if response.status_code >= 400:
        reason = (payload.get("reason") or payload.get("message")) if isinstance(payload, dict) else None
        raise UpstreamError(
            source,
            f"{source} returned HTTP {response.status_code}",
            details=reason or response.text[:300],
            upstream_status=response.status_code,
        )
    if not isinstance(payload, dict):
        raise UpstreamError(source, f"{source} returned a non-JSON response")
    return payload
