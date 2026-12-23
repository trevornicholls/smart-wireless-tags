# Changes in Smart Wireless Tags

## 0.2.22 · Clearer sensor readings

- Snapshot humidity, temperature and illuminance now suggest one decimal place, matching the reported measurements in their native units. For example, 54.6307983398438% displays as 54.6% by default. Home Assistant keeps the full value and honours your display precision settings.
- Battery voltage and the low battery threshold now suggest three decimal places in volts. You can distinguish 2.800 V from 2.610 V without changing how the low battery warning works.
- Shorter labels distinguish reported readings from diagnostic snapshots marked “age unverified”. The last contact time tells you when the tag communicated, which can differ from when it took a measurement.
- Entity IDs, units, history, statistics and update timing stay the same. Your own names take precedence.

Requires Home Assistant Core 2026.11.0 or later. Back up first, keep the existing entry and follow the [upgrade checklist](INSTALLATION.md#upgrade-in-place).

## 0.2.21 · Support for Core 2026.11.0

- The minimum supported Home Assistant Core version is now **2026.11.0**. Release 0.2.20 still requires Core 2026.12.3 or later.
- Smart Wireless Tags now declares the Sensors category and confirms that setup uses the Home Assistant interface without YAML. Keep your existing entry, contact settings and entity IDs.
- The installation guide explains how to check for other clients, protect local files and distinguish moving to Marketplace from updating an existing Marketplace installation.

We tested direct setup and restart with simulated service responses on Core 2026.11.0 and 2026.12.3, including a direct upgrade from 0.2.20 on 2026.12.3. November Marketplace checks covered release eligibility only. See [test coverage](INSTALLATION.md#check-compatibility-first).

Back up first, update using your existing installation method and restart Home Assistant. See the [upgrade checklist](INSTALLATION.md#upgrade-in-place).

## 0.2.20 · Marketplace Quick Start

- Added a six-step Quick Start to the README displayed in Marketplace.
- Updated the installation guide with the verified migration from manual 0.2.18 to Marketplace-managed 0.2.19 and a warning about whole-folder replacement.
- Only the version number changed in the component. Existing users can keep their current setup.

## 0.2.19 · First public release

Requires Home Assistant Core 2026.12.3 or later. Read the [upgrade checklist](INSTALLATION.md#upgrade-in-place) before updating.

- Manager and tag names support international characters and non-breaking spaces. Selection lists distinguish duplicate names while preserving device identities and user labels.
- A temporary monitoring role lookup failure gets one retry on an eligible refresh. The polling schedule and contact settings stay the same.
- English sign-in guidance, password field hints and account switch confirmation are clearer. Checking another account can interrupt updates even if you cancel the change.
- New setup uses **Smart Wireless Tags**. Existing entry titles can still display **Wireless Tags**. The integration domain remains `wireless_tags`.

A fresh installation through the [Marketplace custom link](INSTALLATION.md#marketplace-installation) on Core 2026.12.3 preserved all 27 component files, including LICENSE and NOTICE, across a restart. The test stopped at the Wireless Tags sign-in form.

Fresh local installation and upgrades from 0.2.18 and 0.2.19b0 were checked on isolated Core 2026.12.3 with simulated service responses. The checks covered restart, account changes, entity continuity, dashboard references and recorded history. Subsequent checks on Core 2026.12.3 verified one manual 0.2.18 to Marketplace 0.2.19 migration and a separate Marketplace update from 0.2.19 to 0.2.20.
