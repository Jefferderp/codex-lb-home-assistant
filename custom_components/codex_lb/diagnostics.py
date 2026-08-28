"""Diagnostics for Codex LB."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import CONF_API_KEY
from .coordinator import CodexLBCoordinator

TO_REDACT = {CONF_API_KEY, "url", "email", "account_id"}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: ConfigEntry[CodexLBCoordinator]
) -> dict[str, Any]:
    """Return safe diagnostics without credentials or account identifiers."""
    coordinator = entry.runtime_data
    return {
        "config_entry": async_redact_data(dict(entry.data), TO_REDACT),
        "options": dict(entry.options),
        "last_update_success": coordinator.last_update_success,
        "account_count": coordinator.data.totals.account_count,
    }
