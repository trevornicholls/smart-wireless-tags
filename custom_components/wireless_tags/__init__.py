"""Read-only Wireless Tags cloud push and reconciliation."""
from homeassistant.const import EVENT_HOMEASSISTANT_STOP, Platform
from homeassistant.helpers import config_validation as cv
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryError, ConfigEntryNotReady

from .legacy import DOMAIN, competing, note_platforms
from .runtime import Runtime, storage
from .account import remove_device as async_remove_config_entry_device

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
PLATFORMS = [Platform.SENSOR, Platform.BINARY_SENSOR]


async def async_setup(hass, config):
    note_platforms(hass, config)
    return True


async def async_setup_entry(hass, entry):
    if getattr(entry, "disabled_by", None) is not None:
        raise ConfigEntryError(translation_domain=DOMAIN, translation_key="disabled")
    if competing(hass):
        raise ConfigEntryError(translation_domain=DOMAIN, translation_key="competing")
    if any(other.entry_id != entry.entry_id for other in hass.config_entries.async_entries(DOMAIN)):
        raise ConfigEntryError(translation_domain=DOMAIN, translation_key="duplicate")
    runtime = entry.runtime_data = Runtime(hass, entry)
    try:
        await runtime.prepare()
        await runtime.refresh_once()
        # During first setup only HA owns retry, cancellation and reauth.
        if error := runtime.problem:
            if error.kind == "invalid_auth":
                raise ConfigEntryAuthFailed(translation_domain=DOMAIN, translation_key="auth")
            if runtime.retryable(error):
                raise ConfigEntryNotReady(translation_domain=DOMAIN, translation_key="unavailable",
                                          retry_after=error.retry_after)
            raise ConfigEntryError(translation_domain=DOMAIN, translation_key="stopped",
                                   translation_placeholders={"reason": error.kind})
        if runtime.stopped:
            raise ConfigEntryError(translation_domain=DOMAIN, translation_key="cancelled")
        # Only the exact former default is ours to rename. Register the
        # options listener afterwards so a title change cannot trigger it.
        if entry.title == "Wireless Tags pilot":
            hass.config_entries.async_update_entry(entry, title="Wireless Tags")
        runtime.listen_for_options()
        entry.async_on_unload(runtime.stop_listening)
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
        runtime.streams.ready = True
        await runtime.streams.sync()
        entry.async_on_unload(hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, runtime.stop))
        return True
    except BaseException:
        await runtime.stop()
        raise


async def async_unload_entry(hass, entry):
    runtime = entry.runtime_data
    # Close our own client even if an entity platform fails to unload.
    await runtime.stop()
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass, entry):
    await storage(hass, entry).async_remove()
