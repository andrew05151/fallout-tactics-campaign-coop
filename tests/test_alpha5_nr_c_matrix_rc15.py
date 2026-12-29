"""The generic third-party matrix (rc15), written after Sol round 10 on rc14 (`4b9d86bc`).

Every round Sol, and our own red team, found the same thing: a third party that acts on a path our tests had not thought of (first the live members, then the journal, then the kept
copies).  So the matrix here is not a list of paths.  It is a product:

* ACTIONS: a third party writes the incoming bytes, writes the ``before`` bytes, writes other bytes, truncates, deletes, or replaces with a directory ...
* ... on EVERY path the module touches: the live members, the kept copies, the journal, ``.unreadable``, the temp files ...
* ... at EVERY filesystem tick of every flow: both staging routes, the undo, the settle (a commit), the exit and a restart.  A tick is one ``lstat`` / ``open`` / ``fstat`` / ``replace`` /
  ``unlink`` / ``fsync`` / ``sleep`` of our code; the third party acts just BEFORE that call, so a third party at the tick of one of our syscalls is exactly "between our last look and
  the syscall".

The ORACLE knows nothing about the module's own bookkeeping:

* DESTROY: at every destructive syscall of ours (an ``unlink`` of an existing file, an ``os.replace`` over an existing file, a journal removal) the bytes that are about to be destroyed
  are durable elsewhere on the disk at that moment (another file holds them; a journal is destroyed only when every entry it lists is fulfilled or still listed in the one that
  survives), or they are reproducible (the Load's own incoming bytes, or what the staging itself installed), or they are the original of a REPLACED member that the record holds in memory
  until the commit (by design: only a set-aside, stale member is kept on disk), or the third party acted at the very tick of the syscall.
* RELEASE: a committed Load releases its in-memory record only when every kept copy it set aside is on the disk with exactly its bytes, else the receipt says so and the record is held.
* RECEIPT: every claim of every receipt matches the disk, read when the receipt is returned (``history-restored``: each member back, the journal absent; ``history-committed``: RELEASE;
  ``history-unsettled``: "kept in <path>" means that file reads back, "put back automatically" means the journal on disk lists the member AND its copy is there).
* END: no temp file left, and a restored member ends as it was or as the last third party left it.

RESIDUALS are counted, never hidden.  rc15b adds two, both a single look wide and both stated: ``copy-stat-window`` (the kept copy changed at the tick of the member's own stat, between the copy's confirmation and the
unlink) and ``temp-after-check`` (the temporary file changed after its check, which now precedes the guard; the rename installs what was left and the read-back after it must say so: every such cell is
judged on that).  ``syscall-tick``: the third party acted at the tick of our own syscall, between the last look and the syscall (documented since rc9).
``release-window`` (rc15; rc15b: narrowed): a copy changed after the commit confirmed it and before the record was released (rc15: the span of the later members' confirmations; rc15b: after the copy's own
stat of the final sweep, the span of the later copies' stats).  ``receipt-window``: a file changed
while the claims of a receipt were being read.  ``same-bytes``, ``not-durable-at-death`` and ``record-damaged-after-death``: see the comments where each is assigned.  Anything else is a violation.

How the model counts: a TICK is one call of ``os.lstat`` (``Path.lstat`` is one of them), the builtin ``open`` the module calls, ``os.open``, ``os.fstat``, ``os.replace``, ``os.link``, ``os.unlink``,
``os.fsync`` or ``time.sleep``; a third party acts just before a tick (rc15b: red team round 6; rc15 had not counted ``os.lstat`` and ``open``, and the two checks made with them, ``_intact`` and
``StagedHistory._confirm_copy``, sat between a guard and its syscall without a tick: the window was two ticks wide, not none).  A third party at the tick of our own destructive syscall is
``syscall-tick``: the gap between the last look and the syscall that every guard has.

``python3 -m tests.test_alpha5_nr_c_matrix_rc15 [flow ...] [--stride=N]`` runs the whole matrix and prints the counts the report quotes.
"""
import builtins
import collections
import contextlib
import errno
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import types
import unittest
from unittest import mock

from tools import campaign_load_host as host
from tools import campaign_roster_format as layout

CURRENT = 'core/user/$$current$$'
ASIDE = host.ASIDE
JOURNAL = host.JOURNAL

M_REPL, ORIG_REPL, INCOMING_REPL = 'mission01.sav', b'ORIGINAL-MISSION-01-OF-THE-OLD-CAMPAIGN', b'INCOMING-MISSION-01-OF-THE-SELECTED-SAVE'
M_NEW, INCOMING_NEW = 'mission02.sav', b'INCOMING-MISSION-02-OF-THE-SELECTED-SAVE'
STALE = (('mission03.sav', b'STALE-MISSION-03-OF-ANOTHER-CAMPAIGN'), ('bunker02.sav', b'STALE-BUNKER-02-OF-ANOTHER-CAMPAIGN'))
OTHER = b'WRITTEN-BY-A-THIRD-PARTY'
ACTIVE = 'random.sav'
MEMBERS = (M_REPL, M_NEW, *(name for name, _ in STALE))

LATER = types.SimpleNamespace(context=4, native_files={'save.cam': b'CAM', ACTIVE: b'RANDOM-ACTIVE', M_REPL: INCOMING_REPL, M_NEW: INCOMING_NEW}, report={}, active_cache=ACTIVE)
FIRST = types.SimpleNamespace(context=layout.CONTEXT_FIRST_MISSION, native_files={'save.cam': b'CAM', 'mission01.sav': INCOMING_REPL}, report={})
ORIGINALS = {M_REPL: ORIG_REPL, M_NEW: None, **dict(STALE)}
NATIVE = {M_REPL: INCOMING_REPL, M_NEW: INCOMING_NEW}
COPIES = (*STALE, (M_REPL, ORIG_REPL))

