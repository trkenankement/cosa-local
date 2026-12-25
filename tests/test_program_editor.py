"""Weekly editing, optimistic-concurrency and one-command program save tests."""

import asyncio
import json
import unittest
from custom_components.cosa_local.demo import DemoPeer
from custom_components.cosa_local.ha_runtime import EntryRuntime
from custom_components.cosa_local.program_editor import program_view, apply_draft
from custom_components.cosa_local.protocol_core import protocol as p
from custom_components.cosa_local.protocol_core.runtime import StaleState, Unavailable


class Store:
    def __init__(self):
        self.pending = False
        self.history = []

    async def load_pending(self):
        return self.pending

    async def save_pending(self, value):
        self.pending = value
        self.history.append(value)


class ProgramTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.store = Store()
        self.peer = DemoPeer(self.store)
        self.runtime = EntryRuntime(self.peer, 'simulation')
        await self.peer.start()
        self.c = self.peer.controller
        self.c.timeout = 0.03
        self.sent = []
        self.original = self.peer.publish

        async def capture(session, topic, payload):
            self.sent.append(json.loads(payload))
            await self.original(session, topic, payload)

        self.peer.publish = capture

    async def asyncTearDown(self):
        await self.runtime.close()

    def draft(self, day=0, start=24, end=28, profile='away'):
        rows = list(self.c.snapshot().program.rows)
        rows[day] = rows[day][:start] + p.PROFILE_CODES[profile] * (end - start) + rows[day][end:]
        return rows

    async def apply(self, revision=None, **change):
        return await apply_draft(self.runtime, revision or self.c.program_revision(), self.draft(**change))

    def lose_answers(self):
        """The command is sent; the peer neither applies nor answers it."""

        async def lost(session, topic, payload):
            self.c.prepare_wire_send(session, topic, payload)
            self.sent.append(json.loads(payload))

        self.peer.publish = lost

    async def test_draft_is_one_command_with_one_marker(self):
        draft = self.draft()
        draft[6] = '3' * 96
        r = await apply_draft(self.runtime, self.c.program_revision(), draft)
        self.assertEqual(
            r, {'result': 'confirmed', 'confirmed': 100, 'requested': 100, 'pending': False, 'conflict': False}
        )
        self.assertEqual(
            self.sent, [{'action': 'updates', 'updates': {'schedule': ','.join(draft), 'schedulePresetType': 4}}]
        )
        self.assertEqual(self.c.snapshot().program.rows, tuple(draft))
        self.assertEqual(self.store.history, [True, False])

    async def test_whole_week_changes_while_the_running_slot_follows(self):
        # Weekly mode: the active profile and target change with the program.
        self.peer.mode = 'schedule'
        self.peer._seed()
        publish = self.peer.publish

        async def follow(session, topic, payload):
            self.peer.option = 'sleep'
            await publish(session, topic, payload)

        self.peer.publish = follow
        r = await apply_draft(self.runtime, self.c.program_revision(), ['3' * 96] * 7)
        self.assertEqual((r['result'], r['confirmed'], r['conflict']), ('confirmed', 672, False))
        self.assertEqual(
            (self.c.snapshot().mode, self.c.snapshot().option, self.c.snapshot().target), ('schedule', 'sleep', 19.0)
        )

    async def test_noop_does_not_send(self):
        self.assertEqual((await self.apply(profile='home'))['result'], 'already_set')
        self.assertEqual(self.sent, [])
        self.assertEqual(self.store.history, [])

    async def test_stale_revision(self):
        revision = self.c.program_revision()
        await self.apply()
        before = len(self.sent)
        with self.assertRaises(StaleState):
            await self.apply(day=1, revision=revision)
        self.assertEqual(len(self.sent), before)

    async def test_only_a_program_change_invalidates_a_draft(self):
        revision, control = self.c.program_revision(), self.c.control_revision()
        self.peer.mode, self.peer.option, self.peer.duration = 'schedule', 'sleep', 45
        self.peer.profiles['home'] = 21.0
        self.c.disconnected(self.peer.sid)
        self.peer.sid = self.c.connected()
        self.assertIsNone(self.c.program_revision())
        self.peer._seed()
        self.assertEqual(self.c.program_revision(), revision)
        self.assertEqual(program_view(self.runtime)['program_revision'], revision)
        self.assertNotEqual(self.c.control_revision(), control)
        with self.assertRaises(StaleState):
            await self.apply(revision=control)
        self.assertEqual((await self.apply(revision=revision))['result'], 'confirmed')
        self.assertNotEqual(self.c.program_revision(), revision)

    async def test_full_control_revision_is_accepted_too(self):
        self.assertEqual((await self.apply(revision=self.c.control_revision()))['result'], 'confirmed')

    async def test_draft_needs_normal_heating(self):
        revision, draft = self.c.program_revision(), self.draft()
        self.peer.mode = 'station'
        self.peer._seed()
        with self.assertRaises(ValueError):
            await apply_draft(self.runtime, revision, draft)
        self.assertEqual(self.sent, [])

    async def test_pending_read_only(self):
        self.c.pending = True
        self.assertEqual(program_view(self.runtime)['reason'], 'pending')
        with self.assertRaises(Unavailable):
            await self.apply()
        self.assertEqual(self.sent, [])

    async def test_lock_reason_names_the_cause(self):
        # Legacy 'reason' stays as before; 'lock_reason' says why for the panel.
        view = program_view(self.runtime)
        self.assertIsNone(view['reason'])
        self.assertIsNone(view['lock_reason'])
        cases = (('ventilation', {'mode': 'ventilation'}), ('mode', {'mode': 'station'}), ('mode', {'mode': 'auto'}))
        for lock, attrs in cases:
            with self.subTest(lock=lock, **attrs):
                for k, v in attrs.items():
                    setattr(self.peer, k, v)
                self.peer._seed()
                view = program_view(self.runtime)
                self.assertEqual(view['reason'], 'manual_required')
                self.assertEqual(view['lock_reason'], lock)
                self.assertFalse(view['editable'])
        self.peer.mode = 'ventilation'
        self.peer.rollback = {'mode': 'manual', 'option': 'home'}
        self.peer.rollback_at = '2026-01-01T12:15:00Z'
        self.peer._seed()
        self.assertEqual(program_view(self.runtime)['lock_reason'], 'ventilation')

    async def test_lock_reason_open_window(self):
        self.peer._emit({'endpoint': self.peer.identity.endpoint, 'openWindowState': True})
        view = program_view(self.runtime)
        self.assertEqual(view['reason'], 'manual_required')
        self.assertEqual(view['lock_reason'], 'window')

    async def test_lock_reason_pending(self):
        self.c.pending = True
        view = program_view(self.runtime)
        self.assertEqual(view['reason'], 'pending')
        self.assertEqual(view['lock_reason'], 'pending')

    async def test_schedule_mode_not_changed(self):
        # Program editing is independent of the active mode and never switches it.
        self.peer.mode = 'schedule'
        self.peer._seed()
        self.assertTrue(program_view(self.runtime)['editable'])
        await self.apply()
        self.assertEqual(self.peer.mode, 'schedule')
        self.assertTrue(self.sent)

    async def test_unknown_code_not_overwritten(self):
        self.peer.program = '1' + self.peer.program[1:]
        self.peer._seed()
        self.assertEqual(program_view(self.runtime)['reason'], 'unknown_code')
        with self.assertRaises(ValueError):
            await apply_draft(self.runtime, self.c.program_revision(), ['2' * 96] * 7)
        self.assertEqual(self.sent, [])

    async def test_no_answer_is_interrupted_and_locked(self):
        self.lose_answers()
        r = await self.apply()
        self.assertEqual(
            r, {'result': 'interrupted', 'confirmed': 0, 'requested': 4, 'pending': True, 'conflict': False}
        )
        self.assertEqual(len(self.sent), 1)
        self.assertTrue(self.store.pending)
        with self.assertRaises(Unavailable):
            await self.apply()
        self.assertEqual(len(self.sent), 1)

    def edit_there(self):
        self.peer.program = p.WeeklyProgram.decode(self.peer.program).edit_slot(6, 95, 'custom').encode()
        self.peer._seed()

    async def test_foreign_edit_during_save_is_a_conflict(self):
        publish = self.peer.publish

        async def edited_before_ours_is_applied(session, topic, payload):
            self.c.prepare_wire_send(session, topic, payload)
            self.edit_there()
            self.peer.program = json.loads(payload)['updates']['schedule']
            self.peer._seed()

        self.peer.publish = edited_before_ours_is_applied
        r = await self.apply()
        self.assertEqual((r['result'], r['pending'], r['conflict']), ('confirmed', False, True))

        async def edited_after_ours(session, topic, payload):
            await publish(session, topic, payload)
            self.edit_there()

        self.peer.publish = edited_after_ours
        r = await self.apply(day=1)
        self.assertEqual((r['result'], r['pending'], r['conflict']), ('confirmed', False, True))
        self.assertEqual(self.c.snapshot().program.rows[6][95], '5')

        async def ours_is_lost(session, topic, payload):
            self.c.prepare_wire_send(session, topic, payload)
            self.peer.program = ','.join(['4' * 96] * 7)
            self.peer._seed()

        self.peer.publish = ours_is_lost
        r = await self.apply(day=2)
        self.assertEqual((r['result'], r['confirmed'], r['pending'], r['conflict']), ('interrupted', 0, True, True))

    async def test_change_before_sending_is_stale_and_leaves_no_marker(self):
        save = self.store.save_pending

        async def edited(value):
            await save(value)
            if value:
                self.edit_there()

        self.store.save_pending = edited
        with self.assertRaises(StaleState):
            await self.apply()
        self.assertEqual(self.sent, [])
        self.assertFalse(self.c.pending)
        self.assertFalse(self.store.pending)

    async def test_mode_change_during_save_does_not_interrupt_it(self):
        publish = self.peer.publish

        async def switched(session, topic, payload):
            await publish(session, topic, payload)
            self.peer.mode = 'schedule'
            self.peer._seed()

        self.peer.publish = switched
        self.assertEqual((await self.apply())['result'], 'confirmed')
        self.assertEqual(self.c.snapshot().mode, 'schedule')

    async def test_two_concurrent_editors_one_is_stale(self):
        revision = self.c.program_revision()
        r = await asyncio.gather(
            self.apply(revision=revision), self.apply(day=1, revision=revision), return_exceptions=True
        )
        self.assertEqual(r[0]['result'], 'confirmed')
        self.assertIsInstance(r[1], StaleState)
        self.assertEqual(len(self.sent), 1)

    async def test_view_and_diagnostics_separation(self):
        view = program_view(self.runtime)
        self.assertTrue(view['editable'])
        self.assertTrue(view['simulation'])
        self.assertEqual(view['weekday_mapping_verified'], [5, 6])
        self.assertEqual(len(view['rows']), 7)
        self.assertNotIn('rows', self.runtime.diagnostics())
        self.assertNotIn('profiles', self.runtime.diagnostics())
        self.assertNotIn(self.peer.identity.endpoint, json.dumps(view))
        self.assertNotIn(self.c.session, json.dumps(view))
        self.c.disconnected(self.peer.sid)
        self.assertEqual(set(program_view(self.runtime)), {'available', 'simulation', 'editable', 'reason'})

    async def test_closed_entry(self):
        rev = self.c.program_revision()
        draft = self.draft()
        await self.runtime.close()
        with self.assertRaises(Unavailable):
            await apply_draft(self.runtime, rev, draft)

    async def test_invalid_draft_does_not_write(self):
        rows = list(self.c.snapshot().program.rows)
        for bad in (rows[:6], ['1' * 96] * 7, [True] * 7, ['2' * 97] * 7):
            with self.assertRaises(ValueError):
                await apply_draft(self.runtime, self.c.program_revision(), bad)
        self.assertFalse(self.sent)

    async def test_stale_draft_does_not_write(self):
        rows = list(self.c.snapshot().program.rows)
        with self.assertRaises(StaleState):
            await apply_draft(self.runtime, '0' * 64, rows)
        self.assertFalse(self.sent)

    async def test_auto_mode_pending_marker_editable(self):
        self.c.pending = True
        self.c.auto_reconcile = True
        self.assertIsNone(program_view(self.runtime)['reason'])
        self.c.auto_reconcile = False
        self.assertEqual(program_view(self.runtime)['reason'], 'pending')
