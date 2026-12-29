"""The name of the Calculator's World Map marker: ``mission_name_21 = {Calculator}``.

The shipped location texts (``locale/game/generic_mission.txt``) name every World Map marker by a key ``mission_name_NN``; the Calculator's
marker, ``mission_name_21`` (the map the original enters directly after Vault 0, so it never shows the marker), has no line.  In co-op the
marker is visible when a player loads Vault 0's automatic save or the automatic departure gives up, and it then has no name.  This module adds
that one line, after Vault 0's, to the text file; every other byte stays.  Only the text changes: the game and the co-op code identify the
marker by its KEY (``campaign_alpha4_progression.own_marker``, ``campaign_direct_departure``), never by this text.

Which file is the base.  The supported game carries a LOOSE ``core/locale/game/generic_mission.txt`` (the 1.27 patch's copy, 3,089 bytes: it fixes
"Buena Vista", names the Bunkers "Bunker Alpha" ... and the three tutorial films) and the game reads loose locale files in preference to the
archive member of ``core/locale_0.bos`` (2,960 bytes, the pre-patch text).  The co-op install copies the loose file with the rest of the game,
so the installer replaces THAT copy with the same text plus the one line (``alpha02_install``: ``REPLACED``); building from the archive member
would silently undo the patch's text fixes.  The archive member is also accepted here (``corrected``), for a game that has no loose copy.
The installer's rollback takes the line out again (``original``) and checks the pinned SHA-256.  Own implementation; standard library only.
"""
import hashlib
import io
import zipfile

MEMBER = 'locale/game/generic_mission.txt'
PATH = 'core/' + MEMBER                       # where the game reads it (and where the install carries the corrected copy)
ARCHIVE = 'core/locale_0.bos'
LOOSE_SHA256 = '603f1a147d24d7efa6424341de6e637422a7ac03138b715faa40ccc23942fe98'      # the 1.27 patch's loose file
ARCHIVE_SHA256 = '6c5aea3c9d759ac2b92f1de418e68c62ae6555a6c554dd31454e9cba41d833d9'    # its member of ``locale_0.bos``
SHIPPED = (LOOSE_SHA256, ARCHIVE_SHA256)
AFTER = b'mission_name_20 = {Vault 0}\r\n'
LINE = b'mission_name_21 = {Calculator}\r\n'


def corrected(text):
    """The shipped file with ``LINE`` after Vault 0's line (any other byte unchanged); refused for any other file."""
    if hashlib.sha256(text).hexdigest() not in SHIPPED:
        raise ValueError('The shipped location text file is required')
    if text.count(AFTER) != 1 or b'mission_name_21' in text:
        raise ValueError('One Vault 0 line and no Calculator line required')
    return text.replace(AFTER, AFTER + LINE)


def original(text):
    """The shipped file back from ``corrected``'s output (the installer's rollback): the line taken out, the pinned SHA-256 checked."""
    if text.count(AFTER + LINE) != 1:
        raise ValueError('The corrected location text file is required')
    shipped = text.replace(AFTER + LINE, AFTER)
    if hashlib.sha256(shipped).hexdigest() not in SHIPPED:
        raise ValueError('The corrected file does not come from a shipped location text file')
    return shipped


def from_archive(archive_bytes):
    """The corrected file from the bytes of ``core/locale_0.bos`` (the pre-patch member)."""
    with zipfile.ZipFile(io.BytesIO(archive_bytes)) as z:
        return corrected(z.read(MEMBER))