FLOWS = ('later', 'first', 'later+commit', 'first+commit', 'later+held-undo+exit', 'later+held-undo+held-exit', 'later+held-undo+restart')
ACTIONS = ('write-incoming', 'write-before', 'write-other', 'truncate', 'delete', 'directory')
HELD = {M_REPL}                       # the members whose put-back is held during the undo of the "held-undo" flows


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def forget():
    for name in ('_UNSETTLED', '_ADOPTED', '_JOURNALED', '_NOTES', '_LOOK_OWED', '_JOURNAL_ENTRIES', '_HELD'):
        if hasattr(host, name):
            getattr(host, name).clear()


def rd(path):
    try:
        return Path(path).read_bytes()
    except FileNotFoundError:
        return None
    except OSError:
        return 'ERR'


def copy_name(name, raw):
    return ASIDE + '/' + sha(raw)[:16] + '-' + name


class Env:
    """One fresh app folder, laid out as the previous campaign left it."""

    def __init__(self, root):
        self.root = Path(root)
        self.app = self.root / 'app'
        (self.app / CURRENT).mkdir(parents=True)
        (self.app / ASIDE).mkdir(parents=True)
        for name, raw in ORIGINALS.items():
            if raw is not None:
                self.live(name).write_bytes(raw)

    def live(self, name):
        return self.app / CURRENT / name

    @property
    def journal(self):
        return self.app / JOURNAL


class Ctl:
    """One controlled run: the tick counter, the plan of third-party actions by tick, the ordered event log, and the oracle's findings."""

    def __init__(self, env, plan=None, record=False):
        self.env = env
        self.plan = {k: list(v) for k, v in (plan or {}).items()}
        self.n = 0
        self.busy = False
        self.acting = False
        self.phase = 'stage'
        self.tp = []                  # third-party events: dict(tick, label, post)
        self.findings = []            # (class, detail): a violation kind, or 'residual:...'
        self.record = record
        self.snapshots = []           # record=True: per tick, (tick, kind, arg, state)
        self.objs = []                # the StagedHistory objects created in this run
        self.window = {}              # id(staged) -> (first tick, last tick) of the commit's confirmation
        self.sweeps = {}              # id(staged) -> {name: tick of that copy's stat in the final sweep} (rc15b; empty for code without the sweep)
        self.sweep_now = {}
        self.member_stat = {}         # rc15b: member name -> tick of its own stat just before its unlink (``StagedHistory._confirm_member``)
        self.intact_end = -1          # rc15b: the tick count when the last check of a temporary file (``_intact``) returned
        self.wrong = []               # rc15b: the destinations a third party's bytes were installed on (the temporary file changed after its check): the read-back must say so
        self.bad_installs = []        # rc15b: the destinations whose read-back (``_installed``) said so
        self.hold = False
        self.memory = []              # (tick, member, destroyed bytes) of every staging replace of a live member: held in memory by design, matched against the record
        self.staged = None
        self.derive = None            # (first tick, last tick) of the last derivation of a receipt's claims (``_kept_members``)
        self.dead = []                # members whose journal entry was dropped because its kept copy is not on the disk
        self.death = None             # restart flows: the tick at which the process died
        self.durable = None           # restart flows: the members whose original was durable (journal entry and kept copy) when the process died

    def tick(self, kind, arg=None):
        if self.busy:
            return None
        self.busy = True
        try:
            n = self.n
            self.n += 1
            self.settle_memory(n)
            if self.record:
                self.snapshots.append((n, kind, arg and str(arg), snapshot(self.env)))
            for label, act in self.plan.pop(n, ()):
                self.acting = True
                try:
                    post = act(self.env)
                finally:
                    self.acting = False
                if post is not False:
                    self.tp.append(dict(tick=n, label=label, post=post))
            return n
        finally:
            self.busy = False

    def settle_memory(self, now):
        """The original of a member the staging replaced is held by a record, from the moment the syscall returned (the first tick after it)."""
        keep = []
        for n, name, pre in self.memory:
            if n >= now:
                keep.append((n, name, pre))
            elif not any(obj.before.get(name) == pre for obj in self.objs):
                self.findings.append(('residual:syscall-tick' if any(e['tick'] == n for e in self.tp) else 'DESTROY',
                                      'tick %d: the original of %s (%d bytes) was replaced and no record holds it' % (n, name, len(pre))))
        self.memory = keep

    def klass(self, path):
        p = Path(path)
        app = self.env.app
        if p.name.startswith('.alpha02-load-'):
            return 'temp'
        if p == app / JOURNAL:
            return 'journal'
        if p.parent == app / CURRENT:
            return 'member'
        if p.parent == app / ASIDE:
            return 'aside'
        if p.name.startswith(Path(JOURNAL).name + '.unreadable'):
            return 'journal-aside'
        return 'other'


def tree(env):
    """Every regular file under the app folder: {path: bytes}."""
    found = {}
    for folder, _, files in os.walk(env.app):
        for name in files:
            path = Path(folder) / name
            try:
                found[path] = path.read_bytes()
            except OSError:
                pass
    return found


def journal_entries(raw):
    """``[(name, before_sha_or_None, after_sha_or_None)]`` of a journal's bytes, or None when they are not a journal."""
    try:
        document = json.loads(raw)
        return [(entry['name'], entry['before'], entry['after']) for record in document['records'] for entry in record]
    except (ValueError, KeyError, TypeError):
        return None


def fulfilled(env, entry):
    """A journal entry that no longer needs the journal: the member is back as it was, or someone changed it since (the rollback leaves it alone), or it can never be put back because its
    kept copy is not on the disk with the bytes its name says (``dead``: dropping it loses nothing the journal could have recovered, and the receipt must say so)."""
    name, before, after = entry
    live = rd(env.live(name))
    current = None if live is None else 'ERR' if live == 'ERR' else sha(live)
    return current == before or current != after


def dead(env, entry):
    name, before, after = entry
    if before is None:
        return False
    raw = rd(env.app / (ASIDE + '/' + before[:16] + '-' + name))
    return raw in (None, 'ERR') or sha(raw) != before


def snapshot(env):
    out = {}
    for name in MEMBERS:
        out['live:' + name] = rd(env.live(name))
    for name, raw in COPIES:
        out['copy:' + name] = rd(env.app / copy_name(name, raw))
    out['journal'] = rd(env.journal)
    out['unreadable'] = rd(env.journal.with_name(env.journal.name + '.unreadable'))
    out['temp'] = [str(p) for p in sorted(env.app.rglob('.alpha02-load-*'))] or None
    return out


