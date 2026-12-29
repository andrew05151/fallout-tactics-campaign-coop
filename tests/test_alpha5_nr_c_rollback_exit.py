"""Sol High round 2, finding 6: a staging whose rollback could not finish must survive an ordinary exit and a restart.

Round one (``test_alpha5_nr_c_stage_history``) kept an aborted staging's unfinished record in the launcher process and finished it before the next staging.  A player
who exited before another staging lost it: the shutdown path restored only the published worker records, and a restart forgot the record, so a cache member removed
and not put back stayed out of ``core/user/$$current$$`` (its bytes only in ``set-aside``).  Now the shutdown path settles these records, and a record that still
cannot be put back is mirrored in ``core/user/alpha02-continuation/unfinished-rollback.json`` (names and SHA-256s; the contents are the ``set-aside`` copies), which the
next launcher start and the next staging read.

Nothing here needs a retained fixture: the first-Mission staging only uses two small fake native members.
"""
import contextlib
import errno
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'packaging/alpha02'))
import alpha02_profile as profile
import alpha02_workers as services
from tools import campaign_load_host as host
from tools import campaign_transient_io as transient
from tools import campaign_roster_format as layout

CURRENT = 'core/user/$$current$$'
ASIDE = 'core/user/alpha02-continuation/set-aside'
JOURNAL = 'core/user/alpha02-continuation/unfinished-rollback.json'
LEAKED = ('MissionT04.sav', 'bunker02.sav', 'mission04.sav', 'random.sav')        # sorted: MissionT04 first, random.sav last


def make(app, names, tag=b'STALE-'):
    folder = Path(app) / CURRENT
    folder.mkdir(parents=True)
    for name in names:
        (folder / name).write_bytes(tag + name.encode())
    return folder


def listing(folder):
    return {p.name: p.read_bytes() for p in Path(folder).iterdir()}


def forget_process_state():
    """A launcher restart: everything the process knew in memory is gone, only the files remain."""
    for name in ('_UNSETTLED', '_ADOPTED', '_JOURNALED', '_NOTES', '_LOOK_OWED', '_JOURNAL_ENTRIES', '_HELD'):
        getattr(host, name, {}).clear()


def moving(hook):
    """Patch every call the module may use to move a file (``os.replace``, ``os.rename`` and, rc15b, the ``os.link`` of the POSIX no-overwrite move); ``hook(real)`` returns the replacement of the real one."""
    stack = contextlib.ExitStack()
    for name in ('replace', 'rename', 'link'):
        stack.enter_context(mock.patch('os.' + name, hook(getattr(os, name))))
    return stack


