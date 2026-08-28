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


def test_build_snapshot_parses_exact_fleet_contract_and_totals() -> None:
    payload = {
        "accounts": [
            {
                "accountId": "account-a",
                "displayName": "A Real Person",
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
                "lastRefreshAt": "2026-08-28T19:00:00Z",
                "usageRefreshedAt": "2026-08-28T19:00:00Z",
            },
            {
                "accountId": "account-b",
                "displayName": "Another Person",
                "email": "other@example.invalid",
                "status": "quota_exceeded",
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
    assert not hasattr(snapshot.accounts[0].primary, "seconds_until_reset")
    assert snapshot.accounts[1].status == "quota_exceeded"
    assert snapshot.totals.account_count == 2
    assert snapshot.totals.active_account_count == 1
    assert snapshot.totals.available_account_count == 1
    assert snapshot.totals.primary_remaining_percent == 75.0
    assert snapshot.totals.secondary_remaining_percent == 25.0
    assert snapshot.totals.primary_next_reset_at.isoformat() == "2026-08-28T20:00:00+00:00"


def test_build_snapshot_marks_exhausted_active_account_unavailable() -> None:
    payload = {
        "accounts": [
            {
                "accountId": "exhausted-account",
                "status": "active",
                "planType": "plus",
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


def test_build_snapshot_rejects_invalid_or_duplicate_accounts() -> None:
    for payload in (
        {"accounts": ["not-an-account"]},
        {"accounts": [{"accountId": "same"}, {"accountId": "same"}]},
    ):
        try:
            build_snapshot(payload)
        except ValueError:
            pass
        else:
            raise AssertionError("Expected ValueError")


def test_build_snapshot_coerces_bad_window_values_to_unknown() -> None:
    payload = {
        "accounts": [
            {
                "accountId": "odd-account",
                "status": "active",
                "planType": "plus",
                "primary": {
                    "remainingPercent": "not-a-number",
                    "resetAt": 10**100,
                    "windowMinutes": "invalid",
                },
                "secondary": {"remainingPercent": True},
            }
        ]
    }

    account = build_snapshot(payload).accounts[0]

    assert account.primary.remaining_percent is None
    assert account.primary.reset_at is None
    assert account.primary.window_minutes is None
    assert account.secondary.remaining_percent is None


def test_build_snapshot_rejects_fractional_or_oversized_window_minutes() -> None:
    payload = {
        "accounts": [
            {
                "accountId": "odd-account",
                "primary": {"windowMinutes": 1.9},
                "secondary": {"windowMinutes": 10**100},
            }
        ]
    }

    account = build_snapshot(payload).accounts[0]

    assert account.primary.window_minutes is None
    assert account.secondary.window_minutes is None