def install(ctl):
    real = dict(lstat=os.lstat, open=os.open, fstat=os.fstat, replace=os.replace, link=os.link, unlink=os.unlink, fsync=os.fsync, bopen=builtins.open)

    def lstat(path, *a, **k):
        ctl.tick('lstat', path)
        return real['lstat'](path, *a, **k)

    def bopen(path, *a, **k):
        ctl.tick('bopen', path)
        return real['bopen'](path, *a, **k)

    def os_open(path, *a, **k):
        ctl.tick('open', path)
        return real['open'](path, *a, **k)

    def fstat(*a, **k):
        ctl.tick('fstat')
        return real['fstat'](*a, **k)

    def replace(src, dst, *a, **k):
        n = ctl.tick('replace', dst)
        if n is None or ctl.acting:
            return real['replace'](src, dst, *a, **k)
        if ctl.phase in ('undo', 'exit') and ctl.hold and Path(dst).name in HELD and ctl.klass(dst) == 'member':
            error = PermissionError(errno.EACCES, 'injected sharing violation')       # the put-back is held: nothing is destroyed
            error.winerror = 32
            raise error
        destroys(ctl, n, 'replace', Path(src), Path(dst))
        return real['replace'](src, dst, *a, **k)

    def link(src, dst, *a, **k):
        n = ctl.tick('link', dst)
        if n is None or ctl.acting:
            return real['link'](src, dst, *a, **k)
        ctl.busy = True
        try:
            moved(ctl, n, Path(src), Path(dst))
        finally:
            ctl.busy = False
        return real['link'](src, dst, *a, **k)

    def unlink(path, *a, **k):
        n = ctl.tick('unlink', path)
        if n is None or ctl.acting:
            return real['unlink'](path, *a, **k)
        destroys(ctl, n, 'unlink', None, Path(path))
        return real['unlink'](path, *a, **k)

    def fsync(*a, **k):
        ctl.tick('fsync')
        return real['fsync'](*a, **k)

    stack = contextlib.ExitStack()
    stack.enter_context(mock.patch('os.lstat', lstat))
    stack.enter_context(mock.patch.object(host, 'open', bopen, create=True))
    stack.enter_context(mock.patch('os.open', os_open))
    stack.enter_context(mock.patch('os.fstat', fstat))
    stack.enter_context(mock.patch('os.replace', replace))
    stack.enter_context(mock.patch('os.link', link))
    stack.enter_context(mock.patch('os.unlink', unlink))
    stack.enter_context(mock.patch('os.fsync', fsync))
    stack.enter_context(mock.patch('time.sleep', lambda seconds: ctl.tick('sleep')))
    # the hooks the oracle uses only to CLASSIFY a residual (rc15 code only); they change nothing
    real_init = host.StagedHistory.__init__

    def init(self, app):
        real_init(self, app)
        ctl.objs.append(self)
    stack.enter_context(mock.patch.object(host.StagedHistory, '__init__', init))
    real_kept = host._kept_members

    def kept(app):
        first = ctl.n
        result = real_kept(app)
        ctl.derive = (first, ctl.n)
        return result
    stack.enter_context(mock.patch.object(host, '_kept_members', kept))
    if hasattr(host, '_confirm_set_aside'):
        real_set_aside = host._confirm_set_aside

        def confirm_all(staged):
            first = ctl.n
            ctl.sweep_now = {}
            result = real_set_aside(staged)
            ctl.window[id(staged)] = (first, ctl.n)
            ctl.sweeps[id(staged)] = dict(ctl.sweep_now)
            return result
        stack.enter_context(mock.patch.object(host, '_confirm_set_aside', confirm_all))
    if hasattr(host.StagedHistory, '_confirm_member'):
        real_member = host.StagedHistory._confirm_member

        def confirm_member(self, name, identity):
            ctl.member_stat[name] = ctl.n                                    # the tick of this member's own stat
            return real_member(self, name, identity)
        stack.enter_context(mock.patch.object(host.StagedHistory, '_confirm_member', confirm_member))
    real_intact, real_installed = host._intact, host._installed

    def intact(temporary, raw):
        try:
            return real_intact(temporary, raw)
        finally:
            ctl.intact_end = ctl.n

    def read_back(path, raw):
        try:
            return real_installed(path, raw)
        except host._BadInstall:
            ctl.bad_installs.append(Path(path).name)
            raise
    stack.enter_context(mock.patch.object(host, '_intact', intact))
    stack.enter_context(mock.patch.object(host, '_installed', read_back))
    if hasattr(host, '_copy_unchanged'):
        real_sweep = host._copy_unchanged

        def sweep(app, name, raw, snapshot):
            ctl.sweep_now[name] = ctl.n                                      # the tick of this copy's own stat: a third party that acts after it, before the call returns, is the residual
            return real_sweep(app, name, raw, snapshot)
        stack.enter_context(mock.patch.object(host, '_copy_unchanged', sweep))
    return stack


def residual(ctl, n, name):
    """Is a third-party action what put this syscall out of the oracle's reach?  ``syscall-tick``: it acted at the very tick, between our last look and the syscall."""
    if any(event['tick'] == n for event in ctl.tp):
        return 'residual:syscall-tick'
    return None


def copy_stat_window(ctl, name):
    """rc15b, stated: the kept copy of ``name`` was changed or removed at the tick of the member's own stat (``_confirm_member``), the one stat between the copy's confirmation and the unlink."""
    stat_tick = ctl.member_stat.get(name)
    return stat_tick is not None and any(e['label'].endswith('copy:' + name) and e['tick'] == stat_tick for e in ctl.tp)


def temp_after_the_check(ctl):
    """rc15b, stated: a third party changed the TEMPORARY file after its check (``_intact``, which precedes the guard) and before the rename: the rename installs what it left, and the read-back says so."""
    return any(e['label'].endswith('@temp') and e['tick'] >= ctl.intact_end >= 0 for e in ctl.tp)


