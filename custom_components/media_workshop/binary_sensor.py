from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass, BinarySensorEntity, BinarySensorEntityDescription,
)
from homeassistant.const import EntityCategory

from .entity import WorkshopEntity

DESCRIPTIONS = (
    BinarySensorEntityDescription(
        key="connected", name="Observation available",
        device_class=BinarySensorDeviceClass.CONNECTIVITY,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    BinarySensorEntityDescription(key="paused", name="Queue paused"),
)


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities(WorkshopBinary(entry, desc) for desc in DESCRIPTIONS)


class WorkshopBinary(WorkshopEntity, BinarySensorEntity):
    @property
    def available(self):
        return self.entity_description.key == "connected" or super().available

    @property
    def is_on(self):
        if self.entity_description.key == "connected":
            return self.coordinator.last_update_success
        return self.coordinator.data["paused"]
