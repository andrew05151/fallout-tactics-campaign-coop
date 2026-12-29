"""V1.1: the Host's loading card shows what has arrived, not what was handed to the network, while the campaign travels.

The Host gives the whole campaign to DirectPlay at once, so its card read "Sent KB: 1917 of 1917" from the first moment and, after 30 s,
"Still waiting for the other player. After a network drop this can take 2 minutes." while the Guest was still receiving (V1 report, item 2.5):
a healthy slow transfer looked like a dead connection.

Text and condition only, on the Host's card (``campaign_loading_curtain``), from the Guest's reports of ``campaign_transfer_progress``:

* the count row reads "Guest received KB: X of Y"; X is the count the Guest last reported (0 until the first report of this delivery), and
  the whole size once the Guest has acknowledged it (state 5).  A card that fails therefore does not claim that everything arrived;
* the footer reads "The other player is receiving the saved game. Please wait." while the delivery is sending and a report has brought the
  count forward within the last 10 s (a report is due every 2 s).  Otherwise the earlier footer stands, the network-drop hint included: a transfer that stops says so again.

The Guest's card is unchanged.  No timing, limit, button or delivery word is changed.  State: ``campaign_alpha5_state.V11_WAIT`` +0x28 the
binding counted from, +0x2c the reported count seen then.  No assembler is imported by the launcher.
"""
import struct

from tools import campaign_alpha5_state as state
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_no_contact_notice as no_contact
from tools import campaign_transfer_progress as progress
from tools.campaign_session_lifecycle import offset

Q = 0xd20000                                     # campaign_load_delivery: +0 state, +4 role (1 Host), +68 size, +72 count, +80 binding tick
ACKED, PROGRESS_AT = progress.ACKED, progress.PROGRESS_AT
TICK = 0x7fc14c
FOOTER_SITE = no_contact.FOOTER_SITE             # the Host card's footer: call <earlier footer> -> EAX = string
LABEL_SITE = 0x1632aa5                           # mov esi,offset "Sent KB: "        (the Host's branch of the count row)
COUNT_SITE = 0x1632aaf                           # mov eax,[Q+72]                    (both roles)
LABEL_OLD_TEXT = b'Sent KB: \0'
COUNT_OLD = b'\xa1' + struct.pack('<I', Q + 72)
MARK, BASE = state.V11_WAIT + 0x28, state.V11_WAIT + 0x2c
STATE_BYTES = 8
FRESH_MS = 10000
LABEL = 'Guest received KB: '
FOOTER = 'The other player is receiving the saved game. Please wait.'
HOOK_SPANS = ((FOOTER_SITE, 5), (LABEL_SITE + 1, 4), (COUNT_SITE, 5))


def verify(raw):
    if raw[offset(raw, FOOTER_SITE, 1)] != 0xe8 or hotfix.jump_target(raw, FOOTER_SITE) < 0x1600000:
        raise ValueError(f'Chained card footer call required at {FOOTER_SITE:#x}')
    if raw[offset(raw, LABEL_SITE, 1)] != 0xbe:
        raise ValueError(f'Exact count row label required at {LABEL_SITE:#x}')
    (label,) = struct.unpack_from('<I', raw, offset(raw, LABEL_SITE + 1, 4))
    at = offset(raw, label, len(LABEL_OLD_TEXT))
    if raw[at:at + len(LABEL_OLD_TEXT)] != LABEL_OLD_TEXT:
        raise ValueError('The count row does not name "Sent KB"')
    at = offset(raw, COUNT_SITE, 5)
    if raw[at:at + 5] != COUNT_OLD:
        raise ValueError(f'Exact count read required at {COUNT_SITE:#x}')
    state.verify_free(raw, MARK, STATE_BYTES)


def source(previous):
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global footer,count,label
# In place of "mov eax,[Q+72]": EAX = the bytes to show.  Every other register and the flags are kept.
count:
 pushfd
 mov eax,[{Q + 72:#x}]
 cmp dword ptr [{Q + 4:#x}],1
 jne count_out
 cmp dword ptr [{Q:#x}],5
 je count_out                             # acknowledged: all of it has arrived
 call since
 jne count_reported
 xor eax,eax                              # nothing reported for this delivery yet
 jmp count_out
count_reported:
 mov eax,[{ACKED:#x}]
count_out:
 popfd
 ret
# The card's footer call: EAX = string (ECX and EDX kept by the earlier routine and here).
footer:
 call {previous:#x}
 pushfd
 push ecx
 push edx
 cmp dword ptr [{Q + 4:#x}],1
 jne footer_out
 cmp dword ptr [{Q:#x}],2
 jne footer_out
 push eax
 call since
 je footer_old
 call dword ptr [{TICK:#x}]
 sub eax,[{PROGRESS_AT:#x}]
 cmp eax,{FRESH_MS}
 jae footer_old
 pop eax
 mov eax,offset s_footer
 jmp footer_out
footer_old:
 pop eax
footer_out:
 pop edx
 pop ecx
 popfd
 ret
# ZF clear when the Guest's count belongs to this delivery: it has changed since the delivery was first looked at, and fits the size.
# ECX is kept.
since:
 push ecx
 mov ecx,[{Q + 80:#x}]
 cmp ecx,[{MARK:#x}]
 je since_marked
 mov [{MARK:#x}],ecx
 mov ecx,[{ACKED:#x}]
 mov [{BASE:#x}],ecx
since_marked:
 mov ecx,[{ACKED:#x}]
 cmp ecx,[{Q + 68:#x}]
 ja since_no
 cmp ecx,[{BASE:#x}]
 pop ecx
 ret
since_no:
 cmp ecx,ecx
 pop ecx
 ret
s_footer: .asciz "{FOOTER}"
label: .asciz "{LABEL}"
'''


def build(address, previous):
    machine, labels = emitter.assemble(source(previous), address, 'footer')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded load card progress page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw), hotfix.jump_target(raw, FOOTER_SITE))
    return machine, [(FOOTER_SITE, b'\xe8' + hotfix.rel32(FOOTER_SITE, labels['footer'])),
                     (COUNT_SITE, b'\xe8' + hotfix.rel32(COUNT_SITE, labels['count'])),
                     (LABEL_SITE + 1, struct.pack('<I', labels['label']))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