def valid_journal(raw):
    entries = journal_entries(raw)
    return entries is not None and bool(entries) and all(isinstance(name, str) for name, _, _ in entries)


def moved(ctl, n, src, dst):
    """MOVED (rc15b, red team round 6 D): a journal moved aside as ``.unreadable*`` (by a rename, or on POSIX by the link that precedes the unlink) must be garbage at that moment.  A valid journal that
    appeared since the last look is a rollback nobody read: ``MOVED``.  (Called with the controller busy: it ticks nothing.)"""
    if ctl.klass(dst) != 'journal-aside' or ctl.klass(src) != 'journal':
        return
    raw = rd(src)
    if isinstance(raw, bytes) and valid_journal(raw):
        ctl.findings.append((residual(ctl, n, dst.name) or 'MOVED', 'tick %d: a valid journal is moved aside to %s without having been read' % (n, dst.name)))


def installed(ctl, n, src, dst, kind):
    """INSTALLED: what our rename puts at a destination is what that destination is for: a member holds bytes someone intended (the Load's, an original, or what a third party left on a member or
    a copy for the staging to take as its original, never what a third party put in our TEMPORARY file), a kept copy holds what its name says, the journal is valid, and nothing renames a folder."""
    if not src.name.startswith('.alpha02-load-'):
        return                                                           # a move (the journal aside), not an install of a temporary file
    if os.path.lexists(dst) and not dst.is_dir() and src.is_dir():
        return                                                           # a folder cannot be renamed over a file: the rename fails
    def verdict():
        if residual(ctl, n, dst.name):
            return residual(ctl, n, dst.name)
        if temp_after_the_check(ctl):
            ctl.wrong.append(dst.name)                                       # judged at the end: the read-back (``_installed``) must have said so
            return 'residual:temp-after-check'
        return 'INSTALLED'
    if src.is_dir():
        ctl.findings.append((verdict(), 'tick %d: a folder is renamed onto %s' % (n, dst.name)))
        return
    post = rd(src)
    if not isinstance(post, bytes):
        return
    taken = {e['post'] for e in ctl.tp if isinstance(e['post'], bytes) and not e['label'].endswith('@temp')}
    intended = set(NATIVE.values()) | {raw for raw in ORIGINALS.values() if raw is not None} | {raw for _, raw in COPIES} | taken
    if kind == 'member' and post not in intended:
        bad = 'bytes nobody intended on a member'
    elif kind == 'aside' and not sha(post).startswith(dst.name[:16]):
        bad = 'bytes that are not what the name of the kept copy says'
    elif kind == 'journal' and not valid_journal(post):
        bad = 'an invalid journal'
    else:
        return
    ctl.findings.append((verdict(), 'tick %d: %s: %s (%s)' % (n, dst.name, bad, post[:24])))


def destroys(ctl, n, op, src, dst):
    """The DESTROY oracle, at the moment of one of our syscalls (the third party's action of this tick, if any, has already happened)."""
    ctl.busy = True
    try:
        env = ctl.env
        pre = rd(dst)
        kind = ctl.klass(dst)
        if op == 'replace' and kind != 'temp':
            installed(ctl, n, src, dst, kind)
        if op == 'replace' and kind == 'journal-aside':
            moved(ctl, n, src, dst)
        if pre is None or pre == 'ERR' or kind == 'temp' or dst.is_dir():
            return
        if op == 'replace' and not src.is_file():
            return                                                       # the rename itself will fail: nothing is destroyed
        if op == 'replace' and rd(src) == pre:
            return                                                       # the same bytes: nothing is destroyed
        if kind == 'aside' and not sha(pre).startswith(dst.name[:16]):
            return                                                       # a content-addressed copy that does not hold what its name says is not a copy of anything
        files = tree(env)
        files.pop(dst, None)
        if src is not None:
            files.pop(src, None)
        elsewhere = {sha(raw) for raw in files.values()}
        name = dst.name
        if kind == 'journal':
            entries = journal_entries(pre)
            survivor = journal_entries(rd(src)) if op == 'replace' else []
            if entries is None:
                ok = sha(pre) in elsewhere                               # a journal nobody could read is moved aside (rc15b: linked as ``.unreadable`` first, then unlinked), never destroyed
            else:
                open_entries = [entry for entry in entries if entry not in (survivor or []) and not fulfilled(env, entry)]
                gone = [entry for entry in open_entries if dead(env, entry)]
                if gone:
                    ctl.dead.extend(entry[0] for entry in gone)              # dropped because its kept copy is not on the disk: the receipt must say so (``judge``)
                    open_entries = [entry for entry in open_entries if entry not in gone]
                # the accepted ambiguity: a third party rewrote the member with exactly the bytes the Load staged, which cannot be told from the staging's own write
                same = [entry for entry in open_entries if any(e['label'].endswith('live:' + entry[0]) and e['post'] == rd(env.live(entry[0])) for e in ctl.tp)]
                if open_entries and open_entries == same:
                    ctl.findings.append(('residual:same-bytes', 'tick %d: the journal is removed over %s, which a third party rewrote with the staged bytes' % (n, [e[0] for e in same])))
                    return
                ok = not open_entries
            why = 'the journal is destroyed while an entry it lists is neither fulfilled nor listed by the one that survives'
        elif sha(pre) in elsewhere:
            ok, why = True, ''
        elif kind == 'member' and (pre in NATIVE.values() or any(pre in obj.after.values() for obj in ctl.objs)):
            ok, why = True, ''                                           # reproducible: the Load's own incoming bytes, or what the staging itself installed
        elif kind == 'member' and ctl.phase == 'stage' and op == 'replace' and name in NATIVE:
            ctl.memory.append((n, name, pre))
            ok, why = True, ''                                           # the original of a REPLACED member: held in the record until the commit (by design not kept on disk); checked by ``settle_memory``
        else:
            ok, why = False, 'the bytes of ' + str(dst.relative_to(env.app)) + ' are on no other file'
        if not ok:
            kind_of = residual(ctl, n, name)
            if kind_of is None and op == 'unlink' and kind == 'member' and copy_stat_window(ctl, name):
                kind_of = 'residual:copy-stat-window'
            if kind_of is None and op == 'replace' and kind == 'journal' and temp_after_the_check(ctl):
                ctl.wrong.append(name)                                       # the journal's own temporary file, changed after its check: the rename installs what was left over the journal, and the read-back must say so
                kind_of = 'residual:temp-after-check'
            kind_of = kind_of or 'DESTROY'
            ctl.findings.append((kind_of, 'tick %d %s %s: %s' % (n, op, dst.relative_to(env.app), why)))
    finally:
        ctl.busy = False


