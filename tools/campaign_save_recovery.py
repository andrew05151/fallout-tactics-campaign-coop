"""Release V1: when the launcher starts, a save that an interrupted write left set aside takes its name again.

The game (``tools/campaign_save_set_aside.py``) renames a save to ``<name>.sav.fotold`` before it writes over it, and removes that
file only when the new one is complete and on the disk.  A ``.fotold`` file that is still there means the writing never ended:
the game or the computer stopped.  Then the set-aside file is the last save known to be complete: it takes its name again, and
whatever stands under that name is kept beside it as ``<name>.sav.fotnew`` (not listed by the game; nothing is overwritten).

A ``.fotdone`` file with content is a superseded save whose removal did not happen.  An empty one is a mark the game leaves when
a complete save was written and the set-aside file could not be removed: with the save present, that ``.fotold`` is the
superseded one, and it is removed, then the mark.  Nothing is done while a game runs from the folder or while that cannot be
told, or in a save folder that a link or a junction leads to: it can be another installation's.
"""
import os
from pathlib import Path
import re
import stat

SAVES = 'core/user/save'
_SET_ASIDE = re.compile(r'(?P<save>.+\.sav)\.(?P<kind>fotold|fotdone)', re.IGNORECASE)
_GENERIC_WRITE = 0x40000000
_HELD = (32, 33)                                # ERROR_SHARING_VIOLATION, ERROR_LOCK_VIOLATION


def windows_game_running(program, open_error, running_images):
    """True, False, or None when it cannot be told.  ``open_error(path, access)`` is the Windows error of opening the file (0 when
    it opens) and ``running_images()`` the program files of the running processes: both are the installer's.  Only a program
    under the name of the game's counts, so the launcher's own processes never do.  A refused opening means a running game only
    for a sharing violation; "access denied" (a read-only file, a folder of another user) says nothing, and then the list of
    processes decides."""
    program = Path(program)
    if not program.is_file():
        return False
    try:
        images = running_images()
        for image in images:
            if image.replace('\\', '/').rsplit('/', 1)[-1].casefold() == program.name.casefold():
                try:
                    if os.path.samefile(image, program):
                        return True
                except OSError:
                    pass
        code = open_error(program, _GENERIC_WRITE)
    except OSError:
        return None
    if code in _HELD:
        return True
    return False if code == 0 or images else None


def game_running(app, windows=None):
    """Whether a BOS.exe of this folder is running: its save folder is then the game's own.  None when that cannot be told.
    ``windows`` is (open_error, running_images) for ``windows_game_running``."""
    program = Path(app)/'BOS.exe'
    if os.name == 'nt':
        return windows_game_running(program, *windows) if windows else None
    for process in Path('/proc').iterdir():
        try:
            if (process.name.isdigit() and (process/'comm').read_text().strip() == 'BOS.exe'
                    and (process/'cwd').resolve() == Path(app).resolve()):
                return True
        except OSError:
            continue
    return False


def _own(app, folder):
    """Whether no link or junction leads from the game folder to its save folder."""
    return os.path.normcase(os.path.realpath(folder)) == os.path.normcase(os.path.join(os.path.realpath(app), *SAVES.split('/')))


def _free(folder, name):
    for number in ('', *'23456789'):
        if not os.path.lexists(folder/(name + number)):
            return folder/(name + number)
    raise OSError('no free name for the unfinished file')


def _file(path):
    """The size of the ordinary file at ``path``; None when there is none."""
    if path is None:
        return None
    info = os.lstat(path)
    return info.st_size if stat.S_ISREG(info.st_mode) else None


def _recover_one(folder, save, old, done):
    """The rows for one save name, from its ``.fotold`` and ``.fotdone`` files (either may be None)."""
    target = folder/save
    aside = old or done
    superseded = False
    try:
        old = old if _file(old) is not None else None
        size = _file(done)
        done = done if size is not None else None
        present = os.path.lexists(target)
        if done and size == 0:                  # the mark: never a save
            superseded = bool(old and present)
            if superseded:
                os.unlink(old)
                os.unlink(done)
                return [(save, 'superseded-removed', '')]
            os.unlink(done)
            done = None
            if not old:
                return [(save, 'superseded-removed', '')]
        aside = old or done
        if aside is None:
            return []
        if present and not old:
            os.unlink(done)
            return [(save, 'superseded-removed', '')]
        kept = ''
        if present:
            unfinished = _free(folder, save + '.fotnew')
            os.rename(target, unfinished)
            kept = unfinished.name
        os.rename(aside, target)
    except OSError as error:
        kind = 'superseded-left: ' if superseded else 'left-as-found: '
        return [(save, kind + type(error).__name__, aside.name)]
    rows = [(save, 'restored', kept)]
    if old and done:                            # the set-aside file was the newer of the two
        try:
            os.unlink(done)
            rows.append((save, 'superseded-removed', ''))
        except OSError as error:
            rows.append((save, 'superseded-left: ' + type(error).__name__, done.name))
    return rows


def recover(app, windows=None):
    """Returns rows of (save name, what was done, a file name).  The file name is where the unfinished write is kept ("restored")
    or the set-aside file that is still there ("left-as-found").  Never raises."""
    rows = []
    folder = Path(app)/SAVES
    try:
        names = sorted(os.listdir(folder))
        if not any(map(_SET_ASIDE.fullmatch, names)):
            return rows
        running = game_running(app, windows)
        if running is None:
            return [('', 'undecided: whether the game is running', '')]
        if running:
            return rows
        own = _own(app, folder)
    except OSError:
        return rows
    found = {}
    for name in names:
        match = _SET_ASIDE.fullmatch(name)
        if match:
            found.setdefault(match['save'], {})[match['kind'].lower()] = folder/name
    for save, asides in found.items():
        old, done = asides.get('fotold'), asides.get('fotdone')
        if own:
            rows += _recover_one(folder, save, old, done)
            continue
        try:
            marked = done is not None and _file(done) == 0 and os.path.lexists(folder/save)
        except OSError:
            marked = False
        if old and not marked:
            rows.append((save, 'left-as-found: linked save folder', old.name))
    return rows


def notice(rows):
    """The lines the player sees."""
    lines = []
    for name, done, file in rows:
        title = name[:-4]
        if done == 'restored':
            lines.append(f'Co-op: saving "{title}" did not finish last time. The previous save is back under that name.')
            if file:
                lines.append(f'Co-op: what that last attempt wrote is kept in core/user/save as "{file}". It may be newer and complete, '
                             f'or unfinished. To try it, rename it to another name ending in .sav (for example "{title} newer.sav") '
                             'and load it.')
        elif done.startswith('left-as-found'):
            lines.append(f'Co-op: saving "{title}" did not finish, and the previous save could not be put back yet. It is kept '
                         f'in core/user/save as "{file}".')
    return lines
