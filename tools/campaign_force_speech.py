"""Read original Force Speech action identities and native presentation types."""
from dataclasses import dataclass
import re

from tools import mission_campaign_failure as script
from tools import mission_freeport_continuation as native


NODE = b'<speech_node>\x003\0'
ACTION_FIELDS = ('Unit', 'will use speech node', 'esbin')


@dataclass(frozen=True, order=True)
class Event:
    unit: str
    node: str
    modal: bool
    blocking_action: bool


def authored_events(raw):
    """Find original unit/node pairs and preserve both native blocking fields."""
    world = native.m.parse(raw)
    nodes = {}
    for match in re.finditer(re.escape(NODE), world.payload):
        reader = native.m.Reader(world.payload, match.end())
        kind = reader.take(1)[0]
        name = native.text(reader)
        nodes.setdefault(name, []).append(kind)
    events = set()
    for trigger in script.records(world)[1]:
        for name, table in trigger['actions']:
            if name != 'Force Speech':
                continue
            fields = table.fields
            blocking = 'blocking' in fields
            expected = ('blocking',) + ACTION_FIELDS if blocking else ACTION_FIELDS
            if (tuple(fields) != expected or fields['esbin'].kind != 11
                    or fields['esbin'].raw != bytes(4)):
                raise ValueError('Unknown original Force Speech action layout')
            if blocking and (fields['blocking'].kind, fields['blocking'].raw) != (1, b'\1'):
                raise ValueError('Unknown original Force Speech blocking selector')
            unit = _name(fields['Unit'], 19)
            node = _name(fields['will use speech node'], 9)
            kind = nodes.get(node)
            if kind not in ([0], [1]):
                raise ValueError('One original speech node presentation type required')
            events.add(Event(unit, node, kind[0] == 1, blocking))
    return tuple(sorted(events))


def _name(field, kind):
    if field.kind != kind:
        raise ValueError('Original typed Force Speech selector required')
    reader = native.m.Reader(field.raw)
    value = native.text(reader)
    if (reader.offset != len(field.raw) or not 1 <= len(value) <= 128
            or not value.isprintable()):
        raise ValueError('Exact original speech selector string required')
    return value
