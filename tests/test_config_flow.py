from __future__ import annotations

from dataclasses import dataclass
from unittest.mock import AsyncMock, Mock

import pytest
from homeassistant.const import CONF_URL

from custom_components.codex_lb.config_flow import CodexLBConfigFlow
from custom_components.codex_lb.const import CONF_API_KEY


@dataclass
class FakeEntry:
    data: dict[str, str]


@pytest.mark.asyncio
async def test_reauth_rejects_blank_key_without_contacting_server() -> None:
    flow = Mock()
    flow._get_reauth_entry.return_value = FakeEntry(
        {CONF_URL: "https://codex-lb.example.invalid", CONF_API_KEY: "old-key"}
    )
    flow._validate = AsyncMock()
    flow.async_show_form.side_effect = lambda **kwargs: kwargs

    result = await CodexLBConfigFlow.async_step_reauth_confirm(flow, {CONF_API_KEY: "   "})

    assert result["errors"] == {"base": "invalid_auth"}
    flow._validate.assert_not_awaited()


@pytest.mark.asyncio
async def test_reauth_validates_updates_and_reloads_existing_entry() -> None:
    entry = FakeEntry({CONF_URL: "https://codex-lb.example.invalid", CONF_API_KEY: "old-key"})
    flow = Mock()
    flow._get_reauth_entry.return_value = entry
    flow._validate = AsyncMock(return_value=None)
    flow.async_update_reload_and_abort.return_value = {"type": "abort", "reason": "reauth_successful"}

    result = await CodexLBConfigFlow.async_step_reauth_confirm(flow, {CONF_API_KEY: " new-key "})

    flow._validate.assert_awaited_once_with(entry.data[CONF_URL], "new-key")
    flow.async_update_reload_and_abort.assert_called_once_with(
        entry, data_updates={CONF_API_KEY: "new-key"}
    )
    assert result == {"type": "abort", "reason": "reauth_successful"}