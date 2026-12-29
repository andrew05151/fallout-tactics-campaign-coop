"""V1.1: the latest save of THIS campaign, for the Host's return to the lobby after a game over.

The game (``tools/campaign_game_over_return.py``) asks with a serial and a tick in its state words; the Host's launcher answers in a
small file under ``core/user/alpha02-load``.  Nothing in the game is written by the launcher and no save is changed.

**Which saves count.**  The save the Host last loaded (Load Campaign, or LOAD GAME inside the game) and the files of its save
folder that are new or changed since that Load was prepared; after a New Campaign, since its start was prepared.  The folder is
noted then (names, write times, sizes), which is before the first save of the campaign can be written.  A file's write time
compared with the clock decides nothing: a save of another campaign with a time in the future (a clock that was ahead, a copy
that kept old times) is in the note and is never taken, however new it looks, and after loading an older save the later ones of
the abandoned course are not taken either.  A New Campaign or a menu Load moves the game's episode serial; every Load the player
chooses is a new native request naming a file of the save folder (a transition's own capture names a file of the launcher's
folder and does not count).  QuickSave is left out (co-op refuses it).  A Load belongs to the menu episode it was asked in: a
preparation that finishes for an abandoned Load is not counted for the campaign started after it.  A launcher that started or
attached after the game knows only what it sees written from then on.

**Nothing written after the defeat.**  When the end screen of a death or failure is first seen, the save folder is noted
(names, write times, sizes).  The answer takes only files that are still as noted, whatever the clock did meanwhile.

**Which one.**  The one written last that the launcher itself could load: it runs the same selection and preparation as a Load
from the chooser, without writing anything into the game's folders.  A file that fails is passed over for the next one.  Without
any, the answer says so; it also says when a newer one could not be loaded.  "Last" is the order in which the launcher's passes
saw the files appear or change (it looks about once a second), so a clock set back during the session does not reorder them; only
files first seen in the same look are ordered by their write times.
"""
import stat
import struct
import time

from tools import campaign_alpha5_state as alpha5
from tools import campaign_bunker_load as load
from tools import campaign_load_host as host
from tools.campaign_load_payload import plain_save_name

ASK = alpha5.V11_DEFEAT                    # +0 serial, +4 tick of the request (campaign_game_over_return)
END_SCREEN = alpha5.GAMEOVER + 4           # +0 the kind (1 death, 2 failure), +4 the window while that screen is up
EPISODE = host.EPISODE
FOLDER = 'core/user/save'
ANSWER = 'core/user/alpha02-load/latest-save.bin'
MAGIC = b'A2LAST01'
NAME_BYTES = 260
LOOK_SECONDS = 1.0                        # between two looks at the save folder while nothing is asked (a look is one stat a file)
ANSWER_SIZE = 24 + NAME_BYTES             # magic, serial, tick, status, name length, name and NUL
# status: 1 a name, 2 none; 3 and 4 the same when a newer save (or, for 4, every save) could not be loaded
GAPS = (ValueError, OSError, UnicodeError, KeyError, TypeError, struct.error)


def capture(memory):
    """(episode serial, request serial, request tick, a defeat screen is up)."""
    serial, tick = struct.unpack('<II', memory.read(ASK, 8))
    kind, window = struct.unpack('<II', memory.read(END_SCREEN, 8))
    return memory.u32(EPISODE), serial, tick, window != 0 and kind in (1, 2)


def episode_of(memory):
    return memory.u32(EPISODE)


def answer(serial, tick, name, unreadable=False):
    raw = name.encode('ascii')
    if len(raw) >= NAME_BYTES:
        raise ValueError('Bounded save name required')
    status = (1 if name else 2) + (2 if unreadable else 0)
    return struct.pack('<8sIIII', MAGIC, serial, tick, status, len(raw)) + raw.ljust(NAME_BYTES, b'\0')


def plain(name):
    return name[-4:].lower() == '.sav' and plain_save_name(name[:-4]) and name.lower() != 'quicksave.sav'


