"""Host worker: bind each manual world-map save to the committed departure of the live campaign.

The game (``campaign_map_manual_save``) admits the original writer only on a co-op world map that follows a departure
(Bunker departure, encounter return, or a cold-loaded world map) and records the chosen name.  The departure is the one
named by the acknowledgment this launcher wrote for the same game process and Load (``depart-ready.bin``).  This worker
reads the finished file once and publishes its ownership receipt (``map-<sha256>.json``), which is what a later Co-op
Load requires.  A save this worker misses is qualified at Co-op Load instead (``campaign_map_checkpoint.recover_manual``).  It never writes a save: a refused file stays as the player wrote it and the reason is logged.
"""
from pathlib import Path
import struct

from tools import campaign_freeport_departure as departure
from tools import campaign_load_host as host
from tools import campaign_map_checkpoint as maps
from tools.campaign_load_payload import MAX_PACKAGE

ATTEMPTS = 40                             # censuses to wait for the departure acknowledgment (a few seconds)


def acknowledged(app, census):
    """The departure id named by the current process's, Load's and session episode's acknowledgment."""
    load = census.get('coop_load_host') or {}
    raw, _ = host._read(host._directory(Path(app), str(Path(departure.ACK_PATH).parent))
                        / Path(departure.ACK_PATH).name, departure.ACK_SIZE)
    if len(raw) != departure.ACK_SIZE or raw[:8] != departure.ACK_MAGIC:
        raise ValueError('Exact departure acknowledgment required')
    pid, sequence, episode = struct.unpack_from('<III', raw, 8)
    if ((pid, sequence) != (load.get('native_pid'), load.get('sequence'))
            or episode != (census.get('session_lifecycle') or {}).get('episode')
            or raw[20:36].hex() != load.get('epoch_utc')):
        raise ValueError('No departure of the current game session is committed yet')
    return 'depart-' + raw[-32:].hex() + '.json'


class Worker:
    def __init__(self, app, root):
        self.app, self.root = Path(app), Path(root)
        self.seen = 0
        self.waited = 0

    def observe(self, census):
        saved = census.get('map_manual_save')
        if not isinstance(saved, dict):
            return None
        completed = saved.get('completed')
        if type(completed) is not int or completed == self.seen:
            return None
        if saved.get('calls') != completed:
            return None                       # the native writer is still running
        if saved.get('result') != 1:
            self.seen, self.waited = completed, 0       # a failed writer ends the wait for the previous save
            return dict(status='world-map-save-writer-failed', sequence=completed)
        try:
            departure_id = acknowledged(self.app, census)
            path = host.source_path(self.app, saved.get('name') or '')
            raw, identity = host._read(path, MAX_PACKAGE)
            if not host._same(path, identity):
                raise ValueError('World-map save changed while it was read')
            package = maps.retain_manual(self.root, raw, departure_id)
        except (ValueError, LookupError, OSError, TypeError) as error:
            self.waited += 1
            if self.waited < ATTEMPTS:
                return None
            self.seen, self.waited = completed, 0
            return dict(status='world-map-save-not-loadable', sequence=completed,
                        reason=str(error)[:200], checkpoint_id=str(saved.get('name'))[:100])
        self.seen, self.waited = completed, 0
        return dict(status='retained-manual-world-map-save', sequence=completed, package_sha256=package,
                    departure_id=departure_id, checkpoint_id=path.name)
