"""Aggregate monitoring and optional signed actions."""
from homeassistant.const import Platform
from homeassistant.exceptions import ConfigEntryError
from homeassistant.helpers import config_validation as cv

from .actions import register
from .api import DOMAIN, Failure, Observer
from .coordinator import WorkshopCoordinator

CONFIG_SCHEMA = cv.empty_config_schema(DOMAIN)
PLATFORMS = (Platform.SENSOR, Platform.BINARY_SENSOR)


async def async_setup(hass, config):
    register(hass)
    return True


async def async_setup_entry(hass, entry):
    if not entry.data.get("identity") or entry.data["identity"] != entry.unique_id:
        raise ConfigEntryError("Remove legacy fixture and pair again")
    try:
        client = await hass.async_add_executor_job(
            Observer, entry.data["port"], entry.data["token"], entry.data["certificate"],
            entry.unique_id, entry.data.get("address", "127.0.0.1")
        )
    except Failure as exc:
        raise ConfigEntryError(str(exc)) from None
    coordinator = WorkshopCoordinator(hass, entry, client)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass, entry):
    await hass.config_entries.async_unload_platforms_or_raise(entry, PLATFORMS)
    return True
