# Changes in Smart Wireless Tags

## 0.2.19 · Release candidate

Requires Home Assistant Core 2026.12.3 or later. Read the [upgrade checklist](INSTALLATION.md#upgrade-in-place) before updating.

- Manager and tag names support international characters and non-breaking spaces. Selection lists distinguish duplicate names while preserving device identities and user labels.
- A temporary monitoring role lookup failure gets one retry on an eligible refresh. The polling schedule and contact settings stay the same.
- English sign-in guidance, password field hints and account switch confirmation are clearer. Checking another account can interrupt updates even if you cancel the change.
- New setup uses **Smart Wireless Tags**. Existing entry titles can still display **Wireless Tags**. The integration domain remains `wireless_tags`.

The proposed release layout includes the licence and attribution notice inside the component folder as well as at the repository root. This layout awaits installation testing.

Fresh local installation and upgrades from 0.2.18 and 0.2.19b0 were checked on isolated Core 2026.12.3 with simulated service responses. The checks covered restart, account changes, entity continuity, dashboard references and recorded history. They do not establish live cloud or Marketplace compatibility.