# ---------------------------------------------------------------------------------------------------------------------------------------------------------------
# the flows
# ---------------------------------------------------------------------------------------------------------------------------------------------------------------
def run_flow(flow, env, ctl):
    """Run one flow inside ``ctl``'s patches.  Returns the receipts it produced: ``[(phase, receipt_or_error)]``.  Each receipt is judged the moment it is returned (no third party can
    act between the receipt and the check), and the commit's RELEASE is judged with it."""
    out = []
    request = object()
    ctl.hold = 'held-undo' in flow
    route = FIRST if flow.startswith('first') else LATER
    ledger = host.HistoryLedger() if 'commit' in flow else None
    forget()

    def got(phase, receipt):
        out.append((phase, receipt))
        if isinstance(receipt, dict):
            ctl.findings.extend(check_receipt(ctl, phase, receipt))
    try:
        staged = host.stage_cached_history(env.app, route, lambda: request, request)
    except (OSError, ValueError) as error:
        staged = None
        out.append(('stage', error))
    ctl.staged = staged
    if staged and ledger is not None:
        ledger.publish_pending('host', types.SimpleNamespace(sequence=7), staged)
        ctl.phase = 'commit'
        try:
            got('commit', ledger._commit('native-admission'))
        except (OSError, ValueError) as error:
            out.append(('commit', error))
    elif staged:
        ctl.phase = 'undo'
        try:
            out.append(('undo', staged.undo()))
        except (OSError, ValueError) as error:
            out.append(('undo', error))
    ctl.phase = 'exit'
    ctl.hold = 'held-exit' in flow                  # the put-back is still held at the first exit settlement: its receipt is the unsettled one, with every promise it makes
    if 'restart' in flow:
        entries = journal_entries(rd(env.journal) or b'') or []
        ctl.durable = {name for name, before, _ in entries if before is None or not dead(env, (name, before, None))}
        ctl.death = ctl.n
        forget()
    for _ in range(3):
        receipt = host.settle_report(env.app)
        got('exit', receipt)
        ctl.hold = False
        if receipt is None or receipt.get('status') != 'history-unsettled':
            break
    return out


# ---------------------------------------------------------------------------------------------------------------------------------------------------------------
# the receipts
# ---------------------------------------------------------------------------------------------------------------------------------------------------------------
def check_receipt(ctl, phase, receipt):
    """RECEIPT: every claim of one receipt matches the disk, read at the moment the receipt was returned.  For a commit that includes RELEASE: every set-aside copy of the committed record
    is on the disk with exactly its bytes, or the receipt names it (``unconfirmed``) and the record is held."""
    env = ctl.env
    findings = []
    status = receipt.get('status')
    if status == 'history-restored':
        for name in receipt.get('files', ()):
            live = rd(env.live(name))
            want = ORIGINALS.get(name)
            if live != want and live != 'ERR' and live not in [e['post'] for e in ctl.tp]:
                findings.append(('RECEIPT', 'history-restored says %s is back, the disk holds %r' % (name, live)))
        if env.journal.exists() and not any(e['label'].endswith('@journal') for e in ctl.tp):
            findings.append(('RECEIPT', 'history-restored with the journal still on the disk'))
    elif status == 'history-committed':
        unconfirmed = set(receipt.get('unconfirmed', ()))
        held = {id(obj) for objs in getattr(host, '_HELD', {}).values() for obj in objs}
        for obj in ctl.objs:
            for name in sorted(obj.bound):
                raw = obj.before.get(name)
                if raw is None or name not in obj.after or obj.after[name] is not None:
                    continue                                                 # not a stale member that was removed
                if rd(env.app / copy_name(name, raw)) == raw:
                    continue
                if name in unconfirmed and id(obj) in held:
                    continue                                                 # said so, and the record is held
                window = ctl.window.get(id(obj))
                swept = ctl.sweeps.get(id(obj)) or {}
                if swept:                                                    # rc15b: the residual is what happens AFTER the copy's own stat of the sweep, while the later copies are stat-ed
                    late = [e for e in ctl.tp if e['label'].endswith('copy:' + name) and name in swept and swept[name] < e['tick'] < window[1]]
                else:                                                        # rc15: the whole confirmation call
                    late = [e for e in ctl.tp if e['label'].endswith('copy:' + name) and window and window[0] <= e['tick'] < window[1]]
                findings.append(('residual:release-window' if late else 'RELEASE', 'the commit released the record that held %s, whose kept copy is not on the disk' % name))
    elif status == 'history-unsettled':
        detail = receipt.get('detail', '')

        def during_the_derivation(*ends):
            # a third party that acted while the claims were being read, on a file the claim is about, after that file was read: the claim was true when it was derived
            return ctl.derive is not None and any(e['label'].endswith(ends) and ctl.derive[0] <= e['tick'] < ctl.derive[1] for e in ctl.tp)
        for path in re.findall(r'its original is kept in (\S+?)\)', detail):
            raw = rd(path)
            if raw in (None, 'ERR') or not sha(raw).startswith(Path(path).name[:16]):
                findings.append(('residual:receipt-window' if during_the_derivation('copy:' + Path(path).name.split('-', 1)[1]) else 'RECEIPT',
                                 'the receipt says the original is kept in %s, which does not read back' % path))
        promised = []
        if 'They are put back automatically' in detail:
            promised = list(receipt.get('files', ()))
        found = re.search(r'put back automatically at the next launcher start or Load: ((?:[A-Za-z0-9_.-]+, )*[A-Za-z0-9_.-]+)\. ', detail)
        if found:
            promised += [part.strip() for part in found.group(1).split(',')]
        listed = journal_entries(rd(env.journal) or b'') or []
        for name in promised:
            entry = [e for e in listed if e[0] == name]
            if not entry:
                findings.append(('residual:receipt-window' if during_the_derivation('journal') else 'RECEIPT',
                                 'the receipt promises an automatic put-back of %s, which the journal on the disk does not list' % name))
            elif entry[0][1] is not None and rd(env.app / (ASIDE + '/' + entry[0][1][:16] + '-' + name)) in (None, 'ERR'):
                findings.append(('residual:receipt-window' if during_the_derivation('copy:' + name) else 'RECEIPT',
                                 'the receipt promises an automatic put-back of %s, whose kept copy is not on the disk' % name))
    return findings


