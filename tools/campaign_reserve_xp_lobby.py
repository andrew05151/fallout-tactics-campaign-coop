"""Alpha 04 Track A Milestone 3: the Host's Reserve Recruit XP choice in the co-op Host Game lobby of a New Campaign.

A second dropdown (RESERVE RECRUIT XP: Enabled / Disabled) sits under the GAME DIFFICULTY selector, built with the same native control
classes and the same call sequence as ``campaign_host_lobby_difficulty``, and shown only where that selector is shown (the Host of an
unstarted New Campaign; ``host_server`` of that layer decides).  Enabled is selected when the lobby is built.

The choice is stored in the top byte of the **Respawn Delay** dword of the options struct: struct byte ``0x52`` (``server+0x83``; the dword is
``server+0x80``, struct ``+0x4f``), the struct being the 88-byte game options block that starts at ``server+0x31``.  The original server
broadcasts that whole struct to the Guest's client and both games copy it into their World at Start (native evidence: both choices reach
``World+0x7c3`` on both games).  The delay's low 24 bits keep the stock value, so the stock setting is intact and the byte only adds a marker
above any plausible delay.  Why this field and not another: the struct is dense (every other byte lies in a registered ``net.*``/``game.*``
field, and byte ``0x49``, the first choice, is the native Custom Characters option, which the co-op Options Done clamp of
``campaign_coop_setup`` clears; byte ``0x51``, the second, is inside this same dword).  The Respawn Delay is dead in co-op: respawning is forced
off by the same clamp, the dword has no key in ``bos.cfg``, no World code reads it (the one ``[reg+World+0x7c0]`` operand in the image is a
vtable call), and its only stock accesses are the server defaults routine (``0x654b57``, before the selector runs), the Options dialog
constructor read and control write (hidden, ``0x48ce08``/``0x48eb50``) and Done's block copies.  Options -> Done keeps the choice because the
co-op options lock recopies the server block before the clamp, which does not store to this dword (native test).  ``1`` means Enabled and
``2`` Disabled; a lobby that has no selector (Load, Join, a started campaign) leaves the byte ``0``, "not chosen", so a loaded campaign
decides by its saved variable alone and an existing campaign without the variable stays Disabled.  ``campaign_reserve_xp`` turns the byte
into the saved campaign variable on both games.  Done also copies the dialog into the global options block, so the constructor stub below
clears the byte (server and global block) in every lobby before the selector, if any, sets it: a Load or Join lobby never inherits a stale
choice.

The constructor hook is the call the difficulty layer installed at ``0x4843ca``; this layer replaces that call by a jump to a stub that
first calls that layer's constructor routine (so it sees the stack it expects) and then adds its own control.
"""
import struct

from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_host_lobby_difficulty as difficulty_lobby
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

HOOK = 0x4843ca
SERVER_BYTE = 0x83                      # server+0x31 + 0x52: top byte of the Respawn Delay dword at server+0x80
CONFIG_BYTE = 0x8bd9c0 + 0x52           # the global options block that Options Done also fills
SERVER_VTABLE = 0x825260
SERVER_FIELD = 0x10b                    # WGameSetup -> its server
DROPDOWN_VTABLE = difficulty_lobby.DROPDOWN_VTABLE
CHANGE_EVENT = difficulty_lobby.CHANGE_EVENT
LABEL = 'RESERVE RECRUIT XP'
CHOICES = ('Enabled', 'Disabled')
LABEL_RECTANGLE = (484, 399, 618, 417)
SELECTOR_RECTANGLE = (620, 397, 750, 422)
ALLOCATOR = 0x82ea44


def parent_hook(raw):
    """The difficulty layer's constructor routine, read from the composed image (the call it installed at ``HOOK``)."""
    at = offset(raw, HOOK, 6)
    if raw[at] != 0xe8 or raw[at + 5] != 0x90:
        raise ValueError('The co-op Host difficulty selector hook is required at the lobby constructor')
    target = HOOK + 5 + struct.unpack_from('<i', raw, at + 1)[0]
    return target


def parent_labels(raw):
    constructed = parent_hook(raw)
    machine, labels = difficulty_lobby.code(constructed)
    if labels['constructed'] != constructed:
        raise ValueError('The difficulty selector page is not where its constructor hook points')
    return labels


def source(parent_constructed, parent_host_server):
    from tools import campaign_coop_flow as flow
    release = flow.code()[1]['release_string']
    count = len(CHOICES)
    strings = ''.join(f'choice_{n}: .asciz "{text}"\n' for n, text in enumerate(CHOICES))
    table = ', '.join(f'offset choice_{n}' for n in range(count))
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global reserve_constructed,reserve_select

