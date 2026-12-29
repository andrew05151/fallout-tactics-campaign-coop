"""Compare pinned original Brahmin Wood with MP05; inventory preserved scripts.

This audits serialized content, not engine execution. No game assets are written.
"""
import json
import re
from collections import Counter
from pathlib import Path

from tools import mission_team_probe as team

m = team.mission
TRIGGER = b"<Trigger>\x004\x00"


def triggers(parsed):
    tables = {t.offset: t for t in parsed.tables}
    result = []
    starts = [match.start() for match in re.finditer(re.escape(TRIGGER), parsed.payload)]
    manager = parsed.payload.index(b"<TriggerManager>\x001\x00")
    reader = m.Reader(parsed.payload, manager + len(b"<TriggerManager>\x001\x00"))
    if reader.uint() != len(starts):
        raise ValueError("Trigger count differs from manager")
    for index, start in enumerate(starts):
        reader = m.Reader(parsed.payload, start + len(TRIGGER))
        name = reader.string()
        flags = reader.take(10)  # Opaque observed scheduling/flags; no semantics assumed.
        groups = []
        for _ in range(2):  # Serialized action list followed by condition list.
            count = reader.uint()
            if count > 512:
                raise ValueError("Oversized trigger operation list")
            operations = []
            for _ in range(count):
                operation = reader.string()
                table = tables.get(reader.offset)
                if table is None:
                    raise ValueError("Operation lacks observed property table")
                reader.offset = table.end
                operations.append((operation, table))
            groups.append(operations)
        if index + 1 < len(starts) and reader.offset != starts[index + 1]:
            raise ValueError("Unparsed bytes between trigger records")
        result.append(dict(name=name, start=start, end=reader.offset, flags=flags,
                           actions=groups[0], conditions=groups[1]))
    return result


def audit(original, mp05):
    if m.sha256(original.raw) != m.ORIGINAL_SHA256 or m.sha256(mp05.raw) != team.MP05_FILE_SHA256:
        raise ValueError("Pinned original and MP05 required")
    sections = {}
    for name, marker in [('teams_and_script_tail', b'<Team>\x002\x00'),
                         ('timers_variables_speech_triggers_tail', b'timerTableHeader\0'),
                         ('speech_and_trigger_tail', b'<speechList>\x001\x00')]:
        a, b = original.payload.index(marker), mp05.payload.index(marker)
        first, second = original.payload[a:], mp05.payload[b:]
        if first != second:
            raise ValueError(f"Changed {name}")
        sections[name] = dict(original_offset=a, mp05_offset=b, bytes=len(first),
                              sha256=m.sha256(first), identical=True)
    orig_triggers, mp_triggers = triggers(original), triggers(mp05)
    if len(orig_triggers) != len(mp_triggers):
        raise ValueError("Trigger count changed")
    inventory = []
    for a, b in zip(orig_triggers, mp_triggers):
        if original.payload[a['start']:a['end']] != mp05.payload[b['start']:b['end']]:
            raise ValueError("Changed trigger")
        inventory.append(dict(name=a['name'], sha256=m.sha256(original.payload[a['start']:a['end']]),
                              actions=[x[0] for x in a['actions']],
                              conditions=[x[0] for x in a['conditions']]))
    paths = lambda p: Counter(t.fields['EntPath'].string() for t in p.tables if 'EntPath' in t.fields)
    added, removed = paths(mp05) - paths(original), paths(original) - paths(mp05)
    return dict(original_sha256=m.sha256(original.raw), mp05_sha256=m.sha256(mp05.raw),
                original_tables=len(original.tables), mp05_tables=len(mp05.tables),
                preserved_sections=sections, trigger_count=len(inventory), triggers=inventory,
                entity_path_additions=dict(added), entity_path_removals=dict(removed),
                limits="Byte preservation and operation-name inventory only. Retained scripts can "
                       "depend on player1, campaign state and SP UI; execution remains unvalidated.")


def main():
    original = m.read_mission(m.ROOT / 'game/app/core/campaigns/missions/core/mission01.mis')
    recipe = (m.ROOT / 'packaging/mission.delta.json').read_bytes()
    if m.sha256(recipe) != team.mode.DELTA_SHA256:
        raise ValueError('Delta identity differs')
    raw, _ = team.probe_bytes(team.delta.reconstruct(original.raw, recipe))
    print(json.dumps(audit(original, m.parse(raw)), indent=2))


if __name__ == '__main__':
    main()