def quiet(env):
    """Fresh launchers settle what is left, until nothing is (as the red team's ``settle_quiet``)."""
    out = []
    for _ in range(8):
        forget()
        with mock.patch('time.sleep', lambda s: None):
            receipt = host.settle_report(env.app)
        out.append(receipt)
        if receipt is None:
            break
    return out


# ---------------------------------------------------------------------------------------------------------------------------------------------------------------
# the third party
# ---------------------------------------------------------------------------------------------------------------------------------------------------------------
def target_path(env, target):
    kind, _, name = target.partition(':')
    if kind == 'live':
        return env.live(name)
    if kind == 'copy':
        raw = dict((*STALE, (M_REPL, ORIG_REPL)))[name]
        return env.app / copy_name(name, raw)
    if kind == 'journal':
        return env.journal
    if kind == 'unreadable':
        return env.journal.with_name(env.journal.name + '.unreadable')
    if kind == 'temp':
        found = sorted(env.app.rglob('.alpha02-load-*'))
        return found[0] if found else env.app / CURRENT / '.alpha02-load-none'
    raise KeyError(target)


TARGETS = (*('live:' + name for name in MEMBERS), *('copy:' + name for name, _ in (*STALE, (M_REPL, ORIG_REPL))), 'journal', 'unreadable', 'temp')


def payloads(target, journal_raw):
    """The bytes each content action writes at ``target``: incoming (what the flow is about to write there, or the file a flow of this kind would), before (what it held before the flow), other."""
    kind, _, name = target.partition(':')
    if kind == 'live':
        return dict(incoming=NATIVE.get(name), before=ORIGINALS.get(name))
    if kind == 'copy':
        return dict(incoming=NATIVE.get(name), before=dict((*STALE, (M_REPL, ORIG_REPL)))[name])
    if kind == 'journal':
        return dict(incoming=journal_raw, before=None)
    return dict(incoming=None, before=None)


def action(target, act, journal_raw):
    """``(label, callable(env))``; the callable returns the target's bytes after the action ('DIR' for a directory), or False when nothing changed."""
    data = payloads(target, journal_raw)

    def run(env):
        path = target_path(env, target)
        path.parent.mkdir(parents=True, exist_ok=True)
        if act in ('write-incoming', 'write-before', 'write-other'):
            raw = data['incoming'] if act == 'write-incoming' else data['before'] if act == 'write-before' else OTHER
            if raw is None or path.is_dir():
                return False
            path.write_bytes(raw)
            return raw
        if act == 'truncate':
            if not path.is_file():
                return False
            path.write_bytes(b'')
            return b''
        if act == 'delete':
            if not path.is_file():
                return False
            path.unlink()
            return None
        if path.is_dir():
            return False
        if path.is_file():
            path.unlink()
        path.mkdir()
        return 'DIR'
    return act + '@' + target, run


def baseline(flow):
    """One run without a third party: ``(ctl, receipts, findings)``: the ticks, the state at every tick, and what the oracle finds with nothing disturbing the flow."""
    with tempfile.TemporaryDirectory() as root:
        env = Env(root)
        ctl = Ctl(env, record=True)
        with install(ctl):
            receipts = run_flow(flow, env, ctl)
        findings = judge(ctl, flow, receipts)
        return ctl, receipts, findings


def judge(ctl, flow, receipts):
    """The oracle's verdict on one finished flow (the receipts were judged as they were returned)."""
    ctl.settle_memory(ctl.n + 1)
    findings = list(ctl.findings)
    said = ' '.join(str(receipt.get('detail', '')) + ' ' + ' '.join(receipt.get('files', ())) for _, receipt in receipts if isinstance(receipt, dict))
    for name in sorted(set(ctl.wrong)):
        if name not in ctl.bad_installs:
            findings.append(('INSTALLED', 'a third party\'s bytes were installed on %s and the read-back after the rename did not say so' % name))
    for name in sorted(set(ctl.dead)):
        if name not in said:
            findings.append(('RECEIPT', 'the journal entry of %s was dropped (its kept copy is not on the disk) and no receipt says so' % name))
    return findings


def cells(flow, base):
    """Every (tick, target, action) whose action would change something at that tick of the baseline run (an action that changes nothing is not a cell)."""
    journals = [snap['journal'] for _, _, _, snap in base.snapshots if snap['journal']]
    journal_raw = journals[-1] if journals else None
    items = []
    for n, kind, arg, snap in base.snapshots:
        for target in TARGETS:
            exists = bool(snap[target if not target.startswith(('live:', 'copy:')) else target])
            exists = exists or (target.startswith(('live:', 'copy:', 'journal', 'unreadable')) and snap[target] is not None)
            data = payloads(target, journal_raw)
            seen = set()
            for act in ACTIONS:
                if act in ('write-incoming', 'write-before'):
                    raw = data['incoming' if act == 'write-incoming' else 'before']
                    if raw is None or (target == 'temp' and not exists):
                        continue
                elif act == 'write-other':
                    raw = OTHER
                    if target == 'temp' and not exists:
                        continue
                else:
                    raw = None
                    if act in ('truncate', 'delete') and not exists:
                        continue
                    if act == 'directory' and target == 'temp' and not exists:
                        continue
                if act.startswith('write') and raw in seen:
                    continue
                seen.add(raw)
                items.append((n, target, act, journal_raw))
    return items


