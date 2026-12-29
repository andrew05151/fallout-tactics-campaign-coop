"""Host launcher: publish the automatic recovery save of a mission ending, after its departure record.

Order on the mission-return world map (``poc/alpha5-departure/ALPHA5_DEPARTURE_CHECKPOINT_INVESTIGATION.md`` section 6,
with the owner's correction that the save follows the departure record):

1. the completion checkpoint is published (``campaign_checkpoint``, unchanged);
2. the mission-return departure record and its acknowledgment are published (``campaign_mission_return_departure``);
3. only then ``start`` writes the private request bound to the live lease (``campaign_mission_return_autosave``), and the
   game's held map calls the stock QuickSave with a private output name;
4. ``finish`` reads that file and admits it only when every World equals the completion checkpoint's, its campaign is a
   world-map re-save of the checkpoint's, it holds exactly the departure's members and party (``retain_manual``, which
   writes the ownership receipt) and Co-op Load would accept it (``load_ownership``, ``prepare_load``); then it is
   published create-only in the Host's chooser as ``FOTCoopAuto-Return-M<nn>-<UTC>.sav``.

Any failure publishes nothing and is reported once; earlier saves and checkpoints are never replaced (``publish_save`` is
create-only), and travel is never held beyond the game's own 12 s bound.

Publication receipt (Sol review 1, F5; ``campaign_direct_departure``): once ``publish_save`` has succeeded, ``finish`` writes the
request's frame byte for byte (64 bytes, so the request, and with it the source mission, is named) to ``RECEIPT_PATH``, atomically,
with the helper that wrote the request.  The automatic departure of Cheyenne Mountain and Vault 0 leaves only when it reads that
receipt for its live lease frame.  ``start`` removes an older receipt before it writes the request.  A refused or failed save writes
no receipt; a failing receipt write is reported (``mission-return-autosave-receipt-failed``) and the published save stays.
"""
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
import stat
import time

from tools import campaign_bunker_load as bunker
from tools import campaign_checkpoint as c
from tools import campaign_freeport_departure as departure
from tools import campaign_load_host as host
from tools import campaign_map_autosave as autosave
from tools import campaign_map_checkpoint as world_map
from tools import campaign_mission_return_autosave as native
from tools.campaign_load_payload import MAX_PACKAGE

WAIT = 30.0          # seconds after the request before an unanswered lease is given up (the game's own bound is 12 s)
NAME = 'FOTCoopAuto-Return-M{mission:02d}-{stamp}.sav'
RECEIPT_PATH = 'core/user/alpha02-load/map-save-published.bin'      # beside the request (autosave.REQUEST_PATH): the frame of the published request


@dataclass(frozen=True)
class Pending:
    frame: bytes
    checkpoint_id: str
    departure_id: str
    mission: int
    requested: float


def remove_receipt(app):
    """An older publication receipt is taken away (nothing happens when there is none)."""
    folder = host._directory(Path(app), Path(RECEIPT_PATH).parent)
    path = folder / Path(RECEIPT_PATH).name
    try:
        info = path.lstat()
    except FileNotFoundError:
        return
    if not host._plain(info) or not stat.S_ISREG(info.st_mode):
        raise ValueError('Regular output required')
    path.unlink()


def validate(root, raw, checkpoint_id, departure_id):
    """The package digest of a private mission-return map save that Co-op Load will accept; raises otherwise."""
    from tools.campaign_entry_load_worker import world_map_resave
    snapshot = c.load(root, checkpoint_id)
    files = {name: data for name, data in snapshot['files'].items() if name != 'ownership.json'}
    saved = bunker.members(raw, world_map=True)
    # Exact membership is the departure's (``retain_manual``); here every World must be the completed one.
    for name, data in saved.items():
        if name != 'save.cam' and data != files.get(name):
            raise ValueError('World-map save World differs from the completion checkpoint: ' + name)
    if not world_map_resave(files, saved['save.cam'], snapshot['manifest']['mission']):
        raise ValueError('World-map save campaign is not a re-save of the completion checkpoint')
    package = world_map.retain_manual(root, raw, departure_id)
    world_map.prepare_load(raw, world_map.load_ownership(root, raw)).lobby_rows()
    return package


class Capture:
    def __init__(self, app, root, *, clock=time.monotonic, now=lambda: datetime.now(timezone.utc)):
        self.app, self.root = Path(app), Path(root)
        self.clock, self.now = clock, now
        self.pending = None

    def start(self, census, checkpoint_id, departure_id):
        """Request the save of the live mission-return lease; the departure record is already published."""
        committed = departure.load(c.directory(self.root) / departure_id)
        frame = native.request_frame(census, len(committed['rows']))
        try:
            remove_receipt(self.app)
        except FileNotFoundError:        # the owned folder is not there yet: the request creates it
            pass
        host._replace(self.app, autosave.REQUEST_PATH, frame)
        self.pending = Pending(frame, checkpoint_id, departure_id, committed['completed_mission'], self.clock())
        return dict(status='requested-mission-return-autosave', checkpoint_id=checkpoint_id,
                    departure_id=departure_id, completed_mission=committed['completed_mission'])

    def finish(self, census):
        pending = self.pending
        if pending is None:
            return None
        lease = (census.get('mission_return_autosave') or {}).get('lease')
        # Sol review of c13d, finding 4: the native writer's terminal receipt of exactly this request stays valid after
        # the Host left the map (its state 3 releases the destination input at once, and a destination can close the map
        # before the next census).  Every other lease is read on the map only, as before: a Load that superseded the
        # request leaves it unanswered here, and it is abandoned after WAIT.
        if census.get('unified_context') not in (2, 3) and not (
                lease and lease['state'] in (3, 4) and lease['frame'] == pending.frame.hex()):
            lease = None
        report = dict(checkpoint_id=pending.checkpoint_id, departure_id=pending.departure_id,
                      completed_mission=pending.mission)
        if lease is None or lease['state'] in (1, 2):
            if self.clock() - pending.requested < WAIT:
                return None
            self.pending = None
            return dict(status='mission-return-autosave-abandoned', reason='no native result for the request', **report)
        self.pending = None
        if lease['frame'] != pending.frame.hex():
            return dict(status='mission-return-autosave-failed', reason='the native lease differs from the request',
                        native_frame=lease['frame'], **report)
        if not lease['success']:
            return dict(status='mission-return-autosave-failed', native_error=lease['error'], **report)
        try:
            path = self.app / native.output_path(pending.frame)
            raw, identity = host._read(path, MAX_PACKAGE)
            if len(raw) != lease['size'] or not host._same(path, identity):
                raise ValueError('Native map writer receipt size differs')
            package = validate(self.root, raw, pending.checkpoint_id, pending.departure_id)
            from tools.campaign_m1_auto_worker import publish_save
            name = NAME.format(mission=pending.mission, stamp=self.now().strftime('%Y%m%d-%H%M%S'))
            target = publish_save(self.app, name, raw)
        except (ValueError, LookupError, OSError, TypeError) as error:
            return dict(status='mission-return-autosave-refused', reason=str(error)[:200], **report)
        try:
            host._replace(self.app, RECEIPT_PATH, pending.frame)
        except (ValueError, OSError, TypeError) as error:
            return dict(status='mission-return-autosave-receipt-failed', reason=str(error)[:200], published_save=target.name, **report)
        return dict(status='published-mission-return-autosave', published_save=target.name, package_sha256=package,
                    bytes=len(raw), **report)
