from __future__ import annotations

import sys
from datetime import UTC, datetime
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

_MODEL_PATH = Path(__file__).parents[1] / "custom_components" / "codex_lb" / "models.py"
_SPEC = spec_from_file_location("codex_lb_models", _MODEL_PATH)
assert _SPEC and _SPEC.loader
_MODULE = module_from_spec(_SPEC)
sys.modules[_SPEC.name] = _MODULE
_SPEC.loader.exec_module(_MODULE)
build_snapshot = _MODULE.build_snapshot


def test_build_snapshot_preserves_accounts_and_calculates_mean_totals() -> None:
    payload = {
        "accounts": [
            {
                "accountId": "account-a",
                "displayName": "Alpha",
                "email": "private@example.invalid",
                "status": "active",
                "planType": "plus",
                "primary": {
                    "remainingPercent": 50,
                    "resetAt": "2026-08-28T20:00:00Z",
                    "windowMinutes": 300,
                },
                "secondary": {
                    "remainingPercent": 25,
                    "resetAt": "2026-09-01T20:00:00Z",
                    "windowMinutes": 10080,
                },
            },
            {
                "accountId": "account-b",
                "displayName": "Beta",
                "email": "other@example.invalid",
                "status": "rate_limited",
                "planType": "pro",
                "primary": {
                    "remainingPercent": 100,
                    "resetAt": "2026-08-28T21:00:00Z",
                    "windowMinutes": 300,
                },
                "secondary": {
                    "remainingPercent": None,
                    "resetAt": None,
                    "windowMinutes": 10080,
                },
            },
        ]
    }

    snapshot = build_snapshot(payload, now=datetime(2026, 8, 28, 19, 0, tzinfo=UTC))

    assert [account.account_id for account in snapshot.accounts] == ["account-a", "account-b"]
    assert snapshot.accounts[0].name == "Account account-"
    assert snapshot.accounts[0].primary.remaining_percent == 50.0
    assert snapshot.accounts[0].primary.seconds_until_reset == 3600
    assert snapshot.totals.account_count == 2
    assert snapshot.totals.active_account_count == 1
    assert snapshot.totals.available_account_count == 1
    assert snapshot.totals.primary_remaining_percent == 75.0
    assert snapshot.totals.secondary_remaining_percent == 25.0
    assert snapshot.totals.primary_next_reset_at.isoformat() == "2026-08-28T20:00:00+00:00"


def test_build_snapshot_accepts_dashboard_accounts_shape() -> None:
    payload = {
        "accounts": [
            {
                "accountId": "account-a",
                "alias": "Work",
                "displayName": "Work",
                "status": "active",
                "planType": "team",
                "usage": {
                    "primaryRemainingPercent": 80,
                    "secondaryRemainingPercent": 60,
                    "monthlyRemainingPercent": 40,
                },
                "resetAtPrimary": "2026-08-28T20:00:00+00:00",
                "resetAtSecondary": "2026-09-01T20:00:00+00:00",
                "resetAtMonthly": "2026-09-20T20:00:00+00:00",
                "windowMinutesPrimary": 300,
                "windowMinutesSecondary": 10080,
                "windowMinutesMonthly": 43200,
                "requestUsage": {"requestCount": 12, "totalTokens": 3456, "totalCostUsd": 1.25},
                "availableResetCredits": 2,
            }
        ]
    }

    snapshot = build_snapshot(payload, now=datetime(2026, 8, 28, 19, 0, tzinfo=UTC))
    account = snapshot.accounts[0]

    assert account.name == "Work"
    assert account.monthly.remaining_percent == 40.0
    assert account.request_count == 12
    assert account.total_tokens == 3456
    assert account.total_cost_usd == 1.25
    assert account.available_reset_credits == 2


def test_build_snapshot_uses_non_pii_fallback_name() -> None:
    payload = {
        "accounts": [
            {
                "accountId": "abcdef1234567890",
                "email": "person@example.invalid",
                "displayName": "A Real Person",
                "status": "active",
                "planType": "plus",
                "primary": {},
                "secondary": {},
            }
        ]
    }

    account = build_snapshot(payload).accounts[0]

    assert account.name == "Account abcdef12"
    assert "person" not in account.name


def test_build_snapshot_marks_exhausted_active_account_unavailable() -> None:
    payload = {
        "accounts": [
            {
                "accountId": "exhausted-account",
                "status": "active",
                "primary": {"remainingPercent": 0},
                "secondary": {"remainingPercent": 0},
            }
        ]
    }

    snapshot = build_snapshot(payload)

    assert snapshot.totals.active_account_count == 1
    assert snapshot.totals.available_account_count == 0


def test_build_snapshot_rejects_malformed_payload() -> None:
    try:
        build_snapshot({"accounts": "not-a-list"})
    except ValueError as exc:
        assert "accounts" in str(exc)
    else:
        raise AssertionError("Expected ValueError")
