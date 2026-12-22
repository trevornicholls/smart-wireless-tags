# Changes in Smart Wireless Tags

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

Fresh local installation and upgrades from 0.2.18 and 0.2.19b0 were checked on isolated Core 2026.12.3 with simulated service responses. The checks covered restart, account changes, entity continuity, dashboard references and recorded history. Live cloud behaviour, migration of a configured manual installation and Marketplace-managed version updates remain unverified.
