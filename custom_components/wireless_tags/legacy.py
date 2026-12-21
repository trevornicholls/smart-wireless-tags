"""Detect local domains without reading another integration's login or runtime."""
from homeassistant.helpers import entity_registry as er


CORE = "wirelesstag"
OTHER = "wirelesstags"
DOMAIN = "wireless_tags"
YAML = DOMAIN + "_legacy"


def note_platforms(hass, config):
    """Retain domain names only, including labelled YAML platform sections."""
    found = set()
    for key, items in config.items():
        section = key.split(" ", 1)[0]
        if section in (CORE, OTHER):
            found.add(section)
        if section in ("sensor", "binary_sensor", "switch"):
            for item in items if isinstance(items, list) else [items]:
                if isinstance(item, dict) and item.get("platform") in (CORE, OTHER):
                    found.add(item["platform"])
    hass.data[YAML] = found


def present(hass, domain):
    return (domain in hass.data.get(YAML, ()) or domain in hass.data
            or domain in hass.config.components
            or bool(hass.config_entries.async_entries(domain)))


def core_detected(hass):
    """Used only for sign-in advice. Registry evidence may be historical."""
    return present(hass, CORE) or any(
        row.platform == CORE for row in er.async_get(hass).entities.values())


def competing(hass):
    """The independent-account arrangement covers Core only."""
    return present(hass, OTHER)