class AbortedStaging(unittest.TestCase):
    def setUp(self):
        forget_process_state()
        self.addCleanup(forget_process_state)
        self.locked = {'unlink': set(), 'replace': set()}
        real_unlink, real_replace = Path.unlink, host._replace
        locked = self.locked

        def unlink(path, *args, **kwargs):
            if path.name in locked['unlink'] and path.parent.name == '$$current$$':
                raise PermissionError(13, 'locked', str(path))
            return real_unlink(path, *args, **kwargs)

        def replace(root, name, raw):
            if Path(name).name in locked['replace'] and 'set-aside' not in name:
                raise PermissionError(13, 'locked', name)
            return real_replace(root, name, raw)
        # Reads that fail the way a scanner or sync client makes them fail: ``self.fault`` = [predicate(path), error, reads that fail (None = all)]; ``self.reads`` counts them.
        self.fault = None
        self.reads = 0
        real_read = host._read

        def read(path, limit):
            fault = self.fault
            if fault is not None and fault[0](Path(path)) and (fault[2] is None or fault[2] > 0):
                self.reads += 1
                if fault[2] is not None:
                    fault[2] -= 1
                raise fault[1]
            self.reading = Path(path)
            try:
                return real_read(path, limit)
            finally:
                self.reading = None
        # An unstable read the way ``_read`` itself finds one: ``self.unstable_open`` / ``self.unstable_after`` = [predicate(path), reads that are unstable (None = all)];
        # the file's identity then disagrees at the open (``_same_file``) or after the read (``_same``).
        self.reading = None
        self.unstable_open = self.unstable_after = None
        real_same_file, real_same = host._same_file, host._same

        def unstable(which):
            fault = getattr(self, which)
            if fault is not None and self.reading is not None and fault[0](self.reading) and (fault[1] is None or fault[1] > 0):
                self.reads += 1
                if fault[1] is not None:
                    fault[1] -= 1
                return True
            return False

        def same_file(path_info, handle_info):
            return False if unstable('unstable_open') else real_same_file(path_info, handle_info)

        def same(path, identity):
            return False if unstable('unstable_after') else real_same(path, identity)
        # Unstable OPENS (Sol round 5 finding 2), made at the two system calls ``_read`` makes: ``self.zero_open`` = [predicate, reads, ] reports a valid file as zero-length
        # in the handle snapshot; ``self.vanish_open`` = [predicate, reads, action] makes ``os.open`` fail with ENOENT after the path check succeeded (``action`` runs first).
        self.zero_open = self.vanish_open = None
        real_fstat, real_open = os.fstat, os.open

        def armed(fault):
            if fault is not None and self.reading is not None and fault[0](self.reading) and (fault[1] is None or fault[1] > 0):
                self.reads += 1
                if fault[1] is not None:
                    fault[1] -= 1
                return True
            return False

        def fstat(fd):
            info = real_fstat(fd)
            if armed(self.zero_open):
                fake = types.SimpleNamespace(**{name: getattr(info, name) for name in dir(info) if name.startswith('st_')})
                fake.st_size = 0
                return fake
            return info

        def os_open(path, *args, **kwargs):
            if self.reading is not None and Path(path) == self.reading and armed(self.vanish_open):
                if len(self.vanish_open) > 2 and self.vanish_open[2] is not None:
                    self.vanish_open[2]()
                raise FileNotFoundError(errno.ENOENT, 'gone', str(path))
            return real_open(path, *args, **kwargs)
        for patch in (mock.patch.object(Path, 'unlink', unlink), mock.patch.object(host, '_replace', replace), mock.patch.object(host, '_read', read),
                      mock.patch.object(host, '_same_file', same_file), mock.patch.object(host, '_same', same), mock.patch.object(os, 'fstat', fstat),
                      mock.patch.object(os, 'open', os_open), mock.patch('time.sleep')):
            patch.start()
            self.addCleanup(patch.stop)
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.app = Path(self.temporary.name) / 'app'
        self.folder = make(self.app, LEAKED)
        self.original = listing(self.folder)

    # -- helpers ------------------------------------------------------------------------------------------------------------------------------------------
    def lock(self):
        self.locked['unlink'].add('random.sav')
        self.locked['replace'].add('MissionT04.sav')

    def unlock(self):
        self.locked['unlink'].clear()
        self.locked['replace'].clear()

    def stage(self):
        first = types.SimpleNamespace(context=layout.CONTEXT_FIRST_MISSION, native_files={'save.cam': b'cam', 'mission01.sav': b'm1'}, report={})
        request = object()
        return host.stage_cached_history(self.app, first, lambda: request, request)

    def abort(self):
        """Sol's sequence: removing ``random.sav`` fails after ``MissionT04.sav`` went, and putting ``MissionT04.sav`` back fails too."""
        self.lock()
        with self.assertRaises(OSError):
            self.stage()
        self.assertNotIn('MissionT04.sav', listing(self.folder))          # removed, and not yet put back

    def removed_and_put_back_by_someone(self, name='random.sav'):
        """The record also lists ``name`` as removed, and a sync client put its original content back: it is there, holding what it held before.  (The staging's own removal of
        it failed, and since rc11 a removal that did not happen is not recorded, so this is how a restore meets a live member that holds its previous bytes.)"""
        record = host._UNSETTLED[host._key(self.app)][0]
        record.before[name], record.after[name] = self.original[name], None
        host._persist(self.app)

    def workers(self, ledger=None):
        workers = services.Workers.__new__(services.Workers)
        workers.app, workers.role, workers.host, workers.delivery = self.app, 'host', ledger, None
        return workers

    def close(self, workers=None):
        events = []
        errors = io.StringIO()
        with contextlib.redirect_stderr(errors):
            (workers or self.workers()).close(lambda topic, value: events.append((topic, value)))
        return events, errors.getvalue()

    def journal(self):
        return self.app / JOURNAL

    def aside(self):
        folder = self.app / ASIDE
        return {p.name: p.read_bytes() for p in folder.iterdir()} if folder.is_dir() else {}

    def offline_workers(self, role='host'):
        refs = {name: name.encode() for name in profile.REFERENCES}
        inputs = dict(references=refs, mp22=b'original-mp22', mission=b'normal-m1')
        with contextlib.redirect_stderr(io.StringIO()) as errors:
            workers = services.Workers(self.app, role, Path(self.temporary.name) / 'checkpoints', 'alpha02-offline', inputs)
        self.start_errors = errors.getvalue()
        return workers

    # -- ordinary exit ------------------------------------------------------------------------------------------------------------------------------------
    def test_an_ordinary_exit_puts_an_aborted_staging_back_once_the_lock_has_cleared(self):
        self.abort()
        self.assertTrue(host._UNSETTLED)                                  # round one: kept in the process ...
        self.unlock()                                                     # ... and the lock is gone when the player exits
        events, _ = self.close()
        self.assertEqual(listing(self.folder), self.original)             # rc2 left MissionT04.sav out of the folder here
        self.assertFalse(host._UNSETTLED)
        self.assertFalse(self.journal().exists())
        self.assertEqual([(topic, value['status']) for topic, value in events], [('load_history', 'history-restored')])
        self.assertIn('MissionT04.sav', events[0][1]['files'])
        events, _ = self.close()                                          # a second close finds nothing open
        self.assertEqual(events, [])

    def test_an_exit_with_the_lock_still_held_loses_nothing_and_names_the_kept_file(self):
        self.abort()
        events, errors = self.close()                                     # no exception: the launcher exits normally
        self.assertEqual([(topic, value['status']) for topic, value in events], [('load_history', 'history-unsettled')])
        detail = events[0][1]['detail']
        self.assertIn('MissionT04.sav', detail)
        kept = self.app / ASIDE / [name for name, raw in self.aside().items() if name.endswith('-MissionT04.sav')][0]
        self.assertIn(str(kept), detail)                                  # the player is told which file is set aside, and where
        self.assertIn('MissionT04.sav', errors)                           # ... on the console as well
        self.assertEqual(kept.read_bytes(), b'STALE-MissionT04.sav')      # the original bytes are on disk
        self.assertTrue(self.journal().is_file())
        journal = json.loads(self.journal().read_text())
        self.assertIn('MissionT04.sav', {entry['name'] for record in journal['records'] for entry in record})

    # -- restart ------------------------------------------------------------------------------------------------------------------------------------------
    def test_a_restart_with_the_lock_cleared_restores_at_the_next_launcher_start(self):
        self.abort()
        self.close()                                                      # exit with the lock held: the record is journaled
        forget_process_state()                                            # the launcher process is gone
        self.unlock()
        workers = self.offline_workers()                                  # the next start (Workers constructor) settles before the game starts
        self.assertEqual(listing(self.folder), self.original)             # rc2: MissionT04.sav absent for good
        self.assertFalse(self.journal().exists())
        self.assertFalse(host._UNSETTLED)
        events = []
        workers._report_startup_history(lambda topic, value: events.append((topic, value)))
        self.assertEqual([(t, v['status']) for t, v in events], [('load_history', 'history-restored')])
        workers._report_startup_history(lambda topic, value: events.append((topic, value)))
        self.assertEqual(len(events), 1)                                  # reported once

    def test_a_restart_with_the_lock_cleared_restores_before_the_next_staging(self):
        self.abort()
        self.close()
        forget_process_state()
        self.unlock()
        staged = self.stage()                                             # settles the journaled record first, then stages
        self.assertTrue(staged)
        self.assertFalse(host._UNSETTLED)
        staged.undo()
        self.assertEqual(listing(self.folder), self.original)             # rc2: MissionT04.sav still absent after the undo
        self.assertFalse(self.journal().exists())

    def test_a_record_that_cannot_be_put_back_survives_every_restart_and_blocks_staging_until_it_can(self):
        self.abort()
        partial = listing(self.folder)
        for round_ in range(3):
            with self.subTest(restart=round_):
                events, errors = self.close()
                self.assertEqual(events[-1][1]['status'], 'history-unsettled')
                self.assertIn('MissionT04.sav', errors)
                self.assertTrue(self.journal().is_file())
                self.assertIn(b'STALE-MissionT04.sav', self.aside().values())
                forget_process_state()
                workers = self.offline_workers()                          # the start tries and fails again: no crash, nothing staged, nothing lost
                self.assertEqual(workers.startup_history['status'], 'history-unsettled')
                self.assertEqual(listing(self.folder), partial)
                forget_process_state()
        with self.assertRaises(OSError):
            self.stage()                                                  # a Load while it is still locked is refused, as in round one
        self.assertEqual(listing(self.folder), partial)
        self.unlock()
        forget_process_state()
        staged = self.stage()
        self.assertTrue(staged)
        staged.undo()
        self.assertEqual(listing(self.folder), self.original)

    def test_a_member_added_by_the_aborted_load_is_removed_again_after_a_restart(self):
        first = types.SimpleNamespace(context=layout.CONTEXT_FIRST_MISSION, native_files={'save.cam': b'cam', 'mission01.sav': b'm1'}, report={})
        request = object()
        staged = host.stage_cached_history(self.app, first, lambda: request, request)
        staged.replace('mission09.sav', b'ADDED')                          # a member that did not exist before (before=None)
        self.locked['unlink'].add('mission09.sav')
        with self.assertRaises(OSError):
            staged.undo()
        self.assertTrue(self.journal().is_file())
        forget_process_state()
        self.unlock()
        self.offline_workers()
        self.assertEqual(listing(self.folder), self.original)

    def test_a_member_someone_else_rewrote_is_left_alone_at_the_next_start(self):
        self.abort()
        self.close()
        (self.folder / 'bunker02.sav').write_bytes(b'REWRITTEN BY THE ENGINE')   # not what the aborted Load left, so not ours to touch
        forget_process_state()
        self.unlock()
        workers = self.offline_workers()
        self.assertEqual((self.folder / 'bunker02.sav').read_bytes(), b'REWRITTEN BY THE ENGINE')
        self.assertEqual((self.folder / 'MissionT04.sav').read_bytes(), b'STALE-MissionT04.sav')
        self.assertIn('bunker02.sav', workers.startup_history['kept'])
        self.assertFalse(self.journal().exists())

    # -- damaged records ----------------------------------------------------------------------------------------------------------------------------------
    def test_a_kept_copy_that_is_gone_is_reported_and_does_not_stop_the_next_load(self):
        self.abort()
        self.close()
        for path in (self.app / ASIDE).iterdir():
            if path.name.endswith('-MissionT04.sav'):
                path.unlink()
        forget_process_state()
        self.unlock()
        workers = self.offline_workers()
        self.assertIn('MissionT04.sav', workers.startup_history.get('detail', ''))         # reported as lost: named, with its reason
        self.assertIn('cannot be put back', workers.startup_history['detail'])
        self.assertFalse(self.journal().exists())                         # nothing left that could still be done
        staged = self.stage()
        self.assertTrue(staged)

    def test_an_unreadable_journal_is_moved_aside_and_reported_never_trusted(self):
        (self.app / 'core/user/alpha02-continuation').mkdir(parents=True)
        self.journal().write_bytes(b'{not json')
        workers = self.offline_workers()
        self.assertFalse(self.journal().exists())
        self.assertEqual(self.journal().with_name(self.journal().name + '.unreadable').read_bytes(), b'{not json')
        self.assertIn('could not be read', workers.startup_history['detail'])
        self.assertTrue(self.stage())

    def test_a_journal_naming_a_path_outside_the_folder_is_refused(self):
        digest = '0' * 64
        (self.app / 'core/user/alpha02-continuation').mkdir(parents=True)
        self.journal().write_text(json.dumps(dict(version=1, records=[[dict(name='../../../escaped.sav', before=digest, after=digest)]])))
        workers = self.offline_workers()
        self.assertIn('could not be read', workers.startup_history['detail'])
        self.assertFalse((self.app / 'escaped.sav').exists() or (self.app.parent / 'escaped.sav').exists())
        self.assertEqual(listing(self.folder), self.original)

    # -- what stays as it was -----------------------------------------------------------------------------------------------------------------------------
    def test_a_clean_staging_and_undo_write_no_journal_and_register_nothing(self):
        staged = self.stage()
        staged.undo()
        self.assertEqual(listing(self.folder), self.original)
        self.assertFalse(self.journal().exists())
        self.assertFalse(host._UNSETTLED)
        events, errors = self.close()
        self.assertEqual((events, errors), ([], ''))

    def test_the_published_record_path_is_unchanged(self):
        staged = self.stage()
        ledger = host.Worker.__new__(host.Worker)
        ledger.publish_pending('host', host.Request(7, 42, bytes(16), 'checkpoint.sav'), staged)
        events, _ = self.close(self.workers(ledger))
        self.assertEqual(listing(self.folder), self.original)
        self.assertEqual([(topic, value['status'], value['reason']) for topic, value in events],
                         [('load_history', 'history-restored', 'game-exited-before-admission')])
        self.assertFalse(self.journal().exists())
        events, _ = self.close(self.workers(ledger))
        self.assertEqual(events, [])

    def test_a_published_record_that_cannot_be_restored_at_exit_is_reported_as_before_and_then_journaled(self):
        staged = self.stage()
        ledger = host.Worker.__new__(host.Worker)
        ledger.publish_pending('host', host.Request(7, 42, bytes(16), 'checkpoint.sav'), staged)
        self.locked['replace'].add('MissionT04.sav')
        events, errors = self.close(self.workers(ledger))
        self.assertEqual([(topic, value['status']) for topic, value in events], [('load_history', 'observation_gap'), ('load_history', 'history-unsettled')])
        self.assertIn('MissionT04.sav', errors)
        self.assertTrue(self.journal().is_file())
        forget_process_state()
        self.unlock()
        self.offline_workers()
        self.assertEqual(listing(self.folder), self.original)

    # -- Sol round 3 finding 5: a temporary failure is not a lost backup ------------------------------------------------------------------------------------
    BUSY = (OSError(errno.EBUSY, 'busy'), PermissionError(errno.EACCES, 'locked'))

    def copy_of(self, name):
        return next(p for p in (self.app / ASIDE).iterdir() if p.name.endswith('-' + name))

    def kept_copy_fault(self, error, times=None):
        self.fault = [lambda path: path.parent.name == 'set-aside' and path.name.endswith('-MissionT04.sav'), error, times]

    def test_a_temporary_lock_on_a_kept_copy_keeps_the_journal_and_the_member_is_restored_after_the_lock_clears(self):
        """Sol's sequence: WinError 32 on the valid MissionT04 copy at a restart; rc3 rewrote the journal without the member, so the next restart had nothing to restore."""
        for error in self.BUSY:
            with self.subTest(error=type(error).__name__ + str(error.errno)):
                self.tearDown_state()
                self.abort()
                self.close()                                              # exit with the lock held: journaled
                self.unlock()                                             # the live member is free again; the kept copy is not
                journal = self.journal().read_bytes()
                self.kept_copy_fault(error)
                forget_process_state()
                workers = self.offline_workers()                          # no crash
                update = workers.startup_history
                self.assertEqual((update['status'], update['files']), ('history-unsettled', ['MissionT04.sav']))
                self.assertIn(str(self.copy_of('MissionT04.sav')), update['detail'])        # which file, and where its copy is
                self.assertIn('MissionT04.sav', self.start_errors)
                self.assertEqual(self.journal().read_bytes(), journal)                    # the journal is exactly as it was
                self.assertNotIn('MissionT04.sav', listing(self.folder))
                self.assertFalse(host._UNSETTLED)                         # nothing registered over an unknown state ...
                with self.assertRaises(OSError):
                    self.stage()                                          # ... and no Load is staged over it
                self.assertEqual(self.journal().read_bytes(), journal)
                self.assertEqual(self.copy_of('MissionT04.sav').read_bytes(), b'STALE-MissionT04.sav')
                self.fault = None                                         # the lock clears
                forget_process_state()
                self.offline_workers()                                    # another restart restores it (rc3: nothing left to restore)
                self.assertEqual(listing(self.folder), self.original)
                self.assertFalse(self.journal().exists())

    def tearDown_state(self):
        """Back to a fresh folder for the next sub-test."""
        forget_process_state()
        self.fault = None
        self.unlock()
        for path in self.folder.iterdir():
            path.unlink()
        for name, raw in self.original.items():
            (self.folder / name).write_bytes(raw)
        for name in (JOURNAL, ):
            if (self.app / name).exists():
                (self.app / name).unlink()
        if (self.app / ASIDE).is_dir():
            for path in (self.app / ASIDE).iterdir():
                if path.is_dir() and not path.is_symlink():
                    path.rmdir()
                else:
                    path.unlink()

    def test_a_transient_lock_on_a_kept_copy_is_retried_and_the_rollback_goes_ahead(self):
        self.abort()
        self.close()
        self.unlock()
        self.kept_copy_fault(OSError(errno.EBUSY, 'busy'), times=2)       # the bounded Windows policy rides over a short hold
        forget_process_state()
        workers = self.offline_workers()
        self.assertEqual(self.reads, 2)
        self.assertEqual(listing(self.folder), self.original)
        self.assertEqual(workers.startup_history['status'], 'history-restored')
        self.assertFalse(self.journal().exists())

    def test_the_errno_only_windows_sharing_violation_is_retried_too(self):
        self.abort()
        self.close()
        self.unlock()
        self.kept_copy_fault(PermissionError(errno.EACCES, 'sharing'), times=2)
        forget_process_state()
        with mock.patch.object(transient, 'WINDOWS', True):
            self.offline_workers()
        self.assertEqual(listing(self.folder), self.original)

    def test_a_kept_copy_that_is_genuinely_missing_is_lost_the_rest_is_restored_and_the_journal_rewritten(self):
        self.abort()
        self.close()
        self.copy_of('MissionT04.sav').unlink()
        forget_process_state()
        self.unlock()
        workers = self.offline_workers()
        self.assertIn('MissionT04.sav', workers.startup_history['detail'])
        self.assertIn('cannot be put back', workers.startup_history['detail'])
        self.assertEqual(listing(self.folder), {k: v for k, v in self.original.items() if k != 'MissionT04.sav'})
        self.assertFalse(self.journal().exists())

    def test_a_kept_copy_with_other_content_is_lost_never_trusted_and_never_deleted(self):
        self.abort()
        self.close()
        self.copy_of('MissionT04.sav').write_bytes(b'TAMPERED')
        forget_process_state()
        self.unlock()
        workers = self.offline_workers()
        self.assertIn('MissionT04.sav', workers.startup_history['detail'])
        self.assertIn('cannot be put back', workers.startup_history['detail'])
        self.assertNotIn('MissionT04.sav', listing(self.folder))          # the wrong bytes are not put in the cache ...
        self.assertEqual(self.copy_of('MissionT04.sav').read_bytes(), b'TAMPERED')        # ... and the copy stays where it is
        self.assertEqual({k: v for k, v in listing(self.folder).items()}, {k: v for k, v in self.original.items() if k != 'MissionT04.sav'})
        self.assertFalse(self.journal().exists())

    def test_a_lock_on_the_journal_is_retried_then_reported_pending_with_the_journal_unchanged(self):
        self.abort()
        self.close()
        self.unlock()
        self.fault = [lambda path: path.name == 'unfinished-rollback.json', OSError(errno.EBUSY, 'busy'), 2]
        forget_process_state()
        self.offline_workers()
        self.assertEqual(self.reads, 2)
        self.assertEqual(listing(self.folder), self.original)             # two short holds are ridden over
        self.tearDown_state()
        self.abort()
        self.close()
        self.unlock()
        journal = self.journal().read_bytes()
        self.fault = [lambda path: path.name == 'unfinished-rollback.json', OSError(errno.EBUSY, 'busy'), None]
        forget_process_state()
        workers = self.offline_workers()
        self.assertEqual(workers.startup_history['status'], 'history-unsettled')
        self.assertEqual(self.journal().read_bytes(), journal)
        self.fault = None
        forget_process_state()
        self.offline_workers()
        self.assertEqual(listing(self.folder), self.original)

    def test_a_lock_on_the_live_member_at_restore_keeps_the_record_and_is_retried(self):
        self.abort()
        self.close()
        self.unlock()
        live = lambda path: path.parent.name == '$$current$$' and path.name == 'bunker02.sav'
        self.fault = [live, OSError(errno.EBUSY, 'busy'), None]
        forget_process_state()
        workers = self.offline_workers()
        self.assertEqual(workers.startup_history['status'], 'history-unsettled')
        self.assertTrue(self.journal().is_file())
        self.assertTrue(host._UNSETTLED)                                  # kept for the next try, not dropped as "rewritten by someone else"
        self.fault = None
        forget_process_state()
        self.offline_workers()
        self.assertEqual(listing(self.folder), self.original)
        self.assertFalse(self.journal().exists())

    def test_a_short_hold_on_the_live_member_is_ridden_over_at_restore(self):
        self.abort()
        self.removed_and_put_back_by_someone()
        self.close()
        self.unlock()
        # random.sav is the member the aborted staging could not remove: it is there, holding what it held before.  A scanner holds it for two reads.
        self.fault = [lambda path: path.parent.name == '$$current$$' and path.name == 'random.sav', OSError(errno.EBUSY, 'busy'), 2]
        forget_process_state()
        workers = self.offline_workers()
        self.assertEqual(self.reads, 2)
        self.assertEqual(workers.startup_history['status'], 'history-restored')
        self.assertEqual(listing(self.folder), self.original)

    def test_a_hold_followed_by_an_absence_on_the_live_member_is_pending_until_a_clean_sequence(self):
        """rc7 invariant: instability anywhere in a sequence makes a later "missing" pending, not a stable negative (the staging removed bunker02.sav: it really is absent)."""
        self.abort()
        self.close()
        self.unlock()
        self.fault = [lambda path: path.parent.name == '$$current$$' and path.name == 'bunker02.sav', OSError(errno.EBUSY, 'busy'), 2]
        forget_process_state()
        workers = self.offline_workers()
        self.assertEqual(workers.startup_history['status'], 'history-unsettled')
        self.assertIn('bunker02.sav', workers.startup_history['files'])
        self.assertIn(b'bunker02.sav', self.journal().read_bytes())      # the member that could not be settled stays in the journal (the others were put back)
        self.assertNotIn('bunker02.sav', listing(self.folder))
        forget_process_state()                                            # the next start: a sequence of its own, with nothing unstable in it
        self.assertEqual(self.offline_workers().startup_history['status'], 'history-restored')
        self.assertEqual(listing(self.folder), self.original)

    def test_an_unreadable_journal_that_cannot_be_moved_aside_is_left_in_place_without_a_crash(self):
        (self.app / 'core/user/alpha02-continuation').mkdir(parents=True)
        self.journal().write_bytes(b'{not json')

        def replace(real):
            def move(source, target, *args):
                if str(target).endswith('.unreadable'):
                    raise PermissionError(errno.EACCES, 'locked')
                return real(source, target, *args)
            return move
        with moving(replace):
            workers = self.offline_workers()
        self.assertIn('left in place', workers.startup_history['detail'])
        self.assertEqual(self.journal().read_bytes(), b'{not json')
        self.assertTrue(self.stage())

    def test_the_move_of_an_unreadable_journal_is_retried_under_the_transient_policy(self):
        (self.app / 'core/user/alpha02-continuation').mkdir(parents=True)
        self.journal().write_bytes(b'{not json')
        calls = []

        def replace(real):
            def move(source, target, *args):
                if str(target).endswith('.unreadable') and len(calls) < 2:
                    calls.append(1)
                    raise OSError(errno.EBUSY, 'busy')
                return real(source, target, *args)
            return move
        with moving(replace):
            workers = self.offline_workers()
        self.assertEqual(len(calls), 2)
        self.assertFalse(self.journal().exists())
        self.assertEqual(self.journal().with_name('unfinished-rollback.json.unreadable').read_bytes(), b'{not json')
        self.assertIn('kept as', workers.startup_history['detail'])

    # -- Sol round 4 finding 5: an unstable read is not a wrong copy -----------------------------------------------------------------------------------------
    def copy_predicate(self):
        return lambda path: path.parent.name == 'set-aside' and path.name.endswith('-MissionT04.sav')

    def test_an_unstable_read_of_a_kept_copy_is_pending_the_journal_is_kept_and_the_member_is_restored_later(self):
        """Sol's injection: ``Saved input changed while reading`` on the valid copy dropped the only journal entry; a later stable read had nothing to restore."""
        for which in ('unstable_after', 'unstable_open'):
            with self.subTest(which=which):
                self.tearDown_state()
                self.abort()
                self.close()
                self.unlock()
                journal = self.journal().read_bytes()
                setattr(self, which, [self.copy_predicate(), None])
                forget_process_state()
                workers = self.offline_workers()
                update = workers.startup_history
                self.assertEqual((update['status'], update['files']), ('history-unsettled', ['MissionT04.sav']))
                self.assertIn(str(self.copy_of('MissionT04.sav')), update['detail'])
                self.assertGreaterEqual(self.reads, 6)                    # retried within the bounded policy first
                self.assertEqual(self.journal().read_bytes(), journal)    # byte-identical
                self.assertFalse(host._UNSETTLED)
                self.assertNotIn('MissionT04.sav', listing(self.folder))
                with self.assertRaises(OSError):
                    self.stage()                                          # no Load over an unknown rollback state
                self.assertEqual(self.journal().read_bytes(), journal)
                setattr(self, which, None)                                # the read is stable again
                forget_process_state()
                self.offline_workers()
                self.assertEqual(listing(self.folder), self.original)     # rc4: the entry was gone, MissionT04.sav stayed absent
                self.assertFalse(self.journal().exists())

    def test_a_read_that_is_unstable_for_a_moment_is_retried_and_the_rollback_goes_ahead(self):
        for which in ('unstable_after', 'unstable_open'):
            with self.subTest(which=which):
                self.tearDown_state()
                self.reads = 0
                self.abort()
                self.close()
                self.unlock()
                setattr(self, which, [self.copy_predicate(), 2])
                forget_process_state()
                workers = self.offline_workers()
                self.assertEqual(self.reads, 2)
                self.assertEqual(workers.startup_history['status'], 'history-restored')
                self.assertEqual(listing(self.folder), self.original)

    def test_an_unstable_read_of_the_live_member_at_restore_keeps_the_record(self):
        """The same distinction in ``undo``: an unstable read of the live member said nothing, it must not read as "rewritten by someone else" and drop the member."""
        self.abort()
        self.removed_and_put_back_by_someone()
        self.close()
        self.unlock()
        journal = self.journal().read_bytes()
        self.unstable_after = [lambda path: path.parent.name == '$$current$$' and path.name == 'random.sav', None]
        forget_process_state()
        workers = self.offline_workers()
        self.assertEqual(workers.startup_history['status'], 'history-unsettled')
        self.assertTrue(host._UNSETTLED)
        self.assertTrue(self.journal().is_file())
        self.unstable_after = None
        forget_process_state()
        self.offline_workers()
        self.assertEqual(listing(self.folder), self.original)
        self.assertFalse(self.journal().exists())
        self.assertTrue(journal)

    def test_a_stable_copy_of_the_wrong_type_or_size_is_still_lost(self):
        for kind in ('directory', 'symlink', 'empty'):
            with self.subTest(kind=kind):
                self.tearDown_state()
                self.abort()
                self.close()
                copy = self.copy_of('MissionT04.sav')
                copy.unlink()
                if kind == 'directory':
                    copy.mkdir()
                elif kind == 'symlink':
                    copy.symlink_to(self.folder / 'random.sav')
                else:
                    copy.write_bytes(b'')
                forget_process_state()
                self.unlock()
                workers = self.offline_workers()
                self.assertIn('MissionT04.sav', workers.startup_history['detail'])
                self.assertIn('cannot be put back', workers.startup_history['detail'])
                self.assertEqual(listing(self.folder), {k: v for k, v in self.original.items() if k != 'MissionT04.sav'})
                self.assertFalse(self.journal().exists())             # nothing left that could still be done; the others were restored
                self.assertTrue(copy.exists() or copy.is_symlink())   # the odd file is left where it is

    def test_read_names_an_unstable_read_by_its_type_not_its_message(self):
        file = Path(self.temporary.name) / 'one.sav'
        file.write_bytes(b'content')
        self.assertEqual(host._read(file, 100)[0], b'content')
        empty = Path(self.temporary.name) / 'empty.sav'
        empty.write_bytes(b'')
        for case, expected in (('empty', ValueError), ('too big', ValueError), ('directory', ValueError)):
            target = {'empty': empty, 'too big': file, 'directory': Path(self.temporary.name)}[case]
            with self.assertRaises(expected) as caught:
                host._read(target, 3 if case == 'too big' else 100)
            self.assertNotIsInstance(caught.exception, host.UnstableRead, case)       # a confirmed wrong type or size is a plain ValueError
        for which in ('unstable_open', 'unstable_after'):
            setattr(self, which, [lambda path: path == file, None])
            with self.assertRaises(host.UnstableRead):
                host._read(file, 100)
            self.assertIsInstance(host.UnstableRead('x'), ValueError)     # existing callers that catch ValueError keep working
            setattr(self, which, None)

    # -- Sol round 5 finding 2: an unstable OPEN is not a wrong or an absent file -----------------------------------------------------------------------------
    def live_predicate(self, name):
        return lambda path: path.parent.name == '$$current$$' and path.name == name

    def test_an_unstable_open_of_a_kept_copy_is_pending_the_journal_is_kept_and_the_member_is_restored_later(self):
        """A valid copy that is briefly zero-length at the open, or vanishes between the path check and the open: rc5 took one attempt and dropped the only entry."""
        for which in ('zero_open', 'vanish_open'):
            with self.subTest(which=which):
                self.tearDown_state()
                self.reads = 0
                self.abort()
                self.close()
                self.unlock()
                journal = self.journal().read_bytes()
                setattr(self, which, [self.copy_predicate(), None, None])
                forget_process_state()
                workers = self.offline_workers()
                update = workers.startup_history
                self.assertEqual((update['status'], update['files']), ('history-unsettled', ['MissionT04.sav']))
                self.assertIn(str(self.copy_of('MissionT04.sav')), update['detail'])
                self.assertGreaterEqual(self.reads, 6)                    # the bounded policy, not one attempt
                self.assertEqual(self.journal().read_bytes(), journal)
                self.assertFalse(host._UNSETTLED)
                with self.assertRaises(OSError):
                    self.stage()
                setattr(self, which, None)
                forget_process_state()
                self.offline_workers()
                self.assertEqual(listing(self.folder), self.original)
                self.assertFalse(self.journal().exists())

    def test_an_unstable_open_of_the_live_member_keeps_the_record_and_the_original_is_restored_later(self):
        """The live member of a REPLACED cache (its content decides whether the member is still the staged one): an unstable open must not read as rewritten or wrong."""
        for which in ('zero_open', 'vanish_open'):
            with self.subTest(which=which):
                self.tearDown_state()
                self.reads = 0
                staged = host.StagedHistory(self.app)
                staged.replace('bunker02.sav', b'SELECTED')
                setattr(self, which, [self.live_predicate('bunker02.sav'), None, None])
                with self.assertRaises(OSError):
                    staged.undo()                                         # rc5: returned quietly, "kept", and dropped the record
                self.assertGreaterEqual(self.reads, 6)
                self.assertTrue(host._UNSETTLED)
                self.assertTrue(self.journal().is_file())
                self.assertEqual((self.folder / 'bunker02.sav').read_bytes(), b'SELECTED')
                forget_process_state()
                workers = self.offline_workers()                          # still unstable at the next start: reported, nothing dropped
                self.assertEqual(workers.startup_history['status'], 'history-unsettled')
                self.assertTrue(self.journal().is_file())
                setattr(self, which, None)
                forget_process_state()
                self.offline_workers()
                self.assertEqual(listing(self.folder), self.original)     # rc5: bunker02.sav stayed SELECTED
                self.assertFalse(self.journal().exists())

    def test_an_open_that_is_unstable_for_a_moment_is_retried_for_both_reads(self):
        for which in ('zero_open', 'vanish_open'):
            with self.subTest(which=which, read='kept copy'):
                self.tearDown_state()
                self.reads = 0
                self.abort()
                self.close()
                self.unlock()
                setattr(self, which, [self.copy_predicate(), 2, None])
                forget_process_state()
                workers = self.offline_workers()
                self.assertEqual(self.reads, 2)
                self.assertEqual(workers.startup_history['status'], 'history-restored')
                self.assertEqual(listing(self.folder), self.original)
            with self.subTest(which=which, read='live member'):
                self.tearDown_state()
                self.reads = 0
                staged = host.StagedHistory(self.app)
                staged.replace('bunker02.sav', b'SELECTED')
                setattr(self, which, [self.live_predicate('bunker02.sav'), 2, None])
                self.assertEqual(staged.undo(), [])
                self.assertEqual(self.reads, 2)
                self.assertEqual(listing(self.folder), self.original)

    def test_a_copy_that_vanished_under_the_open_is_pending_and_lost_only_by_a_clean_later_sequence(self):
        """Sol round 6: the first open fails after the path check and the file is really gone.  The retry's path check then finds it absent, but the sequence had already
        moved, so it is pending (journal untouched, nothing dropped); the next start's sequence has nothing unstable in it and finds the copy stably absent: lost."""
        self.abort()
        self.close()
        self.unlock()
        copy = self.copy_of('MissionT04.sav')
        self.vanish_open = [self.copy_predicate(), 1, copy.unlink]        # the first open fails and the file is really gone ...
        forget_process_state()
        journal = self.journal().read_bytes()
        workers = self.offline_workers()
        self.assertEqual(self.reads, 1)
        self.assertEqual(workers.startup_history['status'], 'history-unsettled')      # ... the retry's absence is not a stable negative
        self.assertEqual(self.journal().read_bytes(), journal)
        self.assertFalse(host._UNSETTLED)
        forget_process_state()
        workers = self.offline_workers()                                  # the next start: the copy is stably absent
        self.assertIn('MissionT04.sav', workers.startup_history['detail'])
        self.assertIn('cannot be put back', workers.startup_history['detail'])
        self.assertEqual(listing(self.folder), {k: v for k, v in self.original.items() if k != 'MissionT04.sav'})
        self.assertFalse(self.journal().exists())

    def test_read_classifies_the_open_by_the_snapshots_not_by_the_size_alone(self):
        file = Path(self.temporary.name) / 'one.sav'
        file.write_bytes(b'content')
        self.zero_open = [lambda path: path == file, None, None]
        with self.assertRaises(host.UnstableRead) as caught:               # valid on the path, zero-length in the handle: the snapshots disagree
            host._read(file, 100)
        self.assertNotIsInstance(caught.exception, FileNotFoundError)
        self.zero_open = None
        self.vanish_open = [lambda path: path == file, None, None]
        with self.assertRaises(host.UnstableRead) as caught:               # there at the path check, gone at the open
            host._read(file, 100)
        self.assertIsInstance(caught.exception, FileNotFoundError)         # a caller that already handles a missing file still does
        self.assertIsInstance(caught.exception, ValueError)
        self.vanish_open = None
        with self.assertRaises(FileNotFoundError) as caught:               # really absent: the plain FileNotFoundError, not an unstable read
            host._read(Path(self.temporary.name) / 'absent.sav', 100)
        self.assertNotIsInstance(caught.exception, host.UnstableRead)
        stable_empty = Path(self.temporary.name) / 'empty.sav'
        stable_empty.write_bytes(b'')
        with self.assertRaises(ValueError) as caught:                      # wrong in both snapshots, identically: confirmed
            host._read(stable_empty, 100)
        self.assertNotIsInstance(caught.exception, host.UnstableRead)


if __name__ == '__main__':
    unittest.main()
