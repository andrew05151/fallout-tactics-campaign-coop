"""Release V1: in co-op the Komodo Man special (Z18) is passed over silently when the travel check picks it.

Z18 stays outside co-op (its script moves the Komodo Man to the Guest's team), and until now it was refused only after the
stock code had recorded it: the pick is stored as a ``Visited`` location (``0x6bcc72``) and erased from the pool
(``0x6bcc84``) before the refusal page runs.  The extra location row was not part of the campaign at the last return, so the
next Bunker entry refused the capture and both games waited at LOADING until it timed out (reproduced natively, Release V1
Stage 0).  So the pick itself is declined, as ``campaign_return_special_deferral`` did for every named special:

A. At the travel check, "is this special available here?" answers no for the pool entry whose path ends in ``Z18.mis``.  The
   stock caller clears the pick and travel goes on.
B. Backstop at the roll: a Z18 that still got there is dropped with the game's own decline fields, before the location record
   and without erasing it from the pool.

No message, nothing recorded, Z18 stays pending.  Both games run the same test on the same pool entry.  Single player,
competitive multiplayer and every other special keep the stock code.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

COOP = 0x948000
AVAIL_SITE, AVAIL_OLD = 0x6bb032, bytes.fromhex('e849fcffff')            # call 0x6bac80 (special still available here?)
AVAILABLE = 0x6bac80
ROLL_SITE, ROLL_OLD = 0x6bcbe1, bytes.fromhex('3bc3' '0f8448010000')    # cmp eax,ebx ; je 0x6bcd31 (eax = [map+0x116])
ROLL_RANDOM, ROLL_SPECIAL, ROLL_DONE = 0x6bcd31, 0x6bcbe9, 0x6bce38
NAME = 'Z18.mis'                  # the end of the pool entry's path (+0x20: wide string, its length in the word before it)
CONTEXT_BYTES = {
    0x6bb026: bytes.fromhex('8bce' '8d0450' '50' '898616010000'),        # mov ecx,esi ; lea eax,[eax+edx*2] ; push eax ; mov [esi+0x116],eax
    0x6bb037: bytes.fromhex('84c0' '750f' 'c78616010000' '00000000' 'e937050000'),  # test al,al ; jne ; mov [esi+0x116],0 ; jmp 0x6bb581
    0x6bcbe9: bytes.fromhex('3858' '24'),                               # cmp [eax+0x24],bl
    0x6bcde3: bytes.fromhex('c68601010000' '01' '899e1a010000'),        # stock decline: mov byte [esi+0x101],1 ; mov [esi+0x11a],ebx
}
HOOK_SPANS = ((AVAIL_SITE, len(AVAIL_OLD)), (ROLL_SITE, len(ROLL_OLD)))


def verify(raw):
    for address, expected in ((AVAIL_SITE, AVAIL_OLD), (ROLL_SITE, ROLL_OLD), *CONTEXT_BYTES.items()):
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact native bytes required at {address:#x}')


def source():
    units = list(NAME.encode('utf-16-le'))
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global available,roll
# EAX = a pool entry.  ZF set: it is Z18 in co-op.  Every register is kept.
z18:
 cmp dword ptr [{COOP:#x}],1
 jne z_done
 test eax,eax
 jz z_not
 cmp byte ptr [eax+0x24],1
 jne z_done
 push ecx
 push esi
 push edi
 mov esi,[eax+0x20]
 mov ecx,[esi-4]
 cmp ecx,{len(NAME)}
 jb z_short
 lea esi,[esi+ecx*2-{2 * len(NAME)}]
 mov edi,offset z_name
 mov ecx,{len(NAME)}
 cld
 repe cmpsw
 jmp z_pop
z_short:
 cmp ecx,-1
z_pop:
 pop edi
 pop esi
 pop ecx
z_done:
 ret
z_not:
 cmp eax,-1
 ret

# Replaces CALL 0x6bac80 (thiscall, one argument, RET 4): ECX = world window, [esp+4] = the pool entry.
available:
 mov eax,[esp+4]
 call z18
 jne {AVAILABLE:#x}
 xor eax,eax
 ret 4

# Replaces CMP EAX,EBX ; JE 0x6bcd31 at the roll (EAX = [map+0x116], EBX = 0, ESI = world window).
roll:
 cmp eax,ebx
 je {ROLL_RANDOM:#x}
 call z18
 jne {ROLL_SPECIAL:#x}
 mov dword ptr [esi+0x116],0
 mov byte ptr [esi+0x101],1
 mov dword ptr [esi+0x11a],0
 jmp {ROLL_DONE:#x}
z_name: .byte {','.join(map(str, units))}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'available')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded Z18 page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    return machine, [(AVAIL_SITE, b'\xe8' + hotfix.rel32(AVAIL_SITE, labels['available'])),
                     (ROLL_SITE, b'\xe9' + hotfix.rel32(ROLL_SITE, labels['roll']) + b'\x90' * 3)]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
