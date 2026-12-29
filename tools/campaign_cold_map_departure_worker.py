"""Host worker: lease-bound departure acknowledgment for a cold world map.

Reuses the immutable departure record that the retained map package's receipt
already binds. The acknowledgment carries the live cold Load lease (process,
Load sequence, episode, epoch, world/client/manager) in the existing
``depart-ready.bin`` layout so the original native check compares it with the
same lease. No receipt is invented: only the digest of the committed record is
used, and the portable party must equal that record's rows.
"""

from pathlib import Path
import struct

from tools import campaign_checkpoint as checkpoint
from tools import campaign_freeport_departure as departure
from tools import campaign_load_host as host
from tools import campaign_map_checkpoint as maps


def lease_ack(record, lease):
    """Same 96-byte layout as ``departure.acknowledgment`` with lease identity."""
    ints = ('pid', 'sequence', 'episode', 'world', 'client', 'manager', 'tick')
    if (any(type(lease.get(k)) is not int or not 0 <= lease[k] <= 0xffffffff for k in ints)
            or not lease['pid'] or not lease['sequence'] or not lease['episode']
            or not lease['world'] or not lease['client'] or not lease['manager'] or not lease['tick']
            or type(lease.get('utc')) is not bytes or len(lease['utc']) != 16
            or lease['utc'] == bytes(16) or type(lease.get('game')) is not int):
        raise ValueError('Current cold Load lease required for departure')
    return (departure.ACK_MAGIC + struct.pack('<III', lease['pid'], lease['sequence'], lease['episode'])
            + lease['utc']
            + struct.pack('<7I', lease['world'], lease['game'], lease['client'], lease['manager'],
                          lease['tick'], len(record['rows']), record.get('destination_context', 2))
            + bytes.fromhex(checkpoint.sha(checkpoint.encoded(record))))


def committed(root, package_raw):
    """Return (record, receipt) only for a package whose receipt binds one departure."""
    prepared, receipt = maps.load_receipt(root, package_raw)
    record = departure.load(Path(root)/receipt['departure_id'])
    party = receipt['party']
    rows = record['rows']
    if (len(party) != len(rows) or len(prepared.report['campaign']['party']) != len(rows)
            or sorted(r['source_native_full_id'] for r in rows)
            != sorted(r['source_native_full_id'] for r in party)):
        raise ValueError('Map party differs from the committed departure lineage')
    return record, receipt


class Worker:
    """Publish at most one lease-bound acknowledgment per confirmed cold map."""

    def __init__(self, app, root):
        self.app, self.root = Path(app), Path(root)
        self.written = None

    def observe(self, census, accepted_preparation):
        entry = census.get('cold_map_entry')
        receipt = census.get('cold_map_confirmation', {})
        load = census.get('coop_load_host', {})
        if (not isinstance(entry, dict) or entry.get('state') != 2 or entry.get('role') != 1
                or entry.get('phase') != 3 or receipt.get('receipt_accepted') != 1
                or not receipt.get('host_accepted')
                or load.get('state') != 3):
            return None
        episode = census.get('session_lifecycle', {}).get('episode')
        lease = dict(pid=entry['pid'], sequence=entry['request'], episode=episode,
                     utc=bytes.fromhex(load.get('epoch_utc', '')), world=entry['world'],
                     client=entry['client'], manager=entry['campaign'], game=0,
                     tick=entry['request'])
        if (load.get('native_pid') != lease['pid'] or load.get('sequence') != lease['sequence']):
            return None
        # Confirmation counters are historical. The game checks the current
        # authenticated receipt again before it can use the prepared proof.
        if self.written == lease or accepted_preparation is None:
            return None
        request, prepared = accepted_preparation
        if (not isinstance(prepared, maps.ColdLoad)
                or (request.native_pid, request.sequence, request.utc)
                != (lease['pid'], lease['sequence'], lease['utc'])):
            return None
        path = host.source_path(self.app, request.selected)
        raw, _ = host._read(path, checkpoint.m.LIMIT)
        if checkpoint.sha(raw) != prepared.report['package_sha256']:
            raise ValueError('Selected world-map save changed after Host preparation')
        record, receipt_record = committed(self.root, raw)
        if receipt_record['departure_id'] != prepared.report['departure_id']:
            raise ValueError('Committed world-map departure differs from Host preparation')
        ack = lease_ack(record, lease)
        host._replace(self.app, departure.ACK_PATH, ack)
        self.written = lease
        return dict(status='published-cold-map-departure-ack', rows=len(record['rows']),
                    destination_context=record.get('destination_context', 2),
                    departure_id=receipt_record['departure_id'])
