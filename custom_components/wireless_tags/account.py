"""Review a different authenticated scope without storing its readings."""
from dataclasses import dataclass
import re

from homeassistant.helpers import device_registry as dr
from .legacy import DOMAIN
from .names import display, distinctions, label


def owner(entry):
    # The original entry unique ID also anchors the two HA health entities.
    return entry.data.get("account_key", entry.unique_id)


def tag_key(device):
    keys = [key for domain, key in device.identifiers if domain == DOMAIN]
    if len(keys) == 1 and re.fullmatch(r"tag-[0-9a-f]{64}", keys[0]):
        return keys[0]
    return None


def existing(hass, entry):
    result = {}
    for device in dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id):
        if uid := tag_key(device):
            result[uid] = display(device.name_by_user or device.name, uid)[0]
    runtime = getattr(entry, "runtime_data", None)
    if runtime:
        for uid, tag in runtime.data.tags.items():
            result.setdefault(uid, tag.name)
    return result


@dataclass(repr=False)
class Proposal:
    account: str
    credentials: dict
    signature: tuple
    summary: str


def compare(hass, entry, account, credentials, inventory, tr):
    old = existing(hass, entry)
    new = inventory.tags
    retained = old.keys() & new.keys()
    added = new.keys() - old.keys()
    absent = old.keys() - new.keys()
    denied = absent & inventory.denied
    unknown = absent - denied
    current = {uid: tag.name for uid, tag in new.items()}
    codes = distinctions(old, current)

    def line(key, names):
        heading = tr(key, count=len(names))
        return f"**{heading}** " + (", ".join(sorted(names)) or "—")

    names = []
    for uid in retained:
        name = label(old[uid], uid, codes)
        if old[uid] != current[uid]:
            name = tr("renamed", old=name, new=label(current[uid], uid, codes))
        names.append(name)
    lines = [line("retained", names),
             line("new", [label(current[u], u, codes) for u in added]),
             line("denied", [label(old[u], u, codes) for u in denied]),
             line("unconfirmed", [label(old[u], u, codes) for u in unknown])]
    managers = sorted((uid, m.access, m.coverage, m.route) for uid,m in inventory.managers.items())
    lines.append(tr("discovery", coverage=tr("scope_" + inventory.coverage.lower().replace(" ", "_")),
                    total=len(managers), limited=sum(m[1] == "Limited" for m in managers),
                    unknown=sum(m[1] == "Unknown" for m in managers),
                    denied=inventory.denied_managers))
    if unknown or inventory.issues or not inventory.complete:
        lines.append(tr("incomplete"))
    # Confirm the identity sets, routes and permissions again, never compare measurements.
    signature = (sorted(old.items()), sorted((k,t.name,t.manager) for k,t in new.items()),
                 managers, sorted(inventory.denied), inventory.denied_managers,
                 inventory.coverage, inventory.issues)
    return Proposal(account, credentials, signature, "\n\n".join(lines))


async def remove_device(hass, entry, device):
    """HA performs the actual registry deletion after this callback approves it."""
    uid = tag_key(device)
    runtime = getattr(entry, "runtime_data", None)
    if not uid or device.config_entry_id != entry.entry_id or not runtime:
        return False
    async with runtime.lock:
        # Only HA changes the registry. Approval may still be followed by failure.
        return (runtime is getattr(entry, "runtime_data", None)
                and not runtime.stopped and uid not in runtime.data.tags)
