# Smart Wireless Tags

See when a tag last reported, check its battery and follow changes in Home Assistant. Smart Wireless Tags is an independent community integration for CAO Gadgets Wireless Sensor Tags. It has no affiliation with the manufacturer or Home Assistant.

**0.2.19 · Home Assistant Core 2026.12.3 or later · English interface**

[Install or upgrade](INSTALLATION.md) · [What changed](CHANGELOG.md) · [Get help](SUPPORT.md) · [Report a security concern](SECURITY.md)

## What you can see

| Question | Where to look |
| --- | --- |
| Has a tag reported recently? | Check last contact, contact status and the stale contact sensor. Set a maximum silence period for the account or for one tag. |
| Is a battery running low? | Compare the reported percentage, voltage and low battery indication. A fresh battery can read above 100%. |
| What does the tag measure? | Open the device for available measurements, such as temperature and relative humidity. Check the entity list for disabled diagnostics. |
| What happened at an opening? | Check the monitoring role, reported state and contact time together. An armed sensor alone cannot tell you whether a door is closed. |

Available information depends on the hardware, monitoring mode, account permissions and records returned by the service. You may only see part of a shared inventory. Home Assistant can record new readings. The integration does not import historical readings.

## Before you connect

- You need internet access, a Tag Manager and a Wireless Tags account with read access. This integration reads the vendor cloud and leaves device settings to the vendor app. Your account may have wider permissions.
- Home Assistant stores the sign-in details. Protect its storage and backups. Check for other clients before signing in because sessions can interfere.
- Cloud push and periodic checks can miss changes. If a door opens and closes during a gap, the next reading may show only the closed state. A stale, unknown or unavailable reading cannot confirm a safe condition. Keep independent safeguards for critical uses.

## Installation status

For a new installation, use [Marketplace → Add from link](INSTALLATION.md#marketplace-installation). We verified installation of 0.2.19 and restart on Home Assistant Core 2026.12.3 with GitHub connected. The test stopped at the Wireless Tags sign-in screen. Managed updates and later Core versions remain untested.

**Already installed manually?** Follow the [upgrade checklist](INSTALLATION.md#upgrade-in-place). Marketplace can replace the entire component folder, including files you added.

## Artwork and licence

The project created the green tree and tag artwork, drawing visual inspiration from the original Wireless Tags icon. The design does not imply manufacturer endorsement.

Copyright 2026 Trevor Nicholls. Distributed under the [Apache License 2.0](LICENSE). Keep the [attribution notice](NOTICE) with redistributed copies. The component folder includes both files so they can stay with the integration when copied separately. Product names identify compatible products.
