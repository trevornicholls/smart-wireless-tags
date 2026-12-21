"""Entity discovery is additive. Missing rows never delete registry history."""
from homeassistant.core import callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers import entity_registry as er
from .account import existing
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from .legacy import DOMAIN


BINARY = {"opening", "armed", "motion", "low_battery", "out_of_range", "presence", "stale_contact"}
MEASUREMENTS = {"temperature", "humidity", "illuminance"}


def attach(entry, factory, add, binary):
    runtime = entry.runtime_data
    active = set()
    present = set()

    def registry_channels():
        for row in er.async_entries_for_config_entry(er.async_get(runtime.hass), entry.entry_id):
            if row.platform != DOMAIN or row.domain != ("binary_sensor" if binary else "sensor"):
                continue
            uid, _, key = row.unique_id.partition("_")
            key = key.removeprefix("latest_")
            if key and (key in BINARY) == binary:
                yield uid, key

    # Keep unavailable states for retained rows after a reload.
    dormant = []
    if "account_key" in entry.data:
        registered = existing(runtime.hass, entry)
        dormant = [(uid, key) for uid, key in registry_channels() if uid in registered]

    @callback
    def discover():
        nonlocal present
        new = []
        # A tag can return during the same platform lifetime. Only forget
        # channels HA actually deleted. Disabled and hidden rows still count.
        returning = runtime.data.tags.keys() - present
        if returning:
            offered = {pair for pair in active if pair[0] in returning}
            if offered:
                active.difference_update(offered.difference(registry_channels()))
        present = set(runtime.data.tags)
        for m in runtime.data.managers.values():
            for key in (("online",) if binary else ("access", "coverage")):
                if (m.uid, key) not in active:
                    active.add((m.uid, key))
                    new.append(factory(runtime, m.uid, key, True))
        for tag in runtime.data.tags.values():
            for key in (*tag.values, "last_contact", "contact_status", "contact_age", "stale_contact"):
                if binary != (key in BINARY) or (tag.uid, key) in active:
                    continue
                active.add((tag.uid, key))
                new.append(factory(runtime, tag.uid, key, False))
        for uid, key in dormant:
            if (uid, key) not in active:
                active.add((uid,key))
                new.append(factory(runtime, uid, key, False))
        dormant.clear()
        if new:
            add(new)

    entry.async_on_unload(runtime.async_add_listener(discover))
    discover()


class Channel(CoordinatorEntity):
    _attr_has_entity_name = True

    def __init__(self, runtime, uid, key, manager):
        super().__init__(runtime)
        self.uid, self.key, self.manager = uid, key, manager
        self.object_key = "latest_" + key if key in MEASUREMENTS else key
        self._attr_unique_id = uid + "_" + self.object_key
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, uid)})
        self._attr_translation_key = key

    @callback
    def _handle_coordinator_update(self):
        changed = self.coordinator.streams.changed
        if changed is None or (changed[0] == self.uid and self.key in changed[1]):
            self.async_write_ha_state()

    @property
    def suggested_object_id(self):
        return "wireless_tags_" + self.uid.split("-")[-1][:12] + "_" + self.object_key

    @property
    def available(self):
        if self.key in ("last_contact", "contact_status", "contact_age", "stale_contact"):
            return self.uid in self.coordinator.data.tags
        if not super().available:
            # A validated push can still supply an event while polling is down.
            stream = self.coordinator.streams
            proof = stream.overlay.get(self.uid)
            tag = self.coordinator.data.tags.get(self.uid)
            return bool(self.coordinator.status == "backoff" and self.key in
                        ("opening", "motion", "armed", "event_code") and tag and tag.online
                        and proof and not proof.gap and proof.binding == tag.binding
                        and self.key in proof.values and self.key in tag.values
                        and stream.state.get(tag.binding[1]) == "listening")
        if self.manager:
            return self.uid in self.coordinator.data.managers
        tag = self.coordinator.data.tags.get(self.uid)
        if self.key in ("buffering", "record_status"):
            return bool(tag)
        if self.key in ("presence", "out_of_range"):
            return bool(tag and tag.reachable and self.key in tag.values)
        return bool(tag and tag.online and self.key in tag.values)

    @property
    def value(self):
        if self.key == "stale_contact":
            return self.coordinator.contact.get(self.uid, {}).get("stale")
        if self.manager:
            manager = self.coordinator.data.managers.get(self.uid)
            return getattr(manager, self.key) if manager else None
        tag = self.coordinator.data.tags.get(self.uid)
        return tag.values.get(self.key) if tag else None
