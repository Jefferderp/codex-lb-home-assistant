"""Sensors for Codex LB."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorEntityDescription
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PERCENTAGE, EntityCategory, UnitOfTime
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import CodexLBCoordinator
from .models import AccountSnapshot

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class CodexLBSensorDescription(SensorEntityDescription):
    """Describe a Codex LB sensor."""

    value_fn: Callable[[Any], Any]


WINDOW_DESCRIPTIONS: tuple[CodexLBSensorDescription, ...] = tuple(
    description
    for window in ("primary", "secondary", "monthly")
    for description in (
        CodexLBSensorDescription(
            key=f"{window}_remaining",
            translation_key=f"{window}_remaining",
            native_unit_of_measurement=PERCENTAGE,
            suggested_display_precision=1,
            value_fn=lambda account, window=window: getattr(account, window).remaining_percent,
        ),
        CodexLBSensorDescription(
            key=f"{window}_reset_at",
            translation_key=f"{window}_reset_at",
            device_class=SensorDeviceClass.TIMESTAMP,
            entity_category=EntityCategory.DIAGNOSTIC,
            value_fn=lambda account, window=window: getattr(account, window).reset_at,
        ),
        CodexLBSensorDescription(
            key=f"{window}_reset_in",
            translation_key=f"{window}_reset_in",
            device_class=SensorDeviceClass.DURATION,
            native_unit_of_measurement=UnitOfTime.SECONDS,
            suggested_unit_of_measurement=UnitOfTime.HOURS,
            entity_category=EntityCategory.DIAGNOSTIC,
            value_fn=lambda account, window=window: getattr(account, window).seconds_until_reset,
        ),
    )
)

ACCOUNT_DESCRIPTIONS: tuple[CodexLBSensorDescription, ...] = (
    CodexLBSensorDescription(
        key="status",
        translation_key="status",
        device_class=SensorDeviceClass.ENUM,
        options=["active", "rate_limited", "paused", "reauth_required", "deactivated", "unknown"],
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda account: (
            account.status
            if account.status in {"active", "rate_limited", "paused", "reauth_required", "deactivated"}
            else "unknown"
        ),
    ),
    *WINDOW_DESCRIPTIONS,
    CodexLBSensorDescription(
        key="requests", translation_key="requests", value_fn=lambda account: account.request_count
    ),
    CodexLBSensorDescription(key="tokens", translation_key="tokens", value_fn=lambda account: account.total_tokens),
    CodexLBSensorDescription(
        key="cost",
        translation_key="cost",
        native_unit_of_measurement="USD",
        suggested_display_precision=2,
        value_fn=lambda account: account.total_cost_usd,
    ),
    CodexLBSensorDescription(
        key="reset_credits", translation_key="reset_credits", value_fn=lambda account: account.available_reset_credits
    ),
)

TOTAL_DESCRIPTIONS: tuple[CodexLBSensorDescription, ...] = (
    CodexLBSensorDescription(
        key="account_count", translation_key="account_count", value_fn=lambda total: total.account_count
    ),
    CodexLBSensorDescription(
        key="active_accounts", translation_key="active_accounts", value_fn=lambda total: total.active_account_count
    ),
    CodexLBSensorDescription(
        key="available_accounts",
        translation_key="available_accounts",
        value_fn=lambda total: total.available_account_count,
    ),
    *tuple(
        description
        for window in ("primary", "secondary", "monthly")
        for description in (
            CodexLBSensorDescription(
                key=f"{window}_remaining",
                translation_key=f"{window}_remaining",
                native_unit_of_measurement=PERCENTAGE,
                suggested_display_precision=1,
                value_fn=lambda total, window=window: getattr(total, f"{window}_remaining_percent"),
            ),
            CodexLBSensorDescription(
                key=f"{window}_next_reset_at",
                translation_key=f"{window}_next_reset_at",
                device_class=SensorDeviceClass.TIMESTAMP,
                entity_category=EntityCategory.DIAGNOSTIC,
                value_fn=lambda total, window=window: getattr(total, f"{window}_next_reset_at"),
            ),
            CodexLBSensorDescription(
                key=f"{window}_next_reset_in",
                translation_key=f"{window}_next_reset_in",
                device_class=SensorDeviceClass.DURATION,
                native_unit_of_measurement=UnitOfTime.SECONDS,
                suggested_unit_of_measurement=UnitOfTime.HOURS,
                entity_category=EntityCategory.DIAGNOSTIC,
                value_fn=lambda total, window=window: _seconds_until(getattr(total, f"{window}_next_reset_at")),
            ),
        )
    ),
    CodexLBSensorDescription(key="requests", translation_key="requests", value_fn=lambda total: total.request_count),
    CodexLBSensorDescription(key="tokens", translation_key="tokens", value_fn=lambda total: total.total_tokens),
    CodexLBSensorDescription(
        key="cost",
        translation_key="cost",
        native_unit_of_measurement="USD",
        suggested_display_precision=2,
        value_fn=lambda total: total.total_cost_usd,
    ),
    CodexLBSensorDescription(
        key="reset_credits", translation_key="reset_credits", value_fn=lambda total: total.available_reset_credits
    ),
)


def _seconds_until(value: datetime | None) -> int | None:
    return max(0, int((value - datetime.now(UTC)).total_seconds())) if value else None


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry[CodexLBCoordinator],
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Create total sensors and discover account sensors."""
    coordinator = entry.runtime_data
    known_accounts: set[str] = set()
    async_add_entities(CodexLBTotalSensor(coordinator, entry, description) for description in TOTAL_DESCRIPTIONS)

    @callback
    def add_account_entities() -> None:
        new_accounts = [account for account in coordinator.data.accounts if account.account_id not in known_accounts]
        if not new_accounts:
            return
        async_add_entities(
            CodexLBAccountSensor(coordinator, entry, account.account_id, account.name, description)
            for account in new_accounts
            for description in ACCOUNT_DESCRIPTIONS
        )
        known_accounts.update(account.account_id for account in new_accounts)

    add_account_entities()
    entry.async_on_unload(coordinator.async_add_listener(add_account_entities))


