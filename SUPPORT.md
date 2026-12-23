# Get help

[Installation and recovery](INSTALLATION.md) · [Security concerns](SECURITY.md)

## Check first

| Symptom | Next check |
| --- | --- |
| Cannot find Smart Wireless Tags | Check Core compatibility, the installed version and any restart request. For a manual installation, check for a nested component folder. |
| Sign-in repeatedly expires | Check other clients and shared manager sessions. Follow the same-account sign-in prompt. Pause after a rate limit or unexpected route error. |
| An expected Marketplace update is missing | Check the [Core requirement for the release](INSTALLATION.md#check-compatibility-first). Core 2026.11.0 meets the minimum for 0.2.21 and 0.2.22. Release 0.2.20 requires Core 2026.12.3 or later. Try **Refresh information** on the Marketplace repository. Keep the existing setup. |
| Tags are missing | Check account permissions and manager connectivity. Wait for an inventory refresh. Keep the device while access is uncertain. |
| Reading looks current but contact is stale | Compare the last vendor contact with the upload schedule, buffering and silence limit. Check manager connectivity. |
| A brief event is missing | A reconnect can recover current state without recovering every transition. Use an independent check if the event matters. |

## Report a problem

Use English for support requests. Search [GitHub Issues](https://github.com/trevornicholls/smart-wireless-tags/issues) first. For a new public report include Core and integration versions, install method, fresh installation or upgrade, steps using invented labels, expected and observed behaviour, and a short redacted error category. State whether another client was active. Public reports are visible to everyone. Support is community based, with no guaranteed response time.

**Share the minimum.** Omit names, locations, account details, credentials, cookies, tokens, manager and tag identifiers, network addresses, exact event times and private links. Avoid raw logs, diagnostics, request bodies, screenshots, storage files, backups and exports. Check the issue title, filenames and your public GitHub profile too. Never provide account access.

Use [GitHub private vulnerability reporting](SECURITY.md) for suspected security or privacy flaws. For account access or hardware support, contact the manufacturer through its normal support channel.
