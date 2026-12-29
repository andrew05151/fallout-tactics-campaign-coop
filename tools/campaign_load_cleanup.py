"""V1.1: at a start of the launcher, old area-change saves are removed from ``core/user/alpha02-load``.

Every change of area leaves a save of about 2.8 MB there (``FOTCoopEntry-*.sav``, and ``FOTCoopMap-*.sav`` for the World Map save): 128 files and
365 MB after one long test.  Only the running session reads them: its workers take the path from the running game, and what a later
start can use has by then been copied elsewhere (the automatic saves in ``core/user/save``, the records and ``map-native-*`` files of the
checkpoint folder).  A checkpoint ``receipt.json`` may name one of them in its record of what was observed; nothing opens it again.

Removed are only ordinary files directly in that folder whose whole name is one the co-op code gives these two kinds (with its
``.coop.json`` beside it), older than the newest ``KEEP``.  Nothing is done while a game runs from the folder or while that cannot be told,
or when a link or a junction leads to the folder: it can be another installation's.  A file that cannot be removed stays.
"""
import os
from pathlib import Path
import re
import stat

from tools import campaign_save_recovery as running

FOLDER = 'core/user/alpha02-load'
KEEP = 4                        # the newest area-change saves stay: the last session's, for a look after a problem
_SAVE = re.compile(r'FOTCoop(?:Entry|Map)-[0-9a-f]{8}-[0-9a-f]{8}-[0-9a-f]{32}\.sav')
_SIDE = '.coop.json'


def _ordinary(path):
    info = os.lstat(path)
    return info if stat.S_ISREG(info.st_mode) else None


def _own(app, folder):
    return os.path.normcase(os.path.realpath(folder)) == os.path.normcase(os.path.join(os.path.realpath(app), *FOLDER.split('/')))


def clean(app, windows=None, keep=KEEP):
    """Returns None when nothing was to do, else {removed, bytes, left} or {skipped: why}.  Never raises.  ``windows`` as for
    ``campaign_save_recovery.game_running``."""
    folder = Path(app)/FOLDER
    try:
        names = os.listdir(folder)
    except OSError:
        return None
    saves = []
    for name in names:
        if _SAVE.fullmatch(name):
            try:
                info = _ordinary(folder/name)
            except OSError:
                continue
            if info:
                saves.append((info.st_mtime_ns, name, info.st_size))
    old = sorted(saves, reverse=True)[keep:]
    if not old:
        return None
    try:
        busy = running.game_running(app, windows)
        if busy is None:
            return dict(skipped='whether the game is running cannot be told')
        if busy:
            return dict(skipped='a game runs from this folder')
        if not _own(app, folder):
            return dict(skipped='linked folder')
    except OSError as error:
        return dict(skipped=type(error).__name__)
    removed = total = left = 0
    for _, name, size in old:
        try:
            os.unlink(folder/name)
        except OSError:
            left += 1
            continue
        removed += 1
        total += size
        try:
            if _ordinary(folder/(name + _SIDE)):
                os.unlink(folder/(name + _SIDE))
        except OSError:
            pass
    return dict(removed=removed, bytes=total, left=left)
