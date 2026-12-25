"""What Home Assistant shows and does by itself, against the synthetic device."""


def test_program_run_by_home_assistant_starts_at_once(ha):
    """A15: switching the option on applies the running slot, not the next one."""
    ha.device.set_program(['4' * 96] * 7)  # "away" all week
    ha.device.set_profile('sleep')
    before = len(ha.device.commands)
    answer = ha.options_flow({'next_step_id': 'control'}, {'manual_guard': False, 'ha_schedule': True})
    assert answer['type'] == 'create_entry'
    updates = ha.device.wait_command(after=before, timeout=5).updates
    assert (updates['mode'], updates['option']) == ('manual', 'away')
    ha.wait_until(lambda: ha.state(ha.climate_entity())['attributes']['preset_mode'] == 'away')
    # A manual choice made afterwards is held until the next change in the program.
    ha.device.set_profile('home')
    ha.options_flow({'next_step_id': 'control'}, {'manual_guard': False, 'ha_schedule': False})
    assert len(ha.device.commands) == before + 1


def test_ventilation_is_shown_as_preset(ha):
    """A17: the thermostat card says why the heating rests."""
    ha.device.set_profile('home')
    climate = ha.climate_entity()

    def preset():
        return ha.state(climate)['attributes']['preset_mode']

    ha.wait_until(lambda: preset() == 'home')
    ha.device.set_mode('ventilation')
    ha.wait_until(lambda: preset() == 'ventilation')
    ha.device.set_profile('home')
    ha.wait_until(lambda: preset() == 'home')
    assert 'ventilation' not in ha.state(climate)['attributes']['preset_modes']
