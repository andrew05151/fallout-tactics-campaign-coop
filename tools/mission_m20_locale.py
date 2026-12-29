"""UP-20b (Vault 0, Maximus): the shipped speech file gives seven different lines of Lord Maximus the same key, ``M25_Maximus_C00``, so
the game can show only one of them.  His random-speech node (``Maximus_B00_F``) names that key in all six of its slots.  The co-op install
carries its own corrected copy of the text file (a loose ``locale`` file takes precedence over the archive member, as the 1.27 patch's own
``MIS_24_Speech.txt`` shows) in which the seven lines are keyed ``C00`` .. ``C06`` in file order; ``mission_m20_vault0`` then points
slots 1-5 of the node at ``C01`` .. ``C05``.  The seventh line has no slot (the node holds six), so it is written but unused.

Own implementation: the corrected file is derived from the user's original archive member, checked against its pinned SHA-256, by renaming
the keys; nothing is copied from the patch.  Standard library only.
"""
import hashlib
import re
import zipfile

MEMBER = 'locale/missions/mission25/MIS_25_Speech.txt'
PATH = 'core/' + MEMBER                       # where the install carries the corrected copy
ARCHIVE = 'core/loc-mis_E.bos'
SHIPPED_SHA256 = 'e0adac06f1a12af59b4408ae85e6736793759fe0fc143bc2736c56df07cbee28'
KEY = b'M25_Maximus_C00'
KEYS = tuple(b'M25_Maximus_C%02d' % n for n in range(7))
_LINE = re.compile(rb'^(\s*)' + KEY + rb'(\s*=)', re.M)


def corrected(text):
    """The shipped file with its seven ``M25_Maximus_C00`` lines keyed C00 .. C06 in order (any other byte unchanged)."""
    if hashlib.sha256(text).hexdigest() != SHIPPED_SHA256:
        raise ValueError('The shipped Vault 0 speech file is required')
    count = iter(KEYS)
    out, found = _LINE.subn(lambda m: m.group(1) + next(count) + m.group(2), text)
    if found != len(KEYS):
        raise ValueError('Seven Maximus lines required')
    return out


def from_archive(archive_bytes):
    """The corrected file from the bytes of ``core/loc-mis_E.bos``."""
    import io
    with zipfile.ZipFile(io.BytesIO(archive_bytes)) as z:
        return corrected(z.read(MEMBER))
