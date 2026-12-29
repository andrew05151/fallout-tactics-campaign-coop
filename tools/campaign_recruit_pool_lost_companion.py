"""V1.2: a companion who died before the first visit to Bunker Alpha is not offered there as a new recruit.

The campaign's recruit records do not exist until that first entry, when ``bunker01.mis`` adds its batches.  Batch ``mission00`` holds
Stitch and Farsight; ``campaign_terminal_recruit_pool`` turns the add of one who is in a squad into "taken" and leaves a recorded dead one
alone.  Mission 1 rebuilt as a story mission writes no such record (that layer's capture belongs to the old Mission 1), so one who died in
Mission 1, or in an encounter on the first journey, was added fresh: offered again, without any experience.

Here, at the one point where that layer has found neither a unit of either squad (controllers 1 and 38) with the name, and the campaign
holds no record of it, the add of Stitch or Farsight is dropped: no record is made, and ``mission00`` is not added again, so the companion
stays gone, as in Release V1 and as a companion lost in a later mission does (whose record says "taken").  A record that exists, a living
companion and every other recruit are decided as before; a pool already filled stays.

(The original single player, read in the code and not run, probably offers such a companion again: its duplicate check, which co-op skips,
looks only at the units in the squad.)

Nothing is stored.  The decision reads the campaign's recruit records and the two squads' unit lists, the data the pool layer's own
decision reads.  It is reached only inside that layer's Bunker scope (co-op, admitted Bunker Alpha, Host or Guest of a co-op game).
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_terminal_recruit_pool as pool
from tools.campaign_session_lifecycle import offset

# pool_found's "mov eax,[D+84]" (D+84: the squad unit with the added name, 0 = none); D+80 is the name's record, D+68 its characters.
SITE = 0x15ff5be
UNIT, RECORD, NAME = pool.DATA + 84, pool.DATA + 80, pool.DATA + 68
OLD = b'\xa1' + UNIT.to_bytes(4, 'little')
HOOK_SPANS = ((SITE, len(OLD)),)
CONTEXT = {
    SITE - 12: bytes.fromhex('83fb01' '7507' 'bb26000000' 'eba6'),       # cmp ebx,1 ; jne ; mov ebx,38 ; jmp pool_player
    SITE + 5: bytes.fromhex('85c0' '742e'),                              # test eax,eax ; je pool_plain
}


def symbols():
    """The pool page's routine and the two companions' names, as that layer assembles them."""
    machine, labels, _ = pool.code()
    spans = {name: (labels[name] - pool.ADDRESS, size) for name, size in
             (('same_key', labels['native_snapshot'] - labels['same_key']),
              ('stitch_key', 2 * len('entities/recruits/hm09.ent') + 2), ('farsight_key', 2 * len('entities/recruits/hf03.ent') + 2))}
    return machine, {name: labels[name] for name in spans}, spans


def source(labels):
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global found

found:
 mov eax,[{UNIT:#x}]
 test eax,eax
 jnz back
 cmp dword ptr [{RECORD:#x}],0
 jne back
 mov eax,[{NAME:#x}]
 mov edi,{labels['stitch_key']:#x}
 call {labels['same_key']:#x}
 test eax,eax
 jnz gone
 mov eax,[{NAME:#x}]
 mov edi,{labels['farsight_key']:#x}
 call {labels['same_key']:#x}
 test eax,eax
 jnz gone
back:
 mov eax,[{UNIT:#x}]
 jmp {SITE + len(OLD):#x}
# Handled, as the pool layer says it for a recorded dead recruit: EAX = 1 to its caller, nothing added.
gone:
 mov eax,1
 ret
'''


def verify(raw):
    for address, expected in ((SITE, OLD), *CONTEXT.items()):
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact recruit pool bytes required at {address:#x}')
    machine, labels, spans = symbols()
    for name, (start, size) in spans.items():
        at = offset(raw, labels[name], size)
        if raw[at:at + size] != machine[start:start + size]:
            raise ValueError(f'Accepted recruit pool {name} required')


def build(address):
    machine, labels = emitter.assemble(source(symbols()[1]), address, 'found')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded lost companion page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    return machine, [(SITE, b'\xe9' + hotfix.rel32(SITE, labels['found']))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
