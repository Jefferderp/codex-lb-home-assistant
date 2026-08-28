"""Config flow for Codex LB."""

from __future__ import annotations

from typing import Any
from urllib.parse import urlparse

import voluptuous as vol
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.const import CONF_URL
from homeassistant.helpers import selector
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import CodexLBAuthError, CodexLBClient, CodexLBConnectionError
from .const import CONF_API_KEY, CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL, DOMAIN, MIN_SCAN_INTERVAL


def _clean_url(value: str) -> str:
    return value.strip().rstrip("/")


def _valid_url(value: str) -> bool:
    parsed = urlparse(value)
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc) and not parsed.username and not parsed.password


class CodexLBConfigFlow(ConfigFlow, domain=DOMAIN):
    """Configure Codex LB through the UI."""

    VERSION = 1

    @staticmethod
    def async_get_options_flow(config_entry):
        return CodexLBOptionsFlow()

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            base_url = _clean_url(user_input[CONF_URL])
            api_key = user_input[CONF_API_KEY].strip()
            if not _valid_url(base_url):
                errors["base"] = "invalid_url"
            else:
                try:
                    await CodexLBClient(async_get_clientsession(self.hass), base_url, api_key).async_get_summary()
                except CodexLBAuthError:
                    errors["base"] = "invalid_auth"
                except CodexLBConnectionError:
                    errors["base"] = "cannot_connect"
                else:
                    await self.async_set_unique_id(base_url.lower())
                    self._abort_if_unique_id_configured(updates={CONF_URL: base_url, CONF_API_KEY: api_key})
                    return self.async_create_entry(
                        title="Codex LB",
                        data={CONF_URL: base_url, CONF_API_KEY: api_key},
                    )
        schema = vol.Schema(
            {
                vol.Required(CONF_URL): selector.TextSelector(
                    selector.TextSelectorConfig(type=selector.TextSelectorType.URL)
                ),
                vol.Required(CONF_API_KEY): selector.TextSelector(
                    selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD)
                ),
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)


class CodexLBOptionsFlow(OptionsFlow):
    """Configure polling options."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_SCAN_INTERVAL,
                        default=self.config_entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
                    ): vol.All(vol.Coerce(int), vol.Range(min=MIN_SCAN_INTERVAL, max=3600))
                }
            ),
        )
