"""Validated sensor telemetry only; never expose raw identities or schedule."""

from homeassistant.components.sensor import SensorEntity, SensorDeviceClass, SensorStateClass
from homeassistant.const import (
    UnitOfTemperature,
    PERCENTAGE,
    SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
    EntityCategory,
    UnitOfTime,
)
from .entity import CosaEntity
from .protocol_core import protocol as p

PARALLEL_UPDATES = 0  # nothing is polled


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities(
        [
            CosaSensor(entry, *x)
            for x in (
                (
                    'temperature',
                    'Room temperature',
                    SensorDeviceClass.TEMPERATURE,
                    UnitOfTemperature.CELSIUS,
                    SensorStateClass.MEASUREMENT,
                ),
                ('humidity', 'Humidity', SensorDeviceClass.HUMIDITY, PERCENTAGE, SensorStateClass.MEASUREMENT),
                (
                    'rssi',
                    'Signal strength',
                    SensorDeviceClass.SIGNAL_STRENGTH,
                    SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
                    SensorStateClass.MEASUREMENT,
                ),
                ('powerSource', 'Power source', None, None, None),
                ('mode', 'Operating mode', None, None, None),
            )
        ]
        + (
            [DeviceClockSensor(entry, 'time_source'), DeviceClockSensor(entry, 'clock_offset')]
            if entry.runtime_data.auto is not None
            else []
        )
        + [FlowSensor(entry)]
    )


ENUMS = {
    'mode': p.READ_MODES,
    'powerSource': ('battery', 'adapter', 'plugged', 'unplugged', 'mains', 'charging', 'discharging'),
}


class CosaSensor(CosaEntity, SensorEntity):
    def __init__(self, entry, key, name, device_class, unit, state_class):
        super().__init__(entry, key, name)
        self.key = key
        self._attr_device_class = device_class
        self._attr_native_unit_of_measurement = unit
        self._attr_state_class = state_class
        if key in ('rssi', 'powerSource'):
            self._attr_entity_category = EntityCategory.DIAGNOSTIC
        if key in ENUMS:
            self._attr_device_class = SensorDeviceClass.ENUM
            self._attr_options = list(ENUMS[key])

    @property
    def native_value(self):
        value = (self.snap.mode if self.snap else None) if self.key == 'mode' else self.runtime.sensor(self.key)
        # An enum sensor must never report a value outside its options.
        if self.key in ENUMS and value not in ENUMS[self.key]:
            return None
        return value

    @property
    def available(self):
        return super().available and self.native_value is not None


class DeviceClockSensor(CosaEntity, SensorEntity):
    """Device-reported time source and its clock offset to the HA clock."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, entry, key):
        super().__init__(entry, key, key)
        self.key = key
        if key == 'clock_offset':
            self._attr_native_unit_of_measurement = UnitOfTime.SECONDS
            self._attr_device_class = SensorDeviceClass.DURATION

    @property
    def native_value(self):
        source, offset = self.runtime.device_clock()
        return source if self.key == 'time_source' else offset

    @property
    def available(self):
        return self.runtime.controller.session is not None and self.native_value is not None


class FlowSensor(CosaEntity, SensorEntity):
    """Recommended boiler flow temperature; attributes show how it was built."""

    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_state_class = SensorStateClass.MEASUREMENT
    # Explanatory values change every minute; keep them out of the recorder.
    _unrecorded_attributes = frozenset(
        {
            'calculated',
            'condensing',
            'curve',
            'limit',
            'method',
            'outdoor',
            'return_estimate',
            'room_correction',
            'trim',
            'manual',
            'boiler_set',
            'manual_delta',
            'advice',
            'cold_outdoor',
            'boiler_mode',
            'adequacy',
            'raise_to',
            'stale',
            'need',
        }
    )

    def __init__(self, entry):
        super().__init__(entry, 'flow_temperature', 'Flow temperature')

    @property
    def _report(self):
        return self.runtime.flow_report

    @property
    def native_value(self):
        return None if self._report is None else self._report['recommended']

    @property
    def extra_state_attributes(self):
        if self._report is None:
            return None
        attributes = {k: v for k, v in self._report.items() if k not in ('flow', 'recommended')}
        # The value of this moment; the state is what the panel recommends to set.
        return {**attributes, 'calculated': self._report['flow']}

    @property
    def available(self):
        return super().available and self._report is not None
