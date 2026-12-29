"""V1.2: at a start of the launcher, copies in the checkpoint folder that nothing reads any more are removed.

One long session left 659 files and 209 MB in that folder.  Two kinds hold most of it and serve no later start:

* ``map-native-<sha>.sav``: a private copy of the World Map save of every encounter return.  Nothing opens it again; a Co-op Load takes the
  save in ``core/user/save`` with its ``map-<sha>.json``.
* ``map-return-original/``: the originals of every landscape export (``export-<sha>.json`` naming ``<sha>.bin`` files).  Only the Bunker capture
  right after that return reads them, by a record of the running game (its process and start identity), so none is of use once that game closed.

Removed are the first kind beyond the newest ``KEEP_NATIVE``, the export records beyond the newest ``KEEP_EXPORTS`` and the ``.bin`` files no
remaining record names.  "Newest" is by the file's own date (the records carry no clock time), in whole seconds, and every file of the boundary
second stays: in a copied folder whose files all have one date, all of them stay.

A file is removed only when it is an ordinary file whose whole name is one of these and whose content fits that name; every file that would go is
checked before the first one is removed, and one that fails stays by itself.  Everything else in the folder stays (the campaign records, the
automatic checkpoints, the recovery copies of the native cache).  Player saves are not in this folder and are never touched.  Nothing is done
while a game runs from the installation or while that cannot be told, or when the folder or its archive is a link or a junction.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import stat

from tools import campaign_save_recovery as running

ARCHIVE = 'map-return-original'
KEEP_NATIVE = 4
KEEP_EXPORTS = 2
_NATIVE = re.compile(r'map-native-([0-9a-f]{64})\.sav')
_EXPORT = re.compile(r'export-([0-9a-f]{64})\.json')
_BIN = re.compile(r'([0-9a-f]{64})\.bin')
_RECORD_LIMIT = 65536


def _list(folder, pattern):
    """(second, path, size, the hash in the name) of the ordinary files of this kind; a link is not one."""
    try:
        names = os.listdir(folder)
    except FileNotFoundError:
        return []
    rows = []
    for name in sorted(names):
        match = pattern.fullmatch(name)
        if match:
            try:
                info = os.lstat(folder/name)
            except OSError:
                continue
            if stat.S_ISREG(info.st_mode):
                rows.append((info.st_mtime_ns // 1_000_000_000, folder/name, info.st_size, match[1]))
    return rows


def _older(rows, keep):
    if len(rows) <= keep:
        return []
    boundary = sorted((row[0] for row in rows), reverse=True)[keep - 1]
    return [row for row in rows if row[0] < boundary]


def _digest(path):
    value = hashlib.sha256()
    with open(path, 'rb') as stream:
        while block := stream.read(1 << 20):
            value.update(block)
    return value.hexdigest()


def _record(path, size):
    """(the frame's hash, the member hashes) of an export record; ValueError when it is not one, OSError when it cannot be read."""
    if size > _RECORD_LIMIT:
        raise ValueError('not an export record')
    with open(path, 'rb') as stream:
        data = json.loads(stream.read(_RECORD_LIMIT + 1))
    if (not isinstance(data, dict) or set(data) != {'frame', 'members'} or not isinstance(data['frame'], str)
            or not isinstance(data['members'], dict) or not all(isinstance(value, str) for value in data['members'].values())):
        raise ValueError('not an export record')
    return hashlib.sha256(bytes.fromhex(data['frame'])).hexdigest(), set(data['members'].values())


def _plan(root):
    """(files that would go by name, date and record, names that could not be judged)."""
    archive = root/ARCHIVE
    going = _older(_list(root, _NATIVE), KEEP_NATIVE)
    unsure = []
    records, named, unread = [], set(), False
    for row in _list(archive, _EXPORT):
        try:
            frame, members = _record(row[1], row[2])
        except OSError:
            unread = True                       # what it names is not known today: no .bin goes at this start
            unsure.append(row[1].name)
            continue
        except (ValueError, RecursionError):
            unsure.append(row[1].name)          # nothing can use it either; it stays, and protects no file
            continue
        if frame == row[3]:
            records.append((*row, members))
        else:
            named |= members
            unsure.append(row[1].name)
    old = _older(records, KEEP_EXPORTS)
    going_paths = {row[1] for row in old}
    for row in records:
        if row[1] not in going_paths:
            named |= row[4]
    going_records = [row[:4] for row in old]
    bins = [] if unread else [row for row in _list(archive, _BIN) if row[3] not in named]
    # records first: an interrupted cleanup leaves unnamed files for the next one, never a record without its files
    return going, going_records, bins, unsure


def _own(folder, parent):
    return not os.path.islink(folder) and os.path.normcase(os.path.realpath(folder)) == os.path.normcase(
        os.path.join(os.path.realpath(parent), folder.name))


def clean(app, checkpoints, windows=None):
    """Returns None when nothing was to do, else {removed, bytes, left, names} or {skipped: why} or {error: what}.  Never raises.
    ``windows`` as for ``campaign_save_recovery.game_running``."""
    try:
        root = Path(checkpoints)
        native, records, bins, unsure = _plan(root)
        if not (native or records or bins):
            return None
        busy = running.game_running(app, windows)
        if busy is None:
            return dict(skipped='whether the game is running cannot be told')
        if busy:
            return dict(skipped='a game runs from this folder')
        archive = root/ARCHIVE
        if not _own(root, root.parent) or os.path.lexists(archive) and not _own(archive, root):
            return dict(skipped='linked folder')
        # Every content check comes before the first removal.
        going, left = [], list(unsure)
        for rows, content in ((native, True), (records, False), (bins, True)):
            for _, path, size, named in rows:
                try:
                    if content and _digest(path) != named:
                        left.append(path.name)
                        continue
                except OSError:
                    left.append(path.name)
                    continue
                going.append((path, size))
        removed = total = 0
        for path, size in going:
            try:
                os.unlink(path)
            except OSError:
                left.append(path.name)
                continue
            removed += 1
            total += size
        return dict(removed=removed, bytes=total, left=len(left), names=left[:10])
    except Exception as error:                  # a cleanup never keeps the launcher from starting
        return dict(error=(type(error).__name__ + ': ' + str(error))[:200])
