"""Data coordinator for Codex LB."""

from __future__ import annotations

from datetime import timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import CodexLBAuthError, CodexLBClient, CodexLBError
from .const import CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL, DOMAIN
from .models import CodexLBSnapshot, build_snapshot


class CodexLBCoordinator(DataUpdateCoordinator[CodexLBSnapshot]):
    """Poll Codex LB and expose one normalized snapshot."""

    config_entry: ConfigEntry

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, client: CodexLBClient) -> None:
        interval = entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
        super().__init__(
            hass,
            logger=__import__("logging").getLogger(__name__),
            name=DOMAIN,
            update_interval=timedelta(seconds=interval),
            config_entry=entry,
        )
        self.client = client

    async def _async_update_data(self) -> CodexLBSnapshot:
        try:
            return build_snapshot(await self.client.async_get_summary())
        except CodexLBAuthError as exc:
            raise ConfigEntryAuthFailed("Codex LB rejected the API key") from exc
        except (CodexLBError, ValueError) as exc:
            raise UpdateFailed(str(exc)) from exc
