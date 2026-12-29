"""V1.1: saved games with a destroyed vehicle on the map are written without changing the World and are read back soundly.

The stock vehicle serializer (``0x585010``) applies the vehicle's current action again after its fields (``0x585575``,
``setAction(currentAction, "")``) in both directions.  For a destroyed vehicle the action "Death" makes a wreck overlay
(``0x5870a0`` -> ``0x5e2ab0`` -> ``0x59dc06`` -> the entity allocator ``0x4e50c0``).

WRITING: the overlay is made after the writer has put out the table's live count and free head, and the old one is freed: every
second save of such a World names an occupied slot as its free head (the launcher refuses it, the game loses hundreds of slots),
and only the writing PC allocates, so Host and Guest hand out different slots from then on.  In co-op the call is left out while
the archive is writing (mode 3): saving changes nothing.

READING: the World loader (``0x4e5320``) reads the table's header and then slot after slot, and the same call allocates while the
slots behind the vehicle are not yet read.  A free head above the vehicle's slot then becomes junk, different on each PC ("Invalid
entity allocation index").  Stock files only load because their free head is below the vehicle's slot.  The call is now left out
during the slot pass and made for every vehicle of the table right after the last slot, in slot order (the order the stock calls
have).  For a file that loads in the stock game this gives the same table: the head is read from the file before the slots, and no
slot read changes it.

The two go together (a World written without the call can have any free head), so they are one layer.  The read change has no
co-op condition: a co-op save opened in Solo Play must load too.  The write change is co-op only.

State (``campaign_alpha5_state.V11_VEHICLE``): +0 the loader's stack pointer during its slot pass (else 0), +4 calls made after a
slot pass, +8 calls left out while writing.  A vehicle read counts as "in the slot pass" only when it runs below that stack pointer
the loader's return address into the pass is still on the stack and the archive is a binary read.  An exception past the pass
leaves the word set; no write can match it then, and the next World load replaces it before its first slot.

What is live at the three sites, and what each stub does with it (every general register comes back as it was at all three):

site                          live after it                                                        stub
0x4e5613 call 0x4e5060        ECX (the table, its input), EBX ESI EDI EBP ESP.  EAX is not an      EAX saved around the one
(begin)                       input and is overwritten after it (0x4e5618), EDX and flags are      use of it; flags untouched
                              a call's
0x585575 call [edx+0x368]     ECX EDX and the two arguments go into the call; after it EBX ESI     EAX saved around the tests;
(apply_action)                EDI EBP ESP (less the arguments).  EAX ECX EDX and flags are a       flags changed (dead)
                              call's
0x4e56eb mov ecx,[edi];       EAX = the table's slot limit (tested at 0x4e5751, "cmp ax,di"),      deferred calls inside
mov edx,[ecx+4] (finish)      EBX ESI EDI EBP ESP, ECX and EDX as these two instructions leave     pushad/popad; flags changed
                              them.  Flags are dead (0x4e56f0 is a test), x87 stack empty          (dead)

No assembler is imported by the launcher.
"""
from tools import campaign_alpha5_state as state
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

COOP = 0x948000
LOADING = state.V11_VEHICLE
AFTER, LEFT_OUT = LOADING + 4, LOADING + 8
STATE_BYTES = 12

SITE = 0x585575                                  # call [edx+0x368]: ECX vehicle, [esp] currentAction, [esp+4] the empty string
BACK = 0x58557b
OLD = bytes.fromhex('ff9268030000')
ARCHIVE_MODE, WRITING, READING = 0x3f, 3, 2      # ESI = the archive (binary write 3, binary read 2)

BEGIN = 0x4e5613                                 # call 0x4e5060: the loader empties the table before the slot pass
TABLE_RESET = 0x4e5060
SLOT_RETURN = 0x4e56bb                           # return address of the pass's "load one entity" call, at [loader ESP - 16]
END = 0x4e56eb                                   # mov ecx,[edi] ; mov edx,[ecx+4]: the pass is over, the stream is judged next
END_BACK = 0x4e56f0
END_OLD = bytes.fromhex('8b0f8b5104')

VEHICLE_VTABLE, SET_ACTION, ACTION = 0x80db28, 0x368, 0x57b
STRING, EMPTY, ALLOCATOR, FREE = 0x6c8bf0, 0x8bba04, 0x82ea44, 0x6c4e50

