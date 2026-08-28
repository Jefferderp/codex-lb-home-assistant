"""Normalize Codex LB fleet and dashboard account payloads."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from statistics import fmean
from typing import Any


@dataclass(frozen=True, slots=True)
class WindowSnapshot:
    remaining_percent: float | None
    reset_at: datetime | None
    window_minutes: int | None
    seconds_until_reset: int | None


@dataclass(frozen=True, slots=True)
class AccountSnapshot:
    account_id: str
    name: str
    status: str
    plan_type: str
    primary: WindowSnapshot
    secondary: WindowSnapshot
    monthly: WindowSnapshot
    request_count: int
    total_tokens: int
    total_cost_usd: float
    available_reset_credits: int


@dataclass(frozen=True, slots=True)
class TotalsSnapshot:
    account_count: int
    active_account_count: int
    available_account_count: int
    primary_remaining_percent: float | None
    secondary_remaining_percent: float | None
    monthly_remaining_percent: float | None
    primary_next_reset_at: datetime | None
    secondary_next_reset_at: datetime | None
    monthly_next_reset_at: datetime | None
    request_count: int
    total_tokens: int
    total_cost_usd: float
    available_reset_credits: int


@dataclass(frozen=True, slots=True)
class CodexLBSnapshot:
    accounts: tuple[AccountSnapshot, ...]
    totals: TotalsSnapshot


def _datetime(value: Any) -> datetime | None:
    if not value:
        return None
    if isinstance(value, datetime):
        result = value
    elif isinstance(value, (int, float)):
        result = datetime.fromtimestamp(value, tz=UTC)
    else:
        text = str(value).strip().replace("Z", "+00:00")
        try:
            result = datetime.fromisoformat(text)
        except ValueError:
            return None
    return result.replace(tzinfo=UTC) if result.tzinfo is None else result.astimezone(UTC)


def _number(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return max(0.0, min(100.0, float(value)))
    except (TypeError, ValueError):
        return None


def _window(account: dict[str, Any], name: str, now: datetime) -> WindowSnapshot:
    fleet = account.get(name) if isinstance(account.get(name), dict) else {}
    usage = account.get("usage") if isinstance(account.get("usage"), dict) else {}
    title = name.title()
    remaining = fleet.get("remainingPercent", usage.get(f"{name}RemainingPercent"))
    reset_at = _datetime(fleet.get("resetAt", account.get(f"resetAt{title}")))
    minutes = fleet.get("windowMinutes", account.get(f"windowMinutes{title}"))
    try:
        window_minutes = int(minutes) if minutes is not None else None
    except (TypeError, ValueError):
        window_minutes = None
    seconds = max(0, int((reset_at - now).total_seconds())) if reset_at else None
    return WindowSnapshot(_number(remaining), reset_at, window_minutes, seconds)


def _mean(values: list[float]) -> float | None:
    return round(fmean(values), 2) if values else None


def _account_is_available(account: AccountSnapshot) -> bool:
    """Return whether an active account has capacity in a reported window."""
    if account.status != "active":
        return False
    reported = [
        window.remaining_percent
        for window in (account.primary, account.secondary, account.monthly)
        if window.remaining_percent is not None
    ]
    return not reported or any(remaining > 0 for remaining in reported)


def _next_reset(accounts: list[AccountSnapshot], window: str, now: datetime) -> datetime | None:
    resets = [getattr(account, window).reset_at for account in accounts]
    future = [reset for reset in resets if reset is not None and reset >= now]
    return min(future) if future else None


def build_snapshot(payload: dict[str, Any], *, now: datetime | None = None) -> CodexLBSnapshot:
    """Build a stable sensor snapshot from Codex LB API JSON."""
    raw_accounts = payload.get("accounts")
    if not isinstance(raw_accounts, list):
        raise ValueError("Codex LB response must contain an accounts list")
    now = (now or datetime.now(UTC)).astimezone(UTC)
    accounts: list[AccountSnapshot] = []
    for raw in raw_accounts:
        if not isinstance(raw, dict) or not raw.get("accountId"):
            continue
        account_id = str(raw["accountId"])
        alias = str(raw.get("alias") or "").strip()
        # displayName may be an email address or real name. Only an operator-set
        # alias is considered safe to copy into Home Assistant's registry.
        name = alias or f"Account {account_id[:8]}"
        request_usage = raw.get("requestUsage") if isinstance(raw.get("requestUsage"), dict) else {}
        accounts.append(
            AccountSnapshot(
                account_id=account_id,
                name=name,
                status=str(raw.get("status") or "unknown"),
                plan_type=str(raw.get("planType") or "unknown"),
                primary=_window(raw, "primary", now),
                secondary=_window(raw, "secondary", now),
                monthly=_window(raw, "monthly", now),
                request_count=int(request_usage.get("requestCount") or 0),
                total_tokens=int(request_usage.get("totalTokens") or 0),
                total_cost_usd=float(request_usage.get("totalCostUsd") or 0),
                available_reset_credits=int(raw.get("availableResetCredits") or 0),
            )
        )
    return CodexLBSnapshot(
        accounts=tuple(accounts),
        totals=TotalsSnapshot(
            account_count=len(accounts),
            active_account_count=sum(account.status == "active" for account in accounts),
            available_account_count=sum(_account_is_available(account) for account in accounts),
            primary_remaining_percent=_mean(
                [a.primary.remaining_percent for a in accounts if a.primary.remaining_percent is not None]
            ),
            secondary_remaining_percent=_mean(
                [a.secondary.remaining_percent for a in accounts if a.secondary.remaining_percent is not None]
            ),
            monthly_remaining_percent=_mean(
                [a.monthly.remaining_percent for a in accounts if a.monthly.remaining_percent is not None]
            ),
            primary_next_reset_at=_next_reset(accounts, "primary", now),
            secondary_next_reset_at=_next_reset(accounts, "secondary", now),
            monthly_next_reset_at=_next_reset(accounts, "monthly", now),
            request_count=sum(a.request_count for a in accounts),
            total_tokens=sum(a.total_tokens for a in accounts),
            total_cost_usd=round(sum(a.total_cost_usd for a in accounts), 6),
            available_reset_credits=sum(a.available_reset_credits for a in accounts),
        ),
    )
