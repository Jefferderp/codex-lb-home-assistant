# Codex LB for Home Assistant

A local-polling Home Assistant custom integration for [Codex LB](https://github.com/Soju06/codex-lb). It creates fleet-wide and per-account sensors for quota remaining, reset times, status, requests, tokens, cost, and usage reset credits.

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
- mean remaining percentage for primary, secondary, and monthly windows
- earliest upcoming reset and time until reset for each window
- requests, tokens, cost, and usage reset credits summed across accounts

**One device per Codex LB account**
- account status
- remaining percentage, reset timestamp, and time until reset for each available window
- requests, tokens, cost, and usage reset credits

Totals for remaining usage are the arithmetic mean across accounts reporting the relevant window. Missing quota values remain unknown rather than being treated as 0% or 100%.

## Privacy and security

- No credentials, deployment addresses, account emails, or other personal data are hardcoded.
- API keys are sent only to the URL configured by the Home Assistant administrator.
- Diagnostics redact the API key and expose only aggregate account count and connection state.
- If Codex LB uses HTTPS, normal certificate validation remains enabled.
- Account emails are deliberately not copied into entity names; aliases are used when available, otherwise a short non-secret account ID is shown.

## Troubleshooting

- **Invalid authentication:** confirm the key is an active Codex LB proxy API key. The endpoint always requires Bearer authentication even if proxy authentication is globally disabled.
- **Cannot connect:** verify the URL from the Home Assistant host/container, not from a desktop browser.
- **Quota sensors unknown:** Codex LB has not observed that usage window yet, or the API key is configured to hide upstream quota.

## License

MIT
