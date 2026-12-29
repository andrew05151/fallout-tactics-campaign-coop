"""Release V1: soldier records that were already used on the first tick are not built a second time.

Every player keeps one 123-byte record per soldier (``Player+0x14d``).  Co-op builds them while a World starts, at counter 0; the original
World update builds them at counter 1 (``0x4fca86``), always by appending.  The guards ``0x155e700`` (Bunkers), ``0x160e000`` (Freeport) and
``0x161d000`` (missions and encounters) skip that second build when their page's roster check finds every record in place.

The check was written for records that nobody has used yet: it also wants each record's queue of attribute changes (``+0x6c`` begin, ``+0x70``
end, ``+0x74`` capacity) to be empty.  A soldier that receives something before the update reaches that loop has a filled queue, so the check
said no and the second build ran: six records for three soldiers.  Springfield did so at every entry (each soldier's record holds one change at
counter 1), a random encounter now and then.  The exit of an encounter counts the records, so the party could not leave it, and saving is
not possible there (long test of 2026-12-24, native Wine, both games alike).

Rule: when a guard asks (its stage word is 1 and the World is at counter 1), a well-formed queue may have any length.  The number of records,
their soldiers and their order are still checked, and the check that follows our own build still wants empty queues.  A changed queue stays in
its record as every later change does.  Three sites, the same 13 bytes in the three copies of the check, one page.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

STAGE = 0x15a4a98                                # campaign_bunker_cache_once: 0 not asked, 1 the guard asks, 2 records in place
COUNTER = 0x2eb                                  # World: its tick counter
OLD = bytes.fromhex('8b506c' '3b5070' '7540' '3b5074' '753b')          # mov edx,[eax+0x6c] ; cmp edx,[eax+0x70] ; jne no ; cmp edx,[eax+0x74] ; jne no
BEFORE = bytes.fromhex('6bc27b' '0305')                                # imul eax,edx,123 ; add eax,[records]
AFTER = bytes.fromhex('893d')                                          # mov [previous node],edi
COPIES = {'bunker': 0x155e58f, 'freeport': 0x15b7597, 'story': 0x15d3597}
NO = 0x48                                                              # from a site to its copy's "xor eax,eax ; ret"
GUARDS = {0x155e81f: 0x155e1ea, 0x160e121: 0x15b71ea, 0x161d12a: 0x15d31ea}      # each guard's call of its check
HOOK_SPANS = tuple((site, len(OLD)) for site in COPIES.values())


def verify(raw):
    def need(address, expected):
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact roster check required at {address:#x}')
    for site in COPIES.values():
        need(site - 9, BEFORE)
        need(site, OLD + AFTER)
        need(site + NO, bytes.fromhex('31c0c3'))
    for call, check in GUARDS.items():
        need(call, b'\xe8' + hotfix.rel32(call, check))


def source():
    stubs = ''.join(f'''.global {name}
{name}:
 call queue
 jne {site + NO:#x}
 jmp {site + len(OLD):#x}
''' for name, site in COPIES.items())
    return f'''.intel_syntax noprefix
.section .text,"ax"
{stubs}
# EAX the record, EBP the World.  ZF set: the queue is accepted.  Changes EDX, as the replaced test did.
queue:
 mov edx,[eax+0x6c]
 cmp dword ptr [{STAGE:#x}],1
 jne empty
 cmp dword ptr [ebp+{COUNTER:#x}],1
 jne empty
 test edx,edx
 jz empty
 cmp edx,[eax+0x70]
 ja answer
 mov edx,[eax+0x70]
 cmp edx,[eax+0x74]
 ja answer
 cmp eax,eax
 ret
empty:
 cmp edx,[eax+0x70]
 jne answer
 cmp edx,[eax+0x74]
answer:
 ret
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'bunker')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded first-tick page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    return machine, [(site, b'\xe9' + hotfix.rel32(site, labels[name]) + b'\x90' * (len(OLD) - 5)) for name, site in COPIES.items()]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
