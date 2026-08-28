"""Codex LB integration."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_URL, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import CodexLBClient
from .const import CONF_API_KEY
from .coordinator import CodexLBCoordinator

PLATFORMS = [Platform.SENSOR]
type CodexLBConfigEntry = ConfigEntry[CodexLBCoordinator]


async def async_setup_entry(hass: HomeAssistant, entry: CodexLBConfigEntry) -> bool:
    client = CodexLBClient(
        async_get_clientsession(hass),
        entry.data[CONF_URL],
        entry.data[CONF_API_KEY],
    )
    coordinator = CodexLBCoordinator(hass, entry, client)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_reload_entry))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: CodexLBConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def _async_reload_entry(hass: HomeAssistant, entry: CodexLBConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)
