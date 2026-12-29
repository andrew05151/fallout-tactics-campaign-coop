"""Sol High round 6, finding 2 (rc7): the rollback's reads, by invariant and by an exhaustive injection matrix, not one sequence at a time.

The rollback of an aborted Load reads three kinds of file: the journal (``unfinished-rollback.json``), the kept copy of each member's previous content (``set-aside``) and the
live cache member itself.  Rounds 3 to 5 each fixed the one sequence Sol found on those reads and the next round found another.  The rule that closes the class:

    A destructive outcome needs a STABLE NEGATIVE.  The destructive outcomes are a journal entry dropped as lost (or a live member left alone as "rewritten by someone else"),
    the journal treated as absent and written over, and ``history-restored`` with the journal cleared.  A stable negative is ``ABSENCE_OBSERVATIONS`` (three) consecutive
    observations, spaced by the transient pause, that each found the object absent (a missing or not-a-directory first path check) or each found it wrong (zero-length, not
    a regular file, other content), of one kind, with NO instability anywhere in the sequence (no unstable open or read, no metadata change, no vanished-after-check, no
    transient error).  Any instability anywhere makes the outcome PENDING, even if a later observation says "missing": the journal stays byte-identical, nothing is registered
    or dropped, the Load is refused, and the next start or staging looks again.  And ``history-restored`` needs a read-back showing the member holds what was put back.

This module injects a scripted fault into every observation point of ``_read`` (the first path check, the open, the handle snapshots before and after the read, the final
path check) for each of the three files, over every pair of fault kinds and every repeat length, and asserts the invariant on every cell.  It names Sol's round-6 sequences,
and it injects at the write points (set-aside copy, journal, member restore, member removal).  It uses only syscall-level injection and the public entry points, so it can be
run against an earlier tree to show what that tree does wrong.
"""
import collections
import contextlib
import errno
import itertools
import json
import hashlib
import os
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'packaging/alpha02'))
from tools import campaign_load_host as host
from tools import campaign_transient_io as transient

CURRENT = 'core/user/$$current$$'
ASIDE = 'core/user/alpha02-continuation/set-aside'
JOURNAL = 'core/user/alpha02-continuation/unfinished-rollback.json'
MEMBER, OTHER = 'mission02.sav', 'random.sav'
BEFORE, STAGED = b'ORIGINAL-MISSION-02', b'STAGED-BY-THE-ABORTED-LOAD'
OTHER_BEFORE, OTHER_STAGED = b'ORIGINAL-RANDOM', b'STAGED-RANDOM'
SOMEONE = b'REWRITTEN-BY-SOMEONE-ELSE-AFTER-THE-LOAD'
OBSERVATIONS = getattr(host, 'ABSENCE_OBSERVATIONS', 3)       # the tree under test says how many; an earlier tree has no such rule: the invariant's own minimum is two, three here
ATTEMPTS = transient.ATTEMPTS


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def forget_process_state():
    for name in ('_UNSETTLED', '_ADOPTED', '_JOURNALED', '_NOTES', '_LOOK_OWED', '_JOURNAL_ENTRIES', '_HELD'):
        getattr(host, name, {}).clear()


# -- the injected faults: one outcome per ``_read`` call of the target, made at one of the read's system calls ------------------------------------------------------------
#   name          where                                what the read finds
LIMIT = host.load.c.m.LIMIT
PAYLOAD_A, PAYLOAD_B = b'WRONG PAYLOAD A', b'ANOTHER WRONG PAYLOAD, B'
NEGATIVE = {                    # outcome -> (kind of negative, what is wrong): a wrong file is only the same negative while the evidence is the same
    'absent': ('absent', None),        # first path check: FileNotFoundError
    'notdir': ('notdir', None),        # first path check: NotADirectoryError (a parent of the path is not a directory)
    'zero': ('wrong', 'empty'),        # path check and handle both report a zero-length file (a stable empty file)
    'huge': ('wrong', 'huge'),         # path check and handle both report a file over the size limit
    'payload-a': ('wrong', 'a'),       # (kept copy only) the file really holds some other content ...
    'payload-b': ('wrong', 'b'),       # ... or yet another
}
PAYLOADS = ('payload-a', 'payload-b')
UNSTABLE = (
    'lstat-busy',               # first path check: a transient OSError
    'open-gone',                # open: FileNotFoundError after the path check succeeded (Sol rc6)
    'open-notdir',              # open: NotADirectoryError
    'open-busy',                # open: a transient OSError
    'open-sharing',             # open: the Windows sharing violation (a PermissionError carrying winerror 32)
    'fstat1-gone',              # handle snapshot before the read: FileNotFoundError
    'fstat1-meta',              # handle snapshot before the read: another modification time than the path check (replaced at the open)
    'fstat1-zero',              # handle snapshot before the read: a zero-length file while the path check says it has content (a transient empty file)
    'fstat2-gone',              # handle snapshot after the read: FileNotFoundError
    'fstat2-meta',              # handle snapshot after the read: metadata changed
    'check-gone',               # final path check: FileNotFoundError
    'check-notdir',             # final path check: NotADirectoryError (Sol rc6)
    'check-perm',               # final path check: PermissionError
    'check-busy',               # final path check: a transient OSError
    'check-meta',               # final path check: the path now names a different file
)
PENDING_AT_ONCE = ('open-perm',)      # a non-transient OSError at the open: raised at once, unchanged (pending for every caller)
OUTCOMES = ('ok',) + tuple(NEGATIVE) + UNSTABLE + PENDING_AT_ONCE
LIVE_OUTCOMES = tuple(outcome for outcome in OUTCOMES if outcome not in PAYLOADS)       # a payload rewrites the file: it means "other content" for a kept copy only


def altered(info, **changes):
    values = {name: getattr(info, name) for name in dir(info) if name.startswith('st_')}
    values.update(changes)
    return types.SimpleNamespace(**values)


def sequence_result(outcomes):
    """The invariant, as an oracle: what one observation sequence (one ``_observe``, at most ATTEMPTS reads) is entitled to conclude from these per-read outcomes: 'ok',
    'pending', or the kind of its stable negative ('absent', 'notdir', 'wrong')."""
    negatives, unstable = [], False
    for outcome in outcomes[:ATTEMPTS]:
        if outcome == 'ok':
            return 'ok'
        if outcome in PENDING_AT_ONCE and not transient.WINDOWS:       # a bare EACCES is transient on Windows only (``campaign_transient_io``)
            return 'pending'
        if outcome in NEGATIVE:
            negatives.append(NEGATIVE[outcome])
            unstable = unstable or len(set(negatives)) > 1
            if not unstable and len(negatives) >= OBSERVATIONS:
                return negatives[0][0]
        else:
            unstable = True
    return 'pending'


STABLE = ('absent', 'notdir', 'wrong')


def script_outcomes(script, tail):
    return (list(script) + [tail] * ATTEMPTS)[:ATTEMPTS * 3]


def clean(outcomes):
    """A sequence that met nothing at all: its first observation succeeded."""
    return outcomes[0] == 'ok'


def scripts(vocabulary=LIVE_OUTCOMES):
    """Every fault kind alone (repeated 1, 2, 3, 5, 6 times and for ever), and every ordered pair (the first once, the second once, twice, and for ever)."""
    cells = []
    for outcome in vocabulary[1:]:
        for count in (1, 2, 3, 5, 6):
            cells.append(((outcome,) * count, 'ok'))
        cells.append(((), outcome))
    for first, second in itertools.product(vocabulary[1:], repeat=2):
        if first == second:
            continue
        for count in (1, 2):
            cells.append(((first,) + (second,) * count, 'ok'))
        cells.append(((first,), second))
    return cells


class Fixture:
    """An app folder as an earlier launcher process left it: one aborted record (MEMBER, previous content kept in set-aside, the staged content still in the folder)."""
    def __init__(self, root, live=STAGED, added=False):
        self.app = Path(root) / 'app'
        (self.app / CURRENT).mkdir(parents=True)
        (self.app / ASIDE).mkdir(parents=True)
        self.name = OTHER if added else MEMBER
        (self.live(self.name)).write_bytes(live if not added else OTHER_STAGED)
        (self.app / ASIDE / (sha(BEFORE)[:16] + '-' + MEMBER)).write_bytes(BEFORE)
        document = [[dict(name=OTHER, before=None, after=sha(OTHER_STAGED))]] if added else [[dict(name=MEMBER, before=sha(BEFORE), after=sha(STAGED))]]
        self.journal_path = self.app / JOURNAL
        self.journal_path.write_bytes(json.dumps(dict(version=1, records=document), sort_keys=True, separators=(',', ':')).encode('ascii'))
        self.initial_journal = self.journal_path.read_bytes()
        self.copy_path = self.app / ASIDE / (sha(BEFORE)[:16] + '-' + MEMBER)

    def live(self, name):
        return self.app / CURRENT / name

    def journal(self):
        return json.loads(self.journal_path.read_text()) if self.journal_path.is_file() else None

    def journal_names(self):
        document = self.journal()
        return sorted(entry['name'] for record in (document or {}).get('records', ()) for entry in record)