class CodexLBBaseSensor(CoordinatorEntity[CodexLBCoordinator], SensorEntity):
    """Base coordinator sensor."""

    _attr_has_entity_name = True

    def __init__(
        self, coordinator: CodexLBCoordinator, entry: ConfigEntry, description: CodexLBSensorDescription
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._entry = entry


class CodexLBTotalSensor(CodexLBBaseSensor):
    """Fleet-wide sensor."""

    def __init__(
        self, coordinator: CodexLBCoordinator, entry: ConfigEntry, description: CodexLBSensorDescription
    ) -> None:
        super().__init__(coordinator, entry, description)
        self._attr_unique_id = f"{entry.entry_id}_total_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name="Codex LB",
            manufacturer="Codex LB",
            entry_type=DeviceEntryType.SERVICE,
            configuration_url=coordinator.client.base_url,
        )

    @property
    def native_value(self) -> Any:
        return self.entity_description.value_fn(self.coordinator.data.totals)


class CodexLBAccountSensor(CodexLBBaseSensor):
    """Per-account sensor."""

    def __init__(
        self,
        coordinator: CodexLBCoordinator,
        entry: ConfigEntry,
        account_id: str,
        name: str,
        description: CodexLBSensorDescription,
    ) -> None:
        super().__init__(coordinator, entry, description)
        self._account_id = account_id
        self._attr_unique_id = f"{entry.entry_id}_{account_id}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"{entry.entry_id}_{account_id}")},
            name=f"Codex LB {name}",
            manufacturer="Codex LB",
            via_device=(DOMAIN, entry.entry_id),
            configuration_url=coordinator.client.base_url,
        )

    @property
    def available(self) -> bool:
        return super().available and self._account is not None

    @property
    def _account(self) -> AccountSnapshot | None:
        return next(
            (account for account in self.coordinator.data.accounts if account.account_id == self._account_id), None
        )

    @property
    def native_value(self) -> Any:
        account = self._account
        return None if account is None else self.entity_description.value_fn(account)