def run_cell(flow, n, target, act, journal_raw):
    """One cell.  Returns ``(fired, findings, ctl)``."""
    with tempfile.TemporaryDirectory() as root:
        env = Env(root)
        label, run = action(target, act, journal_raw)
        ctl = Ctl(env, plan={n: [(label, run)]})
        with install(ctl):
            receipts = run_flow(flow, env, ctl)
        if not ctl.tp:
            return False, [], ctl
        findings = judge(ctl, flow, receipts)
        settled = quiet(env)
        findings += end_state(ctl, flow, env, settled)
        return True, findings, ctl


def tempfiles(env):
    for path in env.app.rglob('.alpha02-load-*'):
        yield str(path.relative_to(env.app))


def end_state(ctl, flow, env, settled):
    out = []
    left = [path for path in tempfiles(env) if not (env.app / path).is_dir() or not any(e['post'] == 'DIR' for e in ctl.tp)]
    if left:
        out.append(('TMP', 'after the quiet settlement ' + str(left)))
    directory = any(event['post'] == 'DIR' for event in ctl.tp)
    if not directory and (settled[-1] is None or settled[-1].get('status') == 'history-restored') and env.journal.exists():
        out.append(('END', 'the journal remains with nothing reported'))
    if 'commit' not in flow:
        for name, original in ORIGINALS.items():
            live = rd(env.live(name))
            touched = [e for e in ctl.tp if e['label'].endswith('live:' + name)]
            if live == 'ERR' or any(event['post'] == 'DIR' for event in touched):
                continue
            if 'restart' in flow and ctl.death is not None and live != original and live not in [e['post'] for e in ctl.tp] and any(
                    e['tick'] >= ctl.death and e['label'].endswith(('@journal', 'copy:' + M_REPL)) for e in ctl.tp):
                out.append(('residual:record-damaged-after-death', '%s: the journal or kept copy a restarted launcher was to read was changed by a third party first' % name))
                continue
            if 'restart' in flow and ctl.durable is not None and name not in ctl.durable and live != original and live not in [e['post'] for e in ctl.tp]:
                out.append(('residual:not-durable-at-death', '%s was not durable (journal entry and kept copy) when the process died; the in-process undo reported the failure' % name))
                continue
            if live != original and live not in [e['post'] for e in ctl.tp]:
                out.append(('END', '%s ends as %r, not as it was (%r)' % (name, live, original)))
    return out


def classify(findings):
    kinds = collections.Counter(kind for kind, _ in findings)
    return kinds


def run_matrix(flows=FLOWS, stride=1, progress=None, targets=None, actions=None):
    """Every cell of every flow (every ``stride``-th when sampling).  Returns ``(counts, violations, ticks)``: counts per flow and class, the first violations
    (flow, tick, target, action, finding), and the ticks of each flow."""
    counts = collections.Counter()
    violations = []
    totals = {}
    for flow in flows:
        base, receipts, findings = baseline(flow)
        if findings:
            violations.append((flow, 'baseline', None, None, findings[0]))
        items = [item for item in cells(flow, base) if (targets is None or item[1].partition(':')[0] in targets) and (actions is None or item[2] in actions)][::stride]
        totals[flow] = base.n
        for index, (n, target, act, journal_raw) in enumerate(items):
            fired, found, ctl = run_cell(flow, n, target, act, journal_raw)
            if not fired:
                counts[(flow, 'not-fired')] += 1
                continue
            counts[(flow, 'cells')] += 1
            for kind, detail in found:
                counts[(flow, kind)] += 1
                if not kind.startswith('residual:') and len(violations) < 40:
                    violations.append((flow, n, target, act, (kind, detail)))
            if progress and index % 1000 == 0:
                progress(flow, index, len(items))
    return counts, violations, totals


RESIDUALS = {'residual:syscall-tick', 'residual:release-window', 'residual:copy-stat-window', 'residual:temp-after-check', 'residual:receipt-window', 'residual:same-bytes', 'residual:not-durable-at-death', 'residual:record-damaged-after-death'}
STRIDE = 11          # the unit test samples every 11th cell of every flow; ``python3 -m tests.test_alpha5_nr_c_matrix_rc15`` runs them all


class Matrix(unittest.TestCase):
    def setUp(self):
        forget()
        self.addCleanup(forget)

    def test_every_flow_is_clean_without_a_third_party(self):
        for flow in FLOWS:
            base, receipts, findings = baseline(flow)
            self.assertEqual(findings, [], flow)
            self.assertGreater(base.n, 60, flow)

    def test_the_matrix_has_nothing_beyond_the_stated_residuals(self):
        """Every flow, every target, every action, every STRIDE-th cell (all of them with ``-m``): only the residual classes of the module docstring may appear."""
        counts, violations, totals = run_matrix(stride=STRIDE)
        self.assertEqual(violations, [])
        for flow in FLOWS:
            self.assertGreater(counts[(flow, 'cells')], 200, flow)
        self.assertEqual({kind for (_, kind) in counts if kind.startswith('residual:')} - RESIDUALS, set())

    def test_every_tick_of_both_staging_routes_against_every_action_on_the_kept_copies(self):
        """The paths Sol's case is about, with no sampling: the kept copies at every tick of both routes, the undo and the exit."""
        counts, violations, totals = run_matrix(('later', 'first', 'later+commit', 'first+commit'), targets={'copy'})
        self.assertEqual(violations, [])
        for flow in ('later', 'first', 'later+commit', 'first+commit'):
            self.assertGreater(counts[(flow, 'cells')], 500, flow)
        self.assertEqual({kind for (_, kind) in counts if kind.startswith('residual:')} - {'residual:syscall-tick', 'residual:release-window', 'residual:copy-stat-window', 'residual:temp-after-check'}, set())      # the stated windows only, each one look wide


