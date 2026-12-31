"""One poll and freshness watchdog per config entry."""
import asyncio
from datetime import timedelta
import logging

from homeassistant.core import callback
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryError
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import DOMAIN, Failure


class WorkshopCoordinator(DataUpdateCoordinator):
    def __init__(self, hass, entry, client):
        super().__init__(hass, logging.getLogger(__name__), name=DOMAIN,
                         config_entry=entry, update_interval=timedelta(seconds=15))
        self.client = client
        self.problem = None
        self._cancel_expiry = None
        self._poll_lock = asyncio.Lock()
        self._closed = False

    async def async_shutdown(self):
        self._closed = True
        self._clear_expiry()
        await super().async_shutdown()

    @callback
    def _clear_expiry(self):
        if self._cancel_expiry:
            self._cancel_expiry()
            self._cancel_expiry = None

    @callback
    def _expire(self, _):
        self._cancel_expiry = None
        self.problem = "stale"
        self.last_update_success = False
        self.async_update_listeners()

    async def _async_update_data(self):
        async with self._poll_lock:
            if self._closed:
                raise UpdateFailed("unloaded")
            return await self._read()

    async def _read(self):
        try:
            data = await self.client.read()
        except Failure as exc:
            self.problem = str(exc)
            self._clear_expiry()
            if self.problem == "invalid_auth":
                raise ConfigEntryAuthFailed("Observation grant rejected") from None
            if self.problem in ("incompatible", "invalid_certificate"):
                self.update_interval = None
                raise ConfigEntryError(self.problem) from None
            raise UpdateFailed(self.problem) from None
        if self._closed:
            raise UpdateFailed("unloaded")
        self.problem = None
        self.update_interval = timedelta(seconds=15)
        self._clear_expiry()
        self._cancel_expiry = async_call_later(self.hass, 45, self._expire)
        return data
