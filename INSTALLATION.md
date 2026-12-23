# Install, upgrade and recover Smart Wireless Tags

[Overview](README.md) · [Release notes](CHANGELOG.md) · [Troubleshooting](SUPPORT.md)

## Check compatibility first

**Smart Wireless Tags 0.2.22 supports Home Assistant Core 2026.11.0 or later.** Set up the integration in the Home Assistant interface without YAML. Release 0.2.20 still requires Core 2026.12.3 or later. Check the [requirements of the release](https://contributors.home-assistant.io/marketplace/guides/releases/) you select, especially when installing manually.

| Core version | Checks for 0.2.21 with simulated service responses |
| --- | --- |
| 2026.11.0 | Direct installation, setup, cloud push and restart. |
| 2026.12.3 | Direct installation, upgrade from 0.2.20, restart, cloud push and recorded history. |

The November Marketplace version checks ran offline with release metadata. We did not download 0.2.21 through Marketplace or test it with a live account. Other supported Core versions have not been individually verified.

1. Back up Home Assistant, including configuration and history. Check that you can recover it. Keep a copy of any previous component outside `custom_components`. Protect all backups.
2. [Check other clients](#using-more-than-one-client) before signing in. Smart Wireless Tags uses the domain `wireless_tags`.
3. Moving from a different integration requires a plan for entities, dashboards, automations and history. These do not transfer automatically. If you already have `wireless_tags`, [upgrade in place](#upgrade-in-place).
4. Choose a time when you can tolerate interrupted updates. Arrange independent monitoring for anything important. Proceed only if you accept the cloud connection and storage of credentials in Home Assistant.

## Using more than one client

In an earlier trial, Smart Wireless Tags and the built-in Wireless Sensor Tags integration (`wirelesstag`) ran in parallel. Each used a separate account on the same Tag Manager. Both received readings and events. Some changes arrived late. The cause of the delays was not established.

Use a different account for each client. Sharing a login between clients is unsupported. Smart Wireless Tags cannot compare their credentials or guarantee independent sessions, even with different logins. Watch for sign-in failures and gaps in updates on both clients.

A different custom integration uses `wirelesstags` (no underscore). Detecting that client blocks setup. Resolve the conflict before signing in. The built-in integration triggers advice only. A registry record from an old installation can also trigger that advice.

## Marketplace installation

The [Home Assistant Marketplace guide](https://www.home-assistant.io/integrations/marketplace/) explains custom repositories and GitHub access. We verified a fresh installation of 0.2.19 on Core 2026.12.3 with GitHub connected. All 27 component files matched the release before and after restart.

**Existing manual installation?** Keep using the [same installation method](#upgrade-in-place). Marketplace can replace the entire `custom_components/wireless_tags` folder and remove any extra files inside it. Before any change, save the complete folder outside `custom_components` as well as backing up Home Assistant. We verified one migration of Smart Wireless Tags from manual 0.2.18 to Marketplace-managed 0.2.19 on Core 2026.12.3. The existing configuration entry, devices and active entity IDs were preserved.

1. Open **Settings → Marketplace → Add from link**. Read the community software warning and continue only if you accept the risks.
2. Enter `https://github.com/trevornicholls/smart-wireless-tags` and select **Add**. Connect GitHub if prompted. This is separate from your Wireless Tags account. If asked for the type, choose **Integration** and select **Add** again.
3. Open the repository in Marketplace. Confirm the owner is **trevornicholls** and the integration is **Smart Wireless Tags**. Review the version and release notes, select **Install** and follow any restart prompt. If the expected release is missing, stop and check the repository and GitHub connection.
4. The Wireless Tags sign-in form may open immediately. If it does, start at step 2 of [Connect your account](#connect-your-account). Otherwise start at step 1.

## Manual installation

Use the source archive for a [published release](https://github.com/trevornicholls/smart-wireless-tags/releases) or its component ZIP. Verify any supplied checksums before copying.

1. Extract into a temporary directory. Find `custom_components/wireless_tags/manifest.json` in the extracted source.
2. Copy just the complete `wireless_tags` directory into `custom_components` inside the Home Assistant configuration directory. Check for one copy at `custom_components/wireless_tags/manifest.json`, with the matching version.
3. Check that `LICENSE` and `NOTICE` sit beside `manifest.json`. Keep them with the integration when moving or sharing the folder.
4. Restart Home Assistant. Do not install a second copy through another method.

## Connect your account

1. Open **Settings → Devices & services → Add integration** and search for **Smart Wireless Tags**.
2. Review the sign-in advice. Enter the Wireless Tags username or email and password only in your trusted Home Assistant instance. Cancel if you are unsure about another session.
3. Check the discovered managers, tags and available entities. Verify a recent contact time against a known report. Limited access or an offline manager may leave some tags unavailable.
4. Open **Configure** for the entry to set contact monitoring. Set the account default or choose a tag. Enter 1–525600 whole minutes. Zero removes a tag override, falling back to the account setting, or clears the account default. Allow for recording, buffering and upload delays. This setting affects Home Assistant only.

A Home Assistant update does not prove new radio contact. Check the vendor contact time. A tag may keep recording while the manager cannot upload.

## Change credentials or switch accounts

Use Home Assistant's reauthentication prompt for a rejected sign-in on the same account. To update saved credentials yourself, use **Reconfigure** and leave the switch box clear.

To compare a different account, select **Switch account and preview tags**. **Even the preview can interrupt updates and miss short events.** Check retained, returning, new and inaccessible tags. Incomplete discovery does not prove a tag has been removed. Submit with the final box clear to cancel. Tick it only to accept the switch and retain unavailable tags. Access is checked again before saving. Confirm that updates resume afterwards.

## Upgrade in place

1. Read the [changelog](CHANGELOG.md) and make a recoverable backup. Keep your existing entry, devices and entity IDs. An existing title may still say **Wireless Tags**.
2. Use the same installation method. For Marketplace, review the offered update, install it and restart Home Assistant. For a manual installation, replace only the complete `custom_components/wireless_tags` folder with the verified new copy and restart. Avoid merging versions.
3. Check the version, sign-in, device names, monitoring limits, entity IDs, history and dashboard references. Check for a newer tag report and normal updates. If anything is missing, keep the entry and [troubleshoot](SUPPORT.md) before deleting anything.

We verified a Marketplace-managed update from 0.2.19 to 0.2.20 on Core 2026.12.3. **Refresh information** found the release. After restart, the existing setup resumed and updates continued. We have yet to verify scheduled update discovery.

**Changing from manual to Marketplace?** Save the complete folder and a recoverable Home Assistant backup first. Check for local changes. Marketplace can remove them. Keep the existing entry, install from the verified repository and restart once. Cancel any new setup form without entering credentials. Repeat the checks above. Stop if you see a different owner, a conflict or a request to remove the existing setup. Restoring files alone cannot undo a change in Marketplace ownership.

## Recovery and removal

If an update fails, record the error category and preserve the current configuration. Check Core compatibility and the file layout. For a manual install, restore the previous complete folder only if the saved configuration is compatible. Otherwise restore the matching backup. Restoring a backup can replace more recent changes and history.

For a temporary absence, keep the device and hide or disable unused entities. Removing a device locally leaves vendor access unchanged. An accessible tag can return with different IDs and lost preferences or history links.

To stop using the integration, back up first and check dependent automations. Remove the setup in **Devices & services** before uninstalling the software through Marketplace or removing the manual folder and restarting. Removing the setup discards saved configuration and can break references. It does not revoke vendor permissions or erase earlier backups.