class Worker:
    """``loader`` is the launcher's Host load worker (``campaign_load_host.Worker``): its options decide what can be loaded."""

    def __init__(self, loader):
        self.loader = loader
        self.episode = 0                         # before the first New or Load there is no campaign
        self.loaded = self.made = self.defeat = self.answered = None
        self.seen, self.looks = {}, 0            # name -> ((write time ns, size), the look at which it appeared or changed)
        self.looked = 0.0                        # monotonic time of the last look
        self.note = self.look()                  # the save folder as it was when the campaign session began

    def watch(self, episode, serve):
        """Run the Host worker's service ``serve``; a Load it prepares is bound to the menu episode it was asked in.

        ``episode`` reads that serial from the game.  A serial that moved while the preparation ran leaves the Load unbound.
        """
        def current():
            try:
                return episode()
            except GAPS:
                return None
        before, had = current(), self.loader.accepted_preparation
        try:
            return serve()
        finally:
            made = self.loader.accepted_preparation
            if made is not None and made is not had and before is not None and current() in (None, before):
                self.made = (before, made[0].selected, self.look())

    def follow(self, episode):
        """Another campaign session began, or a save the player chose was prepared."""
        if episode != self.episode:
            self.episode, self.note, self.loaded, self.defeat = episode, self.look(), None, None
        made, self.made = self.made, None
        if made and made[0] == episode:
            if made[1] == host.START_SOURCE:    # New Campaign: the note from before its start save could be published
                self.note, self.loaded = made[2], None
                return
            try:
                directory, name = host.source_parts(made[1], entry_capture=True)
            except ValueError:
                return
            if directory == FOLDER:             # a player's Load, not a transition's private capture
                self.note, self.loaded = made[2], name

    def saves(self):
        """name -> (write time in ns, size) of every save that may be loaded."""
        found = {}
        try:
            paths = list((self.loader.app / FOLDER).iterdir())
        except OSError:
            return found
        for path in paths:
            try:
                if plain(path.name):
                    info = path.stat()
                    if stat.S_ISREG(info.st_mode):
                        found[path.name] = (info.st_mtime_ns, info.st_size)
            except OSError:
                continue
        return found

    def look(self):
        """``saves`` now, remembering at which look each file appeared or changed."""
        found = self.saves()
        self.looks, self.looked = self.looks + 1, time.monotonic()
        for name, info in found.items():
            if self.seen.get(name, (None,))[0] != info:
                self.seen[name] = (info, self.looks)
        return found

    def candidates(self):
        """Names of this campaign's saves, the one written last first."""
        found = self.look()
        loaded = (self.loaded or '').casefold()          # Windows: one file, however the game spells it
        mine = [name for name, info in found.items()
                if (name.casefold() == loaded or self.note.get(name) != info)
                and (self.defeat is None or self.defeat.get(name) == info)]
        return sorted(mine, key=lambda name: (self.seen[name][1], found[name][0]), reverse=True)

    def loadable(self, name):
        """The same selection and preparation as a chooser Load of this file; nothing is written to the game's folders."""
        w = self.loader
        path = host.source_path(w.app, name)
        saved, _ = host._read(path, load.c.m.LIMIT)
        request = host.Request(1, 1, bytes(16), name)
        chosen = host.select_ownership(path, saved, request, roster=w.roster, checkpoint_root=w.checkpoint_root,
                                       entry_capture=w.entry_capture, allow_authored=w.authored_encounters,
                                       first_mission_mp22=w.first_mission_mp22, world_map=w.world_map,
                                       bunker_source=w.bunker_source)
        prepared = chosen.embedded_preparation
        if prepared is None:
            prepared = load.prepare(saved, chosen.raw, roster=w.roster, native_import=chosen.imported)
        original = host.preparation_base(prepared, w.original_bunker, w.original_freeport,
                                         w.original_rockfalls, w.original_encounters)
        host.build_preparation(prepared, original, w.mp22, shared_sightings=w.shared_sightings,
                               warrior_identity=w.warrior_identity)
        if getattr(prepared, 'context', 1) == host.layout.CONTEXT_WORLD_MAP:
            prepared.lobby_rows()

    def choose(self):
        """(name or '', refused names with their reasons)."""
        refused = []
        for name in self.candidates():
            try:
                self.loadable(name)
            except GAPS as error:
                refused.append((name, str(error)[:120]))
                continue
            return name, refused
        return '', refused

    def service(self, current):
        """``current`` reads ``capture`` of the running game.  Returns a receipt when a request was answered."""
        episode, serial, tick, defeated = current()
        self.follow(episode)
        ended = defeated and self.defeat is None
        if ended or time.monotonic() - self.looked >= LOOK_SECONDS:     # the order in which saves appear
            found = self.look()
            if ended:
                self.defeat = found
        if not serial or (serial, tick) == self.answered:
            return None
        began = time.monotonic()
        name, refused = self.choose()
        host._replace_game_owned(self.loader.app, ANSWER, answer(serial, tick, name, bool(refused)))
        self.answered, self.defeat = (serial, tick), None
        return dict(status='latest-save' if name else 'no-save-of-this-campaign', sequence=serial,
                    detail='; '.join(f'{n}: {why}' for n, why in refused)[:240] or name,
                    timing_ms=dict(total=round((time.monotonic() - began) * 1000, 2)))
