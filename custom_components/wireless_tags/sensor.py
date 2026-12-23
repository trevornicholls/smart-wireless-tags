from homeassistant.components.sensor import SensorDeviceClass as Class, SensorEntity, SensorStateClass
from datetime import datetime

from homeassistant.const import EntityCategory
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from .entity import Channel, attach


UNITS = {
    "temperature": ("°C", Class.TEMPERATURE), "humidity": ("%", Class.HUMIDITY),
    "illuminance": ("lx", Class.ILLUMINANCE), "battery": ("%", Class.BATTERY),
    "voltage": ("V", Class.VOLTAGE), "battery_threshold": ("V", Class.VOLTAGE), "signal": ("dBm", Class.SIGNAL_STRENGTH),
    "interval": ("s", Class.DURATION), "tx": ("%", None),
}


MEASUREMENTS = frozenset(("temperature", "humidity", "illuminance"))


class Reading(Channel, SensorEntity):
    def __init__(self, runtime, uid, key, manager):
        super().__init__(runtime, uid, key, manager)
        unit, kind = UNITS.get(key.removeprefix("reported_"), (None, None))
        if key == "last_contact":
            kind = Class.TIMESTAMP
        if key == "contact_age":
            unit, kind = "min", Class.DURATION
        self._attr_native_unit_of_measurement = unit
        self._attr_device_class = kind
        if key.removeprefix("reported_") in MEASUREMENTS:
            self._attr_suggested_display_precision = 1
        elif key in ("voltage", "battery_threshold"):
            self._attr_suggested_display_precision = 3
        if key in MEASUREMENTS:
            self._attr_state_class = SensorStateClass.MEASUREMENT
        else:
            self._attr_entity_category = EntityCategory.DIAGNOSTIC
        self._attr_entity_registry_enabled_default = key != "tx"

    @property
    def native_value(self):
        if self.key in ("last_contact", "contact_status", "contact_age"):
            return self.coordinator.contact.get(self.uid, {}).get(self.key)
        if self.key in MEASUREMENTS:
            tag = self.coordinator.data.tags.get(self.uid)
            if not tag or not self.available or tag.values.get(self.key + "_quality") != "reported":
                return None
        return self.value

    @property
    def extra_state_attributes(self):
        if self.manager:
            return None
        if self.key in ("last_contact", "contact_status", "contact_age"):
            return self.coordinator.contact.get(self.uid, {}).get("details")
        channel = self.key.removeprefix("reported_")
        if channel not in MEASUREMENTS:
            return None
        tag = self.coordinator.data.tags.get(self.uid)
        if not tag:
            return None
        return {"quality": tag.values.get(channel + "_quality"),
                "measurement_age": "unverified", "basis": "vendor snapshot",
                "contact_status": self.coordinator.contact.get(self.uid, {}).get("contact_status")}


class Coverage(CoordinatorEntity, SensorEntity):
    _attr_has_entity_name = True
    _attr_translation_key = "inventory"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, runtime):
        super().__init__(runtime)
        self._attr_unique_id = runtime.entry.unique_id + "_coverage"

    @property
    def available(self):
        return True

    @property
    def native_value(self):
        if not self.coordinator.last_update_success:
            return "Refresh failed"
        data = self.coordinator.data
        return "Partial" if data.coverage == "Scope unknown" and not data.complete else data.coverage

    @property
    def extra_state_attributes(self):
        if not self.coordinator.last_update_success:
            return {}
        data = self.coordinator.data
        return {"issues": data.issues, "manager_statuses": sorted(
            m.coverage for m in data.managers.values())}


class Refresh(CoordinatorEntity, SensorEntity):
    _attr_has_entity_name = True
    _attr_translation_key = "ha_refresh"
    _attr_device_class = Class.TIMESTAMP
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, runtime):
        super().__init__(runtime)
        self._attr_unique_id = runtime.entry.unique_id+"_ha_refresh"

    @property
    def available(self):
        return True

    @property
    def native_value(self):
        value = self.coordinator.refreshed
        return datetime.fromisoformat(value) if value else None

    @property
    def extra_state_attributes(self):
        return {"integration_mode":"Read-only", "session":self.coordinator.status,"automatic_updates":self.coordinator.updates,
                "measurement_age":"unverified"}


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([Coverage(entry.runtime_data),Refresh(entry.runtime_data)])
    attach(entry, Reading, async_add_entities, False)
