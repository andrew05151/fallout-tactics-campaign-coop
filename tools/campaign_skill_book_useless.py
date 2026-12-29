"""Release V1: a skill book that can teach nothing is not used up (patch item P-08).

Using a book (``0x5c0a06``) adds the gain ``(100 - skill) / 3``, at most 15 (raised by Comprehension), to the skill, and then
reports "learnt something" and destroys the book when the *new skill value* is above zero, which it always is.  A soldier whose
skill is already 98 or higher therefore lost the book for nothing.  When the gain is zero the skill is now left alone and the
routine continues with its own "no benefit" result: the existing ``noBenefit`` line, the book not destroyed.

The actor's use routine takes the item out of the hand or backpack *before* it calls the book (``0x558d2d``), so a book that
survives its own use would belong to nobody and be gone all the same.  The "nothing" path therefore leaves a note, and that call
site then returns the book to the soldier's backpack with the stock add-item call.

Co-op and single player; competitive multiplayer keeps the stock path.  Both games decide from the same World data and draw
nothing random.  Two sites, one page.
"""
from tools import campaign_alpha5_state as state
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

COOP, WORLD, MULTIPLAYER = 0x948000, 0x8bc564, 0x7c9
SITE, OLD = 0x5c0a06, bytes.fromhex('8b6c24448d8c2409010000')   # mov ebp,[esp+0x44] (skill) ; lea ecx,[esp+0x109]
RESUME, REPORT = 0x5c0a11, 0x5c0a23                              # add ebp,eax ... / the result message, after the skill write
USE_SITE, USE_OLD = 0x558d2d, bytes.fromhex('ff904c010000')      # call [item vtable+0x14c]: use(result, user, target)
USE_RESUME = 0x558d33
KEPT = state.V1_ENGINE + 4                                       # 1 while a book that taught nothing needs returning
ADD_ITEM, RELEASE = 0x504, 0x6c4e50                              # actor add-item(result, item, &item, 1, 1); string free
HOOK_SPANS = ((SITE, len(OLD)), (USE_SITE, len(USE_OLD)))
CONTEXT_BYTES = {
    RESUME: bytes.fromhex('03e8'),                               # add ebp,eax (the new value)
    0x5c0a1e: bytes.fromhex('e84dec0400'),                       # call 0x60f670 (write the skill)
    REPORT: bytes.fromhex('8b0d64c58b00'),                       # mov ecx,[World]
    0x5c0a5a: bytes.fromhex('3beb'),                             # cmp ebp,ebx: noBenefit when not above zero
    0x5c0a9c: bytes.fromhex('68442a8a00'),                       # push "noBenefit"
    0x5c0ae0: bytes.fromhex('3beb7e09'),                         # cmp ebp,ebx ; jle: the book is not destroyed
    0x558d1e: bytes.fromhex('55'),                               # push ebp: EBP = &actor handle (actor+0x146)
    USE_RESUME: bytes.fromhex('8b4c2430'),
}


def verify(raw):
    for address, expected in ((SITE, OLD), (USE_SITE, USE_OLD), *CONTEXT_BYTES.items()):
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact skill-book bytes required at {address:#x}')
    state.verify_free(raw, KEPT, 4)


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global book

# EAX = the gain, [esp+0x44] = the current skill value.
book:
 mov ebp,dword ptr [esp+0x44]
 lea ecx,[esp+0x109]
 test eax,eax
 jg {RESUME:#x}
 cmp dword ptr [{COOP:#x}],1
 je nothing
 mov edx,dword ptr [{WORLD:#x}]
 cmp byte ptr [edx+{MULTIPLAYER:#x}],0
 jne {RESUME:#x}
nothing:
 mov dword ptr [{KEPT:#x}],1
 xor ebp,ebp
 jmp {REPORT:#x}

# The actor's use call: ESI = the item, EBP = &actor handle, the three arguments already pushed.
.global used
used:
 mov dword ptr [{KEPT:#x}],0
 call dword ptr [eax+0x14c]
 cmp dword ptr [{KEPT:#x}],1
 jne {USE_RESUME:#x}
 mov dword ptr [{KEPT:#x}],0
 pushad
 sub esp,0x20                       # a 0x1c-byte result, then the handle add-item writes back
 push 1
 push 1
 lea eax,[esp+0x24]
 push eax
 push dword ptr [esi+0x146]
 lea eax,[esp+0x10]
 push eax
 lea ecx,[ebp-0x146]
 mov edx,dword ptr [ecx]
 call dword ptr [edx+{ADD_ITEM:#x}]
 mov eax,dword ptr [esp+0x10]       # the result's counted string
 sub eax,12
 dec dword ptr [eax]
 jnz released
 push eax
 mov eax,{RELEASE:#x}
 call eax
 add esp,4
released:
 add esp,0x20
 popad
 jmp {USE_RESUME:#x}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'book')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded skill-book page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    return machine, [(SITE, (b'\xe9' + hotfix.rel32(SITE, labels['book'])).ljust(len(OLD), b'\x90')),
                     (USE_SITE, (b'\xe9' + hotfix.rel32(USE_SITE, labels['used'])).ljust(len(USE_OLD), b'\x90'))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
