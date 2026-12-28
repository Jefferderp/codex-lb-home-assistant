"""Normalize Codex LB fleet-summary payloads."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import lru_cache
from typing import Any, Literal

_LOGGER = logging.getLogger(__name__)

# Fleet identifiers without a separate allocation use the indicated plan's capacity.
_CAPACITY_ALIASES = {"self_serve_business_prolite": "prolite"}

# Mirror Codex LB's PLAN_CAPACITY_CREDITS_* in app/core/usage/__init__.py.
# The fleet summary reports percentages and plan types, not credit allocations.
_CAPACITY_CREDITS = {
    "primary": {
        "free": 0,
        "plus": 225,
        "business": 225,
        "team": 225,
        "edu": 225,
        "pro": 1500,
        "prolite": 1125,
        "promax": 1500,
        "enterprise": 1500,
    },
    "secondary": {
        "free": 1134,
        "plus": 7560,
        "business": 7560,
        "team": 7560,
        "edu": 7560,
        "pro": 50400,
        "prolite": 37800,
        "promax": 50400,
        "enterprise": 50400,
    },
}


@dataclass(frozen=True, slots=True)
class WindowSnapshot:
    """One Codex LB quota window."""

    remaining_percent: float | None
    reset_at: datetime | None
    window_minutes: int | None


@dataclass(frozen=True, slots=True)
class AccountSnapshot:
    """Privacy-safe per-account fleet data."""

    account_id: str
    name: str
    status: str
    plan_type: str
    primary: WindowSnapshot
    secondary: WindowSnapshot


@dataclass(frozen=True, slots=True)
class TotalsSnapshot:
    """Aggregate fleet data derived from the account list."""

    account_count: int
    active_account_count: int
    available_account_count: int
    primary_remaining_percent: float | None
    secondary_remaining_percent: float | None
    primary_next_reset_at: datetime | None
    secondary_next_reset_at: datetime | None


@dataclass(frozen=True, slots=True)
class CodexLBSnapshot:
    """Normalized Codex LB fleet snapshot."""

    accounts: tuple[AccountSnapshot, ...]
    totals: TotalsSnapshot


def _datetime(value: Any) -> datetime | None:
    if not value:
        return None
    try:
        if isinstance(value, datetime):
            result = value
        elif isinstance(value, (int, float)) and not isinstance(value, bool):
            result = datetime.fromtimestamp(value, tz=UTC)
        else:
            result = datetime.fromisoformat(str(value).strip().replace("Z", "+00:00"))
    except (OverflowError, OSError, TypeError, ValueError):
        return None
    return result.replace(tzinfo=UTC) if result.tzinfo is None else result.astimezone(UTC)


def _percent(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    if number != number or number in (float("inf"), float("-inf")):
        return None
    return max(0.0, min(100.0, number))


def _integer(value: Any, *, maximum: int = 2**63 - 1) -> int | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, float):
        if not value.is_integer():
            return None
        result = int(value)
    else:
        try:
            result = int(value)
        except (TypeError, ValueError, OverflowError):
            return None
    return result if 0 <= result <= maximum else None


def _window(account: dict[str, Any], name: str) -> WindowSnapshot:
    raw = account.get(name) if isinstance(account.get(name), dict) else {}
    reset_at = _datetime(raw.get("resetAt"))
    return WindowSnapshot(
        remaining_percent=_percent(raw.get("remainingPercent")),
        reset_at=reset_at,
        window_minutes=_integer(raw.get("windowMinutes")),
    )


@lru_cache(maxsize=64)
def _warn_unknown_plan(plan: str) -> None:
    """Avoid repeating the warning for both windows and every refresh."""
    _LOGGER.warning("Unknown Codex LB plan %r; excluding it from fleet quota percentages", plan)


def _weighted_remaining(accounts: list[AccountSnapshot], window: Literal["primary", "secondary"]) -> float | None:
    """Weight reported percentages by the plan's capacity for this window."""
    capacities = _CAPACITY_CREDITS[window]
    weighted_sum = 0.0
    total_capacity = 0
    for account in accounts:
        remaining = getattr(account, window).remaining_percent
        if remaining is None:
            continue
        plan = account.plan_type.strip().lower()
        capacity = capacities.get(_CAPACITY_ALIASES.get(plan, plan))
        if capacity is None:
            # Never log arbitrary payload text as a plan identifier.
            _warn_unknown_plan(plan if re.fullmatch(r"[a-z0-9_-]{1,64}", plan) else "unknown")
            continue
        weighted_sum += remaining * capacity
        total_capacity += capacity
    return round(weighted_sum / total_capacity, 2) if total_capacity else None


def _account_is_available(account: AccountSnapshot) -> bool:
    """Derive availability from active status and reported quota windows."""
    if account.status != "active":
        return False
    reported = [
        window.remaining_percent
        for window in (account.primary, account.secondary)
        if window.remaining_percent is not None
    ]
    return not reported or any(remaining > 0 for remaining in reported)


def _next_reset(accounts: list[AccountSnapshot], window: str, now: datetime) -> datetime | None:
    resets = [getattr(account, window).reset_at for account in accounts]
    future = [reset for reset in resets if reset is not None and reset >= now]
    return min(future) if future else None


def build_snapshot(payload: dict[str, Any], *, now: datetime | None = None) -> CodexLBSnapshot:
    """Build a stable sensor snapshot from GET /api/fleet/summary JSON."""
    raw_accounts = payload.get("accounts")
    if not isinstance(raw_accounts, list):
        raise ValueError("Codex LB response must contain an accounts list")

    now = (now or datetime.now(UTC)).astimezone(UTC)
    accounts: list[AccountSnapshot] = []
    seen_ids: set[str] = set()
    for raw in raw_accounts:
        if not isinstance(raw, dict) or not raw.get("accountId"):
            raise ValueError("Codex LB returned an invalid account entry")
        account_id = str(raw["accountId"])
        if account_id in seen_ids:
            raise ValueError("Codex LB returned a duplicate account ID")
        seen_ids.add(account_id)

        # displayName and email can contain PII. Fleet summary has no explicit
        # operator alias, so registry names use only a short account ID.
        accounts.append(
            AccountSnapshot(
                account_id=account_id,
                name=f"Account {account_id[:8]}",
                status=str(raw.get("status") or "unknown"),
                plan_type=str(raw.get("planType") or "unknown"),
                primary=_window(raw, "primary"),
                secondary=_window(raw, "secondary"),
            )
        )

    return CodexLBSnapshot(
        accounts=tuple(accounts),
        totals=TotalsSnapshot(
            account_count=len(accounts),
            active_account_count=sum(account.status == "active" for account in accounts),
            available_account_count=sum(_account_is_available(account) for account in accounts),
            primary_remaining_percent=_weighted_remaining(accounts, "primary"),
            secondary_remaining_percent=_weighted_remaining(accounts, "secondary"),
            primary_next_reset_at=_next_reset(accounts, "primary", now),
            secondary_next_reset_at=_next_reset(accounts, "secondary", now),
        ),
    )
