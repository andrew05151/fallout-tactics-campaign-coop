"""V1.1: a message window that both players have closed is released even when the two games showed it on different ticks.

``campaign_blocking_message_ack`` releases such a window when the partner's record names the same occurrence number and the same World tick.
After the debrief the number alone counts; before it a differing tick is refused for ever and both games wait for each other with no way out
(seen with the Mission 1 Success window after the two games had drifted by some ticks).  This layer adds that way out, before the debrief only:

* the record is one the message layer itself has accepted as far as the tick: current Client, the other role, the other member of the own
  list, the coordination's magic, and the number of this game's current occurrence;
* this game has closed its window too (own = armed), so both players have; nobody goes on alone;
* the same difference has then stood for ``WAIT`` ms.  A record that is merely early keeps the normal path, which releases at once when a
  matching one arrives.

The record is kept with the World it was taken in and dropped as soon as the World differs or nothing is armed (the message layer's reset chains
clear its own record there).  The debrief's own release, the hold, the order block and the partner-gone release are untouched: this layer only
sets the message layer's ``acked`` word, which that layer's update then acts on.  Each such release is counted with both ticks, and the launcher
logs it (``campaign_message_tick_log``), so a real drift is never hidden.

State (not saved): ``campaign_message_tick_log.STATE`` +0 World of the record, +4 Client, +8 occurrence number, +0xc the partner's tick,
+0x10 since when the difference has stood, +0x14 timing flag, +0x18 releases, +0x1c this game's tick and +0x20 the partner's of the last
release, +0x24 the number and +0x28 the tick being timed.
"""
from tools import campaign_alpha5_state as alpha5
from tools import campaign_blocking_message_ack as ack
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_message_tick_log as log
from tools import campaign_transfer_scratch as scratch
from tools.campaign_session_lifecycle import offset


def _moved(address):
    """A word of the interaction scratch, where ``campaign_transfer_scratch`` put it."""
    return address - scratch.OLD + scratch.NEW


W, ARMED, OWN, ACKED = (_moved(a) for a in (ack.W, ack.ARMED, ack.OWN, ack.ACKED))
ARM_TICK, DEBRIEF_NUMBER, DEBRIEF_WAIT = (_moved(a) for a in (ack.ARM_TICK, ack.DEBRIEF_NUMBER, ack.DEBRIEF_WAIT))
COOP, WORLD, MULTIPLAYER = ack.COOP, ack.WORLD, ack.MULTIPLAYER
UPDATE, ARGUMENT = ack.UPDATE, ack.ARGUMENT
TICK = 0x7fc14c                                     # GetTickCount
WAIT = 2000
S, STATE_BYTES = log.STATE, 0x30
S_WORLD, S_CLIENT, S_NUMBER, S_TICK, S_SINCE, S_TIMING, S_COUNT, S_OWN, S_PARTNER, S_TNUMBER, S_TTICK = (
    S + 4 * n for n in range(11))
PAGES = 1

# the message layer's page (an accepted layer: it never moves): "another tick, and no debrief yet: nothing"
SITE = 0x16aa44e
OLD = b'\x83\x3d' + DEBRIEF_NUMBER.to_bytes(4, 'little') + b'\x00\x74\x25'      # cmp [DEBRIEF_NUMBER],0 ; je nothing
NOTHING = SITE + len(OLD) + OLD[-1]
CONTEXT_BYTES = {
    SITE - 8: b'\x3b\x15' + ARM_TICK.to_bytes(4, 'little') + b'\x74\x1f',        # receive_same: cmp edx,[ARM_TICK] ; je take
    SITE + len(OLD): b'\x3b\x05' + DEBRIEF_NUMBER.to_bytes(4, 'little'),          # cmp eax,[DEBRIEF_NUMBER]
    NOTHING: b'\x3b\x05' + ACKED.to_bytes(4, 'little') + b'\x76',                # receive_nothing: cmp eax,[ACKED] ; jbe
}
HOOK_SPANS = ((SITE, len(OLD)), (UPDATE, 5))


