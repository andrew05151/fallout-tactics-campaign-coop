"""Alpha 3.1 hotfix: the strict barter state hash must skip stale item handles, as the cart cleanup already does.

Native item moves (Done with un-offered staged goods, and Offer) leave freed cloned stack handles in the raw inventory
and cart lists until the native ``Inventory::Validate`` (0x5b4970) prunes them; the original ``GetList`` calls it before
observing entries.  The emitted ``hash_inventory`` (``campaign_barter_transactions``) walks the RAW list and fails
(``trade.guards.hash`` = phase 17, the ``resolve`` of the node's item handle) on the first stale handle.  ``clean_carts``
prunes after an Offer, but a Done with leftover staged goods does not: the NEXT merchant visit's first action then fails
the hash on BOTH machines (``trade.error 2``), the initiator stays pending and Offer/Done are blocked.  Reproduced natively
on the accepted image: visit 1 stage + Done, visit 2 stage -> Guest ``error 2``, ``guards.hash 17`` on Host and Guest.

This layer re-points that one failure branch at a stub that, exactly like ``cart_loop`` in the same module, skips a node
only when its handle's registry slot exists (1 <= slot < registry size, 8-byte aligned registry, slot readable) and the slot's
generation differs from the handle (i.e. the handle is stale); every other resolve failure still takes the original failure
path.  Hash integrity (Sol review of 8e4e21b6): the original function mixed the RAW node count into the hash before walking the
list, so identical live items with a different number of stale nodes hashed differently.  The count is therefore mixed
AFTER the walk, as the number of validated LIVE nodes: the pre-walk ``xor ebx,ebp`` is replaced by two NOPs, the write-only
diagnostic word ``[T+308]`` (set to the raw count at function entry) is decremented for every skipped stale node, and a
second stub at ``inventory_end`` XORs it into the hash before the unchanged end-of-list checks.  The raw count still bounds
the traversal and the list-topology checks.  Both machines skip the same stale entries and mix the same live count, so equal
live states hash equal, and a changed item, quantity, price or malformed list still changes or fails the hash.
"""
import struct

from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

STORY = 0xa45000
PHASE = STORY + 768 + 292                     # trade.guards.hash phase word (0xa45424)
LIVE_FLOOR = 0x1555000                         # the live Bunker pages (.rtbunk); the inherited copy near 0xa46000 is dead
SITE_MARK = bytes.fromhex('c705') + struct.pack('<II', PHASE, 17)      # mov [T+292],17
LIVE_COUNT = STORY + 768 + 308                 # [T+308]: raw count at entry, live count after the walk
END_MARK = bytes.fromhex('c705') + struct.pack('<II', PHASE, 23)       # mov [T+292],23 (inventory_end)


def _find_live(raw):
    """Virtual address of the live ``mov [T+292],17`` marker, verified against the surrounding exact structure."""
    hits = []
    start = 0
    while True:
        at = raw.find(SITE_MARK, start)
        if at < 0:
            break
        start = at + 1
        va = _va(raw, at)
        if va is not None and va >= LIVE_FLOOR:
            hits.append(va)
    if len(hits) != 1:
        raise ValueError(f'Exactly one live strict barter hash node-resolve site required, found {len(hits)}')
    return hits[0]


def _va(raw, file_offset):
    pe = struct.unpack_from('<I', raw, 60)[0]
    count = struct.unpack_from('<H', raw, pe + 6)[0]
    optional = pe + 24
    table = optional + struct.unpack_from('<H', raw, pe + 20)[0]
    base = struct.unpack_from('<I', raw, optional + 28)[0]
    for i in range(count):
        header = table + 40 * i
        virtual_size, virtual, raw_size, raw_at = struct.unpack_from('<IIII', raw, header + 8)
        if raw_at <= file_offset < raw_at + raw_size:
            return base + virtual + file_offset - raw_at
    return None


def sites(raw):
    mark = _find_live(raw)
    def read(va, size):
        at = offset(raw, va, size)
        return raw[at:at + size]
    # structure: [loop: test ebp,ebp; je end] ... call readable(edx=12) ... mark ... mov edx,0x1ba; call resolve; jb bad
    loop = mark - 0x5a
    if read(loop, 4) != bytes.fromhex('85ed0f84'):
        raise ValueError('Exact strict hash loop head required')
    if read(mark + 10, 5) != bytes.fromhex('baba010000') or read(mark + 15, 1) != b'\xe8':
        raise ValueError('Exact strict hash node resolve required')
    if read(mark + 20, 2) != bytes.fromhex('0f82'):
        raise ValueError('Exact strict hash resolve failure branch required')
    readable_call = mark - 0x28
    if read(readable_call - 7, 7) != bytes.fromhex('89f8ba0c000000') or read(readable_call, 1) != b'\xe8':
        raise ValueError('Exact strict hash readable probe required')
    xor_site = loop - 2
    if read(xor_site, 2) != bytes.fromhex('31eb'):
        raise ValueError('Exact strict hash count mix (xor ebx,ebp) required')
    end = loop + 2 + 6 + struct.unpack_from('<i', read(loop + 4, 4))[0]
    if read(end, 10) != END_MARK:
        raise ValueError('Exact strict hash inventory_end required')
    branch = mark + 20
    bad = branch + 6 + struct.unpack_from('<i', read(branch + 2, 4))[0]
    if not LIVE_FLOOR <= bad < LIVE_FLOOR + 0x10000:
        raise ValueError('Original strict hash failure branch required (layer already applied?)')
    readable = hotfix.jump_target(raw, readable_call)
    return dict(loop=loop, branch=branch, bad=bad, readable=readable, xor_site=xor_site, end=end)


def source(s):
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global stale,finish
stale:
 mov ecx,[edi+8]
 shr ecx,16
 jz bad
 mov eax,[{STORY + 4:#x}]
 test eax,eax
 jz bad
 mov edx,[eax+0x743]
 mov eax,[eax+0x747]
 sub eax,edx
 cmp eax,0x80000
 ja bad
 test eax,7
 jnz bad
 shr eax,3
 cmp ecx,eax
 jae bad
 lea esi,[edx+ecx*8]
 mov eax,esi
 mov edx,8
 call {s['readable']:#x}
 test eax,eax
 jz bad
 mov eax,[edi+8]
 cmp word ptr [esi+6],ax
 je bad
 dec dword ptr [{LIVE_COUNT:#x}]
 mov esi,edi
 mov edi,[edi]
 dec ebp
 jmp {s['loop']:#x}
bad:
 jmp {s['bad']:#x}
finish:
 xor ebx,[{LIVE_COUNT:#x}]
 mov dword ptr [{PHASE:#x}],23
 jmp {s['end'] + 10:#x}
'''


def build(address, s):
    machine, labels = emitter.assemble(source(s), address, 'stale')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded stale-handle page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    s = sites(raw)
    machine, labels = build(hotfix.next_page_address(raw), s)
    return machine, [
        (s['xor_site'], b'\x90\x90'),
        (s['branch'], bytes.fromhex('0f82') + struct.pack('<i', labels['stale'] - (s['branch'] + 6))),
        (s['end'], b'\xe9' + hotfix.rel32(s['end'], labels['finish']) + b'\x90' * 5)]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)


def hook_spans():
    """The patched branch lies in the live .rtbunk RX section, already covered by the loaded-image section checks."""
    return ()