HOOK_SPANS = ((BEGIN, 5), (END, len(END_OLD)), (SITE, len(OLD)))
CONTEXT = (
    # vehicle serializer: mov edx,[edi-0x142] ; lea ecx,[edi-0x142] ; lea eax,[esp+0x44] ; mov byte [esp+0x3c],0xa ; push eax ; push ebp
    (0x58555e, bytes.fromhex('8b97befeffff' '8d8fbefeffff' '8d442444' 'c644243c0a' '50' '55')),
    (BACK, bytes.fromhex('8b4c2444' '885c243c' '5d' '8d41f4' '8b49f4' '49' '8908')),
    # loader: ... call [read head] ; mov ecx,ebx ; call reset
    (0x4e5611, bytes.fromhex('8bcb' 'e848faffff')),
    # EAX across the pass's end: mov eax,[esp+0x14] (the slot limit) before it ... cmp ax,di after it
    (0x4e56d6, bytes.fromhex('8b442414')),
    (0x4e5751, bytes.fromhex('663bc7')),
    # loader slot pass: mov eax,[esp+0x10] (the World) ; mov eax,[eax+0x743] ; lea esi,[eax+ebp*8] ; ... push ebp ; push esi ; push edi ; call
    (0x4e5690, bytes.fromhex('8b442410' '8b8043070000' '8d34e8')),
    (0x4e56b3, bytes.fromhex('55' '56' '57' 'e815381000' '83c40c')),
    # after the pass: test byte [edx+edi+8],6 ; je
    (END_BACK, bytes.fromhex('f6443a0806' '7426')))


def verify(raw):
    for address, expected in ((SITE, OLD), (END, END_OLD), *CONTEXT):
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact vehicle serializer and World loader code required at {address:#x}')
    state.verify_free(raw, LOADING, STATE_BYTES)


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global apply_action, begin, finish

# In place of the loader's table reset call: note the loader's stack pointer for the slot pass.
begin:
 push eax
 lea eax,[esp+8]
 mov [{LOADING:#x}],eax
 pop eax
 jmp {TABLE_RESET:#x}

# In place of the vehicle serializer's call.
apply_action:
 push eax
 mov eax,[{LOADING:#x}]
 test eax,eax
 je writing
 cmp dword ptr [esi+{ARCHIVE_MODE:#x}],{READING}
 jne writing                              # the slot pass is a binary read
 cmp esp,eax
 jae writing                              # not below the loader's frame
 cmp dword ptr [eax-16],{SLOT_RETURN:#x}
 je leave_out                             # inside the slot pass: made after it
writing:
 cmp dword ptr [{COOP:#x}],1
 jne stock
 cmp dword ptr [esi+{ARCHIVE_MODE:#x}],{WRITING}
 jne stock
 inc dword ptr [{LEFT_OUT:#x}]
leave_out:
 pop eax
 add esp,8                                # the call's two arguments
 jmp {BACK:#x}
stock:
 pop eax
 push {BACK:#x}
 jmp dword ptr [edx+{SET_ACTION:#x}]

# In place of the first two instructions after the slot pass: every vehicle's action, as the serializer would have applied it.
finish:
 mov dword ptr [{LOADING:#x}],0
 mov ecx,[edi]
 mov edx,[ecx+4]
 test byte ptr [edx+edi+8],6
 jne done                                 # the stream failed: the loader reports it
 pushad                                   # EAX is the slot limit the loader tests next: every register comes back
 mov ebx,[esp+0x30]                       # the World being loaded: the loader's [esp+0x10]
 mov esi,1
next:
 mov eax,[ebx+0x747]
 sub eax,[ebx+0x743]
 sar eax,3
 cmp esi,eax
 jae all
 mov eax,[ebx+0x743]
 mov edi,[eax+esi*8]
 inc esi
 test edi,edi
 jz next
 cmp edi,[ebx+0x751]                      # the free-slot sentinel
 je next
 cmp dword ptr [edi],{VEHICLE_VTABLE:#x}
 jne next
 sub esp,4                                # the empty string argument, built and released as the serializer does
 mov eax,ds:[{ALLOCATOR:#x}]
 mov ecx,esp
 push eax
 push {EMPTY:#x}
 call {STRING:#x}
 mov edx,[edi]
 mov eax,esp
 mov ecx,edi
 push eax
 lea eax,[edi+{ACTION:#x}]
 push eax
 call dword ptr [edx+{SET_ACTION:#x}]
 inc dword ptr [{AFTER:#x}]
 mov eax,[esp]
 add esp,4
 dec dword ptr [eax-12]
 jne next
 sub eax,12
 push eax
 call {FREE:#x}
 add esp,4
 jmp next
all:
 popad
done:
 jmp {END_BACK:#x}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'apply_action')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded vehicle save page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    if hotfix.jump_target(raw, BEGIN) != TABLE_RESET:
        raise ValueError('Exact World loader table reset required')
    machine, labels = build(hotfix.next_page_address(raw))
    return machine, [(BEGIN, b'\xe8' + hotfix.rel32(BEGIN, labels['begin'])),
                     (END, b'\xe9' + hotfix.rel32(END, labels['finish'])),
                     (SITE, b'\xe9' + hotfix.rel32(SITE, labels['apply_action']) + b'\x90')]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
