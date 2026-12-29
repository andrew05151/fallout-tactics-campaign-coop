"""V1.2 C8: the silent two-player ending of a revisit of Mission 2 (context 2).

A revisit ends by the game's own End Mission with no debrief (``campaign_v12_revisit`` arms it when both squads stand on the exit grid), and the
co-op ending holds until the two-player debrief barrier is admitted and acknowledged.  For context 3 that is the accepted
``campaign_silent_ending``; this page is **the same code, rebound** to context 2, as the context-3 barrier and helpers are themselves a rebind of
the context-2 ones: the barrier ``0x15b8fc0``, its four helper routines, the extraction condition ``0x15c9000`` at the context-2 ``qualify``, and a
record of its own (``V12_FIRST+0x08``, 24 bytes).  The one replaced routine is ``active``, which here says only: co-op, context 2, a multiplayer
World, the handoff not started and campaign mode 3 (a revisit); it takes the visit over as the accepted revisit layer does for context 3 (mode 1,
and a fresh record).  Every replacement is checked for its exact count, so a changed accepted source fails the build.

Sites (each chained in front of its earlier target): End Mission ``0x6a243e``, World update ``0x4fbf8e``, global runtime reset ``0x16063b8``, the
context-2 extraction call ``0x15cb1c8`` and the turn executor's "player left" record ``0x6360de``.
"""
from tools import campaign_alpha5_state as alpha5
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_silent_ending as accepted
from tools.campaign_session_lifecycle import offset

NUMBER = 2                                            # the context
E, E_BYTES = alpha5.V12_FIRST + 0x08, 24             # +0 state, +4 World, +8 Game, +12 timer arms, +16 story word, +20 admission attempts
BARRIER = 0x15b8fc0                                   # the context-2 debrief barrier (campaign_runtime_debrief.DATA)
CONTEXT_ROUTINE, SAME_CONTEXT, SAME_MEMBERS, MEMBERS = 0x15ca3e6, 0x15ca417, 0x15ca43f, 0x15ca46e
EXTRACTION = 0x15c9000                                # the context-2 extraction condition called by ``qualify``
QUALIFY_CALL = 0x15cb1c8
END, UPDATE, RESET, LEAVE = accepted.END, accepted.UPDATE, accepted.RESET, accepted.LEAVE
COOP, CONTEXT, WORLD, GAME, CAMPAIGN = accepted.COOP, accepted.CONTEXT, accepted.WORLD, accepted.GAME, accepted.CAMPAIGN
HOOK_SPANS = ((END, 5), (UPDATE, 5), (RESET, 5), (QUALIFY_CALL, 5), (LEAVE, 5))
HELPERS = (('context', CONTEXT_ROUTINE, 'e8f410ffff85c00f84a00100'), ('same_context', SAME_CONTEXT, 'a1e88f5b013b05c88f5b010f'),
           ('same_members', SAME_MEMBERS, '8b0dec8f5b018b8130010000'), ('members', MEMBERS, '8b3dec8f5b0183bf46010000'),
           ('publish', accepted.PUBLISH, '83ec3c568bd157b90d000000'), ('extraction', EXTRACTION, '9c6089e581ec2002000083e4'))


def verify(raw):
    for address, expected in ((END, 0xe9), (UPDATE, 0xe9), (RESET, 0xe8), (QUALIFY_CALL, 0xe8), (LEAVE, 0xe8)):
        if raw[offset(raw, address, 1)] != expected:
            raise ValueError(f'Exact earlier route required at {address:#x}')
    if hotfix.jump_target(raw, QUALIFY_CALL) != EXTRACTION:
        raise ValueError('Exact extraction call in the context-2 qualify required (also refuses a second application)')
    for name, address, expected in HELPERS:
        at = offset(raw, address, len(expected) // 2)
        if raw[at:at + len(expected) // 2] != bytes.fromhex(expected):
            raise ValueError(f'Exact context-2 debrief helper required: {name}')
    alpha5.verify_free(raw, E, E_BYTES)
    return {site: hotfix.jump_target(raw, site) for site in (END, UPDATE, RESET, LEAVE)}


ACTIVE = f'''
active:
 cmp dword ptr [{COOP:#x}],1
 jne no
 cmp dword ptr [{CONTEXT:#x}],{NUMBER}
 jne no
 mov esi,[{WORLD:#x}]
 test esi,esi
 jz no
 cmp byte ptr [esi+{accepted.MULTIPLAYER:#x}],0
 je no
 cmp dword ptr [{GAME:#x}],0
 je no
 mov eax,[B]
 test eax,eax
 jz idle
 cmp eax,6
 jne no
idle:
 mov edi,[{CAMPAIGN:#x}]
 test edi,edi
 jz no
 cmp dword ptr [edi+0x14],3
 jne no
 # The visit is over from here (the ending admits campaign mode 1); this visit's ending starts a record of its own.
 mov dword ptr [edi+0x14],1
 mov dword ptr [E],0
 mov eax,1
 ret
no:
 xor eax,eax
 ret
'''


def source(prior):
    text = accepted.source(prior)

    def rebind(before, after, count):
        nonlocal text
        if text.count(before) != count:
            raise ValueError(f'The accepted silent ending changed: {count} of {before!r} expected, {text.count(before)} found')
        text = text.replace(before, after)

    start, end = '\nactive:\n', '\n# EDI = the campaign manager, EDX'
    if text.count(start) != 1 or text.count(end) != 1 or text.index(start) > text.index(end):
        raise ValueError('The accepted silent ending changed: its active test is not where it was')
    text = text[:text.index(start)] + ACTIVE + text[text.index(end):]
    rebind(f'.equ E,{accepted.E:#x}\n', f'.equ E,{E:#x}\n', 1)
    rebind(f'.equ D,{accepted.BARRIER:#x}\n', f'.equ D,{BARRIER:#x}\n', 1)
    rebind(f'cmp dword ptr [{CONTEXT:#x}],3\n', f'cmp dword ptr [{CONTEXT:#x}],{NUMBER}\n', 1)          # the World update
    for before, after, count in ((accepted.CONTEXT_ROUTINE, CONTEXT_ROUTINE, 2), (accepted.SAME_CONTEXT, SAME_CONTEXT, 1),
                                 (accepted.SAME_MEMBERS, SAME_MEMBERS, 1), (accepted.MEMBERS, MEMBERS, 2)):
        rebind(f'call {before:#x}\n', f'call {after:#x}\n', count)
    rebind(f'jmp {accepted.EXTRACTION:#x}\n', f'jmp {EXTRACTION:#x}\n', 1)
    rebind(' mov ecx,16\n rep stosd\n', f' mov ecx,{E_BYTES // 4}\n rep stosd\n', 1)                   # this record is 24 bytes
    return text


def build(address, prior):
    machine, labels = emitter.assemble(source(prior), address, 'end_hook')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded revisit ending page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    prior = verify(raw)
    machine, labels = build(hotfix.next_page_address(raw), prior)
    return machine, [(END, b'\xe9' + hotfix.rel32(END, labels['end_hook'])),
                     (UPDATE, b'\xe9' + hotfix.rel32(UPDATE, labels['update_hook'])),
                     (RESET, b'\xe8' + hotfix.rel32(RESET, labels['reset_hook'])),
                     (QUALIFY_CALL, b'\xe8' + hotfix.rel32(QUALIFY_CALL, labels['physical'])),
                     (LEAVE, b'\xe8' + hotfix.rel32(LEAVE, labels['leave_hook']))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
