"""Read-only diagnostic for the pre-copy census used by native terminal export."""
import struct

from tools.campaign_bunker_handoff import CACHE_DATA


class CensusRefusal(ValueError):
    def __init__(self, predicate, **values):
        super().__init__(predicate)
        self.receipt = dict(predicate=predicate, **values)


def require(condition, predicate, **values):
    if not condition:
        raise CensusRefusal(predicate, **values)


def read(mem, address, size, predicate):
    require(0x10000 <= address < address + size <= 0xffffffff,
            predicate, address=address, bytes=size)
    try:
        data = mem.read(address, size)
    except (OSError, ValueError) as error:
        raise CensusRefusal(predicate, address=address, bytes=size) from error
    require(len(data) == size, predicate, address=address, bytes=size)
    return data


def u32(raw, offset):
    return struct.unpack_from('<I', raw, offset)[0]


def record(mem, address, row):
    data = read(mem, address, 123, 'record_readable')
    vtable = u32(data, 0)
    require(vtable == 0x809434, 'record_vtable', actual=vtable)
    for offset in (0x20, 0x24, 0x28):
        header = read(mem, u32(data, offset) - 12, 12, 'string_header_readable')
        refcount, length, capacity = struct.unpack('<iII', header)
        require(0 < refcount < 0x7ffffff0, 'string_header_refcount', offset=offset,
                refcount=refcount, length=length, capacity=capacity)
    begin, end, capacity = struct.unpack_from('<3I', data, 0x6c)
    used, reserved = end - begin, capacity - begin
    require(0 <= used <= reserved <= 65536 and used % 4 == reserved % 4 == 0
            and (begin or not reserved), 'record_queue_extent', begin=begin,
            end=end, capacity=capacity)
    if reserved:
        read(mem, begin, reserved, 'record_queue_readable')
    elif begin:
        require(begin >= 0x10000, 'record_queue_readable', address=begin, bytes=0)
    row['validated_records'] += 1


def census(mem, world, receipt):
    state = read(mem, CACHE_DATA, 88, 'workspace_readable')
    require(u32(state, 0) != 1 and u32(state, 68) == u32(state, 84) == 0,
            'workspace_idle', state=u32(state, 0), first_bank=u32(state, 68),
            second_bank=u32(state, 84))
    data = read(mem, world, 0x800, 'world_readable')
    begin, end = struct.unpack_from('<2I', data, 0x733)
    table, limit = struct.unpack_from('<2I', data, 0x743)
    require(mem.u32(0x8bc564) == world, 'current_world')
    require(data[0x7c9] == 1, 'multiplayer', actual=data[0x7c9])
    require(end - begin == 39 * 349, 'player_array_size', begin=begin, end=end)
    require(0 <= limit - table <= 8192 * 8 and (limit - table) % 8 == 0,
            'entity_array_extent', begin=table, end=limit)
    registry = read(mem, table, limit - table, 'entity_array_readable') if limit > table else b''
    players = read(mem, begin, 39 * 349, 'player_array_readable')
    seen = set()
    for role in (1, 38):
        receipt['role'] = role
        player = players[role * 349:(role + 1) * 349]
        vtable, kind, owner = (u32(player, offset) for offset in (0, 0x159, 0x3b))
        head, count = struct.unpack_from('<2I', player, 0x4b)
        first, end, capacity = struct.unpack_from('<3I', player, 0x14d)
        row = dict(role=role, count=count, bank_begin=first, bank_end=end,
                   bank_capacity=capacity, kind=kind, validated_records=0)
        receipt['players'].append(row)
        require(vtable == 0x80942c, 'player_vtable', actual=vtable)
        require(kind == 2, 'player_kind', actual=kind)
        require(owner == role, 'player_owner', actual=owner)
        require(count <= 6, 'roster_count', actual=count)
        require(end - first == count * 123, 'bank_used_matches_count',
                actual=end - first, expected=count * 123)
        require(count * 123 <= capacity - first <= 128 * 123, 'bank_capacity',
                actual=capacity - first, minimum=count * 123)
        if capacity != first:
            read(mem, first, capacity - first, 'bank_readable')
        node, tail, _ = struct.unpack('<3I', read(mem, head, 12, 'roster_head_readable'))
        previous = head
        for index in range(count):
            receipt['index'] = index
            require(node != head, 'premature_roster_end')
            following, back, full_id = struct.unpack('<3I', read(mem, node, 12, 'node_readable'))
            require(back == previous, 'node_backlink', actual=back, expected=previous)
            slot, generation = divmod(full_id, 65536)
            require(0 < slot < len(registry) // 8, 'actor_slot', slot=slot, full_id=full_id)
            address, _, actual = struct.unpack_from('<IHH', registry, slot * 8)
            require(actual == generation, 'actor_generation', full_id=full_id, actual=actual)
            actor = read(mem, address, 0x1100, 'actor_readable')
            for offset, expected, label in ((0, 0x80c1d0, 'vtable'), (0x146, full_id, 'full_id'),
                                            (0x163, role, 'owner'), (0xff9, index, 'cache_index')):
                actual = u32(actor, offset)
                require(actual == expected, 'actor_' + label, full_id=full_id,
                        actual=actual, expected=expected)
            require(len(seen) < 6, 'combined_roster_limit')
            require(full_id not in seen, 'duplicate_actor', full_id=full_id)
            seen.add(full_id)
            record(mem, first + index * 123, row)
            previous, node = node, following
        receipt.pop('index', None)
        require(node == head, 'roster_end', node=node, head=head)
        require(tail == previous, 'roster_tail_backlink', actual=tail, expected=previous)
    receipt.pop('role', None)
    require(seen, 'empty_roster')


def snapshot(mem, world):
    """A diagnostic sample only. Native preparation remains the authority."""
    tick = mem.u32(world + 0x2eb)
    result = dict(players=[])
    try:
        census(mem, world, result)
    except CensusRefusal as error:
        result['first_failure'] = error.receipt
    if (mem.u32(0x8bc564), mem.u32(world + 0x2eb)) != (world, tick):
        raise ValueError('Terminal cache World or counter changed during read')
    return result