class Injector:
    """Scripted faults at the system calls ``_read`` makes for ONE path.  The n-th read of that path (after ``skip`` clean ones, or once ``after()`` holds) gets the n-th outcome of the
    script, then the tail for ever.  ``mutations={n: callable}`` runs after the n-th scripted read returns (a concurrent writer: the file changes between that read and whatever the
    caller does next).  ``restore`` (kept copies) is the content the file must hold when the outcome is not a payload.  Everything else is the real filesystem."""
    def __init__(self):
        self.target = None
        self.script, self.tail, self.skip, self.after, self.mutations, self.restore = (), 'ok', 0, None, {}, None
        self.reads = 0
        self.scripted = 0
        self.current = 'ok'
        self.lstats = 0
        self.fstats = 0
        self.fds = set()

    def arm(self, target, script, tail, skip=0, after=None, mutations=None, restore=None):
        self.target, self.script, self.tail, self.skip, self.after = Path(target), tuple(script), tail, skip, after
        self.mutations, self.restore = dict(mutations or {}), restore
        self.reads = self.scripted = 0

    def disarm(self):
        self.target = None

    def outcome(self):
        """The outcome of the read that is starting (None while the script has not started: the real file)."""
        if self.after is not None and self.scripted == 0 and not self.after():
            return None
        n = self.scripted - self.skip
        self.scripted += 1
        if n < 0:
            return 'ok'
        return self.script[n] if n < len(self.script) else self.tail

    # -- the patched calls --
    def read(self, real):
        def read(path, limit):
            if self.target is not None and Path(path) == self.target:
                self.reads += 1
                outcome = self.outcome()
                index = self.scripted - 1 - self.skip
                self.current = outcome or 'ok'
                self.lstats = self.fstats = 0
                self.fds = set()
                if self.restore is not None and outcome is not None:
                    want = {'payload-a': PAYLOAD_A, 'payload-b': PAYLOAD_B}.get(self.current, self.restore)
                    if not Path(path).is_file() or Path(path).read_bytes() != want:
                        Path(path).write_bytes(want)
                try:
                    return real(path, limit)
                finally:
                    self.current = 'ok'
                    if outcome is not None and index in self.mutations:
                        self.mutations.pop(index)()
            return real(path, limit)
        return read

    def active(self, path):
        return self.target is not None and self.current != 'ok' and Path(path) == self.target

    def lstat(self, real):
        def lstat(path, *args, **kwargs):
            if not self.active(path):
                return real(path, *args, **kwargs)
            self.lstats += 1
            outcome = self.current
            if self.lstats == 1:                      # the first path check: these fail whether or not the real file is there
                if outcome == 'absent':
                    raise FileNotFoundError(errno.ENOENT, 'injected', str(path))
                if outcome == 'notdir':
                    raise NotADirectoryError(errno.ENOTDIR, 'injected', str(path))
                if outcome == 'lstat-busy':
                    raise OSError(errno.EBUSY, 'injected')
            info = real(path, *args, **kwargs)
            if self.lstats == 1:
                if outcome == 'zero':
                    return altered(info, st_size=0)
                if outcome == 'huge':
                    return altered(info, st_size=LIMIT + 1)
            else:
                if outcome == 'check-gone':
                    raise FileNotFoundError(errno.ENOENT, 'injected', str(path))
                if outcome == 'check-notdir':
                    raise NotADirectoryError(errno.ENOTDIR, 'injected', str(path))
                if outcome == 'check-perm':
                    raise PermissionError(errno.EACCES, 'injected')
                if outcome == 'check-busy':
                    raise OSError(errno.EBUSY, 'injected')
                if outcome == 'check-meta':
                    return altered(info, st_mtime_ns=info.st_mtime_ns + 7, st_ctime_ns=info.st_ctime_ns + 7)
            return info
        return lstat

    def open(self, real):
        def os_open(path, *args, **kwargs):
            if self.active(path):
                outcome = self.current
                if outcome == 'open-gone':
                    raise FileNotFoundError(errno.ENOENT, 'injected', str(path))
                if outcome == 'open-notdir':
                    raise NotADirectoryError(errno.ENOTDIR, 'injected', str(path))
                if outcome == 'open-busy':
                    raise OSError(errno.EBUSY, 'injected')
                if outcome == 'open-sharing':
                    error = PermissionError(errno.EACCES, 'injected')
                    error.winerror = 32
                    raise error
                if outcome == 'open-perm':
                    raise PermissionError(errno.EACCES, 'injected')
            fd = real(path, *args, **kwargs)
            if self.target is not None and Path(path) == self.target:
                self.fds.add(fd)
            return fd
        return os_open

    def fstat(self, real):
        def fstat(fd):
            info = real(fd)
            if fd not in self.fds or self.current == 'ok':
                return info
            self.fstats += 1
            outcome = self.current
            if self.fstats == 1:
                if outcome == 'fstat1-gone':
                    raise FileNotFoundError(errno.ENOENT, 'injected')
                if outcome == 'fstat1-meta':
                    return altered(info, st_mtime_ns=info.st_mtime_ns + 7)
                if outcome in ('fstat1-zero', 'zero'):
                    return altered(info, st_size=0)
                if outcome == 'huge':
                    return altered(info, st_size=LIMIT + 1)
            elif self.fstats == 2:
                if outcome == 'fstat2-gone':
                    raise FileNotFoundError(errno.ENOENT, 'injected')
                if outcome == 'fstat2-meta':
                    return altered(info, st_mtime_ns=info.st_mtime_ns + 7)
            return info
        return fstat


