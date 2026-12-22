# Install, upgrade and recover Smart Wireless Tags

[Overview](README.md) · [Release notes](CHANGELOG.md) · [Troubleshooting](SUPPORT.md)

## Check compatibility first

Use Home Assistant Core **2026.12.3 or later**. Only 2026.12.3 was tested. Check the version yourself even if a download is offered. The [Marketplace release rules](https://contributors.home-assistant.io/marketplace/guides/releases/) apply the minimum version to published releases. Wait for a published, compatible release before using the link. A branch or tag alone is insufficient.

1. Back up Home Assistant, including configuration and history. Check that you can recover it. Keep a copy of any previous component outside `custom_components`. Protect all backups.
2. Check existing clients. Smart Wireless Tags uses `wireless_tags`. The built-in `wirelesstag` is separate. If that client is running, use a different account. The integration cannot compare its credentials. Even separate accounts on a shared manager may interfere. Detection of another custom client, `wirelesstags`, blocks setup. Resolve the conflict first.
3. Moving from a different integration requires a plan for entities, dashboards, automations and history. These do not transfer automatically. If you already have `wireless_tags`, [upgrade in place](#upgrade-in-place).
4. Choose a time when you can tolerate interrupted updates. Arrange independent monitoring for anything important. Proceed only if you accept the cloud connection and storage of credentials in Home Assistant.

## Marketplace installation

The [Home Assistant Marketplace guide](https://www.home-assistant.io/integrations/marketplace/) explains custom repositories and GitHub access. We verified a fresh installation of 0.2.19 on Core 2026.12.3 with GitHub connected. All 27 component files matched the release before and after restart.

**Existing manual installation?** Keep using the [same installation method](#upgrade-in-place). Marketplace can replace the entire `custom_components/wireless_tags` folder and remove any extra files inside it. Before any change, save the complete folder outside `custom_components` as well as backing up Home Assistant. We verified one migration of Smart Wireless Tags from manual 0.2.18 to Marketplace-managed 0.2.19 on Core 2026.12.3. The existing configuration entry, devices and active entity IDs were preserved.

1. Open **Settings → Marketplace → Add from link**. Read the community software warning and continue only if you accept the risks.
2. Enter `https://github.com/trevornicholls/smart-wireless-tags` and select **Add**. Connect GitHub if prompted. This is separate from your Wireless Tags account. If asked for the type, choose **Integration** and select **Add** again.
3. Open the repository in Marketplace. Confirm the owner is **trevornicholls** and the integration is **Smart Wireless Tags**. Review the version and release notes, select **Install** and follow any restart prompt. If the expected release is missing, stop and check the repository and GitHub connection.
4. The Wireless Tags sign-in form may open immediately. If it does, start at step 2 of [Connect your account](#connect-your-account). Otherwise start at step 1.

## Local installation for a test instance

These manual steps are separate from the verified Marketplace installation. Use the source archive for a published release or a verified component ZIP supplied with that release. Verify any supplied checksums before copying.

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
2. Use the same installation method. For Marketplace, review the offered update and follow any restart request. For a manual installation, replace only the complete `custom_components/wireless_tags` folder with the verified new copy and restart. Avoid merging versions. A Marketplace update from one published version to another has not yet been tested.
3. Check the version, sign-in, device names, monitoring limits, entity IDs, history and dashboard references. Check for a newer tag report and normal updates. If anything is missing, keep the entry and [troubleshoot](SUPPORT.md) before deleting anything.

## Recovery and removal

If an update fails, record the error category and preserve the current configuration. Check Core compatibility and the file layout. For a manual install, restore the previous complete folder only if the saved configuration is compatible. Otherwise restore the matching backup. Restoring a backup can replace more recent changes and history.

For a temporary absence, keep the device and hide or disable unused entities. Removing a device locally leaves vendor access unchanged. An accessible tag can return with different IDs and lost preferences or history links.

To stop using the integration, back up first and check dependent automations. Remove the setup in **Devices & services** before uninstalling the software through Marketplace or removing the manual folder and restarting. Removing the setup discards saved configuration and can break references. It does not revoke vendor permissions or erase earlier backups.
