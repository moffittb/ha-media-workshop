from homeassistant.components.sensor import (
    SensorDeviceClass as Device, SensorEntity, SensorEntityDescription as Description,
    SensorStateClass,
)
from homeassistant.const import (
    EntityCategory, PERCENTAGE, UnitOfDataRate, UnitOfInformation, UnitOfTime,
)

from .api import ENUMS
from .entity import WorkshopEntity

MEASURE = SensorStateClass.MEASUREMENT
DIAG = EntityCategory.DIAGNOSTIC


def status(key, name, category=None):
    return Description(key=key, name=name, device_class=Device.ENUM, entity_category=category,
                       options=[v for v in ENUMS[key] if v not in ("unknown", "unavailable")])


DESCRIPTIONS = (
    status("ownership", "Worker ownership", DIAG),
    Description(key="pending", name="Pending jobs", state_class=MEASURE),
    status("active_phase", "Execution phase"),
    Description(key="percent", name="Transfer progress", state_class=MEASURE,
                native_unit_of_measurement=PERCENTAGE),
    Description(key="speed_bps", name="Transfer speed", state_class=MEASURE,
                device_class=Device.DATA_RATE, native_unit_of_measurement=UnitOfDataRate.BYTES_PER_SECOND),
    Description(key="eta_seconds", name="Time remaining", device_class=Device.DURATION,
                native_unit_of_measurement=UnitOfTime.SECONDS),
    Description(key="free_gib", name="Free space", device_class=Device.DATA_SIZE,
                native_unit_of_measurement=UnitOfInformation.GIBIBYTES, state_class=MEASURE,
                entity_category=DIAG),
    status("storage", "Storage health", DIAG),
    status("dependencies", "Dependency health", DIAG),
    status("last_outcome", "Last attempt"),
)


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities(WorkshopSensor(entry, desc) for desc in DESCRIPTIONS)


class WorkshopSensor(WorkshopEntity, SensorEntity):
    @property
    def available(self):
        return super().available and self.coordinator.data[self.entity_description.key] != "unavailable"

    @property
    def native_value(self):
        value = self.coordinator.data[self.entity_description.key]
        return None if value in ("unknown", "unavailable") else value
