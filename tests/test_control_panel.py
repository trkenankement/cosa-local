"""Panel uses only bounded projections and confirmed typed operations."""
import json
import unittest
from custom_components.cosa_local.control_panel import panel_view, control, copy_day
from custom_components.cosa_local.demo import DemoPeer
from custom_components.cosa_local.ha_runtime import EntryRuntime
from custom_components.cosa_local.protocol_core.runtime import Unavailable
from custom_components.cosa_local.protocol_core.protocol import WeeklyProgram

class Store:
    def __init__(self): self.pending=False
    async def load_pending(self): return self.pending
    async def save_pending(self,value): self.pending=value

class PanelTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.peer=DemoPeer(Store());self.runtime=EntryRuntime(self.peer,'simulation')
        await self.peer.start();self.c=self.peer.controller;self.sent=[];original=self.peer.publish
        async def capture(session,topic,payload):
            self.sent.append(json.loads(payload));await original(session,topic,payload)
        self.peer.publish=capture
        self.c.timeout=.03
    async def asyncTearDown(self):await self.runtime.close()
    async def action(self,op,params=None,revision=None):
        return await control(self.runtime,revision or self.c.program_revision(),op,params or {})
    def test_minimal_projection(self):
        v=panel_view(self.runtime);c=v['control']
        self.assertEqual(c['temperature'],23.8);self.assertEqual(c['duration'],15)
        self.assertIs(c['child_lock'],False);self.assertTrue(c['capabilities']['normal'])
        self.assertNotIn('batteryVoltage',c);self.assertNotIn('batteryChargeRatio',c)
        self.assertNotIn('endpoint',json.dumps(v));self.assertNotIn(self.peer.identity.endpoint,json.dumps(v))
    def test_bad_sensor_fields_not_exposed(self):
        self.c.live.sensors.update({'temperature':'secret','humidity':True,'rssi':-999,'powerSource':'secret','raw':'secret'})
        c=panel_view(self.runtime)['control'];self.assertTrue(all(c[k] is None for k in ('temperature','humidity','rssi','powerSource')));self.assertNotIn('raw',c)
    def test_missing_snapshot_only_diagnostics(self):
        self.c.disconnected(self.peer.sid);v=panel_view(self.runtime)
        self.assertFalse(v['available']);self.assertNotIn('rows',v);self.assertNotIn('control',v);self.assertFalse(v['status']['connected'])
    def test_control_stays_available_while_session_alive(self):
        # The receiver reports control state on connect and on change only.
        self.c.last_control_seen = self.c.clock() - 3600
        v = panel_view(self.runtime)
        self.assertTrue(v['available'])
        self.assertIn('control', v)

    def test_room_reading_expires_independently(self):
        self.c.last_temperature_seen = self.c.clock() - self.c.telemetry_stale_after - 1
        v = panel_view(self.runtime)
        self.assertTrue(v['available'])
        self.assertNotIn('temperature', v['room'])
        self.assertIn('humidity', v['room'])
        self.assertIsNone(self.runtime.sensor('temperature'))
        self.assertIsNotNone(self.runtime.sensor('humidity'))

    def test_silent_session_hides_everything(self):
        self.c.last_seen = self.c.clock() - self.c.stale_after - 1
        v = panel_view(self.runtime)
        self.assertFalse(v['available'])
        self.assertEqual(v['room'], {})
        self.assertIsNone(self.runtime.sensor('temperature'))
        self.c.touch(self.peer.sid)
        self.assertTrue(panel_view(self.runtime)['available'])
        self.c.disconnected(self.peer.sid)
        self.assertEqual(panel_view(self.runtime)['room'], {})

    async def test_room_data_does_not_unlock_writes(self):
        revision = self.c.program_revision()
        self.c.last_control_seen = None
        self.assertIn('temperature', panel_view(self.runtime)['room'])
        with self.assertRaises(Unavailable):
            await self.action('window_duration', {'minutes': 30}, revision)
        self.assertEqual(self.sent, [])

    def test_pending_disables_writes(self):
        self.c.pending=True;v=panel_view(self.runtime);self.assertFalse(v['control']['capabilities']['normal']);self.assertFalse(v['control']['capabilities']['ventilation_on']);self.assertTrue(v['status']['pending_write'])
    async def test_manual_and_schedule(self):
        self.assertEqual(await self.action('schedule'),{'result':'confirmed'});self.assertEqual(self.c.snapshot().mode,'schedule')
        self.assertEqual(await self.action('manual',{'profile':'sleep'}),{'result':'confirmed'});self.assertEqual(self.c.snapshot().option,'sleep')
    async def test_temperature_step_and_bounds(self):
        await self.action('temperature',{'profile':'home','value':22.2});self.assertEqual(self.c.snapshot().profiles['home'],22.2)
        with self.assertRaises(ValueError):await self.action('temperature',{'profile':'home','value':32.5})
        self.assertEqual(len(self.sent),1)
    async def test_ventilation_start_and_cancel(self):
        await self.action('ventilation_on');v=panel_view(self.runtime)['control'];self.assertTrue(v['ventilation']);self.assertTrue(v['capabilities']['ventilation_off']);self.assertFalse(v['capabilities']['normal'])
        await self.action('ventilation_off');self.assertFalse(panel_view(self.runtime)['control']['ventilation']);self.assertEqual(self.c.snapshot().open_window_duration,15)
    async def test_schedule_ventilation_can_be_cancelled_without_changing_settings(self):
        await self.action('schedule')
        before = self.c.snapshot()
        self.assertTrue(panel_view(self.runtime)['control']['capabilities']['ventilation_on'])
        await self.action('ventilation_on')
        self.assertEqual(self.c.snapshot().rollback, {'mode': 'schedule', 'option': before.option})
        self.assertTrue(panel_view(self.runtime)['control']['capabilities']['ventilation_off'])
        self.assertEqual(await self.action('ventilation_off'), {'result': 'confirmed'})
        after = self.c.snapshot()
        self.assertEqual((after.mode, after.program, after.profiles),
                         ('schedule', before.program, before.profiles))
        self.assertFalse(panel_view(self.runtime)['control']['capabilities']['ventilation_off'])
        self.assertEqual(len(self.sent), 3)
        for key in ('schedule','option','targetTemperature','sleepTemperature','openWindowEnable'):
            self.assertNotIn(key, self.sent[-1]['updates'])

    async def test_window_settings(self):
        await self.action('window_duration',{'minutes':45});await self.action('window_detection',{'enabled':False});v=panel_view(self.runtime)['control'];self.assertEqual(v['duration'],45);self.assertFalse(v['detection']);self.assertFalse(v['capabilities']['ventilation_on'])
    async def test_unsupported_commands_and_wrong_types(self):
        for op,params in [('child_lock',{'enabled':True}),('schedule',{'topic':'/x'}),('manual',{'profile':'bogus'}),('window_detection',{'enabled':1}),('window_duration',{'minutes':True}),('window_duration',{'minutes':30.0}),('temperature',{'profile':'home','value':True}),('temperature',{'profile':'home','value':float('nan')})]:
            with self.assertRaises(ValueError):await self.action(op,params)
        self.assertFalse(self.sent)
    async def test_stale_control_revision(self):
        rev=self.c.program_revision();await self.action('window_duration',{'minutes':30})
        with self.assertRaises(Unavailable):await self.action('ventilation_on',revision=rev)
        self.assertEqual(len(self.sent),1)
    async def test_station_read_only(self):
        self.peer.mode='station';self.peer._seed();self.assertFalse(panel_view(self.runtime)['control']['capabilities']['normal']);self.assertTrue(panel_view(self.runtime)['control']['capabilities']['mode_change'])
        with self.assertRaises(ValueError):await self.action('temperature',{'profile':'home','value':22.2})
        self.assertFalse(self.sent)
        # Leaving station for a tested mode is the way back to normal control.
        self.assertEqual(await self.action('manual',{'profile':'home'}),{'result':'confirmed'})
        self.assertEqual(self.c.snapshot().mode,'manual');self.assertEqual(len(self.sent),1)
    async def test_copy_day_per_slot_and_no_other_changes(self):
        self.peer.program=WeeklyProgram.decode(self.peer.program).edit_slot(0,0,'sleep').edit_slot(0,95,'custom').encode();self.peer._seed()
        old=self.c.snapshot().program
        result=await copy_day(self.runtime,self.c.program_revision(),0,6)
        self.assertEqual(result,{'result':'confirmed','confirmed':2,'requested':2,'pending':False})
        new=self.c.snapshot().program
        self.assertEqual(new.rows[:6],old.rows[:6]);self.assertEqual(new.rows[6],old.rows[0]);self.assertEqual(len(self.sent),2)
        current=old.encode()
        for item in self.sent:
            nxt=item['updates']['schedule'];self.assertEqual(sum(a!=b for a,b in zip(current,nxt)),1);current=nxt
    async def test_copy_rejects_invalid_and_stale(self):
        for source,dest in [(0,0),(7,2),(True,1),(1,False)]:
            with self.assertRaises(ValueError):await copy_day(self.runtime,self.c.program_revision(),source,dest)
        with self.assertRaises(Unavailable):await copy_day(self.runtime,'0'*64,0,6)
        self.assertFalse(self.sent)
    async def test_copy_interrupted_no_retry(self):
        self.peer.program=WeeklyProgram.decode(self.peer.program).edit_slot(0,0,'sleep').edit_slot(0,1,'away').encode();self.peer._seed();original=self.peer.publish
        async def disconnect_second(session,topic,payload):
            if self.sent:self.sent.append(json.loads(payload));self.c.prepare_wire_send(session,topic,payload);return
            await original(session,topic,payload)
        self.peer.publish=disconnect_second
        r=await copy_day(self.runtime,self.c.program_revision(),0,6)
        self.assertEqual(r,{'result':'interrupted','confirmed':1,'requested':2,'pending':True});self.assertEqual(len(self.sent),2)
        self.assertEqual(self.c.snapshot().program.rows[6][:2],'32')
    async def test_copy_unknown_code_no_write(self):
        self.peer.program='1'+self.peer.program[1:];self.peer._seed()
        with self.assertRaises(ValueError):await copy_day(self.runtime,self.c.program_revision(),0,6)
        self.assertFalse(self.sent)

    def test_auto_mode_pending_marker_keeps_controls(self):
        self.c.pending=True;self.c.auto_reconcile=True;v=panel_view(self.runtime)
        self.assertTrue(v['control']['capabilities']['normal']);self.assertFalse(v['status']['pending_write'])
        self.c.auto_reconcile=False;v=panel_view(self.runtime)
        self.assertFalse(v['control']['capabilities']['normal']);self.assertTrue(v['status']['pending_write'])

    async def test_child_lock_not_a_panel_action(self):
        from custom_components.cosa_local.control_panel import ACTIONS,FIELDS
        self.assertNotIn('child_lock',ACTIONS);self.assertNotIn('child_lock',FIELDS)
        with self.assertRaises(ValueError): await self.action('child_lock',{'enabled':True})
        self.assertEqual(self.sent,[])

class PidWindowTests(unittest.TestCase):
    def test_reads_device_band_and_rejects_odd_values(self):
        from types import SimpleNamespace as NS
        from custom_components.cosa_local.control_panel import _pid_window
        rt = lambda combi: NS(auto=NS(state=NS(endpoint={'combiSettings': combi})))
        self.assertEqual(_pid_window(rt({'pidWindowLow': 0.2, 'pidWindowHigh': 0.3})),
                         {'pidWindowLow': 0.2, 'pidWindowHigh': 0.3})
        self.assertEqual(_pid_window(rt({'pidWindowLow': 99, 'pidWindowHigh': True})), None)
        self.assertIsNone(_pid_window(NS(auto=None)))
