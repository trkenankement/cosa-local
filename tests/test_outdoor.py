"""One outdoor-temperature reader for the device answer, advisor and statistics."""

import math
import unittest

from custom_components.cosa_local import outdoor
from custom_components.cosa_local.outdoor import CELSIUS, read_state


def sensor(state, unit=CELSIUS, **kw):
    attrs = {} if unit is None else {'unit_of_measurement': unit}
    return read_state('sensor', state, attrs, **{'default_unit': None, 'ha_unit': CELSIUS, **kw})


def weather(temp, unit=None, ha_unit=CELSIUS):
    attrs = {'temperature': temp}
    if unit:
        attrs['temperature_unit'] = unit
    return read_state('weather', 'sunny', attrs, default_unit=None, ha_unit=ha_unit)


class OutdoorReaderTests(unittest.TestCase):
    def test_celsius_sensor(self):
        self.assertEqual(sensor('4.5'), 4.5)

    def test_unit_conversion(self):
        self.assertAlmostEqual(sensor('41', '°F'), 5.0)
        self.assertAlmostEqual(sensor('278.15', 'K'), 5.0)
        self.assertAlmostEqual(weather(41, '°F'), 5.0)

    def test_weather_without_unit_uses_ha_units(self):
        self.assertAlmostEqual(weather(50, ha_unit='°F'), 10.0)
        self.assertEqual(weather(7.2), 7.2)

    def test_sensor_without_unit(self):
        self.assertIsNone(sensor('5', None))  # strict (advisor, statistics)
        self.assertEqual(sensor('5', None, default_unit=CELSIUS), 5.0)  # lenient (device answer)

    def test_rejected_values(self):
        for bad in ('unknown', 'unavailable', '', 'abc', 'nan', 'inf', '-inf', None):
            with self.subTest(bad=bad):
                self.assertIsNone(sensor(bad))
        self.assertIsNone(sensor('5', 'bar'))
        self.assertIsNone(weather(None))
        self.assertIsNone(weather(math.nan))

    def test_plausible_range(self):
        self.assertEqual(sensor('45'), 45.0)
        self.assertEqual(sensor('-50'), -50.0)
        self.assertIsNone(sensor('45.1'))
        self.assertIsNone(sensor('-50.1'))
        self.assertIsNone(sensor('1000'))

    def test_unavailable_weather_never_reuses_retained_attributes(self):
        from types import SimpleNamespace
        from custom_components.cosa_local import outdoor_temperature

        for state in ('unknown', 'unavailable'):
            with self.subTest(state=state):
                attrs = {'temperature': 7, 'temperature_unit': CELSIUS}
                self.assertIsNone(read_state('weather', state, attrs, default_unit=None, ha_unit=CELSIUS))
                weather_state = SimpleNamespace(domain='weather', state=state, attributes=attrs)
                hass = SimpleNamespace(
                    states=SimpleNamespace(get=lambda _: weather_state),
                    config=SimpleNamespace(units=SimpleNamespace(temperature_unit=CELSIUS)),
                )
                entry = SimpleNamespace(options={'outdoor_entity': 'weather.outdoor'})
                self.assertIsNone(outdoor_temperature(hass, entry))

    def test_pick_source(self):
        states = {'sensor.out': 'S'}
        get = states.get
        self.assertEqual(outdoor.pick_source('sensor.out', get, ['W1', 'W2']), 'S')
        self.assertIsNone(outdoor.pick_source('sensor.gone', get, ['W1']))
        self.assertEqual(outdoor.pick_source(None, get, ['W1']), 'W1')
        self.assertEqual(outdoor.pick_source('', get, ['W1']), 'W1')
        # Several weather entities and none chosen: no source for anyone.
        self.assertIsNone(outdoor.pick_source(None, get, ['W1', 'W2']))
        self.assertIsNone(outdoor.pick_source(None, get, []))

    def test_to_celsius_unknown_unit(self):
        self.assertIsNone(outdoor.to_celsius(1.0, 'rankine'))


if __name__ == '__main__':
    unittest.main()
