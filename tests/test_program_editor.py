"""Weekly editing, optimistic-concurrency and partial-write safety tests."""
from dataclasses import replace
import asyncio
from datetime import datetime, timezone
import json
import unittest
from custom_components.cosa_local.demo import DemoPeer
from custom_components.cosa_local.ha_runtime import EntryRuntime
from custom_components.cosa_local.program_editor import program_view, apply_range, apply_draft
from custom_components.cosa_local.protocol_core import protocol as p
from custom_components.cosa_local.protocol_core.runtime import Unavailable


class Store:
    def __init__(self): self.pending=False; self.history=[]
    async def load_pending(self): return self.pending
    async def save_pending(self, value): self.pending=value; self.history.append(value)


class ProgramTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.store=Store(); self.peer=DemoPeer(self.store)
        self.runtime=EntryRuntime(self.peer,'simulation'); await self.peer.start()
        self.c=self.peer.controller; self.c.timeout=.03
        self.sent=[]; self.original=self.peer.publish
        async def capture(session,topic,payload):
            self.sent.append(json.loads(payload)); await self.original(session,topic,payload)
        self.peer.publish=capture
    async def asyncTearDown(self): await self.runtime.close()
    async def apply(self,day=0,start=24,end=28,profile='away',revision=None):
        return await apply_range(self.runtime,revision or self.c.program_revision(),day,start,end,profile)
    async def test_range_writes_one_slot_at_a_time(self):
        before=self.c.snapshot().program.encode()
        r=await self.apply()
        self.assertEqual(r,{'result':'confirmed','confirmed':4,'requested':4,'pending':False})
        self.assertEqual(len(self.sent),4)
        for packet in self.sent:
            self.assertEqual(packet['action'],'updates');self.assertEqual(set(packet['updates']),{'schedule','schedulePresetType'})
            after=packet['updates']['schedule'];self.assertEqual(sum(a!=b for a,b in zip(before,after)),1);before=after
        self.assertEqual(self.c.snapshot().program.rows[0][24:28],'4444')
        self.assertEqual(self.c.snapshot().program.rows[1:],('2'*96,)*6)
        self.assertEqual(self.store.history,[True,False]*4)
    async def test_full_day_and_last_slot(self):
        r=await self.apply(day=6,start=0,end=96,profile='sleep')
        self.assertEqual(r['confirmed'],96); self.assertEqual(self.c.snapshot().program.rows[6],'3'*96)
        self.assertEqual(self.c.snapshot().program.rows[:6],('2'*96,)*6)
    async def test_noop_does_not_send(self):
        self.assertEqual((await self.apply(profile='home'))['result'],'already_set');self.assertEqual(self.sent,[]);self.assertEqual(self.store.history,[])
    async def test_stale_revision(self):
        revision=self.c.program_revision();await self.apply();before=len(self.sent)
        with self.assertRaises(Unavailable):await self.apply(day=1,revision=revision)
        self.assertEqual(len(self.sent),before)
    async def test_reconnect_invalidates_revision(self):
        revision=self.c.program_revision();self.c.disconnected(self.peer.sid);self.peer.sid=self.c.connected();self.peer._seed()
        with self.assertRaises(Unavailable):await self.apply(revision=revision)
        self.assertEqual(self.sent,[])
    async def test_invalid_boolean_and_range(self):
        for params in ({'day':True},{'day':7},{'start':-1},{'start':True},{'end':97},{'end':24},{'profile':'bogus'},{'end':True},{'revision':'x'}):
            with self.assertRaises(ValueError):await self.apply(**params)
        self.assertEqual(self.sent,[])
    async def test_pending_read_only(self):
        self.c.pending=True
        self.assertEqual(program_view(self.runtime)['reason'],'pending')
        with self.assertRaises(Unavailable):await self.apply()
        self.assertEqual(self.sent,[])
    async def test_lock_reason_names_the_cause(self):
        # Legacy 'reason' stays as before; 'lock_reason' says why for the panel.
        view=program_view(self.runtime)
        self.assertIsNone(view['reason']);self.assertIsNone(view['lock_reason'])
        cases=(('ventilation',{'mode':'ventilation'}),('mode',{'mode':'station'}),('mode',{'mode':'auto'}))
        for lock,attrs in cases:
            with self.subTest(lock=lock,**attrs):
                for k,v in attrs.items():setattr(self.peer,k,v)
                self.peer._seed();view=program_view(self.runtime)
                self.assertEqual(view['reason'],'manual_required');self.assertEqual(view['lock_reason'],lock);self.assertFalse(view['editable'])
        self.peer.mode='ventilation';self.peer.rollback={'mode':'manual','option':'home'};self.peer.rollback_at='2026-01-01T12:15:00Z';self.peer._seed()
        self.assertEqual(program_view(self.runtime)['lock_reason'],'ventilation')
    async def test_lock_reason_open_window(self):
        self.peer._emit({'endpoint':self.peer.identity.endpoint,'openWindowState':True})
        view=program_view(self.runtime)
        self.assertEqual(view['reason'],'manual_required');self.assertEqual(view['lock_reason'],'window')
    async def test_lock_reason_pending(self):
        self.c.pending=True
        view=program_view(self.runtime)
        self.assertEqual(view['reason'],'pending');self.assertEqual(view['lock_reason'],'pending')
    async def test_schedule_mode_not_changed(self):
        # Program editing is independent of the active mode and never switches it.
        self.peer.mode='schedule';self.peer._seed()
        self.assertTrue(program_view(self.runtime)['editable'])
        await self.apply()
        self.assertEqual(self.peer.mode,'schedule');self.assertTrue(self.sent)
    async def test_unknown_code_not_overwritten(self):
        self.peer.program='1'+self.peer.program[1:];self.peer._seed()
        self.assertEqual(program_view(self.runtime)['reason'],'unknown_code')
        with self.assertRaises(ValueError):await self.apply()
        self.assertEqual(self.sent,[])
    async def test_interrupted_after_first_confirmation(self):
        capture=self.peer.publish
        async def fail_second(session,topic,payload):
            if len(self.sent)==1:
                self.sent.append(json.loads(payload));self.c.prepare_wire_send(session,topic,payload);return
            await capture(session,topic,payload)
        self.peer.publish=fail_second
        r=await self.apply()
        self.assertEqual(r,{'result':'interrupted','confirmed':1,'requested':4,'pending':True})
        self.assertEqual(self.c.snapshot().program.rows[0][24:28],'4222');self.assertEqual(len(self.sent),2)
        with self.assertRaises(Unavailable):await self.apply()
    async def test_external_program_change_stops(self):
        capture=self.peer.publish
        async def changed(session,topic,payload):
            await capture(session,topic,payload)
            self.peer.program=p.WeeklyProgram.decode(self.peer.program).edit_slot(6,95,'custom').encode()
            self.peer._seed()
        self.peer.publish=changed
        r=await self.apply();self.assertEqual(r['result'],'interrupted');self.assertEqual(len(self.sent),1)
        self.assertEqual(self.c.snapshot().program.rows[6][95],'5')
    async def test_external_mode_change_stops(self):
        old=self.store.save_pending
        async def switch(value):
            await old(value)
            if not value:
                self.peer.mode='schedule';self.peer._seed()
        self.store.save_pending=switch
        r=await self.apply();self.assertEqual(r['result'],'interrupted');self.assertEqual(r['confirmed'],1)
        self.assertEqual(len(self.sent),1);self.assertEqual(self.c.snapshot().mode,'schedule')
    async def test_two_concurrent_editors_one_is_stale(self):
        revision=self.c.program_revision()
        r=await asyncio.gather(self.apply(revision=revision),self.apply(day=1,revision=revision),return_exceptions=True)
        self.assertEqual(r[0]['result'],'confirmed');self.assertIsInstance(r[1],Unavailable);self.assertEqual(len(self.sent),4)
    async def test_view_and_diagnostics_separation(self):
        view=program_view(self.runtime)
        self.assertTrue(view['editable']);self.assertTrue(view['simulation']);self.assertEqual(view['weekday_mapping_verified'],[5,6]);self.assertEqual(len(view['rows']),7)
        self.assertNotIn('rows',self.runtime.diagnostics());self.assertNotIn('profiles',self.runtime.diagnostics())
        self.assertNotIn(self.peer.identity.endpoint,json.dumps(view));self.assertNotIn(self.c.session,json.dumps(view))
        self.c.disconnected(self.peer.sid)
        self.assertEqual(set(program_view(self.runtime)),{'available','simulation','editable','reason'})
    async def test_time_budget_interrupts_between_confirmations(self):
        time=[0];self.c.clock=lambda:time[0];self.c.last_seen=0
        capture=self.peer.publish
        async def slow(session,topic,payload):
            await capture(session,topic,payload);time[0]+=31
        self.peer.publish=slow
        r=await self.apply();self.assertEqual(r['result'],'interrupted');self.assertEqual(r['confirmed'],1);self.assertFalse(r['pending']);self.assertEqual(len(self.sent),1)
    async def test_closed_entry(self):
        rev=self.c.program_revision();await self.runtime.close()
        with self.assertRaises(Unavailable):await apply_range(self.runtime,rev,0,0,1,'custom')

    async def test_multi_day_draft_only_writes_changed_slots(self):
        rows = list(self.c.snapshot().program.rows)
        rows[0] = '3' + rows[0][1:]
        rows[6] = rows[6][:-1] + '5'
        result = await apply_draft(self.runtime, self.c.program_revision(), rows)
        self.assertEqual(result['confirmed'], 2)
        self.assertEqual(self.c.snapshot().program.rows, tuple(rows))
        self.assertEqual(len(self.sent), 2)

    async def test_invalid_draft_does_not_write(self):
        rows = list(self.c.snapshot().program.rows)
        for bad in (rows[:6], ['1'*96]*7, [True]*7, ['2'*97]*7):
            with self.assertRaises(ValueError):
                await apply_draft(self.runtime, self.c.program_revision(), bad)
        self.assertFalse(self.sent)

    async def test_stale_draft_does_not_write(self):
        rows = list(self.c.snapshot().program.rows)
        with self.assertRaises(Unavailable):
            await apply_draft(self.runtime, '0'*64, rows)
        self.assertFalse(self.sent)

    async def test_auto_mode_pending_marker_editable(self):
        self.c.pending=True;self.c.auto_reconcile=True
        self.assertIsNone(program_view(self.runtime)['reason'])
        self.c.auto_reconcile=False
        self.assertEqual(program_view(self.runtime)['reason'],'pending')
