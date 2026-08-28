from __future__ import annotations

import pytest

from custom_components.codex_lb.api import CodexLBAuthError, CodexLBClient


class FakeResponse:
    def __init__(self, status: int, payload: object) -> None:
        self.status = status
        self._payload = payload

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, traceback):
        return False

    async def json(self):
        return self._payload


class FakeSession:
    def __init__(self, response: FakeResponse) -> None:
        self.response = response
        self.url = None
        self.headers = None
        self.timeout = None

    def get(self, url, *, headers, timeout):
        self.url = url
        self.headers = headers
        self.timeout = timeout
        return self.response


@pytest.mark.asyncio
async def test_client_sends_bearer_key_and_reads_fleet_summary() -> None:
    session = FakeSession(FakeResponse(200, {"accounts": []}))
    client = CodexLBClient(session, "http://codex-lb.example:2455/", "test-key")

    assert await client.async_get_summary() == {"accounts": []}
    assert session.url == "http://codex-lb.example:2455/api/fleet/summary"
    assert session.headers == {"Authorization": "Bearer test-key"}
    assert session.timeout.total == 15


@pytest.mark.asyncio
async def test_client_maps_unauthorized_to_auth_error() -> None:
    session = FakeSession(FakeResponse(401, {}))

    with pytest.raises(CodexLBAuthError):
        await CodexLBClient(session, "http://codex-lb.example:2455", "bad-key").async_get_summary()
