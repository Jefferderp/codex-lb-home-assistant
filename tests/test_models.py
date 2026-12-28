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
    assert snapshot.totals.primary_remaining_percent == 93.48
    assert snapshot.totals.secondary_remaining_percent == 25.0
    assert snapshot.totals.primary_next_reset_at.isoformat() == "2026-08-28T20:00:00+00:00"


def test_fleet_weights_each_reported_window_by_plan_capacity() -> None:
    snapshot = build_snapshot(
        {
            "accounts": [
                {
                    "accountId": "small",
                    "planType": "plus",
                    "primary": {"remainingPercent": 100},
                    "secondary": {"remainingPercent": 83},
                },
                {
                    "accountId": "large",
                    "planType": " ProLite ",
                    "secondary": {"remainingPercent": 20},
                },
            ]
        }
    )

    assert snapshot.totals.secondary_remaining_percent == 30.5
    assert snapshot.totals.primary_remaining_percent == 100.0
    assert [a.secondary.remaining_percent for a in snapshot.accounts] == [83, 20]


def test_business_prolite_contributes_to_reported_windows_only() -> None:
    accounts = [
        {
            "accountId": "a",
            "planType": "team",
            "primary": {"remainingPercent": 100},
            "secondary": {"remainingPercent": 0},
        },
        {
            "accountId": "b",
            "planType": "team",
            "primary": {"remainingPercent": 15},
            "secondary": {"remainingPercent": 69},
        },
        {
            "accountId": "c",
            "planType": "self_serve_business_prolite",
            "secondary": {"remainingPercent": 90},
        },
    ]
    snapshot = build_snapshot({"accounts": accounts})
    assert snapshot.totals.secondary_remaining_percent == 74.14
    assert snapshot.totals.primary_remaining_percent == 57.5
    assert snapshot.accounts[2].plan_type == "self_serve_business_prolite"

    accounts[2].update(planType=" Self_Serve_Business_ProLite ", primary={"remainingPercent": 0})
    assert build_snapshot({"accounts": accounts}).totals.primary_remaining_percent == 16.43


def test_fleet_counts_exhausted_capacity_and_skips_unallocated_plans() -> None:
    snapshot = build_snapshot(
        {
            "accounts": [
                {"accountId": "a", "planType": "plus", "primary": {"remainingPercent": 100}},
                {
                    "accountId": "b",
                    "planType": "prolite",
                    "status": "quota_exceeded",
                    "primary": {"remainingPercent": 0},
                    "secondary": {"remainingPercent": 0},
                },
                {
                    "accountId": "c",
                    "planType": "unrecognized",
                    "primary": {"remainingPercent": 100},
                    "secondary": {"remainingPercent": 100},
                },
            ]
        }
    )

    assert snapshot.totals.primary_remaining_percent == 16.67
    assert snapshot.totals.secondary_remaining_percent == 0.0
    assert snapshot.accounts[2].secondary.remaining_percent == 100.0


def test_unknown_plan_warns_without_repeating_on_each_poll(caplog) -> None:
    account = {
        "accountId": "private-id",
        "planType": " Future_Plan ",
        "primary": {"remainingPercent": 50},
        "secondary": {"remainingPercent": 100},
    }
    free = {"accountId": "free", "planType": "free", "primary": {"remainingPercent": 100}}
    for _ in range(2):
        totals = build_snapshot({"accounts": [account, free]}).totals
        assert totals.primary_remaining_percent is None
        assert totals.secondary_remaining_percent is None

    warnings = [r.getMessage() for r in caplog.records if r.name == _MODULE.__name__ and r.levelname == "WARNING"]
    assert len(warnings) == 1
    assert "future_plan" in warnings[0]
    assert "private-id" not in warnings[0]


def test_invalid_plan_does_not_log_raw_payload(caplog) -> None:
    account = {"accountId": "a", "planType": "private@example.invalid\nextra", "secondary": {"remainingPercent": 1}}
    assert build_snapshot({"accounts": [account]}).totals.secondary_remaining_percent is None
    assert "private@example.invalid" not in caplog.text


def test_free_plan_only_contributes_to_secondary() -> None:
    snapshot = build_snapshot(
        {
            "accounts": [
                {
                    "accountId": "a",
                    "planType": "free",
                    "primary": {"remainingPercent": 100},
                    "secondary": {"remainingPercent": 100},
                },
                {"accountId": "b", "planType": "plus", "secondary": {"remainingPercent": 0}},
                {"accountId": "c", "primary": {"remainingPercent": 50}},
            ]
        }
    )

    assert snapshot.totals.primary_remaining_percent is None
    assert snapshot.totals.secondary_remaining_percent == 13.04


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
