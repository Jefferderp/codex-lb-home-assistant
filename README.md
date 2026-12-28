# Codex LB for Home Assistant

A local-polling Home Assistant custom integration for [Codex LB](https://github.com/Soju06/codex-lb). It creates fleet-wide and per-account sensors for quota remaining, reset times, and account status.

## Requirements

- Home Assistant 2025.7 or newer
- Codex LB 1.24 or newer
- A Codex LB **proxy API key** allowed to read `GET /api/fleet/summary`
- Network access from Home Assistant to Codex LB

No Codex LB credentials are bundled in this repository. The API key is entered during Home Assistant setup and stored in Home Assistant's config entry storage.

## Install with HACS

[![Open your Home Assistant instance and add the Codex LB repository to HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=Jefferderp&repository=codex-lb-home-assistant&category=integration)

After adding the repository:

1. Install **Codex LB** in HACS, then restart Home Assistant.
2. Open **Settings → Devices & services → Add integration → Codex LB**.
3. Enter the URL reachable **from Home Assistant** (for example `http://codex-lb.local:2455`) and a Codex LB API key.

If the button does not work, add `https://github.com/Jefferderp/codex-lb-home-assistant` as an **Integration** under HACS **Custom repositories**.

The setup flow verifies the connection before saving. The default polling interval is 60 seconds and can be changed from the integration's **Configure** button (minimum 15 seconds).

## Manual installation

Copy `custom_components/codex_lb` into Home Assistant's `/config/custom_components/` directory, restart Home Assistant, then add the integration from the UI.

## Sensors

The integration performs one API request per polling interval and fans the result out to entities.

**Fleet total device**
- account, active-account, and available-account counts
- capacity-weighted remaining percentage for primary and secondary windows
- earliest upcoming reset and time until reset for each window

**One device per Codex LB account**
- account status
- remaining percentage, reset timestamp, and time until reset for primary and secondary windows

### How fleet percentages work

For each window, the integration divides the sum of `remainingPercent × capacity` by the sum of the included capacities. It uses a bundled copy of [Codex LB's estimated plan allocations](https://github.com/Soju06/codex-lb/blob/42fec2a294d12088ec22a20ed4b8f00ea21e5a06/app/core/usage/__init__.py), not subscription prices or usage history.

For example, Plus at 83% and Pro Lite at 20% have weekly capacities of 7,560 and 37,800 credits. Pro Lite carries five times the weight, so the fleet has **30.5% remaining**.

The integration uses Pro Lite's capacity for `self_serve_business_prolite` (Business Pro Lite) in both windows. If a reported percentage has no recognized plan, Home Assistant logs a warning and the integration skips that account in the weighted calculation.

A reported 0% counts as exhausted. Missing percentages and plans with unknown or zero capacity are excluded from that window only. If no eligible capacity remains, the fleet percentage is unknown. Individual account sensors still show the reported percentages.

## Privacy and security

- No credentials, deployment addresses, account emails, or other personal data are hardcoded.
- API keys are sent only to the URL configured by the Home Assistant administrator.
- Diagnostics redact the API key and expose only aggregate account count and connection state.
- If Codex LB uses HTTPS, normal certificate validation remains enabled.
- Plain HTTP is supported for trusted local networks but exposes the API key to anyone able to observe that network path; use HTTPS across untrusted networks.
- Account emails and display names are deliberately not copied into entity names; a short non-secret account ID is used.

## Troubleshooting

- **Invalid authentication:** confirm the key is an active Codex LB proxy API key. The endpoint always requires Bearer authentication even if proxy authentication is globally disabled.
- **Cannot connect:** verify the URL from the Home Assistant host/container, not from a desktop browser.
- **Quota sensors unknown:** Codex LB has not observed that usage window yet, or the API key is configured to hide upstream quota.

## License

MIT