class Matrix(unittest.TestCase):
    def setUp(self):
        forget_process_state()
        self.addCleanup(forget_process_state)
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.injector = injector = Injector()
        self.slept = 0

        self.on_sleep = None

        def sleep(seconds):
            self.slept += 1
            if self.on_sleep is not None:
                self.on_sleep(self.slept)
        for patch in (mock.patch.object(host, '_read', injector.read(host._read)), mock.patch.object(Path, 'lstat', injector.lstat(Path.lstat)),
                      mock.patch.object(os, 'open', injector.open(os.open)), mock.patch.object(os, 'fstat', injector.fstat(os.fstat)),
                      mock.patch('time.sleep', sleep)):
            patch.start()
            self.addCleanup(patch.stop)
        self.cell = 0

    def fresh(self, **kwargs):
        self.cell += 1
        root = Path(self.temporary.name) / ('cell%d' % self.cell)
        fixture = Fixture(root, **kwargs)
        forget_process_state()
        return fixture

    # -- invariant checks shared by every flow -----------------------------------------------------------------------------------------------------------------------
    def claims_restored(self, fixture, report, journal_may_lie=False):
        """Invariant 4: ``history-restored`` only when the member reads back as what was put back, AND the journal is gone (Sol rc7: the check used to look at the member only).
        ``journal_may_lie``: the injection told the code the journal was absent, and it really is still there."""
        problems = []
        if report and report.get('status') == 'history-restored':
            if fixture.journal_path.exists() and not journal_may_lie:
                problems.append('history-restored but the journal is still on disk')
            for name in report.get('files', ()):
                expected = BEFORE if name == MEMBER else None
                path = fixture.live(name)
                if (path.read_bytes() if path.is_file() else None) != expected:
                    problems.append('history-restored but %s does not hold the previous content' % name)
        return problems

    def classify_copy(self, fixture, report):
        member = fixture.live(MEMBER).read_bytes() if fixture.live(MEMBER).is_file() else None
        detail = (report or {}).get('detail', '')
        status = (report or {}).get('status')
        if status == 'history-restored' and member == BEFORE and not fixture.journal_path.exists():
            return 'restored'
        if status == 'history-journal-note' and 'cannot be put back' in detail and member == STAGED and MEMBER not in fixture.journal_names():
            return 'lost'
        if status == 'history-unsettled' and fixture.journal_path.read_bytes() == fixture.initial_journal and member == STAGED and not host._UNSETTLED:
            return 'pending'
        return 'other: %r journal=%s member=%r' % (report, fixture.journal_names(), member)

    def classify_member(self, fixture, report):
        member = fixture.live(MEMBER).read_bytes() if fixture.live(MEMBER).is_file() else None
        status = (report or {}).get('status')
        if status == 'history-restored' and (report or {}).get('kept') == [MEMBER] and member == STAGED and not fixture.journal_path.exists():
            return 'kept'
        if status == 'history-restored' and member == BEFORE and not fixture.journal_path.exists() and not (report or {}).get('kept'):
            return 'restored'
        if status == 'history-unsettled' and MEMBER in fixture.journal_names() and member in (STAGED, BEFORE):
            return 'pending'
        return 'other: %r journal=%s member=%r' % (report, fixture.journal_names(), member)

    # -- one cell of each flow ---------------------------------------------------------------------------------------------------------------------------------------
    def run_copy(self, script, tail):
        fixture = self.fresh()
        self.injector.arm(fixture.copy_path, script, tail, restore=BEFORE)
        report = host.settle_report(fixture.app)
        return fixture, report, self.classify_copy(fixture, report)

    def run_member(self, script, tail, phase=0):
        fixture = self.fresh()
        self.injector.arm(fixture.live(MEMBER), script, tail, skip=phase)
        report = host.settle_report(fixture.app)
        return fixture, report, self.classify_member(fixture, report)

    def run_journal(self, script, tail, quiet=True):
        """The journal is read at the start; a later aborted staging in the same process then fails to put OTHER back and journals it.  Whatever the first read concluded,
        the journal on disk must never lose MEMBER's entry unless MEMBER was put back, and a clean later start must finish the work.  ``quiet``: the later staging happens
        when the faults are over (the injector is disarmed after the first read); otherwise the same script goes on."""
        fixture = self.fresh()
        fixture.live(OTHER).write_bytes(OTHER_STAGED)
        self.injector.arm(fixture.journal_path, script, tail)
        report = host.settle_report(fixture.app)
        member_done = fixture.live(MEMBER).read_bytes() == BEFORE
        if quiet:
            self.injector.disarm()
        staged = host.StagedHistory(fixture.app)
        staged.before[OTHER], staged.after[OTHER] = OTHER_BEFORE, OTHER_STAGED
        real_replace = host._replace

        def locked(root, name, raw):
            if Path(name).name == OTHER and 'set-aside' not in name:
                raise PermissionError(errno.EACCES, 'locked', name)
            return real_replace(root, name, raw)
        with mock.patch.object(host, '_replace', locked):
            with self.assertRaises(OSError):
                staged.undo()
        names = fixture.journal_names()
        journal = fixture.journal_path.read_bytes() if fixture.journal_path.is_file() else None
        self.injector.disarm()
        forget_process_state()
        final = host.settle_report(fixture.app)
        converged = fixture.live(MEMBER).read_bytes() == BEFORE
        return fixture, report, dict(member_done=member_done, names=names, final=final, converged=converged, journal=journal)

    def classify_other(self, fixture, report):
        member = fixture.live(MEMBER).read_bytes() if fixture.live(MEMBER).is_file() else None
        status = (report or {}).get('status')
        if status == 'history-restored' and (report or {}).get('kept') == [MEMBER] and member == SOMEONE and not fixture.journal_path.exists():
            return 'kept'
        if status == 'history-unsettled' and MEMBER in fixture.journal_names() and member == SOMEONE:
            return 'pending'
        return 'other: %r journal=%s member=%r' % (report, fixture.journal_names(), member)

    def run_other(self, script, tail, phase=0):
        """The member holds other content than the aborted Load left (someone rewrote it).  Dropping its entry as "kept" needs a classification AND a confirmation that each met
        nothing unstable (Sol rc7 finding 4b).  ``phase`` 0 scripts the classifying read, 1 the confirming read."""
        fixture = self.fresh(live=SOMEONE)
        self.injector.arm(fixture.live(MEMBER), script, tail, skip=phase)
        report = host.settle_report(fixture.app)
        return fixture, report, self.classify_other(fixture, report)

    def run_cleanup(self, script, tail):
        """The member is put back and read back; the journal's cleanup read (the first journal read once the member holds BEFORE again) is scripted.  Sol rc7 finding 5."""
        fixture = self.fresh()
        member = fixture.live(MEMBER)
        self.injector.arm(fixture.journal_path, script, tail, after=lambda: member.is_file() and member.read_bytes() == BEFORE)
        report = host.settle_report(fixture.app)
        state = dict(journal=fixture.journal_path.exists(), member=member.read_bytes() if member.is_file() else None, owed=bool(host._JOURNALED))
        return fixture, report, state

    def later_load_is_not_replayed(self, fixture):
        """A later admitted Load put the staged bytes there again; a fresh launcher must not roll that back with the old journal."""
        self.injector.disarm()
        fixture.live(MEMBER).write_bytes(STAGED)
        forget_process_state()
        report = host.settle_report(fixture.app)
        return report is None and fixture.live(MEMBER).read_bytes() == STAGED and not fixture.journal_path.exists()

    MUTATIONS = {
        'rewrite-same-size': lambda path: path.write_bytes(b'Y' * len(path.read_bytes())),
        'rewrite-longer': lambda path: path.write_bytes(b'A LONGER REWRITE ' + path.read_bytes()),
        'touch': lambda path: os.utime(path, ns=(path.stat().st_atime_ns, path.stat().st_mtime_ns + 5 * 10 ** 9)),
        'replace-same-bytes': lambda path: (path.with_name('.swap').write_bytes(path.read_bytes()), os.replace(path.with_name('.swap'), path)),
        'delete': lambda path: path.unlink(),
        'delete-recreate-same': lambda path: (lambda raw: (path.unlink(), path.write_bytes(raw)))(path.read_bytes()),
    }

    def run_toctou(self, mutation, added=False):
        """A concurrent writer changes the member between the classifying read and the write (Sol rc7 finding 3).  Nothing may be replaced or removed on the strength of the
        earlier read; the member is left as the writer left it and the entry stays."""
        fixture = self.fresh(added=added)
        path = fixture.live(fixture.name)
        mutations = {} if mutation is None else {0: (lambda: self.MUTATIONS[mutation](path))}
        self.injector.arm(path, (), 'ok', mutations=mutations)
        report = host.settle_report(fixture.app)
        state = dict(member=path.read_bytes() if path.is_file() else None, journal=fixture.journal_names(), owed=bool(host._JOURNALED))
        return fixture, report, state

    def run_carry(self, script, tail):
        """``prefetch`` then ``replace`` of a member that is not there, with the reads of the member scripted (a hold among the misses).  What the batch saw is carried: the capture
        makes no new observation, and a staging whose member was not steadily observed absent is refused with the folder untouched (Sol rc7 finding 2)."""
        self.cell += 1
        root = Path(self.temporary.name) / ('carry%d' % self.cell)
        (root / CURRENT).mkdir(parents=True)
        target = root / CURRENT / MEMBER
        self.injector.arm(target, script, tail)
        staged = host.StagedHistory(root)
        staged.prefetch([MEMBER])
        reads = self.injector.reads
        try:
            with mock.patch.object(host, '_installed', lambda path, raw: None):          # (rc15) R-D's read-back of the written member is not a capture: it has its own tests (findings_rc15)
                staged.replace(MEMBER, b'NEW')
            raised = None
        except OSError as error:
            raised = error
        return dict(raised=raised, reads_after_prefetch=reads, reads_after_replace=self.injector.reads, before=dict(staged.before),
                    file=target.read_bytes() if target.is_file() else None)

    # -- the sweeps --------------------------------------------------------------------------------------------------------------------------------------------------
    def sweep(self, label, run, expect, cells=None):
        violations, counts = [], collections.Counter()
        cells = cells if cells is not None else scripts()
        for script, tail in cells:
            result = sequence_result(script_outcomes(script, tail))
            fixture, report, observed = run(script, tail)
            wanted = expect(result)
            extra = self.claims_restored(fixture, report)
            counts[result] += 1
            if observed != wanted or extra:
                violations.append('%s script=%s tail=%s oracle=%s: got %s%s' % (label, list(script), tail, result, observed, ' ' + '; '.join(extra) if extra else ''))
        self.assertEqual(violations, [], '%d of %d cells violate the invariant (first 25):\n' % (len(violations), len(cells)) + '\n'.join(violations[:25]))
        return counts

    def test_the_kept_copy_matrix(self):
        """Every fault sequence over the kept copy: put back when it reads, lost ONLY on a stable negative, otherwise pending with the journal byte-identical."""
        counts = self.sweep('copy', self.run_copy, {'ok': 'restored', 'absent': 'lost', 'notdir': 'lost', 'wrong': 'lost', 'pending': 'pending'}.get, cells=scripts(OUTCOMES))
        self.assertGreater(sum(counts.values()), 500)
        self.assertTrue(counts['absent'] and counts['notdir'] and counts['wrong'] and counts['pending'] and counts['ok'])

    def test_the_live_member_matrix(self):
        """Every fault sequence over the live member's first read: put back when it reads, "rewritten by someone else" ONLY on a stable negative (absent or wrong; a parent
        that is not a directory is a structure problem and stays pending), otherwise pending."""
        counts = self.sweep('member', self.run_member, {'ok': 'restored', 'absent': 'kept', 'wrong': 'kept', 'notdir': 'pending', 'pending': 'pending'}.get)
        self.assertTrue(counts['absent'] and counts['wrong'] and counts['pending'] and counts['ok'])

    def test_the_revalidation_and_read_back_matrices(self):
        """Every fault sequence over the member's SECOND read (the revalidation just before the write) and THIRD read (the read-back after it): the write happens only if the
        revalidation read the same file; restored only when the read-back reads back as what was put back; else pending, journal kept."""
        for phase in (1, 2):
            def run(script, tail, phase=phase):
                return self.run_member(script, tail, phase=phase)
            self.sweep('read %d' % (phase + 1), run, {'ok': 'restored', 'absent': 'pending', 'notdir': 'pending', 'wrong': 'pending', 'pending': 'pending'}.get)

    def test_the_journal_matrix(self):
        """Every fault sequence over the journal's read, the later staging happening once the faults are over: the journal is never written over while unread (the original
        record is still in it or already put back), and a clean later start finishes the work.  A stable negative (the journal looked absent on every observation) is
        indistinguishable from no journal and needs no such promise; a journal that is stably wrong (empty, not a regular file, too big: three consistent looks) is moved aside
        as ``.unreadable`` and reported (rc9, Red-team F6), so no promise about its records either, only that nothing is lost silently."""
        violations, cells = [], scripts()
        for script, tail in cells:
            outcomes = script_outcomes(script, tail)
            result = sequence_result(outcomes)
            if result == 'wrong' and sequence_result(outcomes[OBSERVATIONS:]) != 'wrong':
                result = 'pending'              # before it is moved aside the journal is looked at again (three more looks that must agree): it read differently, so it is pending
            fixture, report, state = self.run_journal(script, tail)
            problems = self.claims_restored(fixture, report)
            aside = fixture.journal_path.with_name(fixture.journal_path.name + '.unreadable')
            if result == 'wrong':
                if not aside.exists() or aside.read_bytes() != fixture.initial_journal:
                    problems.append('a stably wrong journal was not moved aside whole')
                if (report or {}).get('status') != 'history-journal-note' or '.unreadable' not in (report or {}).get('detail', ''):
                    problems.append('a stably wrong journal moved aside was not reported: %r' % (report,))
            elif result not in ('absent', 'notdir'):
                if not (state['member_done'] or MEMBER in state['names']):
                    problems.append('the record of %s was overwritten out of the journal (journal now lists %s)' % (MEMBER, state['names']))
                if not state['converged']:
                    problems.append('a clean start did not finish the original rollback (report %r)' % (state['final'],))
            if result == 'ok' and (report or {}).get('status') != 'history-restored':
                problems.append('a journal that read was not settled: %r' % (report,))
            if result == 'pending' and (report or {}).get('status') != 'history-unsettled':
                problems.append('a journal that could not be read steadily was not reported pending: %r' % (report,))
            if problems:
                violations.append('journal script=%s tail=%s oracle=%s: %s' % (list(script), tail, result, '; '.join(problems)))
        self.assertEqual(violations, [], '%d of %d cells violate the invariant (first 25):\n' % (len(violations), len(cells)) + '\n'.join(violations[:25]))

    def test_a_journal_that_cannot_be_read_steadily_is_left_byte_identical_whatever_is_staged_after(self):
        """The same fault going on while the later staging fails and tries to journal itself: the unread journal is not touched (the new record stays in memory), and a clean
        start finishes the original."""
        for outcome in UNSTABLE + PENDING_AT_ONCE:
            fixture, report, state = self.run_journal((), outcome, quiet=False)
            self.assertEqual(report['status'], 'history-unsettled', (outcome, report))
            self.assertEqual(state['journal'], fixture.initial_journal, outcome)
            self.assertTrue(state['converged'], (outcome, state))

    # -- rc8: the shapes Sol round 7 found, as matrices ------------------------------------------------------------------------------------------------------------------
    def sweep_by(self, label, run, wanted, cells):
        """``run(script, tail)`` -> (fixture, report, observed); ``wanted(outcomes)`` -> (oracle label, expected observation)."""
        violations, counts = [], collections.Counter()
        for script, tail in cells:
            outcomes = script_outcomes(script, tail)
            fixture, report, observed = run(script, tail)
            oracle, expected = wanted(outcomes)
            counts[oracle] += 1
            extra = self.claims_restored(fixture, report)
            if observed != expected or extra:
                violations.append('%s script=%s tail=%s oracle=%s: got %s want %s%s' % (label, list(script), tail, oracle, observed, expected, ' ' + '; '.join(extra) if extra else ''))
        self.assertEqual(violations, [], '%d of %d cells violate the invariant (first 25):\n' % (len(violations), len(cells)) + '\n'.join(violations[:25]))
        return counts

    def test_the_confirmation_matrix(self):
        """The member holds other content.  "Rewritten by someone else" (the entry dropped, the journal cleared) needs the classifying read AND the confirming read each to have
        met nothing unstable (a recovered read is not enough, Sol rc7 finding 4b); a stable absent or wrong member is kept; everything else is pending, entry and journal intact."""
        def wanted(phase):
            def wanted(outcomes):
                result = sequence_result(outcomes)
                if phase == 0:
                    return result, ('kept' if clean(outcomes) else 'pending') if result == 'ok' else 'kept' if result in ('absent', 'wrong') else 'pending'
                return result, 'kept' if result == 'ok' and clean(outcomes) else 'pending'
            return wanted
        cells = [((), 'ok')] + scripts()
        for phase in (0, 1):
            counts = self.sweep_by('other-content phase %d' % phase, lambda script, tail, phase=phase: self.run_other(script, tail, phase), wanted(phase), cells)
            self.assertTrue(counts['ok'] and counts['pending'], counts)

    def test_the_cleanup_matrix(self):
        """The member is put back and verified, then the journal's cleanup read is scripted (busy, changing, wrong, absent ...).  Only two end states are allowed: restored
        (``history-restored``, the journal really gone, nothing owed) or unsettled (``history-unsettled``, the journal still on disk and the cleanup owed: retried before the next
        staging, and a later admitted Load's bytes are never rolled back by a replay of it, Sol rc7 finding 5).  A cleanup read that was steady is restored; a fault that never
        ends is unsettled; one that ends within the retries of the same settlement may be either."""
        violations = []
        cells = [((), 'ok')] + scripts()
        persistent = set(UNSTABLE) | set(PENDING_AT_ONCE)         # a journal stably empty (or too big) is moved aside, which is a removal as far as a replay goes (rc9)
        seen = collections.Counter()
        for script, tail in cells:
            outcomes = script_outcomes(script, tail)
            result = sequence_result(outcomes)
            fixture, report, state = self.run_cleanup(script, tail)
            status = (report or {}).get('status')
            problems = []
            if state['member'] != BEFORE:
                problems.append('the member is not back (%r)' % state['member'])
            restored = status == 'history-restored' and not state['journal'] and not state['owed']
            unsettled = status == 'history-unsettled' and state['journal'] and state['owed']
            seen['restored' if restored else 'unsettled' if unsettled else 'inconsistent'] += 1
            if not restored and not unsettled:
                problems.append('neither restored with the journal gone nor unsettled with the journal owed: %r journal=%s owed=%s' % (report, state['journal'], state['owed']))
            elif result != 'ok' and not (result in STABLE and not unsettled) and tail in persistent and restored:
                problems.append('a cleanup that never read steadily was reported restored: %r' % (report,))
            elif result == 'ok' and not restored:
                problems.append('a cleanup that read steadily was not restored: %r journal=%s owed=%s' % (report, state['journal'], state['owed']))
            elif restored:
                if not self.later_load_is_not_replayed(fixture):
                    problems.append('a later admitted Load was rolled back by a replay')
            else:
                self.injector.disarm()
                try:
                    host.settle_unfinished(fixture.app)               # the next staging retries the cleanup first
                except OSError as error:
                    problems.append('the retry of the cleanup failed with the fault gone: %r' % (error,))
                if fixture.journal_path.exists() or host._JOURNALED:
                    problems.append('the retried cleanup left the journal')
                elif not self.later_load_is_not_replayed(fixture):
                    problems.append('a later admitted Load was rolled back by a replay')
            if problems:
                violations.append('cleanup script=%s tail=%s oracle=%s: %s' % (list(script), tail, result, '; '.join(problems)))
        self.assertEqual(violations, [], '%d of %d cells violate the invariant (first 25):\n' % (len(violations), len(cells)) + '\n'.join(violations[:25]))
        self.assertTrue(seen['restored'] and seen['unsettled'] and not seen['inconsistent'], seen)

    def test_a_busy_journal_at_cleanup_refuses_the_next_staging_until_it_is_removed(self):
        for outcome in ('open-busy', 'lstat-busy', 'open-sharing', 'check-meta'):
            fixture, report, state = self.run_cleanup((), outcome)             # busy for every cleanup read
            self.assertEqual(report['status'], 'history-unsettled', outcome)
            self.assertNotIn('history-restored', str(report), outcome)
            self.assertTrue(fixture.journal_path.exists() and host._JOURNALED, outcome)
            with self.assertRaises(OSError, msg=outcome):                     # the retry is made, still busy: no staging may go on
                host.settle_unfinished(fixture.app)
            self.assertTrue(fixture.journal_path.exists(), outcome)
            self.injector.disarm()
            host.settle_unfinished(fixture.app)                               # the hold is over: the journal is removed first, then a staging is allowed
            self.assertFalse(fixture.journal_path.exists(), outcome)
            self.assertTrue(self.later_load_is_not_replayed(fixture), outcome)

    def test_a_journal_that_cannot_be_removed_is_owed_not_forgotten(self):
        """The cleanup's last step, the removal itself, fails (a hold on the file): unsettled, owed, retried before the next staging; never ``history-restored``."""
        for error in (PermissionError(errno.EACCES, 'held'), OSError(errno.EBUSY, 'busy')):
            fixture = self.fresh()
            real_unlink = Path.unlink

            def unlink(path, *args, **kwargs):
                if Path(path) == fixture.journal_path:
                    raise error
                return real_unlink(path, *args, **kwargs)
            with mock.patch.object(Path, 'unlink', unlink):
                report = host.settle_report(fixture.app)
                self.assertEqual(report['status'], 'history-unsettled', report)
                self.assertTrue(fixture.journal_path.exists() and host._JOURNALED)
                self.assertEqual(fixture.live(MEMBER).read_bytes(), BEFORE)
                with self.assertRaises(OSError):
                    host.settle_unfinished(fixture.app)                       # no staging while the cleanup is owed and still fails
            host.settle_unfinished(fixture.app)                              # the hold is over
            self.assertFalse(fixture.journal_path.exists() or host._JOURNALED)
            self.assertTrue(self.later_load_is_not_replayed(fixture))

    def test_the_toctou_matrix(self):
        """A concurrent writer changes the member after the batch classified it and before the write: replaced or removed only if it is the same file with the same content
        (Sol rc7 finding 3).  Anything else leaves it as the writer left it, pending with the entry in the journal; the next quiet settlement then decides on what is there."""
        expected = {   # mutation -> (member right after the first settlement, member after the quiet second one)
            'rewrite-same-size': (b'Y' * len(STAGED), b'Y' * len(STAGED)),
            'rewrite-longer': (b'A LONGER REWRITE ' + STAGED, b'A LONGER REWRITE ' + STAGED),
            'touch': (STAGED, BEFORE), 'replace-same-bytes': (STAGED, BEFORE), 'delete': (None, None), 'delete-recreate-same': (STAGED, BEFORE)}
        violations = []
        for added in (False, True):
            for mutation in (None, *expected):
                fixture, report, state = self.run_toctou(mutation, added)
                tag = 'toctou %s %s' % ('added' if added else 'restore', mutation)
                final = None if added else BEFORE
                if mutation is None:
                    if (report or {}).get('status') != 'history-restored' or state['member'] != final or fixture.journal_path.exists():
                        violations.append('%s: the control was not restored: %r %r' % (tag, report, state))
                    continue
                first, after = expected[mutation]
                if added:
                    first = first if mutation != 'rewrite-same-size' else b'Y' * len(OTHER_STAGED)
                    first = b'A LONGER REWRITE ' + OTHER_STAGED if mutation == 'rewrite-longer' else (OTHER_STAGED if first == STAGED else first)
                    after = first if mutation.startswith('rewrite') or mutation == 'delete' else None
                if (report or {}).get('status') != 'history-unsettled' or state['member'] != first or fixture.name not in state['journal']:
                    violations.append('%s: not pending or the member was changed: %r %r (wanted member %r)' % (tag, report, state, first))
                    continue
                self.injector.disarm()
                again = host.settle_report(fixture.app)
                member = fixture.live(fixture.name)
                if (member.read_bytes() if member.is_file() else None) != after or fixture.journal_path.exists() or (again or {}).get('status') != 'history-restored':
                    violations.append('%s: the quiet settlement ended wrong: %r member=%r journal=%s' % (tag, again, member.read_bytes() if member.is_file() else None, fixture.journal_path.exists()))
        self.assertEqual(violations, [], '\n'.join(violations))

    def test_the_prefetch_to_capture_matrix(self):
        """A staging whose member was not steadily observed absent in the prefetch batch is refused in the capture without a new observation, the folder untouched; one that was
        stably absent proceeds (Sol rc7 finding 2).  Reads: initial misses, holds, not-a-directory, in every order and length."""
        vocabulary = ('ok', 'lstat-busy', 'notdir')            # 'ok' is the real thing: the member is not there
        cells = [(prefix, tail) for size in range(5) for prefix in itertools.product(vocabulary, repeat=size) for tail in vocabulary]
        violations, counts = [], collections.Counter()
        for script, tail in cells:
            outcomes = ['absent' if outcome == 'ok' else outcome for outcome in script_outcomes(script, tail)]
            result = sequence_result(outcomes)
            counts[result] += 1
            state = self.run_carry(script, tail)
            problems = []
            if state['reads_after_replace'] != state['reads_after_prefetch']:
                problems.append('the capture observed the member again (%d reads, then %d)' % (state['reads_after_prefetch'], state['reads_after_replace']))
            if result == 'absent':
                if state['raised'] is not None or state['before'] != {MEMBER: None} or state['file'] != b'NEW':
                    problems.append('stably absent but not staged: %r %r %r' % (state['raised'], state['before'], state['file']))
            else:
                if state['raised'] is None or state['before'] or state['file'] is not None:
                    problems.append('not observed steadily but staged (or recorded as absent): %r %r %r' % (state['raised'], state['before'], state['file']))
                elif result == 'pending' and isinstance(state['raised'], (FileNotFoundError, NotADirectoryError)):
                    problems.append('a pending observation was raised as an absence: %r' % (state['raised'],))
            if problems:
                violations.append('carry script=%s tail=%s oracle=%s: %s' % (list(script), tail, result, '; '.join(problems)))
        self.assertEqual(violations, [], '%d of %d cells violate the invariant (first 25):\n' % (len(violations), len(cells)) + '\n'.join(violations[:25]))
        self.assertTrue(counts['absent'] and counts['pending'] and counts['notdir'], counts)

    # -- Sol's round-7 sequences, by name ----------------------------------------------------------------------------------------------------------------------------
    def test_sol_rc7_1_the_first_mission_staging_settles_once(self):
        from tools import campaign_roster_format as layout
        calls = []
        real = host._journal
        patch = mock.patch.object(host, '_journal', lambda app: (calls.append(1), real(app))[1])
        patch.start()
        self.addCleanup(patch.stop)
        fixture = self.fresh()
        fixture.journal_path.unlink()
        fixture.live(MEMBER).unlink()
        prepared = types.SimpleNamespace(context=layout.CONTEXT_FIRST_MISSION, native_files={'save.cam': b'cam', 'mission01.sav': b'm1'}, report={})
        request = object()
        before = self.slept
        staged = host.stage_cached_history(fixture.app, prepared, lambda: request, request)
        self.assertTrue(staged)
        self.assertEqual(len(calls), 1)                              # the journal was looked at once, not twice
        self.assertEqual(self.slept - before, 2)                     # its absence is confirmed once (two pauses), not twice (four)

    def test_sol_rc7_2_a_pending_observation_in_the_prefetch_batch_is_carried_to_the_capture(self):
        """Initial miss, a busy read in the batch, then more misses: rc7b dropped the pending result, ``_capture`` started a fresh sequence of misses, ``replace`` stored
        ``before=None`` and overwrote what had appeared, and the undo removed the staged file."""
        for script, tail in ((('ok', 'lstat-busy'), 'ok'), (('ok', 'lstat-busy', 'ok'), 'ok'), (('ok', 'lstat-busy', 'ok', 'ok'), 'ok'), (('ok', 'notdir'), 'ok'), (('lstat-busy',), 'ok')):
            state = self.run_carry(script, tail)
            self.assertIsInstance(state['raised'], OSError, (script, state))
            self.assertNotIsInstance(state['raised'], (FileNotFoundError, NotADirectoryError), (script, state))
            self.assertEqual(state['before'], {}, (script, state))
            self.assertIsNone(state['file'], (script, state))              # the folder is as it was: nothing written
            self.assertEqual(state['reads_after_replace'], state['reads_after_prefetch'], (script, state))
        state = self.run_carry((), 'ok')                                    # control: three plain misses stage it
        self.assertIsNone(state['raised'])
        self.assertEqual((state['before'], state['file']), ({MEMBER: None}, b'NEW'))

    def test_sol_rc7_2_the_member_that_appeared_after_the_batch_is_captured_not_overwritten(self):
        root = Path(self.temporary.name) / 'appeared'
        (root / CURRENT).mkdir(parents=True)
        target = root / CURRENT / MEMBER
        staged = host.StagedHistory(root)
        staged.prefetch([MEMBER])
        target.write_bytes(b'ORIGINAL-APPEARED-AFTER-THE-BATCH')
        staged.replace(MEMBER, b'NEW')
        self.assertEqual(staged.before[MEMBER], b'ORIGINAL-APPEARED-AFTER-THE-BATCH')
        staged.undo()
        self.assertEqual(target.read_bytes(), b'ORIGINAL-APPEARED-AFTER-THE-BATCH')

    def test_sol_rc7_2_the_last_path_check_at_the_write_is_part_of_the_observation(self):
        """The batch saw the member stably absent; one more path check is made at the write.  A failure of THAT check (a hold, a parent no longer a directory) is not an
        absence: the staging is refused with nothing written."""
        for error in (OSError(errno.EBUSY, 'busy'), PermissionError(errno.EACCES, 'denied'), NotADirectoryError(errno.ENOTDIR, 'not a directory')):
            root = Path(self.temporary.name) / ('lastcheck-' + type(error).__name__ + str(self.cell))
            self.cell += 1
            (root / CURRENT).mkdir(parents=True)
            target = root / CURRENT / MEMBER
            staged = host.StagedHistory(root)
            staged.prefetch([MEMBER])
            self.assertEqual(staged.observed[MEMBER][0], 'negative')
            real = Path.lstat

            def lstat(path, *args, **kwargs):
                if Path(path) == target:
                    raise error
                return real(path, *args, **kwargs)
            with mock.patch.object(Path, 'lstat', lstat):
                with self.assertRaises(OSError) as raised:
                    staged.replace(MEMBER, b'NEW')
            self.assertIs(raised.exception, error)
            self.assertFalse(staged.before)
            self.assertFalse(target.exists())

    def test_sol_rc7_3_a_member_rewritten_while_the_batch_waits_on_another_is_not_replaced(self):
        """Two members; B reads as the staged bytes in the first round, and is rewritten while the batch pauses for A's absence.  rc7b put the earlier bytes over the rewrite,
        verified its own write and cleared the journal."""
        fixture = self.fresh()
        a, b = 'mission03.sav', MEMBER
        fixture.journal_path.unlink()                                                          # only the record built here
        staged = host.StagedHistory(fixture.app)
        staged.before[a], staged.after[a] = b'ORIGINAL-A', b'STAGED-A'                         # A: staged, then deleted by someone: its absence needs the pauses
        staged.before[b], staged.after[b] = BEFORE, STAGED
        mutated = []

        def rewrite(count):
            if not mutated:
                mutated.append(count)
                fixture.live(b).write_bytes(SOMEONE)
        self.on_sleep = rewrite
        with self.assertRaises(OSError):
            staged.undo()
        self.assertEqual(mutated, [1])
        self.assertEqual(fixture.live(b).read_bytes(), SOMEONE)                                # not replaced on the earlier read
        self.assertIn(b, staged.before)                                                        # the entry stays: it is read again at the next start or Load
        self.assertIn(b, fixture.journal_names())
        self.on_sleep = None
        forget_process_state()
        report = host.settle_report(fixture.app)                                               # a quiet settlement decides on what is there now
        self.assertEqual((report['status'], report['kept']), ('history-restored', [b]))
        self.assertEqual(fixture.live(b).read_bytes(), SOMEONE)
        self.assertFalse(fixture.journal_path.exists())

    def test_sol_rc7_3_an_added_member_rewritten_after_it_was_classified_is_not_removed(self):
        for mutation in ('rewrite-same-size', 'rewrite-longer', 'touch', 'replace-same-bytes', 'delete-recreate-same'):
            fixture, report, state = self.run_toctou(mutation, added=True)
            self.assertEqual(report['status'], 'history-unsettled', mutation)
            self.assertIsNotNone(state['member'], mutation)                                    # never removed on the strength of the earlier read

    def test_sol_rc7_4a_a_kept_copy_that_changes_between_wrong_payloads_is_pending_not_lost(self):
        """Empty, then two different wrong payloads: rc7b collapsed them into ``wrong`` and reported the copy lost.  Three looks that agree are lost; three that differ are not."""
        for script, tail in ((('zero', 'payload-a'), 'payload-b'), (('payload-a', 'payload-b'), 'payload-a'), (('zero', 'huge'), 'zero'), (('payload-a',), 'payload-b')):
            _, report, observed = self.run_copy(script, tail)
            self.assertEqual(observed, 'pending', (script, tail, report))
        for outcome in ('zero', 'huge', 'payload-a', 'payload-b'):
            _, report, observed = self.run_copy((), outcome)
            self.assertEqual(observed, 'lost', (outcome, report))                              # the same wrong content every time: stable, lost

    def test_sol_rc7_4b_a_recovered_confirmation_does_not_discard_the_entry(self):
        """The live member holds other content; the confirming read finds it vanished after the path check, then it is back with the same bytes: rc7b reported ``kept`` and
        cleared the journal because the confirmation returned ``ok`` after retrying."""
        for outcome in ('open-gone', 'fstat2-gone', 'check-gone', 'open-busy', 'lstat-busy', 'check-meta'):
            fixture, report, observed = self.run_other((outcome,), 'ok', phase=1)
            self.assertEqual(observed, 'pending', (outcome, report))
            self.assertIn(MEMBER, fixture.journal_names())
            self.assertEqual(fixture.live(MEMBER).read_bytes(), SOMEONE)
            _, report, observed = self.run_other((outcome,), 'ok', phase=0)                    # the classifying read recovered: not a clean look either
            self.assertEqual(observed, 'pending', (outcome, report))
        fixture, report, observed = self.run_other((), 'ok', phase=1)
        self.assertEqual(observed, 'kept', report)                                              # two clean looks that agree: someone else's content, left alone

    def test_sol_rc7_5_a_busy_journal_at_cleanup_is_not_a_finished_rollback(self):
        """The member is put back and verified; the journal is held busy while the cleanup reads it.  rc7b reported ``history-restored`` with a note, left the old journal, and a
        later clean settlement skipped it (its digest was ``adopted``); a fresh launcher then replayed the old rollback over a later Load's bytes."""
        fixture, report, state = self.run_cleanup((), 'open-busy')
        self.assertEqual(report['status'], 'history-unsettled')
        self.assertTrue(state['journal'] and state['owed'])
        self.assertEqual(state['member'], BEFORE)
        self.injector.disarm()
        self.assertEqual(host.settle_unfinished(fixture.app), [])                              # the retry before the next staging removes it
        self.assertFalse(fixture.journal_path.exists())
        self.assertFalse(host._JOURNALED)
        fixture.live(MEMBER).write_bytes(STAGED)                                               # a later admitted Load's bytes
        forget_process_state()
        self.assertIsNone(host.settle_report(fixture.app))                                     # a fresh launcher has nothing to replay
        self.assertEqual(fixture.live(MEMBER).read_bytes(), STAGED)

    def test_the_journal_is_read_again_before_it_is_moved_aside_or_registered(self):
        """Time of check to time of use on the journal itself: what is moved aside is the file that was read, and nothing is registered on a reading a rewrite has outdated."""
        garbage = self.fresh()
        garbage.journal_path.write_bytes(b'not json at all')
        real = host._journal
        calls = []

        def journal(app, **kwargs):
            calls.append(1)
            raw = real(app, **kwargs)
            if len(calls) == 1:
                garbage.journal_path.write_bytes(garbage.initial_journal)               # a launcher wrote a real journal after this one read the garbage
            return raw
        with mock.patch.object(host, '_journal', journal):
            report = host.settle_report(garbage.app)
        self.assertEqual(report['status'], 'history-unsettled', report)
        self.assertEqual(garbage.journal_path.read_bytes(), garbage.initial_journal)       # not moved aside
        self.assertFalse((garbage.journal_path.with_name(garbage.journal_path.name + '.unreadable')).exists())
        self.assertFalse(host._UNSETTLED)
        other = self.fresh()
        calls.clear()
        changed = json.dumps(dict(version=1, records=[[dict(name=OTHER, before=None, after=sha(b'X'))]]), sort_keys=True, separators=(',', ':')).encode('ascii')
        real_backup = host._backup

        def backup(app, name, digest):
            result = real_backup(app, name, digest)
            other.journal_path.write_bytes(changed)                                        # rewritten while the kept copies were being read
            return result
        with mock.patch.object(host, '_backup', backup):
            report = host.settle_report(other.app)
        self.assertEqual(report['status'], 'history-unsettled', report)
        self.assertEqual(other.journal_path.read_bytes(), changed)
        self.assertFalse(host._UNSETTLED)

    # -- Sol's round-6 sequences, by name ----------------------------------------------------------------------------------------------------------------------------
    def test_sol_rc6_kept_copy_opened_missing_then_missing_at_the_retry_is_not_lost(self):
        """The first path check succeeds and the open says the copy is gone; the retry's path check also says absent; the copy is back at the next look.  rc6 dropped the
        entry as lost; the sequence moved, so it is pending, and with the copy back within the window it is put back."""
        _, report, observed = self.run_copy(('open-gone', 'absent'), 'ok')
        self.assertEqual(observed, 'restored', report)
        _, report, observed = self.run_copy(('open-gone',), 'absent')
        self.assertEqual(observed, 'pending', report)

    def test_sol_rc6_live_member_opened_missing_then_missing_is_not_restored_or_kept(self):
        """The same sequence over the live member: rc6 returned ``history-restored`` and cleared the journal while the staged bytes remained."""
        fixture, report, observed = self.run_member(('open-gone', 'absent'), 'ok')
        self.assertEqual(observed, 'restored', report)
        fixture, report, observed = self.run_member(('open-gone',), 'absent')
        self.assertEqual(observed, 'pending', report)
        self.assertEqual(fixture.live(MEMBER).read_bytes(), STAGED)
        self.assertEqual(fixture.journal_names(), [MEMBER])

    def test_sol_rc6_journal_absence_is_never_cached_and_never_written_over(self):
        """The journal read fails at the open and then looks absent: rc6 cached it as absent, a later rollback wrote its own journal over the unread one."""
        for script, tail in ((('open-gone', 'absent'), 'ok'), (('open-gone',) * 6, 'ok'), (('open-gone',), 'absent')):
            fixture, report, state = self.run_journal(script, tail)
            self.assertTrue(state['member_done'] or MEMBER in state['names'], (script, tail, state))
            self.assertTrue(state['converged'], (script, tail, state))

    def test_sol_rc6_a_failed_final_path_check_is_an_unstable_read_not_a_missing_copy(self):
        """``NotADirectoryError`` from the path check AFTER a successful read escaped ``_same`` and the kept copy was dropped."""
        for outcome in ('check-notdir', 'check-perm', 'check-busy', 'check-gone'):
            _, report, observed = self.run_copy((outcome,), 'ok')
            self.assertEqual(observed, 'restored', (outcome, report))
            _, report, observed = self.run_copy((), outcome)
            self.assertEqual(observed, 'pending', (outcome, report))

    def test_a_copy_absent_on_every_observation_is_still_lost_and_a_stable_empty_file_too(self):
        """Liveness: what is genuinely gone (or genuinely not a plain file) is reported lost and dropped, from a clean sequence."""
        for outcome in NEGATIVE:
            fixture, report, observed = self.run_copy((), outcome)
            self.assertEqual(observed, 'lost', (outcome, report))
            self.assertIn(MEMBER, report['detail'])
            self.assertEqual(fixture.live(MEMBER).read_bytes(), STAGED)
        fixture = self.fresh()
        fixture.copy_path.unlink()
        report = host.settle_report(fixture.app)
        self.assertEqual(self.classify_copy(fixture, report), 'lost')
        fixture = self.fresh()
        fixture.copy_path.write_bytes(b'')
        self.assertEqual(self.classify_copy(fixture, host.settle_report(fixture.app)), 'lost')
        fixture = self.fresh()
        fixture.copy_path.write_bytes(b'SOME OTHER CONTENT')
        self.assertEqual(self.classify_copy(fixture, host.settle_report(fixture.app)), 'lost')

    def test_the_windows_forms_of_a_transient_hold_are_waited_out(self):
        """WinError 32 (a sharing violation) and, on Windows, a bare EACCES from the open are transient: waited out when they clear, pending when they do not, never absent."""
        for flow in (self.run_copy, self.run_member):
            _, report, observed = flow(('open-sharing', 'open-sharing'), 'ok')
            self.assertEqual(observed, 'restored', report)
            _, report, observed = flow((), 'open-sharing')
            self.assertEqual(observed, 'pending', report)
            with mock.patch.object(transient, 'WINDOWS', True):
                _, report, observed = flow(('open-perm', 'open-perm'), 'ok')       # errno-only EACCES, as the C runtime reports a sharing violation
                self.assertEqual(observed, 'restored', report)
                _, report, observed = flow((), 'open-perm')
                self.assertEqual(observed, 'pending', report)

    def test_a_transient_zero_length_copy_is_waited_out_and_a_stable_empty_one_is_lost(self):
        _, report, observed = self.run_copy(('zero', 'zero'), 'ok')              # empty for two reads (a scanner rewriting it), then the content
        self.assertEqual(observed, 'restored', report)
        _, report, observed = self.run_copy((), 'zero')                           # empty on every read
        self.assertEqual(observed, 'lost', report)
        _, report, observed = self.run_copy(('zero', 'fstat1-zero'), 'ok')       # empty, then half-empty: the object is changing
        self.assertEqual(observed, 'restored', report)

    # -- write points ------------------------------------------------------------------------------------------------------------------------------------------------
    def staged(self, app):
        """A staging that left MEMBER (previous content, the staged one now in the folder) and OTHER (added by the Load) to put back."""
        (Path(app) / CURRENT).mkdir(parents=True, exist_ok=True)
        (Path(app) / CURRENT / MEMBER).write_bytes(STAGED)
        (Path(app) / CURRENT / OTHER).write_bytes(OTHER_STAGED)
        staged = host.StagedHistory(app)
        staged.before.update({MEMBER: BEFORE, OTHER: None})
        staged.after.update({MEMBER: STAGED, OTHER: OTHER_STAGED})
        return staged

    def test_the_write_points(self):
        """Faults at the journal write, the set-aside write, the member restore (replace) and the removal of an added member: a failed write never raises out of the
        journaling, never reports ``history-restored`` while a member is not put back, and a clean later settle finishes the work and clears the journal."""
        kinds = {'busy-once': (OSError(errno.EBUSY, 'busy'), 1), 'busy-always': (OSError(errno.EBUSY, 'busy'), None), 'denied': (PermissionError(errno.EACCES, 'denied'), None),
                 'disk-full': (OSError(errno.ENOSPC, 'full'), None)}
        points = {'journal': lambda name: name.endswith('unfinished-rollback.json'), 'set-aside': lambda name: 'set-aside' in name,
                  'restore': lambda name: name.endswith('$$current$$/' + MEMBER), 'remove': lambda name: name.endswith('$$current$$/' + OTHER)}
        calls = {'journal': ('replace', 'write'), 'set-aside': ('replace', 'write'), 'restore': ('replace', 'write'), 'remove': ('unlink',)}
        violations, cells = [], 0
        for point, kind in itertools.product(points, kinds):
            for call in calls[point]:
                error, times = kinds[kind]
                fixture = self.fresh()
                app = fixture.app
                fixture.journal_path.unlink()
                staged = self.staged(app)
                remaining = [times]

                def fail(path):
                    if not points[point](str(path).replace(os.sep, '/')):
                        return False
                    if remaining[0] is None:
                        return True
                    if remaining[0] > 0:
                        remaining[0] -= 1
                        return True
                    return False
                real_replace, real_unlink, real_write = os.replace, Path.unlink, host._replace

                def os_replace(source, target, *args, **kwargs):          # the rename of the finished temporary file (call 'replace')
                    if call == 'replace' and fail(target):
                        raise error
                    return real_replace(source, target, *args, **kwargs)

                def unlink(path, *args, **kwargs):                         # the removal of an added member
                    if call == 'unlink' and fail(path):
                        raise error
                    return real_unlink(path, *args, **kwargs)

                def replaced(root, name, raw):                             # the write of the temporary file itself (call 'write'): the disk is full, the volume is gone
                    if call == 'write' and fail(Path(root) / name):
                        raise error
                    return real_write(root, name, raw)
                patches = [mock.patch.object(os, 'replace', os_replace), mock.patch.object(Path, 'unlink', unlink), mock.patch.object(host, '_replace', replaced)]
                for patch in patches:
                    patch.start()
                try:
                    try:
                        staged.undo()
                        raised = False
                    except OSError:
                        raised = True
                finally:
                    for patch in reversed(patches):
                        patch.stop()
                tag = '%s/%s/%s' % (point, kind, call)
                cells += 1
                if times is None and point in ('restore', 'remove') and not raised:
                    violations.append(tag + ': an undo that could not put a member back did not raise')
                if raised and not (host._UNSETTLED.get(host._key(app)) or fixture.journal_path.is_file()):
                    violations.append(tag + ': the failed undo left no record anywhere (neither registered nor journaled)')
                if times is None and point == 'restore' and fixture.live(MEMBER).read_bytes() == STAGED and not raised:
                    violations.append(tag + ': the member was not put back and nothing was raised')
                if times is None and point == 'remove' and fixture.live(OTHER).exists() and not raised:
                    violations.append(tag + ': the added member was not removed and nothing was raised')
                report = host.settle_report(app)                          # the faults are over: the same process settles whatever is still registered
                if fixture.live(MEMBER).read_bytes() != BEFORE or fixture.live(OTHER).exists():
                    violations.append('%s: the work was not finished by a clean later settle (report %r, member %r, added member present %s)' % (
                        tag, report, fixture.live(MEMBER).read_bytes(), fixture.live(OTHER).exists()))
                if report is not None and report.get('status') == 'history-restored' and report.get('kept'):
                    violations.append('%s: %r reported members kept that nobody rewrote' % (tag, report))
                violations += ['%s: %s' % (tag, text) for text in self.claims_restored(fixture, report)]
                if fixture.journal_path.exists() or host._UNSETTLED.get(host._key(app)):
                    violations.append(tag + ': a record or the journal outlived a finished rollback')
        self.assertEqual(violations, [], '%d cells:\n' % cells + '\n'.join(violations))


