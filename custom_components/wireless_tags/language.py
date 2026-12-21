"""Server-generated text follows the HA system language with English fallback."""
from homeassistant.helpers.translation import async_get_translations

from .legacy import DOMAIN


async def messages(hass):
    strings = await async_get_translations(hass, hass.config.language, "common", [DOMAIN])

    def render(key, **values):
        return strings[f"component.{DOMAIN}.common.{key}"].format(**values)

    return render
