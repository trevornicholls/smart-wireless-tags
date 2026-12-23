# Smart Wireless Tags

See when a tag last reported, check its battery and follow changes in Home Assistant. Smart Wireless Tags is an independent community integration for CAO Gadgets Wireless Sensor Tags. It has no affiliation with the manufacturer or Home Assistant.

**0.2.22 · Home Assistant Core 2026.11.0 or later · English interface**

Set up Smart Wireless Tags in the Home Assistant interface. No YAML is required. If you use Core 2026.11, choose release 0.2.21 or later and check its requirements. Release 0.2.20 requires Core 2026.12.3 or later.

[Quick Start](#quick-start) · [What changed](CHANGELOG.md) · [Get help](SUPPORT.md) · [Report a security concern](SECURITY.md)

## Quick Start

**Already using Smart Wireless Tags?** See the [upgrade checklist](INSTALLATION.md#upgrade-in-place) first.

1. Open **Settings → Marketplace → Add from link**.
2. Enter `https://github.com/trevornicholls/smart-wireless-tags` and select **Add**.
3. Connect GitHub if prompted. Choose **Integration** if asked for the repository type.
4. Find **Smart Wireless Tags** by **trevornicholls**, select **Install** and restart Home Assistant if prompted.
5. If the sign-in form hasn't opened automatically, go to **Settings → Devices & services → Add integration → Smart Wireless Tags**.
6. Sign in with your Wireless Tags account.

See the [full installation guide](https://github.com/trevornicholls/smart-wireless-tags/blob/main/INSTALLATION.md) for manual installation, upgrades and recovery.

## What you can see

| Question | Where to look |
| --- | --- |
| Has a tag reported recently? | Check last contact, contact status and the stale contact sensor. Set a maximum silence period for the account or for one tag. |
| Is a battery running low? | Compare the reported percentage, voltage and low battery indication. A fresh battery can read above 100%. |
| What does the tag measure? | Open the device for available measurements, such as temperature and relative humidity. Check the entity list for disabled diagnostics. |
| What happened at an opening? | Check the monitoring role, reported state and contact time together. An armed sensor alone cannot tell you whether a door is closed. |

Available information depends on the hardware, monitoring mode, account permissions and records returned by the service. You may only see part of a shared inventory. Home Assistant can record new readings. The integration does not import historical readings.

**Reading the labels.** “Reported humidity” is the measurement used for statistics. “Humidity · age unverified” is the diagnostic snapshot. You can still see a snapshot when the reported reading is unavailable. Neither label guarantees a fresh sample. Check contact status and reading quality. For a different number of decimal places, open the entity settings and choose the display precision.

## Before you connect

- You need internet access, a Tag Manager and a Wireless Tags account with read access. This integration reads the vendor cloud and leaves device settings to the vendor app. Your account may have wider permissions.
- Home Assistant stores the sign-in details. Protect its storage and backups. If the built-in Wireless Sensor Tags integration is running, use a different account. Even separate accounts on one manager can interfere. [Check other clients](INSTALLATION.md#using-more-than-one-client) before signing in.
- Cloud push and periodic checks can miss changes. If a door opens and closes during a gap, the next reading may show only the closed state. A stale, unknown or unavailable reading cannot confirm a safe condition. Keep independent safeguards for critical uses.

## Installation status

We tested direct installation and restart of 0.2.21 on Core 2026.11.0 and 2026.12.3 using simulated service responses. We also checked a direct upgrade from 0.2.20 on 2026.12.3. See [compatibility and test coverage](INSTALLATION.md#check-compatibility-first) for the limits of these checks.

On Core 2026.12.3 we verified a fresh installation of 0.2.19 through [Marketplace](INSTALLATION.md#marketplace-installation), a migration from manual 0.2.18 to Marketplace 0.2.19 and a managed update from 0.2.19 to 0.2.20. We used **Refresh information** to find that update. Scheduled discovery and later Core versions remain unverified.

**Already installed manually?** Follow the [upgrade checklist](INSTALLATION.md#upgrade-in-place). Marketplace can replace the entire component folder, including files you added.

## How this integration was developed

AI coding tools helped implement the specification under Trevor Nicholls’ direction. Trevor oversees verification and decides when to release each version.

## Artwork and licence

The project created the green tree and tag artwork, drawing visual inspiration from the original Wireless Tags icon. The design does not imply manufacturer endorsement.

Copyright 2026 Trevor Nicholls. Distributed under the [Apache License 2.0](LICENSE). Keep the [attribution notice](NOTICE) with redistributed copies. The component folder includes both files so they can stay with the integration when copied separately. Product names identify compatible products.