class CatchesTheMutants(unittest.TestCase):
    """The matrix is only worth having if it finds what it was written for: rc14's behaviour, put back into the code piece by piece, is flagged."""

    def setUp(self):
        forget()
        self.addCleanup(forget)

    def kinds(self, violations):
        return {finding[0] for *_, finding in violations}

    def test_without_the_confirmation_before_the_removal_sols_case_is_flagged(self):
        """rc14: the member's guard only.  A third party removes the first kept copy while the second is written: the members are unlinked with the originals on no other file."""
        with mock.patch.object(host.StagedHistory, '_confirm_copy', lambda self, name, raw: None):
            counts, violations, totals = run_matrix(('later', 'first'), targets={'copy'}, actions={'delete', 'truncate', 'directory'})
        self.assertIn('DESTROY', self.kinds(violations))
        self.assertTrue(any(target.startswith('copy:') and finding[1].find('unlink') >= 0 for _, _, target, _, finding in violations if finding[0] == 'DESTROY'), violations[:3])

    def test_without_the_check_of_the_temporary_file_a_tampered_install_is_flagged(self):
        """rc14: a temporary file that a third party changed between its fsync and the rename is installed as it is."""
        with mock.patch.object(host, '_intact', lambda temporary, raw: None):
            counts, violations, totals = run_matrix(('later', 'first+commit'), targets={'temp'}, actions={'write-other', 'truncate', 'directory'})
        self.assertIn('INSTALLED', self.kinds(violations))

    def test_with_the_copy_confirmed_before_the_guard_a_tampered_copy_is_flagged(self):
        """The order of the first rc15 draft (the copy read, THEN the member's guard, then the unlink): the guard's ticks are a window in which the copy can go."""
        real_revalidate = host.StagedHistory._revalidate

        def revalidate(self, name, now, identity):
            if name in self.bound and name not in self.before and isinstance(now, bytes):
                try:
                    host._backup(self.app, name, host._hex(now))                  # the draft's copy check (ticked reads), made before the guard
                except host._BackupLost as lost:
                    raise OSError(errno.EIO, name + ': its kept copy is gone (' + str(lost) + ')')
            return real_revalidate(self, name, now, identity)
        with mock.patch.object(host.StagedHistory, '_confirm_copy', lambda self, name, raw: None), mock.patch.object(host.StagedHistory, '_revalidate', revalidate):
            counts, violations, totals = run_matrix(('later',), targets={'copy'}, actions={'delete', 'truncate'})
        self.assertIn('DESTROY', self.kinds(violations))

    def test_without_the_check_at_the_commit_the_release_is_flagged(self):
        with mock.patch.object(host, '_confirm_set_aside', lambda staged: []):
            counts, violations, totals = run_matrix(('later+commit', 'first+commit'), targets={'copy'}, actions={'delete', 'truncate'})
        self.assertIn('RELEASE', self.kinds(violations))

    def test_with_the_temporary_file_checked_after_the_guard_a_member_rewritten_in_between_is_flagged(self):
        """rc15 (A and C of the red team's round 6): ``_intact`` between the guard and ``os.replace``: its ``os.lstat`` and ``open`` are two ticks in which a member can be rewritten and then destroyed unread."""
        real_intact, real_guarded = host._intact, host._replace_guarded

        def guarded(root, name, raw, guard, done=None):
            def late():
                guard()
                parent = Path(root) / Path(name).parent
                real_intact(sorted(parent.glob('.alpha02-load-*'), key=lambda p: p.stat().st_mtime_ns)[-1], raw)        # the draft's order: the check after the guard
            return real_guarded(root, name, raw, late, done)
        with mock.patch.object(host, '_intact', lambda temporary, raw: None), mock.patch.object(host, '_replace_guarded', guarded):
            counts, violations, totals = run_matrix(('later',), targets={'live'}, actions={'write-other', 'truncate'})
        self.assertIn('DESTROY', self.kinds(violations))

    def test_without_the_stat_of_the_member_after_its_copy_a_member_rewritten_in_between_is_flagged(self):
        """rc15 (B): the copy's confirmation (``os.lstat``, ``open``) between the guard and the unlink: two ticks in which the member can be rewritten and then unlinked unread."""
        with mock.patch.object(host.StagedHistory, '_confirm_member', lambda self, name, identity: None):
            counts, violations, totals = run_matrix(('first',), targets={'live'}, actions={'write-other', 'truncate'})
        self.assertTrue(any(finding[0] == 'DESTROY' and 'unlink' in finding[1] for *_, finding in violations), violations[:3])

    def test_without_the_final_sweep_a_copy_that_goes_after_its_confirmation_releases_the_record(self):
        """rc15 (F-B): the copies are confirmed one after another; one removed after its confirmation and before the release is not noticed."""
        with mock.patch.object(host, '_copy_unchanged', lambda app, name, raw, snapshot: True):
            counts, violations, totals = run_matrix(('later+commit', 'first+commit'), targets={'copy'}, actions={'delete', 'truncate'})
        self.assertIn('RELEASE', self.kinds(violations))

    def test_with_the_promise_taken_from_the_listing_the_receipt_is_flagged(self):
        """rc14: a journal that lists the member promises the put-back, whatever state its kept copy is in."""
        real = host._kept_members

        def from_the_listing(app):
            return [(name, text, True if promise == 'lost' else promise) for name, text, promise in real(app)]
        with mock.patch.object(host, '_kept_members', from_the_listing):
            counts, violations, totals = run_matrix(('later+held-undo+held-exit',), targets={'copy'}, actions={'delete', 'truncate', 'directory'})
        self.assertIn('RECEIPT', self.kinds(violations))


if __name__ == '__main__':
    flows = [a for a in sys.argv[1:] if a in FLOWS] or FLOWS
    stride = next((int(a.split('=')[1]) for a in sys.argv[1:] if a.startswith('--stride=')), 1)
    counts, violations, totals = run_matrix(flows, stride, progress=lambda flow, i, n: print('  ', flow, i, '/', n, file=sys.stderr))
    for flow in flows:
        print(flow, 'ticks', totals.get(flow), dict(sorted((kind, count) for (name, kind), count in counts.items() if name == flow)))
    for item in violations[:20]:
        print('VIOLATION', item)
