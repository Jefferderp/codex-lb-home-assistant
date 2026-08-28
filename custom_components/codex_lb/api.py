"""Async client for the Codex LB fleet API."""

from __future__ import annotations

from typing import Any
from urllib.parse import urljoin

from aiohttp import ClientError, ClientSession, ClientTimeout

from .const import API_PATH


class CodexLBError(Exception):
    """Base Codex LB client error."""


class CodexLBAuthError(CodexLBError):
    """The API key was rejected."""


class CodexLBConnectionError(CodexLBError):
    """Codex LB could not be reached."""


class CodexLBClient:
    """Small client for the read-only Codex LB fleet summary endpoint."""

    def __init__(self, session: ClientSession, base_url: str, api_key: str) -> None:
        self._session = session
        self.base_url = base_url.rstrip("/")
        self._api_key = api_key

    async def async_get_summary(self) -> dict[str, Any]:
        url = urljoin(f"{self.base_url}/", API_PATH.lstrip("/"))
        try:
            async with self._session.get(
                url,
                headers={"Authorization": f"Bearer {self._api_key}"},
                timeout=ClientTimeout(total=15),
            ) as response:
                if response.status in (401, 403):
                    raise CodexLBAuthError("Codex LB rejected the API key")
                if response.status >= 400:
                    raise CodexLBConnectionError(f"Codex LB returned HTTP {response.status}")
                payload = await response.json()
        except CodexLBError:
            raise
        except (ClientError, TimeoutError, ValueError) as exc:
            raise CodexLBConnectionError(f"Unable to read Codex LB: {exc}") from exc
        if not isinstance(payload, dict) or not isinstance(payload.get("accounts"), list):
            raise CodexLBConnectionError("Codex LB returned an unexpected response")
        return payload
