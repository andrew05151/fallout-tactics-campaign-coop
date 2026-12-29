"""Alpha 04 Hotfix 4: both players are told to wait when the Host's departure never reached the Guest.

When the Host leaves the world map it sends the Guest a "player left" message and about three seconds later resets the
connection.  If the network is down for those seconds the message is gone for good: the Guest stays on a world map that
looks normal, the Host sits on its loading card, and only DirectPlay's own keepalive ends it, about 75 seconds later.
After that the Guest follows and the transition completes.  The playtest Guest closed the game at about 70 seconds
(reproduced and packet captured on the Wine pair, ``poc/alpha4/ALPHA4_HOTFIX4_REPORT.md``, section I).

Nothing about the connection or the transition changes here; silence alone does not prove the Host has left.

* Guest, world map: the Host streams a map update several times a second.  After six seconds without one arriving, the
  existing top banner says so and asks the player to wait.  The arrival time is taken where a packet is accepted into
  the mailbox, not where the map applies it.  Before the first update of a map visit the clock runs from the first time
  the banner is looked at, with fifteen seconds' grace because the Host may still be arriving (the map-update page is
  cleared between visits, so "no arrival time yet" means a new visit).
* Host, loading card: after thirty seconds of waiting for the Guest, the footer says the same.  The clock belongs to one
  wait: a new transition (the reconnect record counts them) or the card drawn in any other state starts it again.  A
  pause in drawing does not.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

W = 0x15b2000                                     # campaign_map_updates data page
APPLIED = W + 52                                  # sequence of the last update applied on this map visit (0: none yet)
HEARD = W + 228                                   # spare words: tick the last update arrived,
SINCE = W + 232                                   # tick the Host card started waiting,
WAIT = W + 236                                    # which wait that is: EPISODE + 1 (0: none)
RECONNECT = 0x1581dc0                             # campaign_entry_reconnect.DATA: +0 state
EPISODE = RECONNECT + 232                         # counts the transitions latched
ROOM_OPEN = 8                                     # Host: new room open, waiting for the Guest
TICK = 0x7fc14c                                   # kernel32!GetTickCount IAT slot
SILENCE_MS, FIRST_SILENCE_MS, HINT_MS = 6000, 15000, 30000
BANNER_KIND = 3                                   # 1 and 2 are the existing encounter and Host-menu banners
BANNER_TEXT = ' No word from the Host - please wait, up to 2 minutes '
HOST_TEXT = 'Still waiting for the other player. After a network drop this can take 2 minutes.'

QUEUE_SITE = 0x15b0593                            # entry of the Guest's mailbox: xor ecx,ecx; xor eax,eax; mov edx,2
QUEUE_OLD = bytes.fromhex('31c931c0ba02000000')
BANNER_SITE = 0x16321e8                           # world-map branch of the banner: jmp to the prompt/menu banner
BANNER_OLD = bytes.fromhex('e9b0de0000')
PROMPT_BANNER = BANNER_SITE + 5 + 0xdeb0
TEXT_SITE = 0x1632291                             # banner text: mov eax,<encounter string>
TEXT_OLD = bytes.fromhex('b81af36301')
ENCOUNTER_STRING = 0x163f31a
FOOTER_SITE = 0x1632b49                           # Host card footer: mov eax,<checkpoints string>
FOOTER_OLD = bytes.fromhex('b84d2c6301')
HOST_FOOTER = 0x1632c4d
SITES = ((QUEUE_SITE, QUEUE_OLD), (BANNER_SITE, BANNER_OLD), (TEXT_SITE, TEXT_OLD), (FOOTER_SITE, FOOTER_OLD))


def verify(raw):
    for site, old in SITES:
        at = offset(raw, site, len(old))
        if raw[at:at + len(old)] != old:
            raise ValueError(f'Exact map update and loading card bytes required at {site:#x}')
    at = offset(raw, HEARD, 12)
    if raw[at:at + 12] != bytes(12):
        raise ValueError('Unused map update words required')


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global heard,silent_banner,banner_text,host_footer
# In place of the mailbox's first three instructions: note the arrival, then set the same registers.
heard:
 call dword ptr [{TICK:#x}]
 mov dword ptr [{HEARD:#x}],eax
 xor ecx,ecx
 xor eax,eax
 mov edx,2
 ret
# Guest banner, world-map branch (the evaluator's 'push ebx' frame is live): returns the banner kind in EAX.
silent_banner:
 cmp dword ptr [{HEARD:#x}],0
 jne sb_heard
 call dword ptr [{TICK:#x}]
 mov dword ptr [{HEARD:#x}],eax
 jmp sb_prompt
sb_heard:
 call dword ptr [{TICK:#x}]
 sub eax,dword ptr [{HEARD:#x}]
 mov ecx,{SILENCE_MS}
 cmp dword ptr [{APPLIED:#x}],0
 jne sb_limit
 mov ecx,{FIRST_SILENCE_MS}
sb_limit:
 cmp eax,ecx
 jl sb_prompt                       # signed: an update that arrived after the clock was read is not silence
 mov eax,{BANNER_KIND}
 pop ebx
 ret
sb_prompt:
 jmp {PROMPT_BANNER:#x}
# EAX = banner string; the code that follows replaces it only for kind 2.
banner_text:
 mov eax,{ENCOUNTER_STRING:#x}
 cmp dword ptr [ebp+16],{BANNER_KIND}
 jne bt_done
 mov eax,offset s_silent
bt_done:
 ret
# EAX = Host footer string.
host_footer:
 push ecx
 push edx
 cmp dword ptr [{RECONNECT:#x}],{ROOM_OPEN}
 jne hf_other
 call dword ptr [{TICK:#x}]
 mov edx,dword ptr [{EPISODE:#x}]
 inc edx
 cmp edx,dword ptr [{WAIT:#x}]
 je hf_waiting
 mov dword ptr [{WAIT:#x}],edx
 mov dword ptr [{SINCE:#x}],eax
hf_waiting:
 sub eax,dword ptr [{SINCE:#x}]
 cmp eax,{HINT_MS}
 jb hf_plain
 mov eax,offset s_waiting
 jmp hf_done
hf_other:
 mov dword ptr [{WAIT:#x}],0
hf_plain:
 mov eax,{HOST_FOOTER:#x}
hf_done:
 pop edx
 pop ecx
 ret
s_silent: .asciz "{BANNER_TEXT}"
s_waiting: .asciz "{HOST_TEXT}"
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'heard')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded no-contact page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    patches = []
    for site, old, label, opcode in ((QUEUE_SITE, QUEUE_OLD, 'heard', b'\xe8'),
                                     (BANNER_SITE, BANNER_OLD, 'silent_banner', b'\xe9'),
                                     (TEXT_SITE, TEXT_OLD, 'banner_text', b'\xe8'),
                                     (FOOTER_SITE, FOOTER_OLD, 'host_footer', b'\xe8')):
        jump = opcode + hotfix.rel32(site, labels[label])
        patches.append((site, jump + b'\x90' * (len(old) - len(jump))))
    return machine, patches


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)


# Literal constants (the launcher has no assembler); verified against the layer in the tests.
HOOK_SPANS = tuple((site, len(old)) for site, old in SITES)
