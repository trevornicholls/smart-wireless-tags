"""Binary reports, never inferred from a display name or a missing field."""
from homeassistant.components.binary_sensor import BinarySensorEntity, BinarySensorDeviceClass as Class
from homeassistant.const import EntityCategory
from .entity import Channel, attach


SPECS = {
    "stale_contact": Class.PROBLEM,
    "online": Class.CONNECTIVITY,
    "presence": Class.PRESENCE,
    "out_of_range": Class.PROBLEM,
    "low_battery": Class.BATTERY,
    "opening": Class.OPENING,
    "motion": Class.MOTION,
    "armed": None,
}


class State(Channel, BinarySensorEntity):
    def __init__(self, runtime, uid, key, manager):
        super().__init__(runtime, uid, key, manager)
        self._attr_device_class = SPECS[key]
        if key in ("out_of_range", "low_battery", "armed", "online", "stale_contact"):
            self._attr_entity_category = EntityCategory.DIAGNOSTIC

    @property
    def is_on(self):
        return self.value if self.available else None

    @property
    def extra_state_attributes(self):
        if not self.manager and self.uid not in self.coordinator.data.tags:
            return None
        if self.key == "stale_contact":
            return self.coordinator.contact.get(self.uid, {}).get("details")
        if self.manager:
            return None
        pushed = (self.key in ("motion", "opening", "armed")
                  and self.uid in self.coordinator.streams.overlay)
        return {"basis": "cloud update" if pushed else "vendor snapshot",
                "event_age": "unverified"}


async def async_setup_entry(hass, entry, async_add_entities):
    attach(entry, State, async_add_entities, True)
