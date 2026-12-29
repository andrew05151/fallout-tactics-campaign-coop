"""Release V1: the Guest keeps a copy of a manual save the Host loaded, so that it can host the campaign itself.

Called only after the game really admitted the Load.  The copy is the Host's exact file, published create-only in the
Guest's own save folder as ``From Host - <name>.sav`` (then ``-2``, ``-3``): an existing file is never overwritten or
deleted, a save the Guest already has (same bytes, any name) is not added again, and no more than ``LIMIT`` copies are
kept.  A World Map save also needs the departure record it was made under, which arrives with the transfer: it is
written into the Guest's checkpoint folder first, or the save could not be loaded there.
"""
import json
import stat

from tools import campaign_load_host as files
from tools import campaign_transient_io as transient

PREFIX = 'From Host - '
LIMIT = 50
STEM = 91                      # a copy's name before ".sav" is cut here, to leave room for the folder's own path


def _retain_world_map(root, package, ownership, prepared):
    from tools import campaign_freeport_departure as departure
    from tools import campaign_map_checkpoint
    if root is None:
        raise ValueError('No checkpoint folder for the World Map record')
    details = json.loads(ownership)
    record = details['departure']
    departure.publish(root, record,
                      authored_files=prepared.native_files if record.get('authored_history') else None)
    campaign_map_checkpoint.retain_manual(root, package, details['receipt']['departure_id'])


def _name(label, taken):
    while label.casefold().startswith(PREFIX.casefold()):        # a copy of a copy keeps one prefix
        label = label[len(PREFIX):]
    base = PREFIX + label
    for number in range(1, 1000):
        suffix = '' if number == 1 else '-' + str(number)
        name = base[:STEM - len(suffix)].rstrip(' .') + suffix + '.sav'       # a cut name must not end in a dot
        if name.casefold() not in taken:
            return name
    raise ValueError('No free name for the copy')


def _survey(app, package):
    """What the save folder already holds: the same bytes, too many copies, or the names that are taken."""
    folder = files._directory(app, 'core/user/save', create=True)
    taken = set(); copies = 0
    for path in folder.iterdir():
        folded = path.name.casefold()
        taken.add(folded)
        if not folded.endswith('.sav'):
            continue
        copies += folded.startswith(PREFIX.casefold())
        info = path.lstat()
        if stat.S_ISREG(info.st_mode) and info.st_size == len(package) and path.read_bytes() == package:
            return dict(status='already-have', name=path.name)
    if copies >= LIMIT:
        return dict(status='limit', detail=f'{LIMIT} copies of the Host\'s saves are kept already; delete some to get new ones')
    return dict(status='new', taken=taken)


def keep(app, checkpoints, label, package, ownership, prepared, world_map):
    """Keep one copy.  Returns a receipt and never raises: the Load it follows has already succeeded."""
    try:
        found = transient.retry('guest-save-list', lambda: _survey(app, package))
        if found['status'] == 'limit':
            return found
        if world_map:
            transient.retry('guest-save-record', lambda: _retain_world_map(checkpoints, package, ownership, prepared))
        if found['status'] == 'already-have':
            return found
        from tools.campaign_m1_auto_worker import publish_save
        name = _name(label, found['taken'])
        transient.retry('guest-save-copy', lambda: publish_save(app, name, package))
        return dict(status='kept', name=name)
    except (OSError, ValueError, KeyError, TypeError) as error:
        return dict(status='failed', detail=(type(error).__name__ + ': ' + str(error))[:200])