def verify(raw):
    for address, expected in ((SITE, OLD), *CONTEXT_BYTES.items()):     # also refuses a second application
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact message layer tick decision required at {address:#x}')
    for address in (ack.ARM, UPDATE):
        if raw[offset(raw, address, 1)] != 0xe9:
            raise ValueError('The message layer and its update chain are required')
    if hotfix.jump_target(raw, ack.ARM) & ~(hotfix.PAGE - 1) != SITE & ~(hotfix.PAGE - 1):
        raise ValueError('The message layer is not where this layer patches it')
    alpha5.verify_free(raw, S, STATE_BYTES)


def source(previous):
    back = SITE + len(OLD)
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global differs, update
# Inside the message layer's receive: EAX = the occurrence the partner closed (ours), EDX = its tick there (not ours), ECX = the Client.
differs:
 cmp dword ptr [{DEBRIEF_NUMBER:#x}],0
 jne differs_back                            # after the debrief the number alone counts, as before
 mov [{S_NUMBER:#x}],eax
 mov [{S_TICK:#x}],edx
 mov [{S_CLIENT:#x}],ecx
 push eax
 mov eax,[{W:#x}]
 mov [{S_WORLD:#x}],eax
 pop eax
 jmp {NOTHING:#x}
differs_back:
 jmp {back:#x}

# World update, in front of the earlier layers.  ESI = the World.  Every register and the flags are passed on.
update:
 pushfd
 pushad
 cld
 cmp dword ptr [{COOP:#x}],1
 jne out
 cmp esi,[{WORLD:#x}]
 jne out
 cmp byte ptr [esi+{MULTIPLAYER:#x}],0
 je out
 cmp esi,[{S_WORLD:#x}]
 jne forget
 cmp esi,[{W:#x}]
 jne forget
 mov eax,[{ARMED:#x}]
 test eax,eax
 jz forget
 cmp eax,[{S_NUMBER:#x}]
 jne stop
 cmp [{OWN:#x}],eax
 jne stop                                    # this player still reads
 cmp [{ACKED:#x}],eax
 jae stop
 cmp dword ptr [{DEBRIEF_NUMBER:#x}],0
 jne stop
 cmp dword ptr [{DEBRIEF_WAIT:#x}],0
 jne stop
 mov edx,[{ARM_TICK:#x}]
 cmp edx,[{S_TICK:#x}]
 je stop
 mov ecx,[esp+{ARGUMENT + 36:#x}]
 cmp ecx,[{S_CLIENT:#x}]
 jne stop
 call dword ptr [{TICK:#x}]
 cmp dword ptr [{S_TIMING:#x}],1
 jne start
 mov edx,[{S_NUMBER:#x}]
 cmp edx,[{S_TNUMBER:#x}]
 jne start
 mov edx,[{S_TICK:#x}]
 cmp edx,[{S_TTICK:#x}]
 jne start
 sub eax,[{S_SINCE:#x}]
 cmp eax,{WAIT}
 jb out
 mov eax,[{ARMED:#x}]
 mov [{ACKED:#x}],eax
 mov eax,[{ARM_TICK:#x}]
 mov [{S_OWN:#x}],eax
 mov eax,[{S_TICK:#x}]
 mov [{S_PARTNER:#x}],eax
 inc dword ptr [{S_COUNT:#x}]
 jmp stop
start:
 mov [{S_SINCE:#x}],eax
 mov eax,[{S_NUMBER:#x}]
 mov [{S_TNUMBER:#x}],eax
 mov eax,[{S_TICK:#x}]
 mov [{S_TTICK:#x}],eax
 mov dword ptr [{S_TIMING:#x}],1
 jmp out
forget:
 mov dword ptr [{S_WORLD:#x}],0
stop:
 mov dword ptr [{S_TIMING:#x}],0
out:
 popad
 popfd
 jmp {previous:#x}
'''


def build(address, previous):
    machine, labels = emitter.assemble(source(previous), address, 'differs')
    if len(machine) > hotfix.PAGE:
        raise ValueError('One native page required')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def _append(raw):
    verify(raw)
    previous = hotfix.jump_target(raw, UPDATE)
    machine, labels = build(hotfix.next_page_address(raw), previous)
    jump = lambda at, label, width: (at, b'\xe9' + hotfix.rel32(at, labels[label]) + b'\x90' * (width - 5))
    return hotfix.append_page(raw, machine, [jump(SITE, 'differs', len(OLD)), jump(UPDATE, 'update', 5)])