# Entered by a jump from {HOOK:#x} (where the difficulty layer had a call to its constructor routine), with the stack as at that call.
# ESI is the native WGameSetup.  The routine continues at {HOOK + 6:#x}, the instruction after the six bytes the call replaced.
reserve_constructed:
 call {parent_constructed:#x}
 pushfd
 pushad
 cld
 mov byte ptr [{CONFIG_BYTE:#x}],0
 mov eax,[esi+{SERVER_FIELD:#x}]
 test eax,eax
 jz clear_done
 cmp dword ptr [eax],{SERVER_VTABLE:#x}
 jne clear_done
 mov byte ptr [eax+{SERVER_BYTE:#x}],0
clear_done:
 mov ecx,esi
 call {parent_host_server:#x}
 test eax,eax
 jz constructed_done
 mov edi,eax
 call add_selector
constructed_done:
 popad
 popfd
 jmp {HOOK + 6:#x}

# ESI is the native parent and EDI its server.  Same sequence as the difficulty selector.
add_selector:
 sub esp,64
 mov ebp,esp
 mov byte ptr [edi+{SERVER_BYTE:#x}],1
 push 0x12b
 call 0x6c4dd0
 add esp,4
 test eax,eax
 jz selector_done
 mov [ebp+52],eax
 mov dword ptr [ebp+32],0
 push 0
 push offset reserve_select
 lea eax,[ebp+32]
 push eax
 mov ecx,esi
 call 0x48f520
 push eax
 push offset selector_rectangle
 push esi
 mov ecx,[ebp+52]
 call 0x6df590
 mov [ebp+52],eax
 mov ecx,[ebp+32]
 test ecx,ecx
 je prepare_choices
 lea eax,[ebp+32]
 push eax
 call 0x6c7d40
prepare_choices:
 mov dword ptr [ebp+36],0
 lea eax,[ebp]
 mov [ebp+40],eax
 add eax,{4 * count}
 mov [ebp+44],eax
 mov [ebp+48],eax
 xor ebx,ebx
read_choices:
 push dword ptr [{ALLOCATOR:#x}]
 push dword ptr [choice_table+ebx*4]
 lea ecx,[ebp+ebx*4]
 call 0x6c8bf0
 inc ebx
 cmp ebx,{count}
 jb read_choices
 lea eax,[ebp+36]
 push eax
 mov ecx,[ebp+52]
 call 0x6dfaa0
 push 0
 mov ecx,[ebp+52]
 call 0x6df940
 xor ebx,ebx
release_choices:
 lea ecx,[ebp+ebx*4]
 call {release:#x}
 inc ebx
 cmp ebx,{count}
 jb release_choices

 push 0x102
 call 0x6c4dd0
 add esp,4
 test eax,eax
 jz selector_done
 mov [ebp+52],eax
 push dword ptr [{ALLOCATOR:#x}]
 push offset label_text
 lea ecx,[ebp]
 call 0x6c8bf0
 push 2
 push ebp
 push offset label_rectangle
 push esi
 mov ecx,[ebp+52]
 call 0x6c7e10
 mov ebx,eax
 mov eax,[esi+0xd7]
 lea eax,[eax+0x64]
 push eax
 mov ecx,ebx
 call 0x6c6390
 mov eax,[esi+0xd7]
 push dword ptr [eax+0x18]
 mov ecx,ebx
 call 0x6c8010
 mov ecx,ebp
 call {release:#x}
selector_done:
 add esp,64
 ret

# The selector's change delegate (one argument, callee pops it; ECX is the WGameSetup).
reserve_select:
 push ebx
 call {parent_host_server:#x}
 test eax,eax
 jz selection_done
 mov ebx,eax
 mov eax,[esp+8]
 test eax,eax
 jz selection_done
 cmp dword ptr [eax],{CHANGE_EVENT:#x}
 jne selection_done
 mov eax,[eax+4]
 test eax,eax
 jz selection_done
 cmp dword ptr [eax],{DROPDOWN_VTABLE:#x}
 jne selection_done
 cmp [eax+0x14],ecx
 jne selection_done
 mov ecx,eax
 call 0x6df9c0
 cmp eax,{count - 1}
 ja selection_done
 inc eax
 mov byte ptr [ebx+{SERVER_BYTE:#x}],al
selection_done:
 pop ebx
 ret 4

.balign 4
choice_table: .long {table}
label_rectangle: .long {', '.join(map(str, LABEL_RECTANGLE))}
selector_rectangle: .long {', '.join(map(str, SELECTOR_RECTANGLE))}
label_text: .asciz "{LABEL}"
{strings}'''


def build(address, parent_constructed, parent_host_server):
    machine, labels = emitter.assemble(source(parent_constructed, parent_host_server), address, 'reserve_constructed')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded Reserve Recruit XP lobby page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    constructed = parent_hook(raw)
    labels = parent_labels(raw)
    address = hotfix.next_page_address(raw)
    machine, mine = build(address, constructed, labels['host_server'])
    return machine, [(HOOK, b'\xe9' + hotfix.rel32(HOOK, mine['reserve_constructed']))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)


# Literal constant (the launcher has no assembler); verified against the layer in the tests.
HOOK_SPANS = ((HOOK, 5),)