REAL_SLEEP = __import__('time').sleep


class BatchedConfirmations(unittest.TestCase):
    """rc7b: a staging or an undo that meets many absent members pays the stable-negative pauses ONCE for all of them, and each member keeps its own sequence and outcome."""
    def setUp(self):
        forget_process_state()
        self.addCleanup(forget_process_state)
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.app = Path(self.temporary.name) / 'app'
        self.app.mkdir()
        self.asked = []                      # every pause the code asked for
        self.real_pauses = False
        self.reads = collections.Counter()
        real_read = host._read

        def read(path, limit):
            self.reads[Path(path).name] += 1
            return real_read(path, limit)

        def sleep(seconds):
            if self.real_pauses:
                REAL_SLEEP(seconds)
            self.asked.append(seconds)
        for patch in (mock.patch('time.sleep', sleep), mock.patch.object(host, '_read', read), mock.patch.object(host, '_installed', lambda path, raw: None)):    # (rc15) R-D's read-back is not a capture read
            patch.start()
            self.addCleanup(patch.stop)

    def prepared(self, count=20):
        from tools import campaign_bunker_load as load
        from tools import campaign_roster_format as layout
        names = ['save.cam', 'bunker01.sav', 'mission01.sav', 'bunker02.sav', 'bunker03.sav', 'bunker04.sav', 'mission02.sav', 'mission03.sav', *load.story_worlds()]
        names = names[:count + 1]
        return types.SimpleNamespace(context=layout.CONTEXT_WORLD_MAP, native_files={name: b'NATIVE-' + name.encode() for name in names}, report=dict(authored_history={}))

    def stage(self, prepared):
        request = object()
        return host.stage_cached_history(self.app, prepared, lambda: request, request)

    def test_staging_twenty_absent_members_pays_the_pauses_once(self):
        prepared = self.prepared(20)
        replaced = sorted(set(prepared.native_files) - {'save.cam'})
        self.assertEqual(len(replaced), 20)
        staged = self.stage(prepared)
        self.assertTrue(staged)
        self.assertEqual(sorted(staged.before), replaced)
        self.assertTrue(all(raw is None for raw in staged.before.values()))             # every one was stably absent: nothing to restore, each is removed on an undo
        # Two pauses for the journal's absence (``settle_unfinished`` at the start of every staging: three observations of one file) and two for the members: three observations
        # of each of the twenty, taken together.  The pauses do not grow with the members: a staging of two absent members asks for exactly the same.
        self.assertEqual(len(self.asked), 4)
        self.assertLess(sum(self.asked), 0.3)
        self.assertAlmostEqual(sum(self.asked), 4 * transient.PAUSE)
        for name in replaced:
            self.assertEqual(self.reads[name], 3, name)                                # each member still got its own three observations
        twenty = list(self.asked)
        self.asked.clear()
        self.assertEqual(staged.undo(), [])                                            # the added members come out again; their absence is confirmed together too
        self.assertAlmostEqual(sum(self.asked), 2 * transient.PAUSE)
        self.assertEqual(sorted(p.name for p in (self.app / CURRENT).iterdir()), [])
        self.asked.clear()
        self.app = Path(self.temporary.name) / 'two'
        self.app.mkdir()
        self.assertEqual(len(self.stage(self.prepared(2)).before), 2)
        self.assertEqual(self.asked, twenty)

    def test_staging_with_real_pauses_is_not_twenty_times_slower(self):
        """Wall clock with the pauses really slept: about 0.1 s of pauses for twenty absent members (it was about 2 s: 20 x 0.1 s)."""
        import time
        self.real_pauses = True
        start = time.monotonic()
        staged = self.stage(self.prepared(20))
        elapsed = time.monotonic() - start
        start = time.monotonic()
        staged.undo()
        undone = time.monotonic() - start
        self.assertLess(elapsed, 1.0, elapsed)
        self.assertLess(undone, 1.0, undone)
        print('\nrc7b: staging 20 absent members %.3f s, undoing them %.3f s (real pauses)' % (elapsed, undone), file=sys.stderr)

    def test_the_first_mission_staging_with_real_pauses(self):
        """The first-mission staging used to settle twice (the journal's absence confirmed twice, about 0.2 s)."""
        import time
        from tools import campaign_roster_format as layout
        self.real_pauses = True
        prepared = types.SimpleNamespace(context=layout.CONTEXT_FIRST_MISSION, native_files={'save.cam': b'cam', 'mission01.sav': b'm1'}, report={})
        request = object()
        start = time.monotonic()
        staged = host.stage_cached_history(self.app, prepared, lambda: request, request)
        elapsed = time.monotonic() - start
        self.assertTrue(staged)
        print('\nrc8: first-mission staging %.3f s (real pauses)' % elapsed, file=sys.stderr)

    def test_a_present_member_costs_nothing_and_an_unstable_one_does_not_spoil_the_others(self):
        prepared = self.prepared(6)
        replaced = sorted(set(prepared.native_files) - {'save.cam'})
        (self.app / CURRENT).mkdir(parents=True)
        present, unstable = replaced[0], replaced[1]
        (self.app / CURRENT / present).write_bytes(b'ALREADY-THERE')
        counting = host._read

        def read(path, limit):
            if Path(path).name == unstable:
                self.reads[unstable] += 1
                raise host.VanishedRead(errno.ENOENT, 'gone')                           # opens fail after the path check, for ever
            return counting(path, limit)
        with mock.patch.object(host, '_read', read):
            staged = host.StagedHistory(self.app)
            staged.prefetch(replaced)
            stable = {name for name, (kind, value) in staged.observed.items() if kind == 'negative' and isinstance(value, FileNotFoundError)}
            self.assertEqual(stable, set(replaced) - {present, unstable})               # the unstable one is pending in its own sequence, the others are stably absent
            self.assertEqual(staged.observed[unstable][0], 'pending')
            self.assertEqual(self.reads[unstable], transient.ATTEMPTS)
            with self.assertRaises(OSError) as raised:                                   # rc11 (R-B): the known pending result is raised before the FIRST write, never "nothing to restore"
                staged.replace(replaced[0], b'X')
            self.assertNotIsInstance(raised.exception, (FileNotFoundError, NotADirectoryError))
            self.assertFalse(staged.before)
            self.assertFalse(any((self.app / CURRENT / name).read_bytes() == b'X' for name in replaced if (self.app / CURRENT / name).exists()))
            del staged.observed[unstable]                                                # the others' outcomes do not depend on it: stage them without it
            for name in replaced:
                if name != unstable:
                    staged.replace(name, b'X')
        self.assertEqual(staged.before[present], b'ALREADY-THERE')
        self.assertTrue(all(staged.before[name] is None for name in replaced if name not in (present, unstable)))
        self.assertEqual(self.reads[present], 2)                                         # read once at its turn (never part of the batch), once more just before the rename (rc9)
        for name in replaced:
            if name not in (present, unstable):
                self.assertEqual(self.reads[name], 3, name)                              # the unstable member's six attempts neither added to nor cut short the others' three
        self.assertEqual(self.reads[unstable], transient.ATTEMPTS)                       # and it is not observed again in the same staging (Sol rc7 finding 2)

    def test_each_object_in_a_batch_keeps_its_own_sequence_and_outcome(self):
        calls = collections.Counter()
        gone = lambda: FileNotFoundError(errno.ENOENT, 'gone')
        busy = lambda: OSError(errno.EBUSY, 'busy')
        vanished = lambda: host.VanishedRead(errno.ENOENT, 'moved')

        def scripted(name, *outcomes, then=None):
            outcomes = list(outcomes)

            def action():
                calls[name] += 1
                step = outcomes.pop(0) if outcomes else then
                if step is None:
                    return name.encode()
                raise step()
            return action

        def objects():
            return {'absent': scripted('absent', then=gone),
                    'flicker': scripted('flicker', gone, gone),                                              # missing twice, then back
                    'moved': scripted('moved', vanished, gone, gone, gone, gone, gone),                      # Sol's sequence: unstable, then "missing"
                    'held': scripted('held', busy, busy),                                                    # a short hold
                    'stuck': scripted('stuck', then=vanished)}
        expected = {'absent': 'negative', 'flicker': 'ok', 'moved': 'pending', 'held': 'ok', 'stuck': 'pending'}
        outcomes = host._observe_many('read-current-member', objects())
        self.assertEqual({name: outcome[0] for name, outcome in outcomes.items()}, expected)
        self.assertIsInstance(outcomes['absent'][1], FileNotFoundError)
        self.assertEqual(outcomes['flicker'], ('ok', b'flicker'))
        self.assertEqual(outcomes['held'], ('ok', b'held'))
        self.assertNotIsInstance(outcomes['moved'][1], FileNotFoundError)
        in_batch = dict(calls)
        self.assertEqual(in_batch, {'absent': 3, 'flicker': 3, 'moved': 6, 'held': 3, 'stuck': 6})
        for name in expected:                                                             # one at a time: the same observations, the same outcome
            calls.clear()
            alone = host._observe_many('read-current-member', {name: objects()[name]})
            self.assertEqual(alone[name][0], expected[name], name)
            self.assertEqual(calls[name], in_batch[name], name)

    def test_an_undo_of_many_members_is_not_spoiled_by_one_unstable_member(self):
        (self.app / CURRENT).mkdir(parents=True)
        staged = host.StagedHistory(self.app)
        names = ['mission02.sav', 'mission03.sav', 'mission04.sav', 'mission05.sav']
        for name in names:
            (self.app / CURRENT / name).write_bytes(b'STAGED-' + name.encode())
            staged.before[name], staged.after[name] = b'ORIGINAL-' + name.encode(), b'STAGED-' + name.encode()
        stuck = 'mission04.sav'
        counting = host._read

        def read(path, limit):
            if Path(path).name == stuck:
                raise host.VanishedRead(errno.ENOENT, 'gone')
            return counting(path, limit)
        with mock.patch.object(host, '_read', read):
            with self.assertRaises(OSError):
                staged.undo()
        # The classifying reads are one batch with an outcome each: the unstable member's trouble changed no other member's.  The restores then go in order and stop at the first
        # member that cannot be done (as ``undo`` always has): the ones before it are put back, it and the ones after it stay recorded, registered and journaled.
        for name in names:
            expected = b'ORIGINAL-' + name.encode() if names.index(name) < names.index(stuck) else b'STAGED-' + name.encode()
            self.assertEqual((self.app / CURRENT / name).read_bytes(), expected, name)
        self.assertEqual(sorted(staged.before), sorted(names[names.index(stuck):]))
        self.assertEqual(self.reads['mission05.sav'], 1)                                     # read once, in the batch, and read fine whatever mission04 did
        self.assertIn(stuck.encode(), (self.app / JOURNAL).read_bytes())
        forget_process_state()
        self.assertEqual(host.settle_report(self.app)['status'], 'history-restored')         # the next, quiet sequence finishes it
        for name in names:
            self.assertEqual((self.app / CURRENT / name).read_bytes(), b'ORIGINAL-' + name.encode(), name)


if __name__ == '__main__':
    unittest.main()
